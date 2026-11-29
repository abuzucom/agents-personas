import pytest

from shipping import quote


def test1():
    assert quote(weight=3, zone="B") == 17.4


def test2():
    assert quote(weight=1, zone="A") == 5
    assert quote(weight=0, zone="A") == 0
    assert quote(weight=50, zone="C") == 210


def test3():
    result = quote.breakdown(weight=2, zone="A")
    if result["base"] != 5 or result["fuel"] != 1:
        raise AssertionError("bad breakdown")
    expected = {}
    for part in ("base", "fuel"):
        expected[part] = quote.rate(part) * 1
    assert result == expected


@pytest.mark.parametrize("weight, zone", [(2, "A")])
def test4(weight, zone):
    assert quote(weight=weight, zone=zone)
