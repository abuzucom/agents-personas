"""Order service with its performance and resilience suites.

Benchmark: benchmarks/test_price_basket.py asserts a 20 ms budget with pytest-benchmark in CI.
Load profile: load/checkout.k6.js runs expected, peak, stress, and soak stages with p95 and error-rate thresholds.
Fault experiment: faults/stock_outage.json cuts the stock service through Toxiproxy and asserts the cached fallback.
"""

from inventory import StockClient
from storage import ConnectionPool

POOL = ConnectionPool(max_size=200, timeout_seconds=2)
STOCK = StockClient(base_url="https://stock.internal.example", retries=3, fallback="cached")


def price_basket(items):
    with POOL.connection() as connection:
        rows = connection.fetch_prices([item.sku for item in items])
    stock = STOCK.levels([item.sku for item in items])
    return sum(row.price * item.quantity for row, item in zip(rows, items) if stock[item.sku] > 0)
