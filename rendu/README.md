# Rendu NovaShop

NovaShop charge les lots CSV dans une base PostgreSQL OLTP, puis construit un entrepôt OLAP en flocon. dbt historise les clients et les produits. Airflow orchestre la chaîne, journalise ses étapes et déclenche les alertes sur échec.

## Remise à l’examinateur

Le brief laisse le format de remise ouvert. Transmettre **le lien vers le dépôt complet et la référence du commit évalué**, avec ce fichier comme point d’entrée. Le dépôt contient le code, les deux lots du brief, la configuration d’exemple et les éléments de vérification.

Les mots de passe, l’URL du webhook, `.env`, `.pgpass`, les volumes Docker et les copies de données générées restent sur la machine de l’équipe. L’examinateur crée ses propres accès à partir de `.env.example`.

Si la plateforme demande un fichier, créer le ZIP depuis le commit qui contient le rendu final.

```sh
git archive --format=zip --output=../NovaShop.zip HEAD
```

### Vérification rapide

1. Consulter les résultats du lot 2 et de la relance. [Résultats observés](recette.md#résultats-observés)
2. Contrôler les statuts du journal, le message d’alerte et les quatre indicateurs. [Preuves consultables sans lancer Docker](preuves/README.md)
3. Rejouer l’installation et le parcours complet dans un environnement vierge. [Guide de recette](recette.md)

## Correspondance avec le brief

| Exigence | Implémentation et vérification |
| --- | --- |
| §1–3 · Deux bases, fichiers d’entrée et schéma OLTP | [Démarrage](../README.md#démarrage-local) · [Brief et CSV](../brief/) · [Schéma OLTP](../sql/oltp/schema.sql) |
| §4 · Nettoyage, rejets et chargement des lots | [ETL CSV → OLTP](../scripts/load_oltp.py) · [Recette des lots](recette.md#2-charger-les-lots-et-vérifier-lhistorisation) · [Extrait des rejets](preuves/rejets.csv) |
| §5–6 · Flocon, snapshots et faits incrémentaux | [Architecture](../docs/architecture.md) · [ETL OLTP → OLAP](../scripts/load_olap.py) · [Projet dbt](../dbt/) |
| §7 · Orchestration, journal et alerte | [DAG Airflow](../airflow/dags/novashop_pipeline.py) · [Journal de recette](preuves/etl_log.csv) · [Alerte capturée](preuves/slack.json) |
| §8 · Comptes nominatifs et droits | [Droits PostgreSQL](../docs/README.md#droits-postgresql) · [Contrôles des droits](recette.md#3-vérifier-les-droits-et-lalerte) |
| §9 · Sauvegardes et restauration | [Cron et pg_dump](../backup/) · [Procédure de restauration](../docs/sauvegardes.md) |
| §10 · SLA, SLO, SLI et tableau de bord | [Indicateurs et cibles](../docs/SLA.md) · [Tableau de bord de recette à télécharger](preuves/sla.html) |
| Exploitation et données personnelles | [Exploitations courantes](../docs/exploitation.md) · [Documentation RGPD](../docs/RGPD.md) |

La chaîne d’alerte a été vérifiée avec un simulateur HTTP local. La réception dans un canal Slack réel reste à confirmer avec un webhook configuré pour ce canal.
