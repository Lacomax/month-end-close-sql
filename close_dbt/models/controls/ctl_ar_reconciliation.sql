-- Receivables: subledger closing balance vs ledger control account 1200
with ledger as (
    select entity, currency, period, period_end, closing_balance
    from {{ ref('int_balances') }}
    where account = '1200'
),
subledger as (
    select l.entity, l.period, sum(s.amount) as balance
    from ledger l
    join {{ ref('stg_ar_items') }} s on s.entity = l.entity and s.doc_date <= l.period_end
    group by all
)
select
    l.period,
    l.entity,
    'AR-REC' as control_id,
    '1200' as object_ref,
    l.currency,
    l.closing_balance - coalesce(s.balance, 0) as amount_local,
    abs(l.closing_balance - coalesce(s.balance, 0)) > {{ var('tolerance') }} as is_exception,
    'ledger ' || format('{:,.2f}', l.closing_balance) || ', subledger ' || format('{:,.2f}', coalesce(s.balance, 0)) as detail
from ledger l
left join subledger s using (entity, period)
