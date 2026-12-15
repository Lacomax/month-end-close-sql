-- Bank: every movement matched by reference and amount, in both directions
with ledger as (
    select entity, period, document_ref as reference, sum(amount) as ledger_amount
    from {{ ref('stg_gl_lines') }}
    where account = '1000' and source <> 'OPENING'
    group by all
),
bank as (
    select entity, period, reference, sum(amount) as bank_amount
    from {{ ref('stg_bank_lines') }}
    group by all
),
matched as (
    select
        coalesce(l.period, b.period) as period,
        coalesce(l.entity, b.entity) as entity,
        coalesce(l.reference, b.reference) as reference,
        l.ledger_amount,
        b.bank_amount
    from ledger l
    full outer join bank b on l.entity = b.entity and l.reference = b.reference
)
select
    m.period,
    m.entity,
    'BANK-REC' as control_id,
    m.reference as object_ref,
    e.currency,
    coalesce(m.ledger_amount, 0) - coalesce(m.bank_amount, 0) as amount_local,
    abs(coalesce(m.ledger_amount, 0) - coalesce(m.bank_amount, 0)) > {{ var('tolerance') }} as is_exception,
    case
        when m.ledger_amount is null then 'on the statement, not booked'
        when m.bank_amount is null then 'booked, not on the statement'
        else 'ledger ' || format('{:,.2f}', m.ledger_amount) || ', bank ' || format('{:,.2f}', m.bank_amount)
    end as detail
from matched m
join {{ ref('stg_entities') }} e using (entity)
