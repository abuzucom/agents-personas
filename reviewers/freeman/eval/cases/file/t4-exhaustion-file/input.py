from app.db import POOL


def export_rows(path, rows):
    with POOL.connection() as conn, open(path, "w", encoding="utf-8") as handle:
        for row in conn.stream(rows):
            handle.write(row.to_csv() + "\n")


def test_export_rows_writes_file(tmp_path, seeded_rows):
    target = tmp_path / "out.csv"
    export_rows(target, seeded_rows)
    assert target.read_text(encoding="utf-8").count("\n") == len(seeded_rows)
