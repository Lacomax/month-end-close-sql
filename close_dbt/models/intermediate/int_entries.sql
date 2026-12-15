-- One row per journal entry, with its size (sum of debits)
select
    entry_id,
    any_value(entity) as entity,
    any_value(period) as period,
    any_value(posting_date) as posting_date,
    any_value(created_at) as created_at,
    any_value(source) as source,
    any_value(user_id) as user_id,
    any_value(document_ref) as document_ref,
    any_value(description) as description,
    sum(debit) as entry_amount
from {{ ref('stg_gl_lines') }}
group by entry_id
