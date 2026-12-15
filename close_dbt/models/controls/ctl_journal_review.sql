-- Journal review rules on manual entries, and the ledger cut-off on all entries
with entries as (
    select x.*, en.currency
    from {{ ref('int_entries') }} x
    join {{ ref('stg_entities') }} en using (entity)
),
cutoff as (
    select period, day + interval 1 day as cutoff_at
    from {{ ref('int_workdays') }}
    where workday_no = {{ var('ledger_cutoff_workday') }}
),
manual as (
    select * from entries where source = 'MANUAL'
)
select period, entity, 'JE-WKND' as control_id, entry_id as object_ref, currency,
       entry_amount as amount_local, dayofweek(posting_date) in (0, 6) as is_exception,
       user_id || ' posted on ' || dayname(posting_date) || ' ' || posting_date as detail
from manual
union all
select period, entity, 'JE-LIMIT', entry_id, currency, entry_amount,
       entry_amount >= {{ var('limit_band') }} * {{ var('approval_limit') }}
           and entry_amount < {{ var('approval_limit') }},
       user_id || ': ' || format('{:,.2f}', entry_amount) || ' against a limit of ' || format('{:,.0f}', cast({{ var('approval_limit') }} as double))
from manual
union all
select period, entity, 'JE-ROUND', entry_id, currency, entry_amount,
       entry_amount >= {{ var('round_amount_floor') }} and entry_amount % 1000 = 0,
       user_id || ': ' || description || ' ' || format('{:,.2f}', entry_amount)
from manual
union all
select e.period, e.entity, 'JE-LATE', e.entry_id, e.currency, e.entry_amount,
       e.created_at >= c.cutoff_at,
       e.source || ' entry created ' || strftime(e.created_at, '%Y-%m-%d %H:%M')
from entries e
join cutoff c using (period)
