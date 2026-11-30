select categorie_id, libelle
from {{ source('oltp', 'categories') }}
