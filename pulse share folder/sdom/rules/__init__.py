"""
rules/__init__.py
=================
The RuleEngine class — the single entry point for all compliance checks.

How it works
------------
1.  Rules are registered with add_rule(), specifying:
        name          — human-readable rule label shown in the dashboard
        check_fn      — callable(row) -> None | violation_dict
        severity      — 'High' | 'Medium' | 'Low'
        process_area  — e.g. 'SYS.1'
        level         — 'wi'  (checked per WI row)
                        'isw' (checked once per I-SW, deduplicated by ISW_id)

2.  check_all_rules(df) iterates the DataFrame and calls each registered
    check function.  ISW-level rules are deduplicated so that the same I-SW
    only generates one violation entry per rule regardless of how many WI rows
    it has.

Adding a new rule
-----------------
    a) Write your check function in wi_rules.py or isw_rules.py.
    b) Import and register it in _register_default_rules() below.
    See ADDING_RULES.md for a step-by-step guide with examples.
"""

import pandas as pd

from rules.wi_rules import (
    check_planned_date_deviation,
    check_stakeholder_review_deviation,
    check_effort_estimation,
    check_excessive_effort,
    check_wi_planned_date_missing,
    check_wi_estimation_comment_missing,
    check_wi_effort_plausibility,
)
from rules.isw_rules import (
    check_isw_system_allocation,
    check_isw_wi_template,
    check_isw_release_mapping,
    check_isw_dcr_ra_dates,
    check_isw_ra_after_spec_freeze,
    check_isw_deadline_readiness,
    check_isw_atp_rcv,
    check_isw_post_atp_readiness,
    check_isw_planning_freeze_readiness,
    check_sup10_committed_readiness,
    check_sys2_sys_req_acceptance,
    check_swe1_post_isw_committed,
    check_sup10_impl_freeze_readiness,
    check_fd_scm_ref_before_bc_planned,
    check_sup10_pfam_planned_date_readiness,
    check_sup10_irm_qualified_isw_closed,
    check_rbd_sys1_wis_present,
    check_rbd_sys2_wis_present,
    check_rbd_sys3_wis_present,
    check_rbd_sys5_wis_present,
)


class RuleEngine:
    """
    Registry and executor for all SYS.1 compliance rules.

    Usage
    -----
        engine = RuleEngine()
        violations = engine.check_all_rules(df)
    """

    def __init__(self):
        self.rules: list[dict] = []
        self._register_default_rules()

    # ------------------------------------------------------------------
    # Rule registration
    # ------------------------------------------------------------------

    def _register_default_rules(self):
        """Register all active rules in the order they appear in the dashboard."""

        # ---- WI-level rules (SYS.1) -----------------------------------
        self.add_rule(
            name="SYS.1 - Planned Date Deviation",
            check_fn=check_planned_date_deviation,
            severity="High",
            process_area="SYS.1",
        )
        self.add_rule(
            name="SYS.1 - Stakeholder Review Date Deviation",
            check_fn=check_stakeholder_review_deviation,
            severity="High",
            process_area="SYS.1",
        )
        self.add_rule(
            name="SYS.1 - Missing Effort Estimation",
            check_fn=check_effort_estimation,
            severity="Medium",
            process_area="SYS.1",
        )
        self.add_rule(
            name="SYS.1 - Invalid Effort Hours (0 or >70)",
            check_fn=check_excessive_effort,
            severity="Medium",
            process_area="SYS.1",
        )
        self.add_rule(
            name="SYS.1 - WI Planned Date Not Set",
            check_fn=check_wi_planned_date_missing,
            severity="Medium",
            process_area="SYS.1",
        )
        self.add_rule(
            name="SYS.1 - WI Estimation Comment Missing",
            check_fn=check_wi_estimation_comment_missing,
            severity="Medium",
            process_area="SYS.1",
        )
        self.add_rule(
            name="SYS.1 - WI Effort vs Planned Date Implausible",
            check_fn=check_wi_effort_plausibility,
            severity="Medium",
            process_area="SYS.1",
        )

        # ---- ISW-level rules (SYS.1) ----------------------------------
        # These are evaluated once per I-SW (not per WI row).
        # The 3-day grace period from I-SW Submit Date applies to all ISW rules.
        self.add_rule(
            name="SYS.1 - I-SW System Allocation Not Done",
            check_fn=check_isw_system_allocation,
            severity="High",
            process_area="SYS.1",
            level="isw",
        )
        self.add_rule(
            name="SYS.1 - I-SW WIs Not Created (FDEC Template Missing)",
            check_fn=check_isw_wi_template,
            severity="High",
            process_area="SYS.1",
            level="isw",
        )
        self.add_rule(
            name="SYS.1 - I-SW Not Mapped to Any Release",
            check_fn=check_isw_release_mapping,
            severity="High",
            process_area="SYS.1",
            level="isw",
        )
        self.add_rule(
            name="SYS.1 - I-SW DCR/RA Dates Not Updated",
            check_fn=check_isw_dcr_ra_dates,
            severity="High",
            process_area="SYS.1",
            level="isw",
        )
        self.add_rule(
            name="SYS.1 - RA Due Date Not Set After Spec Freeze",
            check_fn=check_isw_ra_after_spec_freeze,
            severity="High",
            process_area="SYS.1",
            level="isw",
        )
        self.add_rule(
            name="SYS.1 - Deadline Readiness Not Complete",
            check_fn=check_isw_deadline_readiness,
            severity="High",
            process_area="SYS.1",
            level="isw",
        )
        self.add_rule(
            name="SYS.1 - ATP Received Date Not Updated",
            check_fn=check_isw_atp_rcv,
            severity="High",
            process_area="SYS.1",
            level="isw",
        )
        self.add_rule(
            name="SYS.1 - Post-ATP Readiness Not Complete",
            check_fn=check_isw_post_atp_readiness,
            severity="High",
            process_area="SYS.1",
            level="isw",
        )
        self.add_rule(
            name="SYS.1 - Planning Freeze Readiness Not Complete",
            check_fn=check_isw_planning_freeze_readiness,
            severity="High",
            process_area="SYS.1",
            level="isw",
        )
        self.add_rule(
            name="SUP.10 - Post-Commitment Readiness Not Complete",
            check_fn=check_sup10_committed_readiness,
            severity="High",
            process_area="SUP.10",
            level="isw",
        )
        self.add_rule(
            name="SYS.2 - System Requirement Accepted Baseline Not Ready",
            check_fn=check_sys2_sys_req_acceptance,
            severity="High",
            process_area="SYS.2",
            level="isw",
        )
        self.add_rule(
            name="SWE.1 - Post-Committed I-FD & SW Baseline Not Ready",
            check_fn=check_swe1_post_isw_committed,
            severity="High",
            process_area="SWE.1",
            level="isw",
        )
        self.add_rule(
            name="SUP.10 - Implementation Freeze Readiness Not Complete",
            check_fn=check_sup10_impl_freeze_readiness,
            severity="High",
            process_area="SUP.10",
            level="isw",
        )
        self.add_rule(
            name="SUP.10 - I-FD SCM Reference Not Updated Before BC Planned Date",
            check_fn=check_fd_scm_ref_before_bc_planned,
            severity="High",
            process_area="SUP.10",
            level="wi",
        )
        self.add_rule(
            name="SUP.10 - PFAM Planned Date Readiness Not Complete",
            check_fn=check_sup10_pfam_planned_date_readiness,
            severity="High",
            process_area="SUP.10",
            level="isw",
        )
        self.add_rule(
            name="SUP.10 - IRM Not Qualified / I-SW Not Closed After PVAR Release",
            check_fn=check_sup10_irm_qualified_isw_closed,
            severity="High",
            process_area="SUP.10",
            level="isw",
        )
        self.add_rule(
            name="SYS.1 - Required RbD WI Types Missing",
            check_fn=check_rbd_sys1_wis_present,
            severity="High",
            process_area="SYS.1",
            level="isw",
        )
        self.add_rule(
            name="SYS.2 - Required RbD WI Types Missing",
            check_fn=check_rbd_sys2_wis_present,
            severity="High",
            process_area="SYS.2",
            level="isw",
        )
        self.add_rule(
            name="SYS.3 - Required RbD WI Types Missing",
            check_fn=check_rbd_sys3_wis_present,
            severity="High",
            process_area="SYS.3",
            level="isw",
        )
        self.add_rule(
            name="SYS.5 - Required RbD WI Types Missing",
            check_fn=check_rbd_sys5_wis_present,
            severity="High",
            process_area="SYS.5",
            level="isw",
        )

    def add_rule(
        self,
        name: str,
        check_fn,
        severity: str,
        process_area: str,
        level: str = 'wi',
    ):
        """
        Register a new rule.

        Parameters
        ----------
        name          : Unique display name, shown in the dashboard.
        check_fn      : callable(row) → None | {'violated': True, 'message': str, 'days_overdue': int}
        severity      : 'High', 'Medium', or 'Low'.
        process_area  : Process area label, e.g. 'SYS.1'.
        level         : 'wi'  — evaluated once per DataFrame row.
                        'isw' — evaluated once per unique ISW_id value.
        """
        self.rules.append({
            'name':         name,
            'check':        check_fn,
            'severity':     severity,
            'process_area': process_area,
            'level':        level,
        })

    # ------------------------------------------------------------------
    # Main execution
    # ------------------------------------------------------------------

    def check_all_rules(self, df: pd.DataFrame) -> list[dict]:
        """
        Run every registered rule against the DataFrame and return a flat
        list of violation dictionaries.

        For 'wi' rules  — the check function is called for every row.
        For 'isw' rules — the check function is called for the FIRST row
                          belonging to each ISW_id; subsequent rows for
                          the same ISW_id + rule are skipped.

        Returns
        -------
        List of violation dicts, each containing all fields needed by the
        dashboard template and the aging tracker.
        """
        violations = []
        # Tracks which (ISW_id, rule_name) pairs have already been evaluated
        seen_isw_rules: set[str] = set()

        for idx, row in df.iterrows():
            for rule in self.rules:
                level = rule.get('level', 'wi')

                if level == 'isw':
                    isw_id = str(row.get('ISW_id', '') or '')
                    if not isw_id or isw_id == 'nan':
                        continue  # no I-SW id — skip

                    dedup_key = f"{isw_id}|{rule['name']}"
                    if dedup_key in seen_isw_rules:
                        continue  # already evaluated this rule for this I-SW
                    seen_isw_rules.add(dedup_key)

                    result = rule['check'](row)
                    if result and result.get('violated'):
                        team = row.get('WI_Team')
                        violations.append({
                            'row_index':        idx,
                            'release_id':       str(row.get('release_id', '') or ''),
                            'ISW_id':           isw_id,
                            'ISW_Title':        str(row.get('ISW_Title', '') or ''),
                            # For ISW-level violations, WI_Id mirrors the ISW_id
                            # so the aging key (WI_Id|rule_name) stays unique
                            'WI_Id':            isw_id,
                            'WI_Planned_Date':  str(row.get('ISW_Submit_Date', '') or 'NA'),
                            'WI_LCS':           str(row.get('ISW_LC_State', '') or ''),
                            'WI_Efforts':       'NA',
                            'WI_Team':          team if isinstance(team, str) and team else 'Unknown',
                            'PVAR':             str(row.get('PVAR', '') or ''),
                            'WI_Assignee_Email':str(row.get('WI_Assignee_Email', '') or ''),
                            'WI_Assignee_Name': str(row.get('WI_Assignee_Name', '') or ''),
                            'WI_Submitter':     str(row.get('WI_Submitter', '') or ''),
                            'rule_name':        rule['name'],
                            'severity':         rule['severity'],
                            'process_area':     rule['process_area'],
                            'violation_message':result['message'],
                            'days_overdue':     result.get('days_overdue', 0),
                            'violation_level':  'isw',
                        })

                else:
                    # WI-level rule — evaluated for every row
                    result = rule['check'](row)
                    if result and result.get('violated'):
                        team = row.get('WI_Team')
                        _row_type = str(row.get('row_type', '') or '').strip()
                        violations.append({
                            'row_index':        idx,
                            'release_id':       str(row.get('release_id', '') or ''),
                            'ISW_id':           str(row.get('ISW_id', '') or ''),
                            'ISW_Title':        str(row.get('ISW_Title', '') or ''),
                            'WI_Id':            str(row.get('WI_Id', '') or ''),
                            'WI_Planned_Date':  str(row.get('WI_Planned_Date', 'NA') or 'NA'),
                            'WI_LCS':           str(row.get('WI_LCS', '') or ''),
                            'WI_Efforts':       str(row.get('WI_Efforts', '') or ''),
                            'WI_Team':          team if isinstance(team, str) and team else 'Unknown',
                            'PVAR':             str(row.get('PVAR', '') or ''),
                            'WI_Assignee_Email':str(row.get('WI_Assignee_Email', '') or ''),
                            'WI_Assignee_Name': str(row.get('WI_Assignee_Name', '') or ''),
                            'WI_Submitter':     str(row.get('WI_Submitter', '') or ''),
                            'rule_name':        rule['name'],
                            'severity':         rule['severity'],
                            'process_area':     rule['process_area'],
                            'violation_message':result['message'],
                            'days_overdue':     result.get('days_overdue', 0),
                            'violation_level':  'fd' if _row_type == 'fd' else 'wi',
                        })

        return violations
