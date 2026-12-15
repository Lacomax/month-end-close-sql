-- Structural: every journal entry balances (debits = credits)
select entry_id, sum(amount) as imbalance
from {{ ref('stg_gl_lines') }}
group by entry_id
having abs(sum(amount)) > 0.005
