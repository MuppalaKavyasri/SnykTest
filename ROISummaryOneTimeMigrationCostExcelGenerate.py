import datetime
import sys

import Config
from pathlib import Path
import pandas as pd
import os

from Utils import Postgres
from ast import literal_eval
from Queries import ROI_ONE_TIME_MIGRATION_COST_QUERIES, Analytics
import math
import numpy as np
from services import about_service


class ROISummaryOneTimeMigrationCostExcelGenerate:
    __slots__ = 'logger'

    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('ROISummaryOneTimeMigrationCostExcelGenerate')

    def generate(self):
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

        # CONNECT TO THE PGSQL DATABASE
        db_obj.db_connect()

        self.logger.debug("RETRIEVING REPORTS LIST", extra={"data": log_data})

        # GET THE STAGE OF MIGRATION TO GENERATE SUITABLE REPORT
        worksheet_lists = str(Config.ConfigCls().get_token('ROI&OneTimeMigrationCost', 'worksheets')).split(',')
        log_data['worksheet_list'] = worksheet_lists

        self.logger.info("COMPLETED RETRIEVING REPORTS LIST", extra={"data": ''})
        self.logger.debug("COMPLETED RETRIEVING REPORTS LIST", extra={"data": log_data})
        log_data.pop('worksheet_list')

        # GENERATE THE WORKSHEETS FOR THE FILE
        for worksheet in worksheet_lists:
            log_data['worksheet'] = worksheet

            self.logger.debug("PREPARING WORKSHEET", extra={"data": log_data})

            self.process_worksheet(
                db_obj_=db_obj,
                sheet_name_=worksheet,
                excel_writer_obj_=excel_writer_obj
            )

            self.logger.debug("COMPLETED PREPARING WORKSHEET", extra={"data": log_data})

            log_data.pop('worksheet')

        # DISCONNECT TO THE MYSQL DATABASE
        db_obj.db_disconnect()

        # SAVE THE FILE
        # excel_writer_obj.save()
        self.logger.info("COMPLETED SAVING EXCEL FILE", extra={"data": ''})

        # CLOSE THE FILE
        excel_writer_obj.close()
        self.logger.info("COMPLETED CLOSING EXCEL FILE", extra={"data": ''})

    def validate_paths(self):

        # GET THE SAVE DIRECTORY FOR THE REPORTS
        project_path = str(Path(__file__).parent)

        # GET THE SAVE DIRECTORY NAME
        save_dir_name = str(Config.ConfigCls().get_token('ROI&OneTimeMigrationCost', 'SAVE_DIR'))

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

    def create_excel_obj(self, save_dir_):
        file_full_path = str(save_dir_) + os.sep + str(
            Config.ConfigCls().get_token('ROI&OneTimeMigrationCost', 'mail.report_name'))
        return pd.ExcelWriter(file_full_path, engine='xlsxwriter')

    def process_worksheet(self, db_obj_, sheet_name_, excel_writer_obj_):

        log_data = {"sheet_name": sheet_name_}

        result = []
        # GET THE LIST OF THE TABLES FOR THE WORKSHEET
        for table_idx, table_ref in enumerate(Config.ConfigCls().get_token(sheet_name_, 'TABLES').split(",")):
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

        if sheet_name_ not in result:
            # GET THE LIST OF TAGS TO BE CREATED
            tags_list = literal_eval(Config.ConfigCls().get_token(sheet_name_, 'TAGS'))

            # CREATE TAGS FOR EACH SHEET
            for tag_ds in tags_list:
                log_data['tag_ds'] = tag_ds
                self.logger.debug("GENERATING TAGS FOR WORKSHEET", extra={"data": log_data})

                self.create_tag(excel_writer_obj_=excel_writer_obj_, sheet_name_=sheet_name_, tag_ds_=tag_ds)

                self.logger.info("GENERATED TAGS FOR TABLES", extra={"data": ''})
                log_data.pop('tag_ds')

    def create_table(self, db_obj_, excel_writer_obj_, sheet_name_, table_ref_):
        log_data = {"sheet_name": sheet_name_, "table_references": table_ref_}

        # GET THE TABLE CONFIGURATION USING TABLE REFERENCE
        table_configs_ = literal_eval(Config.ConfigCls().get_token(sheet_name_, table_ref_))
        self.logger.debug("RETRIEVING DATAFRAME ", extra={"data": log_data})
        self.logger.info("RETRIEVING DATAFRAME ", extra={"data": ''})
        query = ''
        zoom_level = 100

        if sheet_name_ != 'Notes':
            # Modify later
            freeze_row = 6
            freeze_col = 3
        if sheet_name_ == 'Notes':
            # Modify later
            freeze_row = 0
            freeze_col = 0

        if sheet_name_ == 'ROI Summary - App Wise':
            query = ROI_ONE_TIME_MIGRATION_COST_QUERIES.on_premise_oracle_cost_roi_summary

        elif sheet_name_ == 'Database Migration Cost':
            query = ROI_ONE_TIME_MIGRATION_COST_QUERIES.on_premise_oracle_cost_database_migration_cost

        elif sheet_name_ == 'Application Migration Cost':
            freeze_row = 6
            freeze_col = 4
            query = ROI_ONE_TIME_MIGRATION_COST_QUERIES.on_premise_oracle_cost_application_migration_cost

        elif sheet_name_ == 'One Time Migration Cost':
            query = ROI_ONE_TIME_MIGRATION_COST_QUERIES.on_premise_oracle_cost_one_time_migration_cost

        elif sheet_name_ == 'Notes':
            query = Analytics.get_notes_details_basedOn_report_ROIOneTime
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            db_obj.cursor.execute(query)
            query_notes = db_obj.cursor.fetchall()
            first_elements = []
            second_elements = []
            for tup in query_notes:
                first_elements.append(tup[0])
                second_elements.append(tup[1])
            db_obj.db_connect()

            df = pd.DataFrame({'Tab': first_elements, 'Description': second_elements})
            df.to_excel(
                excel_writer_obj_,
                sheet_name=sheet_name_,
                startrow=table_configs_['ROW_POS']+1,
                startcol=table_configs_['COL_POS'],
                header=False,
                index=False,
                freeze_panes=(freeze_row, freeze_col))
        if sheet_name_ != 'Notes':
            df = pd.DataFrame({})
            df.to_excel(
                excel_writer_obj_,
                sheet_name=sheet_name_,
                startrow=table_configs_['ROW_POS'],
                startcol=table_configs_['COL_POS'],
                header=False,
                index=False,
                freeze_panes=(freeze_row, freeze_col))

        self.logger.info("COMPLETED WRITING TO EXCEL ", extra={"data": sheet_name_})
        self.logger.debug("COMPLETED WRITING TO EXCEL ", extra={"data": log_data})

        # Get the xlsxwriter workbook and worksheet objects.
        workbook = excel_writer_obj_.book
        worksheet = excel_writer_obj_.sheets[sheet_name_]
        worksheet.hide_gridlines(2)
        worksheet.set_zoom(zoom_level)

        self.logger.debug("RETRIEVING HEADER FORMATS ", extra={"data": log_data})

        # APPLY THE HEADER OF TABLE FORMATS HERE
        header_format_right = workbook.add_format(table_configs_['header_format'])
        header_format_right.set_align('right')

        header_format_left = workbook.add_format(table_configs_['header_format'])
        header_format_left.set_align('left')

        header_format_center = workbook.add_format(table_configs_['header_format'])
        header_format_center.set_align('center')

        # dark blue shade level 1
        header_format_blue_light = workbook.add_format(
            {'bold': True, 'text_wrap': True, 'valign': 'bottom', 'fg_color': '#8EA9DB', 'border': 1, 'rotation': 90,
             'font_size': 11, 'font_color': '#000000'})
        header_format_blue_light.set_align('center')

        # dark blue shade level 2
        header_format_blue_dark = workbook.add_format(
            {'bold': True, 'text_wrap': True, 'valign': 'bottom', 'fg_color': '#4472C4', 'border': 1, 'rotation': 90,
             'font_size': 11, 'font_color': '#000000'})
        header_format_blue_dark.set_align('center')

        text_headers = table_configs_['text_headers']
        row_header = table_configs_['ROW_POS']
        col_header = table_configs_['COL_POS']
        self.logger.debug("APPLYING HEADER FORMATS ", extra={"data": log_data})
        self.logger.debug("APPLYING HEADER FORMATS ", extra={"data": log_data})

        if table_ref_ == 'T2':
            worksheet.set_row_pixels(row_header, table_configs_['ROW_HEIGHT'])

        # Writing Column Headers and also setting respective minimum col_widths
        col_pos = 0
        header = header_format_right
        list_header_index = 0
        while list_header_index < len(text_headers):
            if table_ref_ == 'T2':
                worksheet.write(row_header + 1, col_header + col_pos, "",
                                workbook.add_format({'bold': True, 'fg_color': '#252D76', 'border': 1}))

                if text_headers[list_header_index] in table_configs_['HEADER_BLUE_LIGHT']:
                    header = header_format_blue_light

                elif text_headers[list_header_index] in table_configs_['HEADER_BLUE_DARK']:
                    header = header_format_blue_dark
                else:
                    header = header_format_center

            else:  # elif  table_ref_ == 'T1': (if more tables used T1,T2,T3, etc)
                if text_headers[list_header_index + 2] == 'L':
                    header = header_format_left
                elif text_headers[list_header_index + 2] == 'C':
                    header = header_format_center
                else:
                    header = header_format_right

            worksheet.write(row_header, col_header + col_pos, text_headers[list_header_index], header)

            if table_ref_ == 'T1':
                worksheet.set_column(col_header + col_pos, col_header + col_pos, text_headers[list_header_index + 1])

            col_pos += 1
            list_header_index += 3

        if sheet_name_ == 'Notes':
                border_style = workbook.add_format({'bold': True, 'text_wrap': True, 'valign': 'top', 'border': 0})
                border_style_wrap = workbook.add_format({'bold': False, 'text_wrap': True, 'valign': 'top', 'border': 0})
                for row_num, row_data in enumerate(query_notes):

                    cell_format = workbook.add_format({'border': 1, 'bold': False, 'text_wrap': True})
                    text_wrap_bold_true = workbook.add_format({'text_wrap': True, 'bold': True, 'border': 1})
                    worksheet.write(row_num + table_configs_['ROW_POS'] + 1, table_configs_['COL_POS'], row_data[0],text_wrap_bold_true)
                    worksheet.merge_range(row_num + table_configs_['ROW_POS'] + 1, table_configs_['COL_POS'] + 1,
                                   row_num + table_configs_['ROW_POS'] + 1, table_configs_['COL_POS'] + 2, row_data[1], cell_format)


                text_wrap = workbook.add_format({'text_wrap': True, 'bold': True})
                text_wrap_bold = workbook.add_format({'text_wrap': True, 'bold': True, 'border': 0})
                border_color = workbook.add_format({'text_wrap': True, 'valign': 'top', 'fg_color': '#252D76', 'border': 0, 'font_color': '#FFFFFF'})

                worksheet.set_column(0, 0, 26.10, text_wrap)
                worksheet.set_column(1, 1, 42.50, text_wrap)
                worksheet.set_column(2, 2, 77.50, text_wrap)
                worksheet.set_row(15, 30, text_wrap)
                worksheet.set_row(6, 65, text_wrap)
                worksheet.write('C9', '', border_color)
                for row in range(9, 12):
                    worksheet.set_row(row, 65, text_wrap_bold)
                worksheet.set_row(12, 73, text_wrap_bold)
                worksheet.merge_range('A15:C15', 'CONFIDENTIAL AND PROPRIETARY INFORMATION.', border_style)
                worksheet.merge_range('A16:C16','The information contained in this report is confidential and proprietary to Newt Global and is intended for the recipients use only. Information is derived based on inputs provided by customer. For any questions, please contact at dmap@newtglobalcorp.com.',border_style_wrap)

        if sheet_name_ == 'One Time Migration Cost' and table_ref_ == 'T1':
            worksheet.write(5, 8, 'Consultative', header_format_center)
            worksheet.merge_range(5, 3, 5, 7, 'Engineering Effort Cost', header_format_center)

        table_t2_ = []
        if sheet_name_ != 'Notes' and table_ref_ == 'T1' and table_configs_['PROCESS_NEXT'] == 'YES':
            table_t2_ = literal_eval(Config.ConfigCls().get_token(sheet_name_, 'T2'))
            text_headers_t2 = table_t2_['text_headers']
            text_headers = text_headers + text_headers_t2

        # Populate dynamic data from SQL
        text_wrap_fmt = workbook.add_format({'align': 'left', 'valign': 'top','bottom': 1, 'top': 1, 'left': 1, 'right': 1, 'text_wrap': True})
        percentage_fmt = workbook.add_format({'num_format': '0.00%', 'align': 'right','valign': 'top', 'bottom': 1, 'top': 1, 'left': 1, 'right': 1, 'text_wrap': False})
        dollar_currency_fmt = workbook.add_format({'num_format': '"$"#,##0.00', 'align': 'right', 'valign': 'top','bottom': 1, 'top': 1, 'left': 1, 'right': 1, 'text_wrap': False})
        formatted_number_fmt = workbook.add_format({'num_format': '#,##0.00', 'align': 'right', 'valign': 'top','bottom': 1, 'top': 1, 'left': 1, 'right': 1, 'text_wrap': False})
        unformatted_number_fmt = workbook.add_format({'num_format': '#,##0', 'align': 'right','valign': 'top', 'bottom': 1, 'top': 1, 'left': 1, 'right': 1, 'text_wrap': False})

        row = table_configs_['ROW_POS']
        col = table_configs_['COL_POS']
        row_num = 1
        col_num = 0

        list_col_width = []
        list_col_max_val = []
        #if not table_ref_ == 'T2':
        df = None
        empty_sheet = []
        if sheet_name_ != 'Notes' and table_ref_ == 'T1':
            try:
                df = pd.read_sql(query, db_obj_.conn)
            except Exception as e:
                self.logger.error(f"Failed to process worksheet: {sheet_name_} due to: {e}", extra={"data": str(e)})


            if df is None:
                empty_sheet.append(sheet_name_)
            if df is not None:
                # Find the max value in a column of data and its size to determine the maximum col_width
                if len(df.values) > 0:
                    idx = 0
                    for value in enumerate(df.columns.values):
                        list_full_col_data = df.iloc[:, idx].tolist()
                        #if not set(list_full_col_data) == set([None]):
                        if not set(list_full_col_data) == set([None]) and not set(list_full_col_data) == set([np.nan]) and not set(list_full_col_data) == set([None,np.nan]):
                            max_val = max(filter(None.__ne__, list_full_col_data))
                            if not isinstance(max_val, str):
                                max_val = float(max(list(map(str, list_full_col_data)), key=len))
                                list_col_max_val.append(round(max_val, 2))
                                # Find Unformatted Value Columns - (Whole number with thousand separator)
                                check_ufn = False
                                if table_ref_ == 'T1':
                                    check_ufn = value[1].strip() in table_configs_['HEADER_UFN']
                                else:
                                    check_ufn = value[1].strip() in table_t2_['HEADER_UFN']

                                if (check_ufn):
                                    formatted_value = "{:,}".format(round(max_val))
                                else:
                                    formatted_value = "$ {:.2f}".format(max_val)
                                value_col_width = len(str(formatted_value)) + int((len(str(formatted_value)) - 3) / 2) - 3
                                list_col_width.append(value_col_width)
                            else:
                                list_col_max_val.append('')
                                # As text_wrap is enabled
                                list_col_width.append(0)
                        else:
                            # When all values in a column are NONE/NaN/Both
                            list_col_max_val.append(None)
                            list_col_width.append(0)
                        idx += 1
                else:
                    # When 0 results are returned by query
                    for value in enumerate(df.columns.values):
                        list_col_max_val.append(None)
                        list_col_width.append(0)

                # Write SQL results to excelsheet based on value category
                for value in enumerate(df.values):
                    each_entry = value[1].tolist()
                    for each_value in each_entry:
                        if each_value != None:
                            # if a valid number
                            if (isinstance(each_value, (int, float)) and each_value != True and each_value != False) or str(
                                    each_value) == '0.0' or str(each_value) == '1.0' or str(each_value) == '0' or str(
                                each_value) == '1':
                                # Dollar
                                if (sheet_name_ == 'ROI Summary - App Wise' and not col_num in [3, 13,24,35,46,57,68,14,25,36,47,58,69]) or \
                                        (sheet_name_ == 'Database Migration Cost' and col_num in [16,21]) or \
                                        (sheet_name_ == 'Application Migration Cost' and col_num in [10,26]) or \
                                        (sheet_name_ == 'One Time Migration Cost' and col_num in [4, 5, 6, 7, 8, 9, 10,11]):

                                    if not math.isnan(each_value):
                                        worksheet.write(row + row_num, col + col_num, round(each_value,2), dollar_currency_fmt)
                                    else:
                                        worksheet.write(row + row_num, col + col_num, '', dollar_currency_fmt)


                                # Percentage
                                elif (sheet_name_ == 'ROI Summary - App Wise' and col_num in [13,24,35,46,57,68,14,25,36,47,58,69]) or \
                                        (sheet_name_ == 'Application Migration Cost' and col_num in [21,22]):

                                    if not math.isnan(each_value):
                                        worksheet.write(row + row_num, col + col_num, round(each_value/100,2), percentage_fmt)
                                    else:
                                        worksheet.write(row + row_num, col + col_num, '', percentage_fmt)


                                # Formatted Number
                                elif (sheet_name_ == 'Database Migration Cost' and col_num in []) or \
                                        (sheet_name_ == 'Application Migration Cost' and col_num in []):

                                    if not math.isnan(each_value):
                                        worksheet.write(row + row_num, col + col_num, round(each_value,2), formatted_number_fmt)
                                    else:
                                        worksheet.write(row + row_num, col + col_num, '', formatted_number_fmt)

                                # Unformatted Number

                                else:
                                    if isinstance(each_value, str):
                                        each_value = int(each_value)
                                    if (sheet_name_ == 'Other Cost - Power' and col_num in [5, 10, 15, 20, 25]) and (each_entry[col_num-2] and each_entry[col_num-1]):
                                        # if each_entry[col_num-2] and each_entry[col_num-1]:
                                        each_value = (each_entry[col_num-2]*each_entry[col_num-1]*24*365)/1000

                                    if not math.isnan(each_value):
                                        worksheet.write(row + row_num, col + col_num, round(each_value,2), unformatted_number_fmt)
                                    else:
                                        worksheet.write(row + row_num, col + col_num, '', unformatted_number_fmt)
                            else:
                                # if type is 'Text'
                                each_value = each_value.replace(',', ', ')
                                worksheet.write(row + row_num, col + col_num, each_value, text_wrap_fmt)

                        else:
                            # worksheet.write(row + row_num, col + col_num, 'NA', text_wrap_fmt)
                            worksheet.write(row + row_num, col + col_num, '', text_wrap_fmt)
                        col_num += 1
                    row_num += 1
                    col_num = 0

                # To display Total in the last row
                # df = df.sum(numeric_only = True, axis = 0)
                df = df.sum(axis=0, skipna=True)
                col_num = 0
                text_wrap_fmt_last = workbook.add_format(
                    {'align': 'right','valign': 'top', 'bottom': 1,'bold':True, 'top': 1, 'left': 1, 'right': 1, 'text_wrap': True,
                     'fg_color': '#D9D9D9'})
                num_wrap_fmt_last = workbook.add_format(
                    {'align': 'right','valign': 'top', 'bottom': 1, 'bold':True, 'top': 1, 'left': 1, 'right': 1, 'text_wrap': False,
                     'fg_color': '#D9D9D9'})
                percentage_fmt_last = workbook.add_format(
                    {'num_format': '0.00%','valign': 'top', 'align': 'right', 'bold':True, 'bottom': 1, 'top': 1, 'left': 1, 'right': 1,
                     'text_wrap': False, 'fg_color': '#D9D9D9'})
                dollar_currency_fmt_last = workbook.add_format(
                    {'num_format': '"$"#,##0.00','valign': 'top', 'align': 'right', 'bold':True, 'bottom': 1, 'top': 1, 'left': 1, 'right': 1,
                     'text_wrap': False, 'fg_color': '#D9D9D9'})
                formatted_number_fmt_last = workbook.add_format(
                    {'num_format': '#,##0.00', 'align': 'right','valign': 'top', 'bold':True,'bottom': 1, 'top': 1, 'left': 1, 'right': 1,
                     'text_wrap': False, 'fg_color': '#D9D9D9'})
                unformatted_number_fmt_last = workbook.add_format(
                    {'num_format': '#,##0', 'align': 'right', 'valign': 'top','bold':True,'bottom': 1, 'top': 1, 'left': 1, 'right': 1,
                     'text_wrap': False, 'fg_color': '#D9D9D9'})

                for value in enumerate(df.values):
                    if isinstance(value[1], (int, float)):
                        if table_ref_ == 'T1':
                            # Total - Dollar
                            if (sheet_name_ == 'ROI Summary - App Wise' and not col_num in [3, 13,24,35,46,57,68,14,25,36,47,58,69]) or \
                                    (sheet_name_ == 'Database Migration Cost' and col_num in [16,21]) or \
                                    (sheet_name_ == 'Application Migration Cost' and col_num in [10,26]) or \
                                    (sheet_name_ == 'One Time Migration Cost' and col_num in [4, 5, 6, 7, 8, 9, 10,11]):
                                formatted_value = "${:.2f}".format(round(value[1], 2))
                                value_col_width = len(str(formatted_value)) + int((len(str(formatted_value)) - 3) / 2)  - 2
                                idx = col_num + (2 * col_num) + 1
                                worksheet.set_column(col + col_num, col + col_num, max(value_col_width, list_col_width[col_num], text_headers[idx], 8))
                                worksheet.write(row + row_num, col + col_num, round(value[1],2), dollar_currency_fmt_last)

                            # Total - Percentage
                            elif (sheet_name_ == 'ROI Summary - App Wise' and col_num in []):
                                formatted_value = "{:.2f}%".format(round(value[1], 2))
                                value_col_width = len(str(formatted_value)) + int((len(str(formatted_value)) - 3) / 2) #- 1
                                idx = col_num + (2 * col_num) + 1
                                worksheet.set_column(col + col_num, col + col_num, max(value_col_width, list_col_width[col_num], text_headers[idx], 8))
                                worksheet.write(row + row_num, col + col_num,'', percentage_fmt_last)
                                if sheet_name_ == 'ROI Summary - App Wise' and col_num in []:
                                    if df.values[col_num - 1] and df.values[col_num - 5]:
                                        per_value = round(df.values[col_num - 1] / df.values[col_num - 5], 2)
                                        worksheet.write(row + row_num, col + col_num, per_value,
                                                        percentage_fmt_last)

                                    elif df.values[col_num - 2] and df.values[col_num - 3]:
                                        per_value = round(df.values[col_num - 2] / df.values[col_num - 3], 2)
                                        worksheet.write(row + row_num, col + col_num, per_value,
                                                        percentage_fmt_last)
                                    else:
                                        worksheet.write(row + row_num, col + col_num, '',
                                                        percentage_fmt_last)

                                else:
                                    worksheet.write(row + row_num, col + col_num, round(value[1]/100,2), percentage_fmt_last)

                            # Total - Formatted Decimal Number with two digits precision
                            elif (sheet_name_ == 'Database Migration Cost' and col_num in []) or \
                                    (sheet_name_ == 'Application Migration Cost' and col_num in []):
                                formatted_value = "{:.2f}".format(round(value[1], 2))
                                value_col_width = len(str(formatted_value)) + int((len(str(formatted_value)) - 3) / 2) - 1
                                idx = col_num + (2 * col_num) + 1
                                worksheet.set_column(col + col_num, col + col_num, max(value_col_width, list_col_width[col_num], text_headers[idx], 7))
                                worksheet.write(row + row_num, col + col_num, round(value[1],2), formatted_number_fmt_last)

                            #Total - Not to Display
                            elif (sheet_name_ == 'One Time Migration Cost' and col_num in []):
                                idx = col_num + (2 * col_num) + 1
                                worksheet.set_column(col + col_num, col + col_num, max(list_col_width[col_num], text_headers[idx], 8))
                                worksheet.write(row + row_num, col + col_num, '', num_wrap_fmt_last)

                            else:
                                f_value = value[1]

                                # Total - Unformatted
                                formatted_value = "{:,}".format(round(f_value))
                                value_col_width = len(str(formatted_value)) + int((len(str(formatted_value)) - 3) / 2)
                                idx = col_num + (2 * col_num) + 1
                                worksheet.set_column(col + col_num, col + col_num, max(value_col_width, list_col_width[col_num], text_headers[idx], 4))
                                worksheet.write(row + row_num, col + col_num, round(f_value), unformatted_number_fmt_last)

                    else:
                        # Total - Text
                        idx = col_num + (2 * col_num) + 1
                        worksheet.set_column(col + col_num, col + col_num, text_headers[idx])
                        worksheet.write(row + row_num, col + col_num, '', text_wrap_fmt_last)
                    col_num += 1

                t_merge = {'bold': True, 'fg_color': '#D9D9D9', 'border': 1}
                t_merge_format = workbook.add_format(t_merge)
                t_merge_format.set_align('center')
                t_merge_format.set_align('top')
                if (sheet_name_ == 'One Time Migration Cost') and table_ref_ == 'T1':
                    worksheet.merge_range(first_row=row + row_num, last_row=row + row_num, first_col=0, last_col=1,
                                          data='Total',
                                          cell_format=t_merge_format)
                elif sheet_name_ != 'Notes':
                    worksheet.merge_range(first_row=row + row_num, last_row=row + row_num, first_col=0, last_col=2,
                                          data='Total',
                                          cell_format=t_merge_format)

            return empty_sheet
    def create_tag(self, excel_writer_obj_, sheet_name_, tag_ds_):

        # Get the xlsxwriter workbook and worksheet objects.
        workbook = excel_writer_obj_.book
        worksheet = excel_writer_obj_.sheets[sheet_name_]
        # APPLY THE HEADER OF TABLE FORMATS HERE
        tag_format = workbook.add_format(tag_ds_['Format'])

        # tag_format.set_align('top')
        row = tag_ds_['ROW_POS']
        col = tag_ds_['COL_POS']
        merge_range = tag_ds_['MERGE_RANGE']

        if not sys.platform.startswith('win'):
            dmap_version = about_service.get_dmap_image_details()
            for orv in dmap_version:
                dmap_image_version = orv['image_version']
                dmap_binary_version = orv['binary_version']
            dmap_version_details = str(dmap_image_version) + '_' + str(dmap_binary_version)
            if sheet_name_ == 'Notes':
                text_wrap = workbook.add_format({'text_wrap': True, 'bold': True})
                worksheet.set_column(0, 0, 25)
                worksheet.set_column(1, 1, 42.50, text_wrap)
                worksheet.set_column(2, 2, 77.50, text_wrap)

                if tag_ds_['ROW_POS'] == 1 and tag_ds_['COL_POS'] == 1:
                    tag_ds_['CONTEXT'] = str(tag_ds_['CONTEXT']).replace('2.0', dmap_version_details)
                    worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)
                if tag_ds_['ROW_POS'] == 2 and tag_ds_['COL_POS'] == 1:
                    date = datetime.datetime.now().strftime('%d-%b-%Y')
                    tag_ds_['CONTEXT'] = str(tag_ds_['CONTEXT']).replace('01-Jul-2021', date)
                    worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], date, tag_format)
                if tag_ds_['ROW_POS'] == 3 and tag_ds_['COL_POS'] == 1:
                    client_data = self.get_client_name()
                    client_name = client_data.get('client_name')
                    tag_ds_['CONTEXT'] = str(tag_ds_['CONTEXT']).replace('Customer Name', client_name)
                    worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)

                if tag_ds_['ROW_POS'] == 4 and tag_ds_['COL_POS'] == 1:
                    client_data = self.get_customer_spoc()
                    client_exe = client_data.get('customer_spoc')
                    tag_ds_['CONTEXT'] = str(tag_ds_['CONTEXT']).replace('DB SPOC', client_exe)
                    worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)

        if sys.platform.startswith('win') and sheet_name_ == 'Notes':
            # if sheet_name_ == 'Notes':
            text_wrap = workbook.add_format({'text_wrap': True, 'bold': True})
            worksheet.set_column(0, 0, 26.10)
            worksheet.set_column(1, 1, 42.50, text_wrap)
            worksheet.set_column(2, 2, 77.50, text_wrap)

            if tag_ds_['ROW_POS'] == 2 and tag_ds_['COL_POS'] == 1:
                date = datetime.datetime.now().strftime('%d-%b-%Y')
                tag_ds_['CONTEXT'] = str(tag_ds_['CONTEXT']).replace('01-Jul-2021', date)
                worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], date, tag_format)
            if tag_ds_['ROW_POS'] == 3 and tag_ds_['COL_POS'] == 1:
                client_data = self.get_client_name()
                client_name = client_data.get('client_name')
                tag_ds_['CONTEXT'] = str(tag_ds_['CONTEXT']).replace('Customer Name', client_name)
                worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)

            if tag_ds_['ROW_POS'] == 4 and tag_ds_['COL_POS'] == 1:
                client_data = self.get_customer_spoc()
                client_exe = client_data.get('customer_spoc')
                tag_ds_['CONTEXT'] = str(tag_ds_['CONTEXT']).replace('DB SPOC', client_exe)
                worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)


        if not merge_range == 0:
            worksheet.merge_range(first_row=row, last_row=row, first_col=col, last_col=col + merge_range,
                                  data=tag_ds_['CONTEXT'],
                                  cell_format=tag_format)
        else:
            worksheet.write(row, col, tag_ds_['CONTEXT'], tag_format)

    def get_excel_output_file_path(self):

        save_dir_ = self.validate_paths()
        dir_list = [struct for idx, struct in enumerate(save_dir_.split(os.sep)) if struct != '']
        dir_list.append(r"ROI&OneTimeMigrationCost.xlsx")
        return os.sep.join(dir_list)

    def get_client_name(self):
        client_name = ''
        client_executive = ''
        db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
        try:
            db_obj.db_connect()
            db_obj.cursor.execute(Analytics.get_notes_data)
            client_data = db_obj.cursor.fetchall()
            if len(client_data) > 0:
                client_name = client_data[0][0]
                client_executive = client_data[0][1] if client_data[0][1] else ''
            db_obj.db_disconnect()
            return {"client_name": client_name, "client_executive": client_executive}
        except Exception as e:
            self.logger.error("Exception occurred while getting client name.", extra={"data": str(e)})
            return {"client_name": client_name}

    def get_customer_spoc(self):
        customer_spoc = ''
        db_obj = Postgres.PostgresCls(is_oneclick_db=False, schema_name='analytics')
        try:
            db_obj.db_connect()
            db_obj.cursor.execute(Analytics.get_customer_spoc)
            customer_spoc_data = db_obj.cursor.fetchall()
            if len(customer_spoc_data) > 0:
                customer_spoc = customer_spoc_data[0][0]
            db_obj.db_disconnect()
            return {"customer_spoc": customer_spoc}
        except Exception as e:
            self.logger.error("Exception occurred while getting Customer Spoc.", extra={"data": str(e)})
            return {"customer_spoc": customer_spoc}

if __name__ == '__main__':
    ROISummaryOneTimeMigrationCostExcelGenerate().generate()