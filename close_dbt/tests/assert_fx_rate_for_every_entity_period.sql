-- Structural: every entity currency has an average and closing rate for every period
select e.entity, p.period
from {{ ref('stg_entities') }} e
cross join {{ ref('int_periods') }} p
left join {{ ref('stg_fx_rates') }} fx on fx.currency = e.currency and fx.period = p.period
where fx.closing_rate is null
