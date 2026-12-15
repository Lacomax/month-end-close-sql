-- Monthly KPIs per entity and for the group (EUR)
with pnl as (
    select
        period, entity,
        sum(amount_eur) filter (where pnl_line = 'Revenue') as revenue,
        sum(amount_eur) filter (where pnl_line in ('Revenue', 'Cost of goods sold')) as gross_margin
    from {{ ref('mart_pnl_by_entity') }}
    group by all
),
bal as (
    select
        b.period, b.entity,
        sum(b.closing_balance * fx.closing_rate) filter (where b.account = '1200') as receivables,
        -sum(b.closing_balance * fx.closing_rate) filter (where b.account = '2000') as payables
    from {{ ref('int_balances') }} b
    join {{ ref('stg_fx_rates') }} fx on fx.period = b.period and fx.currency = b.currency
    group by all
),
purchases as (
    select a.period, a.entity, sum(a.amount * fx.avg_rate) as purchases
    from {{ ref('stg_ap_items') }} a
    join {{ ref('stg_entities') }} e using (entity)
    join {{ ref('stg_fx_rates') }} fx on fx.period = a.period and fx.currency = e.currency
    where a.doc_type = 'invoice'
    group by all
),
close as (
    select
        t.period, t.entity,
        case when count(*) = count(t.completed_at) then max(w.workday_no) end as days_to_close
    from {{ ref('stg_close_tasks') }} t
    left join {{ ref('int_workdays') }} w on w.period = t.period and w.day = cast(t.completed_at as date)
    group by all
),
exc as (
    select period, entity, count(*) as open_exceptions, sum(abs(amount_eur)) as open_exception_amount
    from {{ ref('mart_close_exceptions') }}
    group by all
),
entity_month as (
    select
        p.period, p.entity, p.revenue, p.gross_margin, b.receivables, b.payables, coalesce(u.purchases, 0) as purchases,
        c.days_to_close, coalesce(x.open_exceptions, 0) as open_exceptions,
        coalesce(x.open_exception_amount, 0) as open_exception_amount
    from pnl p
    join bal b using (period, entity)
    left join purchases u using (period, entity)
    left join close c using (period, entity)
    left join exc x using (period, entity)
),
with_group as (
    select * from entity_month
    union all
    select period, 'GROUP', sum(revenue), sum(gross_margin), sum(receivables), sum(payables), sum(purchases),
           case when count(days_to_close) = count(*) then max(days_to_close) end,
           sum(open_exceptions), sum(open_exception_amount)
    from entity_month
    group by period
),
rolling as (
    select
        *,
        sum(revenue) over w as revenue_3m,
        sum(purchases) over w as purchases_3m,
        sum(day(last_day(cast(period || '-01' as date)))) over w as days_3m
    from with_group
    window w as (partition by entity order by period rows between 2 preceding and current row)
)
select
    period,
    entity,
    round(revenue, 2) as revenue,
    round(gross_margin, 2) as gross_margin,
    round(gross_margin / nullif(revenue, 0), 4) as gross_margin_pct,
    round(receivables / nullif(revenue_3m / days_3m, 0), 1) as dso,
    round(payables / nullif(purchases_3m / days_3m, 0), 1) as dpo,
    days_to_close,
    open_exceptions,
    round(open_exception_amount, 2) as open_exception_amount
from rolling
