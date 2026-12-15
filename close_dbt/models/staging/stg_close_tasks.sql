select
    task_id,
    period,
    entity,
    task_no,
    task,
    cast(due_workday as integer) as due_workday,
    cast(nullif(completed_at, '') as timestamp) as completed_at
from {{ raw('close_tasks') }}
