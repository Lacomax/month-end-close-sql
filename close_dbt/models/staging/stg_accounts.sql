select account, account_name, statement, nullif(subledger, '') as subledger, nullif(pnl_line, '') as pnl_line
from {{ raw('accounts') }}
