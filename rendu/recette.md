# Recette de bout en bout

## 1. Préparer un environnement isolé

Depuis le dépôt, créer une copie de recette sans données locales ni fichiers de secrets.

```bash
recette=$(mktemp -d /tmp/novashop-recette.XXXXXXXX)
set -o pipefail
tar --exclude='dbt/target' --exclude='dbt/logs' --exclude='dbt/.user.yml' \
  --exclude='__pycache__' -cf - airflow backup brief dbt scripts sql compose*.yaml \
  .dockerignore .env.example pyproject.toml uv.lock | tar -xf - -C "$recette"
cd "$recette"
export COMPOSE_PROJECT_NAME="novashop-recette-$(date +%s)"
export AIRFLOW_UID="$(id -u)"
umask 077
cp .env.example .env
mkdir -p var/inbox var/etl var/recette
```

Renseigner les quatre mots de passe PostgreSQL dans `.env` et choisir des ports libres pour `OLTP_PORT`, `OLAP_PORT` et `AIRFLOW_PORT`, par exemple `15433`, `15434` et `18080`. Configurer `SLACK_WEBHOOK_URL=http://slack-mock:8081` pour la recette locale.

```bash
bash scripts/install.sh
uv run --locked --env-file .env python scripts/configure_access.py \
  --engineer-login emma_recette --analyst-login alice_recette
```

Créer le simulateur HTTP dans cette copie.

```bash
cat > var/recette/webhook.py <<'PY'
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        with Path("/recette/slack.jsonl").open("ab") as log:
            log.write(body + b"\n")
        self.send_response(200)
        self.end_headers()

HTTPServer(("0.0.0.0", 8081), Receiver).serve_forever()
PY

cat > recette.compose.yaml <<'YAML'
services:
  airflow:
    environment:
      AIRFLOW__SCHEDULER__USE_JOB_SCHEDULE: "false"
  slack-mock:
    image: python:3.12-slim
    command: ["python", "/recette/webhook.py"]
    volumes:
      - ./var/recette:/recette
YAML

dc() {
  docker compose -f compose.yaml -f compose.airflow.yaml \
    -f compose.backup.yaml -f recette.compose.yaml "$@"
}

af() {
  dc exec -T airflow airflow "$@"
}

sql() {
  local db="$1"
  shift
  dc exec -T "$db" psql -U postgres -d "novashop_$db" -At -v ON_ERROR_STOP=1 -c "$1"
}

dc up -d --build airflow slack-mock
af dags list
```

Attendre que `af dags list` affiche `novashop_pipeline`, puis exécuter `af dags unpause novashop_pipeline`. La surcharge Compose de recette laisse le déclenchement aux commandes manuelles pour associer chaque lot à son exécution. [Paramètre Airflow](https://airflow.apache.org/docs/apache-airflow/3.4.0/configurations-ref.html#use-job-schedule)

## 2. Charger les lots et vérifier l’historisation

```bash
cp -r brief/lots_1_et_2/lot1 var/inbox/
touch var/inbox/lot1/.ready
af dags trigger novashop_pipeline -r final_lot1
```

Vérifier le statut `success` avec `af dags state novashop_pipeline final_lot1` et la présence de `var/inbox/lot1/.done`. Relever les volumes avec ces deux commandes.

```bash
sql oltp 'SELECT (SELECT count(*) FROM clients), (SELECT count(*) FROM produits),
  (SELECT count(*) FROM categories), (SELECT count(*) FROM ventes)'
sql olap 'SELECT (SELECT count(*) FROM mart.dim_client), (SELECT count(*) FROM mart.dim_produit),
  (SELECT count(*) FROM mart.dim_categorie), (SELECT count(*) FROM mart.fct_ventes),
  (SELECT count(*) FROM mart.dim_date)'
grep 'lot1/ventes.csv' var/etl/etl_log.csv
```

Le journal indique `skip` pour les ventes du lot 1 à l’étape `charger_oltp`. Charger ensuite le lot 2, attendre la réussite de `final_lot2` et le marqueur `var/inbox/lot2/.done`, puis rejouer les deux requêtes de volumes.

```bash
cp -r brief/lots_1_et_2/lot2 var/inbox/
touch var/inbox/lot2/.ready
af dags trigger novashop_pipeline -r final_lot2
```

Vérifier que les versions anciennes et courantes coexistent. Les requêtes comptent les paires de versions dont les bornes se rejoignent et dont l’adresse ou la catégorie a changé.

```bash
sql olap 'SELECT count(*) FROM mart.dim_client a JOIN mart.dim_client b USING (client_id)
  WHERE NOT a.est_courante AND b.est_courante
    AND a.adresse <> b.adresse AND a.valide_jusqua = b.valide_de'
sql olap 'SELECT count(*) FROM mart.dim_produit a JOIN mart.dim_produit b USING (produit_id)
  WHERE NOT a.est_courante AND b.est_courante
    AND a.categorie_id <> b.categorie_id AND a.valide_jusqua = b.valide_de'
```

Calculer l’empreinte des dimensions historisées et des faits pour contrôler la relance.

```bash
empreinte() {
  sql olap "SELECT md5(string_agg(ligne, '|' ORDER BY ligne)) FROM (
    SELECT row_to_json(c)::text AS ligne FROM mart.dim_client c
    UNION ALL SELECT row_to_json(p)::text FROM mart.dim_produit p
    UNION ALL SELECT row_to_json(f)::text FROM mart.fct_ventes f
  ) AS lignes"
}
avant=$(empreinte)
mv var/inbox/lot2/.done var/inbox/lot2/.ready
af dags trigger novashop_pipeline -r final_relance
```

Après la réussite de `final_relance` et le retour du marqueur `.done`, vérifier que `test "$avant" = "$(empreinte)"` réussit. Les états des tâches sont accessibles avec `af tasks states-for-dag-run novashop_pipeline final_relance` et les journaux dbt sous `var/airflow/dbt/`.

## 3. Vérifier les droits et l’alerte

Se connecter comme ingénieur et vérifier la création, la modification et la suppression d’une table dans chaque base de recette. Les commandes demandent le mot de passe nominatif.

```bash
verifier_ingenieur() {
  dc exec "$1" psql -h 127.0.0.1 -U emma_recette -d "novashop_$1" -W -v ON_ERROR_STOP=1 \
    -c 'SELECT session_user, current_user, rolsuper FROM pg_roles WHERE rolname = current_user' \
    -c "BEGIN; CREATE TABLE $2.recette_droits (n int);
        INSERT INTO $2.recette_droits VALUES (1);
        ALTER TABLE $2.recette_droits ADD COLUMN note text;
        DROP TABLE $2.recette_droits; ROLLBACK"
}
verifier_ingenieur oltp public
verifier_ingenieur olap mart
dc exec olap psql -h 127.0.0.1 -U alice_recette -d novashop_olap -W \
  -c 'SELECT count(*) FROM mart.fct_ventes'
dc exec olap psql -h 127.0.0.1 -U alice_recette -d novashop_olap -W \
  -c 'UPDATE mart.dim_categorie SET libelle = libelle' \
  -c 'SELECT count(*) FROM snapshots.snap_clients'
dc exec oltp psql -h 127.0.0.1 -U alice_recette -d novashop_oltp -W
```

Attendre 5 000 ventes en lecture pour l’analyste, puis un refus pour l’écriture, l’accès aux snapshots et la connexion à l’OLTP.

Déposer un lot 3 incomplet pour déclencher l’échec.

```bash
mkdir var/inbox/lot3
cp brief/lots_1_et_2/lot2/categories.csv var/inbox/lot3/
touch var/inbox/lot3/.ready
af dags trigger novashop_pipeline -r final_echec
```

Attendre l’échec du DAG. Contrôler les tâches, le fichier manquant et le POST local.

```bash
af tasks states-for-dag-run novashop_pipeline final_echec
grep -E 'charger_oltp.*lot3/clients.csv.*error' var/etl/etl_log.csv
test -f var/inbox/lot3/.ready
cat var/recette/slack.jsonl
af dags pause novashop_pipeline
```

## 4. Restaurer et contrôler le tableau de bord

```bash
uv run --locked --env-file .env python scripts/configure_backup.py
dc up -d --build --wait backup
bash scripts/backup_olap.sh full
bash scripts/backup_olap.sh snapshots
uv run --locked --env-file .env python scripts/generate_sla_report.py
```

Suivre la [restauration isolée](../docs/sauvegardes.md#restaurer-dans-un-conteneur-de-recette-isolé) avec les noms d’archives relevés dans le volume. Ouvrir `var/sla/index.html` et vérifier la couverture des ventes. Le taux de réussite du journal peut être hors cible après l’échec volontaire.

Pour vérifier le déclenchement automatique sans attendre les horaires normaux, modifier les cinq champs de calendrier des deux tâches dans le fichier `backup/novashop.cron` de la copie de recette en `* * * * *`. Reconstruire le service avec `dc up -d --build backup`, puis attendre l’apparition de deux nouvelles entrées `ok` dans le [journal de sauvegarde](../docs/sauvegardes.md). Le dépôt conserve les horaires normaux.

Une fois les vérifications terminées, arrêter et supprimer uniquement les ressources du projet temporaire avec `dc down --volumes`. Retirer `.env` et `var/backup/.pgpass` de la copie de recette.

## Résultats observés

La recette du 30 novembre 2026 a utilisé un projet Compose vierge, les CSV du brief et un conteneur PostgreSQL 17 sans réseau pour la restauration. Le projet a été rejoué avec dbt Core 1.12.7 et l’adaptateur PostgreSQL 1.11.0. Une migration séparée d’un entrepôt déjà chargé avec dbt 1.10 a conservé les versions et les rattachements existants.

| Contrôle | Lot 1 | Lot 2 |
| --- | ---: | ---: |
| OLTP · clients / produits / catégories / ventes | 500 / 80 / 8 / 0 | 550 / 85 / 9 / 5 000 |
| OLAP · versions client / versions produit / catégories / ventes / jours | 500 / 80 / 8 / 0 / 0 | 595 / 95 / 9 / 5 000 / 655 |

| Contrôle | Résultat observé | Trace à consulter lors d’une relance |
| --- | --- | --- |
| Historisation | 40 changements d’adresse et 10 recatégorisations détectés. Les bornes des anciennes et nouvelles versions se rejoignent. | Requêtes d’historisation de la section 2 et logs dbt. |
| Relance du lot 2 | Empreinte identique avant et après sur les versions client, les versions produit et les faits. Les 20 tests dbt sont passés. | Requête d’empreinte et exécution `final_relance`. |
| Chargement OLAP manuel | Les quatre étapes OLAP ont été journalisées avec et sans le dossier source. La relance a conservé l’empreinte. | Pipeline `novashop_oltp_to_olap` dans le [journal de recette](preuves/etl_log.csv). |
| Lignes CSV invalides | Deux lignes avec un mauvais nombre de champs et deux e-mails mal formés ont été rejetés. Les champs en trop sont conservés dans la sortie de rejet. | [Extrait des rejets](preuves/rejets.csv). |
| Accès | DDL validé pour l’ingénieur sur les deux bases. L’analyste a lu les 5 000 ventes. Écriture, lecture des snapshots et connexion OLTP refusées. | Sorties PostgreSQL de la section 3. |
| Lot 3 incomplet | `charger_oltp` a échoué sur `clients.csv`. Les tâches aval sont restées bloquées et `.ready` a été conservé. Le simulateur a reçu un POST unique. | Exécution `final_echec`, journal ETL et `var/recette/slack.jsonl`. |
| Sauvegarde complète | Restauration réussie. Les 5 000 ventes ont été retrouvées. | Journal de sauvegarde et requête dans `restore_full`. |
| Sauvegarde des snapshots | 595 versions client et 95 versions produit restaurées, dont 45 et 10 versions clôturées. | Requêtes dans `restore_snapshots`. |
| Tableau de bord SLA | 5 000 ventes sur 5 000, aucune manquante ni inattendue. | Rapport `var/sla/index.html`. |

Extraits du journal et du POST capturé lors de la recette.

```text
charger_oltp  lot1/ventes.csv  skip   0 ligne lue
charger_oltp  lot2/ventes.csv  ok     5 000 lignes lues
charger_oltp  lot3/clients.csv error  0 ligne lue
Échec NovaShop · DAG novashop_pipeline · tâche charger_oltp · run final_echec
```

La réception dans un canal Slack réel reste à vérifier avec le webhook du canal.
