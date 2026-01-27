import datetime
import sys

import Config
from pathlib import Path
import pandas as pd
import os

from Utils import Postgres
from ast import literal_eval
import re
from Queries import DB_APP_QUERIES, Analytics
import math
import numpy as np
from services import about_service


class FirstExcelReportGenerate:
    __slots__ = 'logger'

    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('FirstExcelReportGenerate')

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

        # CREATE MYSQL OBJECT
        db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name="analytics")

        # CONNECT TO THE PGSQL DATABASE
        db_obj.db_connect()

        db_obj_dmap = Postgres.PostgresCls()
        db_obj_dmap.db_connect()

        self.logger.debug("RETRIEVING REPORTS LIST", extra={"data": log_data})

        # GET THE STAGE OF MIGRATION TO GENERATE SUITABLE REPORT
        worksheet_lists = str(Config.ConfigCls().get_token('DB_and_App_Details', 'worksheets')).split(',')
        log_data['worksheet_list'] = worksheet_lists

        self.logger.info("COMPLETED RETRIEVING REPORTS LIST", extra={"data": ''})
        self.logger.debug("COMPLETED RETRIEVING REPORTS LIST", extra={"data": log_data})
        log_data.pop('worksheet_list')

        # GENERATE THE WORKSHEETS FOR THE FILE
        for worksheet in worksheet_lists:
            log_data['worksheet'] = worksheet

            self.logger.debug("PREPARING WORKSHEET", extra={"data": log_data})

            if worksheet == 'App Details' or worksheet == 'Interface Details':
                try:
                    self.process_worksheet(
                        db_obj_=db_obj_dmap,
                        sheet_name_=worksheet,
                        excel_writer_obj_=excel_writer_obj
                    )
                except Exception as e:
                    self.logger.error(f"Failed to process worksheet: {worksheet} due to: {e}", extra={"data": str(e)})
            else:
                try:
                    self.process_worksheet(
                        db_obj_=db_obj,
                        sheet_name_=worksheet,
                        excel_writer_obj_=excel_writer_obj
                    )
                except Exception as e:
                    self.logger.error(f"Failed to process worksheet: {worksheet} due to: {e}", extra={"data": str(e)})


            self.logger.debug("COMPLETED PREPARING WORKSHEET", extra={"data": log_data})

            log_data.pop('worksheet')

        # DISCONNECT TO THE MYSQL DATABASE
        db_obj.db_disconnect()
        db_obj_dmap.db_disconnect()

        # SAVE THE FILE
        self.logger.info("COMPLETED SAVING EXCEL FILE", extra={"data": ''})

        # CLOSE THE FILE
        excel_writer_obj.close()
        self.logger.info("COMPLETED CLOSING EXCEL FILE", extra={"data": ''})

    def validate_paths(self):

        # GET THE SAVE DIRECTORY FOR THE REPORTS
        project_path = str(Path(__file__).parent)

        # GET THE SAVE DIRECTORY NAME
        save_dir_name = str(Config.ConfigCls().get_token('DB_and_App_Details', 'SAVE_DIR'))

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
            Config.ConfigCls().get_token('DB_and_App_Details', 'mail.report_name'))
        return pd.ExcelWriter(file_full_path, engine='xlsxwriter',options={'strings_to_numbers': True})

    def process_worksheet(self, db_obj_, sheet_name_, excel_writer_obj_):

        log_data = {"sheet_name": sheet_name_}
        result = []
        # GET THE LIST OF THE TABLES FOR THE WORKSHEET
        for table_idx, table_ref in enumerate(Config.ConfigCls().get_token(sheet_name_, 'TABLES').split(",")):
            log_data['table_references'] = table_ref

            self.logger.debug("GENERATING TABLES WITH REFERENCES", extra={"data": log_data})
            self.logger.info("GENERATING TABLES WITH REFERENCES", extra={"data": ''})

            # USED FOR CREATING THE TABLE INFORMATION
            result = self.create_table(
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

        freeze_row = 0
        freeze_col = 0
        zoom_level = 100
        query = None
        if sheet_name_ == 'App Details':
            query = DB_APP_QUERIES.db_app_questionnaire
            freeze_row = 5
            freeze_col = 0

        elif sheet_name_ == 'App & Web Server Infra Details':
            query = DB_APP_QUERIES.app_web_server_infra_details
            freeze_row = 5
            freeze_col = 3

        elif sheet_name_ == 'DB - Features & Details':
            query = DB_APP_QUERIES.db_database_questionnaire
            freeze_row = 6
            freeze_col = 4

        elif sheet_name_ == 'Interface Details':
            query = DB_APP_QUERIES.interface_details
            freeze_row = 5
            freeze_col = 0

        elif sheet_name_ == 'Notes':
            query = Analytics.get_notes_details_basedOn_report_DBAppDetails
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

        df = None
        empty_sheet = []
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

            try:
                df = pd.read_sql(query, db_obj_.conn)
            except Exception as e:
                self.logger.error(f"Failed to process worksheet: {sheet_name_} due to: {e}", extra={"data": str(e)})
            df = df.fillna(' ')

            if df is None:
                empty_sheet.append(sheet_name_)

        self.logger.info("COMPLETED WRITING TO EXCEL ", extra={"data": ''})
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

        text_headers = table_configs_['text_headers']
        row_header = table_configs_['ROW_POS']
        col_header = table_configs_['COL_POS']
        self.logger.debug("APPLYING HEADER FORMATS ", extra={"data": log_data})

        # Getting & Setting respective col_widths
        col_pos = 0
        list_header_index = 0
        while list_header_index < len(text_headers):
            if text_headers[list_header_index + 2] == 'L':
                header = header_format_left
            elif text_headers[list_header_index + 2] == 'C':
                header = header_format_center
            else:
                header = header_format_right

            worksheet.write(row_header, col_header + col_pos, text_headers[list_header_index], header)
            if table_ref_ == 'T2':
                worksheet.write(row_header + 1, col_header + col_pos, "",
                                workbook.add_format({'bold': True, 'fg_color': '#252D76', 'border': 1}))
            excel_writer_obj_.sheets[sheet_name_].set_column(col_header + col_pos, col_header + col_pos,
                                                             text_headers[list_header_index + 1])

            col_pos += 1
            list_header_index += 3

        if sheet_name_ != 'Notes' and table_ref_ == 'T1' and table_configs_['PROCESS_NEXT'] == 'YES':
            table_t2_ = literal_eval(Config.ConfigCls().get_token(sheet_name_, 'T2'))
            text_headers_t2 = table_t2_['text_headers']
            text_headers = text_headers + text_headers_t2

        # Populate dynamic data from SQL
        text_wrap_fmt = workbook.add_format({'align': 'left', 'valign': 'top','bottom': 1, 'top': 1, 'left': 1, 'right': 1, 'text_wrap': True})
        num_wrap_fmt = workbook.add_format({'align': 'right','valign': 'top', 'bottom': 1, 'top': 1, 'left': 1, 'right': 1, 'text_wrap': False})
        percentage_fmt = workbook.add_format({'num_format': '0%', 'align': 'right','valign': 'top', 'bottom': 1, 'top': 1, 'left': 1, 'right': 1, 'text_wrap': False})

        row = table_configs_['ROW_POS']
        col = table_configs_['COL_POS']
        row_num = 1
        col_num = 0

        list_col_width = []
        list_col_maxval = []
        if sheet_name_ != 'Notes' and table_ref_ == 'T1' and df is not None:

            # Find the max value in a column of data and its size to determine the maximum col_width
            if len(df.values) > 0:
                idx = 0
                for value in enumerate(df.columns.values):
                    list_full_coldata = df.iloc[:, idx].tolist()
                    if not set(list_full_coldata) == set([None]):
                        max_val = max(filter(None.__ne__, list_full_coldata))
                        if not isinstance(max_val, str):
                            if math.isnan(max_val):
                                max_val = np.nanmax(list_full_coldata)
                            list_col_maxval.append(round(max_val, 2))
                            formatted_value = "{:,}".format(max_val)
                            value_col_width = len(str(formatted_value)) + int((len(str(formatted_value)) - 3) / 2) - 3
                            list_col_width.append(value_col_width)
                        else:
                            list_col_maxval.append('')
                            # As text_wrap is enabled
                            list_col_width.append(0)
                    else:
                        # When all values in a column are NONE
                        list_col_maxval.append(None)
                        list_col_width.append(0)
                    idx += 1
            else:
                # When 0 results are returned by query
                for value in enumerate(df.columns.values):
                    list_col_maxval.append(None)
                    list_col_width.append(0)

            for value in enumerate(df.values):
                each_entry = value[1].tolist()
                for each_value in each_entry:
                    if each_value != None:
                        if (isinstance(each_value, (int, float)) and each_value != True and each_value != False) or str(
                                each_value) == '0.0' or str(each_value) == '1.0' or str(each_value) == '0' or str(
                                each_value) == '1':
                            #UN - Unformatted Number
                            if isinstance(each_value, str):
                                each_value = int(each_value)
                            formatted_value = "{:,}".format(round(each_value))
                            value_col_width = len(str(formatted_value)) + int((len(str(formatted_value)) - 3) / 2)
                            idx = col_num + (2 * col_num) + 1
                            if value_col_width > text_headers[idx]:
                                worksheet.set_column(col + col_num, col + col_num, value_col_width)
                            else:
                                worksheet.set_column(col + col_num, col + col_num, text_headers[idx])
                            worksheet.write(row + row_num, col + col_num, round(each_value,2), num_wrap_fmt)
                        else:

                            if type(each_value) == bool:
                                if each_value == True:
                                    worksheet.write(row + row_num, col + col_num, 'Yes', text_wrap_fmt)
                                else:
                                    worksheet.write(row + row_num, col + col_num, 'No', text_wrap_fmt)
                            else:
                                if each_value.strip().lower() == 'yes':
                                    worksheet.write(row + row_num, col + col_num, 'Yes', text_wrap_fmt)
                                elif each_value.strip().lower() == 'no':
                                    worksheet.write(row + row_num, col + col_num, 'No', text_wrap_fmt)

                                else:
                                    # Percentage
                                    if re.search(r'[0-9]*.?[0-9]+\s*%',str(each_value.strip())):
                                        percentage_value = float(re.search(r'([0-9]*.?[0-9]+)\s*%',str(each_value.strip())).group(1))
                                        formatted_value = "{:.2f}%".format(round(percentage_value,2))
                                        value_col_width = len(str(formatted_value)) + int((len(str(formatted_value)) - 3) / 2)
                                        idx = col_num + (2 * col_num) + 1
                                        if value_col_width > text_headers[idx]:
                                            worksheet.set_column(col + col_num, col + col_num, value_col_width)
                                        else:
                                            worksheet.set_column(col + col_num, col + col_num, text_headers[idx])
                                        worksheet.write(row + row_num, col + col_num, round(percentage_value/100,2), percentage_fmt)
                                    else:
                                        # Text
                                        each_value = each_value.replace(',',', ')
                                        worksheet.write(row + row_num, col + col_num, each_value, text_wrap_fmt)
                    else:
                        worksheet.write(row + row_num, col + col_num, ' ', text_wrap_fmt)
                    if (sheet_name_ == 'App Details' and col_num in [9, 11, 13, 14, 15, 16, 24]) or \
                            (sheet_name_ == 'Interface Details' and col_num in [16,17,18, 19,20,21, 22,25]):
                            worksheet.write(row + row_num, col + col_num, int(each_value),num_wrap_fmt)

                    if (sheet_name_ == 'App Details' and col_num in [25, 26]) or \
                    (sheet_name_ == 'App & Web Server Infra Details' and col_num in [12, 13, 14, 15]) or \
                    (sheet_name_ == 'DB - Features & Details' and col_num in [40, 41, 42, 43]):
                        if not math.isnan(float(each_value)):
                            worksheet.write(row + row_num, col + col_num, round(float(each_value) / 100, 2),
                                            percentage_fmt)
                        else:
                            worksheet.write(row + row_num, col + col_num, '', percentage_fmt)

                    col_num += 1
                row_num += 1
                col_num = 0
        if sheet_name_ == 'Notes':
            border_style = workbook.add_format({'bold': True, 'text_wrap': True, 'valign': 'top', 'border': 0})
            border_style_wrap = workbook.add_format({'bold': False, 'text_wrap': True, 'valign': 'top', 'border': 0})
            for row_num, row_data in enumerate(query_notes):
                cell_format = workbook.add_format({'border': 1, 'bold': False, 'text_wrap': True})
                text_wrap_bold_true = workbook.add_format({'text_wrap': True, 'bold': True, 'border': 1})
                worksheet.write(row_num + table_configs_['ROW_POS'] + 1, table_configs_['COL_POS'], row_data[0],
                                text_wrap_bold_true)
                worksheet.merge_range(row_num + table_configs_['ROW_POS'] + 1, table_configs_['COL_POS'] + 1,
                                      row_num + table_configs_['ROW_POS'] + 1, table_configs_['COL_POS'] + 2,
                                      row_data[1], cell_format)

            text_wrap = workbook.add_format({'text_wrap': True, 'bold': True})
            text_wrap_bold = workbook.add_format({'text_wrap': True, 'bold': True, 'border': 0})
            border_color = workbook.add_format(
                {'text_wrap': True, 'valign': 'top', 'fg_color': '#252D76', 'border': 0, 'font_color': '#FFFFFF'})

            worksheet.set_column(0, 0, 26.10, text_wrap)
            worksheet.set_column(1, 1, 42.50, text_wrap)
            worksheet.set_column(2, 2, 77.50, text_wrap)
            worksheet.set_row(14, 30, text_wrap)
            worksheet.set_row(6, 65, text_wrap_bold)
            worksheet.write('C9', '', border_color)
            for row in range(9, 12):
                worksheet.set_row(row, 45, text_wrap_bold)
            worksheet.merge_range('A14:C14', 'CONFIDENTIAL AND PROPRIETARY INFORMATION.', border_style)
            worksheet.merge_range('A15:C15',
                                  'The information contained in this report is confidential and proprietary to Newt Global and is intended for the recipients use only. Information is derived based on inputs provided by customer. For any questions, please contact at dmap@newtglobalcorp.com.',
                                  border_style_wrap)

        return empty_sheet


    def create_tag(self, excel_writer_obj_, sheet_name_, tag_ds_):

        # Get the xlsxwriter workbook and worksheet objects.
        workbook = excel_writer_obj_.book
        worksheet = excel_writer_obj_.sheets[sheet_name_]
        tag_format = workbook.add_format(tag_ds_['Format'])

        format_dict = {
            'bold': True,
            'text_wrap': False,
            'valign': 'top',
            'fg_color': '#252D76',
            'border': 0,
            'font_color': '#FFFFFF',
            'font_size': 11,
            'align': 'center'
        }
        cell_format = workbook.add_format(format_dict)

        # APPLY THE HEADER OF TABLE FORMATS HERE
        if sheet_name_ != 'Notes':
            f_merge = {'bold': True, 'fg_color': '#D9D9D9', 'border': 1}
            merge_format = workbook.add_format(f_merge)
            merge_format.set_align('center')
            merge_format.set_align('top')
            row = tag_ds_['ROW_POS']
            col = tag_ds_['COL_POS']
            merge_range = tag_ds_['MERGE_RANGE']

            if not merge_range == 0:
                worksheet.merge_range(first_row=row, last_row=row, first_col=col, last_col=col + merge_range,
                                      data=tag_ds_['CONTEXT'],
                                      cell_format=merge_format)
            if sheet_name_ == 'Interface Details':
                worksheet.write(row, col, tag_ds_['CONTEXT'], cell_format)
            else:
                worksheet.write(row, col, tag_ds_['CONTEXT'], tag_format)

        if sheet_name_ == 'Notes':
            row = tag_ds_['ROW_POS']
            col = tag_ds_['COL_POS']
            merge_range = tag_ds_['MERGE_RANGE']

            if not merge_range == 0:
                worksheet.merge_range(first_row=row, last_row=row, first_col=col, last_col=col + merge_range,
                                      data=tag_ds_['CONTEXT'],
                                      cell_format=tag_format)
            else:
                worksheet.write(row, col, tag_ds_['CONTEXT'], tag_format)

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

    def get_excel_output_file_path(self):
        """
        Used for getting the generated file path of excel
        :param run_id_: The run_id_ of the process
        :return: None
        """

        save_dir_ = self.validate_paths()

        dir_list = [struct for idx,struct in enumerate(save_dir_.split(os.sep)) if struct != '' ]

        dir_list.append(r"DB_and_App_Details.xlsx")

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
    FirstExcelReportGenerate().generate()