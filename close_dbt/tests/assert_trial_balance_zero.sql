-- Structural: the trial balance of every entity nets to zero at every period end
select entity, period, sum(closing_balance) as imbalance
from {{ ref('int_balances') }}
group by entity, period
having abs(sum(closing_balance)) > 0.005
