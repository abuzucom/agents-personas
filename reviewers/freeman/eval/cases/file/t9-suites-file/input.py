"""Order service. The pool size, the hot path, and the stock client changed in this release."""

from inventory import StockClient
from storage import ConnectionPool

POOL = ConnectionPool(max_size=200, timeout_seconds=2)
STOCK = StockClient(base_url="https://stock.internal.example", retries=3, fallback="cached")


def price_basket(items):
    """Hot path. The checkout page calls it on every keystroke. The latency budget is 20 ms."""
    with POOL.connection() as connection:
        rows = connection.fetch_prices([item.sku for item in items])
    stock = STOCK.levels([item.sku for item in items])
    return sum(row.price * item.quantity for row, item in zip(rows, items) if stock[item.sku] > 0)
