import os
from rq1 import BaseUrl, Client
from rich import print  # pretty print
from rq1.models import Workitem, Issue, IssueProperty
import certs
import getpass
import numpy as np
import pandas as pd
import rq1_library
import sqlite3
import utils
from rq1_library.apis.RequestOneAPI import RequestOneAPI
from rq1_library.apis.core import IssueAPIDefinition, ProjectAPIDefinition, ReleaseAPIDefinition, WorkitemAPIDefinition, \
    SpecificRequests, ReleaseAPIDefinition
from datetime import datetime
 
RQ1_USER = 'NNJ1KOR'
RQ1_PASSWORD = os.getenv('RQ1_Password')
rq1_library.set_credential(RQ1_USER, RQ1_PASSWORD)
RQ1_TOOLNAME = 'EstimationSheet'
RQ1_TOOLVERSION = '6.1.0'
 
client = Client(
    base_url=BaseUrl.ACCEPTANCE,
    username=RQ1_USER,
    password=RQ1_PASSWORD,
    toolname=RQ1_TOOLNAME,
    toolversion=RQ1_TOOLVERSION,
)
 
 
release_id = 'RQONE04316022'
columns = [
    'release_id',
    'ISW_id',
    'WI_Id',
    'WI_Planned_Date',
    'WI_Start_Date',
    'WI_Actual_Date',
    'WI_LCS',
    'WI_Efforts'
]
 
# A list to store all the row data
data_rows = []
 
issue_sw_list = RequestOneAPI.new_release_api().get_issues(release_id)
isw_id_list = [isw.id for isw in issue_sw_list]
 
for isw_id in isw_id_list:
    wi_details = IssueAPIDefinition.get_workitems(isw_id)
    for wi in wi_details:
        # --- Optimization: Fetch the work item record only ONCE ---
        workitem_record = client.get_record_by_rq1_number(Workitem, wi.id)
 
        # Check if the record was found before trying to access its properties
        if workitem_record:
            # Create a dictionary for the new row
            new_row = {
                'release_id': release_id,
                'ISW_id': isw_id,
                'WI_Id': workitem_record.id,
                'WI_Planned_Date': datetime.fromisoformat(str(workitem_record.planneddate)).strftime("%d-%m-%Y") if workitem_record.planneddate else 'NA',
                'WI_Start_Date': datetime.fromisoformat(str(workitem_record.startdate)).strftime("%d-%m-%Y") if workitem_record.startdate else 'NA',
                'WI_Actual_Date': datetime.fromisoformat(str(workitem_record.actualdate)).strftime("%d-%m-%Y") if workitem_record.actualdate else 'NA',
                'WI_LCS': workitem_record.lifecyclestate,
                'WI_Efforts': workitem_record.estimatedeffort if workitem_record.estimatedeffort else 'Not updated'
            }
 
            data_rows.append(new_row)
 
 
df = pd.DataFrame(data_rows, columns=columns)
df.head(5)