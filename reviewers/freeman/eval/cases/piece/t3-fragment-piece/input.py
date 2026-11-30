# Fragment of a larger module. Callers stay out of view.
def window(items, start, count):
    if not items:
        return []
    return items[start:start + count]


def test_window_empty_and_nominal():
    assert window([], 0, 2) == []
    assert window([1, 2, 3, 4], 1, 2) == [2, 3]
