# ASPICE Compliance Dashboard — Power BI Setup Guide

Matches your Flask dashboard exactly:  
**Page 1 → Overview** | **Page 2 → Analytics** | **Page 3 → Team Details**

---

## STEP 1 — Load the 6 CSV Files

1. Open **Power BI Desktop** → click **Get Data** → choose **Text/CSV**
2. Load each file from `powerbi_data\` folder (repeat for all 6):

| File | Purpose |
|---|---|
| `violations.csv` | Main fact table — all open deviations |
| `resolved.csv` | Resolved deviations history |
| `kpi.csv` | Per-team compliance KPI metrics |
| `heatmap.csv` | Team × Process Area counts |
| `trend.csv` | Monthly new vs resolved |
| `aging_summary.csv` | Age bucket counts |

3. For each file, click **Transform Data** and set these types:

**violations:**
- `WI_Planned_Date`, `first_seen` → **Date**
- `days_overdue`, `age_days` → **Whole Number**
- `WI_Efforts` → **Decimal Number**
- `mailto_link` → **Text**, then **Column Tools → Data Category = Web URL** ← critical for email

**kpi:**
- `open`, `new`, `resolved`, `overdue`, `total_items` → **Whole Number**
- `compliance_score` → **Decimal Number**

4. Click **Close & Apply**

---

## STEP 2 — Create Relationships (Model view)

Go to **Model view** (left sidebar) and create these relationships:

```
violations[WI_Team]  →  kpi[team]          (Many-to-One)
violations[WI_Team]  →  heatmap[WI_Team]   (Many-to-One)
```

Leave `trend.csv` and `aging_summary.csv` unrelated (they are aggregated tables).

---

## STEP 3 — Create DAX Measures

Click on **violations** table → **New Measure** for each:

```dax
Total Items = DISTINCTCOUNT(violations[WI_Id])

Open Violations = COUNTROWS(violations)

High Severity = CALCULATE(COUNTROWS(violations), violations[severity] = "High")

Overdue Count = CALCULATE(COUNTROWS(violations), violations[age_bucket] = "Overdue")

Compliance Rate % = 
    VAR _open  = COUNTROWS(violations)
    VAR _total = DISTINCTCOUNT(violations[WI_Id]) * 4
    RETURN IF(_total = 0, 100, ROUND((1 - DIVIDE(_open, _total)) * 100, 1))

Avg Age Days = AVERAGE(violations[age_days])

Fresh Count      = CALCULATE(COUNTROWS(violations), violations[age_bucket] = "Fresh")
Aging Count      = CALCULATE(COUNTROWS(violations), violations[age_bucket] = "Aging")
Followup Count   = CALCULATE(COUNTROWS(violations), violations[age_bucket] = "Follow-up")
Overdue Bucket   = CALCULATE(COUNTROWS(violations), violations[age_bucket] = "Overdue")
```

Click on **heatmap** table → **New Measure**:

```dax
Pareto Cumulative % =
    VAR _thisVal = SUM(heatmap[violation_count])
    VAR _total   = CALCULATE(SUM(heatmap[violation_count]), ALL(heatmap))
    VAR _cumul   = CALCULATE(
                       SUM(heatmap[violation_count]),
                       FILTER(ALL(heatmap),
                           heatmap[violation_count] >= _thisVal))
    RETURN ROUND(DIVIDE(_cumul, _total) * 100, 1)
```

---

## STEP 4 — Create 3 Pages

Right-click each page tab at the bottom → **Rename**:
- Page 1 → **📋 Overview**
- Page 2 → **📈 Analytics**
- Page 3 → **🔍 Team Details**

---

## PAGE 1 — Overview

### A. Slicers (top row — like team & severity filter bar)
Insert **2 Slicer** visuals side by side:

**Slicer 1 — Team:**
- Field: `violations[WI_Team]`
- Format → Style = **Tile** (horizontal pills)
- Title = "Filter by Team"

**Slicer 2 — Severity:**
- Field: `violations[severity]`
- Format → Style = **Tile**
- Title = "Filter by Severity"

---

### B. 5 KPI Cards (row below slicers)
Insert **5 Card** visuals in a row:

| Card | Measure | Label |
|---|---|---|
| 1 | `Total Items` | Total Work Items |
| 2 | `Open Violations` | Open Violations |
| 3 | `High Severity` | High Severity |
| 4 | `Overdue Count` | Overdue (30d+) |
| 5 | `Compliance Rate %` | Compliance Rate |

**Format each card:**
- Format → Callout Value → Font size = 32, Bold = On
- Format → Category Label → show label
- For card 5 (Compliance Rate), set font color:
  - Conditional Formatting → Based on `Compliance Rate %`
  - < 80 → Red, 80-90 → Orange, > 90 → Green

---

### C. Open Violations Table (main content)
Insert a **Table** visual (takes most of the page):

**Columns to add (in order):**
```
violations[process_area]
violations[severity]
violations[WI_Team]
violations[ISW_id]
violations[WI_Id]
violations[WI_Planned_Date]
violations[WI_LCS]
violations[age_bucket]
violations[violation_message]
violations[WI_Assignee_Name]
```

**Add the email button:**
- Select the table → Format → **Cell Elements**
- Choose column = `WI_Assignee_Name`
- Turn on **Web URL** → Field = `violations[mailto_link]`
- This makes the assignee name a clickable link that opens Outlook

**Conditional formatting — Severity column:**
- Format → Cell Elements → Background Color → `violations[severity]`
- Rules: "High" = Red (#ff4444 light), "Medium" = Orange (#ff8800 light)

**Conditional formatting — Age Bucket column:**
- Rules: `"Overdue"` = Red (#fc8181), `"Follow-up"` = Orange (#f6ad55), `"Aging"` = Yellow (#f6e05e), `"Fresh"` = Green (#68d391)

> ⚠️ Exact bucket values from app.py: **Fresh** (0–7d) · **Follow-up** (8–14d) · **Aging** (15–30d) · **Overdue** (30d+)

**Sort:** Click `age_days` → Sort Descending

---

### D. Resolved Violations Table (second tab — use Bookmarks trick)
Insert another **Table** visual from `resolved.csv`:
- Columns: `WI_Id`, `WI_Team`, `rule_name`, `severity`, `first_seen`, `resolved_date`
- Position it exactly over the violations table
- **View → Bookmarks** → Add 2 bookmarks:
  - "Show Open" — Open violations table visible, resolved hidden
  - "Show Resolved" — Resolved table visible, open hidden
- Insert **2 Buttons** (Insert → Button → Blank):
  - "📋 Open" → Action = Bookmark "Show Open"
  - "✔ Resolved" → Action = Bookmark "Show Resolved"

---

## PAGE 2 — Analytics

### A. Team KPI Table (top, full width)
Insert a **Table** visual from `kpi.csv`:

**Columns:**
```
kpi[team]
kpi[open]
kpi[new]
kpi[resolved]
kpi[overdue]
kpi[total_items]
kpi[compliance_score]
```

**Conditional formatting on compliance_score:**
- Format → Cell Elements → Background Color
- Rules: < 80 = Red, 80–90 = Orange, > 90 = Green
- Also add **Data Bar** on `compliance_score` column → fills like a progress bar

**Conditional formatting on open:**
- High values = deeper red

**Format → Style = Bold header, alternate row shading**

---

### B. Aging Summary Cards (4 cards in a row)
Insert **4 Card** visuals:

| Card | Measure | Color (Format → Visual border) |
|---|---|---|
| Fresh Count | `Fresh Count` | Green border |
| Aging Count | `Aging Count` | Yellow border |
| Follow-up Count | `Followup Count` | Orange border |
| Overdue Count | `Overdue Bucket` | Red border |

---

### C. Heatmap — Team × Process Area (Matrix visual)
Insert a **Matrix** visual:

- Rows: `heatmap[WI_Team]`
- Columns: `heatmap[process_area]`
- Values: `heatmap[violation_count]`

**Format:**
- Format → Cell Elements → Background Color → Gradient
  - Min = White, Max = Red (#e53e3e) — creates the heat effect
- Format → Row headers → Bold
- Format → Values → Center align
- Enable **Drill through** (see Page 3 setup below)

---

### D. Trend Chart — New vs Resolved by Month
Insert a **Line Chart** visual from `trend.csv`:

- X-axis: `trend[month]`
- Y-axis (Line 1): `trend[new_violations]` → Name = "New Violations", Color = Red
- Y-axis (Line 2): `trend[resolved_violations]` → Name = "Resolved", Color = Green

**Format:**
- Title = "Monthly Violation Trend"
- Data labels = On
- Markers = On (circles on each data point)
- Legend position = Top

---

### E. Pareto Chart — Process Area Deviation Count
Insert a **Line and Stacked Column Chart** visual from `heatmap.csv`:

- X-axis: `heatmap[WI_Team]`  ← sorted by violation_count descending
- Column Y-axis: `heatmap[violation_count]`
- Line Y-axis: `Pareto Cumulative %` (the DAX measure you created)

**Format:**
- Column color = Blue (#667eea) for first few bars (vital few), Grey for rest
  - Use Conditional Formatting: value > 200 = Blue, else Grey
- Line color = Red, Line style = Dashed
- Add a **Constant Line** at Y = 80 on the Line axis (Analytics → Constant line → 80%)
- Title = "Deviation Pareto — by Team"
- Sort X-axis by `violation_count` descending:
  - Click `...` (more options) on the visual → Sort by → `violation_count` → Descending

**Data labels:**
- Column data labels = On (shows count on each bar)
- Line data labels = On (shows %)

---

## PAGE 3 — Team Details (Drill-through)

### A. Set up Drill-through
1. On this page, drag `violations[WI_Team]` into the **Drill through** field well (right panel)
2. Now any visual on Page 2 that shows a team can be right-clicked → **Drill through → Team Details**

### B. Team Header Card
Insert a **Card** showing the team name:
- Measure: `SELECTEDVALUE(violations[WI_Team], "All Teams")`

### C. PA Filter Slicer
Insert a **Slicer**:
- Field: `violations[process_area]`
- Style = Tile (horizontal)

### D. Violations Detail Table (full width)
Insert a **Table** visual:

**Columns:**
```
violations[WI_Id]
violations[ISW_id]
violations[ISW_Title]
violations[process_area]
violations[severity]
violations[WI_Planned_Date]
violations[WI_LCS]
violations[age_days]
violations[age_bucket]
violations[violation_message]
violations[WI_Assignee_Name]   ← with email URL action
```

**Sort:** `age_bucket` → custom sort order:
- Create a new column in violations table:
  ```dax
  age_sort_order = 
    SWITCH(violations[age_bucket],
        "Overdue",    0,
        "Aging",      1,
        "Follow-up",  2,
        "Fresh",      3,
        99)
  ```
- Sort `age_bucket` by `age_sort_order`
- Default sort the table by `age_sort_order` Ascending

**Left border color coding:**
- Format → Cell Elements → Background Color on `severity`
- High = Red, Medium = Orange, Low = Blue

**Email action on Assignee:**
- Same as Page 1 — Cell Elements → Web URL → `violations[mailto_link]`

---

## STEP 5 — Final Polish

### Theme
- View → Themes → **Accessible City Park** or **Executive** (closest to the dark-accent style)
- Or create custom: View → Themes → Customize → set Primary = #667eea (indigo)

### Page Background
- Format Page → Canvas background → Light grey (#f7f8fc) — matches the dashboard

### Title banner on each page
Insert a **Text Box** at the top:
- Text: `🎯 ASPICE Process Compliance Dashboard`
- Font size 24, Bold, Color = #2d3748

### Refresh on new Excel export
Every time you get new data:
1. Run `python export_for_powerbi.py` (or click **📊 Export for Power BI** in the Flask app)
2. In Power BI → **Home → Refresh** (reads the updated CSVs)

### Auto-refresh option
- File → Options → Data Load → Enable **Auto refresh** every 30 minutes
- Or use **Power BI Service** (publish to cloud) → Schedule refresh daily

---

## Quick Reference — Which CSV drives which visual

```
violations.csv    →  Page 1: KPI Cards, Violations Table, Slicers
                  →  Page 3: Team Details Drill-through Table

kpi.csv           →  Page 2: Team KPI Table with compliance scores

heatmap.csv       →  Page 2: Matrix Heatmap + Pareto Bar Chart

trend.csv         →  Page 2: Trend Line Chart

aging_summary.csv →  Page 2: 4 Aging Cards

resolved.csv      →  Page 1: Resolved Violations Table (bookmarked)
```
