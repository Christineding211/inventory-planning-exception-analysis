"""Refresh the inventory snapshot and export the exception files for Power Automate Desktop.

Excel -> clean and calculate -> PostgreSQL -> SQL views -> CSV files in --out:
    inventory_exceptions.csv  every current exception
    new_exceptions.csv        only those without an unclosed entry in the log
    exception_log.csv         tracking log; created once, then only read here
                              (Power Automate Desktop appends, the planner edits status)

Same cleaning and rules as notebooks/01_data_exploration.ipynb.

Usage (from the repository root):
    python scripts/run_pipeline.py --out "C:/inventory-exceptions"

The database password is read from PGPASSWORD, or asked for if it is not set.
"""
import argparse
import os
from datetime import datetime
from getpass import getpass
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[1]
TABLE = "inventory_planning_snapshot"
SQL_FILES = [
    "inventory_planning_metrics.sql",
    "warehouse_except_metrics.sql",
    "inventory_planning_review.sql",
]
SNAPSHOT_COLUMNS = [
    "SKU_Name", "Warehouse_ID", "Batch_ID", "Quantity_On_Hand", "Quantity_Reserved",
    "Quantity_Committed", "Damaged_Qty", "ATP", "Avg_Daily_Sales", "Lead_Time_Demand",
    "insufficient_for_allocation", "insufficient_until_replenishment",
    "Lead_Time_Days", "Days_of_Cover",
]


def build_snapshot(path):
    df = pd.read_excel(path)

    for col in ["Quantity_On_Hand", "Quantity_Reserved", "Quantity_Committed",
                "Damaged_Qty", "Lead_Time_Days"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    # Decimal commas: 25,49 -> 25.49
    df["Avg_Daily_Sales"] = pd.to_numeric(
        df["Avg_Daily_Sales"].astype("string").str.replace(",", ".", regex=False),
        errors="coerce",
    ).astype("float64")

    key = ["SKU_Name", "Warehouse_ID", "Batch_ID"]
    if df[key].isna().any().any() or df.duplicated(key).any():
        raise ValueError("SKU_Name + Warehouse_ID + Batch_ID must be filled in and unique.")

    df["ATP"] = df["Quantity_On_Hand"] - df["Quantity_Reserved"] - df["Quantity_Committed"]
    df["Lead_Time_Demand"] = df["Avg_Daily_Sales"] * df["Lead_Time_Days"]
    # Flags use the unrounded demand, as in the notebook
    df["insufficient_for_allocation"] = df["ATP"] < 0
    df["insufficient_until_replenishment"] = (df["ATP"] >= 0) & (df["ATP"] < df["Lead_Time_Demand"])

    can_calculate = (df["ATP"] >= 0) & (df["Avg_Daily_Sales"] > 0)
    df["Days_of_Cover"] = df["ATP"] / df["Avg_Daily_Sales"].where(can_calculate)
    df[["Lead_Time_Demand", "Days_of_Cover"]] = df[["Lead_Time_Demand", "Days_of_Cover"]].round(2)
    return df[SNAPSHOT_COLUMNS]


def load(engine, snapshot):
    """Replace the rows, not the table: dropping it fails once views depend on it."""
    table_exists = inspect(engine).has_table(TABLE)
    with engine.begin() as conn:  # one transaction: all or nothing
        if table_exists:
            conn.execute(text(f"TRUNCATE TABLE {TABLE}"))
        snapshot.to_sql(TABLE, conn, if_exists="append", index=False)
        for name in SQL_FILES:
            conn.exec_driver_sql((ROOT / "sql" / name).read_text(encoding="utf-8"))


def read_exceptions(engine):
    rows = pd.read_sql(
        """
        SELECT exception_id, review_priority, "SKU_Name" AS sku_name,
               "Warehouse_ID" AS warehouse_id, "Batch_ID" AS batch_id,
               "ATP" AS atp, "Lead_Time_Demand" AS lead_time_demand,
               flag_reason, suggested_check
        FROM inventory_planning_review
        WHERE review_priority <> 'No exception'
        ORDER BY review_priority, "ATP" - "Lead_Time_Demand"
        """,
        engine,
    )
    rows["detected_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows["status"] = "Open"
    return rows


def export(rows, out):
    log_path = out / "exception_log.csv"
    if not log_path.exists():
        rows.head(0).to_csv(log_path, index=False)  # header only

    log = pd.read_csv(log_path, dtype=str)
    unclosed = log.loc[log["status"].str.strip().str.lower() != "closed", "exception_id"]
    new = rows[~rows["exception_id"].isin(unclosed)]

    rows.to_csv(out / "inventory_exceptions.csv", index=False)
    new.to_csv(out / "new_exceptions.csv", index=False)
    return new


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path, help="output folder")
    parser.add_argument("--input", type=Path, default=ROOT / "notebooks" / "inventory_planning.xlsx")
    args = parser.parse_args()
    if not args.out.is_dir():
        parser.error(f"folder not found: {args.out}")

    engine = create_engine(URL.create(
        "postgresql+psycopg2",
        username=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASSWORD") or getpass("PostgreSQL password: "),
        host=os.getenv("PGHOST", "localhost"),
        port=int(os.getenv("PGPORT", "5432")),
        database=os.getenv("PGDATABASE", "inventory_planning"),
    ))
    load(engine, build_snapshot(args.input))
    rows = read_exceptions(engine)
    new = export(rows, args.out)

    for label, data in [("All", rows), ("New", new)]:
        count = data["review_priority"].value_counts()
        print(f"{label}: P1 {count.get('P1', 0)} | P2 {count.get('P2', 0)} | "
              f"Data check {count.get('Data check', 0)}")


if __name__ == "__main__":
    main()
