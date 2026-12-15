select
    entity,
    customer_id,
    document_ref,
    doc_type,
    cast(doc_date as date) as doc_date,
    strftime(cast(doc_date as date), '%Y-%m') as period,
    cast(nullif(due_date, '') as date) as due_date,
    cast(amount as decimal(18, 2)) as amount
from {{ raw('ar_items') }}
