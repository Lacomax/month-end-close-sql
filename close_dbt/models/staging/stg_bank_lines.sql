select
    statement_line_id,
    entity,
    cast(booking_date as date) as booking_date,
    strftime(cast(booking_date as date), '%Y-%m') as period,
    cast(amount as decimal(18, 2)) as amount,
    reference
from {{ raw('bank_lines') }}
