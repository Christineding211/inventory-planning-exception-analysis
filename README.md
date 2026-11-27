# Inventory Planning Exception Analysis
**English** | [繁體中文](README.zh-TW.md)

Turning a raw inventory snapshot into a prioritised review queue for inventory planners — each exception comes with a priority, a reason, and a recommended next check. Built with Python, PostgreSQL and Power BI.

![Inventory Planning Exception Dashboard](images/inventory_planning_dashboard.png)

---

## Summary

| | Result |
| --- | --- |
| **Needs review** | **322 of 1,000 inventory records (32.2%)** are flagged as planning exceptions |
| **Most urgent** | **28 records (2.8%)** already have negative ATP — on-hand stock cannot cover existing allocations → **P1** |
| **Main risk** | **294 records (29.4%)** → **P2**: stock covers current allocations but will run out before replenishment arrives; **91%** of all exceptions |
| **By warehouse** | Exception rates range from **28.6% to 36.4%** across five warehouses; WHDPS is highest (80 records, 36.36%) |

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
    D --> E["Power BI<br/>Exception Dashboard<br/>Review Queue"]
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

The cleaned snapshot is written to PostgreSQL as `inventory_planning_snapshot` (fully replaced on each run). It keeps the fields needed for planning decisions: SKU, warehouse, batch, stock quantities, ATP, average daily sales, lead time, lead-time demand, exception flags and days of cover.

### Analytical Layer (SQL Views)

Three PostgreSQL views feed Power BI, keeping the metric logic in the database and leaving the report to handle presentation only:

| View | Purpose |
| --- | --- |
| `inventory_planning_metrics` | Total records, exception counts and percentages, plus a missing-flag check |
| `warehouse_except_metrics` | Record count, exception count and exception rate by warehouse |
| `inventory_planning_review` | Priority, supporting metrics, flag reason and suggested check for every record |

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

## 5. Limitations & Next Steps

| Limitation | Impact | Next step |
| --- | --- | --- |
| Single point-in-time snapshot | Trends and the duration of exceptions cannot be observed | Store snapshots periodically and track whether exceptions are resolved |
| Damaged quantity not deducted from ATP | Available stock may be overstated; actual exceptions may be higher | Include damaged stock in ATP and compare the results |
| Demand estimated from average daily sales | Seasonality and demand variability are not captured | Use the demand forecast field or incorporate demand variability |
| No safety stock | The stock-out risk threshold may be too lenient | Add safety stock and flag on `ATP < LTD + SS` |
| Public Kaggle dataset | Value distributions may not reflect a real business | Treat as a validation of the method; confirm conclusions with real data |

---

## Project Structure

```text
.
├── README.md
├── docker-compose.yml                   # PostgreSQL environment
├── notebooks/
│   ├── 01_data_exploration.ipynb        # Cleaning, metric calculation, load to PostgreSQL
│   └── inventory_planning.xlsx          # Raw Kaggle data
├── sql/
│   ├── inventory_planning_metrics.sql   # Overall exception metrics view
│   ├── warehouse_except_metrics.sql     # Exception rate by warehouse view
│   └── inventory_planning_review.sql    # Review queue: priority, reason and suggested check
└── images/
    └── inventory_planning_dashboard.png
```

## How to Run

```bash
# 1. Start PostgreSQL
docker compose up -d

# 2. Run notebooks/01_data_exploration.ipynb to clean the data and load inventory_planning_snapshot

# 3. Run the scripts in sql/ to create the analytical views

# 4. Connect Power BI to PostgreSQL and build the report from the views
```
