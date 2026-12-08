"""Entraîner, sélectionner et évaluer les modèles sur des fenêtres temporelles."""
import argparse
from collections import defaultdict
from datetime import date
import gzip
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter

import mlflow
import numpy as np
import pandas as pd

from .features import Catalog, load_prepared, make_snapshot, make_training, targets
from .knowledge import score as knowledge_score
from .models import MODELS, build, keras, predict, scale, train

K = 12
DISCOUNTS = 1/np.log2(np.arange(2, K+2))


def iso(day):
    return date.fromordinal(int(day) + date(1970, 1, 1).toordinal()).isoformat()


def cutoffs(start, stop):
    return [int(x) for x in np.unique(np.linspace(start+2, stop-3, min(5, stop-start-4), dtype=int))]


def memberships_at(catalog, items, profile):
    return np.asarray([knowledge_score(catalog.articles[item], profile["affinities"])[0]
                       for item in items], dtype="float32")


def evaluation_data(catalog, history, labels, cutoff, users, candidates):
    chunks, cases = [], []
    offset = 0
    for user, desired in labels.items():
        profile = history.profile(user, catalog.articles, cutoff)
        items = catalog.candidates(profile, candidates)
        if not items:
            continue
        warm_user = bool(profile["count"])
        start = offset
        offset += len(items) if warm_user else 0
        if warm_user:
            arrays = catalog.arrays(items, profile, users.get(user, 0))
            chunks.append(arrays)
            semantic = memberships_at(catalog, items, profile)
            content = (.55*arrays["numeric"][:, 4] + .20*arrays["numeric"][:, 6]
                       + .25*arrays["numeric"][:, -1])
        else:
            semantic = np.zeros(len(items), dtype="float32")
            content = semantic
        rank = catalog.stats["pop7"]
        popularity = np.asarray([rank.get(item, 0) for item in items], dtype="float32")
        cases.append((items, desired, desired-catalog.warm, slice(start, offset),
                      popularity, content, semantic, warm_user))
    arrays = {key: np.concatenate([chunk[key] for chunk in chunks])
              for key in chunks[0]} if chunks else {}
    return arrays, cases


def aggregate(cases, scores, method, catalog_size, alpha=None):
    stats = defaultdict(lambda: [0, 0., 0., 0, set()])
    for items, desired, new_items, bounds, popularity, content, semantic, warm_user in cases:
        point = popularity
        if warm_user:
            if method == "Contenu + co-achats":
                point = content
            elif method == "Graphe seul":
                point = semantic
            elif scores is not None:
                point = scores[bounds]
                if alpha is not None:
                    point = alpha*scale(point) + (1-alpha)*scale(semantic)
        ordering = np.argsort(-point, kind="stable")[:K]
        predicted = [items[index] for index in ordering]
        cohorts = [("tous", desired), ("connus" if warm_user else "nouveaux", desired)]
        if new_items:
            cohorts.append(("articles_sans_historique", new_items))
        for label, relevant in cohorts:
            hit = np.fromiter((item in relevant for item in predicted), bool, count=len(predicted))
            aggregate_row = stats[label]
            aggregate_row[0] += 1
            aggregate_row[1] += float(np.dot(hit, DISCOUNTS[:len(hit)])) / float(
                DISCOUNTS[:min(K, len(relevant))].sum())
            aggregate_row[2] += int(hit.sum()) / len(relevant)
            aggregate_row[3] += len(relevant.intersection(items)) / len(relevant)
            aggregate_row[4].update(predicted)
    return [
        {"modele": method, "segment": segment, "profils": count,
         "ndcg12": round(ndcg/count, 8), "recall12": round(recall/count, 8),
         "rappel_candidats": round(retrieval/count, 8), "couverture": round(len(recommended)/catalog_size, 8)}
        for segment, (count, ndcg, recall, retrieval, recommended) in stats.items()
    ]


def user_map(history):
    return {user: i+1 for i, user in enumerate(sorted(history.rows))}


def result_for(metrics, segment="connus"):
    return next((row for row in metrics if row["segment"] == segment),
                next(row for row in metrics if row["segment"] == "tous"))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def run(prepared, output, release, epochs=3, seed=42, candidates=72, max_positives=30000):
    output, release = Path(output).resolve(), Path(release).resolve()
    output.mkdir(parents=True, exist_ok=True)
    release.mkdir(parents=True, exist_ok=True)
    keras.utils.set_random_seed(seed)
    rows, transactions = load_prepared(prepared)
    start, last = int(transactions.day.min()), int(transactions.day.max())
    validation_end, fit_end = last-3, last-6
    if fit_end-start < 5:
        raise ValueError("La fenêtre doit couvrir au moins douze jours calendaires.")
    quality = json.loads((Path(prepared) / "quality.json").read_text(encoding="utf-8"))
    manifest = {
        "train": [iso(start), iso(fit_end)],
        "validation": [iso(fit_end+1), iso(validation_end)],
        "test": [iso(validation_end+1), iso(last)],
        "achats": {name: int(transactions.loc[transactions.day.between(first, final), "quantity"].sum())
                   for name, first, final in (("train", start, fit_end), ("validation", fit_end+1, validation_end),
                                              ("test", validation_end+1, last))},
        "epochs": epochs, "seed": seed, "candidats_max": candidates, "max_positifs_par_coupure": max_positives,
        "quantites": quality,
    }
    mlflow.set_tracking_uri(f"sqlite:///{output / 'mlflow.db'}")
    mlflow.set_experiment("H&M · Recommandation explicable")
    history, stats = make_snapshot(transactions, fit_end)
    users = user_map(history)
    catalog = Catalog(rows, stats)
    sizes = [len(lookup) for lookup in catalog.feature_categories]
    x, y = make_training(rows, transactions, cutoffs(start, fit_end), fit_end, users, seed, max_positives)
    dev, cases = evaluation_data(catalog, history, targets(transactions, fit_end+1, validation_end),
                                 fit_end, users, candidates)
    print(f"Validation : {len(y):,} exemples, {len(cases):,} profils", flush=True)
    validation = []
    for name in ["Popularité récente", "Contenu + co-achats", "Graphe seul"]:
        validation.extend(aggregate(cases, None, name, len(rows)))
    comparisons = {}
    for name in MODELS:
        with mlflow.start_run(run_name=f"validation-{name}"):
            begin = perf_counter()
            model = build(name, len(users), len(rows), sizes)
            losses = train(model, x, y, epochs, seed)
            model.save(output / f"{name}.keras")
            scores = predict(model, dev) if dev else np.empty(0)
            elapsed = perf_counter()-begin
            summary = aggregate(cases, scores, name, len(rows))
            validation.extend(summary)
            main = result_for(summary)
            comparisons[name] = (main["ndcg12"], main["recall12"], -model.count_params(), scores)
            mlflow.log_params({"architecture": name, "epochs": epochs, "seed": seed,
                               "training_examples": len(y), "candidate_budget": candidates, "parameters": model.count_params()})
            mlflow.log_metrics({"ndcg12": main["ndcg12"], "recall12": main["recall12"], "elapsed_s": elapsed})
            for index, loss in enumerate(losses):
                mlflow.log_metric("binary_crossentropy", loss, step=index)
            mlflow.log_artifact(str(output / f"{name}.keras"))
            print(name, main, f"{elapsed:.1f}s", flush=True)
    selected = max(comparisons, key=lambda name: comparisons[name][:3])
    alternatives = []
    for alpha in (.0, .25, .5, .75, 1.0):
        entry = aggregate(cases, comparisons[selected][3], f"Hybride {alpha:g}", len(rows), alpha)
        alternatives.append((alpha, entry))
        validation.extend(entry)
    eligible = [entry for entry in alternatives if 0 < entry[0] < 1]
    hybrid_alpha, _ = max(eligible, key=lambda entry: (
        result_for(entry[1])["ndcg12"], result_for(entry[1])["recall12"]))
    selected_alpha, _ = max(alternatives, key=lambda entry: (
        result_for(entry[1])["ndcg12"], result_for(entry[1])["recall12"], entry[0]))
    manifest.update(modele=selected, alpha_hybride=hybrid_alpha, alpha_deploiement=selected_alpha)
    pd.DataFrame(validation).to_csv(output / "validation.csv", index=False)

    del history, stats, catalog, users, x, y, dev, cases, comparisons
    history, stats = make_snapshot(transactions, validation_end)
    users, catalog = user_map(history), Catalog(rows, stats)
    x, y = make_training(rows, transactions, cutoffs(start, validation_end), validation_end,
                         users, seed, max_positives)
    model = build(selected, len(users), len(rows), sizes)
    losses = train(model, x, y, epochs, seed)
    dev, cases = evaluation_data(catalog, history, targets(transactions, validation_end+1, last),
                                 validation_end, users, candidates)
    scores = predict(model, dev) if dev else np.empty(0)
    test = []
    for name in ["Popularité récente", "Contenu + co-achats", "Graphe seul"]:
        test.extend(aggregate(cases, None, name, len(rows)))
    test.extend(aggregate(cases, scores, selected, len(rows)))
    test.extend(aggregate(cases, scores, "Hybride", len(rows), hybrid_alpha))
    test.extend(aggregate(cases, scores, "Configuration validée", len(rows), selected_alpha))
    pd.DataFrame(test).to_csv(output / "test.csv", index=False)
    write_json(output / "manifest.json", manifest)
    inference_model = keras.Model(model.input, model.output, name=model.name)
    with TemporaryDirectory(dir=release) as temporary:
        checkpoint = Path(temporary) / "model.keras"
        inference_model.save(checkpoint)
        checkpoint.replace(release / "model.keras")
    for filename in ("validation.csv", "test.csv", "manifest.json"):
        shutil.copyfile(output / filename, release / filename)
    # Alias purement locaux. Aucun identifiant client H&M ne figure dans la distribution.
    ordered = sorted(history.counts, key=lambda user: (-history.counts[user], users[user]))
    options = [ordered[round((len(ordered)-1)*fraction)] for fraction in (.0004, .001, .005, .02, .075, .24)]
    profiles = {f"profil-{index}": {**history.profile(user, catalog.articles, validation_end),
                                    "uid": users[user], "label": f"Profil historique {index}"}
                for index, user in enumerate(dict.fromkeys(options), 1)}
    with TemporaryDirectory(dir=release) as temporary:
        bundle = Path(temporary) / "bundle.json.gz"
        with gzip.open(bundle, "wt", encoding="utf-8") as handle:
            json.dump({"articles": rows, "stats": stats, "profiles": profiles, "manifest": manifest},
                      handle, ensure_ascii=False, separators=(",", ":"))
        bundle.replace(release / "bundle.json.gz")
    with mlflow.start_run(run_name=f"test-{selected}"):
        mlflow.log_params({"architecture": selected, "alpha_hybride": hybrid_alpha,
                           "alpha_deploiement": selected_alpha, "epochs": epochs})
        for name in ("Hybride", "Configuration validée", selected):
            summary = result_for([row for row in test if row["modele"] == name])
            mlflow.log_metric(f"ndcg12_{name.replace(' ', '_').replace('é', 'e')}", summary["ndcg12"])
        for filename in ("validation.csv", "test.csv", "manifest.json", "model.keras"):
            mlflow.log_artifact(str(release / filename))
        for index, loss in enumerate(losses):
            mlflow.log_metric("binary_crossentropy", loss, step=index)
    print(json.dumps(manifest, ensure_ascii=False, indent=2), flush=True)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared", default="runs/prepared")
    parser.add_argument("--output", default="runs/experiments")
    parser.add_argument("--release", default="release")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--candidates", type=int, default=72)
    parser.add_argument("--max-positives", type=int, default=30000)
    args = parser.parse_args()
    if min(args.epochs, args.candidates, args.max_positives) < 1:
        parser.error("Les paramètres de taille doivent être strictement positifs.")
    run(args.prepared, args.output, args.release, args.epochs, args.seed, args.candidates, args.max_positives)
