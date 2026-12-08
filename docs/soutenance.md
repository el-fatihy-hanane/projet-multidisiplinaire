# Trame de soutenance · 7 minutes

| Temps | À présenter | Manipulation ou preuve |
|---|---|---|
| 0:00–0:45 | Recommandation de vêtements à partir d’achats implicites. | Montrer les trois sources et la fenêtre de 15 jours. |
| 0:45–1:45 | Qualité des données, Spark et caractéristiques à date de coupure. | Ouvrir les tableaux des notebooks 01 et 02. Expliquer pourquoi les achats futurs servent de cibles. |
| 1:45–2:40 | NCF, DeepFM et deux tours. | Montrer la comparaison des modèles en validation sur le même ensemble de candidats. |
| 2:40–3:30 | OWL, SPARQL, affinités et logique floue. | Montrer une relation article–couleur dans Protégé, puis la contribution d’un critère. |
| 3:30–5:15 | Démonstration de Vestiaire. | Ouvrir un profil historique et une explication. Passer au nouveau profil, choisir une couleur, refuser un article et observer le prochain Top 12. |
| 5:15–6:20 | Résultats de test et limites. | Comparer neuronal, hybride et graphe seul dans « Résultats ». Expliquer la récupération des candidats et le démarrage à froid. |
| 6:20–7:00 | Reproductibilité. | Montrer le dossier de la version, MLflow et le processus de remplacement du CSV. |

**Question possible** — Pourquoi le graphe seul peut-il atteindre un meilleur NDCG que l’hybride ? Sur cette courte période, les affinités déduites et les achats répétés donnent un signal de classement fort. Le résultat est propre au découpage utilisé et mérite une évaluation sur un historique plus long.

**Question possible** — Pourquoi le score des articles sans historique est-il nul ? Dans le test réalisé, les achats futurs de ces articles n’ont pas été retrouvés à l’étape de récupération. Améliorer le classement seul ne peut donc pas les récupérer. Une autre source de candidats et des dates d’entrée au catalogue permettraient de tester des parcours de découverte plus complets.
