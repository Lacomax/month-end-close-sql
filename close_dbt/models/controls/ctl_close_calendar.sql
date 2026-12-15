-- Close tasks signed off by their due workday (open tasks count as late once the due day has passed)
with tasks as (
    select t.*, d.day as due_date, w.workday_no as done_workday
    from {{ ref('stg_close_tasks') }} t
    join {{ ref('int_workdays') }} d on d.period = t.period and d.workday_no = t.due_workday
    left join {{ ref('int_workdays') }} w on w.period = t.period and w.day = cast(t.completed_at as date)
)
select
    period,
    entity,
    'CAL-LATE' as control_id,
    task_id as object_ref,
    cast(null as varchar) as currency,
    cast(0 as decimal(18, 2)) as amount_local,
    case
        when completed_at is null then date '{{ var("as_of_date") }}' > due_date
        else cast(completed_at as date) > due_date
    end as is_exception,
    task || ': due workday ' || due_workday || ', '
        || coalesce('done workday ' || done_workday, 'still open') as detail
from tasks
