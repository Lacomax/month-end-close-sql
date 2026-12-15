select entity, account, partner_id, description, cast(monthly_amount as decimal(18, 2)) as monthly_amount
from {{ raw('recurring_costs') }}
