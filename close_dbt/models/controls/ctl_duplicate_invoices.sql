-- The same supplier invoice (vendor, invoice number, amount) entered more than once
with invoices as (
    select
        *,
        row_number() over (
            partition by entity, vendor_id, vendor_invoice_no, amount order by doc_date, document_ref
        ) as occurrence
    from {{ ref('stg_ap_items') }}
    where doc_type = 'invoice'
)
select
    i.period,
    i.entity,
    'AP-DUP' as control_id,
    i.vendor_invoice_no as object_ref,
    e.currency,
    case when i.occurrence > 1 then i.amount else 0 end as amount_local,
    i.occurrence > 1 as is_exception,
    i.vendor_id || ' invoice entered again as ' || i.document_ref as detail
from invoices i
join {{ ref('stg_entities') }} e using (entity)
