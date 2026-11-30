# Module inventory

## Source

- `billing/invoice.py` exports `create_invoice`, `void_invoice`, and `invoice_total`.
- `billing/text.py` exports `slugify` and `format_money`. Fourteen modules import `format_money`.

## Tests

- `tests/test_invoice.py` calls `create_invoice`, `void_invoice`, and `invoice_total` with literal expectations.
- `tests/test_text.py` calls `slugify` and `format_money` with a literal table per rounding mode.
