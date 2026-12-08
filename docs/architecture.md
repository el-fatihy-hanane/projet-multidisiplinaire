# Architecture et protocole expérimental

## Données et apprentissage

1. `fashion/data.py` valide les schémas, contrôle les clés, applique les jointures et écrit les dimensions et les interactions journalières en Parquet.
2. `fashion/features.py` forme un instantané par date de coupure. L’activité, le dernier achat, les affinités, les popularités à 3 et 7 jours et les co-achats sont calculés à partir du passé. Un co-achat associe des articles distincts achetés le même jour par un même profil. On garde au plus 20 articles par panier journalier et les 12 liens les plus fréquents pour une ancre.
3. La génération des candidats combine la popularité, des groupes d’attributs, les co-achats et l’historique récent. Elle accorde une place aux articles sans historique dans les catégories préférées. Les candidats restent communs à chaque système au moment de l’évaluation.
4. `fashion/models.py` définit trois architectures Keras. L’entraînement utilise des exemples binaires avec achats futurs observés et négatifs échantillonnés, trois époques par défaut, lots de 1 024, Adam et entropie croisée binaire. Le modèle DeuxTours utilise un produit scalaire normalisé entre les deux représentations et s’applique au reclassement des candidats.
5. `fashion/experiment.py` utilise jusqu’à cinq dates de coupure pour former les exemples. Il compare les modèles sur la validation, sélectionne les poids du mélange, réentraîne le gagnant jusqu’à la fin de validation, puis évalue le test retenu.

## Connaissances et explications

Le schéma OWL et les deux requêtes SPARQL se trouvent dans `kg/`. En production locale, l’inférence dans `fashion/knowledge.py` calcule les règles d’affinité et les degrés flous directement sur une représentation des faits en mémoire. Cette même représentation alimente l’export RDF. Les préférences issues des achats pondèrent la récence et les quantités. Les critères sont combinés avec un poids par attribut. Le poids du degré moyen est de 0,30, celui du degré élevé de 1. Le moteur garde l’attribut, la valeur et la contribution ayant servi à chaque explication.

Le graphe complet livré contient le catalogue et six profils de démonstration désignés par des alias de projet. Les valeurs brutes des identifiants clients restent dans les sources privées et les fichiers intermédiaires locaux. Les préférences choisies dans la démo sont persistées par profil et session dans la base.

## Service en ligne

React appelle l’API Node.js. L’API transmet le profil, l’état des préférences et les retours au service FastAPI. Celui-ci génère les candidats, charge le modèle Keras, attribue les scores, applique les exclusions puis renvoie jusqu’à 12 articles et leurs explications. PostgreSQL persiste les interactions dans Docker Compose. Le mode local propose SQLite. Le moteur publie ses métriques sur le réseau interne, via `/metrics`.
