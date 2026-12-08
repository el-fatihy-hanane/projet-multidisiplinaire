# Vestiaire · recommandation de vêtements H&M

Projet multidisciplinaire de l’ENSA Khouribga. Vestiaire propose des recommandations à partir de signaux d’achat, de caractéristiques du catalogue et de préférences explicites. Le projet couvre PySpark, trois modèles TensorFlow/Keras, OWL/RDF, React et Node.js et le cycle DevOps/MLOps.

## Démarrer la démonstration

Le ZIP de remise comprend le dossier `release/` avec le modèle déjà entraîné, le catalogue d’inférence, le graphe et les mesures. Le dépôt source peut générer ce dossier à partir de ton archive.

```bash
docker compose up -d --build --wait
```

Ouvrir **http://localhost:3000**. Choisir un profil historique pour explorer les explications, ou **Nouveau profil** pour saisir des préférences. Les modes Hybride, Neuronal, Popularité et Configuration validée sont disponibles dans « Pour vous ». L’onglet « Résultats » affiche les mesures calculées.

Lancement local sans Docker, avec **Python 3.12** et **Node.js 24** :

```bash
python -m pip install -r requirements-service.txt
npm ci --prefix api
npm ci --prefix web
npm run build --prefix web
# Terminal 1, depuis la racine
python -m uvicorn fashion.service:app --host 127.0.0.1 --port 8000
# Terminal 2, entrer d’abord dans api/
cd api
npm start
```

L’API locale utilise SQLite. Docker Compose configure PostgreSQL. Le navigateur accède à React et aux routes `/api` depuis le même port. Le guide utilisateur détaille les parcours dans [docs/guide-utilisateur.md](docs/guide-utilisateur.md).

## Jupyter et changement de dataset

1. Créer `data/` puis y placer ton ZIP sous le nom **`Data_raw.zip`**. On accepte aussi un chemin personnalisé ou un dossier contenant exactement les trois fichiers attendus : `articles.csv`, `customers.csv` et `transactions_train.csv`.
2. Installer **Python 3.12**, **Java 17 ou 21**, puis exécuter `python -m pip install -r requirements.txt`. Si nécessaire, régler `JAVA_HOME` sur le JDK installé.
3. Lancer `jupyter lab` à la racine et ouvrir les notebooks dans l’ordre. Les explications, contrôles et interprétations sont rédigés en français.

| Notebook | Contenu |
| --- | --- |
| [01 · Nettoyage Spark](notebooks/01_nettoyage_spark.ipynb) | Ingestion, contrôle des clés et des valeurs, agrégation et Parquet |
| [02 · Variables et fenêtres](notebooks/02_variables_et_decoupage.ipynb) | Profilage chronologique et exemples de features calculées à la coupure |
| [03 · Connaissances](notebooks/03_ontologie_et_logique_floue.ipynb) | OWL, RDF, SPARQL, inférence et logique floue |
| [04 · Modèles et MLflow](notebooks/04_modeles_et_mlflow.ipynb) | NCF, DeepFM, DeuxTours, baselines et comparaison |
| [05 · Hybride et évaluation](notebooks/05_hybride_et_evaluation.ipynb) | Choix du mélange, test chronologique et analyse des segments |
| [06 · Démonstration](notebooks/06_demo_et_exploitabilite.ipynb) | Explication, préférences, retours et déploiement |

Pour remplacer l’échantillon, **remplacer `transactions_train.csv` dans le ZIP** en conservant le nom et l’en-tête, puis exécuter :

```bash
python -m scripts.notebooks --rebuild
```

Les dates de découpage s’ajustent automatiquement à la dernière date du fichier. Les six dernières journées calendaires sont divisées en trois jours de validation et trois jours de test. Par défaut, Spark lit et contrôle toute la source, puis utilise les **60 derniers jours** pour la modélisation et plafonne l’échantillonnage des positifs d’entraînement par coupure.

Pour ouvrir un lot séparé, par exemple avec les CSV du dataset complet déjà extraits :

```bash
python -m scripts.retrain --source /chemin/vers/les/csv --version hm-complet
```

Passer `--history-days 0` pour utiliser tout l’historique comme période de modélisation. Prévoir davantage de RAM, d’espace et de temps avec le fichier intégral. Le traitement distribué et la préparation se font dans Spark. L’entraînement TensorFlow et les agrégats finaux de modélisation utilisent la mémoire de la machine d’entraînement. Si Jupyter ne peut pas ouvrir ses sockets, `python -m scripts.notebooks --in-process --rebuild` exécute les mêmes cellules avec IPython.

## Évaluation et limites

Sur l’archive fournie, le test couvre le **20–22 septembre 2020**. Les expériences comparent les systèmes sur les mêmes candidats. On retient le meilleur modèle neuronal en validation, puis on évalue séparément le modèle seul, le graphe et l’approche hybride. Le notebook 05 et le rapport expliquent les écarts obtenus. Les fiches du catalogue utilisent les données textuelles et les couleurs, car l’archive ne fournit pas d’images.

- [Protocole et architecture](docs/architecture.md)
- [Exploitation et réentraînement](docs/exploitation.md)
- [Scénario de soutenance](docs/soutenance.md)
- [Références](docs/references.md)

## Commandes de vérification

```bash
python -m unittest discover -s tests -v
npm test --prefix api
bash scripts/smoke.sh
```

Le test HTTP démarre Node.js et le service Python avec le modèle de démonstration. Il vérifie catalogue, profils, préférences, refus, isolation de session, détails, explications et résultats.
