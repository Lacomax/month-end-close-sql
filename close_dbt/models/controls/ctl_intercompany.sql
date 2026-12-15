-- Intercompany: seller revenue vs buyer expense per document, in document currency
with seller as (
    select period, entity as seller, partner_id as buyer, document_ref, any_value(doc_currency) as doc_currency,
           -sum(doc_amount) as seller_amount
    from {{ ref('stg_gl_lines') }}
    where account = '4100'
    group by all
),
buyer as (
    select period, partner_id as seller, entity as buyer, document_ref, any_value(doc_currency) as doc_currency,
           sum(doc_amount) as buyer_amount
    from {{ ref('stg_gl_lines') }}
    where account = '6900'
    group by all
)
select
    coalesce(s.period, b.period) as period,
    coalesce(s.seller, b.seller) as entity,
    'IC-REC' as control_id,
    coalesce(s.document_ref, b.document_ref) as object_ref,
    coalesce(s.doc_currency, b.doc_currency) as currency,
    coalesce(s.seller_amount, 0) - coalesce(b.buyer_amount, 0) as amount_local,
    abs(coalesce(s.seller_amount, 0) - coalesce(b.buyer_amount, 0)) > {{ var('tolerance') }} as is_exception,
    case
        when b.buyer_amount is null then coalesce(s.buyer, b.buyer) || ' has not booked it'
        when s.seller_amount is null then coalesce(s.seller, b.seller) || ' has not booked it'
        else 'seller ' || format('{:,.2f}', s.seller_amount) || ', ' || coalesce(s.buyer, b.buyer) || ' ' || format('{:,.2f}', b.buyer_amount)
    end as detail
from seller s
full outer join buyer b on s.seller = b.seller and s.buyer = b.buyer and s.document_ref = b.document_ref
