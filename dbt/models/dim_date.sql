with bornes as (
    select min(date_vente) as premiere_vente, max(date_vente) as derniere_vente
    from {{ source('oltp', 'ventes') }}
),
jours as (
    select (bornes.premiere_vente + serie.jour)::date as date_jour
    from bornes
    cross join lateral generate_series(0, bornes.derniere_vente - bornes.premiere_vente) as serie(jour)
)
select
    to_char(date_jour, 'YYYYMMDD')::integer as date_id,
    date_jour,
    extract(year from date_jour)::integer as annee,
    extract(quarter from date_jour)::integer as trimestre,
    extract(month from date_jour)::integer as mois,
    extract(isodow from date_jour)::integer as jour_semaine
from jours
