-- Movement and closing balance per entity, account and period, in local currency
with moves as (
    select entity, account, period, sum(amount) as movement
    from {{ ref('stg_gl_lines') }}
    group by all
),
grid as (
    select e.entity, e.currency, a.account, p.period, p.period_end
    from {{ ref('stg_entities') }} e
    cross join {{ ref('stg_accounts') }} a
    cross join {{ ref('int_periods') }} p
)
select
    g.entity,
    g.currency,
    g.account,
    g.period,
    g.period_end,
    coalesce(m.movement, 0) as movement,
    sum(coalesce(m.movement, 0)) over (
        partition by g.entity, g.account order by g.period rows unbounded preceding
    ) as closing_balance
from grid g
left join moves m using (entity, account, period)
