{% for table, dimension, identifiant, cle in [
    ('clients', 'dim_client', 'client_id', 'client_sk'),
    ('produits', 'dim_produit', 'produit_id', 'produit_sk')
] %}
select '{{ table }}' as entite, source.{{ identifiant }} as identifiant
from {{ source('oltp', table) }} as source
left join {{ ref(dimension) }} as versions
    on versions.{{ identifiant }} = source.{{ identifiant }} and versions.est_courante
group by source.{{ identifiant }}
having count(versions.{{ cle }}) <> 1
{% if not loop.last %}union all{% endif %}
{% endfor %}
