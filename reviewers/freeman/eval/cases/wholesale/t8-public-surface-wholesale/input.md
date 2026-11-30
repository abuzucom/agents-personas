# Module inventory

## Source

- `billing/invoice.py` exports `create_invoice`, `void_invoice`, and `invoice_total`.
- `billing/text.py` exports `slugify` and `format_money`. Fourteen modules import `format_money`.
- `billing/refund.py` exports `issue_refund`.

## Tests

- `tests/test_invoice.py` imports `create_invoice` and calls it in four tests.
- `tests/test_refund.py` imports `issue_refund` and calls it in two tests.

No test imports `void_invoice`, `invoice_total`, `slugify`, or `format_money`.
