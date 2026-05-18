"""
rules/isw_rules.py
==================
I-SW (I-Software) level compliance rule checks for the SYS.1 process area.

These rules are evaluated ONCE PER I-SW (not per WI row).  The RuleEngine
deduplicates by ISW_id before calling these functions, so the same I-SW is
never checked twice for the same rule within a single run.

All rules in this module share a common prerequisite:
    The check is only active AFTER a grace period of 3 days from the
    I-SW Submit Date.  This gives the responsible team time to complete
    initial setup before violations are raised.

Each function receives a pandas Series (first row of the I-SW group) and
returns either:

    None                  — no violation
    {'violated': True,
     'message':  str,
     'days_overdue': int} — violation found

All functions are registered via RuleEngine.add_rule(level='isw').
"""

import re as _re
import pandas as pd
from config import CURRENT_DATE


# ---------------------------------------------------------------------------
# Shared helper
# ---------------------------------------------------------------------------

def _days_since_submit(row) -> int | None:
    """
    Calculate how many calendar days have passed since the I-SW was submitted.

    Returns None if the submit date is missing or cannot be parsed.
    This is used as the gate for all ISW-level rules — if None or <= 3,
    the rule is skipped (still within the grace period).
    """
    submit_str = str(row.get('ISW_Submit_Date', '') or '')
    if not submit_str or submit_str == 'NA':
        return None
    try:
        submit_date = pd.to_datetime(submit_str, format='%d-%m-%Y')
        return (CURRENT_DATE - submit_date).days
    except Exception:
        return None


def _parse_ext_date(raw: str):
    """
    Parse a date string extracted from the External Tags XML blob.

    The External Tags use a compact dd.mm.yy format (2-digit year), e.g. '31.01.26'.
    The placeholder value 'dd.mm.yy' is treated as absent (returns None).
    Also handles dd.mm.yyyy (4-digit year) as a fallback.
    """
    raw = raw.strip()
    if not raw or raw.lower() == 'dd.mm.yy':
        return None
    try:
        return pd.to_datetime(raw, format='%d.%m.%y')   # 2-digit year e.g. 31.01.26
    except Exception:
        try:
            return pd.to_datetime(raw, format='%d.%m.%Y')  # 4-digit year fallback
        except Exception:
            return None


# ---------------------------------------------------------------------------
# SYS.1 — I-SW System Allocation Not Done
# ---------------------------------------------------------------------------

def check_isw_system_allocation(row) -> dict | None:
    """
    After 3 days from the I-SW submit date, validate that the system
    allocation field (ISW_Allocation) has been filled in.

    The allocation indicates which domain is responsible:  System / SW / FD.
    An empty or NaN allocation means the I-SW has not been triaged yet.
    """
    try:
        days_since = _days_since_submit(row)
        if days_since is None or days_since <= 3:
            return None   # grace period — too early to flag

        allocation = str(row.get('ISW_Allocation', '') or '').strip()
        if not allocation or allocation.lower() == 'nan':
            submit_str = str(row.get('ISW_Submit_Date', '') or '')
            return {
                'violated': True,
                'message': (
                    f"System allocation not done {days_since} days after I-SW submission "
                    f"(submit date: {submit_str}). Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_since - 3,
            }
    except Exception as e:
        print(f"Error in check_isw_system_allocation: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — I-SW WIs Not Created (FDEC Template Missing)
# ---------------------------------------------------------------------------

def check_isw_wi_template(row) -> dict | None:
    """
    After 3 days from the I-SW submit date, validate that at least one WI
    has been created under this I-SW using the FDEC create assistant template.

    The ISW_has_WIs flag is pre-computed by data_loader.py — it is True when
    the combined DataFrame contains at least one WI row for this ISW_id.
    """
    try:
        days_since = _days_since_submit(row)
        if days_since is None or days_since <= 3:
            return None

        # ISW_has_WIs is pre-computed in data_loader.py
        if not row.get('ISW_has_WIs', True):
            submit_str = str(row.get('ISW_Submit_Date', '') or '')
            return {
                'violated': True,
                'message': (
                    f"No WIs created based on FDEC create assistant template "
                    f"{days_since} days after I-SW submission (submit date: {submit_str}). "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_since - 3,
            }
    except Exception as e:
        print(f"Error in check_isw_wi_template: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — I-SW Not Mapped to Any Release
# ---------------------------------------------------------------------------

def check_isw_release_mapping(row) -> dict | None:
    """
    After 3 days from the I-SW submit date, validate that the I-SW is
    mapped to at least one PFAM release (release_id is not empty).

    An unmapped I-SW cannot be planned in any release scope.
    """
    try:
        days_since = _days_since_submit(row)
        if days_since is None or days_since <= 3:
            return None

        release_id = str(row.get('release_id', '') or '').strip()
        if not release_id or release_id.lower() == 'nan':
            submit_str = str(row.get('ISW_Submit_Date', '') or '')
            return {
                'violated': True,
                'message': (
                    f"I-SW not mapped to any release {days_since} days after submission "
                    f"(submit date: {submit_str}). Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_since - 3,
            }
    except Exception as e:
        print(f"Error in check_isw_release_mapping: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — I-SW DCR/RA Dates Not Updated
# ---------------------------------------------------------------------------

def check_isw_dcr_ra_dates(row) -> dict | None:
    """
    After 3 days from the I-SW submit date, the DCR_RCV and RA_DD fields
    inside the I-SW External Tags XML must no longer contain the placeholder
    value 'dd.mm.yy'.

    These fields represent:
        DCR_RCV  — Date the DCR (Design Change Request) was received
        RA_DD    — Risk Analysis due date

    The External Tags field is a free-form XML blob stored by RequestOne.
    We extract the values using regex.
    """
    try:
        days_since = _days_since_submit(row)
        if days_since is None or days_since <= 3:
            return None

        ext_tags = str(row.get('ISW_External_Tags', '') or '')
        if not ext_tags or ext_tags.lower() == 'nan':
            return None

        dcr_match = _re.search(r'<DCR_RCV>(.*?)</DCR_RCV>', ext_tags, _re.IGNORECASE | _re.DOTALL)
        ra_match  = _re.search(r'<RA_DD>(.*?)</RA_DD>',    ext_tags, _re.IGNORECASE | _re.DOTALL)

        placeholders = []
        if dcr_match and dcr_match.group(1).strip().lower() == 'dd.mm.yy':
            placeholders.append('DCR_RCV')
        if ra_match  and ra_match.group(1).strip().lower()  == 'dd.mm.yy':
            placeholders.append('RA_DD')

        if placeholders:
            submit_str = str(row.get('ISW_Submit_Date', '') or '')
            return {
                'violated': True,
                'message': (
                    f"Placeholder 'dd.mm.yy' still present in {', '.join(placeholders)} "
                    f"{days_since} days after I-SW submission (submit date: {submit_str}). "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_since - 3,
            }
    except Exception as e:
        print(f"Error in check_isw_dcr_ra_dates: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — RA Due Date Not Set After Spec Freeze
# ---------------------------------------------------------------------------

def check_isw_ra_after_spec_freeze(row) -> dict | None:
    """
    Once the earliest Spec Freeze date among all releases mapped to this I-SW
    has passed, the RA_DD (Risk Analysis due date) in the External Tags must
    be filled in (no longer the placeholder 'dd.mm.yy').

    Background
    ----------
    The PFAM Spec Freeze marks the point at which the specification is locked.
    By that date the RA_DD must be known and entered in RequestOne so that
    risk analysis work can be tracked and reported.

    The ISW_earliest_spec_freeze column is pre-computed in data_loader.py
    as the minimum PFAM Spec Freeze date across all releases linked to this I-SW.
    """
    try:
        spec_freeze_str = str(row.get('ISW_earliest_spec_freeze', '') or '')
        if not spec_freeze_str or spec_freeze_str == 'NA':
            return None  # No spec freeze date available — cannot evaluate

        spec_freeze_date = pd.to_datetime(spec_freeze_str, format='%d-%m-%Y')
        if CURRENT_DATE <= spec_freeze_date:
            return None  # Spec freeze has not yet been reached

        ext_tags = str(row.get('ISW_External_Tags', '') or '')
        if not ext_tags or ext_tags.lower() == 'nan':
            return None

        ra_match = _re.search(r'<RA_DD>(.*?)</RA_DD>', ext_tags, _re.IGNORECASE | _re.DOTALL)
        if ra_match and ra_match.group(1).strip().lower() == 'dd.mm.yy':
            days_overdue = (CURRENT_DATE - spec_freeze_date).days
            return {
                'violated': True,
                'message': (
                    f"RA due date (RA_DD) not updated {days_overdue} days after "
                    f"earliest mapped release Spec Freeze ({spec_freeze_str}). "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_overdue,
            }
    except Exception as e:
        print(f"Error in check_isw_ra_after_spec_freeze: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — Deadline Readiness Check
# ---------------------------------------------------------------------------

def check_isw_deadline_readiness(row) -> dict | None:
    """
    By the earliest of [RA Due Date, PFAM Spec Freeze], all five conditions
    must be satisfied:

        1. System allocation is set (ISW_Allocation not empty)
        2. Impact analysis is set  (IRM_Impact_Analysis_Status == 'Analyzed')
        3. DOORS stakeholder requirement baseline is Review End or ACCEPTED
           (all <Stakeholder_planned_requirements> TargetState values in
            ISW_Tags XML must be 'ACCEPTED' or 'REVIEW_END')
        4. I-FD created and Evaluated  (ISW_has_evaluated_FD flag)
        5. I-SW is Evaluated           (ISW_LC_State in 'Evaluated'/'Closed')

    If the deadline has not yet been reached, the rule is skipped.
    If any conditions are not met after the deadline, all failing items are
    listed in a single violation message.
    """
    try:
        # ------------------------------------------------------------------
        # 1. Determine deadline = min(RA_DD, PFAM_Spec_Freeze)
        # ------------------------------------------------------------------
        # Parse RA_DD from External Tags XML
        ra_date = None
        ext_tags = str(row.get('ISW_External_Tags', '') or '')
        if ext_tags and ext_tags.lower() != 'nan':
            ra_match = _re.search(
                r'<RA_DD>(.*?)</RA_DD>', ext_tags, _re.IGNORECASE | _re.DOTALL
            )
            if ra_match:
                ra_date = _parse_ext_date(ra_match.group(1))

        # ISW_earliest_spec_freeze is pre-computed in data_loader.py
        spec_freeze_date = None
        sf_str = str(row.get('ISW_earliest_spec_freeze', '') or '')
        if sf_str and sf_str != 'NA':
            try:
                spec_freeze_date = pd.to_datetime(sf_str, format='%d-%m-%Y')
            except Exception:
                pass

        # Need at least one valid deadline date to evaluate this rule
        candidates = [d for d in [ra_date, spec_freeze_date] if d is not None]
        if not candidates:
            return None

        deadline = min(candidates)
        if CURRENT_DATE <= deadline:
            return None   # Deadline not yet reached — nothing to check

        days_overdue = (CURRENT_DATE - deadline).days
        deadline_str = deadline.strftime('%d-%m-%Y')

        # Show which date was used as the deadline
        if ra_date is not None and spec_freeze_date is not None:
            deadline_label = (
                f"RA Due Date ({ra_date.strftime('%d-%m-%Y')})"
                if ra_date <= spec_freeze_date
                else f"Spec Freeze ({spec_freeze_date.strftime('%d-%m-%Y')})"
            )
        elif ra_date is not None:
            deadline_label = f"RA Due Date ({deadline_str})"
        else:
            deadline_label = f"Spec Freeze ({deadline_str})"

        # ------------------------------------------------------------------
        # 2. Evaluate each readiness condition
        # ------------------------------------------------------------------
        issues = []

        # Condition 1 — Allocation set
        allocation = str(row.get('ISW_Allocation', '') or '').strip()
        if not allocation or allocation.lower() == 'nan':
            issues.append('Allocation not set')

        # Condition 2 — Impact analysis set
        irm_status = str(row.get('IRM_Impact_Analysis_Status', '') or '').strip()
        if irm_status.lower() != 'analyzed':
            issues.append(
                f"Impact analysis not set (status: {irm_status if irm_status and irm_status.lower() != 'nan' else 'empty'})"
            )

        # Condition 3 — DOORS stakeholder requirement baseline ACCEPTED / REVIEW_END
        isw_tags = str(row.get('ISW_Tags', '') or '')
        compliant_states = {'ACCEPTED', 'REVIEW_END'}
        if isw_tags and isw_tags.lower() != 'nan':
            stakeholder_states = _re.findall(
                r'<Stakeholder_planned_requirements[^>]+TargetState="([^"]+)"',
                isw_tags,
            )
            if not stakeholder_states:
                issues.append('No DOORS stakeholder requirement baseline linked')
            else:
                non_compliant = [s for s in stakeholder_states if s.upper() not in compliant_states]
                if non_compliant:
                    issues.append(
                        f"DOORS baseline not ACCEPTED/REVIEW_END "
                        f"(found: {', '.join(sorted(set(non_compliant)))})"
                    )
        else:
            issues.append('No DOORS stakeholder requirement baseline linked')

        # Condition 4 — I-FD created and Evaluated for this release
        if not row.get('ISW_has_evaluated_FD', False):
            issues.append('No I-FD created and Evaluated for this release')

        # Condition 5 — I-SW Evaluated
        lc_state = str(row.get('ISW_LC_State', '') or '').strip()
        if lc_state.lower() not in ('evaluated', 'closed'):
            issues.append(
                f"I-SW not Evaluated (current state: {lc_state if lc_state and lc_state.lower() != 'nan' else 'unknown'})"
            )

        if issues:
            return {
                'violated': True,
                'message': (
                    f"{deadline_label} passed {days_overdue} day(s) ago — "
                    f"readiness not complete: {'; '.join(issues)}. "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_overdue,
            }

    except Exception as e:
        print(f"Error in check_isw_deadline_readiness: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — ATP Received Date Not Updated After ATP Due Date
# ---------------------------------------------------------------------------

def check_isw_atp_rcv(row) -> dict | None:
    """
    Once the ATP Due Date (ATP_DD) in the External Tags XML has passed,
    the ATP Received Date (ATP_RCV) must be filled in — i.e. it must no
    longer hold the placeholder value 'dd.mm.yy' or be empty.

    ATP_DD  — Acceptance Test Protocol due date.
    ATP_RCV — Date on which the ATP was actually received/completed.

    If ATP_DD is absent or not yet reached, the rule is skipped.
    """
    try:
        ext_tags = str(row.get('ISW_External_Tags', '') or '')
        if not ext_tags or ext_tags.lower() == 'nan':
            return None

        atp_dd_match  = _re.search(r'<ATP_DD>(.*?)</ATP_DD>',   ext_tags, _re.IGNORECASE | _re.DOTALL)
        atp_rcv_match = _re.search(r'<ATP_RCV>(.*?)</ATP_RCV>', ext_tags, _re.IGNORECASE | _re.DOTALL)

        if not atp_dd_match:
            return None  # No ATP_DD field in this I-SW

        atp_dd_date = _parse_ext_date(atp_dd_match.group(1))
        if atp_dd_date is None:
            return None  # ATP_DD is the placeholder — not yet set

        if CURRENT_DATE < atp_dd_date:
            return None  # ATP due date not yet reached

        days_overdue = (CURRENT_DATE - atp_dd_date).days
        atp_dd_str   = atp_dd_date.strftime('%d-%m-%Y')

        # Check ATP_RCV is filled
        atp_rcv_raw = atp_rcv_match.group(1).strip() if atp_rcv_match else ''
        if not atp_rcv_raw or _parse_ext_date(atp_rcv_raw) is None:
            return {
                'violated': True,
                'message': (
                    f"ATP received date (ATP_RCV) not updated {days_overdue} day(s) "
                    f"after ATP due date ({atp_dd_str}). "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_overdue,
            }

    except Exception as e:
        print(f"Error in check_isw_atp_rcv: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — Post-ATP Readiness Check
# ---------------------------------------------------------------------------

def check_isw_post_atp_readiness(row) -> dict | None:
    """
    On or after the ATP Received Date (ATP_RCV), two conditions must be met:

        1. I-SW is in a committed/progress state:
               ISW_LC_State ∈ {Committed, Implemented, Closed}
        2. Stakeholder requirement baseline is ACCEPTED:
               All <Stakeholder_planned_requirements> TargetState values
               in ISW_Tags XML must be 'ACCEPTED'.

    If ATP_RCV is absent or not yet reached, the rule is skipped.
    """
    try:
        ext_tags = str(row.get('ISW_External_Tags', '') or '')
        if not ext_tags or ext_tags.lower() == 'nan':
            return None

        atp_rcv_match = _re.search(
            r'<ATP_RCV>(.*?)</ATP_RCV>', ext_tags, _re.IGNORECASE | _re.DOTALL
        )
        if not atp_rcv_match:
            return None

        atp_rcv_date = _parse_ext_date(atp_rcv_match.group(1))
        if atp_rcv_date is None:
            return None  # ATP_RCV not yet filled in

        if CURRENT_DATE < atp_rcv_date:
            return None  # ATP received date not yet reached

        days_since = (CURRENT_DATE - atp_rcv_date).days
        atp_rcv_str = atp_rcv_date.strftime('%d-%m-%Y')

        issues = []

        # Condition 1 — I-SW state must be Committed / Implemented / Closed
        lc_state = str(row.get('ISW_LC_State', '') or '').strip().lower()
        committed_states = {'committed', 'implemented', 'closed'}
        if lc_state not in committed_states:
            issues.append(
                f"I-SW not in Committed/Implemented/Closed state "
                f"(current state: {lc_state if lc_state and lc_state != 'nan' else 'unknown'})"
            )

        # Condition 2 — All DOORS stakeholder baselines must be ACCEPTED
        isw_tags = str(row.get('ISW_Tags', '') or '')
        if isw_tags and isw_tags.lower() != 'nan':
            stakeholder_states = _re.findall(
                r'<Stakeholder_planned_requirements[^>]+TargetState="([^"]+)"',
                isw_tags,
            )
            if not stakeholder_states:
                issues.append('No DOORS stakeholder requirement baseline linked')
            else:
                non_accepted = [s for s in stakeholder_states if s.upper() != 'ACCEPTED']
                if non_accepted:
                    issues.append(
                        f"Stakeholder requirement baseline not ACCEPTED "
                        f"(found: {', '.join(sorted(set(non_accepted)))})"
                    )
        else:
            issues.append('No DOORS stakeholder requirement baseline linked')

        if issues:
            return {
                'violated': True,
                'message': (
                    f"ATP_RCV date ({atp_rcv_str}) passed {days_since} day(s) ago — "
                    f"post-ATP conditions not met: {'; '.join(issues)}. "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_since,
            }

    except Exception as e:
        print(f"Error in check_isw_post_atp_readiness: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.1 — PFAM Planning Freeze Readiness Check
# ---------------------------------------------------------------------------

def check_isw_planning_freeze_readiness(row) -> dict | None:
    """
    On or after the earliest PFAM Planning Freeze date mapped to this I-SW,
    two conditions must be satisfied for the I-SW:

        1. I-SW is in Committed, Implemented, or Closed state.
        2. ATP_RCV date is filled in (not the placeholder 'dd.mm.yy' or empty).

    The ISW_earliest_planning_freeze column is pre-computed in data_loader.py
    as the minimum PFAM Planning Freeze date across all releases linked to
    this I-SW.
    """
    try:
        pf_str = str(row.get('ISW_earliest_planning_freeze', '') or '')
        if not pf_str or pf_str == 'NA':
            return None  # No planning freeze date available — skip

        try:
            pf_date = pd.to_datetime(pf_str, format='%d-%m-%Y')
        except Exception:
            return None

        if CURRENT_DATE < pf_date:
            return None  # Planning freeze not yet reached

        days_overdue = (CURRENT_DATE - pf_date).days
        pf_str_fmt   = pf_date.strftime('%d-%m-%Y')

        issues = []

        # Condition 1 — I-SW state must be Committed / Implemented / Closed
        lc_state = str(row.get('ISW_LC_State', '') or '').strip().lower()
        committed_states = {'committed', 'implemented', 'closed'}
        if lc_state not in committed_states:
            issues.append(
                f"I-SW not in Committed/Implemented/Closed state "
                f"(current state: {lc_state if lc_state and lc_state != 'nan' else 'unknown'})"
            )

        # Condition 2 — ATP_RCV must be filled in
        ext_tags = str(row.get('ISW_External_Tags', '') or '')
        atp_rcv_filled = False
        if ext_tags and ext_tags.lower() != 'nan':
            atp_rcv_match = _re.search(
                r'<ATP_RCV>(.*?)</ATP_RCV>', ext_tags, _re.IGNORECASE | _re.DOTALL
            )
            if atp_rcv_match and _parse_ext_date(atp_rcv_match.group(1)) is not None:
                atp_rcv_filled = True
        if not atp_rcv_filled:
            issues.append('ATP_RCV date not filled in')

        if issues:
            return {
                'violated': True,
                'message': (
                    f"PFAM Planning Freeze ({pf_str_fmt}) passed {days_overdue} day(s) ago — "
                    f"conditions not met: {'; '.join(issues)}. "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_overdue,
            }

    except Exception as e:
        print(f"Error in check_isw_planning_freeze_readiness: {e}")
    return None


# ---------------------------------------------------------------------------
# SUP.10 — Post-Commitment Readiness Check
# ---------------------------------------------------------------------------

def check_sup10_committed_readiness(row) -> dict | None:
    """
    3 days after the I-SW reaches Committed (or beyond) state, the following
    must all be true for the mapped PFAM release:

        1. I-FD is in Committed state (or Implemented / Closed).
        2. BC-Release is in Planned state.
        3. BC-Release is mapped to the PVAR (BC-R has a valid BCR_id).

    The three flags are pre-computed in data_loader.py by inspecting I-FD rows
    (rows sourced from I_FD_FDEC.xlsx, identified by having no ISW_id) and
    grouping by the shared release_id (PFAM id).
    """
    try:
        # Gate 1 — I-SW must be in Committed / Implemented / Closed
        lc_state = str(row.get('ISW_LC_State', '') or '').strip().lower()
        committed_states = {'committed', 'implemented', 'closed'}
        if lc_state not in committed_states:
            return None  # I-SW not yet committed — skip

        # Gate 2 — 3-day grace period from I-SW submit date
        days_since = _days_since_submit(row)
        if days_since is None or days_since <= 3:
            return None

        issues = []

        # Condition 1 — I-FD in Committed / Implemented / Closed state
        if not row.get('ISW_has_committed_FD', False):
            issues.append('No I-FD in Committed/Implemented/Closed state for this release')

        # Condition 2 — BC-Release in Planned state
        if not row.get('ISW_has_planned_BCR', False):
            issues.append('No BC-Release in Planned state for this release')

        # Condition 3 — BC-Release mapped to PVAR
        if not row.get('ISW_BCR_mapped_to_pvar', False):
            issues.append('BC-Release not mapped to PVAR')

        if issues:
            submit_str = str(row.get('ISW_Submit_Date', '') or '')
            return {
                'violated': True,
                'message': (
                    f"I-SW is {lc_state.capitalize()} for {days_since} days "
                    f"(submit date: {submit_str}) but SUP.10 conditions not met: "
                    f"{'; '.join(issues)}. "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_since - 3,
            }

    except Exception as e:
        print(f"Error in check_sup10_committed_readiness: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.2 — System Requirement Accepted Baseline Check
# ---------------------------------------------------------------------------

def check_sys2_sys_req_acceptance(row) -> dict | None:
    """
    2 weeks after the earlier of:
        a) I-SW Committed Date  (ISW_Committed_Date column, else ISW_Submit_Date fallback)
        b) Planned date of RbD_SysReq_SysArch  (<RbD_SysReq_SysArch> in ISW_External_Tags)

    … the System Requirement baseline in ISW_Tags must have TargetState == 'ACCEPTED'
    for all <System_planned_requirements> entries.

    Process area: SYS.2
    """
    try:
        # ---- a) I-SW committed date (explicit column or submit-date fallback) ----
        committed_date = None
        cmt_str = str(row.get('ISW_Committed_Date', '') or '')
        if cmt_str and cmt_str != 'NA':
            try:
                committed_date = pd.to_datetime(cmt_str, format='%d-%m-%Y')
            except Exception:
                pass

        if committed_date is None:
            submit_str = str(row.get('ISW_Submit_Date', '') or '')
            if submit_str and submit_str != 'NA':
                try:
                    committed_date = pd.to_datetime(submit_str, format='%d-%m-%Y')
                except Exception:
                    pass

        # ---- b) RbD_SysReq_SysArch planned date from External Tags ----
        rbd_date = None
        ext_tags = str(row.get('ISW_External_Tags', '') or '')
        if ext_tags and ext_tags.lower() != 'nan':
            rbd_match = _re.search(
                r'<RbD_SysReq_SysArch>(.*?)</RbD_SysReq_SysArch>',
                ext_tags, _re.IGNORECASE | _re.DOTALL
            )
            if rbd_match:
                rbd_date = _parse_ext_date(rbd_match.group(1))

        # ---- Determine trigger date = earliest of the two ----
        candidates = [d for d in [committed_date, rbd_date] if d is not None]
        if not candidates:
            return None

        trigger_date = min(candidates)
        days_since_trigger = (CURRENT_DATE - trigger_date).days
        if days_since_trigger < 14:
            return None   # 2-week grace period not yet elapsed

        days_overdue = days_since_trigger - 14
        trigger_str  = trigger_date.strftime('%d-%m-%Y')

        # ---- Check System Requirement baseline in ISW_Tags ----
        isw_tags = str(row.get('ISW_Tags', '') or '')
        if not isw_tags or isw_tags.lower() == 'nan':
            return {
                'violated': True,
                'message': (
                    f"No System requirement baseline linked 2+ weeks after trigger date "
                    f"({trigger_str}). Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_overdue,
            }

        sys_req_states = _re.findall(
            r'<System_planned_requirements[^>]+TargetState="([^"]+)"',
            isw_tags,
        )
        if not sys_req_states:
            return {
                'violated': True,
                'message': (
                    f"No System requirement baseline linked 2+ weeks after trigger date "
                    f"({trigger_str}). Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_overdue,
            }

        non_accepted = [s for s in sys_req_states if s.upper() != 'ACCEPTED']
        if non_accepted:
            return {
                'violated': True,
                'message': (
                    f"System requirement baseline not in ACCEPTED state "
                    f"(found: {', '.join(sorted(set(non_accepted)))}) — "
                    f"{days_overdue} day(s) after 2-week deadline from trigger date "
                    f"({trigger_str}). Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_overdue,
            }

    except Exception as e:
        print(f"Error in check_sys2_sys_req_acceptance: {e}")
    return None


# ---------------------------------------------------------------------------
# SWE.1 — Post-I-SW-Committed State Readiness Check
# ---------------------------------------------------------------------------

def check_swe1_post_isw_committed(row) -> dict | None:
    """
    2 weeks after the I-SW reaches Committed (or beyond) state, the following
    must all be true:

        1. I-FD is in Committed / Implemented / Closed state.
        2. BC-Release is in Planned state.
        3. I-FD SW requirement baseline is ACCEPTED
           (all <SW_planned_requirements> TargetState values in
            ISW_Tags XML must be 'ACCEPTED').

    Process area: SWE.1
    """
    try:
        # Gate 1 — I-SW must be in Committed / Implemented / Closed
        lc_state = str(row.get('ISW_LC_State', '') or '').strip().lower()
        committed_states = {'committed', 'implemented', 'closed'}
        if lc_state not in committed_states:
            return None  # I-SW not yet committed — skip

        # Gate 2 — 14-day grace period from I-SW submission (proxy for committed date)
        days_since = _days_since_submit(row)
        if days_since is None or days_since <= 14:
            return None

        issues = []

        # Condition 1 — I-FD in Committed / Implemented / Closed state
        if not row.get('ISW_has_committed_FD', False):
            issues.append('No I-FD in Committed/Implemented/Closed state for this release')

        # Condition 2 — BC-Release in Planned state
        if not row.get('ISW_has_planned_BCR', False):
            issues.append('No BC-Release in Planned state for this release')

        # Condition 3 — I-FD SW requirement baseline ACCEPTED
        isw_tags = str(row.get('ISW_Tags', '') or '')
        if isw_tags and isw_tags.lower() != 'nan':
            sw_req_states = _re.findall(
                r'<SW_planned_requirements[^>]+TargetState="([^"]+)"',
                isw_tags,
            )
            if not sw_req_states:
                issues.append('No SW requirement baseline linked')
            else:
                non_accepted = [s for s in sw_req_states if s.upper() != 'ACCEPTED']
                if non_accepted:
                    issues.append(
                        f"SW requirement baseline not in ACCEPTED state "
                        f"(found: {', '.join(sorted(set(non_accepted)))})"
                    )
        else:
            issues.append('No SW requirement baseline linked')

        if issues:
            submit_str = str(row.get('ISW_Submit_Date', '') or '')
            return {
                'violated': True,
                'message': (
                    f"I-SW is {lc_state.capitalize()} for {days_since} days "
                    f"(submit date: {submit_str}) but SWE.1 conditions not met 2 weeks "
                    f"after committed state: {'; '.join(issues)}. "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_since - 14,
            }

    except Exception as e:
        print(f"Error in check_swe1_post_isw_committed: {e}")
    return None


# ---------------------------------------------------------------------------
# SUP.10 — PFAM Implementation Freeze Readiness Check
# ---------------------------------------------------------------------------

def check_sup10_impl_freeze_readiness(row) -> dict | None:
    """
    On or after the earliest PFAM Implementation Freeze date mapped to this
    I-SW, the following must all be true for the release:

        1. All BC-Releases are in DEVELOPED / Closed state.
        2. All I-FDs are in Implemented / Closed state.

    The ISW_earliest_impl_freeze column is pre-computed in data_loader.py
    as the minimum PFAM Implementation Freeze date across all releases linked
    to this I-SW.

    Process area: SUP.10
    """
    try:
        if_str = str(row.get('ISW_earliest_impl_freeze', '') or '')
        if not if_str or if_str == 'NA':
            return None  # No implementation freeze date — skip

        try:
            if_date = pd.to_datetime(if_str, format='%d-%m-%Y')
        except Exception:
            return None

        if CURRENT_DATE < if_date:
            return None  # Implementation freeze not yet reached

        days_overdue = (CURRENT_DATE - if_date).days
        if_str_fmt   = if_date.strftime('%d-%m-%Y')

        issues = []

        # Condition 1 — All BC-Releases DEVELOPED / Closed
        if not row.get('ISW_all_bcs_developed_closed', False):
            issues.append('Not all BC-Releases are in DEVELOPED/Closed state')

        # Condition 2 — All I-FDs Implemented / Closed
        if not row.get('ISW_all_ifds_implemented_closed', False):
            issues.append('Not all I-FDs are in Implemented/Closed state')

        if issues:
            return {
                'violated': True,
                'message': (
                    f"PFAM Implementation Freeze ({if_str_fmt}) passed "
                    f"{days_overdue} day(s) ago — conditions not met: "
                    f"{'; '.join(issues)}. "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_overdue,
            }

    except Exception as e:
        print(f"Error in check_sup10_impl_freeze_readiness: {e}")
    return None


# ---------------------------------------------------------------------------
# SUP.10 — I-FD SCM Reference Check (1 week before BC planned date)
# ---------------------------------------------------------------------------

def check_fd_scm_ref_before_bc_planned(row) -> dict | None:
    """
    Applied to I-FD rows (rows from I_FD_FDEC.xlsx — identified by row_type='fd').

    1 week before the BC-Release planned date (WI_Planned_Date for FD rows),
    two conditions must be met:

        1. I-FD is in Implemented (or Closed) state.
        2. SCM reference of FC (Feature Complete) is updated in the BC-Release
           background (FD_SCM_References field is non-empty).

    If the deadline has not yet been reached, the rule is skipped.

    Process area: SUP.10
    """
    try:
        # Only applicable to FD rows (from I_FD_FDEC.xlsx)
        if str(row.get('row_type', '')).strip() != 'fd':
            return None

        bc_planned_str = str(row.get('WI_Planned_Date', '') or '')
        if not bc_planned_str or bc_planned_str == 'NA':
            return None

        try:
            bc_planned = pd.to_datetime(bc_planned_str, format='%d-%m-%Y')
        except Exception:
            return None

        # Activate 1 week (7 days) before BC planned date
        deadline = bc_planned - pd.Timedelta(days=7)
        if CURRENT_DATE < deadline:
            return None  # Too early — not yet 1 week before BC planned

        days_overdue = (CURRENT_DATE - deadline).days

        issues = []

        # Condition 1 — I-FD in Implemented or Closed state
        lcs = str(row.get('WI_LCS', '') or '').strip()
        if lcs.lower() not in ('implemented', 'closed'):
            issues.append(
                f"I-FD not Implemented/Closed (current state: "
                f"{lcs if lcs and lcs.lower() != 'nan' else 'unknown'})"
            )

        # Condition 2 — SCM reference of FC updated (FD_SCM_References non-empty)
        scm_ref = str(row.get('FD_SCM_References', '') or '').strip()
        if not scm_ref or scm_ref.lower() == 'nan':
            issues.append('SCM reference of FC not updated in IPE (FD_SCM_References is empty)')

        if issues:
            fd_id = str(row.get('WI_Id', '') or '')
            return {
                'violated': True,
                'message': (
                    f"1 week before BC planned date ({bc_planned_str}) — "
                    f"I-FD {fd_id} not ready: {'; '.join(issues)}. "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_overdue,
            }

    except Exception as e:
        print(f"Error in check_fd_scm_ref_before_bc_planned: {e}")
    return None


# ---------------------------------------------------------------------------
# SUP.10 — PFAM Planned Date Readiness Check (3 days before)
# ---------------------------------------------------------------------------

def check_sup10_pfam_planned_date_readiness(row) -> dict | None:
    """
    3 days before the earliest PFAM Planned Date across all releases mapped
    to this I-SW, the following must all be true:

        1. All I-FDs for the release are in Closed state.
        2. RRM (Release Requirements Mapping) is in Implemented state for the
           release — tracked by BCR_LC_State in I_FD_FDEC data.

    ISW_earliest_pfam_planned_date and the two per-release flags are
    pre-computed in data_loader.py.

    Process area: SUP.10
    """
    try:
        pd_str = str(row.get('ISW_earliest_pfam_planned_date', '') or '')
        if not pd_str or pd_str == 'NA':
            return None

        try:
            pd_date = pd.to_datetime(pd_str, format='%d-%m-%Y')
        except Exception:
            return None

        # Activate 3 days before PFAM planned date
        deadline = pd_date - pd.Timedelta(days=3)
        if CURRENT_DATE < deadline:
            return None

        days_overdue = (CURRENT_DATE - deadline).days
        pd_str_fmt   = pd_date.strftime('%d-%m-%Y')

        issues = []

        # Condition 1 — All I-FDs Closed
        if not row.get('ISW_all_fds_strictly_closed', False):
            issues.append('Not all I-FDs are in Closed state (BC-R not closed)')

        # Condition 2 — RRM in Implemented state
        if not row.get('ISW_rrm_implemented', False):
            issues.append('RRM is not in Implemented state for this release')

        if issues:
            return {
                'violated': True,
                'message': (
                    f"3 days before PFAM planned date ({pd_str_fmt}) — "
                    f"conditions not met {days_overdue} day(s) before deadline: "
                    f"{'; '.join(issues)}. "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_overdue,
            }

    except Exception as e:
        print(f"Error in check_sup10_pfam_planned_date_readiness: {e}")
    return None


# ---------------------------------------------------------------------------
# SUP.10 — IRM Qualified & I-SW Closed After PVAR Release Date
# ---------------------------------------------------------------------------

def check_sup10_irm_qualified_isw_closed(row) -> dict | None:
    """
    2 weeks after the PVAR release date (PFAM Planned Date), the I-SW must
    be Closed and IRM must be Qualified.

    Two sub-cases:
        Single PVAR  — use the PFAM Planned Date directly.
                       Check: IRM_LC_State == 'Qualified' AND ISW_LC_State == 'Closed'.
        Multi-PVAR   — I-SW is mapped to more than one PVAR/release.
                       Use the LATEST PFAM Planned Date across all PVARs.
                       Check: ISW_LC_State == 'Closed' (IRM check also applied).

    ISW_pvar_count and ISW_latest_pfam_planned_date are pre-computed in
    data_loader.py.

    Process area: SUP.10
    """
    try:
        pvar_count = int(row.get('ISW_pvar_count', 0) or 0)

        # Determine the reference date:
        #   single PVAR → earliest (= same as only) planned date
        #   multi-PVAR  → latest planned date (I-SW must be closed after ALL releases)
        if pvar_count <= 1:
            ref_str = str(row.get('ISW_earliest_pfam_planned_date', '') or '')
        else:
            ref_str = str(row.get('ISW_latest_pfam_planned_date', '') or '')

        if not ref_str or ref_str == 'NA':
            return None

        try:
            ref_date = pd.to_datetime(ref_str, format='%d-%m-%Y')
        except Exception:
            return None

        # Check activates 2 weeks after the reference date
        deadline = ref_date + pd.Timedelta(days=14)
        if CURRENT_DATE < deadline:
            return None

        days_overdue = (CURRENT_DATE - deadline).days
        ref_str_fmt  = ref_date.strftime('%d-%m-%Y')

        issues = []

        # Condition — I-SW must be Closed
        lc_state = str(row.get('ISW_LC_State', '') or '').strip().lower()
        if lc_state != 'closed':
            issues.append(
                f"I-SW not Closed (current state: "
                f"{lc_state if lc_state and lc_state != 'nan' else 'unknown'})"
            )

        # Condition — IRM must be Qualified
        irm_lc = str(row.get('IRM_LC_State', '') or '').strip().lower()
        if irm_lc != 'qualified':
            issues.append(
                f"IRM not Qualified (current IRM LC state: "
                f"{irm_lc if irm_lc and irm_lc != 'nan' else 'unknown'})"
            )

        if issues:
            pvar_label = (
                f"PVAR release date ({ref_str_fmt})"
                if pvar_count <= 1
                else f"latest PVAR release date ({ref_str_fmt}, mapped to {pvar_count} PVARs)"
            )
            return {
                'violated': True,
                'message': (
                    f"2 weeks after {pvar_label} — "
                    f"conditions not met {days_overdue} day(s) after deadline: "
                    f"{'; '.join(issues)}. "
                    f"Deviation mail to be sent to FDEC DL."
                ),
                'days_overdue': days_overdue,
            }

    except Exception as e:
        print(f"Error in check_sup10_irm_qualified_isw_closed: {e}")
    return None


# ---------------------------------------------------------------------------
# Shared helper — RbD WI presence check
# ---------------------------------------------------------------------------

def _check_rbd_wi_presence(row, required: list[str], process_area: str) -> dict | None:
    """
    Check that all required RbD WI types are present for this I-SW.

    Required types are matched against ISW_rbd_types (a frozenset of tag names
    pre-computed by data_loader.py from WI_Title values like '[RbD_StkhReq]_...').

    A 3-day grace period from the I-SW submit date is applied before checking.
    """
    days_since = _days_since_submit(row)
    if days_since is None or days_since <= 3:
        return None  # grace period — too early to flag

    rbd_types = row.get('ISW_rbd_types') or frozenset()
    missing = [t for t in required if t not in rbd_types]

    if missing:
        submit_str = str(row.get('ISW_Submit_Date', '') or '')
        return {
            'violated': True,
            'message': (
                f"Missing required RbD work item(s) for {process_area}: "
                f"{', '.join(missing)} "
                f"(I-SW submit date: {submit_str}). "
                f"Deviation mail to be sent to FDEC DL."
            ),
            'days_overdue': days_since - 3,
        }
    return None


# ---------------------------------------------------------------------------
# SYS.1 — Required RbD WI Types Present
# ---------------------------------------------------------------------------

def check_rbd_sys1_wis_present(row) -> dict | None:
    """
    After 3 days from I-SW submit date, the following RbD WI types must exist:
        • RbD_StkhReq
        • RbD_StkhReq_Review
    Process area: SYS.1
    """
    try:
        return _check_rbd_wi_presence(
            row,
            required=['RbD_StkhReq', 'RbD_StkhReq_Review'],
            process_area='SYS.1',
        )
    except Exception as e:
        print(f"Error in check_rbd_sys1_wis_present: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.2 — Required RbD WI Types Present
# ---------------------------------------------------------------------------

def check_rbd_sys2_wis_present(row) -> dict | None:
    """
    After 3 days from I-SW submit date, the following RbD WI types must exist:
        • RbD_SysReq_SysArch
        • RbD_SysReq_Review
        • RbD_InterfaceClearing
    Process area: SYS.2
    """
    try:
        return _check_rbd_wi_presence(
            row,
            required=['RbD_SysReq_SysArch', 'RbD_SysReq_Review', 'RbD_InterfaceClearing'],
            process_area='SYS.2',
        )
    except Exception as e:
        print(f"Error in check_rbd_sys2_wis_present: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.3 — Required RbD WI Types Present
# ---------------------------------------------------------------------------

def check_rbd_sys3_wis_present(row) -> dict | None:
    """
    After 3 days from I-SW submit date, the following RbD WI types must exist:
        • RbD_SysArch_Review
    Process area: SYS.3
    """
    try:
        return _check_rbd_wi_presence(
            row,
            required=['RbD_SysArch_Review'],
            process_area='SYS.3',
        )
    except Exception as e:
        print(f"Error in check_rbd_sys3_wis_present: {e}")
    return None


# ---------------------------------------------------------------------------
# SYS.5 — Required RbD WI Types Present
# ---------------------------------------------------------------------------

def check_rbd_sys5_wis_present(row) -> dict | None:
    """
    After 3 days from I-SW submit date, the following RbD WI types must exist:
        • RbD_SysQT_Review
        • RbD_SysQT_Spec
        • RbD_SysQT_Exec
        • RbD_JVexec
    Process area: SYS.5
    """
    try:
        return _check_rbd_wi_presence(
            row,
            required=['RbD_SysQT_Review', 'RbD_SysQT_Spec', 'RbD_SysQT_Exec', 'RbD_JVexec'],
            process_area='SYS.5',
        )
    except Exception as e:
        print(f"Error in check_rbd_sys5_wis_present: {e}")
    return None
