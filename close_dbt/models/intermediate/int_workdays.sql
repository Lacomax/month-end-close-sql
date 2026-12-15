-- Workdays after each period end, numbered 1, 2, 3, ... (weekends skipped, public holidays not modelled)
with days as (
    select cast(d as date) as day
    from generate_series(date '2026-01-01', date '2027-03-31', interval 1 day) as t(d)
    where dayofweek(d) not in (0, 6)
)
select
    p.period,
    d.day,
    row_number() over (partition by p.period order by d.day) as workday_no
from {{ ref('int_periods') }} p
join days d on d.day > p.period_end and d.day <= p.period_end + interval 25 day
