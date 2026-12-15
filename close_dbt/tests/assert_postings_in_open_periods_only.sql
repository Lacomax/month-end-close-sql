-- Structural: posting dates fall inside the period they are booked to
select entry_id, period, posting_date
from {{ ref('stg_gl_lines') }}
where strftime(posting_date, '%Y-%m') <> period
