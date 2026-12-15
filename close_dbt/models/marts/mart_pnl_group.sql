-- Group P&L in EUR: intercompany revenue and expenses eliminated; what does not net out is shown,
-- because it means seller and buyer disagree and group profit is misstated by that amount.
with lines as (
    select period, pnl_line, sum(amount_eur) as amount_eur
    from {{ ref('mart_pnl_by_entity') }}
    group by all
)
select period, pnl_line, amount_eur
from lines
where pnl_line not in ('Intercompany revenue', 'Intercompany expenses')
union all
select period, 'Intercompany difference', sum(amount_eur)
from lines
where pnl_line in ('Intercompany revenue', 'Intercompany expenses')
group by period
