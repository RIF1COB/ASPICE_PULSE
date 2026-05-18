"""
app.py
======
Flask application entry point — contains ONLY route definitions.

All business logic lives in dedicated modules:
    config.py       — constants, column maps, team lists
    data_loader.py  — Excel reading, date parsing, cache management
    rules/          — compliance rule engine and individual rule checks
    aging.py        — violation aging tracker and history persistence
    analytics.py    — chart / KPI aggregation helpers

Starting the server
-------------------
    python app.py          (development)
    flask run              (flask CLI)
"""

import io as _io
import zipfile
from datetime import datetime

from flask import Flask, jsonify, render_template, request, send_file

from aging import enrich_with_aging, load_violations_history
from analytics import (
    build_heatmap,
    build_kpi,
    build_pareto,
    build_trend,
    get_statistics,
)
from config import CURRENT_DATE, EXCEL_FILES, TEAMS
from data_loader import invalidate_cache, load_data
from file_watcher import get_data_version, start_watcher
from rules import RuleEngine

# ---------------------------------------------------------------------------
# Flask application object
# ---------------------------------------------------------------------------
app = Flask(__name__)

# Start the input-folder file watcher (no-op if already running).
start_watcher()


# ---------------------------------------------------------------------------
# Helper: run the full pipeline and return (df, violations, stats)
# ---------------------------------------------------------------------------

def _run_pipeline(pvar_filter: str = ''):
    """
    Load data, apply optional PVAR filter, run all rules, enrich with aging,
    and compute statistics.  Used by several routes to avoid code duplication.
    """
    df = load_data()
    if pvar_filter and 'PVAR' in df.columns:
        df = df[df['PVAR'].astype(str) == pvar_filter]

    violations = RuleEngine().check_all_rules(df)
    violations = enrich_with_aging(violations, is_partial=bool(pvar_filter))
    stats      = get_statistics(df, violations)
    return df, violations, stats


# ---------------------------------------------------------------------------
# Page routes
# ---------------------------------------------------------------------------

@app.route('/')
def dashboard():
    """
    Main dashboard page.

    Collects all unique PVAR values from the dataset so the template can
    render the in-section PVAR filter drop-downs.
    """
    df = load_data()

    all_pvars = sorted({
        str(v or '').strip()
        for v in (df['PVAR'] if 'PVAR' in df.columns else [])
        if str(v or '').strip()
    })

    violations = RuleEngine().check_all_rules(df)
    violations = enrich_with_aging(violations)
    stats      = get_statistics(df, violations)

    return render_template(
        'dashboard.html',
        violations=violations,
        stats=stats,
        teams=TEAMS,
        all_pvars=all_pvars,
        current_date=CURRENT_DATE.strftime('%d-%m-%Y'),
    )


# ---------------------------------------------------------------------------
# API routes — data endpoints consumed by the dashboard JS
# ---------------------------------------------------------------------------

@app.route('/api/violations')
def api_violations():
    """Return all active violations with statistics."""
    _, violations, stats = _run_pipeline()
    return jsonify({'violations': violations, 'statistics': stats})


@app.route('/api/all-data')
def api_all_data():
    """Return the full combined DataFrame as a list of records (for debugging)."""
    df = load_data()
    return jsonify(df.to_dict('records'))


@app.route('/api/data-version')
def api_data_version():
    """
    Return the current data version number.

    The dashboard polls this endpoint every 10 seconds and reloads the
    page only when the version has changed — i.e. when a new Excel file
    has been dropped into C:\\aspicepulse\\input\\.
    """
    return jsonify({'version': get_data_version()})


@app.route('/api/refresh')
def api_refresh():
    """
    Force a cache invalidation and re-read the Excel files.
    Use this after uploading a new version of the input files.
    """
    invalidate_cache()
    _, violations, stats = _run_pipeline()
    return jsonify({
        'status':     'success',
        'message':    f'Data refreshed from {", ".join(EXCEL_FILES)}',
        'violations': violations,
        'statistics': stats,
    })


@app.route('/api/resolved-violations')
def api_resolved_violations():
    """
    Return violations that have been resolved (present in history with a
    resolved_date), sorted newest-resolution-first.
    """
    history  = load_violations_history()
    resolved = []

    for val in history.values():
        if not isinstance(val, dict):
            continue
        resolved_date = val.get('resolved_date')
        if not resolved_date:
            continue
        first_seen = val.get('first_seen', '')
        try:
            days_open = (
                datetime.strptime(resolved_date, '%Y-%m-%d')
                - datetime.strptime(first_seen, '%Y-%m-%d')
            ).days
        except Exception:
            days_open = 0

        resolved.append({
            'WI_Id':             val.get('WI_Id', ''),
            'ISW_id':            val.get('ISW_id', ''),
            'release_id':        val.get('release_id', ''),
            'PVAR':              val.get('PVAR', ''),
            'WI_Team':           val.get('WI_Team', 'Unknown'),
            'rule_name':         val.get('rule_name', ''),
            'severity':          val.get('severity', ''),
            'process_area':      val.get('process_area', ''),
            'violation_message': val.get('violation_message', ''),
            'violation_level':   val.get('violation_level', 'wi'),
            'first_seen':        first_seen,
            'resolved_date':     resolved_date,
            'days_open':         days_open,
        })

    resolved.sort(key=lambda x: x['resolved_date'], reverse=True)
    return jsonify({'resolved_violations': resolved, 'total': len(resolved)})


@app.route('/api/charts-data')
def api_charts_data():
    """
    Return aggregated chart data for the heatmap, trend, and Pareto charts.

    Optional query param:
        pvar — filter all results to a single PVAR code
    """
    pvar = request.args.get('pvar', '').strip()
    df, violations, _ = _run_pipeline(pvar_filter=pvar)
    history = load_violations_history()

    return jsonify({
        'heatmap': build_heatmap(violations),
        'trend':   build_trend(history),
        'pareto':  build_pareto(violations),
    })


@app.route('/api/kpi-data')
def api_kpi_data():
    """
    Return per-team KPI data for the managerial overview table.

    Optional query param:
        pvar — filter all results to a single PVAR code
    """
    pvar = request.args.get('pvar', '').strip()
    df, violations, _ = _run_pipeline(pvar_filter=pvar)
    history = load_violations_history()
    return jsonify(build_kpi(df, violations, history))


@app.route('/api/drill-down')
def api_drill_down():
    """
    Return violations for a specific team, optionally narrowed to one
    process area.  Results are sorted: Overdue first, then by age_days desc.

    Query params:
        team         — required; e.g. 'FDEC.Eng'
        process_area — optional; filter to a single process area
        pvar         — optional; global PVAR filter
    """
    team = request.args.get('team', '').strip()
    pa   = request.args.get('process_area', '').strip()
    pvar = request.args.get('pvar', '').strip()

    df, violations, _ = _run_pipeline(pvar_filter=pvar)

    team_violations = [v for v in violations if str(v.get('WI_Team') or '') == team]
    process_areas   = sorted({v['process_area'] for v in team_violations})

    if pa:
        team_violations = [v for v in team_violations if v['process_area'] == pa]

    # Sort: worst aging first
    bucket_order = {'Overdue': 0, 'Aging': 1, 'Follow-up': 2, 'Fresh': 3}
    team_violations.sort(key=lambda v: (
        bucket_order.get(v.get('age_bucket', 'Fresh'), 9),
        -(v.get('age_days') or 0),
    ))

    return jsonify({
        'team':          team,
        'process_area':  pa,
        'process_areas': process_areas,
        'violations':    team_violations,
        'total':         len(team_violations),
    })


@app.route('/api/export-powerbi')
def api_export_powerbi():
    """
    Export all data tables as a ZIP archive of CSV files ready for Power BI.

    ZIP contents:
        violations.csv    — all active violations
        resolved.csv      — all resolved violations from history
        kpi.csv           — per-team KPI summary
        heatmap.csv       — team x process_area violation matrix
        trend.csv         — new vs resolved violations by month
        aging_summary.csv — violation count by aging bucket
    """
    # Import here to avoid circular dependency:
    # export_for_powerbi.py imports load_data_from_excel and other helpers.
    from export_for_powerbi import (
        build_aging_df,
        build_heatmap_df,
        build_kpi_df,
        build_resolved_df,
        build_trend_df,
        build_violations_df,
    )

    df         = load_data()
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

    buf = _io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        for fname, df_out in exports.items():
            zf.writestr(fname, df_out.to_csv(index=False))
    buf.seek(0)

    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    return send_file(
        buf,
        mimetype='application/zip',
        as_attachment=True,
        download_name=f'ASPICE_PowerBI_{ts}.zip',
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    import os as _os
    # Verify that the required server directories and input files exist.
    for _f in EXCEL_FILES:
        if not _os.path.isfile(_f):
            print(f"WARNING: Input file not found: {_f}")
            print(f"         Place the file in C:\\aspicepulse\\input\\ before using the dashboard.")
    _os.makedirs(r'C:\aspicepulse\output', exist_ok=True)

    # Use the 'stat' reloader instead of the default 'watchdog' reloader.
    # On Windows, watchdog can fire false-positive reload events for Python
    # stdlib files (e.g. datetime.py), which briefly takes the server offline
    # and causes in-flight browser requests to fail.
    app.run(debug=True, host='0.0.0.0', port=80,
            use_reloader=True, reloader_type='stat')
