select vente.vente_id
from {{ source('oltp', 'ventes') }} as vente
left join {{ ref('fct_ventes') }} as fait on fait.vente_id = vente.vente_id
where fait.vente_id is null
