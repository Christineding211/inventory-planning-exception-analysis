
CREATE OR REPLACE VIEW warehouse_except_metrics AS
WITH warehouse_except_count AS (
    SELECT
        "Warehouse_ID",

        COUNT(*) AS warehouse_record_counts,

        COUNT(*) FILTER (
            WHERE insufficient_for_allocation IS TRUE
               OR insufficient_until_replenishment IS TRUE
        ) AS warehouse_need_check_counts

    FROM inventory_planning_snapshot
    GROUP BY "Warehouse_ID"
)
SELECT
    "Warehouse_ID",
    warehouse_record_counts,
    warehouse_need_check_counts,
    ROUND(warehouse_need_check_counts * 100.0/ NULLIF(warehouse_record_counts, 0),2) AS pct_warehouse_except
	
FROM warehouse_except_count;

SELECT *
FROM warehouse_except_metrics
ORDER BY pct_warehouse_except DESC;