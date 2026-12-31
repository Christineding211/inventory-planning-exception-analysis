# Inventory Planning Exception Analysis & Tracking
**English** | [繁體中文](README.zh-TW.md)

Turning a raw inventory snapshot into a prioritised review queue for inventory planners — each exception comes with a priority, a reason, and a recommended next check. A one-click Power Automate Desktop flow then reports new exceptions and logs them for follow-up. Built with Python, PostgreSQL, Power Automate Desktop and Power BI.

![Inventory Planning Exception Dashboard](images/inventory_planning_dashboard.png)

![Inventory Exception Tracking](images/Inventory%20Exception%20Tracking.png)

---

## Summary

| | Result |
| --- | --- |
| **Needs review** | **322 of 1,000 inventory records (32.2%)** are flagged as planning exceptions |
| **Most urgent** | **28 records (2.8%)** already have negative ATP — on-hand stock cannot cover existing allocations → **P1** |
| **Main risk** | **294 records (29.4%)** → **P2**: stock covers current allocations but will run out before replenishment arrives; **91%** of all exceptions |
| **By warehouse** | Exception rates range from **28.6% to 36.4%** across five warehouses; WHDPS is highest (80 records, 36.36%) |
| **Notification & tracking** | One click refreshes the data, reports **only new exceptions** and logs them with a status; a second run on unchanged data reported **0** |

---

## 1. Business Problem

Stock on the books is not the same as stock that can be promised. Once reservations and commitments are deducted, what remains may not cover demand — or may not last until the next delivery. This project compares available stock against expected demand over the replenishment lead time, helping planners identify records with an **allocation shortfall** or a **stock-out risk before replenishment**, and decide what to check first and what to confirm next.

---

## 2. Metrics & Decision Rules

### Metric Definitions

| Metric | Formula | Business meaning |
| --- | --- | --- |
| **ATP** (Available-to-Promise) | `On Hand − Reserved − Committed` | Stock genuinely available after existing reservations and commitments |
| **Lead-Time Demand** | `Avg Daily Sales × Lead Time Days` | Expected consumption between now and the arrival of replenishment |
| **Days of Cover** | `ATP ÷ Avg Daily Sales` (only when ATP ≥ 0 and daily sales > 0) | How many days the available stock will last |

### Exception Flags

| Flag | Condition | Meaning |
| --- | --- | --- |
| `insufficient_for_allocation` | `ATP < 0` | On-hand stock cannot cover existing reservations and commitments |
| `insufficient_until_replenishment` | `ATP ≥ 0 AND ATP < Lead_Time_Demand` | Available stock after allocations is below expected lead-time demand |

### Review Priority Rules

The `inventory_planning_review` view classifies records in a fixed order: **missing data is screened out first, then P1 and P2 are assessed**. This prevents incomplete records from being mistaken for "no exception". The two flags are mutually exclusive, so each record falls into exactly one category.

```mermaid
flowchart TD
    S["Each SKU × Warehouse × Batch record"] --> Q0{"Any required field<br/>or flag is NULL?"}
    Q0 -- Yes --> R0["Data check<br/>Incomplete data — fix and recalculate"]
    Q0 -- No --> Q1{"insufficient_for_allocation<br/>(ATP &lt; 0)?"}
    Q1 -- Yes --> R1["P1 — Allocation Shortfall<br/>Commitments exceed available stock"]
    Q1 -- No --> Q2{"insufficient_until_replenishment<br/>(0 ≤ ATP &lt; Lead-Time Demand)?"}
    Q2 -- Yes --> R2["P2 — Stock-out Risk Before Replenishment<br/>Will not last until the next delivery"]
    Q2 -- No --> R3["No exception<br/>Routine monitoring"]
```

> Required fields: `ATP`, `Avg_Daily_Sales`, `Lead_Time_Demand`, `Lead_Time_Days` and both exception flags. `Days_of_Cover` is excluded because it is expected to be NULL whenever ATP < 0.

---

## 3. Data Pipeline

```mermaid
flowchart LR
    A["Kaggle dataset<br/>inventory_planning.xlsx<br/>1,000 rows × 37 columns"] --> B["Python / pandas<br/>Type conversion · Data quality checks<br/>ATP / LTD / Days of Cover"]
    B --> C[("PostgreSQL<br/>inventory_planning_snapshot")]
    C --> D["SQL Views<br/>Overall metrics · Warehouse metrics<br/>Review queue"]
    D --> E["Power BI — page 1<br/>Exception Dashboard<br/>Review Queue"]
    D --> F["CSV export<br/>New exceptions only"]
    F --> G["Power Automate Desktop<br/>Notification report"]
    G --> H[("exception_log.csv<br/>Status per exception")]
    H --> I["Power BI — page 2<br/>Exception Tracking"]
    H -. "skip unclosed exceptions" .-> F
```

### Data Source

Public Kaggle dataset [Inventory Management – Grocery Industry](https://www.kaggle.com/datasets/mustofaahmad/inventory-management-grocery-industry), with 37 columns covering SKUs, suppliers, warehouses, stock quantities, lead times, demand forecasts, purchase and expiry dates, audit variances and inventory status.

### Data Cleaning & Validation (Python)

| Check | Treatment / Result |
| --- | --- |
| Date fields | All confirmed as `datetime64` |
| Numeric fields | Quantity, lead-time, forecast, reorder and variance fields converted to numeric — **no conversion failures** |
| Decimal format | `Avg_Daily_Sales` used decimal commas (`25,49`), standardised to `25.49` |
| Duplicates | Checked on `SKU_Name + Warehouse_ID + Batch_ID` — **no duplicates** |
| Missing values | Only the optional `Notes` field has missing values (834); no gaps in key date or numeric fields |

The cleaned snapshot is written to PostgreSQL as `inventory_planning_snapshot` (all rows are replaced on each run). It keeps the fields needed for planning decisions: SKU, warehouse, batch, stock quantities, ATP, average daily sales, lead time, lead-time demand, exception flags and days of cover.

### Analytical Layer (SQL Views)

Three PostgreSQL views feed the first Power BI page and the exception export, keeping the metric logic in the database and leaving the report to handle presentation only:

| View | Purpose |
| --- | --- |
| `inventory_planning_metrics` | Total records, exception counts and percentages, plus a missing-flag check |
| `warehouse_except_metrics` | Record count, exception count and exception rate by warehouse |
| `inventory_planning_review` | Priority, supporting metrics, flag reason, suggested check and a unique `exception_id` for every record |

---

## 4. Dashboard & Key Findings

![Inventory Planning Exception Dashboard](images/inventory_planning_dashboard.png)

### Key Findings

**① One in three records needs review — but only 2.8% is urgent**
322 records (32.2%) are flagged for review. Only 28 (2.8%) have negative ATP, a small enough set to act on immediately; ATP across these 28 P1 records ranges from −56 to −672.

**② The main risk is not today's shortage, but running out before replenishment**
294 records (29.4%) can still meet existing allocations, but their available stock falls short of lead-time demand. They make up **91%** of all exceptions, which points to **replenishment timing and lead times** rather than a simple lack of stock — a risk that ATP alone would not reveal.

**③ Exceptions are spread evenly across warehouses, suggesting a systemic cause**
All five warehouses sit between 28.6% and 36.4%, a spread of about 7.8 percentage points, with no single outlier. This pattern is more likely driven by shared factors (such as replenishment parameters or lead-time settings) than by operational issues at individual sites.

**④ Ranking by count and by rate gives different priorities**

| Warehouse | Total records* | Exceptions | Exception rate | Rank by count | Rank by rate |
| --- | ---: | ---: | ---: | :---: | :---: |
| WHDPS | 220 | 80 | 36.36% | 1 | 1 |
| WHBDG | 220 | 70 | 31.82% | 2 | 3 |
| WHSBY | 198 | 66 | 33.33% | 3 | 2 |
| WHMDN | 189 | 54 | 28.57% | 4 | 5 |
| WHJKT | 173 | 52 | 30.06% | 5 | 4 |

<sub>*Source: `warehouse_except_metrics` view; 1,000 records in total.</sub>

- **WHDPS** ranks first on both measures and should be reviewed first.
- **WHDPS and WHBDG** hold the same number of records (220 each), yet WHDPS has 10 more exceptions — comparing their replenishment settings is a sensible next step.
- **WHSBY** ranks third by count but second by rate; looking at counts alone would understate its risk.

### Review Queue: From Metrics to Action

The Review Queue at the bottom of the dashboard comes from the `inventory_planning_review` view. Each record carries a priority, supporting figures (`ATP`, `Lead_Time_Demand`), a flag reason (`flag_reason`) and a recommended action (`suggested_check`), so planners can work through it in order:

| Order | Category | SQL condition | Records | Suggested check |
| :---: | --- | --- | ---: | --- |
| 1 | **Data check** | Any required field or exception flag is NULL | 0 | Verify inputs against source data and recalculate |
| 2 | **P1 — Allocation Shortfall** | `insufficient_for_allocation IS TRUE` | 28 | Verify physical stock, reserved and committed quantities; review allocation priorities and incoming stock |
| 3 | **P2 — Stock-out Risk Before Replenishment** | `insufficient_for_allocation IS FALSE`<br/>and `insufficient_until_replenishment IS TRUE` | 294 | Check open purchase orders and expected arrival dates; assess expediting or inter-warehouse transfers |
| 4 | **No exception** | None of the above | 678 | Continue routine monitoring of stock and demand |

---

## 5. Notification & Tracking

A dashboard only helps when someone opens it. The Power Automate Desktop flow turns the review queue into a short report of what is **new**, and keeps a log of what is still unresolved.

### Flow Steps

| Step | Action | Why |
| :---: | --- | --- |
| 1 | Run `scripts/run_pipeline.py` | Refresh PostgreSQL and the views, then export the CSV files |
| 2 | Stop and show the error if Python fails | Avoid reporting from outdated files |
| 3 | Read `new_exceptions.csv`; stop if it is empty | No new exceptions, no notification |
| 4 | Loop through the rows: list each P1, count P2 | Keep the report short enough to act on |
| 5 | Write `notification.txt` | Notification report |
| 6 | Append the new rows to `exception_log.csv` | Start tracking them |

Report from the first run (shortened):

```text
Inventory Exception Report
New exceptions: 322
P1 - Allocation Shortfall: 28
P2 - Stock-out Risk: 294 (see new_exceptions.csv)

P1 action: Verify physical stock, reserved and committed quantities; review allocation priorities and incoming stock.

P1 items:
- Beverages Product 468 | WHMDN | BATCH8907 | ATP -175
...
```

### Avoiding Repeat Notifications

Each exception is identified by `SKU + Warehouse + Batch` (`exception_id`). SKU and warehouse alone are not enough, because one SKU can have several batches in the same warehouse. The script compares current exceptions with the log:

| In the log | Still an exception on the next run? | Result |
| --- | --- | --- |
| Not logged | Yes | Reported as new |
| `Open` or `In review` | Yes | Not reported again |
| `Closed` | Yes | Reported again, because the problem is still there |

First run: 322 new exceptions logged. Second run on the same data: 0 new, and the log did not grow.

### Exception Tracking Page

![Inventory Exception Tracking](images/Inventory%20Exception%20Tracking.png)

The second Power BI page reads `exception_log.csv` and shows unresolved exceptions, status by warehouse and a tracking list. The planner updates `status` in the log (`Open` → `In review` → `Closed`). All 322 exceptions are `Open` here because none has been worked on; this is a public dataset.

---

## 6. Limitations & Next Steps

| Limitation | Impact | Next step |
| --- | --- | --- |
| Single point-in-time snapshot | Trends in stock and demand cannot be observed | Store snapshots periodically and compare them with the exception log |
| Damaged quantity not deducted from ATP | Available stock may be overstated; actual exceptions may be higher | Include damaged stock in ATP and compare the results |
| Demand estimated from average daily sales | Seasonality and demand variability are not captured | Use the demand forecast field or incorporate demand variability |
| No safety stock | The stock-out risk threshold may be too lenient | Add safety stock and flag on `ATP < LTD + SS` |
| Flow is started manually | Exceptions are only found when someone runs it | Schedule the flow, which needs a premium Power Automate licence |
| Notification is a text file | Planners have to open the report themselves | Send it by email or Teams |
| Status is edited in a CSV file | Suits one user; no record of who closed an exception or when | Move the log to PostgreSQL or a SharePoint list, with owner, closing date and outcome |
| Public Kaggle dataset | Value distributions may not reflect a real business | Treat as a validation of the method; confirm conclusions with real data |

---

## Project Structure

```text
.
├── README.md
├── README.zh-TW.md
├── docker-compose.yml                   # PostgreSQL environment
├── notebooks/
│   ├── 01_data_exploration.ipynb        # Cleaning, metric calculation, load to PostgreSQL
│   └── inventory_planning.xlsx          # Raw Kaggle data
├── scripts/
│   └── run_pipeline.py                  # One command: clean, load, create views, export CSV files
├── sql/
│   ├── inventory_planning_metrics.sql   # Overall exception metrics view
│   ├── warehouse_except_metrics.sql     # Exception rate by warehouse view
│   └── inventory_planning_review.sql    # Review queue: priority, reason and suggested check
└── images/
    ├── inventory_planning_dashboard.png
    └── Inventory Exception Tracking.png
```

## How to Run

**1. Start PostgreSQL.** Create a `.env` file containing `POSTGRES_PASSWORD=<your password>`, then:

```bash
docker compose up -d
```

**2. Run the pipeline.** It loads the data, creates the views and exports the CSV files. The output folder must already exist.

```bash
pip install pandas openpyxl sqlalchemy psycopg2-binary
python scripts/run_pipeline.py --out "<output folder>"
```

The script asks for the database password unless the `PGPASSWORD` environment variable is set. Power Automate needs that variable, because nobody is there to type the password. Use `--input` to run it on another Excel file with the same columns.

| Output | Content |
| --- | --- |
| `inventory_exceptions.csv` | All current exceptions |
| `new_exceptions.csv` | Exceptions without an unclosed entry in the log |
| `exception_log.csv` | Tracking log; the script creates the header, Power Automate adds the rows |

**3. Build the Power Automate Desktop flow** with the steps in [section 5](#5-notification--tracking).

**4. Connect Power BI** to the PostgreSQL views (page 1) and `exception_log.csv` (page 2). Remove blank rows from the log in Power Query.

`notebooks/01_data_exploration.ipynb` shows how the data was explored and the rules were developed. It is not needed to run the pipeline.
