"""End-to-end: run the whole pipeline in a temporary folder."""
import shutil
import sqlite3
from pathlib import Path

import pandas as pd

import run_pipeline

ROOT = Path(__file__).resolve().parents[1]


def make_env(tmp: Path) -> Path:
    incoming = tmp / "incoming"
    incoming.mkdir()
    base = dict(order_date="2024-10-07", region="North", product="Desk Lamp", category="Home",
                unit_price=39, discount=0.0)
    pd.DataFrame([{**base, "order_id": f"W1-{i}", "quantity": 1} for i in range(10)]
                 + [{**base, "order_id": "W1-bad", "quantity": -3}]).to_csv(incoming / "orders_w1.csv", index=False)
    base2 = {**base, "order_date": "2024-10-14"}
    pd.DataFrame([{**base2, "order_id": f"W2-{i}", "quantity": 2} for i in range(5)]).to_csv(
        incoming / "orders_w2.csv", index=False)
    shutil.copy(incoming / "orders_w1.csv", incoming / "RESEND_orders_w1.csv")  # same content, new name

    cfg = (ROOT / "config.toml").read_text(encoding="utf-8")
    for key, sub in [("incoming", "incoming"), ("quarantine", "quarantine"), ("warehouse", "wh.db"),
                     ("reports", "reports"), ("logs", "logs")]:
        old = next(l for l in cfg.splitlines() if l.strip().startswith(key))
        cfg = cfg.replace(old, f'{key} = "{(tmp / sub).as_posix()}"')
    path = tmp / "config.toml"
    path.write_text(cfg, encoding="utf-8")
    return path


def test_full_run_is_correct_and_idempotent(tmp_path):
    cfg = make_env(tmp_path)

    first = run_pipeline.run(cfg)
    assert first["files_loaded"] == 2
    assert first["files_skipped"] == 1          # the re-sent file
    assert first["rows_loaded"] == 15           # 10 + 5 good rows
    assert first["rows_rejected"] == 1          # negative quantity

    second = run_pipeline.run(cfg)
    assert second["files_loaded"] == 0 and second["rows_loaded"] == 0

    con = sqlite3.connect(tmp_path / "wh.db")
    total_rows, revenue = con.execute("SELECT COUNT(*), SUM(revenue) FROM orders").fetchone()
    assert total_rows == 15
    assert revenue == 10 * 39 + 5 * 2 * 39      # nothing double counted

    assert (tmp_path / "quarantine" / "orders_w1_rejected.csv").exists()
    reports = list((tmp_path / "reports").glob("Weekly_Sales_Report_*.xlsx"))
    assert len(reports) == 1 and reports[0].stat().st_size > 5000
    assert list((tmp_path / "reports").glob("email_summary_*.html"))
