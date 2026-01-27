import datetime
import math
import re

import pandas as pd
import Config
from ast import literal_eval
from pathlib import Path
import os
import numpy as np

import UserDetails
from Queries import Analytics, AnalyticsReport, GeneratePDFData
from Utils import  Postgres
import xlsxwriter
import Config
from datetime import datetime


class PerformanceReportGenerator:

    __slots__ = 'logger'

    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('PerformanceReportGenerator')

    def get_dataframe_tables(self, db_obj_, query_):
        """
        Used to get the dataframe dataset table

        :param db_obj_: Used for connecting to the database
        :param query_: Used for getting the query information.
        :return:
        """

        # PREPARE THE QUERY HERE

        # CREATE THE DATASET FOR THE QUERY
        return pd.read_sql(query_, db_obj_.conn)

    def create_excel_obj(self, save_dir_):
        """

        :param save_dir_: Directory location to save the file.
        :param run_id_: the run_id of the file to be created.
        :return: Excel Object from pandas lib.
        """

        file_full_path = str(save_dir_) + os.sep + "DB_Performance_Analytics_Report.xlsx"

        return pd.ExcelWriter(file_full_path)

    def add_size(size):
        # Handle NaN, empty strings, or None values
        if pd.isna(size) or size == '' or size is None:
            return '0.0 MB'  # Return '0.0 MB' if data is missing or invalid

        # Convert string to float if possible
        try:
            size = float(size)
        except ValueError:
            return ''  # Return empty string if conversion fails

        # Apply the size formatting logic
        if size < 1.0 or size < 1024.0:
            return f"{size:.1f} MB"
        elif size < 1024.0 * 1024.0:
            size_in_gb = size / 1024.0
            return f"{size_in_gb:.1f} GB"
        else:
            size_in_tb = size / (1024.0 * 1024.0)
            return f"{size_in_tb:.1f} TB"

    def create_table(self, db_obj_, excel_writer_obj_, sheet_name_, table_ref_):
        try :
            log_data = {"sheet_name": sheet_name_, "table_references": table_ref_}

            # GET THE TABLE CONFIGURATION USING TABLE REFERENCE
            table_configs_ = literal_eval(Config.ConfigCls().get_token(sheet_name_, table_ref_))
            self.logger.debug("RETRIEVING DATAFRAME ", extra={"data": log_data})
            self.logger.info("RETRIEVING DATAFRAME ", extra={"data": ''})
            try:
                query = ''
                if sheet_name_ == 'Summary' and table_ref_ == 'T1':
                    query = AnalyticsReport.db_summary_excel
                    dataset = self.get_dataframe_tables(db_obj_=db_obj_, query_=query)
                else:
                    if sheet_name_ == 'Summary' and table_ref_ == 'T2':
                        query = AnalyticsReport.customer_data_summary_excel
                    if sheet_name_ == 'Summary' and table_ref_ == 'T3':
                        query = AnalyticsReport.db_script_summary
                if sheet_name_ == 'Table Size<<size>>':
                    query = AnalyticsReport.table_size
                if sheet_name_ == 'Partition Stats<<size>>':
                    query = AnalyticsReport.partition_stats
                if sheet_name_ == 'DB Size Summary':
                    query = AnalyticsReport.db_size_summary
                if sheet_name_ == 'Table Metadata':
                    query = AnalyticsReport.tables_metadata
                if sheet_name_ == 'Schema by Size':
                    query = AnalyticsReport.schema_by_size
                if sheet_name_ == 'Partitions':
                    query = AnalyticsReport.partitions
                if sheet_name_ == 'DB Settings':
                    query = AnalyticsReport.db_settings
                if sheet_name_ == 'DB Features installed':
                    query = AnalyticsReport.db_features_installed
                if sheet_name_ == 'DB Features used':
                    query = AnalyticsReport.db_features_used
                if sheet_name_ == 'Top SQLs <<range>>':
                    query = AnalyticsReport.top_sqls
                if sheet_name_ == 'AWR <<range>>':
                    query = AnalyticsReport.awr

                dataset = self.get_dataframe_tables(db_obj_=db_obj_, query_=query)
                dataset = dataset.fillna(0)
                db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
                db_obj.db_connect()
                db_obj.cursor.execute(AnalyticsReport.get_range_count_size)
                range_count_size = db_obj.cursor.fetchall()

                db_obj_size = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
                db_obj_size.db_connect()
                db_obj_size.cursor.execute(AnalyticsReport.min_size)
                min_size = db_obj_size.cursor.fetchall()
                size = str(list(min_size[0])[0])
                count = str(list(range_count_size[0])[1])
                range = str(list(range_count_size[0])[2])
                range = range.replace(':', '-')
                if ',' in range:
                    range = range.split(',')[0]
                if sheet_name_ == 'Table Size<<size>>':
                    sheet_name_ = f"Table Size (> {size} GB)"
                if sheet_name_ == 'Partition Stats<<size>>':
                    sheet_name_ = f"Partition Stats (> {size} GB)"
                if sheet_name_ == 'Top SQLs <<range>>':
                    sheet_name_ = f"Top SQLs ({range} Duration)"
                if sheet_name_ == 'AWR <<range>>':
                    sheet_name_ = f"AWR ({range} Duration)"

                if sheet_name_ == 'Summary' and table_ref_ == 'T1':
                    dataset.columns = ['Tab', 'Description']

                    dataset["Tab"] = dataset["Tab"].str.replace("<<size>>", f"( > {size} GB)")
                    dataset["Tab"] = dataset["Tab"].str.replace("<<count>>", count)
                    dataset["Tab"] = dataset["Tab"].str.replace("<<range>>", f"({range} Duration)")

                    dataset["Description"] = dataset["Description"].str.replace("<<size>>", size + ' ' + 'GB')
                    dataset["Description"] = dataset["Description"].str.replace("<<count>>", count)
                    dataset["Description"] = dataset["Description"].str.replace("<<range>>", f"({range} Duration)")
                if sheet_name_ == f"Table Size (> {size} GB)":
                    dataset.columns = ['DB Name', 'Schema Name', 'Table Name', 'Table Size', 'Primary Keys',
                                       'Partitions (#)',
                                       'Partitioning Type', 'Partition Key Columns', 'Sub Partitions (#)',
                                       'Subpartitioning Type', 'Sub Partition Key Columns', 'Table Description']
                if sheet_name_ == f"Partition Stats (> {size} GB)":
                    dataset.columns = ['DB Hostname', 'DB Name', 'Table Partition Type', 'Schema Count', 'Table Count',
                                       'Table Partitions Count', 'Table Sub Partitions Count', 'Table Sub Partitions Type',
                                       'Partition Key Columns', 'Sub Partition Key Columns', 'Size']
                if sheet_name_ == 'DB Size Summary':
                    dataset.columns = ['DB Hostname', 'DB Name', 'Total Space', 'Used Space',
                                       'Tables Size Greater Then Size', 'Tables Size Lesser Then Size',
                                       'Index Size Greater Then Size', 'Index Size Lesser Then Size',
                                       'Remaining segments(Temp, undo, cluster, IOT etc)']
                    dataset.rename(columns=
                                   {
                                       'Tables Size Greater Then Size': f'Size > {size + " GB"} (tables+table partitions+table subpartitions+Lobs)'},
                                   inplace=True)
                    dataset.rename(columns={
                        'Tables Size Lesser Then Size': f'Size < {size + " GB"} (tables+table partitions+table subpartitions+Lobs)'},
                        inplace=True)
                    dataset.rename(columns={
                        'Index Size Greater Then Size': f'Size > {size + " GB"} (indexes+index partitions+index subpartitions)'},
                        inplace=True)
                    dataset.rename(columns={
                        'Index Size Lesser Then Size': f'Size < {size + " GB"} (indexes+index partitions+index subpartitions)'},
                        inplace=True)
                if sheet_name_ == 'Table Metadata':
                    dataset.columns = ['DB Hostname', 'DB Name', 'Schema Name', 'Table Name', 'Blocks',
                                       'Average Row Length',
                                       'Number of Rows', 'Last Analyzed at', 'Size', 'Actual Data',
                                       'Wasted Space']
                    dataset['Last Analyzed at'] = dataset['Last Analyzed at'].astype(pd.StringDtype())
                    dataset['Last Analyzed at'] = dataset['Last Analyzed at'].apply(
                        lambda x: x if x == '0' or pd.isna(x) else pd.to_datetime(x).strftime('%d-%b-%Y')
                    )
                if sheet_name_ == 'Schema by Size':
                    dataset.columns = ['DB Hostname', 'DB Name', 'Schema Name', 'Size']
                if sheet_name_ == 'Partitions':
                    dataset.columns = ['DB Hostname', 'DB Name', 'Schema Name', 'Table Name', 'Partition Type',
                                       'Partition Count', 'Subpartition Type', 'Subpartition Count', 'Primary Key',
                                       'Partition Key Columns', 'Subpartition Key Columns']
                if sheet_name_ == 'DB Settings':
                    dataset.columns = ['DB Hostname', 'DB Name', 'DB Instance ID', 'DB Setting', 'Value']
                    dataset['Value'] = dataset['Value'].astype(pd.StringDtype())
                    if not dataset["DB Instance ID"].empty:
                        dataset['DB Instance ID'] = dataset['DB Instance ID'].astype(int)
                    if not dataset['Value'].empty:
                        dataset['Value'] = dataset['Value'].astype(str)
                if sheet_name_ == 'DB Features installed':
                    dataset.columns = ['DB Hostname', 'DB Name', 'DB Instance ID', 'Feature Name', 'Installed']
                    if not dataset["DB Instance ID"].empty:
                        dataset['DB Instance ID'] = dataset['DB Instance ID'].astype(int)
                if sheet_name_ == 'DB Features used':
                    dataset.columns = ['DB Hostname', 'DB Name', 'Feature Name', 'Detected Usages', 'Currently Used',
                                       'First Usage Date', 'Last Usage Date', 'Description']
                    dataset['First Usage Date'] = dataset['First Usage Date'].astype(pd.StringDtype())
                    dataset['Last Usage Date'] = dataset['Last Usage Date'].astype(pd.StringDtype())
                    dataset['First Usage Date'] = dataset['First Usage Date'].apply(
                        lambda x: x if x == '0' or pd.isna(x) else pd.to_datetime(x).strftime('%d-%b-%Y')
                    )

                    # Implement the date formatting for 'Last Usage Date'
                    dataset['Last Usage Date'] = dataset['Last Usage Date'].apply(
                        lambda x: x if x == '0' or pd.isna(x) else pd.to_datetime(x).strftime('%d-%b-%Y')
                    )
                if sheet_name_ == f"Top SQLs ({range} Duration)":
                    dataset.columns = ['DB Hostname', 'DB Name', 'DB Instance ID', 'DB SQL ID', 'Times Executed',
                                       'DB Buffers',
                                       'DB Elapsed Time Per Execution', 'DB CPU Time Per Execution',
                                       'DB Module <> Action', 'SQL Text']
                    if not dataset["DB Instance ID"].empty:
                        dataset['DB Instance ID'] = dataset['DB Instance ID'].astype(int)
                if sheet_name_ == f"AWR ({range} Duration)":
                    dataset.columns = ['DB Hostname', 'DB Name', 'DB Instance ID', 'Snaps ID', 'Day', 'Begin Time', 'End Time',
                                       'Host CPU Percentage', 'Read IO MB', 'Write IO MB', 'Read IOPS', 'Write IOPS',
                                       'Read Write IOPS']
                    desired_format = '%d-%b-%Y %I:%M:%S %p'

                    # Apply the formatting to the columns
                    dataset['Begin Time'] = dataset['Begin Time'].dt.strftime(desired_format)
                    dataset['End Time'] = dataset['End Time'].dt.strftime(desired_format)
                    if not dataset["DB Instance ID"].empty:
                        dataset['DB Instance ID'] = dataset['DB Instance ID'].astype(int)

                self.logger.debug("COMPLETED RETRIEVING DATAFRAME ", extra={"data": log_data})
                self.logger.info("COMPLETED RETRIEVING DATAFRAME ", extra={"data": ''})

                db_obj_host_name = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
                db_obj_host_name.db_connect()
                db_obj_host_name.cursor.execute(AnalyticsReport.get_db_host_name)
                db_host_name = db_obj_host_name.cursor.fetchall()
                hostname_mapping = dict(db_host_name)

                if 'DB Hostname' in dataset.columns:
                    dataset['DB Hostname'] = dataset['DB Name'].map(hostname_mapping)
                if sheet_name_ == 'Database Details':
                    dataset.to_excel(
                        excel_writer_obj_,
                        sheet_name=sheet_name_,
                        startrow=table_configs_['ROW_POS'],
                        startcol=table_configs_['COL_POS'],
                        index=False
                    )

                else:
                    if table_ref_ not in ('T2', 'T3'):
                        dataset.to_excel(
                            excel_writer_obj_,
                            sheet_name=sheet_name_,
                            startrow=table_configs_['ROW_POS'],
                            startcol=table_configs_['COL_POS'],
                            index=False,
                        )

                self.logger.info("COMPLETED WRITING TO EXCEL ", extra={"data": ''})
                self.logger.debug("COMPLETED WRITING TO EXCEL ", extra={"data": log_data})

                # Get the xlsxwriter workbook and worksheet objects.
                workbook = excel_writer_obj_.book
                worksheet = excel_writer_obj_.sheets[sheet_name_]
                if sheet_name_ == 'Table Metadata':
                    worksheet.freeze_panes(3, table_configs_['COL_POS'] + 3)
                if sheet_name_ == f"Table Size (> {size} GB)":
                    worksheet.freeze_panes(4, table_configs_['COL_POS'] + 3)
                if sheet_name_ == f"Partition Stats (> {size} GB)" :
                    worksheet.freeze_panes(4, table_configs_['COL_POS'] + 2)
                if sheet_name_ == 'DB Size Summary':
                    worksheet.freeze_panes(3, table_configs_['COL_POS'] + 2)
                if sheet_name_ == 'Schema by Size':
                    worksheet.freeze_panes(3, table_configs_['COL_POS'])
                if sheet_name_ == 'Partitions':
                    worksheet.freeze_panes(3, table_configs_['COL_POS'] + 4)
                if sheet_name_ == 'DB Settings':
                    worksheet.freeze_panes(3, table_configs_['COL_POS'] + 2)
                if sheet_name_ == 'DB Features installed':
                    worksheet.freeze_panes(3, table_configs_['COL_POS'] + 2)
                if sheet_name_ == 'DB Features used':
                    worksheet.freeze_panes(3, table_configs_['COL_POS'] + 2)
                if sheet_name_ == f"Top SQLs ({range} Duration)" or sheet_name_ == f"AWR ({range} Duration)":
                    worksheet.freeze_panes(4, table_configs_['COL_POS'] + 2)
                worksheet.hide_gridlines(2)

                self.logger.debug("RETRIEVING HEADER FORMATS ", extra={"data": log_data})

                # APPLY THE HEADER OF TABLE FORMATS HERE
                header_format = workbook.add_format(table_configs_['header_format'])
                header_format.set_align('right')
                header_format_left = workbook.add_format(table_configs_['header_format'])
                header_format_left.set_align('left')
                header_format_vertical = workbook.add_format(
                    {'bold': True, 'text_wrap': True, 'valign': 'bottom', 'fg_color': '#252D76', 'border': 1,
                     'rotation': 90, 'font_size': 11, 'font_color': '#FFFFFF'})
                text_headers = table_configs_['text_headers']

                self.logger.debug("APPLYING HEADER FORMATS ", extra={"data": log_data})
                summary_header_format = workbook.add_format({
                    'bold': True,
                    'text_wrap': True,
                    'valign': 'top',  # Vertically align text to the top
                    'align': 'left',  # Horizontally align text to the left
                    'fg_color': '#252D76',  # Background color (Dark blue)
                    'border': 1,  # Border for the cell
                    'font_size': 11,
                    'font_color': '#FFFFFF'  # Font color (White)
                })

                summary_value_format = workbook.add_format({
                    'text_wrap': True,
                    'valign': 'top',  # Vertically align text to the top
                    'align': 'left',  # Horizontally align text to the left
                    'border': 1,  # Border for the cell
                    'font_size': 11,
                    'font_color': '#000000'  # Font color (Black)
                })

                # Headers and values for the 'Summary' sheet and 'T2'/'T3' tables
                if sheet_name_ == 'Summary' and table_ref_ == 'T2':
                    headers_t2 = ["Report Created", "Customer", "Customer SPOC"]
                    formatted_date = datetime.now().strftime("%d-%b-%Y")

                    db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
                    db_obj.db_connect()
                    db_obj.cursor.execute(AnalyticsReport.summary_client_name)
                    exe_client_name = db_obj.cursor.fetchall()
                    if exe_client_name:
                        client_name = exe_client_name[0][0]
                    else:
                        client_name = ''

                    db_obj_ = Postgres.PostgresCls()
                    db_obj_.db_connect()

                    db_obj.cursor.execute(AnalyticsReport.summary_db_spoc_name)
                    exe_spoc_name = db_obj.cursor.fetchall()

                    if exe_spoc_name:
                        spoc_name = exe_spoc_name[0][0]
                    else:
                        spoc_name = ''
                    values_t2 = [formatted_date, client_name, spoc_name]
                    for row_num, (header, value) in enumerate(zip(headers_t2, values_t2)):
                        worksheet.write(row_num + table_configs_['ROW_POS'], table_configs_['COL_POS'], header,
                                        summary_header_format)
                        worksheet.write(row_num + table_configs_['ROW_POS'], table_configs_['COL_POS'] + 1, value,
                                        summary_value_format)

                if sheet_name_ == 'Summary' and table_ref_ == 'T3':
                    headers_t3 = ["Database Name", "Database Server IP","Database Server Name", "Time Zone", "Script Run Date", "Script Run Mode",
                                  "DB Environment"]
                    db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
                    db_obj.db_connect()
                    db_obj.cursor.execute(AnalyticsReport.summary_details_db_name)
                    exe_db_name = db_obj.cursor.fetchall()
                    if exe_db_name:
                        db_name = ", ".join([item[0] for item in exe_db_name])
                    else:
                        db_name = ''
                    db_obj.cursor.execute(AnalyticsReport.summary_details_ip)
                    exe_ip_address = db_obj.cursor.fetchall()
                    if exe_ip_address:
                        ip_address = ", ".join([item[0] for item in exe_ip_address])
                    else:
                        ip_address = ''

                    db_obj.cursor.execute(AnalyticsReport.get_script_run_date_dbf)
                    exe_server_names = db_obj.cursor.fetchall()
                    if exe_server_names:
                        server_names = ", ".join([item[0] for item in exe_server_names])
                    else:
                        server_names = ''

                    db_obj.cursor.execute(AnalyticsReport.summary_time_zone)
                    exe_time_zone = db_obj.cursor.fetchall()
                    if exe_time_zone:
                        time_zone = exe_time_zone[0][0]
                    else:
                        time_zone = ''

                    db_obj.cursor.execute(AnalyticsReport.summary_script_run_date)
                    exe_run_time = db_obj.cursor.fetchall()
                    exe_run_time = [value for value in exe_run_time[0] if value is not None]
                    if exe_run_time:
                        run_time = max(exe_run_time)
                    else:
                        run_time = ''

                    db_obj.cursor.execute(AnalyticsReport.summary_run_mode)
                    exe_run_mode = db_obj.cursor.fetchall()
                    if exe_run_mode:
                        run_mode = exe_run_mode[0][0]
                    else:
                        run_mode = ''
                    if run_mode == 'Uploaded':
                        run_mode = 'Offline'
                    else:
                        run_mode = 'DMAP'

                    db_obj.cursor.execute(AnalyticsReport.all_db_envs)
                    all_db_envs_ = db_obj.cursor.fetchall()
                    if all_db_envs_:
                        all_db_envs = ", ".join([item[0] for item in all_db_envs_])
                    else:
                        all_db_envs = ''
                    values_t3 = [db_name, ip_address,server_names, time_zone,
                                 run_time, run_mode,all_db_envs]
                    for row_num, (header, value) in enumerate(zip(headers_t3, values_t3)):
                        worksheet.write(row_num + table_configs_['ROW_POS'], table_configs_['COL_POS'], header,
                                        summary_header_format)
                        worksheet.write(row_num + table_configs_['ROW_POS'], table_configs_['COL_POS'] + 1, value,
                                        summary_value_format)

                # headers_T2 = ["Report Created", "Customer", "Customer SPOC"]
                # headers_T3 = ["Database Name", "Database Server IP", "Time Zone", "Script Run Date", "Script Run Mode"]
                #
                # values_T2 = [formatted_date, client_name, spoc_name]
                # values_T3 = [db_name, ip_address, time_zone,
                #              run_time, run_mode]
                #
                # # Apply the header and value formats only for 'Summary' and 'T2'/'T3'
                # if sheet_name_ == 'Summary' and table_ref_ == 'T2':
                #     for row_num, (header, value) in enumerate(zip(headers_T2, values_T2)):
                #         worksheet.write(row_num + table_configs_['ROW_POS'], table_configs_['COL_POS'], header,
                #                         summary_header_format)
                #         worksheet.write(row_num + table_configs_['ROW_POS'], table_configs_['COL_POS'] + 1, value,
                #                         summary_value_format)
                # if sheet_name_ == 'Summary' and table_ref_ == 'T3':
                #     for row_num, (header, value) in enumerate(zip(headers_T3, values_T3)):
                #         worksheet.write(row_num + table_configs_['ROW_POS'], table_configs_['COL_POS'], header,
                #                         summary_header_format)
                #         worksheet.write(row_num + table_configs_['ROW_POS'], table_configs_['COL_POS'] + 1, value,
                #                         summary_value_format)
                # ADD THE HEADER FORMATS HERE
                if table_ref_ not in ('T2', 'T3'):
                    for col_num, value in enumerate(dataset.columns.values):
                        if value in text_headers:

                            worksheet.write(table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value,
                                            header_format_left)
                        else:
                            if sheet_name_ == 'Database Details' and col_num in (25, 26, 27, 28, 29, 30, 31, 32, 33):
                                worksheet.write(table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value,
                                                header_format_vertical)
                            else:
                                worksheet.write(table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value,
                                                header_format)

                # ADD THE CONTENT FORMATS HERE
                cell_format = workbook.add_format()
                cell_format.set_align('right')
                cell_format.set_align('top')

                cell_format2 = workbook.add_format({'text_wrap': True})
                cell_format2.set_align('left')
                cell_format2.set_align('top')
                f = {'bold': True, 'fg_color': '#D9D9D9'}

                cell_formate_table_size = workbook.add_format({'text_wrap': True})
                cell_formate_table_size.set_align('left')
                cell_formate_table_size.set_align('top')
                cell_formate_table_size = workbook.add_format({'text_wrap': False, 'align': 'left', 'valign': 'top'})

                grand_total_f1 = workbook.add_format(f)
                grand_total_f1.set_align('right')
                grand_total_f1.set_align('top')

                grand_total_f2 = workbook.add_format(f)
                grand_total_f2.set_align('left')
                grand_total_f2.set_align('top')
                # FORMAT THE CELL CONTENTS HERE
                if sheet_name_ == f"Table Size (> {size} GB)":
                    dataset[''] = '.'
                    worksheet.set_column(0, 1, 14)
                    worksheet.set_column(2, 2, 25)
                    worksheet.set_column(3, 3, 10)
                    worksheet.set_column(4, 4, 21)
                    worksheet.set_column(5, 5, 12)
                    worksheet.set_column(6, 6, 16)
                    worksheet.set_column(7, 7, 12)
                    worksheet.set_column(8, 8, 16)
                    worksheet.set_column(9, 9, 20)
                    worksheet.set_column(10, 10, 16)
                    worksheet.set_column(11, 11, 52)  # Width for Table Description column

                    # # Define a format for white text in column M
                    white_text_format = workbook.add_format({
                        'font_color': 'white',
                        'bg_color': 'white',
                        'border': 0})
                    column_m_index = 12

                    # Remove borders from column M
                    no_border_format = workbook.add_format({'border': 0})
                    worksheet.set_column(column_m_index, column_m_index, None, no_border_format)

                    # Set row height to 15
                    for row_index, row_values in dataset.iterrows():
                        worksheet.set_row(table_configs_['ROW_POS'] + 1 + row_index, 15)  # Fixed row height

                        # Write each cell with truncation applied to Table Description
                        for col_index, value in enumerate(list(row_values)):
                            if col_index == 12:  # Column M is index 12 (0-based indexing)
                                worksheet.write(
                                    table_configs_['ROW_POS'] + 1 + row_index,
                                    table_configs_['COL_POS'] + col_index,
                                    value,
                                    white_text_format  # Apply white text format
                                )

                            else:
                                worksheet.write(
                                    table_configs_['ROW_POS'] + 1 + row_index,
                                    table_configs_['COL_POS'] + col_index,
                                    value,
                                    cell_formate_table_size  # Apply general format
                                )

                if table_ref_ not in ('T2', 'T3') and sheet_name_ != f"Table Size (> {size} GB)":
                    for row_index, row_values in dataset.iterrows():
                        for col_index, value in enumerate(list(row_values)):
                            if isinstance(value, (int, float)) and not isinstance(value, bool):
                                format_ = cell_format
                                worksheet.write(
                                    table_configs_['ROW_POS'] + 1 + row_index,
                                    table_configs_['COL_POS'] + col_index,
                                    value,
                                    format_
                                )
                            else:
                                worksheet.write(
                                    table_configs_['ROW_POS'] + 1 + row_index,
                                    table_configs_['COL_POS'] + col_index,
                                    value,
                                    cell_format2
                                )

                percentage_format = workbook.add_format({'align': 'left'})
                percentage_format.set_num_format('00000000000000')
                if sheet_name_ == 'Summary':
                    worksheet.set_column(0, 0, 30)
                    worksheet.set_column(1, 1, 100)
                if sheet_name_ == f"Table Size (> {size} GB)":
                    worksheet.set_column(0, 1, 14)
                    worksheet.set_column(2, 2, 25)
                    worksheet.set_column(3, 3, 10)
                    worksheet.set_column(4, 4, 21)
                    worksheet.set_column(5, 5, 12)
                    worksheet.set_column(6, 6, 16)
                    worksheet.set_column(7, 7, 12)
                    worksheet.set_column(8, 8, 16)
                    worksheet.set_column(9, 9, 20)
                    worksheet.set_column(10, 10, 16)
                    worksheet.set_column(11, 11, 52)
                if sheet_name_ == f"Partition Stats (> {size} GB)":
                    worksheet.set_column(0, 0, 14)
                    worksheet.set_column(1, 1, 9)
                    worksheet.set_column(2, 2, 17.5)
                    worksheet.set_column(3, 3, 12.5)
                    worksheet.set_column(4, 4, 10.5)
                    worksheet.set_column(5, 5, 19.5)
                    worksheet.set_column(6, 7, 23)
                    worksheet.set_column(8, 8, 19)
                    worksheet.set_column(9, 9, 23)
                    worksheet.set_column(10, 10, 8)
                if sheet_name_ == 'DB Size Summary':
                    worksheet.set_column(0, 0, 13)
                    worksheet.set_column(1, 1, 8)
                    worksheet.set_column(2, 3, 10)
                    worksheet.set_column(4, 5, 35.5)
                    worksheet.set_column(6, 7, 28)
                    worksheet.set_column(8, 8, 30)
                if sheet_name_ == 'Table Metadata':
                    worksheet.set_column(0, 0, 13)
                    worksheet.set_column(1, 1, 8)
                    worksheet.set_column(2, 2, 19)
                    worksheet.set_column(3, 3, 35.5)
                    worksheet.set_column(4, 4, 6.5)
                    worksheet.set_column(5, 5, 11)
                    worksheet.set_column(6, 6, 9.5)
                    worksheet.set_column(7, 7, 11)
                    worksheet.set_column(8, 10, 8.5)
                if sheet_name_ == 'Schema by Size':
                    worksheet.set_column(0, 0, 13)
                    worksheet.set_column(1, 1, 8)
                    worksheet.set_column(2, 2, 23)
                    worksheet.set_column(3, 3, 7)
                if sheet_name_ == 'Partitions':
                    worksheet.set_column(0, 0, 13)
                    worksheet.set_column(1, 1, 8)
                    worksheet.set_column(2, 2, 15)
                    worksheet.set_column(3, 3, 30)
                    worksheet.set_column(4, 5, 13.5)
                    worksheet.set_column(6, 7, 11)
                    worksheet.set_column(8, 8, 15.5)
                    worksheet.set_column(9, 9, 25)
                    worksheet.set_column(10, 10, 16.5)
                if sheet_name_ == 'DB Settings':
                    worksheet.set_column(0, 0, 13)
                    worksheet.set_column(1, 1, 8)
                    worksheet.set_column(2, 2, 13)
                    worksheet.set_column(3, 3, 30)
                    worksheet.set_column(4, 4, 19)
                if sheet_name_ == 'DB Features installed':
                    worksheet.set_column(0, 0, 13)
                    worksheet.set_column(1, 1, 8)
                    worksheet.set_column(2, 2, 13)
                    worksheet.set_column(3, 3, 28)
                    worksheet.set_column(4, 4, 9)
                if sheet_name_ == 'DB Features used':
                    worksheet.set_column(0, 0, 13)
                    worksheet.set_column(1, 1, 8.5)
                    worksheet.set_column(2, 2, 40)
                    worksheet.set_column(3, 6, 15)
                    worksheet.set_column(7, 7, 36)
                if sheet_name_ == f"Top SQLs ({range} Duration)":
                    worksheet.set_column(0, 0, 13)
                    worksheet.set_column(1, 1, 8)
                    worksheet.set_column(2, 2, 11)
                    worksheet.set_column(3, 3, 16)
                    worksheet.set_column(4, 4, 8)
                    worksheet.set_column(5, 5, 9.5)
                    worksheet.set_column(6, 6, 18)
                    worksheet.set_column(7, 7, 15)
                    worksheet.set_column(8, 8, 21)
                    worksheet.set_column(9, 9, 200)
                if sheet_name_ == f"AWR ({range} Duration)":
                    worksheet.set_column(0, 0, 13)
                    worksheet.set_column(1, 1, 8)
                    worksheet.set_column(2, 4, 11)
                    worksheet.set_column(5, 6, 22)
                    worksheet.set_column(7, 8, 10)
                    worksheet.set_column(9, 9, 11)
                    worksheet.set_column(10, 10, 9)
                    worksheet.set_column(11, 11, 10)
                    worksheet.set_column(12, 12, 14.5)

                self.logger.debug("APPLIED HEADER FORMATS ", extra={"data": log_data})
                self.logger.info("APPLIED HEADER FORMATS ", extra={"data": ''})

                self.logger.debug("APPLYING BORDER FORMATS ", extra={"data": log_data})

                # ADD THE BORDER FORMATS HERE
                if table_configs_['border'] and sheet_name_ != f"Table Size (> {size} GB)":
                    border_fmt = workbook.add_format({'bottom': 1, 'top': 1, 'left': 1, 'right': 1})

                    log_data['border_format'] = border_fmt

                    worksheet.conditional_format(
                        xlsxwriter.utility.xl_range(
                            table_configs_['ROW_POS'],
                            table_configs_['COL_POS'],
                            table_configs_['ROW_POS'] + len(dataset),
                            table_configs_['COL_POS'] + len(dataset.columns) - 1
                        ),
                        {'type': 'no_errors', 'format': border_fmt}
                    )
                if sheet_name_ == f"Table Size (> {size} GB)":
                    # Create the border format
                    if table_configs_['border']:
                        border_fmt = workbook.add_format({'bottom': 1, 'top': 1, 'left': 1, 'right': 1})
                        no_border_fmt = workbook.add_format(
                            {'bottom': 0, 'top': 0, 'left': 0, 'right': 0})  # No border format

                        log_data['border_format'] = border_fmt

                        # Apply the border format for all except the last column
                        worksheet.conditional_format(
                            xlsxwriter.utility.xl_range(
                                table_configs_['ROW_POS'],
                                table_configs_['COL_POS'],
                                table_configs_['ROW_POS'] + len(dataset),
                                table_configs_['COL_POS'] + len(dataset.columns) - 2  # Exclude the last column
                            ),
                            {'type': 'no_errors', 'format': border_fmt}
                        )

                        # Apply no border format for the last column
                        worksheet.conditional_format(
                            xlsxwriter.utility.xl_range(
                                table_configs_['ROW_POS'],
                                table_configs_['COL_POS'] + len(dataset.columns) - 1,  # Last column
                                table_configs_['ROW_POS'] + len(dataset),
                                table_configs_['COL_POS'] + len(dataset.columns) - 1
                            ),
                            {'type': 'no_errors', 'format': no_border_fmt}
                        )

                    self.logger.info("APPLIED BORDER FORMATS ", extra={"data": ''})
                    log_data.pop('border_format')
            except Exception as sheet_error:  # NEW except block for sheet-level errors
                # Log the specific error for this sheet and continue
                self.logger.error(f"Failed to process {sheet_name_} due to: {sheet_error}",extra={"data": str(sheet_error)})

        except Exception as e:
            print(e)

    def format_date_range(start_dt_str, end_dt_str):
        return f"{PerformanceReportGenerator.convert_datetime(start_dt_str)} to {PerformanceReportGenerator.convert_datetime(end_dt_str)}"
    def convert_datetime(date_str):
        # Convert the input string into a datetime object
        dt_obj = datetime.strptime(date_str, '%Y-%m-%d %H:%M:%S')

        # Convert the datetime object to the desired format with 12-hour time and AM/PM
        formatted_str = dt_obj.strftime('%d-%b-%Y %I:%M:%S %p')

        return formatted_str
    def create_tag(self, excel_writer_obj_, sheet_name_, tag_ds_):

        # Get the xlsxwriter workbook and worksheet objects.
        workbook = excel_writer_obj_.book
        db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
        db_obj.db_connect()
        db_obj.cursor.execute(AnalyticsReport.get_range_count_size)
        range_count_size = db_obj.cursor.fetchall()
        count = str(list(range_count_size[0])[1])
        range = str(list(range_count_size[0])[2])

        db_obj_size = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
        db_obj_size.db_connect()
        db_obj_size.cursor.execute(AnalyticsReport.min_size)
        min_size = db_obj_size.cursor.fetchall()
        size = str(list(min_size[0])[0])
        if ',' in range:
            range = range.split(',')[0]
        temp_range = range.replace(':', '-')
        if ',' in temp_range:
            temp_range = temp_range.split(',')[0]
        if sheet_name_ == 'Table Size<<size>>':
            sheet_name_ = f"Table Size (> {size} GB)"
        if sheet_name_ == 'Partition Stats<<size>>':
            sheet_name_ = f"Partition Stats (> {size} GB)"
        if sheet_name_ == 'Top SQLs <<range>>':
            sheet_name_ = f"Top SQLs ({range} Duration)"
            sheet_name_ = sheet_name_.replace(':', '-')
        if sheet_name_ == 'AWR <<range>>':
            sheet_name_ = f"AWR ({range} Duration)"
            sheet_name_ = sheet_name_.replace(':', '-')
        db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
        db_obj.db_connect()
        db_obj.cursor.execute(AnalyticsReport.summary_details_db_name)
        exe_db_name = db_obj.cursor.fetchall()
        if exe_db_name:
            db_name = ", ".join([item[0] for item in exe_db_name])
            if len(exe_db_name) > 1:
                database = 'databases'
            else:
                database = 'database'
        else:
            db_name = ''
            database = 'database'
        worksheet = excel_writer_obj_.sheets[sheet_name_]

        # APPLY THE HEADER OF TABLE FORMATS HERE
        tag_format = workbook.add_format(tag_ds_['Format'])
        # tag_format.set_font_color("#87CEFA")
        if sheet_name_ == 'Summary':
            if tag_ds_['ROW_POS'] == 11:
                tag_ds_['CONTEXT'] = tag_ds_['CONTEXT'].replace('<<dbname>>', db_name)
                tag_ds_['CONTEXT'] = tag_ds_['CONTEXT'].replace('<<database>>', database)
                worksheet.merge_range(11, 0, 11, 1, tag_ds_['CONTEXT'], tag_format)
            if tag_ds_['ROW_POS'] == 25:
                worksheet.merge_range(25, 0, 25, 1, tag_ds_['CONTEXT'], tag_format)
            if tag_ds_['ROW_POS'] == 26:
                worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)
                worksheet.merge_range(26, 0, 26, 1, tag_ds_['CONTEXT'], tag_format)
                worksheet.set_row(26, 35)
        elif sheet_name_ == f"Table Size (> {size} GB)" or sheet_name_ == f"Partition Stats (> {size} GB)":
            db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
            db_obj.db_connect()
            db_obj.cursor.execute(AnalyticsReport.summary_details_db_name)
            exe_db_name = db_obj.cursor.fetchall()

            db_obj_full_size = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
            db_obj_full_size.db_connect()
            db_obj_full_size.cursor.execute(AnalyticsReport.full_size)
            full_size = db_obj_full_size.cursor.fetchall()
            if exe_db_name and full_size:
                db_and_size = ", ".join([f"{db[0]} > {sz[0]} GB" for db, sz in zip(exe_db_name, full_size)])
            else:
                db_and_size = ''
            if tag_ds_['ROW_POS'] == 0:
                worksheet.merge_range(0, 0, 0, 20, tag_ds_['CONTEXT'], tag_format)
                worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)
            if tag_ds_['ROW_POS'] == 1:
                tag_ds_['CONTEXT'] = tag_ds_['CONTEXT'].replace('Contant', db_and_size)
                worksheet.merge_range(1, 0, 1, 20, tag_ds_['CONTEXT'], tag_format)
                worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)
        elif sheet_name_ == f"Top SQLs ({temp_range} Duration)":
            db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
            db_obj.db_connect()
            db_obj.cursor.execute(AnalyticsReport.summary_details_db_name)
            exe_db_name = db_obj.cursor.fetchall()

            db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
            db_obj.db_connect()
            db_obj.cursor.execute(AnalyticsReport.start_end_date)
            period = db_obj.cursor.fetchall()
            start_date = str(period[0][0])
            end_date = str(period[0][1])
            if tag_ds_['ROW_POS'] == 0:
                worksheet.merge_range(0, 0, 0, 20, tag_ds_['CONTEXT'], tag_format)
                tag_ds_['CONTEXT'] = tag_ds_['CONTEXT'].replace('<number of sqls>', count)
                worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)
            if tag_ds_['ROW_POS'] == 1:
                time_str = PerformanceReportGenerator.format_date_range(start_date, end_date)
                db_and_size = ", ".join([f"{db[0]} {time_str}" for db in exe_db_name])
                tag_ds_['CONTEXT'] = tag_ds_['CONTEXT'].replace('Contant', db_and_size)
                worksheet.merge_range(1, 0, 1, 20, tag_ds_['CONTEXT'], tag_format)
                worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)
        elif sheet_name_ == f"AWR ({temp_range} Duration)":
            db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
            db_obj.db_connect()
            db_obj.cursor.execute(AnalyticsReport.summary_details_db_name)
            exe_db_name = db_obj.cursor.fetchall()

            db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
            db_obj.db_connect()
            db_obj.cursor.execute(AnalyticsReport.start_end_date)
            period = db_obj.cursor.fetchall()
            start_date = str(period[0][0])
            end_date = str(period[0][1])
            if tag_ds_['ROW_POS'] == 0:
                worksheet.merge_range(0, 0, 0, 20, tag_ds_['CONTEXT'], tag_format)
                worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)
            if tag_ds_['ROW_POS'] == 1:
                time_str = PerformanceReportGenerator.format_date_range(start_date,end_date)
                db_and_size = ", ".join([f"{db[0]} {time_str}" for db in exe_db_name])
                tag_ds_['CONTEXT'] = tag_ds_['CONTEXT'].replace('Contant', db_and_size)
                worksheet.merge_range(1, 0, 1, 20, tag_ds_['CONTEXT'], tag_format)
                #worksheet.set_row(2, 35)
                worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)

        else:
            worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)

    def process_worksheet(self, db_obj_, sheet_name_, excel_writer_obj_):
        """
        Used for processing and creating a worksheet in the workbook

        :param db_obj_: contains the database object
        :param sheet_name_: contains the name of worksheet name
        :param excel_writer_obj_: contains excel object for excel operations
        :return: None
        """

        log_data = {"sheet_name": sheet_name_}
        table_list = Config.ConfigCls().get_token(sheet_name_, 'TABLES').split(",")

        # GET THE LIST OF THE TABLES FOR THE WORKSHEET
        for table_idx, table_ref in enumerate(table_list):

            log_data['table_references'] = table_ref

            self.logger.debug("GENERATING TABLES WITH REFERENCES", extra={"data": log_data})
            self.logger.info("GENERATING TABLES WITH REFERENCES", extra={"data": ''})

            # USED FOR CREATING THE TABLE INFORMATION
            self.create_table(
                db_obj_=db_obj_,
                excel_writer_obj_=excel_writer_obj_,
                sheet_name_=sheet_name_,
                table_ref_=table_ref
            )

            self.logger.info("COMPLETED GENERATING TABLES WITH REFERENCES", extra={"data": ''})

            log_data.pop('table_references')

        self.logger.debug("GENERATING TAGS FOR TABLES", extra={"data": log_data})

        # GET THE LIST OF TAGS TO BE CREATED
        tags_list = literal_eval(Config.ConfigCls().get_token(sheet_name_, 'TAGS'))

        # CREATE TAGS FOR EACH SHEET
        for tag_ds in tags_list:

            log_data['tag_ds'] = tag_ds

            self.logger.debug("GENERATING TAGS FOR WORKSHEET", extra={"data": log_data})

            try:  # Adding try-except for tag creation
                self.create_tag(excel_writer_obj_=excel_writer_obj_, sheet_name_=sheet_name_, tag_ds_=tag_ds)
                self.logger.info(f"GENERATED TAG {tag_ds} FOR SHEET: {sheet_name_}",extra={"data": ''})

            except Exception as tag_error:
                self.logger.error(f"Error generating tag {tag_ds} for sheet {sheet_name_}: {tag_error}",extra={"data": str(tag_error)})
                # Continue with the next tag

            log_data.pop('tag_ds')

    def validate_paths(self):

        # GET THE SAVE DIRECTORY FOR THE REPORTS
        project_path = str(Path(__file__).parent)

        # GET THE SAVE DIRECTORY NAME
        save_dir_name = str(Config.ConfigCls().get_token('DbPerformanceReport', 'SAVE_DIR'))

        # GET THE FULL DIRECTORY PATH
        save_dir_fullpath = os.path.join(project_path, save_dir_name)

        # CREATE THE DIRECTORY IF NOT EXISTS
        try:
            os.makedirs(save_dir_fullpath, exist_ok=True)
            print("Directory '%s' validated successfully" % save_dir_name)
            return save_dir_fullpath + os.sep
        except OSError as error:
            print("[ERROR] : Directory '%s' can not be created" % save_dir_name)
            print("[ERROR] : ", error)
            exit()

    def generate(self):
        try:
            log_data = {}
            # CREATE DIRECTORY IF NOT EXISTS AND RETURNS FULL PATH

            self.logger.debug("VALIDATING REPORT PATH", extra={"data": log_data})

            full_path = self.validate_paths()

            log_data['report_dir'] = full_path

            self.logger.info("COMPLETED VALIDATING REPORT PATH", extra={"data": ''})

            self.logger.debug("CREATING EXCEL FILE", extra={"data": log_data})

            # CREATE THE EXCEL OBJECT HERE
            excel_writer_obj = self.create_excel_obj(save_dir_=full_path)

            self.logger.info("COMPLETED CREATING EXCEL FILE", extra={"data": ''})

            db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name="analytics")

            db_obj.db_connect()

            self.logger.debug("RETRIEVING REPORTS LIST", extra={"data": log_data})

            # GET THE STAGE OF MIGRATION TO GENERATE SUITABLE REPORT
            worksheet_lists = str(Config.ConfigCls().get_token('DbPerformanceReport', 'worksheets')).split(',')

            log_data['worksheet_list'] = worksheet_lists

            self.logger.info("COMPLETED RETRIEVING REPORTS LIST", extra={"data": ''})
            self.logger.debug("COMPLETED RETRIEVING REPORTS LIST", extra={"data": log_data})
            log_data.pop('worksheet_list')

            # GENERATE THE WORKSHEETS FOR THE FILE
            for worksheet in worksheet_lists:

                log_data['worksheet'] = worksheet

                self.logger.debug("PREPARING WORKSHEET", extra={"data": log_data})
                try:
                    self.process_worksheet(
                        db_obj_=db_obj,
                        sheet_name_=worksheet,
                        excel_writer_obj_=excel_writer_obj
                    )

                    self.logger.debug("COMPLETED PREPARING WORKSHEET", extra={"data": log_data})
                except Exception as worksheet_error:
                    self.logger.error(f"Failed to process worksheet: {worksheet} due to: {worksheet_error}", extra={"data": str(worksheet_error)})

                log_data.pop('worksheet')

            # DISCONNECT TO THE MYSQL DATABASE
            db_obj.db_disconnect()

            # SAVE THE FILE
            #excel_writer_obj.save()

            self.logger.info("COMPLETED SAVING EXCEL FILE", extra={"data": ''})

            # CLOSE THE FILE
            excel_writer_obj.close()

            self.logger.info("COMPLETED CLOSING EXCEL FILE", extra={"data": ''})

        except Exception as e:
            print(e)

    def get_excel_output_file_path(self):
        """
        Used for getting the generated file path of excel
        :param run_id_: The run_id_ of the process
        :return: None
        """

        save_dir_ = self.validate_paths()

        dir_list = [struct for idx,struct in enumerate(save_dir_.split(os.sep)) if struct != '' ]

        dir_list.append(r"DB_Performance_Analytics_Report.xlsx")

        return os.sep.join(dir_list)

    def convert_nan_inf(self,value):
        if math.isnan(value):
            return pd.np.nan
        elif math.isinf(value):
            return pd.np.inf
        else:
            return value
if __name__ == '__main__':
    PerformanceReportGenerator().generate()
