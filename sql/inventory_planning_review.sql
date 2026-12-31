-- Column order changed, so the old view must be dropped first
DROP VIEW IF EXISTS inventory_planning_review;

CREATE VIEW inventory_planning_review AS
WITH inventory_metrics AS (
    SELECT
        "SKU_Name",
        "Warehouse_ID",
        "Batch_ID",
        "ATP",
        "Avg_Daily_Sales",
        "Lead_Time_Demand",
        "Lead_Time_Days",
        "Days_of_Cover",

        CASE
            WHEN "ATP" IS NULL
                OR "Avg_Daily_Sales" IS NULL
                OR "Lead_Time_Demand" IS NULL
                OR "Lead_Time_Days" IS NULL
                OR insufficient_for_allocation IS NULL
                OR insufficient_until_replenishment IS NULL
                THEN 'Data check'

            WHEN insufficient_for_allocation IS TRUE
                THEN 'P1'

            WHEN insufficient_for_allocation IS FALSE
                AND insufficient_until_replenishment IS TRUE
                THEN 'P2'

            ELSE 'No exception'
        END AS review_priority

    FROM inventory_planning_snapshot
)

SELECT
    *,

    -- Stable unique key: used by Power Automate to avoid logging the same exception twice
    CONCAT_WS('|', "SKU_Name", "Warehouse_ID", "Batch_ID") AS exception_id,

    CASE
        WHEN review_priority = 'P1'
            THEN 'On-hand inventory is insufficient to cover existing allocations.'

        WHEN review_priority = 'P2'
            THEN 'Remaining available stock is below estimated demand during replenishment lead time.'

        WHEN review_priority = 'Data check'
            THEN 'Required inventory, demand or lead-time data, or exception flags, are missing.'

        ELSE 'Neither allocation nor replenishment coverage checks triggered an exception.'
    END AS flag_reason,

    CASE
        WHEN review_priority = 'P1'
            THEN 'Verify physical stock, reserved and committed quantities; review allocation priorities and incoming stock.'

        WHEN review_priority = 'P2'
            THEN 'Check open purchase orders and expected arrival dates; assess whether replenishment can be expedited or stock transferred from another warehouse.'

        WHEN review_priority = 'Data check'
            THEN 'Verify missing inputs against source data and recalculate inventory metrics.'

        ELSE 'Continue routine monitoring of stock availability and demand.'
    END AS suggested_check

FROM inventory_metrics;

select * from inventory_planning_review;