"""
config.py
=========
Central configuration file for the ASPICE_PULSE Compliance Dashboard.

All constants, file paths, column mappings, and team lists live here.
If the input Excel files change their column names, update the maps below.
"""

from datetime import datetime

# ---------------------------------------------------------------------------
# Input Excel files
# ---------------------------------------------------------------------------
# Both files are read on every refresh and combined into a single DataFrame.
# Files are read from the shared input folder on the server.
EXCEL_FILES = [
    r'C:\aspicepulse\input\I_FD_FDEC.xlsx',
    r'C:\aspicepulse\input\I_SW_FDEC.xlsx',
]

# ---------------------------------------------------------------------------
# Storage files
# ---------------------------------------------------------------------------
# JSON file that persists the first-seen date of every violation across runs.
# This powers the aging clock — deleting this file resets all ages to today.
# Written to the shared output folder on the server.
VIOLATIONS_HISTORY_FILE = r'C:\aspicepulse\output\violations_history.json'

# ---------------------------------------------------------------------------
# Cache settings
# ---------------------------------------------------------------------------
# How long (in minutes) already-loaded data is reused before re-reading Excel.
CACHE_DURATION_MINUTES = 5

# ---------------------------------------------------------------------------
# Reference date used for age / overdue calculations
# ---------------------------------------------------------------------------
CURRENT_DATE = datetime.now()

# ---------------------------------------------------------------------------
# Column mapping — I_SW_FDEC.xlsx
# ---------------------------------------------------------------------------
# This file contains a 3-level hierarchy:  PFAM → I-SW → WI
# Left side  = exact column header in the Excel file
# Right side = internal name used everywhere in the application
COLUMN_MAP_SW = {
    # PFAM (Product Feature Allocation Module) — release-level information
    'PFAM id':             'release_id',
    'PFAM Title':          'PVAR',          # e.g. "PVAR : FDEC3_2612"
    'PFAM Spec Freeze':    'PFAM_Spec_Freeze',
    'PFAM Planning Freeze':'PFAM_Planning_Freeze',
    'PFAM Impl. Freeze':   'PFAM_Impl_Freeze',
    'PFAM Planned Date':   'PFAM_Planned_Date',
    'PFAM LC state':       'PFAM_LC_State',

    # I-SW (I-Software) — stakeholder workitem
    'I-SW id':             'ISW_id',
    'I-SW Title':          'ISW_Title',
    'I-SW Domain':         'WI_Team',       # team ownership, e.g. FDEC.Eng
    'I-SW Submitter':      'WI_Submitter',
    'I-SW Submit Date':    'ISW_Submit_Date',
    'I-SW Allocation':     'ISW_Allocation', # System / SW / FD allocation
    'I-SW External Tags':  'ISW_External_Tags',  # XML blob containing DCR/RA/ATP fields
    'I-SW Tags':           'ISW_Tags',            # XML blob with DOORS stakeholder links
    'I-SW LC state':       'ISW_LC_State',
    'I-SW Committed Date': 'ISW_Committed_Date',

    # IRM (Impact & Risk Management) — impact analysis tracking
    'IRM Impact Analysis Status': 'IRM_Impact_Analysis_Status',
    'IRM LC state':               'IRM_LC_State',
    'IRM Qualification Status':   'IRM_Qualification_Status',

    # WI (Work Item) — individual task under the I-SW
    'WI id':               'WI_Id',
    'WI Title':            'WI_Title',
    'WI Planned Date':     'WI_Planned_Date',
    'WI Actual Date':      'WI_Actual_Date',
    'WI LC State':         'WI_LCS',
    'WI Estimated Effort': 'WI_Efforts',
    'WI Estimation Comment': 'WI_Estimation_Comment',
    'WI Assignee e-mail':  'WI_Assignee_Email',
    'WI Assignee Name':    'WI_Assignee_Name',
}

# ---------------------------------------------------------------------------
# Column mapping — I_FD_FDEC.xlsx
# ---------------------------------------------------------------------------
# This file contains a 3-level hierarchy:  PFAM → BC-release → FD work item
COLUMN_MAP_FD = {
    # PFAM (top-level release)
    'hasMappedReleases.hasMappedRelease.hasMappedParents.hasMappedParentRelease.id':    'release_id',
    'hasMappedReleases.hasMappedRelease.hasMappedParents.hasMappedParentRelease.Title': 'PVAR',

    # FD work item fields (id / Title / state / effort map to WI internals)
    'id':                                             'WI_Id',
    'Title':                                          'ISW_Title',
    'LifeCycleState':                                 'WI_LCS',
    'EstimatedEffort':                                'WI_Efforts',

    # BC-release fields
    'hasMappedReleases.hasMappedRelease.id':                               'BCR_id',
    'hasMappedReleases.hasMappedRelease.hasMappedParents.LifeCycleState':  'BCR_LC_State',
    'hasMappedReleases.hasMappedRelease.hasMappedParents.hasMappedParentRelease.LifeCycleState': 'PFAM_LC_State',

    # BC-release dates
    'hasMappedReleases.hasMappedRelease.PlannedDate':        'WI_Planned_Date',
    'hasMappedReleases.hasMappedRelease.ActualDate':         'WI_Actual_Date',
    'hasMappedReleases.hasMappedRelease.ImplementationFreeze': 'BCR_Impl_Freeze',

    # PFAM dates from FD file
    'hasMappedReleases.hasMappedRelease.hasMappedParents.hasMappedParentRelease.PlannedDate': 'PFAM_Planned_Date',

    # RRM (Release Requirements Mapping) lifecycle state
    # This is the lifecycle state of the parent mapping (BC-Release → PFAM)
    # hasMappedParents.LifeCycleState tracks the RRM traceability status
    # Reuse BCR_LC_State key already mapped above — RRM_LC_State is the
    # hasMappedParents (one level up from BCR) lifecycle state:
    # 'hasMappedReleases.hasMappedRelease.hasMappedParents.LifeCycleState' → 'RRM_LC_State'
    # already mapped above as BCR_LC_State — rename to RRM_LC_State:

    # SCM references on BC-release background
    'hasMappedReleases.hasMappedRelease.hasBackground.SCMReferences': 'FD_SCM_References',

    # Assignee
    'Assignee.email':    'WI_Assignee_Email',
    'Assignee.fullname': 'WI_Assignee_Name',
}

# Lookup table: basename → column map
# Keyed by filename only (no path) so lookups work regardless of input folder.
# Add new input files here if the source data ever changes.
FILE_COLUMN_MAPS = {
    'I_SW_FDEC.xlsx': COLUMN_MAP_SW,
    'I_FD_FDEC.xlsx': COLUMN_MAP_FD,
}

# ---------------------------------------------------------------------------
# Known FDEC teams used for heatmap / KPI ordering
# ---------------------------------------------------------------------------
# Teams listed here appear in a fixed order in tables and charts.
# Any team found in the data but not listed here is appended alphabetically.
TEAMS = ['FDEC.Eng', 'FDEC.Veh', 'FDEC.Base', 'FDEC.Base.Cty', 'FDEC.OBD', 'FDEC.Int']
