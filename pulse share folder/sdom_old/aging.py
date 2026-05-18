"""
aging.py
========
Tracks how long each violation has been open and maintains a persistent
history of all violations (active and resolved) across application restarts.

Overview
--------
Violations are identified by a composite key:  WI_Id | rule_name

Lifecycle states stored in C:\\aspicepulse\\output\\violations_history.json:
    first_seen      — date the violation was first detected (NEVER overwritten)
    resolved_date   — date the violation disappeared from Excel (None = still active)
    re_opened_date  — date the violation reappeared after being resolved

Age buckets (used for colour-coding in the dashboard):
    Fresh      →  0–7 days    (green)
    Follow-up  →  8–14 days   (yellow)
    Aging      → 15–30 days   (orange)
    Overdue    →  30+ days    (red)

Public API
----------
    enrich_with_aging(violations)  -> list[dict]   (mutates + returns violations)
    load_violations_history()      -> dict
    save_violations_history(h)     -> None
"""

import json
import os
from datetime import datetime

from config import VIOLATIONS_HISTORY_FILE, EXCEL_FILES

# ---------------------------------------------------------------------------
# Aging bucket definitions
# ---------------------------------------------------------------------------

AGE_BUCKETS = {
    'Fresh':     {'css': 'fresh',    'icon': '🟢', 'range': '0–7 days'},
    'Follow-up': {'css': 'followup', 'icon': '🟡', 'range': '8–14 days'},
    'Aging':     {'css': 'aging',    'icon': '🟠', 'range': '15–30 days'},
    'Overdue':   {'css': 'overdue',  'icon': '🔴', 'range': '30+ days'},
}


def get_age_bucket(age_days: int) -> str:
    """Map a number of days to one of the four aging bucket labels."""
    if age_days <= 7:
        return 'Fresh'
    elif age_days <= 14:
        return 'Follow-up'
    elif age_days <= 30:
        return 'Aging'
    else:
        return 'Overdue'


# ---------------------------------------------------------------------------
# History persistence
# ---------------------------------------------------------------------------

def _get_excel_base_date() -> str:
    """
    Return the date of the most recently modified Excel input file as a
    YYYY-MM-DD string.  This is used as the ``first_seen`` date when a
    violation is detected for the first time — so that ages are measured
    from when the data was uploaded, not from when the app first ran.

    Falls back to today if no Excel files are found.
    """
    mtimes = []
    for f in EXCEL_FILES:
        try:
            mtimes.append(os.path.getmtime(f))
        except OSError:
            pass
    if not mtimes:
        return datetime.now().strftime('%Y-%m-%d')
    return datetime.fromtimestamp(max(mtimes)).strftime('%Y-%m-%d')


def load_violations_history() -> dict:
    """
    Load the JSON file that persists violation metadata across restarts.

    Returns an empty dict if the file does not exist yet (first run).
    """
    if os.path.exists(VIOLATIONS_HISTORY_FILE):
        try:
            with open(VIOLATIONS_HISTORY_FILE, 'r') as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_violations_history(history: dict) -> None:
    """Write the violation history dict back to disk as pretty-printed JSON."""
    os.makedirs(os.path.dirname(VIOLATIONS_HISTORY_FILE), exist_ok=True)
    with open(VIOLATIONS_HISTORY_FILE, 'w') as f:
        json.dump(history, f, indent=2)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _snapshot_fields(v: dict) -> dict:
    """
    Extract the fields from a violation that should be persisted in history.

    This snapshot is stored when a violation is first detected so that
    resolved violations can still be queried (even after the WI is gone).
    """
    team = v.get('WI_Team')
    return {
        'WI_Id':             v['WI_Id'],
        'ISW_id':            v.get('ISW_id', ''),
        'release_id':        v.get('release_id', ''),
        'PVAR':              v.get('PVAR', ''),
        'WI_Team':           team if isinstance(team, str) and team else 'Unknown',
        'rule_name':         v['rule_name'],
        'severity':          v['severity'],
        'process_area':      v['process_area'],
        'violation_message': v['violation_message'],
        'violation_level':   v.get('violation_level', 'wi'),
    }


def _ensure_entry(history: dict, key: str, v: dict, today_str: str) -> tuple[dict, bool]:
    """
    Ensure history[key] exists and is up-to-date for the current run.

    Handles three schema migration cases:
        v1 — history[key] was a plain date string → upgrade to dict
        v2 — history[key] is a dict but missing snapshot fields → backfill
        re-open — violation was resolved but has reappeared

    Returns (entry_dict, was_updated).
    """
    updated = False

    if key not in history:
        # Brand-new violation: date from Excel file mtime (not today) so that
        # the age reflects when the data was uploaded, not when the app ran.
        excel_date = _get_excel_base_date()
        history[key] = {
            'first_seen':    excel_date,
            'resolved_date': None,
            're_opened_date': None,
            **_snapshot_fields(v),
        }
        return history[key], True

    entry = history[key]

    # v1 migration: plain string → dict
    if isinstance(entry, str):
        history[key] = {'first_seen': entry, 'resolved_date': None, 're_opened_date': None}
        entry = history[key]
        updated = True

    # v2 migration: missing snapshot fields (added in a later version)
    if 'WI_Id' not in entry:
        entry.update({'re_opened_date': None, **_snapshot_fields(v)})
        updated = True

    # Re-opened: previously resolved but now active again
    if entry.get('resolved_date') is not None:
        entry['resolved_date']  = None
        entry['re_opened_date'] = today_str
        updated = True

    return entry, updated


def _mark_resolved(history: dict, current_keys: set, today_str: str) -> None:
    """
    For every entry in history that is NOT in current_keys (i.e. the violation
    has disappeared from the latest Excel export), set resolved_date = today.
    """
    for key, val in history.items():
        if key not in current_keys:
            if isinstance(val, str):
                history[key] = {'first_seen': val, 'resolved_date': today_str}
            elif isinstance(val, dict) and val.get('resolved_date') is None:
                history[key]['resolved_date'] = today_str


# ---------------------------------------------------------------------------
# Main public function
# ---------------------------------------------------------------------------

def enrich_with_aging(violations: list[dict], is_partial: bool = False) -> list[dict]:
    """
    Annotate each violation dict with aging metadata and persist the history.

    Added fields per violation
    --------------------------
    first_seen      : 'YYYY-MM-DD' — date the violation was first detected
    re_opened_date  : 'YYYY-MM-DD' | None — set if it was resolved then reappeared
    age_days        : int — calendar days since first_seen
    age_bucket      : str — 'Fresh' | 'Follow-up' | 'Aging' | 'Overdue'
    age_css         : str — CSS class name for colour coding
    age_icon        : str — emoji icon for the bucket

    Parameters
    ----------
    is_partial : bool
        Set to True when violations is a filtered subset (e.g. PVAR filter).
        Skips _mark_resolved so that violations outside the filter are not
        incorrectly stamped as resolved — which would cause them to appear
        as "re-opened" the next time the full dataset is loaded.

    Side effects
    ------------
    - Writes updated history to VIOLATIONS_HISTORY_FILE.
    - Marks violations absent from this run as resolved (only when is_partial=False).
    """
    history   = load_violations_history()
    today_str = datetime.now().strftime('%Y-%m-%d')
    any_update = False

    current_keys: set[str] = set()
    for v in violations:
        key = f"{v['WI_Id']}|{v['rule_name']}"
        current_keys.add(key)

        entry, updated = _ensure_entry(history, key, v, today_str)
        any_update = any_update or updated

        first_seen_dt = datetime.strptime(entry['first_seen'], '%Y-%m-%d')
        age_days      = (datetime.now() - first_seen_dt).days
        bucket        = get_age_bucket(age_days)

        v['first_seen']     = entry['first_seen']
        v['re_opened_date'] = entry.get('re_opened_date')
        v['age_days']       = age_days
        v['age_bucket']     = bucket
        v['age_css']        = AGE_BUCKETS[bucket]['css']
        v['age_icon']       = AGE_BUCKETS[bucket]['icon']

    if not is_partial:
        _mark_resolved(history, current_keys, today_str)
    save_violations_history(history)

    if any_update:
        print(f"Violations history updated: {len(history)} entries in {VIOLATIONS_HISTORY_FILE}")

    return violations
