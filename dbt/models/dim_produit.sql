select
    dbt_scd_id as produit_sk,
    produit_id,
    libelle,
    categorie_id,
    prix,
    dbt_valid_from as valide_de,
    dbt_valid_to as valide_jusqua,
    dbt_valid_to is null as est_courante
from {{ ref('snap_produits') }}
