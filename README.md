# ⚙️ Automated Weekly Reporting Pipeline

[![CI](https://github.com/pawan935/automated-reporting-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/pawan935/automated-reporting-pipeline/actions/workflows/ci.yml)

**The problem:** every Monday someone downloads the sales exports, fixes errors by hand, copies the data into Excel, rebuilds the pivot tables and emails a summary. That's 2–4 hours a week, and mistakes slip through.

**The solution:** a Python pipeline that does it all in seconds and is safe to run on a schedule:

```mermaid
flowchart LR
    A[📂 New CSV exports<br/>data/incoming] --> B[Extract<br/>+ file hash]
    B -->|already loaded?| S[⏭ Skip<br/>no double counting]
    B --> C[Validate<br/>8 data-quality rules]
    C -->|bad rows + reason| Q[🚫 Quarantine CSV]
    C -->|good rows| D[(SQLite warehouse<br/>one transaction per file)]
    D --> E[SQL views<br/>weekly KPIs, category,<br/>region, product]
    E --> F[📊 Excel report<br/>KPIs, charts, data quality]
    E --> G[✉️ HTML email summary]
```

**Skills:** Python ETL · data validation · SQL (SQLite) · idempotent loading · transactions · Excel automation (openpyxl) · HTML templating (Jinja2) · logging · configuration · **unit and end-to-end tests (pytest)** · **CI with GitHub Actions**

---

## 📊 Output

The Excel report is generated automatically (week-over-week KPIs, category and region breakdowns, top products, a chart, and a data-quality sheet):

![Report preview](docs/report_preview.png)

Sample outputs are in [`reports/`](reports/): the Excel workbook and an email-ready HTML summary.

## ✅ What makes it production-ready

| Feature | How |
|---|---|
| **Never double counts** | Each file's content hash is stored. A re-sent file (even renamed) is skipped, and order IDs are a primary key |
| **Bad data doesn't break it** | 8 rules (missing values, bad dates, negative quantities, unknown categories, discount range, duplicate IDs, and more). Bad rows go to `data/quarantine/` with a reason, and good rows still load |
| **All-or-nothing loads** | Rows and the load log are written in one transaction |
| **Safe to schedule** | Running it 10 times gives the same result as running it once (idempotent) |
| **Configurable** | Paths, allowed values and the company name live in [`config.toml`](config.toml), not in the code |
| **Auditable** | A `load_log` table plus `logs/pipeline.log` record every file loaded, skipped or rejected |
| **Tested** | 11 tests: every validation rule, plus an end-to-end run that checks idempotency and totals |
| **CI** | [GitHub Actions](.github/workflows/ci.yml) runs the tests and the pipeline on every push and uploads the report |

Sample run on 8 weekly files plus 1 re-sent duplicate:
```
LOAD orders_2024-W36.csv - 518 rows loaded, 15 rejected {'duplicate order_id in file': 4, 'quantity not a positive whole number': 3, ...}
...
SKIP RESEND_orders_2024-W36.csv - identical content already loaded as orders_2024-W36.csv
DONE {'files_seen': 9, 'files_loaded': 8, 'files_skipped': 1, 'rows_loaded': 4369, 'rows_rejected': 124}
```

---

## ▶️ Run it
```bash
pip install -r requirements.txt
python scripts/make_sample_data.py   # 8 weekly export files with realistic errors
python run_pipeline.py               # builds reports/Weekly_Sales_Report_<week>.xlsx
pytest -q                            # 11 tests
```

**Schedule it:** use Windows Task Scheduler or cron, e.g. every Monday at 07:00: `python run_pipeline.py`.
To use real data, point `paths.incoming` in `config.toml` at the folder where your system drops its exports.

## 📁 Structure
```
├── run_pipeline.py          # entry point (CLI)
├── config.toml              # paths and validation rules
├── pipeline/
│   ├── extract.py           # find files, hash, read safely
│   ├── validate.py          # data-quality rules with reasons
│   ├── load.py              # SQLite schema, idempotent transactional load
│   ├── transform.sql        # reporting views
│   └── report.py            # Excel workbook + HTML email
├── tests/                   # pytest: rules + end-to-end
├── scripts/make_sample_data.py
├── data/incoming/ data/quarantine/ reports/
└── .github/workflows/ci.yml
```

---
**Pawan Kumar** · Data Analyst · [Portfolio website](https://pawan-data-analyst.netlify.app/) · [LinkedIn](https://www.linkedin.com/in/pawankumar-data-analyst/) · [All projects](https://github.com/pawan935)
