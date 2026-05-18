"""ASPICE_PULSE → Power BI CSV Export
======================================

Run:
    cd "c:\\Sathish\\2026\\work packet\\sdom"
    python export_for_powerbi.py

Outputs 6 CSV files to the 'powerbi_data/' sub-folder:

    violations.csv      – All open violations (includes mailto_link column)
    resolved.csv        – Resolved violations from history
    kpi.csv             – Per-team KPI metrics + grand TOTAL row
    heatmap.csv         – Team × Process Area violation counts
    trend.csv           – Monthly new-vs-resolved counts
    aging_summary.csv   – Violation counts by age bucket

---------------------------------------------------------------------------
Power BI setup instructions
---------------------------------------------------------------------------
1.  Open Power BI Desktop → Get Data → Text/CSV
    Load each of the 6 CSV files above as separate tables.

2.  In violations table:
    • Select the [mailto_link] column → Column Tools → Data Category = Web URL
    • This enables click-to-email in table visuals.

3.  Recommended visuals:
    ┌──────────────────────────────────────────────────────────────────────┐
    │ Page 1 – Overview                                                    │
    │   • Slicer: violations[WI_Team]                                     │
    │   • Slicer: violations[severity]                                     │
    │   • Card: COUNT(violations[WI_Id])          → Total Open            │
    │   • Card: violations[age_bucket]=="Overdue" → Overdue               │
    │   • Table: violations with URL action on mailto_link                 │
    │                                                                      │
    │ Page 2 – Analytics                                                   │
    │   • Matrix: rows=kpi[team], cols=(open/new/resolved/overdue/score)  │
    │   • Matrix: rows=heatmap[WI_Team], cols=heatmap[process_area],      │
    │             values=heatmap[violation_count]                          │
    │   • Line chart: trend[month], trend[new_violations],                │
    │                              trend[resolved_violations]              │
    │   • Bar chart: heatmap sorted desc (Pareto) – add DAX cumulative %  │
    │   • Donut: aging_summary[age_bucket], aging_summary[count]          │
    │                                                                      │
    │ Page 3 – Team Drill-through                                          │
    │   • Set violations[WI_Team] as drill-through field                  │
    │   • Table: all violation columns + mailto_link URL action            │
    └──────────────────────────────────────────────────────────────────────┘

4.  DAX measures you will need:
    ─────────────────────────────────────────────────────────────────────
    Open Violations  = COUNTROWS(violations)
    Overdue Count    = CALCULATE(COUNTROWS(violations),
                           violations[age_bucket] = "Overdue (30d+)")
    Avg Age Days     = AVERAGE(violations[age_days])
    Compliance Score = MAX(kpi[compliance_score])

    -- Pareto cumulative % (create on heatmap table):
    Cumulative %     =
        VAR _cur = CALCULATE(SUM(heatmap[violation_count]),
                       FILTER(ALL(heatmap),
                           heatmap[violation_count] >=
                           MAX(heatmap[violation_count])))
        RETURN DIVIDE(_cur, CALCULATE(SUM(heatmap[violation_count]),
                                      ALL(heatmap))) * 100
    ─────────────────────────────────────────────────────────────────────

5.  Email alert (URL action):
    • In any table/matrix visual → select the column → Format → Action
    • Type = URL → URL field = violations[mailto_link]
    • Clicking a row icon opens Outlook/mail client with pre-filled email.
---------------------------------------------------------------------------
"""

import os
import re
import sys
from collections import defaultdict
from datetime import datetime
from urllib.parse import quote

import pandas as pd

# ── Ensure we can import app.py regardless of CWD ──────────────────────────
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _SCRIPT_DIR)
os.chdir(_SCRIPT_DIR)   # load_data_from_excel() uses a relative EXCEL_FILE path

OUTPUT_DIR = os.path.join(_SCRIPT_DIR, 'powerbi_data')


# ══════════════════════════════════════════════════════════════════════════════
# Helper: build mailto: URL
# ══════════════════════════════════════════════════════════════════════════════

def _build_mailto(v: dict) -> str:
    """Return a mailto: URL pre-filled with To, Cc (shortcode), Subject and body."""
    to      = v.get('WI_Assignee_Email', '') or ''
    name    = v.get('WI_Assignee_Name',  '') or 'Assignee'
    submitter_raw = v.get('WI_Submitter', '') or ''

    # Extract shortcode from "Name (Dept) (gak1cob)" → "gak1cob"
    cc_match = re.search(r'\(([^)]+)\)\s*$', submitter_raw)
    cc = cc_match.group(1) if cc_match else ''

    subject = (
        f"[ASPICE Compliance Alert] "
        f"{v.get('process_area', '')} Deviation – "
        f"{v.get('WI_Id', '')} ({v.get('severity', '')})"
    )

    body_lines = [
        f"Dear {name},",
        "",
        "A compliance deviation has been detected for your work item.",
        "Please review and take corrective action at the earliest.",
        "",
        "═══════════════ DEVIATION DETAILS ═══════════════",
        f"Work Item ID   : {v.get('WI_Id', '')}",
        f"ISW Reference  : {v.get('ISW_id', '')}",
    ]
    if v.get('ISW_Title'):
        body_lines.append(f"ISW Title      : {v['ISW_Title']}")
    body_lines += [
        f"PVER           : {v.get('PVER', '—')}",
        f"Team           : {v.get('WI_Team', '')}",
        f"Process Area   : {v.get('process_area', '')}",
        f"Rule Violated  : {v.get('rule_name', '')}",
        f"Severity       : {v.get('severity', '')}",
        f"Planned Date   : {v.get('WI_Planned_Date', '—')}",
        f"Current Status : {v.get('WI_LCS', '—')}",
        f"Age            : {v.get('age_days', 0)} days ({v.get('age_bucket', '')})",
        f"First Detected : {v.get('first_seen', '')}",
        "",
        "Issue Description:",
        str(v.get('violation_message', '')),
        "",
        "═══════════════════════════════════════════════════",
    ]
    if submitter_raw:
        body_lines.append(f"ISW Submitter  : {submitter_raw}")
    body_lines += [
        "",
        "Kindly resolve this deviation before it escalates.",
        "",
        "Regards,",
        "ASPICE Compliance Dashboard",
    ]

    body = "\n".join(body_lines)
    url  = f"mailto:{quote(to)}?subject={quote(subject)}&body={quote(body)}"
    if cc:
        url += f"&cc={quote(cc)}"
    return url


# ══════════════════════════════════════════════════════════════════════════════
# Table builders  (each returns a DataFrame)
# ══════════════════════════════════════════════════════════════════════════════

def build_violations_df(violations: list) -> pd.DataFrame:
    """Open violations with all fields + a pre-computed mailto_link column."""
    if not violations:
        return pd.DataFrame()
    df = pd.DataFrame(violations)
    df['mailto_link'] = df.apply(lambda r: _build_mailto(r.to_dict()), axis=1)

    preferred_order = [
        'WI_Id', 'ISW_id', 'ISW_Title', 'WI_Team', 'PVER', 'release_id',
        'WI_Planned_Date', 'WI_Actual_Date', 'WI_LCS', 'WI_Efforts',
        'WI_Assignee_Name', 'WI_Assignee_Email', 'WI_Submitter',
        'rule_name', 'severity', 'process_area', 'violation_message',
        'days_overdue', 'first_seen', 're_opened_date',
        'age_days', 'age_bucket', 'mailto_link',
    ]
    return df[[c for c in preferred_order if c in df.columns]]


def build_resolved_df(history: dict) -> pd.DataFrame:
    """Resolved violations from violations_history.json."""
    resolved = [v for v in history.values() if v.get('resolved_date')]
    if not resolved:
        return pd.DataFrame(columns=[
            'WI_Id', 'ISW_id', 'PVER', 'WI_Team', 'rule_name',
            'severity', 'process_area', 'first_seen', 'resolved_date',
        ])
    return pd.DataFrame(resolved)


def build_kpi_df(kpi_result: dict) -> pd.DataFrame:
    """Per-team KPI + a grand TOTAL row."""
    rows   = list(kpi_result['rows'])
    totals = dict(kpi_result['totals'])
    totals['team'] = 'TOTAL'
    return pd.DataFrame(rows + [totals])


def build_heatmap_df(violations: list) -> pd.DataFrame:
    """Team × Process Area violation counts – ready for a Matrix visual.
    
    PVER column is included so Power BI slicers can filter by PVER.
    """
    if not violations:
        return pd.DataFrame(columns=['WI_Team', 'PVER', 'process_area', 'violation_count'])
    vdf = pd.DataFrame(violations)
    # Ensure PVER column exists (may be absent in older data)
    if 'PVER' not in vdf.columns:
        vdf['PVER'] = ''
    return (
        vdf.groupby(['WI_Team', 'PVER', 'process_area'])
           .size()
           .reset_index(name='violation_count')
           .sort_values(['WI_Team', 'PVER', 'violation_count'], ascending=[True, True, False])
           .reset_index(drop=True)
    )


def build_trend_df(history: dict) -> pd.DataFrame:
    """Monthly new vs resolved counts – ready for a Line/Combo chart."""
    monthly_new      = defaultdict(int)
    monthly_resolved = defaultdict(int)
    for entry in history.values():
        if entry.get('first_seen'):
            monthly_new[entry['first_seen'][:7]] += 1
        if entry.get('resolved_date'):
            monthly_resolved[entry['resolved_date'][:7]] += 1
    months = sorted(set(list(monthly_new) + list(monthly_resolved)))
    if not months:
        return pd.DataFrame(columns=['month', 'new_violations', 'resolved_violations'])
    return pd.DataFrame([{
        'month':               m,
        'new_violations':      monthly_new[m],
        'resolved_violations': monthly_resolved[m],
    } for m in months])


def build_aging_df(violations: list) -> pd.DataFrame:
    """Violation counts per age bucket – ready for Card/Donut visuals."""
    bucket_order = {
        'Fresh (0-7d)':       0,
        'Aging (8-14d)':      1,
        'Follow-up (15-30d)': 2,
        'Overdue (30d+)':     3,
    }
    if not violations:
        return pd.DataFrame(columns=['age_bucket', 'count', 'sort_order'])
    vdf = pd.DataFrame(violations)
    df  = vdf.groupby('age_bucket').size().reset_index(name='count')
    df['sort_order'] = df['age_bucket'].map(bucket_order).fillna(99).astype(int)
    return df.sort_values('sort_order').reset_index(drop=True)


# ══════════════════════════════════════════════════════════════════════════════
# Main export runner
# ══════════════════════════════════════════════════════════════════════════════

def run_export(output_dir: str | None = None) -> dict:
    """Run the full export.

    Returns a dict of {filename: DataFrame} so the Flask route can
    stream a ZIP without writing to disk.
    """
    # Deferred import avoids circular dependency (app.py never imports us)
    from data_loader import load_data_from_excel
    from rules import RuleEngine
    from aging import enrich_with_aging, load_violations_history
    from analytics import build_kpi

    out = output_dir or OUTPUT_DIR
    os.makedirs(out, exist_ok=True)

    print(f"[{datetime.now().strftime('%H:%M:%S')}] Loading I_FD_FDEC.xlsx and I_SW_FDEC.xlsx …")
    df         = load_data_from_excel()
    violations = RuleEngine().check_all_rules(df)
    violations = enrich_with_aging(violations)
    history    = load_violations_history()
    kpi_result = build_kpi(df, violations, history)

    exports = {
        'violations.csv':    build_violations_df(violations),
        'resolved.csv':      build_resolved_df(history),
        'kpi.csv':           build_kpi_df(kpi_result),
        'heatmap.csv':       build_heatmap_df(violations),
        'trend.csv':         build_trend_df(history),
        'aging_summary.csv': build_aging_df(violations),
    }

    for fname, df_out in exports.items():
        path = os.path.join(out, fname)
        df_out.to_csv(path, index=False)
        rows = len(df_out)
        print(f"  ✔  {fname:<22}  {rows:>4} rows  →  {path}")

    print(f"\n  ✅ Export complete: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  📁 Output folder : {out}")
    return exports


# ══════════════════════════════════════════════════════════════════════════════
if __name__ == '__main__':
    run_export()
