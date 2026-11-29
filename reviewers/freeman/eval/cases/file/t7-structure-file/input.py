from unittest import mock

from invoices import Invoice, InvoiceService, TaxTable


def test_service_totals_invoice():
    logger = mock.Mock()
    clock = mock.Mock()
    metrics = mock.Mock()
    audit = mock.Mock()
    cache = mock.Mock()
    service = InvoiceService(logger=logger, clock=clock, metrics=metrics, audit=audit, cache=cache)
    invoice = Invoice(id=1, customer="c-1", currency="EUR", lines=[("a", 2, 10)], notes="", status="open")
    assert service._sum_lines(invoice) == 20
    assert service.total(invoice) == 20
    other = Invoice(id=2, customer="c-2", currency="EUR", lines=[("b", 1, 5)], notes="", status="open")
    assert service.total(other) == 5
    third = Invoice(id=3, customer="c-3", currency="EUR", lines=[("c", 3, 1)], notes="", status="open")
    assert service.total(third) == 3


def test_tax_table_rates():
    assert TaxTable().rate("DE") == 0.19


def test_service_reads_global_tax_table():
    service = InvoiceService(logger=mock.Mock(), clock=mock.Mock(), metrics=mock.Mock(), audit=mock.Mock(), cache=mock.Mock())
    invoice = Invoice(id=4, customer="c-4", currency="EUR", lines=[("d", 1, 100)], notes="", status="open")
    assert service.tax(invoice) == 19
