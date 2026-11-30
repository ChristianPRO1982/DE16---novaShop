# NovaShop — Données personnelles et RGPD

Les CSV fournis avec le brief servent de jeu de recette fictif. Les durées ci-dessous définissent la politique de l’exercice. Un déploiement avec des données réelles doit définir et justifier les durées selon la finalité du traitement et les obligations applicables. [Guide de la CNIL sur les durées de conservation](https://www.cnil.fr/sites/cnil/files/atoms/files/guide_durees_de_conservation.pdf) · [Articles 5 et 17 du RGPD](https://eur-lex.europa.eu/eli/reg/2016/679/oj/fra)

## Inventaire et conservation

L’identité, l’e-mail, le téléphone, l’adresse et la date de naissance figurent dans les données client. L’identifiant client permet aussi de relier les ventes à une personne. Une clé de substitution comme `client_sk` permet encore ce lien via la dimension.

| Emplacement | Données et accès | Conservation en recette |
| --- | --- | --- |
| `brief/` et `var/inbox/` | Les CSV clients portent les coordonnées et les ventes contiennent les identifiants clients. Les dépôts locaux sont accessibles à l’équipe chargée du traitement. | Brief fictif pendant le projet. Dépôts traités pendant 30 jours. |
| OLTP, `staging` et `snapshots` | Les coordonnées sont recopiées et historisées dans les snapshots. Accès ingénieur et compte de service. | Jusqu’à la fin du projet. |
| OLAP `mart` | `dim_client` expose des champs identifiants, y compris les anciennes versions. Les ventes y sont reliées par `client_sk`. Accès analyste en lecture et accès ingénieur. | Jusqu’à la fin du projet. |
| CSV de rejet | Les lignes sources invalides peuvent contenir des coordonnées. Accès limité à l’équipe technique. | 30 jours. |
| Journaux ETL, Airflow et dbt | Les résumés contiennent des chemins, des compteurs et des états. Certains messages d’erreur peuvent exposer des valeurs. Accès limité à l’équipe technique. | 90 jours. |
| Sauvegardes OLAP | Les sauvegardes complètes ou partielles contiennent les coordonnées et l’historique. Accès limité aux personnes chargées des restaurations. | 30 jours à compter de la création. |

Les lots réels, les rejets et les copies de bases doivent rester hors de Git. La purge des anciennes archives s’exécute après chaque sauvegarde réussie du même type. [Procédure de sauvegarde](sauvegardes.md)

## Traiter une demande d’effacement sur de futures données réelles

1. Vérifier l’identité de façon proportionnée et déterminer si la demande est applicable, en tenant compte des éventuelles obligations de conservation. Identifier le `client_id` et toutes les clés `client_sk` correspondantes.
2. Suspendre les chargements concernés. Retirer les données visées des fichiers rejouables et des rejets afin d’éviter leur réintroduction.
3. Traiter les ventes liées selon la décision de conservation. Si l’effacement des ventes est retenu, supprimer les ventes ou les faits concernés avant le client dans l’OLTP et le mart. Retirer les versions concernées du staging, des snapshots et de `dim_client`. Contrôler aussi les exports et journaux susceptibles de contenir les données visées.
4. Contrôler les sauvegardes concernées, restreindre leur accès jusqu’à l’échéance retenue et réappliquer la décision d’effacement après toute restauration, avant de rouvrir les accès. Vérifier le résultat, reprendre les chargements et consigner la demande et les opérations avec le minimum de données.
