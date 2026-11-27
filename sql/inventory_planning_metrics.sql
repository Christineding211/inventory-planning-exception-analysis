
CREATE OR REPLACE VIEW inventory_planning_metrics AS
WITH metric_counts AS (
    SELECT
        COUNT(*) AS total_records,

        COUNT(*) FILTER (WHERE insufficient_for_allocation IS TRUE) AS insufficient_allocation_counts,

        COUNT(*) FILTER (WHERE insufficient_until_replenishment IS TRUE)AS insufficient_until_replenishment_counts,


        COUNT(*) FILTER (
            WHERE insufficient_for_allocation IS TRUE
               OR insufficient_until_replenishment IS TRUE
        ) AS need_check_counts,

        COUNT(*) FILTER (
            WHERE insufficient_for_allocation IS FALSE
              AND insufficient_until_replenishment IS FALSE
        ) AS no_exception_counts,

        COUNT(*) FILTER (
            WHERE insufficient_for_allocation IS NULL
               OR insufficient_until_replenishment IS NULL
        ) AS missing_flag_counts

    FROM inventory_planning_snapshot
)
SELECT
    total_records,

    insufficient_allocation_counts,
    ROUND(insufficient_allocation_counts * 100.0/ NULLIF(total_records, 0),2) AS pct_insufficient_allocation,
	insufficient_until_replenishment_counts,
	ROUND(insufficient_until_replenishment_counts * 100.0/ NULLIF(total_records, 0),2) AS pct_insufficient_until_replenishment,
	need_check_counts,
	ROUND(need_check_counts * 100.0/ NULLIF(total_records, 0),2) AS pct_need_check,
	no_exception_counts,
	ROUND(no_exception_counts * 100.0/ NULLIF(total_records, 0),2) AS pct_no_exception,
	missing_flag_counts
FROM metric_counts;
    
SELECT * FROM inventory_planning_metrics;


