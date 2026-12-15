select
    period,
    currency,
    cast(avg_rate as decimal(12, 6)) as avg_rate,
    cast(closing_rate as decimal(12, 6)) as closing_rate,
    last_day(cast(period || '-01' as date)) as period_end
from {{ raw('fx_rates') }}
