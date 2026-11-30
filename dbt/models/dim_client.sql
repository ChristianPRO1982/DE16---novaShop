select
    dbt_scd_id as client_sk,
    client_id,
    nom,
    prenom,
    email,
    telephone,
    adresse,
    ville,
    code_postal,
    date_naissance,
    dbt_valid_from as valide_de,
    dbt_valid_to as valide_jusqua,
    dbt_valid_to is null as est_courante
from {{ ref('snap_clients') }}
