from app.services.kpi import percentile


def test_percentile_p95():
    values = list(range(1, 101))  # 1..100
    assert percentile([float(v) for v in values], 0.95) == 95.0


def test_percentile_empty():
    assert percentile([], 0.95) is None
