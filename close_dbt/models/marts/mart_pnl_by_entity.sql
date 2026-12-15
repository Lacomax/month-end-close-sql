-- P&L per entity in local currency and in EUR at the monthly average rate (profit positive)
select
    g.period,
    g.entity,
    a.pnl_line,
    any_value(e.currency) as currency,
    -sum(g.amount) as amount_local,
    round(-sum(g.amount) * any_value(fx.avg_rate), 2) as amount_eur
from {{ ref('stg_gl_lines') }} g
join {{ ref('stg_accounts') }} a using (account)
join {{ ref('stg_entities') }} e using (entity)
join {{ ref('stg_fx_rates') }} fx on fx.period = g.period and fx.currency = e.currency
where a.statement = 'pnl'
group by all
