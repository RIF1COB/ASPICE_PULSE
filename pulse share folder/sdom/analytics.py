"""
analytics.py
============
All data-aggregation and chart-building logic for the dashboard.

This module is purely computational — it takes pre-processed DataFrames
and violation lists as input and returns plain Python dicts/lists that
the Flask routes can pass directly to jsonify().

Public API
----------
    get_statistics(df, violations)          -> dict   (KPI summary cards)
    build_heatmap(violations)               -> dict   (teams × process areas matrix)
    build_trend(history)                    -> dict   (new vs resolved by month)
    build_pareto(violations)               -> dict   (Pareto rule counts + cumulative %)
    build_kpi(df, violations, history)      -> dict   (per-team KPI table)
"""

from collections import defaultdict
from datetime import datetime

import pandas as pd

from config import TEAMS


# ---------------------------------------------------------------------------
# High-level statistics (headline KPI cards)
# ---------------------------------------------------------------------------

def get_statistics(df: pd.DataFrame, violations: list[dict]) -> dict:
    """
    Compute the top-level summary numbers shown in the dashboard KPI cards.

    Returns
    -------
    dict with keys:
        total_items      — total WI rows in the loaded DataFrame
        closed_items     — rows where WI_LCS == 'Closed'
        open_items       — total_items - closed_items
        violations       — number of active violations
        compliance_rate  — (total_items - violations) / total_items * 100
        age_fresh        — violations in 'Fresh' bucket
        age_followup     — violations in 'Follow-up' bucket
        age_aging        — violations in 'Aging' bucket
        age_overdue      — violations in 'Overdue' bucket
    """
    total_items    = len(df)
    closed_items   = len(df[df['WI_LCS'] == 'Closed']) if 'WI_LCS' in df.columns else 0
    open_items     = total_items - closed_items
    violation_count = len(violations)

    compliance_rate = (
        (total_items - violation_count) / total_items * 100
        if total_items > 0 else 0
    )

    # Count violations per aging bucket
    age_counts = {'Fresh': 0, 'Follow-up': 0, 'Aging': 0, 'Overdue': 0}
    for v in violations:
        bucket = v.get('age_bucket', 'Fresh')
        if bucket in age_counts:
            age_counts[bucket] += 1

    return {
        'total_items':     total_items,
        'closed_items':    closed_items,
        'open_items':      open_items,
        'violations':      violation_count,
        'compliance_rate': round(compliance_rate, 1),
        'age_fresh':       age_counts['Fresh'],
        'age_followup':    age_counts['Follow-up'],
        'age_aging':       age_counts['Aging'],
        'age_overdue':     age_counts['Overdue'],
    }


# ---------------------------------------------------------------------------
# Heatmap: teams × process areas
# ---------------------------------------------------------------------------

def build_heatmap(violations: list[dict]) -> dict:
    """
    Build the heatmap data structure: for each (team, process_area) pair,
    count the number of open violations.

    Returns
    -------
    {
        'teams':         ['FDEC.Eng', ...],
        'process_areas': ['SYS.1', ...],
        'matrix': {
            'FDEC.Eng': {'SYS.1': 12, ...},
            ...
        }
    }
    """
    # Ensure every violation has a string team value
    for v in violations:
        if not isinstance(v.get('WI_Team'), str) or not v['WI_Team']:
            v['WI_Team'] = 'Unknown'

    process_areas = sorted({v['process_area'] for v in violations}) or ['SYS.1']

    # Teams in config TEAMS come first, extra teams are appended alphabetically
    extra_teams = sorted({
        v['WI_Team'] for v in violations
        if v['WI_Team'] not in TEAMS and v['WI_Team'] != 'Unknown'
    })
    heatmap_teams = TEAMS + extra_teams

    matrix = {
        team: {
            pa: sum(
                1 for v in violations
                if v['WI_Team'] == team and v['process_area'] == pa
            )
            for pa in process_areas
        }
        for team in heatmap_teams
    }

    return {'teams': heatmap_teams, 'process_areas': process_areas, 'matrix': matrix}


# ---------------------------------------------------------------------------
# Trend: new vs resolved violations by calendar month
# ---------------------------------------------------------------------------

def build_trend(history: dict) -> dict:
    """
    Aggregate violation history by month (YYYY-MM) for the trend chart.

    Returns
    -------
    {
        'months':   ['2026-01', '2026-02', ...],
        'new':      [count_new, ...],
        'resolved': [count_resolved, ...],
    }
    """
    new_by_month      = defaultdict(int)
    resolved_by_month = defaultdict(int)

    for val in history.values():
        first_seen    = val['first_seen']        if isinstance(val, dict) else val
        resolved_date = val.get('resolved_date') if isinstance(val, dict) else None

        if first_seen:
            new_by_month[first_seen[:7]] += 1
        if resolved_date:
            resolved_by_month[resolved_date[:7]] += 1

    all_months = sorted({*new_by_month.keys(), *resolved_by_month.keys()})
    return {
        'months':   all_months,
        'new':      [new_by_month.get(m, 0)      for m in all_months],
        'resolved': [resolved_by_month.get(m, 0) for m in all_months],
    }


# ---------------------------------------------------------------------------
# Pareto: violation count by rule, sorted descending with cumulative %
# ---------------------------------------------------------------------------

def build_pareto(violations: list[dict]) -> dict:
    """
    Build the Pareto chart data: rules sorted by count (descending),
    cumulative percentage, and the index of the first bar that crosses 80%.

    The "vital few" rules are those at or before threshold_idx.

    Returns
    -------
    {
        'rules':          ['Planned Date Deviation', ...],  # short names
        'counts':         [332, 43, ...],
        'cumulative_pct': [47.2, 53.3, ...],
        'total':          int,
        'threshold_idx':  int,   # first index where cumulative % >= 80
    }
    """
    rule_counts: dict[str, int] = defaultdict(int)
    for v in violations:
        rule_counts[v['rule_name']] += 1

    sorted_rules = sorted(rule_counts.items(), key=lambda x: x[1], reverse=True)
    total        = sum(c for _, c in sorted_rules) or 1
    n            = len(sorted_rules)

    pareto = {
        'rules':          [],
        'counts':         [],
        'cumulative_pct': [],
        'total':          total,
        'threshold_idx':  n - 1,
    }

    cumulative    = 0
    threshold_set = False
    for i, (rule, count) in enumerate(sorted_rules):
        cumulative += count
        cum_pct = round(cumulative / total * 100, 1)
        # Strip the process-area prefix for a cleaner chart label
        pareto['rules'].append(rule.replace('SYS.1 - ', ''))
        pareto['counts'].append(count)
        pareto['cumulative_pct'].append(cum_pct)
        if cum_pct >= 80 and not threshold_set:
            pareto['threshold_idx'] = i
            threshold_set = True

    return pareto


# ---------------------------------------------------------------------------
# Per-team KPI table
# ---------------------------------------------------------------------------

def _normalise_team(raw) -> str:
    """Coerce NaN / None / 'nan' to the string 'Unknown'."""
    t = str(raw or 'Unknown')
    return 'Unknown' if t == 'nan' else t


def _item_counts(df: pd.DataFrame) -> dict:
    """Return {team: row_count} from the DataFrame, NaN teams → 'Unknown'."""
    df_copy = df.copy()
    if 'WI_Team' not in df_copy.columns:
        return {}
    df_copy['WI_Team'] = df_copy['WI_Team'].fillna('Unknown').astype(str)
    df_copy.loc[df_copy['WI_Team'] == 'nan', 'WI_Team'] = 'Unknown'
    return df_copy.groupby('WI_Team').size().to_dict()


def _violation_counts(violations: list[dict], today_str: str) -> tuple[dict, dict, dict]:
    """
    Return three defaultdicts:
        team_open    — total open violations per team
        team_new     — violations first seen today per team
        team_overdue — violations in 'Overdue' bucket per team
    """
    team_open    = defaultdict(int)
    team_new     = defaultdict(int)
    team_overdue = defaultdict(int)

    for v in violations:
        team = _normalise_team(v.get('WI_Team'))
        team_open[team] += 1
        if v.get('first_seen') == today_str:
            team_new[team] += 1
        if v.get('age_bucket') == 'Overdue':
            team_overdue[team] += 1

    return team_open, team_new, team_overdue


def _resolved_counts(history: dict) -> dict:
    """Return {team: count} for all resolved violations in history."""
    team_resolved = defaultdict(int)
    for entry in history.values():
        if isinstance(entry, dict) and entry.get('resolved_date'):
            team_resolved[_normalise_team(entry.get('WI_Team'))] += 1
    return team_resolved


def build_kpi(df: pd.DataFrame, violations: list[dict], history: dict) -> dict:
    """
    Build the per-team KPI table shown in the managerial overview section.

    Compliance Score = (1 - open_violations / total_checks) × 100
    where total_checks = number_of_WI_rows × number_of_WI_level_rules.

    Returns
    -------
    {
        'rows': [
            {
                'team':             str,
                'open':             int,
                'new':              int,
                'resolved':         int,
                'overdue':          int,
                'total_items':      int,
                'total_checks':     int,
                'compliance_score': float,
            },
            ...
        ],
        'totals': { same keys as a row }
    }
    """
    # Number of WI-level rules (adjust this if more WI rules are added)
    NUM_WI_RULES = 4   # Planned Date, Stakeholder Review, Missing Effort, Excessive Effort

    today_str = datetime.now().strftime('%Y-%m-%d')

    items        = _item_counts(df)
    open_c, new_c, overdue_c = _violation_counts(violations, today_str)
    resolved_c   = _resolved_counts(history)

    all_teams = sorted(set(
        list(open_c.keys()) +
        list(resolved_c.keys()) +
        [t for t in items if t and t != 'nan']
    ))

    rows = []
    for team in all_teams:
        n_items       = items.get(team, 0)
        total_checks  = n_items * NUM_WI_RULES
        n_open        = open_c[team]
        raw_score     = (1 - n_open / total_checks) * 100 if total_checks > 0 else 100.0
        rows.append({
            'team':             team,
            'open':             n_open,
            'new':              new_c[team],
            'resolved':         resolved_c[team],
            'overdue':          overdue_c[team],
            'total_items':      n_items,
            'total_checks':     total_checks,
            'compliance_score': max(0.0, min(100.0, round(raw_score, 1))),
        })

    # Grand totals row
    total_items  = sum(r['total_items']  for r in rows)
    total_checks = total_items * NUM_WI_RULES
    total_open   = sum(r['open']         for r in rows)
    grand_raw    = (1 - total_open / total_checks) * 100 if total_checks > 0 else 100.0

    return {
        'rows': rows,
        'totals': {
            'open':             total_open,
            'new':              sum(r['new']      for r in rows),
            'resolved':         sum(r['resolved'] for r in rows),
            'overdue':          sum(r['overdue']  for r in rows),
            'total_items':      total_items,
            'total_checks':     total_checks,
            'compliance_score': max(0.0, min(100.0, round(grand_raw, 1))),
        },
    }
