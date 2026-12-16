# Metro Nashville Payroll Data Pipeline & Dashboard

This project downloads public Metro Nashville payroll records, normalizes pay
fields and department names, and presents the data in an interactive Streamlit
dashboard.

## Raw Data Source
https://datanashvillegov-nashville.hub.arcgis.com/datasets/e413edb1a0854c5ab58102b001249e24/explore

## Live URL
https://nashville-payroll-pipeline-cvksbwknnpqffpr3m3i3lb.streamlit.app/

## Features

- Selenium-based download from the Metro Nashville ArcGIS Hub dataset.
- Currency parsing with explicit errors for malformed values.
- Derived total and extra pay fields, mapped department branches, and
  chronological employee records.
- Dashboard summaries, fiscal-year comparisons, department/job-class drill
  downs, overtime analysis, charts, and searchable data tables.
- The dashboard loads a newly processed `Metro_Government.csv` in preference
  to the bundled `Metro_Government.csv.zip`.

## Requirements and installation

- Python 3.10 or later
- Firefox for automatic downloads. Selenium Manager can provision GeckoDriver
  on supported platforms.

```bash
git clone https://github.com/footballbum99/nashville-payroll-pipeline.git
cd nashville-payroll-pipeline
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
```

## Run the pipeline

Run the end-to-end download and normalization:

```bash
python scraper.py
```

The downloaded source is retained under `data/downloads/`; the normalized
`Metro_Government.csv` is written to the repository root, which is the same
file the dashboard reads. Existing source files are not removed.

To process an already-downloaded export without running Firefox:

```bash
python scraper.py --input /path/to/Metro_Government.csv
```

The source CSV must contain `Employee Name`, `Job Class`, `Home Business
Unit`, `Fiscal Year`, and all seven pay columns: `Regular Pay`, `Overtime
Pay`, `Supplemental Pay`, `Longevity`, `Bonuses`, `Payouts`, and `Other Pay`.
Empty pay values are treated as zero. Unrecognized non-empty pay values and
invalid fiscal years stop processing with an error instead of silently
altering payroll totals.

## Run the dashboard

```bash
streamlit run app.py
```

The dashboard uses the processed root-level CSV when present; otherwise, it
loads the bundled ZIP dataset. Data files downloaded or generated locally are
excluded from Git.

On Streamlit Community Cloud, `packages.txt` installs Firefox ESR and the
scraper launches it in headless mode for the **Refresh Data** button.

## Tests

```bash
python -m unittest discover -s tests -v
```
