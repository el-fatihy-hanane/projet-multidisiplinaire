"""Caractéristiques et candidats construits à une date de coupure."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from operator import itemgetter
from pathlib import Path

import numpy as np
import pandas as pd

from .knowledge import WEIGHTS

FEATURES = ("log_activite_client", "recence_client", "log_popularite_3j", "log_popularite_7j",
            "affinite_type", "affinite_groupe", "affinite_couleur", "affinite_motif",
            "affinite_rayon", "deja_achete", "signal_coachat")


@dataclass
class History:
    rows: dict
    counts: Counter
    last: dict
    recent_items: dict

    def profile(self, user, articles, asof):
        rows = self.rows.get(user, ())
        votes = {key: defaultdict(float) for key in WEIGHTS}
        total = 0.0
        for day, item, quantity in rows:
            weight = min(quantity, 3) * 2 ** (-(asof-day)/4)
            total += weight
            for key in votes:
                votes[key][articles[item][key]] += weight
        return {
            "affinities": {key: {value: weight/total for value, weight in scores.items()}
                           for key, scores in votes.items()},
            "history": list(self.recent_items.get(user, ())),
            "seen": list(dict.fromkeys(row[1] for row in rows)),
            "count": self.counts.get(user, 0),
            "days_since": min(30, asof-self.last[user]) if user in self.last else 30,
        }


def load_prepared(directory):
    directory = Path(directory)
    articles = pd.read_parquet(directory / "articles_clean").sort_values("article_id")
    rows = articles.to_dict("records")
    transactions = pd.read_parquet(directory / "transactions_clean").drop(
        columns=["average_price", "channel_2_share"])
    transactions["day"] = pd.to_datetime(transactions.pop("date").astype(str)).to_numpy(
        dtype="datetime64[D]").astype("int64")
    transactions = transactions.sort_values(["day", "article_id", "customer_id"])
    if transactions.empty:
        raise ValueError("Aucune transaction dans la période de modélisation.")
    return rows, transactions


def make_snapshot(transactions, cutoff):
    purchases = transactions[transactions.day <= cutoff]
    rows = defaultdict(list)
    counts, pop3, pop7, pop_all = Counter(), Counter(), Counter(), Counter()
    last, recent, baskets = {}, defaultdict(list), defaultdict(list)
    for user, item, count, day in purchases[["customer_id", "article_id", "quantity", "day"]].itertuples(
        index=False, name=None
    ):
        rows[user].append((day, item, count))
        counts[user] += count
        last[user] = day
        recent[user].append(item)
        pop_all[item] += count
        if day > cutoff - 7:
            pop7[item] += count
            baskets[(user, day)].append(item)
        if day > cutoff - 3:
            pop3[item] += count
    peers = defaultdict(Counter)
    for basket in baskets.values():
        for first, second in combinations(sorted(set(basket))[:20], 2):
            peers[first][second] += 1
            peers[second][first] += 1
    return (History(rows, counts, last, {user: list(dict.fromkeys(items[::-1]))[:12]
                                         for user, items in recent.items()}),
            {"pop3": dict(pop3), "pop7": dict(pop7),
             "pop_order": sorted(pop_all, key=lambda item: (-pop7[item], -pop_all[item], item)),
             "peers": {item: dict(neighbours.most_common(12)) for item, neighbours in peers.items()}})


class Catalog:
    def __init__(self, articles, stats):
        self.articles = {row["article_id"]: row for row in articles}
        self.item_ids = {item: i+1 for i, item in enumerate(self.articles)}
        self.stats = stats
        self.warm = set(stats["pop_order"])
        self.groups = {}
        self.cold_groups = {}
        self.feature_categories = []
        for key in ("type", "group", "colour"):
            values = sorted({row[key] for row in articles})
            self.feature_categories.append({value: i+1 for i, value in enumerate(values)})
        for key in WEIGHTS:
            lookup = defaultdict(list)
            for item in self.articles:
                lookup[self.articles[item][key]].append(item)
            for items in lookup.values():
                items.sort(key=lambda item: (-stats["pop7"].get(item, 0), item))
            self.groups[key] = lookup
            self.cold_groups[key] = {value: [item for item in items if item not in self.warm][:4]
                                     for value, items in lookup.items()}
        self.pop_order = stats["pop_order"]

    def candidates(self, profile, limit=72, explicit=None):
        explicit = explicit or {}
        channels = [self.pop_order]
        preferred = []
        for key in ("type", "group", "colour"):
            values = sorted(profile["affinities"].get(key, {}).items(), key=itemgetter(1), reverse=True)
            for value in list(explicit.get(key, ()))[:4] + [key for key, _ in values[:2]]:
                items = self.groups[key].get(value, ())
                preferred.extend(items[:8])
                preferred.extend(self.cold_groups[key].get(value, ())[:2])
        channels.append(preferred)
        channels.append([candidate for item in profile["history"][:6]
                         for candidate in self.stats["peers"].get(item, {})])
        channels.append(profile["history"])
        seen, selected = set(), []
        iterators = [iter(channel) for channel in channels]
        while iterators and len(selected) < limit:
            remaining = []
            for iterator in iterators:
                for item in iterator:
                    if item not in seen:
                        seen.add(item)
                        selected.append(item)
                        remaining.append(iterator)
                        break
                if len(selected) == limit:
                    break
            iterators = remaining
        return selected

    def arrays(self, items, profile, uid):
        peers = Counter()
        for previous in profile["history"][:6]:
            peers.update(self.stats["peers"].get(previous, {}))
        seen = set(profile["seen"])
        x, categories = [], []
        affinities = profile["affinities"]
        for item in items:
            article = self.articles[item]
            x.append([np.log1p(profile["count"])/5, profile["days_since"]/30,
                      np.log1p(self.stats["pop3"].get(item, 0))/8,
                      np.log1p(self.stats["pop7"].get(item, 0))/8,
                      *[affinities.get(key, {}).get(article[key], 0) for key in WEIGHTS],
                      float(item in seen), np.log1p(peers[item])/5])
            categories.append([lookup[article[key]]
                               for key, lookup in zip(("type", "group", "colour"), self.feature_categories)])
        profile_categories = []
        for key, lookup in zip(("type", "group", "colour"), self.feature_categories):
            votes = affinities.get(key, {})
            profile_categories.append(lookup.get(max(votes, key=votes.get), 0) if votes else 0)
        return {
            "ucat": np.tile(np.asarray(profile_categories, dtype="int32"), (len(items), 1)),
            "uid": np.full((len(items),), uid, dtype="int32"),
            "iid": np.asarray([self.item_ids[item] if item in self.warm else 0 for item in items], dtype="int32"),
            "cat": np.asarray(categories, dtype="int32").reshape(-1, 3),
            "numeric": np.asarray(x, dtype="float32").reshape(-1, len(FEATURES)),
        }


def targets(transactions, start, end):
    rows = transactions[(transactions.day >= start) & (transactions.day <= end)]
    relevant = defaultdict(set)
    for user, item in rows[["customer_id", "article_id"]].itertuples(index=False, name=None):
        relevant[user].add(item)
    return relevant


def make_training(rows, transactions, cutoffs, end, users, seed, max_positives=45000):
    rng = np.random.default_rng(seed)
    all_x, all_y = [], []
    for cutoff in cutoffs:
        history, stats = make_snapshot(transactions, cutoff)
        catalog = Catalog(rows, stats)
        labels = targets(transactions, cutoff+1, min(cutoff+3, end))
        ids = [user for user in labels if user in history.rows]
        rng.shuffle(ids)
        positives = 0
        popular = catalog.pop_order[:1500]
        for user in ids:
            profile = history.profile(user, catalog.articles, cutoff)
            positive = sorted(labels[user])
            pool = [item for item in catalog.candidates(profile, 35) if item not in labels[user]]
            pool += [popular[index] for index in rng.integers(0, len(popular), size=8)
                     if popular[index] not in labels[user]]
            if not pool:
                continue
            negative = rng.choice(list(dict.fromkeys(pool)), size=min(len(set(pool)), 3*len(positive)),
                                  replace=False).tolist()
            uid = users[user] if rng.random() > .04 else 0
            all_x.append(catalog.arrays(positive+negative, profile, uid))
            all_y.extend([1.0]*len(positive) + [0.0]*len(negative))
            positives += len(positive)
            if positives >= max_positives:
                break
    if not all_x:
        raise ValueError("Impossible de former des exemples. Vérifier les dates et la récurrence des clients.")
    return {key: np.concatenate([part[key] for part in all_x]) for key in all_x[0]}, np.array(all_y, dtype="float32")
