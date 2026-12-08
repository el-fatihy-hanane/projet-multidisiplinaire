# Publier le code sur GitHub

Le ZIP de remise contient `git/Vestiaire_code.bundle`. Ce fichier contient la branche `main`, ses commits et tous ses fichiers suivis. Le ZIP de données, les tables dérivées et les poids du modèle restent dans le projet local de démonstration.

Pour publier le code depuis un compte disposant d’un accès en écriture :

```bash
git clone -b main git/Vestiaire_code.bundle vestiaire-github
git -C vestiaire-github remote set-url origin https://github.com/el-fatihy-hanane/projet-multidisiplinaire.git
git -C vestiaire-github push -u origin main
```

Exécuter ces commandes depuis le dossier extrait du ZIP. Sur un dépôt distant ayant déjà reçu des commits indépendants, intégrer l’historique distant avant le push.
