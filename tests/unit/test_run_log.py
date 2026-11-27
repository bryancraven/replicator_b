"""SQLite metric log."""

from run_log import append_metric, read_metrics


def test_append_and_read_metric(tmp_path):
    path = tmp_path / "metrics.sqlite"
    append_metric(str(path), 1.5, 3, 2)
    assert read_metrics(str(path)) == [(1.5, 3, 2)]
