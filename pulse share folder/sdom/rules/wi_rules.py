"""
rules/wi_rules.py
=================
Work-Item (WI) level compliance rule checks for the SYS.1 process area.

These rules are evaluated individually for every row in the DataFrame
(i.e. one check per work item).  Each function receives a pandas Series
representing a single row and returns either:

    None                  — rule is NOT violated for this row
    {'violated': True,
     'message':  str,
     'days_overdue': int} — rule IS violated

All functions are designed to be registered on the RuleEngine via
RuleEngine.add_rule(level='wi').
"""

import pandas as pd
from config import CURRENT_DATE


# ---------------------------------------------------------------------------
# SYS.1 — Planned Date Deviation
# ---------------------------------------------------------------------------

def check_planned_date_deviation(row) -> dict | None:
    """
    Flag a WI when its planned date has passed and it is still not Closed.

    Logic
    -----
    - Skip if WI_Planned_Date is missing or 'NA'.
    - If today > planned date AND WI_LCS != 'Closed' → violation.
    - days_overdue = today - planned_date (calendar days).
    """
    try:
        if pd.isna(row.get('WI_Planned_Date')) or row.get('WI_Planned_Date') == 'NA':
            return None

        planned_date = pd.to_datetime(row['WI_Planned_Date'], format='%d-%m-%Y')

        if CURRENT_DATE > planned_date and row.get('WI_LCS') != 'Closed':
            days_overdue = (CURRENT_DATE - planned_date).days
            return {
                'violated': True,
                'message': (
                    f"Planned date of stakeholder workitem passed "
                    f"({days_overdue} days overdue) and the workitem is not closed"
                ),
                'days_overdue': days_overdue,
            }
    except Exception as e:
        print(f"Error in check_planned_date_deviation: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — Stakeholder Review Date Deviation
# ---------------------------------------------------------------------------

def check_stakeholder_review_deviation(row) -> dict | None:
    """
    Flag a WI when the stakeholder review planned date has passed and it is not Closed.

    How to identify review WIs (pick ONE method and uncomment it):

    METHOD 1 — keyword in WI title or I-SW id:
        is_review = 'review' in str(row.get('WI_Id', '')).lower()

    METHOD 2 — explicit list of I-SW ids:
        REVIEW_ISW_IDS = ['RQONE03412773', 'RQONE03906971']
        is_review = row.get('ISW_id') in REVIEW_ISW_IDS

    METHOD 3 (current default) — treat every WI as a potential review item.
    Modify as your process matures.
    """
    try:
        if pd.isna(row.get('WI_Planned_Date')) or row.get('WI_Planned_Date') == 'NA':
            return None

        # ----- configure review detection here -----
        is_review_workitem = True   # METHOD 3: check all items
        # --------------------------------------------

        if not is_review_workitem:
            return None

        planned_date = pd.to_datetime(row['WI_Planned_Date'], format='%d-%m-%Y')

        if CURRENT_DATE > planned_date and row.get('WI_LCS') != 'Closed':
            days_overdue = (CURRENT_DATE - planned_date).days
            return {
                'violated': True,
                'message': (
                    f"Planned date of stakeholder review workitem passed "
                    f"({days_overdue} days overdue) and the workitem is not closed"
                ),
                'days_overdue': days_overdue,
            }
    except Exception as e:
        print(f"Error in check_stakeholder_review_deviation: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — Missing Effort Estimation
# ---------------------------------------------------------------------------

def check_effort_estimation(row) -> dict | None:
    """
    Flag any SW work-item (open or closed) that has no estimated effort recorded.

    A value is considered missing when it is:
        - NaN / empty string
        - The literal string 'NA' (case-insensitive)
        - The placeholder string 'Not updated' (case-insensitive)
    """
    try:
        # Only applies to SW WIs (from I_SW_FDEC.xlsx)
        if str(row.get('row_type', '')).strip() != 'sw':
            return None

        # Skip canceled WIs — no longer active
        if str(row.get('WI_LCS', '') or '').strip().lower() == 'canceled':
            return None

        effort = str(row.get('WI_Efforts', '')).strip()
        is_missing = (
            pd.isna(row.get('WI_Efforts'))
            or effort == ''
            or effort.upper() == 'NA'
            or effort.lower() == 'not updated'
        )

        if is_missing:
            return {
                'violated': True,
                'message': (
                    "Estimated effort for the workitem is not provided"
                ),
                'days_overdue': 0,
            }
    except Exception as e:
        print(f"Error in check_effort_estimation: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — Excessive Effort Hours
# ---------------------------------------------------------------------------

def check_excessive_effort(row) -> dict | None:
    """
    Flag any SW work-item whose estimated effort is 0 hours or exceeds 70 hours.

    - 0 hours means the effort has been entered as a placeholder and the real
      estimate has not been provided.
    - Tasks over 70 h should be broken down into smaller items.

    Applies to all non-canceled SW WIs (open and closed).
    """
    EFFORT_THRESHOLD_HOURS = 70

    try:
        # Only applies to SW WIs
        if str(row.get('row_type', '')).strip() != 'sw':
            return None

        # Skip canceled WIs
        if str(row.get('WI_LCS', '') or '').strip().lower() == 'canceled':
            return None

        effort = str(row.get('WI_Efforts', '')).strip()

        # Skip rows with a missing/placeholder effort value (handled by check_effort_estimation)
        if (
            pd.isna(row.get('WI_Efforts'))
            or effort == ''
            or effort.upper() == 'NA'
            or effort.lower() == 'not updated'
        ):
            return None

        try:
            effort_hours = float(effort)
        except (ValueError, TypeError):
            return None

        if effort_hours == 0:
            return {
                'violated': True,
                'message': "Estimated effort is 0 hours — valid effort must be provided",
                'days_overdue': 0,
            }

        if effort_hours > EFFORT_THRESHOLD_HOURS:
            return {
                'violated': True,
                'message': (
                    f"Estimated effort ({effort_hours:.0f} hours) exceeds "
                    f"{EFFORT_THRESHOLD_HOURS} hours — task should be broken down"
                ),
                'days_overdue': 0,
            }
    except Exception as e:
        print(f"Error in check_excessive_effort: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — WI Planned Date Missing
# ---------------------------------------------------------------------------

def check_wi_planned_date_missing(row) -> dict | None:
    """
    Flag any open SW work-item that has no planned date set.

    A planned date is required for all active (non-closed, non-canceled) WIs
    so that progress can be tracked and violations can be detected.
    """
    try:
        if str(row.get('row_type', '')).strip() != 'sw':
            return None

        lcs = str(row.get('WI_LCS', '') or '').strip().lower()
        if lcs in ('closed', 'canceled'):
            return None

        planned = str(row.get('WI_Planned_Date', '') or '').strip()
        if not planned or planned == 'NA' or pd.isna(row.get('WI_Planned_Date')):
            return {
                'violated': True,
                'message': "Planned date is not set for an active workitem",
                'days_overdue': 0,
            }
    except Exception as e:
        print(f"Error in check_wi_planned_date_missing: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — WI Estimation Comment Missing
# ---------------------------------------------------------------------------

def check_wi_estimation_comment_missing(row) -> dict | None:
    """
    Flag any non-canceled SW work-item that does not have an estimation comment.

    The estimation comment must justify the effort figure (e.g., reference to
    the estimation sheet, complexity notes, breakdown).  An empty comment means
    the effort estimate is unsubstantiated.
    """
    try:
        if str(row.get('row_type', '')).strip() != 'sw':
            return None

        if str(row.get('WI_LCS', '') or '').strip().lower() == 'canceled':
            return None

        comment = str(row.get('WI_Estimation_Comment', '') or '').strip()
        if not comment or comment.lower() == 'nan':
            return {
                'violated': True,
                'message': "Estimation comment is missing — effort estimate must be justified",
                'days_overdue': 0,
            }
    except Exception as e:
        print(f"Error in check_wi_estimation_comment_missing: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — WI Effort vs Planned Date Plausibility
# ---------------------------------------------------------------------------

def check_wi_effort_plausibility(row) -> dict | None:
    """
    Check that the estimated effort is achievable within the available time
    window between I-SW submit date and WI planned date.

    Logic
    -----
    available_calendar_days = (planned_date - isw_submit_date).days
    effort_working_days     = effort_hours / 8

    If effort_working_days > available_calendar_days the estimate is implausible
    — more work than calendar time allows even if the assignee worked 8 h/day
    every single day without weekends.

    Both dates and a valid effort value must be present; if any are missing
    the rule is skipped.
    """
    try:
        if str(row.get('row_type', '')).strip() != 'sw':
            return None

        if str(row.get('WI_LCS', '') or '').strip().lower() == 'canceled':
            return None

        # Need a valid planned date
        planned_str = str(row.get('WI_Planned_Date', '') or '').strip()
        if not planned_str or planned_str == 'NA':
            return None
        try:
            planned_date = pd.to_datetime(planned_str, format='%d-%m-%Y')
        except Exception:
            return None

        # Need a valid I-SW submit date as the work start anchor
        submit_str = str(row.get('ISW_Submit_Date', '') or '').strip()
        if not submit_str or submit_str == 'NA':
            return None
        try:
            submit_date = pd.to_datetime(submit_str, format='%d-%m-%Y')
        except Exception:
            return None

        available_days = (planned_date - submit_date).days
        if available_days <= 0:
            return None  # already overdue — handled by date-deviation rule

        # Need a valid numeric effort
        effort = str(row.get('WI_Efforts', '') or '').strip()
        if not effort or effort.upper() == 'NA' or effort.lower() == 'not updated':
            return None
        try:
            effort_hours = float(effort)
        except (ValueError, TypeError):
            return None

        if effort_hours <= 0:
            return None  # 0/negative handled by check_excessive_effort

        effort_days = effort_hours / 8.0
        if effort_days > available_days:
            return {
                'violated': True,
                'message': (
                    f"Effort estimate ({effort_hours:.0f} hrs = {effort_days:.1f} working days) "
                    f"exceeds available calendar window of {available_days} days "
                    f"(I-SW submit: {submit_str} → WI planned: {planned_str}). "
                    f"Planned date or effort estimate needs revision."
                ),
                'days_overdue': 0,
            }
    except Exception as e:
        print(f"Error in check_wi_effort_plausibility: {e}")
    return None
