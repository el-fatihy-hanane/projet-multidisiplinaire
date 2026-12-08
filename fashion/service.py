"""API d'inférence et accès au catalogue."""
from collections import Counter
from contextlib import asynccontextmanager
from functools import cached_property
import gzip
import json
import os
from pathlib import Path
from threading import Lock
from time import perf_counter

from fastapi import FastAPI, HTTPException, Query, Response
import numpy as np
from pydantic import BaseModel, Field
from sklearn.feature_extraction.text import TfidfVectorizer

from .features import Catalog
from .knowledge import ATTRIBUTES, score
from .models import keras, predict, scale

EMPTY = {"uid": 0, "affinities": {}, "history": [], "seen": [], "count": 0, "days_since": 30}


class RecommendationRequest(BaseModel):
    profile: str = Field(default="nouveau", max_length=48)
    preferences: dict[str, list[str]] = Field(default_factory=dict, max_length=5)
    feedback: dict[str, int] = Field(default_factory=dict, max_length=300)
    mode: str = Field(default="hybride", pattern="^(hybride|validation|neuronal|popularite)$")
    top: int = Field(default=12, ge=1, le=30)


class Recommender:
    def __init__(self, directory):
        directory = Path(directory)
        with gzip.open(directory / "bundle.json.gz", "rt", encoding="utf-8") as stream:
            self.bundle = json.load(stream)
        self.catalog = Catalog(self.bundle["articles"], self.bundle["stats"])
        self.model = keras.models.load_model(directory / "model.keras", compile=False)
        self.manifest = self.bundle["manifest"]
        self.profiles = self.bundle["profiles"]
        self.stats = Counter()
        self.lock = Lock()
        self.thresholds = (.01, .025, .05, .1, .25, .5, 1., 2., 5.)
        self.search_labels = {
            article_id: " ".join(str(article[key]) for key in ("name", "type", "colour", "group")).casefold()
            for article_id, article in self.catalog.articles.items()
        }
        self.catalog_order = self.catalog.pop_order + [
            key for key in self.catalog.articles if key not in self.catalog.warm
        ]
        self.report = {"manifest": self.manifest}
        for part in ("validation", "test"):
            import csv
            with (directory / f"{part}.csv").open(encoding="utf-8") as stream:
                self.report[part] = list(csv.DictReader(stream))

    @cached_property
    def text_index(self):
        vectorizer = TfidfVectorizer(max_features=12000, stop_words="english",
                                     ngram_range=(1, 2), min_df=2, dtype=np.float32)
        return vectorizer.fit_transform([f"{item['name']} {item['type']} {item['description']}"
                                         for item in self.catalog.articles.values()])

    def similar(self, item, limit=6):
        row = self.catalog.articles[item]
        candidates = [key for key in self.catalog.groups["type"][row["type"]] if key != item][:500]
        if not candidates:
            return []
        index = self.catalog.item_ids[item]-1
        positions = [self.catalog.item_ids[key]-1 for key in candidates]
        try:
            scores = (self.text_index[positions] @ self.text_index[index].T).toarray().ravel()
        except ValueError:
            return []
        return [self.catalog.articles[candidates[i]] for i in np.argsort(-scores, kind="stable")[:limit]
                if scores[i] > 0]

    def recommend(self, request):
        base = self.profiles.get(request.profile, EMPTY)
        if request.profile != "nouveau" and request.profile not in self.profiles:
            raise HTTPException(404, "Profil inconnu")
        explicit = {
            key: list(dict.fromkeys(value for value in values[:4]
                                     if value in self.catalog.groups[key]))
            for key, values in request.preferences.items() if key in ATTRIBUTES
        }
        positive = [item for item, value in request.feedback.items()
                    if value == 1 and item in self.catalog.articles][-12:]
        dismissed = {item for item, value in request.feedback.items() if value == -1}
        for item in positive:
            for key in ("type", "colour", "group"):
                values = explicit.setdefault(key, [])
                value = self.catalog.articles[item][key]
                if value not in values and len(values) < 4:
                    values.append(value)
        personalized = bool(base["uid"] or any(explicit.values()))
        candidates = [item for item in self.catalog.candidates(base, self.manifest["candidats_max"], explicit)
                      if item not in dismissed]
        pop = scale(np.asarray([self.catalog.stats["pop7"].get(item, 0) for item in candidates], dtype=np.float32))
        semantic_no_scale, reasons = [], []
        for item in candidates:
            raw, why = score(self.catalog.articles[item], base["affinities"], explicit)
            semantic_no_scale.append(raw)
            reasons.append(why)
        semantic = scale(np.asarray(semantic_no_scale, dtype=np.float32))
        neural = np.zeros_like(pop)
        mode = request.mode
        if base["uid"] and mode != "popularite":
            neural = scale(predict(self.model, self.catalog.arrays(candidates, base, base["uid"])))
            alpha = 1. if mode == "neuronal" else self.manifest[
                "alpha_deploiement" if mode == "validation" else "alpha_hybride"]
            scores = alpha*neural + (1-alpha)*semantic
        elif personalized and mode != "popularite":
            alpha = 0.
            scores = .75*semantic + .25*pop
        else:
            alpha = 0.
            scores = pop
        result = []
        for index in np.argsort(-scores, kind="stable")[:request.top]:
            item = candidates[index]
            why = reasons[index][:3] if alpha < 1 and mode != "popularite" else []
            if not why:
                text = ("Article populaire dans les achats récents" if not base["uid"] or mode == "popularite"
                        else "Score établi à partir des interactions d’achat observées")
                why = [{"text": text, "source": "population" if not base["uid"] or mode == "popularite"
                        else "historique", "contribution": None}]
            result.append({**self.catalog.articles[item], "score": round(float(scores[index]), 5),
                           "scores": {"neuronal": round(float(neural[index]), 5),
                                      "semantique": round(float(semantic[index]), 5)},
                           "reasons": why})
        return {"items": result, "mode": mode, "alpha": alpha, "model": self.manifest["modele"],
                "fallback": not personalized or mode == "popularite"}

    def observe(self, elapsed, fallback):
        with self.lock:
            self.stats["count"] += 1
            self.stats["sum"] += elapsed
            self.stats["fallback"] += int(fallback)
            for threshold in self.thresholds:
                self.stats[threshold] += int(elapsed <= threshold)

    def metrics(self):
        with self.lock:
            stats = self.stats.copy()
        prefix = "fashion_recommendation_seconds"
        buckets = [f'{prefix}_bucket{{le="{value}"}} {stats[value]}' for value in self.thresholds]
        return "\n".join([
            "# TYPE fashion_recommendation_seconds histogram", *buckets,
            f'{prefix}_bucket{{le="+Inf"}} {stats["count"]}',
            f'{prefix}_count {stats["count"]}', f'{prefix}_sum {stats["sum"]}',
            "# TYPE fashion_fallback_total counter", f'fashion_fallback_total {stats["fallback"]}',
            "# TYPE fashion_recommendation_errors_total counter",
            f'fashion_recommendation_errors_total {stats["errors"]}', "",
        ])


@asynccontextmanager
async def lifespan(app):
    app.state.engine = Recommender(os.environ.get("FASHION_RELEASE", "release"))
    yield


app = FastAPI(title="Vestiaire · moteur de recommandation", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "model": app.state.engine.manifest["modele"]}


@app.get("/meta")
def meta():
    engine = app.state.engine
    return {"profiles": [{"id": alias, "label": profile["label"], "size": profile["count"]}
                         for alias, profile in engine.profiles.items()],
            "filters": {key: sorted(engine.catalog.groups[key]) for key in ("group", "colour", "type")},
            "catalog_total": len(engine.catalog.articles), "model": engine.manifest["modele"]}


@app.get("/catalogue")
def catalogue(q: str = Query("", max_length=100), group: str = Query("", max_length=100),
              colour: str = Query("", max_length=100), offset: int = Query(0, ge=0),
              limit: int = Query(24, ge=1, le=60)):
    engine = app.state.engine
    query = q.strip().casefold()
    matching = []
    for item in engine.catalog_order:
        article = engine.catalog.articles[item]
        if ((not query or query in engine.search_labels[item] or query == item)
                and (not group or article["group"] == group)
                and (not colour or article["colour"] == colour)):
            matching.append(article)
    return {"items": matching[offset:offset+limit], "total": len(matching), "offset": offset}


@app.get("/articles/{item}")
def article(item: str):
    engine = app.state.engine
    if item not in engine.catalog.articles:
        raise HTTPException(404, "Article inconnu")
    return {"article": engine.catalog.articles[item], "similar": engine.similar(item)}


@app.post("/recommend")
def recommend(request: RecommendationRequest):
    engine = app.state.engine
    begin = perf_counter()
    try:
        result = engine.recommend(request)
    except Exception:
        with engine.lock:
            engine.stats["errors"] += 1
        raise
    engine.observe(perf_counter()-begin, result["fallback"])
    return result


@app.get("/report")
def report():
    return app.state.engine.report


@app.get("/metrics")
def metrics():
    return Response(app.state.engine.metrics(), media_type="text/plain; version=0.0.4")
