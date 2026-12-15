select
    r.period,
    r.entity,
    r.control_id,
    c.control_name,
    c.area,
    r.object_ref,
    r.currency,
    r.amount_local,
    r.amount_eur,
    r.detail
from {{ ref('mart_control_results') }} r
join {{ ref('controls') }} c using (control_id)
where r.is_exception
order by r.period, abs(r.amount_eur) desc, r.entity, r.control_id
