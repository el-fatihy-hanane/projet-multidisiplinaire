# Guide utilisateur

1. Ouvrir http://localhost:3000 après le démarrage décrit dans le README.
2. Dans **Pour vous**, sélectionner **Profil historique 1**. Les profils sont des alias de démonstration.
3. Ouvrir **Pourquoi cet article ?** pour consulter les critères associés au score. Ouvrir la fiche en cliquant sur le nom ou sur l’aplat de couleur.
4. Aller dans **Catalogue** pour rechercher un nom, un type ou une couleur. On peut combiner les filtres de famille et de couleur, puis parcourir les pages. Les articles similaires reposent sur un index TF-IDF de noms, types et descriptions.
5. Choisir **Nouveau profil**, ouvrir **Préférences**, ajouter jusqu’à quatre choix dans chaque famille d’attributs, puis enregistrer. Revenir à **Pour vous**.
6. Cliquer sur **J’aime** pour injecter les caractéristiques de l’article dans les préférences de recommandation. **Pas pour moi** retire l’article de la sélection de ce profil. Cliquer à nouveau sur le même retour dans le catalogue permet de l’annuler.
7. Dans **Résultats**, choisir la période et le segment. La configuration validée correspond au poids qui a maximisé NDCG@12 en validation. Le mode hybride conserve une contribution des deux sources, afin qu’on puisse comparer les comportements.
