# Adding New Rules to the Dashboard

## Overview
The dashboard now fetches data directly from RequestOne API instead of CSV files. Each row in the dataframe includes a `workitem_record` object containing the full Workitem data.

## Accessing Additional Fields

When writing rules, you have access to:

### Standard Fields (always available)
```python
row['release_id']       # Release ID
row['ISW_id']           # Issue/Stakeholder Workitem ID
row['WI_Id']            # Workitem ID
row['WI_Planned_Date']  # Planned date (formatted as DD-MM-YYYY)
row['WI_Start_Date']    # Start date (formatted as DD-MM-YYYY)
row['WI_Actual_Date']   # Actual completion date (formatted as DD-MM-YYYY)
row['WI_LCS']           # Lifecycle state (e.g., "Closed", "Started")
row['WI_Efforts']       # Estimated effort hours
```

### Extended Fields (via workitem_record)
```python
row['workitem_record'].id                  # Workitem RQ1 number
row['workitem_record'].lifecyclestate      # Current lifecycle state
row['workitem_record'].planneddate         # Planned date (datetime object)
row['workitem_record'].startdate           # Start date (datetime object)
row['workitem_record'].actualdate          # Actual date (datetime object)
row['workitem_record'].estimatedeffort     # Estimated effort
row['workitem_record'].description         # Workitem description
row['workitem_record'].owner               # Workitem owner
row['workitem_record'].priority            # Priority level
row['workitem_record'].category            # Category/type
row['workitem_record'].assignee            # Current assignee
row['workitem_record'].createdby           # Who created it
row['workitem_record'].createddate         # Creation date
row['workitem_record'].modifiedby          # Last modifier
row['workitem_record'].modifieddate        # Last modification date
# ... and many more fields from the Workitem model
```

## Adding a New Rule

### Step 1: Define the Rule Method

Add a new method to the `RuleEngine` class in `app.py`:

```python
def check_your_new_rule(self, row):
    """Description of what this rule checks
    
    Example: Check if high priority items are delayed
    """
    try:
        # Access the full workitem record
        workitem = row['workitem_record']
        
        # Your rule logic here
        if workitem.priority == 'High' and row['WI_LCS'] != 'Closed':
            planned_date = pd.to_datetime(row['WI_Planned_Date'], format='%d-%m-%Y')
            if CURRENT_DATE > planned_date:
                days_overdue = (CURRENT_DATE - planned_date).days
                return {
                    'violated': True,
                    'message': f"High priority workitem is {days_overdue} days overdue",
                    'days_overdue': days_overdue
                }
    except Exception as e:
        print(f"Error checking your rule: {e}")
    
    return None
```

### Step 2: Register the Rule

Add the rule to `_register_default_rules()` method:

```python
def _register_default_rules(self):
    """Register default rules"""
    # ... existing rules ...
    
    self.add_rule(
        name="SYS 1 - Your Rule Name",
        check_function=self.check_your_new_rule,
        severity="High",  # Options: "High", "Medium", "Low"
        process_area="SYS 1"  # or "SYS 2", "SYS 3", etc.
    )
```

### Step 3: Restart the Server

The dashboard will automatically pick up the new rule.

## Example Rules

### Example 1: Check Owner Assignment
```python
def check_owner_assignment(self, row):
    """Check if closed items have an owner assigned"""
    try:
        if row['WI_LCS'] == 'Closed':
            workitem = row['workitem_record']
            if not workitem.owner or workitem.owner == '':
                return {
                    'violated': True,
                    'message': "Closed workitem has no owner assigned",
                    'days_overdue': 0
                }
    except Exception as e:
        print(f"Error checking owner: {e}")
    return None
```

### Example 2: Check Start Date vs Planned Date
```python
def check_late_start(self, row):
    """Check if workitem started after planned date"""
    try:
        if row['WI_Start_Date'] == 'NA' or row['WI_Planned_Date'] == 'NA':
            return None
        
        start_date = pd.to_datetime(row['WI_Start_Date'], format='%d-%m-%Y')
        planned_date = pd.to_datetime(row['WI_Planned_Date'], format='%d-%m-%Y')
        
        if start_date > planned_date:
            days_late = (start_date - planned_date).days
            return {
                'violated': True,
                'message': f"Workitem started {days_late} days after planned date",
                'days_overdue': days_late
            }
    except Exception as e:
        print(f"Error checking late start: {e}")
    return None
```

### Example 3: Check Description Length
```python
def check_description_quality(self, row):
    """Check if workitem has adequate description"""
    try:
        workitem = row['workitem_record']
        description = workitem.description or ''
        
        if len(description.strip()) < 20:
            return {
                'violated': True,
                'message': f"Workitem description is too short ({len(description)} chars, minimum 20)",
                'days_overdue': 0
            }
    except Exception as e:
        print(f"Error checking description: {e}")
    return None
```

## Adding New Columns to Fetch

If you need additional data that's not currently fetched, edit the `load_data()` function in `app.py`:

```python
new_row = {
    'release_id': RELEASE_ID,
    'ISW_id': isw_id,
    'WI_Id': workitem_record.id,
    # ... existing fields ...
    'WI_Priority': workitem_record.priority,  # Add new field
    'WI_Owner': workitem_record.owner,        # Add another field
    'workitem_record': workitem_record
}
```

Don't forget to add the new column name to the `columns` list!

## Performance Considerations

- Data is cached for 5 minutes by default (configurable via `CACHE_DURATION_MINUTES`)
- Click the refresh button to force reload from RequestOne API
- For large releases, initial load may take time

## Configuration

Edit these variables in `app.py`:

```python
RQ1_USER = 'YOUR_USERNAME'
RQ1_PASSWORD = os.getenv('RQ1_Password')  # Set via environment variable
RELEASE_ID = 'RQONE04316022'               # Change to your release
CACHE_DURATION_MINUTES = 5                 # Cache duration
```
