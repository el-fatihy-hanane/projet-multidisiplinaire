"""Ontologie OWL, graphe RDF et logique floue pour le classement."""
import argparse
from pathlib import Path
from urllib.parse import quote

from rdflib import Graph, Literal, Namespace, RDF, RDFS, OWL, URIRef

F = Namespace("https://fashion.example/ontology#")
ATTRIBUTES = {"type": "TypeProduit", "group": "GroupeVetement", "colour": "Couleur",
              "pattern": "Motif", "department": "Rayon"}
WEIGHTS = {"type": .36, "group": .23, "colour": .19, "pattern": .12, "department": .10}
LABELS = {"type": "Type d’article", "group": "Groupe", "colour": "Couleur",
          "pattern": "Motif", "department": "Rayon"}


def uri(kind, value):
    return URIRef(str(F) + kind + "/" + quote(str(value), safe=""))


def memberships(value):
    value = min(1.0, max(0.0, value))
    return {"faible": max(0.0, 1 - 2*value),
            "moyen": 1 - abs(2*value - 1),
            "élevé": max(0.0, 2*value - 1)}


def score(article, affinities, explicit=None):
    explicit = explicit or {}
    total, reasons = 0.0, []
    for key, weight in WEIGHTS.items():
        value = article[key]
        raw = affinities.get(key, {}).get(value, 0.0)
        chosen = value in explicit.get(key, ())
        if not chosen and not raw:
            continue
        degrees = memberships(1.0 if chosen else raw)
        contribution = weight * (.30*degrees["moyen"] + degrees["élevé"])
        relation = "préférence choisie" if chosen else "préférence déduite des achats"
        reasons.append({"attribute": key, "value": value, "source": relation, "degrees": degrees,
                        "contribution": round(contribution, 5),
                        "text": f"{LABELS[key]} correspondant à une {relation} · {value}"})
        total += contribution
    return total, sorted(reasons, key=lambda reason: reason["contribution"], reverse=True)


def ontology():
    graph = Graph()
    graph.bind("mode", F)
    graph.add((URIRef("https://fashion.example/ontology"), RDF.type, OWL.Ontology))
    for name in ["Client", "Article", "Preference", *ATTRIBUTES.values()]:
        graph.add((F[name], RDF.type, OWL.Class))
    properties = {"achat": ("Client", "Article"), "prefere": ("Client", "Preference"),
                  "critere": ("Preference", "Thing"),
                  **{f"a_{k}": ("Article", v) for k, v in ATTRIBUTES.items()}}
    for name, (domain, target) in properties.items():
        graph.add((F[name], RDF.type, OWL.ObjectProperty))
        graph.add((F[name], RDFS.domain, F[domain]))
        graph.add((F[name], RDFS.range, OWL.Thing if target == "Thing" else F[target]))
    for name in ("faible", "moyen", "eleve"):
        graph.add((F[name], RDF.type, OWL.DatatypeProperty))
        graph.add((F[name], RDFS.domain, F.Preference))
    return graph


def write_graph(articles, directory, profiles=None):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    schema = ontology()
    schema.serialize(directory / "mode.owl", format="xml")
    graph = ontology()
    for article in articles:
        item = uri("article", article["article_id"])
        graph.add((item, RDF.type, F.Article))
        graph.add((item, RDFS.label, Literal(article["name"], lang="fr")))
        for key, cls in ATTRIBUTES.items():
            value = article[key]
            obj = uri(key, value)
            graph.add((item, F[f"a_{key}"], obj))
            graph.add((obj, RDF.type, F[cls]))
            graph.add((obj, RDFS.label, Literal(value)))
    for alias, profile in (profiles or {}).items():
        customer = uri("client", alias)
        graph.add((customer, RDF.type, F.Client))
        for article in profile["history"]:
            graph.add((customer, F.achat, uri("article", article)))
        for key, values in profile["affinities"].items():
            for value, strength in values.items():
                preference = uri("preference", f"{alias}/{key}/{value}")
                graph.add((preference, RDF.type, F.Preference))
                graph.add((customer, F.prefere, preference))
                graph.add((preference, F.critere, uri(key, value)))
                for name, degree in memberships(strength).items():
                    graph.add((preference, F["eleve" if name == "élevé" else name], Literal(degree)))
    graph.serialize(directory / "catalogue.ttl", format="turtle")
    return len(graph)


if __name__ == "__main__":
    import gzip
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", default="release/bundle.json.gz")
    parser.add_argument("--output", default="runs/knowledge")
    args = parser.parse_args()
    with gzip.open(args.bundle, "rt", encoding="utf-8") as handle:
        data = json.load(handle)
    print(f"{write_graph(data['articles'], args.output, data['profiles']):,} triplets RDF")
