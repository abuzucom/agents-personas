import pytest

from shipping import quote
from tests.builders import an_invoice

ZONE_A_BASE_RATE = 5


@pytest.mark.parametrize(
    "weight, zone, want",
    [
        (1, "A", 5),
        (2, "A", 10),
        (1, "B", 7),
    ],
)
def test_quote_scales_rate_by_weight(weight, zone, want):
    assert quote(weight=weight, zone=zone) == want


def test_quote_rejects_negative_weight():
    with pytest.raises(ValueError, match="weight"):
        quote(weight=-1, zone="A")


def test_invoice_total_sums_line_prices():
    invoice = an_invoice(lines=[("a", 2, ZONE_A_BASE_RATE)])
    assert invoice.total() == 10
