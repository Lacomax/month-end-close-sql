select
    entity,
    vendor_id,
    document_ref,
    vendor_invoice_no,
    doc_type,
    cast(doc_date as date) as doc_date,
    strftime(cast(doc_date as date), '%Y-%m') as period,
    cast(amount as decimal(18, 2)) as amount
from {{ raw('ap_items') }}
