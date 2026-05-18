"""
data_loader.py
==============
Responsible for reading the two input Excel files, normalising column names,
parsing dates, and computing derived per-I-SW fields used by the rule engine.

Public API
----------
    parse_date(value)          -> datetime | None
    load_data_from_excel()     -> pd.DataFrame   (fresh read, no cache)
    load_data()                -> pd.DataFrame   (cached, auto-refreshes)
"""

import os
import re as _re
import pandas as pd
from datetime import datetime

from config import (
    EXCEL_FILES,
    FILE_COLUMN_MAPS,
    CACHE_DURATION_MINUTES,
    CURRENT_DATE,
)

# ---------------------------------------------------------------------------
# In-memory cache — module-level so it survives across Flask requests
# ---------------------------------------------------------------------------
_data_cache: pd.DataFrame | None = None
_cache_timestamp: datetime | None = None


# ---------------------------------------------------------------------------
# Date parsing
# ---------------------------------------------------------------------------

def parse_date(value) -> datetime | None:
    """
    Parse a date value coming from the Excel files into a Python datetime.

    The RequestOne export uses a verbose format like:
        "February 20, 2026 at 4:30:00 PM GMT+5:30"

    We strip the timezone suffix (pandas can't handle "GMT+5:30" directly)
    and try two formats:
        1. '%B %d, %Y at %I:%M:%S %p'  — the standard export format
        2. Generic pandas parser with dayfirst=True  — fallback for edge cases

    Returns None if the value is empty or cannot be parsed.
    """
    if pd.isna(value) or str(value).strip() == '':
        return None
    try:
        # Remove timezone part, e.g. " GMT+5:30" at the end
        date_str = str(value).split(' GMT')[0].strip()
        return pd.to_datetime(date_str, format='%B %d, %Y at %I:%M:%S %p')
    except Exception:
        try:
            return pd.to_datetime(str(value), dayfirst=True)
        except Exception:
            return None


# ---------------------------------------------------------------------------
# Core loader (no cache)
# ---------------------------------------------------------------------------

def load_data_from_excel() -> pd.DataFrame:
    """
    Read both input Excel files, rename columns to internal names, and compute
    several derived/pre-computed columns used by the rule engine.

    Steps
    -----
    1. Read each Excel file and rename columns using the per-file mapping.
    2. Keep only columns that have an internal name (ignore unknowns).
    3. Concatenate both files into one DataFrame.
    4. Normalise date columns → 'dd-mm-yyyy' strings (or 'NA').
    5. Normalise effort → 'Not updated' when blank.
    6. Extract the PVAR code from raw values like "PVAR : FDEC3_2612".
    7. Pre-compute ISW_earliest_spec_freeze per I-SW (earliest PFAM Spec Freeze).
    8. Pre-compute ISW_has_WIs — True if at least one WI row is linked to the I-SW.
    """
    # Union of all internal column names across both files
    all_internal_cols = list(dict.fromkeys(
        v for m in FILE_COLUMN_MAPS.values() for v in m.values()
    ))

    frames = []
    for excel_file in EXCEL_FILES:
        col_map = FILE_COLUMN_MAPS.get(os.path.basename(excel_file), {})
        print(f"Loading data from Excel: {excel_file}")
        raw = pd.read_excel(excel_file, engine='openpyxl')
        raw = raw.rename(columns=col_map)
        # Keep only internally-known columns that exist in this file
        raw = raw[[c for c in all_internal_cols if c in raw.columns]]
        # Tag each row with its source file type for per-type rule filtering
        raw['row_type'] = 'fd' if 'I_FD' in excel_file else 'sw'
        frames.append(raw)

    df = pd.concat(frames, ignore_index=True)

    # ------------------------------------------------------------------
    # Step 4 – parse date columns to 'dd-mm-yyyy' strings
    # ------------------------------------------------------------------
    for date_col in ('WI_Planned_Date', 'WI_Actual_Date', 'ISW_Submit_Date',
                      'PFAM_Spec_Freeze', 'PFAM_Planning_Freeze', 'PFAM_Impl_Freeze',
                      'ISW_Committed_Date', 'PFAM_Planned_Date', 'BCR_Impl_Freeze'):
        if date_col in df.columns:
            df[date_col] = df[date_col].apply(
                lambda v: parse_date(v).strftime('%d-%m-%Y') if parse_date(v) is not None else 'NA'
            )

    # ------------------------------------------------------------------
    # Step 5 – normalise effort
    # ------------------------------------------------------------------
    if 'WI_Efforts' in df.columns:
        df['WI_Efforts'] = df['WI_Efforts'].fillna('Not updated')

    # ------------------------------------------------------------------
    # Step 6 – extract PVAR code, e.g. "FDEC3_2612" from "PVAR : FDEC3_2612"
    # ------------------------------------------------------------------
    if 'PVAR' in df.columns:
        def _extract_pvar(val):
            s = str(val or '').strip()
            m = _re.search(r'PVAR\s*:\s*(.+)', s, _re.IGNORECASE)
            return m.group(1).strip() if m else (s if s and s.lower() != 'nan' else '')
        df['PVAR'] = df['PVAR'].apply(_extract_pvar)

    # ------------------------------------------------------------------
    # Step 7 – ISW_earliest_spec_freeze
    # For each I-SW find the earliest (minimum) PFAM Spec Freeze date
    # across all its mapped releases.  Stored as 'dd-mm-yyyy' string.
    # ------------------------------------------------------------------
    if 'ISW_id' in df.columns and 'PFAM_Spec_Freeze' in df.columns:
        def _to_dt(v):
            try:
                return pd.to_datetime(str(v), format='%d-%m-%Y')
            except Exception:
                return pd.NaT

        tmp = df[['ISW_id', 'PFAM_Spec_Freeze']].copy()
        tmp['_dt'] = tmp['PFAM_Spec_Freeze'].apply(_to_dt)
        earliest = (
            tmp.dropna(subset=['_dt'])
               .groupby('ISW_id')['_dt']
               .min()
               .dt.strftime('%d-%m-%Y')
        )
        df['ISW_earliest_spec_freeze'] = (
            df['ISW_id'].map(earliest).fillna('NA').infer_objects(copy=False)
        )
    else:
        df['ISW_earliest_spec_freeze'] = 'NA'

    # ------------------------------------------------------------------
    # Step 7b – ISW_earliest_planning_freeze
    # For each I-SW find the earliest (minimum) PFAM Planning Freeze date
    # across all its mapped releases.  Stored as 'dd-mm-yyyy' string.
    # ------------------------------------------------------------------
    if 'ISW_id' in df.columns and 'PFAM_Planning_Freeze' in df.columns:
        def _to_dt_pf(v):
            try:
                return pd.to_datetime(str(v), format='%d-%m-%Y')
            except Exception:
                return pd.NaT

        tmp_pf = df[['ISW_id', 'PFAM_Planning_Freeze']].copy()
        tmp_pf['_dt'] = tmp_pf['PFAM_Planning_Freeze'].apply(_to_dt_pf)
        earliest_pf = (
            tmp_pf.dropna(subset=['_dt'])
                  .groupby('ISW_id')['_dt']
                  .min()
                  .dt.strftime('%d-%m-%Y')
        )
        df['ISW_earliest_planning_freeze'] = (
            df['ISW_id'].map(earliest_pf).fillna('NA').infer_objects(copy=False)
        )
    else:
        df['ISW_earliest_planning_freeze'] = 'NA'

    # ------------------------------------------------------------------
    # Step 7c – ISW_earliest_impl_freeze
    # For each I-SW find the earliest (minimum) PFAM Implementation Freeze
    # date across all its mapped releases.  Stored as 'dd-mm-yyyy' string.
    # ------------------------------------------------------------------
    if 'ISW_id' in df.columns and 'PFAM_Impl_Freeze' in df.columns:
        def _to_dt_if(v):
            try:
                return pd.to_datetime(str(v), format='%d-%m-%Y')
            except Exception:
                return pd.NaT

        tmp_if = df[['ISW_id', 'PFAM_Impl_Freeze']].copy()
        tmp_if['_dt'] = tmp_if['PFAM_Impl_Freeze'].apply(_to_dt_if)
        earliest_if = (
            tmp_if.dropna(subset=['_dt'])
                  .groupby('ISW_id')['_dt']
                  .min()
                  .dt.strftime('%d-%m-%Y')
        )
        df['ISW_earliest_impl_freeze'] = (
            df['ISW_id'].map(earliest_if).fillna('NA').infer_objects(copy=False)
        )
    else:
        df['ISW_earliest_impl_freeze'] = 'NA'

    # ------------------------------------------------------------------
    # Step 8 – ISW_has_WIs
    # True if the I-SW has at least one WI row in the combined DataFrame.
    # Used by the "WIs Not Created" rule.
    # ------------------------------------------------------------------
    if 'ISW_id' in df.columns and 'WI_Id' in df.columns:
        wi_present = (
            df.dropna(subset=['ISW_id', 'WI_Id'])
              .groupby('ISW_id')
              .size()
              .gt(0)
        )
        df['ISW_has_WIs'] = (
            df['ISW_id'].map(wi_present).fillna(False).infer_objects(copy=False)
        )
    else:
        df['ISW_has_WIs'] = False

    # ------------------------------------------------------------------
    # Step 9 – ISW_has_evaluated_FD
    # For each PFAM release, True if at least one I-FD row (rows sourced
    # from I_FD_FDEC.xlsx have no ISW_id) has WI_LCS in Evaluated/Closed.
    # Mapped back to I-SW rows via their shared release_id.
    # Used by the "Deadline Readiness" rule.
    # ------------------------------------------------------------------
    if 'ISW_id' in df.columns and 'WI_LCS' in df.columns and 'release_id' in df.columns:
        # FD rows come from I_FD_FDEC.xlsx — they have no ISW_id
        fd_mask = df['ISW_id'].isna() | (
            df['ISW_id'].astype(str).str.strip().isin(['', 'nan', 'NaN'])
        )
        fd_rows = df[fd_mask]
        evaluated_releases = set(
            fd_rows[fd_rows['WI_LCS'].isin(['Evaluated', 'Closed'])]['release_id']
            .dropna().astype(str)
        )
        df['ISW_has_evaluated_FD'] = (
            df['release_id'].astype(str).isin(evaluated_releases)
        )
    else:
        df['ISW_has_evaluated_FD'] = False

    # ------------------------------------------------------------------
    # Step 10 – SUP.10 pre-computed flags (per-release, FD rows only)
    #
    # FD rows are identified by having no ISW_id (they come from
    # I_FD_FDEC.xlsx).  All three flags are mapped back to I-SW rows
    # via matching release_id (PFAM id).
    #
    #   ISW_has_committed_FD   — at least one I-FD for this release is
    #                            in Committed / Implemented / Closed state.
    #   ISW_has_planned_BCR    — at least one BC-Release for this release
    #                            has BCR_LC_State == 'Planned'.
    #   ISW_BCR_mapped_to_pvar — at least one I-FD for this release has a
    #                            valid BC-Release id (BCR_id non-empty),
    #                            confirming the BC-R → PFAM/PVAR mapping.
    # ------------------------------------------------------------------
    if 'ISW_id' in df.columns and 'WI_LCS' in df.columns and 'release_id' in df.columns:
        fd_mask2 = df['ISW_id'].isna() | (
            df['ISW_id'].astype(str).str.strip().isin(['', 'nan', 'NaN'])
        )
        fd_rows2 = df[fd_mask2]

        _committed_fd_states = {'Committed', 'Implemented', 'Closed'}
        committed_fd_releases = set(
            fd_rows2[fd_rows2['WI_LCS'].isin(_committed_fd_states)]['release_id']
            .dropna().astype(str)
        )
        df['ISW_has_committed_FD'] = df['release_id'].astype(str).isin(committed_fd_releases)

        if 'BCR_LC_State' in df.columns:
            planned_bcr_releases = set(
                fd_rows2[fd_rows2['BCR_LC_State'].astype(str).str.strip() == 'Planned']['release_id']
                .dropna().astype(str)
            )
        else:
            planned_bcr_releases = set()
        df['ISW_has_planned_BCR'] = df['release_id'].astype(str).isin(planned_bcr_releases)

        if 'BCR_id' in df.columns:
            mapped_bcr_releases = set(
                fd_rows2[fd_rows2['BCR_id'].notna() &
                         (fd_rows2['BCR_id'].astype(str).str.strip() != '')]['release_id']
                .dropna().astype(str)
            )
        else:
            mapped_bcr_releases = set()
        df['ISW_BCR_mapped_to_pvar'] = df['release_id'].astype(str).isin(mapped_bcr_releases)
    else:
        df['ISW_has_committed_FD']   = False
        df['ISW_has_planned_BCR']    = False
        df['ISW_BCR_mapped_to_pvar'] = False

    # ------------------------------------------------------------------
    # Step 11 – ISW_all_bcs_developed_closed  (SUP.10 impl-freeze rule)
    # For each PFAM release, True if ALL BC-Release rows have
    # BCR_LC_State in {Developed, Closed}.
    # ------------------------------------------------------------------
    if 'ISW_id' in df.columns and 'BCR_LC_State' in df.columns and 'release_id' in df.columns:
        fd_mask_s11 = df['ISW_id'].isna() | (
            df['ISW_id'].astype(str).str.strip().isin(['', 'nan', 'NaN'])
        )
        fd_rows_s11 = df[fd_mask_s11]
        _bc_devd = {'Developed', 'Closed'}
        _all_bcs_ok: dict = {}
        for rel_id, grp in fd_rows_s11.groupby('release_id'):
            bc_states = grp['BCR_LC_State'].dropna().astype(str).str.strip()
            if len(bc_states) > 0:
                _all_bcs_ok[str(rel_id)] = all(s in _bc_devd for s in bc_states)
        df['ISW_all_bcs_developed_closed'] = (
            df['release_id'].astype(str).map(_all_bcs_ok).fillna(False)
        )
    else:
        df['ISW_all_bcs_developed_closed'] = False

    # ------------------------------------------------------------------
    # Step 12 – ISW_all_ifds_implemented_closed  (SUP.10 impl-freeze rule)
    # For each PFAM release, True if ALL I-FD rows have
    # WI_LCS in {Implemented, Closed}.
    # ------------------------------------------------------------------
    if 'ISW_id' in df.columns and 'WI_LCS' in df.columns and 'release_id' in df.columns:
        fd_mask_s12 = df['ISW_id'].isna() | (
            df['ISW_id'].astype(str).str.strip().isin(['', 'nan', 'NaN'])
        )
        fd_rows_s12 = df[fd_mask_s12]
        _ifd_impl = {'Implemented', 'Closed'}
        _all_ifds_ok: dict = {}
        for rel_id, grp in fd_rows_s12.groupby('release_id'):
            ifd_states = grp['WI_LCS'].dropna().astype(str).str.strip()
            if len(ifd_states) > 0:
                _all_ifds_ok[str(rel_id)] = all(s in _ifd_impl for s in ifd_states)
        df['ISW_all_ifds_implemented_closed'] = (
            df['release_id'].astype(str).map(_all_ifds_ok).fillna(False)
        )
    else:
        df['ISW_all_ifds_implemented_closed'] = False

    # ------------------------------------------------------------------
    # Step 13 – PFAM Planned Date aggregates per I-SW (for SUP.10 rules)
    # ISW_earliest_pfam_planned_date — earliest PFAM planned date across PVARs
    # ISW_latest_pfam_planned_date   — latest PFAM planned date across PVARs
    # ISW_pvar_count                 — number of unique PVARs this I-SW maps to
    # ------------------------------------------------------------------
    if 'ISW_id' in df.columns and 'PFAM_Planned_Date' in df.columns:
        def _to_dt_pp(v):
            try:
                return pd.to_datetime(str(v), format='%d-%m-%Y')
            except Exception:
                return pd.NaT

        sw_mask = df['row_type'] == 'sw'
        tmp_pp = df[sw_mask][['ISW_id', 'PFAM_Planned_Date', 'PVAR']].copy()
        tmp_pp['_dt'] = tmp_pp['PFAM_Planned_Date'].apply(_to_dt_pp)
        valid_pp = tmp_pp.dropna(subset=['_dt', 'ISW_id'])

        earliest_pp = (
            valid_pp.groupby('ISW_id')['_dt'].min().dt.strftime('%d-%m-%Y')
        )
        latest_pp = (
            valid_pp.groupby('ISW_id')['_dt'].max().dt.strftime('%d-%m-%Y')
        )
        pvar_count = (
            valid_pp.groupby('ISW_id')['PVAR'].nunique()
        )
        df['ISW_earliest_pfam_planned_date'] = (
            df['ISW_id'].map(earliest_pp).fillna('NA').infer_objects(copy=False)
        )
        df['ISW_latest_pfam_planned_date'] = (
            df['ISW_id'].map(latest_pp).fillna('NA').infer_objects(copy=False)
        )
        df['ISW_pvar_count'] = (
            df['ISW_id'].map(pvar_count).fillna(0).astype(int)
        )
    else:
        df['ISW_earliest_pfam_planned_date'] = 'NA'
        df['ISW_latest_pfam_planned_date']   = 'NA'
        df['ISW_pvar_count']                 = 0

    # ------------------------------------------------------------------
    # Step 14 – Per-release readiness flags for SUP.10 PFAM-planned-date rule
    #
    # ISW_all_fds_strictly_closed  — ALL I-FD rows for the release have
    #                                  WI_LCS == 'Closed'
    # ISW_rrm_implemented          — ALL non-Canceled FD rows for the release
    #                                  have BCR_LC_State == 'Implemented'
    # ------------------------------------------------------------------
    if 'ISW_id' in df.columns and 'WI_LCS' in df.columns and 'release_id' in df.columns:
        fd_mask_s14 = df['row_type'] == 'fd'
        fd_s14 = df[fd_mask_s14]

        _strictly_closed: dict = {}
        _rrm_impl: dict = {}
        for rel_id, grp in fd_s14.groupby('release_id'):
            lcs = grp['WI_LCS'].dropna().astype(str).str.strip()
            if len(lcs) > 0:
                _strictly_closed[str(rel_id)] = all(s == 'Closed' for s in lcs)
            if 'BCR_LC_State' in grp.columns:
                bcr = grp['BCR_LC_State'].dropna().astype(str).str.strip()
                non_cancel = [s for s in bcr if s.lower() != 'canceled']
                if non_cancel:
                    _rrm_impl[str(rel_id)] = all(s == 'Implemented' for s in non_cancel)

        df['ISW_all_fds_strictly_closed'] = (
            df['release_id'].astype(str).map(_strictly_closed).fillna(False)
        )
        df['ISW_rrm_implemented'] = (
            df['release_id'].astype(str).map(_rrm_impl).fillna(False)
        )
    else:
        df['ISW_all_fds_strictly_closed'] = False
        df['ISW_rrm_implemented']          = False

    # ------------------------------------------------------------------
    # Step 15 – ISW_rbd_types
    # For each I-SW, collect the set of RbD WI type tags present across
    # all its WI rows.  Tag is extracted from WI_Title like:
    #   "[RbD_StkhReq]_FDEC.Eng..." → 'RbD_StkhReq'
    #   "[RbD_SysArch_Review][ComDia]_..." → 'RbD_SysArch_Review'
    # The result is a frozenset stored per row using the row's ISW_id.
    # ------------------------------------------------------------------
    if 'ISW_id' in df.columns and 'WI_Title' in df.columns:
        rbd_per_isw: dict = {}
        # Only look at SW WI rows (have a WI_Id and come from I_SW_FDEC.xlsx)
        wi_rows = df[
            (df['row_type'] == 'sw') &
            df['WI_Id'].notna() &
            (df['WI_Id'].astype(str).str.strip().isin(['', 'nan']) == False)
        ]
        for isw_id, grp in wi_rows.groupby('ISW_id'):
            types: set = set()
            for title in grp['WI_Title'].dropna():
                for m in _re.findall(r'\[RbD_([A-Za-z_]+)\]', str(title)):
                    types.add('RbD_' + m)
            rbd_per_isw[str(isw_id)] = frozenset(types)
        df['ISW_rbd_types'] = df['ISW_id'].apply(
            lambda x: rbd_per_isw.get(str(x), frozenset())
        )
    else:
        df['ISW_rbd_types'] = [frozenset()] * len(df)

    # Placeholder column kept for backward compatibility with old rule helpers
    df['workitem_record'] = None

    print(f"Successfully loaded {len(df)} work items from Excel")
    return df


# ---------------------------------------------------------------------------
# Cached loader (use this everywhere outside of tests)
# ---------------------------------------------------------------------------

def load_data() -> pd.DataFrame:
    """
    Return the combined DataFrame, using an in-memory cache to avoid
    re-reading Excel on every HTTP request.

    The cache is invalidated after CACHE_DURATION_MINUTES minutes, or when
    the /api/refresh endpoint is called (which sets _data_cache = None).
    """
    global _data_cache, _cache_timestamp

    if _data_cache is not None and _cache_timestamp is not None:
        age_minutes = (datetime.now() - _cache_timestamp).total_seconds() / 60
        if age_minutes < CACHE_DURATION_MINUTES:
            print(f"Using cached data (age: {age_minutes:.1f} minutes)")
            return _data_cache

    try:
        df = load_data_from_excel()
        _data_cache = df
        _cache_timestamp = datetime.now()
        return df
    except Exception as e:
        import traceback
        print(f"Error loading data: {e}")
        traceback.print_exc()
        return pd.DataFrame()


def invalidate_cache():
    """Force the next load_data() call to re-read from Excel."""
    global _data_cache, _cache_timestamp
    _data_cache = None
    _cache_timestamp = None
