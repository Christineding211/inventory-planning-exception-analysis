# Inventory Planning Exception Analysis & Tracking
[English](README.md) | **繁體中文**

將庫存快照轉成附有優先級、標記原因與建議檢查事項的檢查清單，再以 Power Automate Desktop 一鍵通知新增異常並記錄後續處理狀態。使用 Python、PostgreSQL、Power Automate Desktop 與 Power BI。

![Inventory Planning Exception Dashboard](images/inventory_planning_dashboard.png)
![Inventory Exception Tracking](images/Inventory%20Exception%20Tracking.png)

---
 
## 重點摘要
 
| | 結果 |
| --- | --- |
| **需要檢查** | 1,000 筆庫存紀錄中有 **322 筆（32.2%）** 被標為規劃異常 |
| **最緊急** | **28 筆（2.8%）** ATP 已經是負數，現有庫存不足以支應已承諾的配置 → 列為 **P1** |
| **主要風險** | **294 筆（29.4%）** → 列為 **P2**：現在還夠用，但撐不到下一批補貨抵達；佔全部異常的 **91%** |
| **倉庫差異** | 5 個倉庫的異常率介於 **28.6%–36.4%**，WHDPS 最高（80 筆，36.36%） |
| **通知與追蹤** | 一鍵更新資料，**只通知新增異常**，並記錄處理狀態；資料不變時再次執行，新增通知為 **0 筆** |
 
---

## 1. 專案背景與要解決的問題（Business Problem）

帳上有庫存，不代表扣除預留與承諾後仍足以支應需求。本專案比較可用庫存與補貨前置時間內的預估需求，協助規劃人員辨識「已分配需求不足」與「補貨前可能缺貨」的紀錄，並決定先檢查什麼、下一步確認什麼。

## 2. 核心指標與判斷邏輯（Metrics & Decision Rules）

### 指標定義

 
| 指標 | 公式 | 業務意義 |
| --- | --- | --- |
| **ATP**（Available-to-Promise） | `On Hand − Reserved − Committed` | 扣除既有預留與承諾後，真正還能分配的庫存 |
| **Lead-Time Demand** | `Avg Daily Sales × Lead Time Days` | 從現在到補貨抵達之間，預期會被消耗的量 |
| **Days of Cover** | `ATP ÷ Avg Daily Sales`（僅在 ATP ≥ 0 且日均銷量 > 0 時計算） | 現有可用庫存還能撐幾天 |


### 異常指標
| 旗標 | 條件 | 意義 |
| --- | --- | --- |
| `insufficient_for_allocation` | `ATP < 0` | 現有庫存不足以支應既有預留與承諾 |
| `insufficient_until_replenishment` | `ATP ≥ 0 AND ATP < Lead_Time_Demand` | 扣除既有配置後的可用量低於前置時間內的預估需求 |


### Review Priority 異常分類規則
 
`inventory_planning_review` View 依固定順序分類：**先排除缺值，再判斷 P1、P2**。缺少輸入的資料不會被誤判成「無異常」。兩個旗標的條件互斥，每筆資料只會落入一類。

```mermaid
flowchart TD
    S["每一筆 SKU × 倉庫 × 批次"] --> Q0{"必要欄位或旗標<br/>有 NULL ?"}
    Q0 -- 是 --> R0["Data check<br/>資料不完整，先補齊再計算"]
    Q0 -- 否 --> Q1{"insufficient_for_allocation<br/>（ATP &lt; 0）?"}
    Q1 -- 是 --> R1["P1 — Allocation Shortfall<br/>既有承諾已超過可用庫存"]
    Q1 -- 否 --> Q2{"insufficient_until_replenishment<br/>（0 ≤ ATP &lt; Lead-Time Demand）?"}
    Q2 -- 是 --> R2["P2 — Stockout Risk Before Replenishment<br/>撐不到下一批補貨抵達"]
    Q2 -- 否 --> R3["No exception<br/>持續監控"]
```
> 必要欄位：`ATP`、`Avg_Daily_Sales`、`Lead_Time_Demand`、`Lead_Time_Days`，以及兩個異常旗標。`Days_of_Cover` 不列入，因為它在 ATP < 0 時本來就應該是 NULL。


## 3. 資料處理流程
 
```mermaid
flowchart LR
    A["Kaggle 資料集<br/>inventory_planning.xlsx<br/>1,000 列 × 37 欄"] --> B["Python / pandas<br/>型別轉換 · 資料品質檢查<br/>計算 ATP / LTD / Days of Cover"]
    B --> C[("PostgreSQL<br/>inventory_planning_snapshot")]
    C --> D["SQL Views<br/>整體指標 · 倉庫指標<br/>Review Queue"]
    D --> E["Power BI 第 1 頁<br/>Exception Dashboard<br/>Review Queue"]
    D --> F["匯出 CSV<br/>只含新增異常"]
    F --> G["Power Automate Desktop<br/>產生通知報告"]
    G --> H[("exception_log.csv<br/>每筆異常的處理狀態")]
    H --> I["Power BI 第 2 頁<br/>Exception Tracking"]
    H -. "排除未結案的異常" .-> F
```


### 資料來源

資料來自 Kaggle 公開資料集 [Inventory Management – Grocery Industry](https://www.kaggle.com/datasets/mustofaahmad/inventory-management-grocery-industry)，涵蓋 SKU、供應商、倉庫、庫存數量、前置時間、需求預測、採購與到期日、盤點差異及庫存狀態等 37 個欄位。

### Python 資料清理與驗證
 
| 檢查項目 | 處理方式 / 結果 |
| --- | --- |
| 日期欄位 | 確認皆為 `datetime64` |
| 數值欄位 | 數量、前置時間、預測、再訂購點、差異等欄位轉為 numeric，**無轉換失敗** |
| 小數格式 | `Avg_Daily_Sales` 使用歐式小數逗號（`25,49`），統一轉為 `25.49` |
| 重複資料 | 以 `SKU_Name + Warehouse_ID + Batch_ID` 為鍵檢查，**無重複** |
| 缺失值 | 僅選填欄位 `Notes` 有 834 筆缺值；關鍵日期與數值欄位無缺值 |
 
清理後的快照寫入 PostgreSQL `inventory_planning_snapshot`（每次執行時更新全部資料），保留規劃判斷需要的欄位：SKU、倉庫、批次、各類庫存數量、ATP、日均銷量、前置時間、前置時間需求、風險旗標與可用天數。

### 分析資料層（SQL Views）
 
在 PostgreSQL 建立三個 View，供 Power BI 第 1 頁與異常匯出使用，指標邏輯集中在資料庫，報表端只負責呈現：
 
| View | 用途 |
| --- | --- |
| `inventory_planning_metrics` | 全體紀錄數、各類異常筆數與比例，以及缺失旗標統計 |
| `warehouse_except_metrics` | 各倉庫總筆數、異常筆數與異常率 |
| `inventory_planning_review` | 每筆紀錄的優先級、判斷指標、標記原因、建議檢查事項與唯一編號 `exception_id` |
 
---

## 4. Power BI 視覺化成果與數據洞察（Dashboard & Key Findings）

![Inventory Planning Exception Dashboard](images/inventory_planning_dashboard.png)

### Key Findings
 
**① 每 3 筆就有 1 筆需要檢查，但真正緊急的只有 2.8%**
322 筆（32.2%）被標為需檢查。其中 ATP 已為負的配置不足只有 28 筆（2.8%），範圍小、可以立即處理；28 筆 P1 的 ATP 落在 −56 到 −672 之間。

**② 主要風險不在「現在缺貨」，而在「補貨前缺貨」**
294 筆（29.4%）目前還能滿足既有配置，但可用量低於前置時間內的需求，佔全部異常的 **91%**。這代表問題重點在**補貨節奏與前置時間**，而不是單純的庫存不足。

**③ 異常普遍分布在各倉庫，比較像系統性問題**
5 個倉庫的異常率都落在 28.6%–36.4%，差距約 7.8 個百分點，沒有單一倉庫明顯失控。這種分布比較可能來自共同因素（例如補貨參數、前置時間設定），而不是個別倉庫的作業問題。

**④ 看筆數和看比例，優先順序不同**
 
| 倉庫 | 總筆數* | 異常筆數 | 異常率 | 筆數排名 | 比例排名 |
| --- | ---: | ---: | ---: | :---: | :---: |
| WHDPS | 220 | 80 | 36.36% | 1 | 1 |
| WHBDG | 220 | 70 | 31.82% | 2 | 3 |
| WHSBY | 198 | 66 | 33.33% | 3 | 2 |
| WHMDN | 189 | 54 | 28.57% | 4 | 5 |
| WHJKT | 173 | 52 | 30.06% | 5 | 4 |

<sub>*資料來源：`warehouse_except_metrics` View，合計 1,000 筆。</sub>
 
- **WHDPS** 在兩項指標都排第一，是第一個要檢視的倉庫。
- **WHDPS 與 WHBDG** 資料量相同（各 220 筆），但 WHDPS 多了 10 筆異常，可以優先比較兩倉的補貨設定。
- **WHSBY** 筆數排第 3，但異常率排第 2，單看筆數會低估它的風險。

### Review Queue：從指標到行動
 
報表下方的 Review Queue 來自 `inventory_planning_review` View，每一筆都帶有優先級、判斷依據（`ATP`、`Lead_Time_Demand`）、標記原因（`flag_reason`）與建議動作（`suggested_check`），規劃人員可以照順序直接處理：
 
| 順序 | 分類 | SQL 條件 | 筆數 | 建議檢查事項 |
| :---: | --- | --- | ---: | --- |
| 1 | **Data check** | 必要欄位或任一異常旗標為 NULL | 0 | 核對來源資料，補齊必要輸入後重新計算 |
| 2 | **P1 — Allocation Shortfall** | `insufficient_for_allocation IS TRUE` | 28 | 核對實體庫存、預留與承諾數量，檢視配置優先順序及在途庫存 |
| 3 | **P2 — Stockout Risk Before Replenishment** | `insufficient_for_allocation IS FALSE`<br/>且 `insufficient_until_replenishment IS TRUE` | 294 | 確認未結採購單與預計到貨日，評估是否需要加速補貨或跨倉調撥 |
| 4 | **No exception** | 以上皆未觸發 | 678 | 持續監控庫存與需求 |
 
---
 
## 5. 異常通知與追蹤

報表要有人打開才有用。Power Automate Desktop 流程會把檢查清單整理成一份簡短的**新增異常**報告，並記錄哪些異常還沒處理完。

### 流程步驟

| 步驟 | 動作 | 目的 |
| :---: | --- | --- |
| 1 | 執行 `scripts/run_pipeline.py` | 更新 PostgreSQL 與 View，並匯出 CSV |
| 2 | Python 執行失敗時顯示錯誤並停止 | 避免用舊檔案產生報告 |
| 3 | 讀取 `new_exceptions.csv`，沒有資料就停止 | 沒有新異常就不通知 |
| 4 | 逐筆檢查：列出每筆 P1，P2 只計算筆數 | 報告夠短，才方便採取行動 |
| 5 | 寫入 `notification.txt` | 產生通知報告 |
| 6 | 將新增異常附加到 `exception_log.csv` | 開始追蹤 |

第一次執行的報告（節錄）：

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

### 如何避免重複通知

每筆異常以 `SKU + 倉庫 + 批次`（`exception_id`）識別。只用 SKU 和倉庫不夠，因為同一倉庫的同一 SKU 可能有多個批次。腳本會將目前的異常與追蹤紀錄比對：

| 紀錄中的狀態 | 下次執行仍為異常 | 結果 |
| --- | --- | --- |
| 沒有紀錄 | 是 | 視為新增異常並通知 |
| `Open` 或 `In review` | 是 | 不重複通知 |
| `Closed` | 是 | 再次通知，因為問題仍然存在 |

第一次執行：新增 322 筆紀錄。以相同資料再次執行：新增 0 筆，紀錄沒有增加。

### 異常追蹤頁

![Inventory Exception Tracking](images/Inventory%20Exception%20Tracking.png)

Power BI 第 2 頁讀取 `exception_log.csv`，呈現未結案異常、各倉庫的處理狀態與追蹤清單。規劃人員在紀錄中更新 `status`（`Open` → `In review` → `Closed`）。本專案使用公開資料，沒有實際處理過程，因此圖中 322 筆皆為 `Open`。

---

## 6. 資料限制與後續改善
 
| 限制 | 影響 | 後續方向 |
| --- | --- | --- |
| 單一時間點快照 | 無法觀察庫存與需求的變化趨勢 | 定期寫入快照，並與異常追蹤紀錄對照 |
| ATP 未扣除 Damaged 數量 | 可用量可能被高估，實際異常可能更多 | 將損壞品納入 ATP 計算並比較差異 |
| 以日均銷量估計需求 | 未考量季節性與需求波動 | 改用需求預測欄位，或加入需求變異 |
| 未考量安全庫存 | 補貨前風險的門檻可能偏寬鬆 | 加入 Safety Stock，改用 `ATP < LTD + SS` 判斷 |
| 流程需手動啟動 | 有人執行時才會發現異常 | 設定排程（需要 Power Automate 付費授權） |
| 通知為文字檔 | 規劃人員需自行開啟報告 | 改以 Email 或 Teams 發送 |
| 處理狀態在 CSV 中更新 | 適合單人使用，也沒有記錄由誰、何時結案 | 將紀錄移至 PostgreSQL 或 SharePoint 清單，並加入負責人、結案日期與處理結果 |
| Kaggle 公開資料集 | 數值分布不一定反映真實企業情境 | 以方法論驗證為主，結論需搭配實際資料確認 |
 
---
 
## 專案結構
 
```text
.
├── README.md
├── README.zh-TW.md
├── docker-compose.yml               # PostgreSQL 環境
├── notebooks/
│   ├── 01_data_exploration.ipynb    # 資料清理、指標計算、匯入 PostgreSQL
│   └── inventory_planning.xlsx      # Kaggle 原始資料
├── scripts/
│   └── run_pipeline.py              # 一個指令完成清理、匯入、建立 View 與匯出 CSV
├── sql/
│   ├── inventory_planning_metrics.sql   # 整體異常指標 View
│   ├── warehouse_except_metrics.sql     # 倉庫別異常率 View
│   └── inventory_planning_review.sql    # Review Queue：優先級、原因與建議動作
└── images/
    ├── inventory_planning_dashboard.png
    └── Inventory Exception Tracking.png
```


## 如何執行

**1. 啟動 PostgreSQL。** 建立 `.env` 檔，內容為 `POSTGRES_PASSWORD=<你的密碼>`，再執行：

```bash
docker compose up -d
```

**2. 執行 pipeline。** 會匯入資料、建立 View 並匯出 CSV。輸出資料夾需事先建立。

```bash
pip install pandas openpyxl sqlalchemy psycopg2-binary
python scripts/run_pipeline.py --out "<輸出資料夾>"
```

若未設定環境變數 `PGPASSWORD`，腳本會詢問資料庫密碼。由 Power Automate 執行時無法輸入密碼，因此必須先設定。可用 `--input` 指定其他欄位相同的 Excel 檔。

| 輸出檔案 | 內容 |
| --- | --- |
| `inventory_exceptions.csv` | 目前所有異常 |
| `new_exceptions.csv` | 追蹤紀錄中沒有未結案項目的異常 |
| `exception_log.csv` | 追蹤紀錄；腳本建立標題列，Power Automate 新增資料 |

**3. 依[第 5 節](#5-異常通知與追蹤)的步驟建立 Power Automate Desktop 流程。**

**4. 連接 Power BI**：第 1 頁讀取 PostgreSQL View，第 2 頁讀取 `exception_log.csv`，並在 Power Query 移除空白資料列。

`notebooks/01_data_exploration.ipynb` 保留資料探索與規則建立的過程，執行 pipeline 時不需要使用。
