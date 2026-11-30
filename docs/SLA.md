# NovaShop — Engagements et indicateurs de service

Le **SLA** est l’engagement annoncé à l’équipe qui exploite les données. Pour cet exercice, NovaShop s’engage à respecter les cibles ci-dessous et à signaler les écarts dans le tableau de bord. Lorsqu’une cible est dépassée, l’équipe consulte le journal, identifie la cause et régénère le rapport après correction. Un **SLO** fixe le résultat attendu, par exemple un taux de réussite d’au moins 99 %. Le **SLI** est la valeur observée, par exemple 98 % sur les 30 derniers jours.

| SLI | Source et formule | Fenêtre | SLO |
| --- | --- | --- | --- |
| Réussite des traitements par fichier | Journal ETL. Diviser les entrées `ok` par la somme des entrées `ok` et `error`. Exclure les `skip`. | 30 jours glissants selon l’heure de fin. | ≥ 99 % |
| Taux de rejet CSV | Journal ETL. Pour les entrées `ok` ciblant l’OLTP, diviser la somme des lignes rejetées par celle des lignes lues, doublons compris. | 30 jours glissants selon l’heure de fin. | ≤ 1 % |
| Durée des lots OLTP | Journal ETL. Regrouper les lignes OLTP par `pipeline` et `date_traitement`. Pour chaque lot validé, calculer la durée entre le premier début et la dernière fin. Trier les durées et retenir celle au rang ⌈0,95 × nombre de lots⌉. | Lots validés dans les 30 jours glissants. | P95 ≤ 30 s |
| Couverture des ventes OLAP | Comparer les identifiants de `public.ventes` dans l’OLTP et de `mart.fct_ventes` dans l’OLAP. Diviser les ventes retrouvées par le nombre de ventes OLTP et compter les ventes manquantes et inattendues. | État courant des deux bases. | 100 % et aucune vente inattendue. |

Le fichier HTML généré à la demande présente pour chaque mesure sa valeur, sa cible, sa fenêtre et ses compteurs. **Non mesuré** indique que les entrées disponibles ne permettent pas de calculer la mesure, comme la couverture au lot 1 sans ventes. **Source indisponible** indique un problème de lecture du journal ou d’une base. Pour comparer les ventes après un chargement, générer le rapport une fois les traitements terminés. [Commande de génération](../README.md#suivre-les-engagements-de-service)
