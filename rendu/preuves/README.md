# Preuves de recette

Ces fichiers proviennent d’une exécution isolée des deux lots fictifs, d’une relance du lot 2 et d’un échec provoqué avec un lot 3 incomplet. Les résultats détaillés et les commandes de reproduction sont dans le [guide de recette](../recette.md#résultats-observés).

| Fichier | Ce qu’il permet de vérifier |
| --- | --- |
| [Journal ETL](etl_log.csv) | Les statuts `ok`, `skip` et `error`, les volumes et les étapes Airflow. Les chemins absolus ont été ramenés à des chemins relatifs. Le journal contient des métadonnées de traitement. |
| [Extrait des rejets](rejets.csv) | Le fichier d’origine, le numéro de ligne et le motif de quatre rejets contrôlés. |
| [Alerte capturée](slack.json) | Le message effectivement reçu par le simulateur local, avec le DAG, la tâche et l’exécution. |
| [Tableau de bord HTML](sla.html) | Les SLI observés face à leurs cibles. Télécharger le fichier et l’ouvrir dans un navigateur. L’échec volontaire est inclus dans le taux de réussite du journal. |
