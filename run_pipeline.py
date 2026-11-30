"""
Run the weekly reporting pipeline.

    python run_pipeline.py                  # process new files in data/incoming, build the report
    python run_pipeline.py --config my.toml

Safe to run as often as you like (e.g. every hour from Task Scheduler / cron): files that were
already loaded - even under a different name - are skipped, so nothing is double counted.
"""
import argparse
import logging
import sys
import tomllib
from pathlib import Path

from pipeline import extract, load, report, validate

ROOT = Path(__file__).parent


def setup_logging(log_dir: Path):
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
                        handlers=[logging.FileHandler(log_dir / "pipeline.log", encoding="utf-8"),
                                  logging.StreamHandler(sys.stdout)])


def run(config_path: Path) -> dict:
    cfg = tomllib.loads(config_path.read_text(encoding="utf-8"))
    paths = {k: (ROOT / v) for k, v in cfg["paths"].items()}
    setup_logging(paths["logs"])
    log = logging.getLogger("pipeline")
    paths["quarantine"].mkdir(parents=True, exist_ok=True)

    con = load.connect(paths["warehouse"])
    stats = {"files_seen": 0, "files_loaded": 0, "files_skipped": 0, "files_failed": 0,
             "rows_loaded": 0, "rows_rejected": 0}

    for f in extract.list_incoming(paths["incoming"]):
        stats["files_seen"] += 1
        h = extract.file_hash(f)
        if (prev := load.already_loaded(con, h)):
            log.info("SKIP %s - identical content already loaded as %s", f.name, prev)
            stats["files_skipped"] += 1
            continue
        try:
            result = validate.validate(extract.read_export(f), cfg["validation"])
        except validate.SchemaError as e:
            log.error("REJECT FILE %s - %s", f.name, e)
            stats["files_failed"] += 1
            continue
        if len(result.rejected):
            result.rejected.to_csv(paths["quarantine"] / f"{f.stem}_rejected.csv", index=False)
        n = load.load_file(con, result.valid, f.name, h, len(result.rejected), result.summary)
        log.info("LOAD %s - %d rows loaded, %d rejected %s", f.name, n, len(result.rejected), result.summary or "")
        stats["files_loaded"] += 1
        stats["rows_loaded"] += n
        stats["rows_rejected"] += len(result.rejected)

    con.executescript((ROOT / "pipeline" / "transform.sql").read_text(encoding="utf-8"))
    if con.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
        log.warning("warehouse is empty - no report built")
        return stats
    xlsx = report.build_excel(con, paths["reports"], cfg["report"]["company_name"], cfg["report"]["top_n_products"])
    html = report.build_email(con, paths["reports"], cfg["report"]["company_name"], stats["rows_rejected"])
    show = lambda p: p.relative_to(ROOT) if p.is_relative_to(ROOT) else p  # noqa: E731
    log.info("REPORT %s", show(xlsx))
    log.info("EMAIL  %s", show(html))
    log.info("DONE %s", stats)
    con.close()
    return stats


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=ROOT / "config.toml")
    run(ap.parse_args().config)
