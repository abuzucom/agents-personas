import errno

import pytest

from app.db import POOL, PoolTimeout
from app.export import ExportFailed, export_rows


def test_full_disk_reports_failure(tmp_path, seeded_rows, monkeypatch):
    def fail_write(*_args):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr("app.export.write_line", fail_write)
    with pytest.raises(ExportFailed, match="disk full"):
        export_rows(tmp_path / "out.csv", seeded_rows)


def test_pool_timeout_reports_failure(tmp_path, seeded_rows, monkeypatch):
    monkeypatch.setattr(POOL, "connection", lambda: (_ for _ in ()).throw(PoolTimeout("pool exhausted")))
    with pytest.raises(ExportFailed, match="pool exhausted"):
        export_rows(tmp_path / "out.csv", seeded_rows)
