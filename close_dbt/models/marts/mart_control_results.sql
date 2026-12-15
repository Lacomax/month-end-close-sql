-- Every item every control checked, with the exception amount translated to EUR at the closing rate
{% set controls = ['ctl_ar_reconciliation', 'ctl_ap_reconciliation', 'ctl_bank_reconciliation',
                   'ctl_intercompany', 'ctl_recurring_costs', 'ctl_duplicate_invoices',
                   'ctl_journal_review', 'ctl_close_calendar'] %}
with results as (
    {% for c in controls %}
    select period, entity, control_id, object_ref, currency, amount_local, is_exception, detail
    from {{ ref(c) }}
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
)
select
    r.*,
    round(r.amount_local * coalesce(fx.closing_rate, 0), 2) as amount_eur
from results r
left join {{ ref('stg_fx_rates') }} fx on fx.period = r.period and fx.currency = r.currency
