# ASPICE_PULSE — Process Compliance Dashboard

A web-based dashboard for monitoring work item compliance with SYS 1 / SUP.10 process area requirements.

## Features

- 📊 Real-time monitoring of work items
- ⚠️ Automatic violation detection
- 🎨 Modern, responsive UI
- 📈 Compliance statistics and metrics
- 🔧 Extensible rule engine for adding new compliance rules
- 🔄 Auto-refresh capability

## Current Rules

### SYS 1 - Planned Date Deviation
- **Condition**: If current date > WI_Planned_Date AND WI_LCS ≠ "Closed"
- **Severity**: High
- **Message**: "Planned date of stakeholder workitem passed (X days overdue) and the workitem is not closed"

## Installation saikrishna

1. Create the required server directories:
```
C:\aspicepulse\input\     ← place I_FD_FDEC.xlsx and I_SW_FDEC.xlsx here
C:\aspicepulse\output\    ← violations_history.json is written here automatically
```

2. Install required packages:
```bash
pip install -r requirements.txt
```

## Usage

1. Start the Flask application:
```bash
python app.py
```

2. Open your browser and navigate to:
```
http://aspicepulse          (on this machine)
http://<server-ip-address>  (from any machine on the network)
```

## Dashboard Features

### Statistics Cards
- **Total Work Items**: Count of all work items
- **Closed Items**: Successfully completed work items
- **Open Items**: Work items still in progress
- **Violations**: Number of compliance violations detected
- **Compliance Rate**: Percentage of compliant work items

### Violations Table
- Shows all detected violations with detailed information
- Filter by severity (High, Medium, Low)
- Displays:
  - Process area
  - Severity level
  - Work item identifiers (Release ID, ISW ID, WI ID)
  - Planned date
  - Current status
  - Violation details with days overdue

### Interactive Features
- Click refresh button or wait for auto-refresh (every 5 minutes)
- Filter violations by severity
- Hover effects for better UX
- Responsive design for mobile devices

## Adding New Rules

The dashboard uses an extensible rule engine. To add new rules:

1. Open `app.py`
2. Add a new method to the `RuleEngine` class:

```python
def check_new_rule(self, row):
    """Your rule description"""
    # Your rule logic here
    if condition_violated:
        return {
            'violated': True,
            'message': "Your violation message",
            'additional_data': value
        }
    return None
```

3. Register the rule in `_register_default_rules()`:

```python
self.add_rule(
    name="Your Rule Name",
    check_function=self.check_new_rule,
    severity="High/Medium/Low",
    process_area="SYS X"
)
```

## API Endpoints

- `GET /` - Main dashboard page
- `GET /api/violations` - JSON data of all violations and statistics
- `GET /api/all-data` - JSON data of all work items

## File Structure

```
ASPICE_PULSE/
├── app.py                  # Flask application entry point
├── config.py               # Paths, column maps, constants
├── data_loader.py          # Excel reading and caching
├── aging.py                # Violation aging and history
├── analytics.py            # KPI / chart aggregation
├── rules/                  # Compliance rule engine
├── templates/
│   └── dashboard.html      # Dashboard UI template
├── requirements.txt        # Python dependencies
└── README.md               # This file

Server paths (outside the project):
    C:\aspicepulse\input\I_FD_FDEC.xlsx        ← input data
    C:\aspicepulse\input\I_SW_FDEC.xlsx        ← input data
    C:\aspicepulse\output\violations_history.json  ← persistent history
```

## Customization

- Modify colors and styling in the `<style>` section of `dashboard.html`
- Adjust auto-refresh interval in the JavaScript section (default: 5 minutes)
- Update the CSV file path in `app.py` if needed

## Future Enhancements

- Export violations to Excel/PDF
- Email notifications for new violations
- Historical trend analysis
- User authentication
- Multiple data source support
- Custom rule builder UI
