-- One row per period, entity and control: how many items were checked, how many failed
with grid as (
    select p.period, e.entity, c.control_id, c.control_name, c.area
    from {{ ref('int_periods') }} p
    cross join {{ ref('stg_entities') }} e
    cross join {{ ref('controls') }} c
),
agg as (
    select
        period, entity, control_id,
        count(*) as items_checked,
        count(*) filter (where is_exception) as exceptions,
        coalesce(sum(abs(amount_eur)) filter (where is_exception), 0) as exception_amount_eur
    from {{ ref('mart_control_results') }}
    group by all
)
select
    g.*,
    coalesce(a.items_checked, 0) as items_checked,
    coalesce(a.exceptions, 0) as exceptions,
    coalesce(a.exception_amount_eur, 0) as exception_amount_eur,
    case when coalesce(a.exceptions, 0) = 0 then 'pass' else 'fail' end as status
from grid g
left join agg a using (period, entity, control_id)
