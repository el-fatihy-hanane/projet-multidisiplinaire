# Vérifications de la remise

- Les six notebooks Jupyter ont été exécutés, du nettoyage à la recommandation. Ils contiennent leurs sorties et des explications en français.
- PySpark a traité 500 000 achats. La reproduction du pipeline depuis les notebooks a donné le même fichier de métriques de test.
- Les tests de préparation et de logique floue, le test de stockage Node.js, la compilation React et le parcours HTTP ont réussi.
- Le parcours HTTP a fonctionné avec SQLite et avec PostgreSQL 16. Les scénarios testés couvrent l’historique, un nouveau profil, ses préférences, le retrait d’un article, l’isolation des profils, le catalogue et les rapports.
- Chromium a vérifié la navigation, les explications, une fiche produit, les préférences et les résultats, ainsi que l’absence de débordement horizontal dans une vue mobile de 390 px.
- La configuration Docker Compose et les workflows GitHub Actions ont été vérifiés en tant que fichiers YAML. Leur exécution sur un hôte Docker et un déploiement distant restent à vérifier dans l’environnement de destination.
