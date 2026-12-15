-- Completeness: each scheduled recurring cost has a posting in every period
with posted as (
    select entity, account, partner_id, period, sum(amount) as posted
    from {{ ref('stg_gl_lines') }}
    group by all
)
select
    p.period,
    r.entity,
    'ACCR' as control_id,
    r.partner_id as object_ref,
    e.currency,
    case when coalesce(x.posted, 0) = 0 then r.monthly_amount else 0 end as amount_local,
    coalesce(x.posted, 0) = 0 as is_exception,
    r.description || case when coalesce(x.posted, 0) = 0 then ' missing' else ' posted' end as detail
from {{ ref('stg_recurring_costs') }} r
cross join {{ ref('int_periods') }} p
join {{ ref('stg_entities') }} e on e.entity = r.entity
left join posted x on x.entity = r.entity and x.account = r.account and x.partner_id = r.partner_id and x.period = p.period
