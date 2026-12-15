select distinct period, period_end
from {{ ref('stg_fx_rates') }}
