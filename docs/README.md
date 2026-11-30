# Documentation de développement

- [Architecture et modèle en flocon](architecture.md)
- [Guide d’exploitation](exploitation.md)
- [Recette de bout en bout](../rendu/recette.md)

## Connexions PostgreSQL

Le script de contrôle initial se connecte en tant que `postgres`. Les chargeurs utilisent les mêmes adresses avec le compte de service.

| Paramètre | OLTP | OLAP |
| --- | --- | --- |
| Base | `novashop_oltp` | `novashop_olap` |
| Hôte depuis la machine | `127.0.0.1` | `127.0.0.1` |
| Port depuis la machine | `OLTP_PORT` (défaut `5433`) | `OLAP_PORT` (défaut `5434`) |
| Hôte et port depuis le réseau Compose | `oltp:5432` | `olap:5432` |
| Compte d’initialisation local | `postgres` | `postgres` |
| Variable du mot de passe dans `.env` | `OLTP_PASSWORD` | `OLAP_PASSWORD` |
| Compte des ETL, de dbt et d’Airflow | `etl_novashop` | `etl_novashop` |
| Variable du mot de passe ETL | `OLTP_ETL_PASSWORD` | `OLAP_ETL_PASSWORD` |

Chaque conteneur initialise sa base et son mot de passe lorsque son volume est vide. Pour changer le mot de passe après l’initialisation, le modifier dans PostgreSQL puis mettre sa valeur à jour dans `.env`.

## Validation de l’environnement

Avec `--wait`, Docker Compose attend que `pg_isready` confirme la disponibilité de PostgreSQL dans chaque conteneur. Le script Python s’authentifie ensuite depuis la machine hôte et compare le résultat de `SELECT current_database()` au nom attendu. Il renvoie le code `1` si une connexion échoue ou si le nom de la base diffère. [Script de contrôle](../scripts/check_connections.py)

Le démarrage a été testé avec deux volumes vierges. Les deux connexions ont abouti. Un mot de passe OLTP erroné a provoqué un échec explicite, et le script a tout de même validé la connexion OLAP.

## Schéma OLTP

Les quatre tables se trouvent dans `public` sur `novashop_oltp`. Les clés primaires reprennent les identifiants des CSV en `BIGINT`. Un produit référence une catégorie et une vente référence un client et un produit. PostgreSQL refuse la suppression d’une ligne encore référencée. [Script SQL](../sql/oltp/schema.sql)

- Les dates de naissance et de vente utilisent `DATE`. Le code postal reste un texte de cinq chiffres pour conserver les zéros initiaux. Le téléphone accepte `NULL`.
- Les prix et les montants utilisent `NUMERIC` à deux décimales. Le prix et la quantité doivent être strictement positifs, et le libellé d’une catégorie doit contenir autre chose que des espaces.
- `updated_at` conserve l’horodatage source sans fuseau pour les clients, les catégories et les produits. L’ETL renseignera `date_traitement` avec l’instant du chargement dans les quatre tables.

Le schéma a été installé sur une base de test vide, puis rejoué après insertion de données. Les données ont été conservées, et les tests ont confirmé le rejet des doublons de clé primaire, des références orphelines et des valeurs contraires aux contraintes.

## Intégration de dbt et d’Airflow

- Le profil dbt cible `novashop_olap`. Le lanceur transmet le mot de passe de `.env` à dbt comme variable secrète.
- Prévoir deux connexions PostgreSQL dans Airflow, `novashop_oltp` et `novashop_olap`. Dans chaque connexion, renseigner l’hôte et le port selon l’emplacement d’Airflow, puis indiquer la base, le compte et le mot de passe correspondants.

## Droits PostgreSQL

| Rôle | Accès |
| --- | --- |
| `engineer` | Propriétaire des objets NovaShop dans les deux bases. Les comptes ingénieurs et le compte ETL prennent ce rôle à la connexion. |
| `analyst` | Lecture des tables actuelles et futures du schéma `mart` dans l’OLAP. |
| `postgres` | Installation des bases et administration des accès. |

Les deux rôles collectifs sont sans connexion directe. Le compte analyste dispose d’un identifiant sur l’instance OLAP. Les schémas `staging` et `snapshots` sont réservés aux ingénieurs. Les tables créées par dbt dans `mart` héritent des droits de lecture d’`analyst`.

Avant la bascule sur un environnement déjà utilisé, attendre la fin de tout DAG actif, arrêter le service Airflow et suspendre les chargements manuels. Après la configuration, recréer Airflow pour lui transmettre les mots de passe techniques.

```sh
docker compose -f compose.yaml -f compose.airflow.yaml stop airflow
# Exécuter la commande de configuration des accès du README.
AIRFLOW_UID="$(id -u)" docker compose -f compose.yaml -f compose.airflow.yaml up -d --build airflow
```

## Fichiers d’entrée

Les CSV se trouvent sous [`brief/lots_1_et_2/`](../brief/lots_1_et_2/). Chaque lot contient l’état complet de ses fichiers. Le lot 1 fournit les clients, les catégories et les produits. Le fichier des ventes arrive au lot 2.

## Chargement des CSV vers l’OLTP

Le chargeur traite les catégories, les clients, les produits puis les ventes dans une seule transaction PostgreSQL. Pour les trois premiers fichiers, il garde la version la plus récente d’un identifiant en double. Pour les ventes, il ignore les identifiants déjà chargés. Une relance conserve le `date_traitement` des lignes inchangées. Pour tester un jeu de fichiers distinct du brief, ajouter `--source-dir chemin/vers/le/lot` à la commande du README.

- `var/etl/etl_log.csv` cumule les résultats par fichier. `lignes_traitees` compte les lignes lues, y compris les doublons. Le message indique les écritures et les doublons ignorés. L’absence du fichier de ventes au lot 1 est enregistrée avec le statut `skip`.
- `var/etl/rejets/` contient un CSV par fichier ayant produit des rejets, dans un dossier propre à l’exécution. Chaque rejet contient le numéro de ligne, le motif et les champs CSV d’origine. Si une ligne a trop de champs, le surplus est conservé sous forme de liste JSON dans `champs_supplementaires`.
- Une ligne invalide est écartée et le lot peut être validé. Une erreur de fichier ou de base annule les écritures du lot et fait sortir la commande avec un code non nul.

## Entrepôt OLAP

Le chargeur copie les quatre tables OLTP depuis une même vue transactionnelle de la source. Le schéma `staging` est rafraîchi dans une transaction OLAP. Une copie qui échoue préserve le staging précédent. Une fois la copie validée, dbt exécute les snapshots, les dimensions et les faits avec leurs tests.

En lancement manuel, le pipeline `novashop_oltp_to_olap` écrit aussi une entrée par source et par étape dans `var/etl/etl_log.csv`. Passer `--source-dir` avec le dossier du lot dont provient l’état actuel de l’OLTP pour renseigner les chemins des CSV dans le journal. Sans cette option, le journal identifie les tables lues dans l’OLTP.

- `snapshots` garde les versions des clients et des produits. La stratégie `check` compare les champs métier. Les dates de validité correspondent aux passages de dbt.
- Dans `mart`, `dim_client` et `dim_produit` reprennent les clés stables des versions dbt. `dim_categorie` expose le libellé courant et se rattache à `dim_produit` par `categorie_id`.
- `dim_date` couvre tous les jours entre la première et la dernière vente. La semaine suit la numérotation ISO, de 1 pour lundi à 7 pour dimanche.
- `fct_ventes` ajoute les identifiants de vente absents et mémorise les versions client et produit courantes au moment du chargement. Une relance conserve les rattachements déjà enregistrés.

Si dbt échoue, corriger la cause et relancer le chargeur avec le même état OLTP. Les modèles dbt sont validés individuellement. Conserver l’OLTP au lot 1 jusqu’à la réussite du premier passage OLAP permet de vérifier l’historisation du lot 2.

## Orchestration Airflow

Le service utilise l’utilisateur local pour écrire sous `var/`. L’interface écoute sur `127.0.0.1:8080` par défaut. Modifier `AIRFLOW_PORT` dans `.env` si le port est occupé. Le compte est `admin`. Pour récupérer le mot de passe généré au premier démarrage, exécuter depuis la racine.

```sh
docker compose -f compose.yaml -f compose.airflow.yaml exec -T airflow \
  cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

Le DAG traite un seul lot prêt par exécution. Après un échec, corriger les fichiers du lot, conserver son marqueur `.ready` et déclencher une nouvelle exécution. Les lots déjà traités portent `.done`. Pour reproduire l’historisation des lots du brief, utiliser des bases de recette vierges et déposer les lots par ordre. Sur les mêmes bases, réserver les chargeurs manuels aux périodes où le DAG est inactif.

Le journal partagé `var/etl/etl_log.csv` indique le DAG et la tâche qui traite chaque fichier. Les compteurs OLAP portent sur les entrées lues dans PostgreSQL. Les détails de dbt se trouvent dans les logs Airflow et sous `var/airflow/dbt/`. Un déclenchement sans lot prêt est visible comme `skipped` dans Airflow.

Créer un webhook entrant dans le canal Slack choisi, puis enregistrer son URL dans `SLACK_WEBHOOK_URL` dans `.env`. Le message d’échec identifie le DAG, la tâche et l’exécution. Recréer le service après un changement de configuration avec `docker compose -f compose.yaml -f compose.airflow.yaml up -d airflow`.
