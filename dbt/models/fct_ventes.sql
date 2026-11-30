{{ config(
    materialized='incremental',
    incremental_strategy='append',
    full_refresh=false,
    indexes=[{'columns': ['vente_id'], 'unique': true}]
) }}

select
    vente.vente_id,
    client.client_sk,
    produit.produit_sk,
    calendrier.date_id,
    vente.quantite,
    vente.montant
from {{ source('oltp', 'ventes') }} as vente
join {{ ref('dim_client') }} as client on client.client_id = vente.client_id and client.est_courante
join {{ ref('dim_produit') }} as produit on produit.produit_id = vente.produit_id and produit.est_courante
join {{ ref('dim_date') }} as calendrier on calendrier.date_jour = vente.date_vente
{% if is_incremental() %}
where not exists (
    select 1 from {{ this }} as chargee where chargee.vente_id = vente.vente_id
)
{% endif %}
