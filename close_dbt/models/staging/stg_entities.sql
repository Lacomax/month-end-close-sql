select entity, country, currency
from {{ raw('entities') }}
