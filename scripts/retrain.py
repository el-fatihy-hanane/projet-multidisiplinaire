"""Préparer une nouvelle version sans écraser la version courante."""
import argparse
import hashlib
import json
from pathlib import Path

from fashion.data import run as etl


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--history-days", type=int, default=60)
    parser.add_argument("--epochs", type=int, default=3)
    args = parser.parse_args()
    if not args.version.isascii() or not args.version.replace("-", "").replace("_", "").isalnum():
        parser.error("Version attendue : caractères alphanumériques, tirets ou underscores.")
    if args.history_days < 0 or args.epochs < 1:
        parser.error("Vérifier la durée d'historique et les époques.")
    root = Path("runs") / args.version
    if root.exists():
        parser.error("Cette version existe déjà. Choisir un nouvel identifiant.")
    etl(args.source, root / "prepared", args.history_days)
    # Importer TensorFlow après l'arrêt de Spark.
    from fashion.experiment import run
    release = root / "release"
    result = run(root / "prepared", root / "experiments", release, args.epochs)
    files = {}
    for path in release.iterdir():
        with path.open("rb") as stream:
            files[path.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    print(json.dumps({"candidate": str(release), "test": result["test"], "sha256": files}, indent=2))
    print("Comparer les versions sur une même fenêtre de test avant de changer le modèle actif.")


if __name__ == "__main__":
    main()
