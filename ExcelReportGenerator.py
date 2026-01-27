import sys

import pandas as pd
from ast import literal_eval
from pathlib import Path
import os
from Utils import Postgres
import xlsxwriter
import Config
from Utils.DbUtils import DbUtils
from Queries import Assessment, Discovery


t1_length = 0
t2_length = 0
t3_length = 0
t4_length = 0
t5_length = 0
t6_length = 0
t9_length = 0
schema = ''
col_position = 0
logical_validation_exists = False
effort_sum = 0

class ExcelReportGenerator:

    __slots__ = 'logger'

    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('ExcelReportGenerator')

    def get_dataframe_tables(self, db_obj_, query_, run_id_):
        """Feffort
        Used to get the dataframe dataset table

        :param db_obj_: Used for connecting to the MySQL database
        :param query_: Used for getting the query information.
        :return:
        """

        # PREPARE THE QUERY HERE
        query_ = query_.replace('?', str(run_id_))

        #Object Lineage Sheet
        object_lineage = str(Config.ConfigCls().get_token('OBJECT_LINEAGE', 'ALL_REPORT_OBJECTS')).split(",")
        object_lineage_string = ','.join(f"'{item}'" for item in object_lineage)
        query_ = query_.replace(':object_lineage', str(object_lineage_string))

        # CREATE THE DATASET FOR THE QUERY
        return pd.read_sql(query_, db_obj_.conn)

    def create_excel_obj(self, save_dir_, run_id_):
        """

        :param save_dir_: Directory location to save the file.
        :param run_id_: the run_id of the file to be created.
        :return: Excel Object from pandas lib.
        """

        file_full_path = str(save_dir_) + os.sep + "DMAP_REPORT_" + run_id_ + ".xlsx"

        return pd.ExcelWriter(file_full_path)

    def get_report_type(self, db_obj_, run_id_):
        """
        Return the Ref. Tag for the user

        :param run_id_: Used for Referencing the contents based on the run_id
        :param db_obj_: Used for Database Connection
        :return: string reference for the excel configuration type
        """

        log_data = {"run_id": run_id_}

        self.logger.info("GETTING REPORT TYPES", extra={"data": ''})
        self.logger.debug("GETTING REPORT TYPES", extra={"data": log_data})

        # GET THE BASE QUERY
        my_query = Config.ConfigCls().get_token('EXCEL_REPORTS', 'GET_TYPE')

        # PREPARE THE QUERY
        my_query = db_obj_.sql_prepare(my_query, str(run_id_))

        log_data['query'] = my_query

        try:

            self.logger.info("EXECUTING QUERY", extra={"data": log_data})

            # EXECUTE THE CURSOR HERE
            db_obj_.cursor.execute(my_query)

            self.logger.info("EXECUTING QUERY", extra={"data": log_data})

            # GET THE RESULTS
            my_reference = db_obj_.cursor.fetchall()[0][0]

            self.logger.info("FETCHING RESULTS", extra={"data": log_data})

            log_data.pop('query')

            return Config.ConfigCls().get_token('EXCEL_REPORTS', my_reference)

        # INCASE OF EXCEPTIONS
        except Exception as e:

            log_data['error'] = e

            self.logger.error("QUERY EXECUTION ERROR", extra={"data": log_data})

            log_data.pop('error')

            exit()

    def get_report_list(self, db_obj_, report_type_, run_id_):
        """
        Return the Ref. Tag for the user

        :param run_id_: Used for Referencing the contents based on the run_id
        :param db_obj_: Used for MySQL Database Connection
        :parameter report_type_: Used for getting the type of report to be generated
        :return: string reference for the excel configuration type
        """

        log_data = {"run_id": run_id_}

        self.logger.info("GETTING REPORT LISTS", extra={"data": log_data})

        # GET THE BASE QUERY
        my_query = Config.ConfigCls().get_token('EXCEL_REPORTS', 'GET_REPORT_STAGE')

        # PREPARE THE QUERY
        my_query = db_obj_.sql_prepare(my_query, str(run_id_))

        log_data['query'] = my_query

        try:

            self.logger.debug("EXECUTING QUERY", extra={"data": log_data})

            # EXECUTE THE CURSOR HERE
            db_obj_.cursor.execute(my_query)

            self.logger.debug("FETCHING RESULTS", extra={"data": log_data})

            # GET THE RESULTS
            my_stage = db_obj_.cursor.fetchall()[0][0]

            if my_stage == 'NO_STAGE':

                log_data['STAGE'] = my_stage

                self.logger.error("PROCESS NOT REACHED REQUIRED STAGE", extra={"data": log_data})

                log_data.pop('STAGE')

                self.logger.error("NOT ENOUGH DATA TO GENERATE ANY REPORTS", extra={"data": log_data})

                exit()

            worksheets = list(Config.ConfigCls().get_token(report_type_, my_stage).split(','))

            # GET THE QUERY TO FETCH INTERNAL REPORTS TO BE HIDDEN FROM CLIENT
            my_query = Config.ConfigCls().get_token('EXCEL_REPORTS', 'GET_INTERNAL_REPORTS')

            log_data['query'] = my_query

            self.logger.debug("EXECUTING QUERY", extra={"data": log_data})

            # EXECUTE THE CURSOR HERE
            db_obj_.cursor.execute(my_query)

            self.logger.debug("FETCHING RESULTS", extra={"data": log_data})

            # GET THE RESULTS

            my_reference = db_obj_.cursor.fetchone()
            if my_reference is None:
                return worksheets

            if my_reference[0] != "Y":
                return worksheets

            if my_reference[1] == "":
                return worksheets

            if my_stage == "DISCOVERY_STAGE":
                return worksheets

            internal_ws = my_reference[1].split(',')
            worksheets.extend(internal_ws)
            return worksheets

        # INCASE OF EXCEPTIONS
        except Exception as e:

            log_data['ERROR'] = e

            self.logger.error("QUERY EXECUTION ERROR", extra={"data": log_data})

            log_data.pop('ERROR')

            exit()

    def create_table(self, db_obj_, excel_writer_obj_, sheet_name_, table_ref_, run_id_):
        global t1_length
        global t2_length
        global t3_length
        global t4_length
        global t5_length
        global t6_length
        global t9_length
        global schema
        global col_position
        global logical_validation_exists
        global effort_sum
        global get_source_db
        make_bold = False
        storage_length = 0
        code_length = 0
        special_obj_length = 0
        log_data = {"run_id": run_id_, "sheet_name" : sheet_name_, "table_references" : table_ref_}
        my_query = Config.ConfigCls().get_token('EXCEL_REPORTS', 'GET_REPORT_STAGE')

        # PREPARE THE QUERY
        my_query = db_obj_.sql_prepare(my_query, str(run_id_))
        db_obj_.cursor.execute(my_query)
        my_stage = db_obj_.cursor.fetchall()[0][0]
        db_obj_.cursor.execute(Assessment.get_source_db_type, {'?1': run_id_})
        get_source_db_ = db_obj_.cursor.fetchall()
        if get_source_db_:
            get_source_db = get_source_db_[0][0]
        else:
            get_source_db = 'Oracle'


        # GET THE TABLE CONFIGURATION USING TABLE REFERENCE
        table_configs_ = literal_eval(Config.ConfigCls().get_token(sheet_name_, table_ref_))
        
        if get_source_db.lower() == 'mssql' and table_ref_ == 'T1' and sheet_name_ == 'Data Type':
            table_configs_['QUERY'] = table_configs_['QUERY'].replace('Oracle' , get_source_db)

        if table_ref_ == 'Label':
            if sheet_name_ == 'Assessment Errors':
                specific_query = literal_eval(Config.ConfigCls().get_token('Assessment Errors', 'Label'))['QUERY']
                table_configs_['QUERY'] = specific_query
            else:
                common_query_replace = literal_eval(Config.ConfigCls().get_token('Common_label', 'Common_query'))[
                    'QUERY'].replace(':1', sheet_name_)
                table_configs_['QUERY'] = common_query_replace

        self.logger.debug("RETRIEVING DATAFRAME ", extra={"data": log_data})
        self.logger.info("RETRIEVING DATAFRAME ", extra={"data": ''})
        notes_query = Assessment.get_excel_tab
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(notes_query)
        query_notes = db_obj.cursor.fetchall()
        query = Assessment.get_selected_chatgpt_option
        # GET THE DATASET FROM MYSQL DATABASE
        dataset = None
        empty_sheets = []
        if sheet_name_ == 'Assessment Errors' and table_ref_ == 'T1':
            db_obj_.cursor.execute(query)
            selected_chatgpt_option = db_obj_.cursor.fetchone()
            if selected_chatgpt_option[0] == 'True':
                try:
                    dataset = self.get_dataframe_tables(db_obj_=db_obj_, query_=table_configs_['CHAT_GPT_QUERY'], run_id_=run_id_)
                except Exception as e:
                    self.logger.error(f"Failed to process worksheet: {sheet_name_} due to: {e}", extra={"data": str(e)})
            else:
                try:
                    dataset1 = self.get_dataframe_tables(db_obj_=db_obj_, query_=table_configs_['QUERY'], run_id_=run_id_)
                    # Step 2: to fetch the Package Synonym error if object_name not in db_objects
                    try:
                        dataset2 = self.get_dataframe_tables(db_obj_=db_obj_, query_=Assessment.get_synonym_errors,
                                                             run_id_=run_id_)
                        if not dataset2.empty:
                            dataset1 = pd.concat([dataset1, dataset2], ignore_index=True, sort=False)
                    except Exception as e:
                        self.logger.error( f"Failed to enrich data using get_synonym for sheet: {sheet_name_} due to: {e}", extra={"data": str(e)} )
                    dataset = dataset1
                except Exception as e:
                    self.logger.error(f"Failed to process worksheet: {sheet_name_} due to: {e}", extra={"data": str(e)})

        elif sheet_name_ == 'Notes Report' and table_ref_ == 'T1':
            first_elements = []
            second_elements = []
            max_value = 0
            if my_stage == 'ASSESSMENT_STAGE':
                max_value = 8
            elif my_stage == 'SCHEMA_MIGRATION_STAGE':
                max_value = 11
            elif my_stage == 'DATA_MIGRATION_STAGE':
                max_value = 13
            for tup in query_notes:
                if tup[2] <= max_value:
                    first_elements.append(tup[0])
                    second_elements.append(tup[1])
            try:
                dataset = pd.DataFrame({'Tab': first_elements, 'Description': second_elements})
            except Exception as e:
                self.logger.error(f"Failed to process worksheet: {sheet_name_} due to: {e}", extra={"data": str(e)})
        else:
            try:
                dataset = self.get_dataframe_tables(db_obj_=db_obj_, query_=table_configs_['QUERY'], run_id_=run_id_)
            except Exception as e:
                self.logger.error(f"Failed to process worksheet: {sheet_name_} due to: {e}", extra={"data": str(e)})
            if sheet_name_ == 'Data Validation' and table_ref_ in ['T3', 'T4', 'T5', 'T6'] and dataset.empty:
                dataset = pd.DataFrame()
        if dataset is None:
            empty_sheets = empty_sheets.append(sheet_name_)
        if dataset is not None:
            if sheet_name_ == 'Conversion Effort' and table_ref_ == 'T1':
                dataset.fillna(0, inplace=True)
                if len(dataset) > 0:
                    d1 = dataset.to_dict(orient='records')[0]
                    d2 = pd.DataFrame({"Effort": list(d1.keys()), "Person Hours": list(d1.values())})
                    effort_sum = sum(list(d1.values()))
                    effort_sum = sum(list(d1.values()))
                    dataset = d2
            if sheet_name_ == 'Conversion Effort' and table_ref_ == 'T2':
                print(dataset)
                dataset.fillna(0, inplace=True)
                if len(dataset) > 0:
                    dataset["Person Hours"] = pd.to_numeric(dataset["Person Hours"], errors='coerce').fillna(0)

                    total_effort = dataset["Person Hours"].sum()

                    total_row = {
                        "Effort for Special Feature": "Total Effort (hrs)",
                        "Occurrences": "",
                        "Person Hours": total_effort
                    }
                    dataset = pd.concat([dataset, pd.DataFrame([total_row])], ignore_index=True)

            if (sheet_name_ == 'Discovery Summary' and table_ref_ == 'T1') or (sheet_name_ == 'Assessment Summary' and table_ref_ == 'T1') or \
                    (sheet_name_ == 'Schema Validation' and table_ref_ == 'T1') or \
                    (sheet_name_ == 'Missing_Storage_Objects' and table_ref_ == 'T1') or (sheet_name_ == 'Missing_Code_Objects' and table_ref_ == 'T1') or \
                    (sheet_name_ == 'Conversion Errors' and table_ref_ == 'T1') or (sheet_name_ == 'Conversion Errors' and table_ref_ == 'T1') or \
                    (sheet_name_ == 'Err Cat Missing Errors' and table_ref_ == 'T2') or (sheet_name_ == 'Data Validation' and table_ref_ == 'T1') or \
                    (sheet_name_ == 'Functional Validation Summary' and table_ref_ == 'T1') or (sheet_name_ == 'Complexity Units' and table_ref_ == 'T2') or \
                    (sheet_name_ == 'Objects Lineage' and table_ref_ == 'T1') or (sheet_name_ == 'LOB' and table_ref_ == 'T1') or (sheet_name_ == 'Data Type' and table_ref_ == 'T2') or (sheet_name_ == 'Data Type' and table_ref_ == 'T1'):
                dataset.fillna(0, inplace=True)
                datalist = dataset.to_dict(orient='records')
            elif (sheet_name_ == 'Assessment Errors' and table_ref_ == 'T1'):
                dataset.fillna(' ', inplace=True)

            if (sheet_name_ == 'Discovery Summary' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Assessment Summary' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Assessment Errors' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Schema Validation' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Missing_Storage_Objects' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Missing_Code_Objects' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Conversion Errors' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Err Cat Missing Errors' and table_ref_ == 'T2') or \
                (sheet_name_ == 'Data Validation' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Functional Validation Summary' and table_ref_ == 'T1') or \
                    (sheet_name_ == 'Complexity Units' and table_ref_ == 'T2') or \
                    (sheet_name_ == 'Objects Lineage' and table_ref_ == 'T2') or (sheet_name_ == 'LOB' and table_ref_ == 'T1') or (sheet_name_ == 'Data Type' and table_ref_ == 'T2') or (sheet_name_ == 'Data Type' and table_ref_ == 'T1'):
                if sheet_name_ in ['Discovery Summary']:
                    list_of_all_object_type = dataset['Object Type'].tolist()
                    db_obj.cursor.execute(Discovery.get_all_objects_type)
                    all_object_types = db_obj.cursor.fetchall()
                    all_object_types = list(all_object_types)
                    all_object_types = [obj[0] for obj in all_object_types]
                    missing_storage_object_types = set(all_object_types) - set(list_of_all_object_type)
                    for obj_type in missing_storage_object_types:
                        new_row = {'Object Type': obj_type, 'Valid Objects': 0, 'Invalid Objects': 0,
                                   'Assessed Objects': 0,
                                   'Lines of Code': 0}
                        dataset = dataset.append(new_row, ignore_index=True)
                datalist = dataset.to_dict(orient='records')

                if len(datalist) > 0:
                    objects = DbUtils().separate_objects(datalist, run_id_, "discoverySummary")
                    sequenced_objects = DbUtils().object_type_sequence(objects.get('storage_objects'),
                                                                       objects.get('code_objects'), 'discoverySummary')
                    sequenced_objects['special_objects'] = objects.get('special_objects')
                    grand_total = None
                    if sheet_name_ in ['Discovery Summary', 'Assessment Summary']:
                        storage_length = len(sequenced_objects.get('storage_objects'))
                        code_length = len(sequenced_objects.get('code_objects'))
                        special_obj_length = len(sequenced_objects.get('special_objects'))
                        if storage_length > 0:
                            valid_objs = sum(d.get('Valid Objects', 0) for d in sequenced_objects.get('storage_objects'))
                            invalid_objs = sum(d.get('Invalid Objects', 0) for d in sequenced_objects.get('storage_objects'))
                            if sheet_name_ == 'Discovery Summary':
                                assessed_objs = sum(d.get('Assessed Objects', 0) for d in sequenced_objects.get('storage_objects'))
                                loc = sum(d.get('Lines of Code', 0) for d in sequenced_objects.get('storage_objects'))
                                sequenced_objects.get('storage_objects').append(
                                    {'Object Type': 'Total', 'Valid Objects': valid_objs, 'Invalid Objects': invalid_objs,
                                     'Assessed Objects': assessed_objs, 'Lines of Code': loc})
                            else:
                                total_objs = sum(d.get('Total Objects', 0) for d in sequenced_objects.get('storage_objects'))
                                converted = sum(d.get('Objects Automatically Converted', 0) for d in sequenced_objects.get('storage_objects'))
                                loc = sum(d.get('Lines of Code', 0) for d in sequenced_objects.get('storage_objects'))
                                sequenced_objects.get('storage_objects').append(
                                    {'Object Type': 'Total', 'Valid Objects': valid_objs, 'Invalid Objects': invalid_objs,
                                     'Total Objects': total_objs, 'Objects Automatically Converted': converted, 'Lines of Code': loc})

                            sequenced_objects.get('storage_objects').insert(
                                0, {'Object Type': 'Storage Objects'})
                            storage_length = storage_length+2
                        if code_length > 0:
                            valid_objs = sum(d.get('Valid Objects', 0) for d in sequenced_objects.get('code_objects'))
                            invalid_objs = sum(d.get('Invalid Objects', 0) for d in sequenced_objects.get('code_objects'))
                            if sheet_name_ == 'Discovery Summary':
                                assessed_objs = sum(d.get('Assessed Objects', 0) for d in sequenced_objects.get('code_objects'))
                                loc = sum(d.get('Lines of Code', 0) for d in sequenced_objects.get('code_objects'))
                                sequenced_objects.get('code_objects').append(
                                    {'Object Type': 'Total', 'Valid Objects': valid_objs, 'Invalid Objects': invalid_objs,
                                     'Assessed Objects': assessed_objs, 'Lines of Code': loc})
                            else:
                                total_objs = sum(d.get('Total Objects', 0) for d in sequenced_objects.get('code_objects'))
                                converted = sum(d.get('Objects Automatically Converted', 0) for d in sequenced_objects.get('code_objects'))
                                loc = sum(d.get('Lines of Code', 0) for d in sequenced_objects.get('code_objects'))
                                sequenced_objects.get('code_objects').append(
                                    {'Object Type': 'Total', 'Valid Objects': valid_objs, 'Invalid Objects': invalid_objs,
                                     'Total Objects': total_objs, 'Objects Automatically Converted': converted, 'Lines of Code': loc})

                            sequenced_objects.get('code_objects').insert(
                                0, {'Object Type': 'Code Objects'})
                            code_length = code_length+2
                        if storage_length > 0 or code_length > 0:# or special_obj_length > 0:
                            grand_list = []
                            make_bold = True
                            if storage_length > 0:
                                grand_list.append(sequenced_objects.get('storage_objects')[storage_length-1])
                            if code_length > 0:
                                grand_list.append(sequenced_objects.get('code_objects')[code_length-1])
                            '''
                            if special_obj_length > 0:
                                grand_list.append(sequenced_objects.get('special_objects')[special_obj_length-1])
                            '''
                            if len(grand_list) > 0:
                                valid_objs = sum(d.get('Valid Objects', 0) for d in grand_list)
                                invalid_objs = sum(d.get('Invalid Objects', 0) for d in grand_list)
                                if sheet_name_ == 'Discovery Summary':
                                    assessed_objs = sum(d.get('Assessed Objects', 0) for d in grand_list)
                                    loc = sum(d.get('Lines of Code', 0) for d in grand_list)

                                    grand_total = {'Object Type': 'Grand Total', 'Valid Objects': valid_objs,
                                         'Invalid Objects': invalid_objs,
                                         'Assessed Objects': assessed_objs, 'Lines of Code': loc}
                                else:
                                    total_objs = sum(d.get('Total Objects', 0) for d in grand_list)
                                    converted = sum(d.get('Objects Automatically Converted', 0) for d in grand_list)
                                    loc = sum(d.get('Lines of Code', 0) for d in grand_list)
                                    grand_total = {'Object Type': 'Grand Total', 'Valid Objects': valid_objs,
                                         'Invalid Objects': invalid_objs,
                                         'Total Objects': total_objs, 'Objects Automatically Converted': converted, 'Lines of Code': loc}

                    elif sheet_name_ in ['Schema Validation']:
                        storage_length = len(sequenced_objects.get('storage_objects'))
                        code_length = len(sequenced_objects.get('code_objects'))
                        special_obj_length = len(sequenced_objects.get('special_objects'))
                        if storage_length > 0:
                            valid_objs = sum(
                                d.get('Source Valid Count', 0) for d in sequenced_objects.get('storage_objects'))
                            invalid_objs = sum(
                                d.get('Source Invalid Count', 0) for d in sequenced_objects.get('storage_objects'))

                            source_objs = sum(d.get('Source Count', 0) for d in sequenced_objects.get('storage_objects'))
                            tcount = sum(d.get('Target Count', 0) for d in sequenced_objects.get('storage_objects'))

                            tnotcount = sum(
                                d.get('Target Not Converted Count', 0) for d in sequenced_objects.get('storage_objects'))
                            sequenced_objects.get('storage_objects').append(
                                {'Object Type': 'Total', 'Source Valid Count': valid_objs,
                                 'Source Invalid Count': invalid_objs,
                                 'Source Count': source_objs, 'Target Count': tcount,
                                 'Target Not Converted Count': tnotcount, 'Manually Validated': '', 'Status': '', 'Comments':''})

                            sequenced_objects.get('storage_objects').insert(
                                0, {'Object Type': 'Storage Objects'})
                            storage_length = storage_length + 2
                        if code_length > 0:
                            valid_objs = sum(
                                d.get('Source Valid Count', 0) for d in sequenced_objects.get('code_objects'))
                            invalid_objs = sum(
                                d.get('Source Invalid Count', 0) for d in sequenced_objects.get('code_objects'))

                            source_objs = sum(d.get('Source Count', 0) for d in sequenced_objects.get('code_objects'))
                            tcount = sum(d.get('Target Count', 0) for d in sequenced_objects.get('code_objects'))

                            tnotcount = sum(
                                d.get('Target Not Converted Count', 0) for d in sequenced_objects.get('code_objects'))
                            sequenced_objects.get('code_objects').append(
                                {'Object Type': 'Total', 'Source Valid Count': valid_objs,
                                 'Source Invalid Count': invalid_objs,
                                 'Source Count': source_objs, 'Target Count': tcount,
                                 'Target Not Converted Count': tnotcount,'Manually Validated': '', 'Status': '', 'Comments':''})

                            sequenced_objects.get('code_objects').insert(
                                0, {'Object Type': 'code Objects'})
                            code_length = code_length + 2
                        if special_obj_length > 0:
                            valid_objs = sum(
                                d.get('Source Valid Count', 0) for d in sequenced_objects.get('special_objects'))
                            invalid_objs = sum(
                                d.get('Source Invalid Count', 0) for d in sequenced_objects.get('special_objects'))

                            source_objs = sum(d.get('Source Count', 0) for d in sequenced_objects.get('special_objects'))
                            tcount = sum(d.get('Target Count', 0) for d in sequenced_objects.get('special_objects'))

                            tnotcount = sum(
                                d.get('Target Not Converted Count', 0) for d in sequenced_objects.get('special_objects'))
                            sequenced_objects.get('special_objects').append(
                                {'Object Type': 'Total', 'Source Valid Count': valid_objs,
                                 'Source Invalid Count': invalid_objs,
                                 'Source Count': source_objs, 'Target Count': tcount,
                                 'Target Not Converted Count': tnotcount, 'Manually Validated': '', 'Status': '', 'Comments':''})

                            sequenced_objects.get('special_objects').insert(
                                0, {'Object Type': 'Storage Objects'})
                            special_obj_length = special_obj_length + 2
                        if storage_length > 0 or code_length > 0 or special_obj_length > 0:
                            grand_list = []
                            make_bold = True
                            if storage_length > 0:
                                grand_list.append(sequenced_objects.get('storage_objects')[storage_length - 1])
                            if code_length > 0:
                                grand_list.append(sequenced_objects.get('code_objects')[code_length - 1])
                            if special_obj_length > 0:
                                grand_list.append(sequenced_objects.get('special_objects')[special_obj_length - 1])
                            if len(grand_list) > 0:
                                valid_objs = sum(d.get('Source Valid Count', 0) for d in grand_list)
                                invalid_objs = sum(d.get('Source Invalid Count', 0) for d in grand_list)
                                source_objs = sum(
                                    d.get('Source Count', 0) for d in grand_list)
                                tcount = sum(d.get('Target Count', 0) for d in grand_list)

                                tnotcount = sum(
                                    d.get('Target Not Converted Count', 0) for d in
                                    grand_list)

                                grand_total = {'Object Type': 'Grand Total', 'Source Valid Count': valid_objs,
                                               'Source Invalid Count': invalid_objs,
                                               'Source Count': source_objs, 'Target Count': tcount,
                                               'Target Not Converted Count': tnotcount, 'Manually Validated': '', 'Status': '', 'Comments':''}

                    elif sheet_name_ in ['Assessment Errors', 'Error_Details','Conversion Errors']:
                        storage_length = len(sequenced_objects.get('storage_objects'))
                        code_length = len(sequenced_objects.get('code_objects'))
                        special_obj_length = len(sequenced_objects.get('special_objects'))
                        if storage_length > 0:
                            sequenced_objects.get('storage_objects').insert(0, {'Object Type': 'Storage Objects'})
                            storage_length = storage_length + 1
                        if code_length > 0:
                            sequenced_objects.get('code_objects').insert(
                                0, {'Object Type': 'Code Objects'})
                            code_length = code_length + 1
                        if special_obj_length > 0:
                            sequenced_objects['special_objects'] = sorted(sequenced_objects.get('special_objects'),
                                                                          key=lambda i: i['Object Type'])
                            sequenced_objects.get('special_objects').insert(
                                0, {'Object Type': 'Special Objects'})
                            special_obj_length = special_obj_length + 1
                        if storage_length > 0 or code_length > 0 or special_obj_length > 0:
                            make_bold = True

                    if sheet_name_ == 'Discovery Summary':
                        objects = sequenced_objects.get('storage_objects')+sequenced_objects.get('code_objects')#+sequenced_objects.get('special_objects')

                    else:
                        objects = sequenced_objects.get('storage_objects') + sequenced_objects.get(
                            'code_objects')  +sequenced_objects.get('special_objects')
                    if grand_total:
                        objects.append(grand_total)
                    dataset = pd.DataFrame(objects)
            if sheet_name_ in ['Discovery Summary', 'Assessment Summary'] and table_ref_ == 'T1':
                db_obj_.cursor.execute(Assessment.get_object_type)
                object_types_from_db = db_obj_.cursor.fetchall()
                object_types_to_replace = [obj_type[0] for obj_type in object_types_from_db]
                for obj_type in object_types_to_replace:
                    mask = dataset['Object Type'] == obj_type
                    dataset.loc[mask, 'Lines of Code'] = dataset.loc[mask, 'Lines of Code'].replace(0, 'NA')

            dataset_length = len(dataset)

            if sheet_name_ == 'Data Validation' and table_ref_ in ['T3', 'T4', 'T5', 'T6'] and logical_validation_exists:

                table_configs_['COL_POS'] = col_position

            self.logger.debug("COMPLETED RETRIEVING DATAFRAME ", extra={"data": log_data})
            self.logger.info("COMPLETED RETRIEVING DATAFRAME ", extra={"data": ''})

            if sheet_name_ in ['Special Features']:
                print(dataset)
                if table_ref_ == 'T1':
                    t1_length = len(dataset.index) + 4 + 3
                elif table_ref_ == 'T2':
                    t2_length = t1_length + 3 + dataset_length
                    table_configs_['ROW_POS'] = t1_length + 2 + 3
                elif table_ref_ == 'T3':
                    t3_length = t2_length + 2 + dataset_length
                    table_configs_['ROW_POS'] = t2_length + 2 + 3

            if sheet_name_ in ['Synonym Details','Synonym DB Link Details','Synonym Dependency Details','Synonym Dep DB Link Details']:
                if table_ref_ == 'T1':
                    t1_length = len(dataset.index) + 7
                elif table_ref_ == 'T2':
                    t2_length = t1_length + 3 + dataset_length
                    table_configs_['ROW_POS'] = t1_length + 7

            if sheet_name_ in ['Discovery Summary']:
                if table_ref_ == 'T1':
                    t1_length = len(dataset.index) + 8 + 1
                elif table_ref_ == 'T2':
                    t2_length = t1_length + 4 + dataset_length
                    table_configs_['ROW_POS'] = t1_length + 2 + 3
                elif table_ref_ == 'T4':
                    t4_length = t2_length + 2 + dataset_length
                    table_configs_['ROW_POS'] = t2_length + 3 + 1
                elif table_ref_ == 'T5':
                    t5_length = t4_length + 2 + dataset_length
                    table_configs_['ROW_POS'] = t4_length + 5 + 1

            if sheet_name_ in ['Data Type']:
                if table_ref_ == 'T1':
                    t1_length = len(dataset.index) + 4 + 3
                elif table_ref_ == 'T2':
                    table_configs_['ROW_POS'] = t1_length + 2 + 3

            if sheet_name_ in ['Assessment Summary']:
                if table_ref_ == 'T1':
                    t1_length = len(dataset.index)+8+1
                elif table_ref_ == 'T2':
                    t2_length = t6_length+2+dataset_length
                    table_configs_['ROW_POS'] = t6_length+2+3
                elif table_ref_ == 'T6' :
                    t6_length = t1_length + 5 + dataset_length
                    table_configs_['ROW_POS'] = t1_length + 1 +4
                elif table_ref_ == 'T7' or table_ref_ == 'T8' :
                    table_configs_['ROW_POS'] = t1_length + 1 +4
                elif table_ref_ == 'T3':
                    t3_length = t2_length+2+dataset_length
                    table_configs_['ROW_POS'] = t2_length + 4+2
                elif table_ref_ == 'T5':
                    t5_length = t2_length + 5 + 3 + dataset_length
                    table_configs_['ROW_POS'] = t2_length + 5 + 3
                elif table_ref_ == 'T9':
                    table_configs_['ROW_POS'] = t5_length + 3
            if sheet_name_ == 'Conversion Effort' and table_ref_ == 'T2':
                    t2_length = len(dataset.index)+1+1
            # to remove trailing spaces and \n in code block column dataset
            if sheet_name_ in ['Varray', 'Nested Table', 'Associative Array', 'Dbms Stats', 'Save Exceptions', 'Oracle Hints', 'Goto', 'Execute Immediate','Pipelined Functions', 'Pivot or Unpivot', 'Dbms Stats Exc', 'Dbms Crypto', 'Bulk Collect','Advance Queue', 'MViews Refresh', 'Autonomous Transaction','Forall','DBMS_SQL','XML','JSON','UTL_HTTP','UTL_SMTP','DBMS_LOB','Oracle Dict Views Ref'] and table_ref_ == 'T1':
                dataset['Code Block'] = dataset['Code Block'].apply(lambda x: x.rstrip().replace('\n','').rstrip())

            if sheet_name_ == "Schema Validation" and table_ref_ == 'T1':
                cols = list(dataset.columns.tolist())
                cols.remove('Status')
                cols.insert(6, 'Status')
                dataset = dataset[cols]
                df = dataset.rename(columns={'Source Valid Count': 'Valid Source Count', 'Source Invalid Count': 'Invalid Source Count', 'Source Count': 'Total Source Count', 'Target Count': 'Fully Converted Count','Target Not Converted Count': 'Not Converted Count'})
                dataset = df

            if table_ref_ not in ['Label', 'Label1','Label_label','Label_label1']:
                # WRITE THE CONTENTS OF THE DATASET TO THE EXCEL
                dataset.to_excel(
                    excel_writer_obj_,
                    sheet_name=sheet_name_,
                    startrow=table_configs_['ROW_POS'],
                    startcol=table_configs_['COL_POS'],
                    index=False
                )

            self.logger.info("COMPLETED WRITING TO EXCEL ", extra={"data": ''})
            self.logger.debug("COMPLETED WRITING TO EXCEL ", extra={"data": log_data})

            # Get the xlsxwriter workbook and worksheet objects.
            workbook = excel_writer_obj_.book
            worksheet = excel_writer_obj_.sheets[sheet_name_]
            worksheet.hide_gridlines(2)
            assessment_wording = 'Temporary tables and temporary indexes in Oracle are designed for session-specific or transaction-specific use for holding intermediate results or temporary data for a specific scope, and they are automatically dropped at the end of the session or transaction.' \
                                 ' Consequently, schema conversion does not encompass these objects. However, the conversion process does address the migration of Global Temporary Tables (GTT) along with their associated indexes.'
            set_wrap = workbook.add_format({'bold': False, 'text_wrap': True, 'valign': 'top', 'border': 0})
            assessment_wording = assessment_wording.replace('Oracle', str(get_source_db))

            if sheet_name_ in ['Varray', 'Nested Table', 'Associative Array', 'Package Global Variables', 'Dbms Stats',
                               'Save Exceptions', 'Oracle Hints', 'Goto', 'Pipelined Functions', 'Pivot or Unpivot',
                               'Dbms Stats Exc', 'Dbms Crypto', 'Bulk Collect', 'Advance Queue', 'Histograms', 'MViews Refresh',
                               'Interval Partition', 'IOT', 'Autonomous Transaction', 'Bitmap Index', 'Forall',
                               'Reverse Key Index', 'Execute Immediate', 'DBMS_SQL','XML', 'JSON','External Tables','Embedded Sql','UTL_HTTP','UTL_SMTP','DBMS_LOB','Oracle Sys Dependency Obj', 'Nested Procedures & Functions'] and table_ref_ == 'T1':
                wrap_format = workbook.add_format({'valign': 'bottom'})

                for row_num in range(worksheet.dim_rowmax):
                    worksheet.set_row(row_num, height=15)
                worksheet.set_column('E:E', 40, wrap_format)
            if sheet_name_ in ['Discovery Summary', 'Assessment Summary','External Schema References','Objects Lineage']:
                worksheet.set_column(first_col=0, last_col=4, width=24)
                if sheet_name_ == 'Discovery Summary':
                    set_right_align = workbook.add_format({'align': 'right'})
                    worksheet.set_column(4, 4, 24, set_right_align)
                if sheet_name_ == 'Assessment Summary':
                    worksheet.set_column(first_col=5, last_col=5, width=24)
                if sheet_name_ == 'Assessment Summary' and table_ref_ == 'T1':
                    worksheet.merge_range(t1_length + 2, 0, t1_length + 2, 5, assessment_wording, set_wrap)
                    worksheet.set_row(t1_length + 2, 45)
                    set_right_align = workbook.add_format({'align': 'right'})
                    worksheet.set_column(5, 5, 24, set_right_align)
            if sheet_name_ in ['Execute Immediate']:
                worksheet.set_column('C:C', 35)
                worksheet.set_column('D:D', 35)

            if sheet_name_ in ['UTL_HTTP','UTL_SMTP','DBMS_LOB']:
                worksheet.set_column('B:B', 22)
                worksheet.set_column('C:C', 35)
                worksheet.set_column('D:D', 35)


            if sheet_name_ in ['Embedded Sql']:
                text_wrap = workbook.add_format({'text_wrap': True})
                worksheet.set_column(3, 3, 40, text_wrap)
                worksheet.set_column(4, 4, 40, text_wrap)

            if sheet_name_ in ['XML','JSON']:
                worksheet.set_column('C:C', 28)
                worksheet.set_column('D:D', 28)
                worksheet.set_column('E:E', 28)

            if sheet_name_ == 'Assessment Errors':
                worksheet.set_column(first_col=4, last_col=4, width=60)
                worksheet.set_column(first_col=6, last_col=6, width=20)
                worksheet.set_column(first_col=7, last_col=7, width=95)
                worksheet.set_column(first_col=8, last_col=8, width=90)
            text_wrap = workbook.add_format({'text_wrap': True, 'valign': 'bottom'})
            if sheet_name_ == 'Notes Report' and table_ref_ == 'T1':
                worksheet.name = 'Notes'
                set_bold = workbook.add_format({'bold': True, 'text_wrap': True, 'valign': 'top', 'border': 0})
                set_wrap = workbook.add_format({'bold': False, 'text_wrap': True, 'valign': 'top', 'border': 0})
                bold_format = workbook.add_format({'bold': True, 'text_wrap': True})
                cell_format = workbook.add_format({'border': 1, 'bold': False, 'text_wrap': True, 'valign': 'vcenter'})
                cell_format_bold = workbook.add_format({'border': 1, 'bold': True, 'text_wrap': True, 'valign': 'vcenter'})
                worksheet.set_column(0, 0, 22, bold_format)
                worksheet.set_column(1, 1, 85, text_wrap)
                worksheet.set_column(2, 2, 20)
                worksheet.set_column(3, 3, 25)
                worksheet.set_row(10, 45)
                confidential_text = 'CONFIDENTIAL AND PROPRIETARY INFORMATION.'
                info_text = ('The information contained in this report is confidential and proprietary to Newt Global and '
                             'is intended for the recipients use only. Information is derived based on inputs provided by '
                             'customer. For any questions, please contact at dmap@newtglobalcorp.com.')
                worksheet.merge_range(9, 1, 9, 3, 'Description')
                dataset['Description'] = dataset['Description'].str.replace('Oracle', str(get_source_db))

                if my_stage == 'ASSESSMENT_STAGE':
                    for row_number in range(11, 17):
                        worksheet.set_row(row_number, 35)
                    for i in range(len(dataset)):
                        worksheet.write(10 + i, table_configs_['COL_POS'], dataset['Tab'][i],cell_format_bold)
                        merge_start_col = table_configs_['COL_POS'] + 1
                        merge_end_col = merge_start_col + table_configs_['MERGE_RANGE']
                        worksheet.merge_range(10 + i,merge_start_col,10 + i,merge_end_col,dataset['Description'][i], cell_format)
                    worksheet.merge_range('A21:C21', confidential_text, set_bold)
                    worksheet.merge_range('A22:C22', info_text, set_wrap)
                    worksheet.set_row(21, 30)

                elif my_stage == 'SCHEMA_MIGRATION_STAGE':
                    for row_number in range(11, 20):
                        worksheet.set_row(row_number, 35)
                    for i in range(len(dataset)):
                        worksheet.write(10 + i, table_configs_['COL_POS'], dataset['Tab'][i],cell_format_bold)
                        worksheet.write(10 + i, table_configs_['COL_POS'], dataset['Tab'][i],set_bold)
                        merge_start_col = table_configs_['COL_POS'] + 1
                        merge_end_col = merge_start_col + table_configs_['MERGE_RANGE']
                        worksheet.merge_range(10 + i, merge_start_col, 10 + i, merge_end_col, dataset['Description'][i], cell_format)
                    worksheet.merge_range('A25:C25', confidential_text, set_bold)
                    worksheet.merge_range('A26:C26', info_text, set_wrap)
                    worksheet.set_row(25, 30)

                elif my_stage == 'DATA_MIGRATION_STAGE':
                    for row_number in range(11, 23):
                        worksheet.set_row(row_number, 35)
                    worksheet.set_row(26,30)
                    for i in range(len(dataset)):
                        worksheet.write(10 + i, table_configs_['COL_POS'], dataset['Tab'][i],cell_format_bold)
                        worksheet.write(10 + i, table_configs_['COL_POS'], dataset['Tab'][i],set_bold)
                        merge_start_col = table_configs_['COL_POS'] + 1
                        merge_end_col = merge_start_col + table_configs_['MERGE_RANGE']
                        worksheet.merge_range(10 + i, merge_start_col, 10 + i, merge_end_col, dataset['Description'][i], cell_format)
                    worksheet.merge_range('A26:C26', confidential_text, set_bold)
                    worksheet.merge_range('A27:C27', info_text, set_wrap)
            set_align = workbook.add_format({'valign': 'top', 'align': 'left'})
            set_align_right = workbook.add_format({'valign': 'top', 'align': 'right'})
            if sheet_name_ in ['Discovery Summary'] and table_ref_ == 'T1':
                worksheet.set_column('E:E',24, set_align)
            if sheet_name_ in ['Assessment Summary'] and table_ref_ == 'T1':
                worksheet.set_column('I:J', 21, set_align)
            if sheet_name_ == 'Data Type':
                if table_ref_ == 'T1':
                    worksheet.set_column('D:E', 24, set_align)
                elif table_ref_ == 'T2':
                    worksheet.set_column('D:E', 24, set_align_right)
            if sheet_name_ in ['Assessment Errors', 'Conversion Errors']:
                worksheet.set_column(first_col=0, last_col=1, width=24)
                worksheet.set_column(first_col=3, last_col=4, width=24)
                worksheet.set_column(first_col=2, last_col=2, width=15)
                worksheet.set_column(first_col=5, last_col=5, width=15)
                worksheet.set_column(first_col=6, last_col=6, width=20)
                worksheet.set_column(first_col=7, last_col=7, width=95)
                worksheet.set_column(first_col=8, last_col=8, width=90)

            if sheet_name_ in ['Objects Lineage']:
                wrap_format = workbook.add_format({'text_wrap': True})
                worksheet.set_column(first_col=0, last_col=2, width=24)
                worksheet.set_column(first_col=3, last_col=3, width=65, cell_format=wrap_format)
            if sheet_name_ in ['Schema Validation']:
                worksheet.set_column(first_col=0, last_col=0, width=24)
                worksheet.set_column(first_col=1, last_col=4, width=24)
                worksheet.set_column(first_col=5, last_col=7, width=12)
                worksheet.set_column(first_col=8, last_col=8, width=40)
            if sheet_name_ in ['Missing_Storage_Objects', 'Missing_Code_Objects']:
                worksheet.set_column(first_col=0, last_col=1, width=24)
                worksheet.set_column(first_col=2, last_col=3, width=24)

            if sheet_name_ in ['Err Cat Effort Analysis']:
                if table_ref_ == 'T1':
                    worksheet.set_column(first_col=0, last_col=0, width=24)
                    worksheet.set_column(first_col=1, last_col=5, width=18)
                if table_ref_ == 'T2':
                    worksheet.set_column(first_col=0, last_col=0, width=24)
                    worksheet.set_column(first_col=1, last_col=1, width=15)
                    worksheet.set_column(first_col=2, last_col=3, width=24)
                    worksheet.set_column(first_col=4, last_col=4, width=18)
                    worksheet.set_column(first_col=5, last_col=5, width=24)
                    worksheet.set_column(first_col=6, last_col=9, width=18)
                    worksheet.set_column(first_col=10, last_col=10, width=100)
            if sheet_name_ in ['Err Cat Missing Errors'] and table_ref_ == 'T2':
                wrap_format = workbook.add_format({'text_wrap': True})
                worksheet.set_column(first_col=0, last_col=0, width=24)
                worksheet.set_column(first_col=1, last_col=1, width=18)
                worksheet.set_column(first_col=2, last_col=2, width=30)
                worksheet.set_column(first_col=3, last_col=3, width=80, cell_format=wrap_format)
                worksheet.set_default_row(14.5)
            if sheet_name_ in ['LOB'] and table_ref_ == 'T1':
                worksheet.set_column(first_col=0, last_col=0, width=24)
                worksheet.set_column(first_col=1, last_col=1, width=18)
                worksheet.set_column(first_col=2, last_col=3, width=24)
            if sheet_name_ in ['Complexity Units'] and table_ref_ == 'T2':
                worksheet.set_column(first_col=0, last_col=0, width=24)
                worksheet.set_column(first_col=1, last_col=1, width=18)
                worksheet.set_column(first_col=2, last_col=3, width=24)
            if sheet_name_ in ['Data Validation', 'Functional Validation Summary'] and table_ref_ in ['T1', 'T2', 'T3', 'T4', 'T5', 'T6']:
                worksheet.set_column(first_col=0, last_col=3, width=24)
                worksheet.set_column(first_col=4, last_col=4, width=10)
                worksheet.set_column(first_col=5, last_col=6, width=20)
                worksheet.set_column(first_col=7, last_col=20, width=11)
                worksheet.set_column(first_col=2, last_col=4, width=24)

                for col in range(ord('G'), ord('S') + 1):
                    worksheet.set_column(f'{chr(col)}:{chr(col)}', 15)

            if sheet_name_ in ['Conversion Effort'] and table_ref_ == 'T1':
                worksheet.set_column(first_col=0, last_col=0, width=24)
                worksheet.set_column(first_col=1, last_col=4, width=24)
            if sheet_name_ in ['Special Features'] and table_ref_ == 'T1' or table_ref_ == 'T4':
                worksheet.set_column(first_col=0, last_col=0, width=24)
                worksheet.set_column(first_col=1, last_col=4, width=24)
                worksheet.set_column(4, 4, 18)
                worksheet.set_column(5, 5, 18)
                worksheet.set_column(7, 7, 18)
                worksheet.set_column(6, 6, 34)
                worksheet.set_column(8, 8, 34)

            if sheet_name_ in ['Synonym Details', 'Synonym DB Link Details', 'Synonym Dependency Details',
                               'Synonym Dep DB Link Details']:
                worksheet.set_column(first_col=0, last_col=8, width=26)

            if sheet_name_ in ['Schema Dependencies'] and table_ref_ == 'T1':
                worksheet.set_column(first_col=0, last_col=0, width=24)
                worksheet.set_column(first_col=1, last_col=1, width=44)
                worksheet.set_column(first_col=2, last_col=2, width=40)
                worksheet.set_column(first_col=3, last_col=4, width=24)
            bottom_align = workbook.add_format({'valign': 'bottom'})
            if sheet_name_ in ['Varray', 'Nested Table', 'Associative Array', 'Package Global Variables', 'Dbms Stats', 'Save Exceptions', 'Oracle Hints', 'Goto', 'Pipelined Functions', 'Pivot or Unpivot', 'Dbms Stats Exc', 'Dbms Crypto', 'Bulk Collect','Advance Queue',  'MViews Refresh', 'Interval Partition','IOT', 'Autonomous Transaction', 'Bitmap Index', 'Forall', 'Reverse Key Index','DBMS_SQL','XML','JSON','External Tables','Embedded Sql','UTL_HTTP','UTL_SMTP','DBMS_LOB','Oracle Dict Views Ref'] and table_ref_ == 'T1':
                worksheet.set_column(first_col=0, last_col=0, width=25)
                worksheet.set_column(first_col=1, last_col=2, width=30)
                worksheet.set_column(first_col=3, last_col=3, width=25, cell_format=bottom_align)
                worksheet.set_column(first_col=4, last_col=5, width=40, cell_format=bottom_align)
            if sheet_name_ in ['Histograms'] and table_ref_ == 'T1':
                worksheet.set_column(first_col=0, last_col=0, width=25)
                worksheet.set_column(first_col=1, last_col=2, width=30)
                worksheet.set_column(first_col=3, last_col=3, width=25)
                worksheet.set_column(first_col=4, last_col=5, width=20)
                worksheet.set_column(first_col=6, last_col=18, width=14)

            if sheet_name_ in ['Varray', 'Nested Table', 'Associative Array', 'Dbms Stats', 'Save Exceptions', 'Oracle Hints', 'Goto', 'Pipelined Functions', 'Pivot or Unpivot', 'Dbms Stats Exc', 'Dbms Crypto', 'Bulk Collect','Advance Queue', 'MViews Refresh', 'Autonomous Transaction','Forall','DBMS_SQL','XML','JSON','UTL_HTTP','UTL_SMTP','DBMS_LOB','Oracle Dict Views Ref'] and table_ref_ == 'T1':
                code_block_index = dataset.columns.get_loc('Code Block')
                if code_block_index:
                    worksheet.set_column(first_col=code_block_index, last_col=code_block_index, width=50, cell_format=text_wrap)
            if sheet_name_ in ['Data Type'] and table_ref_ == 'T1' or table_ref_ == 'T2' or table_ref_ == 'T3':
                worksheet.set_column(first_col=0, last_col=0, width=24)
                worksheet.set_column(first_col=1, last_col=4, width=24)
                worksheet.set_column(first_col=1, last_col=4, width=24)
                worksheet.set_column(first_col=1, last_col=4, width=24)
                worksheet.set_column(first_col=1, last_col=4, width=24)
                worksheet.set_column(first_col=6, last_col=7, width=25)
            if sheet_name_ in ['Compound Trigger'] and table_ref_ == 'T1':
                worksheet.set_column(first_col=0, last_col=4, width=20)
            if sheet_name_ in ['Execute Immediate'] and table_ref_ == 'T1':
                worksheet.set_column(first_col=0, last_col=2, width=25)
                worksheet.set_column(first_col=3, last_col=3, width=25,cell_format=bottom_align)
                worksheet.set_column(first_col=4, last_col=4, width=50)
                worksheet.set_column(first_col=5, last_col=5, width=21)
            if sheet_name_ in ['Nested Procedures & Functions'] and table_ref_ == 'T1':
                worksheet.set_column(first_col=0, last_col=1, width=35)
                worksheet.set_column(first_col=2, last_col=3, width=25, cell_format=bottom_align)
            if sheet_name_ in ['DB Link Dependent Objects'] and table_ref_ == 'T1':
                worksheet.set_column(first_col=0, last_col=3, width=25)
                worksheet.set_column(first_col=4, last_col=4, width=35)
                worksheet.set_column(first_col=5, last_col=5, width=25)
                worksheet.set_column(first_col=6, last_col=7, width=16)
                worksheet.set_column(first_col=8, last_col=8, width=30)
                worksheet.set_column(first_col=9, last_col=9, width=12)
                worksheet.set_column(first_col=1, last_col=1, width=30)

            if sheet_name_ in ['Oracle Sys Dependency Obj'] and table_ref_ == 'T1':
                worksheet.set_column(first_col=0, last_col=0, width=22)
                worksheet.set_column(first_col=1, last_col=1, width=38)
                worksheet.set_column(first_col=2, last_col=2, width=38)
                worksheet.set_column(first_col=3, last_col=3, width=35)
                worksheet.set_column(first_col=4, last_col=40, width=35)
                worksheet.set_column(first_col=4, last_col=40, width=30)

            if sheet_name_ in ['DB Job']:
                worksheet.set_column(first_col=0, last_col=0, width=24)
                worksheet.set_column(first_col=1, last_col=1, width=44)
                worksheet.set_column(first_col=2, last_col=2, width=40)
                worksheet.set_column(first_col=3, last_col=3, width=24)
                worksheet.set_column(first_col=4, last_col=4, width=18)
                worksheet.set_column(first_col=5, last_col=5, width=8)
                worksheet.set_column(first_col=6, last_col=6, width=18)
                worksheet.set_column(first_col=7, last_col=7, width=8)
                worksheet.set_column(first_col=8, last_col=8, width=18)
                worksheet.set_column(first_col=9, last_col=9, width=8)
                worksheet.set_column(first_col=10, last_col=11, width=10)
                worksheet.set_column(first_col=12, last_col=12, width=18)
                worksheet.set_column(first_col=13, last_col=13, width=9)
                worksheet.set_column(first_col=14, last_col=14, width=36)

            if sheet_name_ in ['DB Scheduler Job']:
                worksheet.set_column(first_col=0, last_col=0, width=24)
                worksheet.set_column(first_col=1, last_col=1, width=44)
                worksheet.set_column(first_col=2, last_col=2, width=40)
                worksheet.set_column(first_col=3, last_col=3, width=24)
                worksheet.set_column(first_col=4, last_col=40, width=15)

            if sheet_name_ =='Missing_Storage_Objects':
                worksheet.name = 'Missing Storage Objects'
            if sheet_name_ == 'Missing_Code_Objects':
                worksheet.name = 'Missing Code Objects'


            self.logger.debug("RETRIEVING HEADER FORMATS ", extra={"data": log_data})

            # APPLY THE HEADER OF TABLE FORMATS HERE
            header_text_format = workbook.add_format(table_configs_['header_format'])
            header_text_format.set_align('left')
            header_number_format = workbook.add_format(table_configs_['header_format'])
            header_number_format.set_align('Left')
            header_format = workbook.add_format(table_configs_['header_format'])
            column_format = workbook.add_format({'num_format': '0'})
            column_format.set_align('right')

            self.logger.debug("APPLYING HEADER FORMATS ", extra={"data": log_data})
            number_headers = table_configs_.get('numeric_fields')
            # ADD THE HEADER FORMATS HERE
            mode_format = workbook.add_format(
                {'bold': True, 'text_wrap': False, 'valign': 'center', 'fg_color': '#252D76', 'border': 1,
                 'font_color': '#FFFFFF', 'font_size': 12})
            mode_format.set_align('center')
            datalist = dataset.to_dict(orient='records')

            if table_ref_ not in ['Label', 'Label1','Label_label','Label_label1']:
                if sheet_name_ == 'Data Validation' and table_ref_ == 'T2':
                    if len(datalist) > 0:
                        logical_validation_exists = True
                        col_position = 7
                        for col_num, value in enumerate(dataset.columns.values):
                            worksheet.merge_range(table_configs_['ROW_POS'] - 1, table_configs_['COL_POS'] + col_num,
                                                  table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value,
                                                  header_format)
                elif sheet_name_ == 'Data Validation' and table_ref_ in ['T3', 'T4', 'T5', 'T6']:
                    if len(datalist) > 0 and logical_validation_exists:
                        worksheet.merge_range(table_configs_['ROW_POS'] - 1, table_configs_['COL_POS'],
                                              table_configs_['ROW_POS'] - 1, table_configs_['COL_POS'] + 2,
                                              table_configs_['tag_name'], mode_format)
                        for col_num, value in enumerate(dataset.columns.values):
                            if number_headers and value in number_headers:
                                worksheet.write(table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value,
                                                header_number_format)
                            else:
                                worksheet.write(table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value,
                                                header_text_format)
                        col_position = col_position + 3
                else:
                    if not (sheet_name_ == 'Data Validation' and table_ref_ in ['T3', 'T4', 'T5', 'T6']):
                        for col_num, value in enumerate(dataset.columns.values):
                            if number_headers and value in number_headers:
                                worksheet.write(table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value, header_number_format)
                            elif value in ['Line No']:
                                worksheet.write(table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value,
                                                header_number_format)
                                worksheet.set_column(table_configs_['COL_POS'] + col_num, table_configs_['COL_POS'] + col_num,
                                                     None,
                                                     column_format)
                                worksheet.set_column(first_col=2, last_col=2, width=20)
                            else:
                                worksheet.write(table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value, header_text_format)


            # ADD THE CONTENT FORMATS HERE
            cell_format = workbook.add_format()
            cell_format.set_align('right')
            cell_format.set_align('vcenter')

            cell_text_format = workbook.add_format()
            cell_text_format.set_align('left')
            cell_text_format.set_align('vcenter')

            total_cell_format = workbook.add_format({'bold': True})
            total_cell_format.set_align('right')
            total_cell_format.set_align('vcenter')

            total_text_format = workbook.add_format({'bold': True})
            total_text_format.set_align('left')
            total_text_format.set_align('vcenter')

            # FORMAT THE CELL CONTENTS HERE
            if table_ref_ not in ['Label', 'Label1','Label_label','Label_label1']:
                for row_index, row_values in dataset.iterrows():
                    if list(row_values)[0] in ['Total', 'Grand Total']:
                        cell_formatting = total_cell_format
                    else:
                        cell_formatting = cell_format

                    if sheet_name_ not in ['Assessment Errors', 'Conversion Errors']:
                        # FOR EACH COLUMN REWRITE THE VALUES WITH THE NEW FORMAT
                        for col_index, value in enumerate(list(row_values)):
                            # CHECK IF THE NUMBER IS A STRING OR A FLOAT NUMBER OR A Y/N Flag
                            if sheet_name_ != 'Err Cat Effort Analysis' or table_ref_ != 'T2' or col_index != 0:
                                if str(value).strip().isnumeric() or \
                                str(value).strip().replace('.', '', 1).isdigit():
                                    f_value = value
                                    worksheet.write(
                                        table_configs_['ROW_POS'] + 1 + row_index,
                                        table_configs_['COL_POS'] + col_index,
                                        f_value,
                                        cell_formatting
                                    )

                                if col_index == 0 and value in ['Total', 'Grand Total']:
                                    worksheet.write(
                                        table_configs_['ROW_POS'] + 1 + row_index,
                                        table_configs_['COL_POS'] + col_index,
                                        value,
                                        total_text_format
                                    )

            self.logger.debug("APPLIED HEADER FORMATS ", extra={"data": log_data})
            self.logger.info("APPLIED HEADER FORMATS ", extra={"data": ''})

            self.logger.debug("APPLYING BORDER FORMATS ", extra={"data": log_data})
            header_name_format = workbook.add_format(
                {'bottom': 1, 'top': 1, 'left': 1, 'right': 1, 'bold': True, 'text_wrap': False, 'valign': 'top',
                 'fg_color': '#252D76', 'font_color': '#FFFFFF', 'font_size': 12})
            plain_content_format = workbook.add_format(
                {'bottom': 1, 'top': 1, 'left': 1, 'right': 1, 'text_wrap': False, 'valign': 'top',
                 'font_size': 11})

            if sys.platform.startswith('win') and table_ref_ in ['Label', 'Label1']:
                row_num = 0
                label_values = dataset.values[0].tolist()
                for row_ptr, value in enumerate(dataset.columns.values):
                    if value == 'Run Date':
                        format = '%d-%b-%Y %H:%M:%S'
                        if label_values[row_ptr]:
                            formated_time = DbUtils().convert_timezone(label_values[row_ptr], format)
                        else:
                            formated_time = ''
                        worksheet.write(1 , 2, value, header_name_format)
                        worksheet.write(1 , 3, formated_time, plain_content_format)

                    else:

                        if value == 'Run ID':
                            worksheet.write(1 + row_num, 0, value, header_name_format)
                            worksheet.write(1 + row_num, 1, str(label_values[row_ptr]), plain_content_format)
                        else:
                            if value == 'Source Database' and get_source_db.lower() == 'oracle':
                                schema = str(label_values[row_ptr]).split('@')[0]
                            if value == 'Target Database': 
                                if get_source_db.lower() == 'mssql':
                                    schema = str(label_values[row_ptr]).split('.')[0]
                                if label_values[row_ptr] is None:
                                    label_values[row_ptr] = ''
                            worksheet.write(1+row_num, 0, value, header_name_format)
                            worksheet.merge_range(first_row=1 + row_num, last_row=1 + row_num,
                                                  first_col=1,
                                                  last_col=1 + 2,
                                                  data=str(label_values[row_ptr]),
                                                  cell_format=plain_content_format)
                        row_num += 1
            if not sys.platform.startswith('win') and table_ref_ in ['Label_label', 'Label_label1']:
                row_num = 0
                label_values = dataset.values[0].tolist()
                for row_ptr, value in enumerate(dataset.columns.values):
                    if value == 'Run Date':
                        format = '%d-%b-%Y %H:%M:%S'
                        if label_values[row_ptr]:
                            formated_time = DbUtils().convert_timezone(label_values[row_ptr], format)
                        else:
                            formated_time = ''

                        worksheet.write(1, 2, value, header_name_format)
                        worksheet.write(1, 3, formated_time, plain_content_format)
                    elif value == 'Run ID':
                        worksheet.write(1, 0, value, header_name_format)
                        worksheet.write(1, 1, str(label_values[row_ptr]), plain_content_format)
                        row_num += 1
                    elif value == 'Run Duration':
                        worksheet.write(row_num + 1, 0, value, header_name_format)
                        worksheet.write(row_num + 1, 1, str(label_values[row_ptr]), plain_content_format)
                        row_num += 1
                    elif value == 'DMAP Version':
                        worksheet.write(row_num, 2, value, header_name_format)
                        worksheet.write(row_num, 3, str(label_values[row_ptr]), plain_content_format)
                        row_num += 1
                    else:
                        if value == 'Source Database' and get_source_db.lower() == 'oracle':
                                schema = str(label_values[row_ptr]).split('@')[0]
                        if value == 'Target Database':
                            if get_source_db.lower() == 'mssql':
                                schema = str(label_values[row_ptr]).split('.')[0]
                            if label_values[row_ptr] is None:
                                label_values[row_ptr] = ''
                        worksheet.write(row_num, 0, value, header_name_format)
                        worksheet.merge_range(first_row=row_num, last_row=row_num,
                                              first_col=1,
                                              last_col=1 + 2,
                                              data=str(label_values[row_ptr]),
                                              cell_format=plain_content_format)
                        row_num += 1

            if sheet_name_ == 'Data Validation':
                format1 = workbook.add_format({'bg_color': 'red'})

                worksheet.conditional_format('D3:D10000', {'type': 'cell',
                                                    'criteria': 'equal to',
                                                    'value': '"Failed"',
                                                    'format': format1})
                worksheet.conditional_format('D3:D10000', {'type': 'cell',
                                                           'criteria': 'equal to',
                                                           'value': '"Failed"',
                                                           'format': format1})
                worksheet.conditional_format('J3:J10000', {'type': 'cell',
                                                           'criteria': 'equal to',
                                                           'value': '"Failed"',
                                                           'format': format1})
                worksheet.conditional_format('M3:M10000', {'type': 'cell',
                                                           'criteria': 'equal to',
                                                           'value': '"Failed"',
                                                           'format': format1})
                worksheet.conditional_format('P3:P10000', {'type': 'cell',
                                                           'criteria': 'equal to',
                                                           'value': '"Failed"',
                                                           'format': format1})
                worksheet.conditional_format('S3:S10000', {'type': 'cell',
                                                           'criteria': 'equal to',
                                                           'value': '"Failed"',
                                                           'format': format1})

            # ADD THE BORDER FORMATS HERE
            if table_configs_['border']:
                border_fmt = workbook.add_format({'bottom': 1, 'top': 1, 'left': 1, 'right': 1})

                log_data['border_format'] = border_fmt
                if not (dataset.empty and len(dataset.columns) == 0):
                    worksheet.conditional_format(
                        xlsxwriter.utility.xl_range(
                            table_configs_['ROW_POS'],
                            table_configs_['COL_POS'],
                            table_configs_['ROW_POS'] + len(dataset),
                            table_configs_['COL_POS'] + len(dataset.columns) -1
                        ),
                        {'type': 'no_errors', 'format': border_fmt}
                    )

                self.logger.info("APPLIED BORDER FORMATS ", extra={"data": ''})

                log_data.pop('border_format')
            if make_bold:
                merge_range = len(list(dataset.columns)) - 1
                f1 = {'bold': True, 'text_wrap': False, 'valign': 'top', 'fg_color': '#FAFAFA','border': 0}
                f = {'bold': True, 'fg_color': '#C5D9F1'}
                if sheet_name_ in ['Discovery Summary', 'Assessment Summary']:
                    format = f
                else:
                    format = f1
                if storage_length > 0:
                    tag = {'ROW_POS': table_configs_['ROW_POS']+1, 'COL_POS': 0, 'CONTEXT': 'Storage Objects',
                           'Format': format}
                    self.create_tag(excel_writer_obj_, sheet_name_, tag)
                    merge_format = workbook.add_format({'bold': True, 'fg_color': '#C5D9F1'})
                    worksheet.merge_range(table_configs_['ROW_POS'] + 1, 0,
                                          table_configs_['ROW_POS'] + 1, merge_range,
                                          'Storage Objects', merge_format)
                if code_length > 0:
                    tag = {'ROW_POS': table_configs_['ROW_POS']+1+storage_length, 'COL_POS': 0, 'CONTEXT': 'Code Objects',
                           'Format': format}
                    self.create_tag(excel_writer_obj_, sheet_name_, tag)
                    merge_format = workbook.add_format({'bold': True, 'fg_color': '#C5D9F1'})
                    worksheet.merge_range(table_configs_['ROW_POS'] + 1 + storage_length, 0,
                                          table_configs_['ROW_POS'] + 1 + storage_length, merge_range,
                                          'Code Objects', merge_format)

                if special_obj_length > 0 and get_source_db.lower() != 'mssql':
                    tag = {'ROW_POS': table_configs_['ROW_POS']+1+storage_length+code_length, 'COL_POS': 0,
                           'CONTEXT': 'Special Objects', 'Format': format}
                    self.create_tag(excel_writer_obj_, sheet_name_, tag)
                    merge_format = workbook.add_format({'bold': True, 'fg_color': '#C5D9F1'})
                    worksheet.merge_range(table_configs_['ROW_POS'] + 1 + storage_length+code_length, 0,
                                          table_configs_['ROW_POS'] + 1 + storage_length+code_length, merge_range,
                                          'Special Objects', merge_format)

            if sheet_name_ in ['Assessment Summary'] and table_ref_ in ['T7']:
                wrap_format = workbook.add_format({'text_wrap': True})
                worksheet.set_column(first_col=2, last_col=2, width=24, cell_format=wrap_format)

                for row_num in range(worksheet.dim_rowmax):
                    worksheet.set_row(row_num, height=15)

            if sheet_name_ in ['DB Link Dependent Objects'] and table_ref_ in ['T1']:
                wrap_format = workbook.add_format({'text_wrap': True})
                worksheet.set_column(first_col=8, last_col=8, width=30)

                for row_num in range(worksheet.dim_rowmax):
                    worksheet.set_row(row_num, height=15)
                worksheet.set_row(8, height=15)
                worksheet.set_row(4, height=15)
            if sheet_name_ in ['DBMS_SQL']:
                bottom_align_ = workbook.add_format({'text_wrap': True, 'valign': 'bottom'})
                worksheet.set_column(first_col=3, last_col=3, width=25, cell_format=bottom_align_)

        return empty_sheets
    def create_tag(self, excel_writer_obj_, sheet_name_, tag_ds_):

        # Get the xlsxwriter workbook and worksheet objects.
        workbook = excel_writer_obj_.book
        worksheet = excel_writer_obj_.sheets[sheet_name_]
        # APPLY THE HEADER OF TABLE FORMATS HERE
        tag_format = workbook.add_format(tag_ds_['Format'])
        if sheet_name_ in ['Discovery Summary']:
            if tag_ds_.get('TABLE') == 'T2':
                tag_ds_['ROW_POS'] = t1_length + 1 + 3
            elif tag_ds_.get('TABLE') == 'T4':
                tag_ds_['ROW_POS'] = t2_length + 2 + 1
            elif tag_ds_.get('TABLE') == 'T5':
                tag_ds_['ROW_POS'] = t4_length + 4 + 1
        tag_format = workbook.add_format(tag_ds_['Format'])

        if sheet_name_ in ['Data Type'] and  tag_ds_.get('TABLE') == 'T2':
            tag_ds_['ROW_POS'] = t1_length + 2 + 2
        if sheet_name_ in ['Conversion Effort'] and  tag_ds_.get('TABLE') == 'T2':
            tag_ds_['ROW_POS'] = tag_ds_['ROW_POS'] + t2_length + 2
        if sheet_name_ in ['Conversion Effort'] and tag_ds_['ROW_POS'] in [20] :
            tag_ds_['ROW_POS'] = tag_ds_['ROW_POS'] + t2_length + 1
            worksheet.merge_range(tag_ds_['ROW_POS'], 0, tag_ds_['ROW_POS'], 3, tag_ds_['CONTEXT'], tag_format)
            worksheet.set_row(tag_ds_['ROW_POS'], 50)
        if sheet_name_ in ['Synonym Details', 'Synonym DB Link Details', 'Synonym Dependency Details',
                           'Synonym Dep DB Link Details'] and  tag_ds_.get('TABLE') == 'T2':
            tag_ds_['ROW_POS'] = t1_length + 6

        if sheet_name_ in ['Assessment Summary']:
            if tag_ds_.get('TABLE') == 'T6':
                tag_ds_['ROW_POS'] = t1_length + 1+3
            if tag_ds_.get('TABLE') == 'T7':
                tag_ds_['ROW_POS'] = t1_length + 1+3
            if tag_ds_.get('TABLE') == 'T8':
                tag_ds_['ROW_POS'] = t1_length + 1+3
            elif tag_ds_.get('TABLE') == 'T2':
                tag_ds_['ROW_POS'] = t6_length + 2+2
            elif tag_ds_.get('TABLE') == 'T3':
                tag_ds_['ROW_POS'] = t2_length + 3+2
            elif tag_ds_.get('TABLE') == 'T5':
                tag_ds_['ROW_POS'] = t2_length + 3 + 4
            elif tag_ds_.get('TABLE') == 'T9':
                tag_ds_['ROW_POS'] = t5_length + 2


        if tag_ds_['ROW_POS'] == 0:
            tag_ds_['CONTEXT'] = schema+" "+tag_ds_['CONTEXT']
        bottom_align = workbook.add_format({'text_wrap':True, 'valign': 'bottom'})
        if sheet_name_ == 'Conversion Effort' and tag_ds_['ROW_POS'] in [8, 16,18, 20] :
            if tag_ds_['ROW_POS'] == 8:
                tag_ds_['CONTEXT'] = tag_ds_['CONTEXT'].replace('WORDS', str(schema))
                tag_ds_['CONTEXT'] = tag_ds_['CONTEXT'].replace('Oracle',str(get_source_db))
                tag_ds_['CONTEXT'] = tag_ds_['CONTEXT'].replace('998', str(round(effort_sum)))
            worksheet.merge_range(tag_ds_['ROW_POS'], 0, tag_ds_['ROW_POS'], 3, tag_ds_['CONTEXT'], tag_format)
            cell_width = 90 if tag_ds_['ROW_POS'] == 8 else 220
            worksheet.set_row(tag_ds_['ROW_POS'], cell_width)
            if tag_ds_['ROW_POS'] in [16,18]:
                worksheet.set_row(tag_ds_['ROW_POS'], 35)
        if sheet_name_ == 'Conversion Effort' and tag_ds_.get('TABLE') == 'T2':
            if tag_ds_['ROW_POS'] and tag_ds_.get('TABLE') == 'T2':
                tag_ds_['CONTEXT'] = tag_ds_['CONTEXT'].replace('Oracle', str(get_source_db))
            worksheet.merge_range(tag_ds_['ROW_POS'], 0, tag_ds_['ROW_POS'], 3, tag_ds_['CONTEXT'], tag_format)
            cell_width = 90 if tag_ds_['ROW_POS'] == 8 else 220
            worksheet.set_row(tag_ds_['ROW_POS'], cell_width)
        elif sheet_name_ == 'Functional Validation Summary' and tag_ds_['ROW_POS'] == 9:
            worksheet.merge_range(tag_ds_['ROW_POS'], 0, tag_ds_['ROW_POS'], 4, tag_ds_['CONTEXT'], tag_format)
            worksheet.set_row(tag_ds_['ROW_POS'], 110)
        elif sheet_name_ in ['Dbms Stats', 'Nested Procedures & Functions', 'Save Exceptions', 'Oracle Hints', 'Goto', 'Pivot or Unpivot', 'Dbms Stats Exc', 'Bulk Collect','Advance Queue', 'Histograms', 'Interval Partition', 'Autonomous Transaction', 'Bitmap Index', 'Forall' ] and tag_ds_['ROW_POS'] == 9:
            worksheet.merge_range(tag_ds_['ROW_POS'], 0, tag_ds_['ROW_POS'], 3, tag_ds_['CONTEXT'], tag_format)
            worksheet.set_row(tag_ds_['ROW_POS'], 45)
            worksheet.set_column(first_col=3, last_col=4, width=25, cell_format=bottom_align)
        elif sheet_name_ in ['Dbms Crypto', 'MViews Refresh', 'IOT','Varray', 'Nested Table', 'Associative Array', 'Reverse Key Index','Execute Immediate','DBMS_SQL','XML','JSON','External Tables' ,'Embedded Sql','UTL_HTTP','UTL_SMTP','DBMS_LOB','Oracle Dict Views Ref'] and tag_ds_['ROW_POS'] == 9:
            worksheet.merge_range(tag_ds_['ROW_POS'], 0, tag_ds_['ROW_POS'], 3, tag_ds_['CONTEXT'], tag_format)
            worksheet.set_row(tag_ds_['ROW_POS'], 75)
            worksheet.set_column(first_col=3, last_col=4, width=25, cell_format=bottom_align)
        elif sheet_name_ in ['Pipelined Functions','DB Link Dependent Objects','Oracle Sys Dependency Obj'] and tag_ds_['ROW_POS'] == 9:
            worksheet.merge_range(tag_ds_['ROW_POS'], 0, tag_ds_['ROW_POS'], 3, tag_ds_['CONTEXT'], tag_format)
            worksheet.set_row(tag_ds_['ROW_POS'], 90)
            worksheet.set_column(first_col=3, last_col=4, width=25, cell_format=bottom_align)
        elif sheet_name_ == 'Package Global Variables' and tag_ds_['ROW_POS'] == 9:
            worksheet.merge_range(tag_ds_['ROW_POS'], 0, tag_ds_['ROW_POS'], 3, tag_ds_['CONTEXT'], tag_format)
            worksheet.set_row(tag_ds_['ROW_POS'], 100)
        elif sheet_name_ == 'JSON' and tag_ds_['ROW_POS'] == 9:
            worksheet.merge_range(tag_ds_['ROW_POS'], 0, tag_ds_['ROW_POS'], 3, tag_ds_['CONTEXT'], tag_format)
            worksheet.set_row(tag_ds_['ROW_POS'], 80)
        elif sheet_name_ == 'DBMS_SQL' and tag_ds_['ROW_POS'] == 9:
            worksheet.merge_range(tag_ds_['ROW_POS'], 0, tag_ds_['ROW_POS'], 3, tag_ds_['CONTEXT'], tag_format)
            worksheet.set_row(tag_ds_['ROW_POS'], 50)
        else:
            worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)

    def process_worksheet(self, db_obj_, sheet_name_, excel_writer_obj_, run_id_, source_db_type):
        """
        Used for processing and creating a worksheet in the workbook

        :param db_obj_: contains the mysql database object
        :param sheet_name_: contains the name of worksheet name
        :param excel_writer_obj_: contains excel object for excel operations
        :return: None
        """

        log_data = {"run_id": run_id_, "sheet_name" : sheet_name_}

        logical_validation = False
        table_list = Config.ConfigCls().get_token(sheet_name_, 'TABLES').split(",")
        if sheet_name_ == 'Data Validation' and 'T2' in table_list:
            q = "select distinct table_name as \"Table\", column_name as \"Column\" from dmap.data_logical_validation WHERE RUN_ID='?' order by table_name, column_name;"
            dataset = None
            try:
                dataset = self.get_dataframe_tables(db_obj_=db_obj_, query_=q, run_id_=run_id_)
            except Exception as e:
                self.logger.error(f"Failed to process worksheet: {sheet_name_} due to: {e}", extra={"data": str(e)})
            if len(dataset) > 0:
                logical_validation = True
            else:
                table_list.remove('T2')
                table_list.remove('T3')
                table_list.remove('T4')
                table_list.remove('T5')
                table_list.remove('T6')

        result = []
        # GET THE LIST OF THE TABLES FOR THE WORKSHEET
        for table_idx, table_ref in enumerate(table_list):

            log_data['table_references'] = table_ref

            self.logger.debug("GENERATING TABLES WITH REFERENCES", extra={"data": log_data})
            self.logger.info("GENERATING TABLES WITH REFERENCES", extra={"data": ''})

            # USED FOR CREATING THE TABLE INFORMATION
            result = self.create_table(
                db_obj_=db_obj_,
                excel_writer_obj_=excel_writer_obj_,
                sheet_name_=sheet_name_,
                table_ref_=table_ref,
                run_id_=run_id_
            )

            self.logger.info("COMPLETED GENERATING TABLES WITH REFERENCES", extra={"data": ''})

            log_data.pop('table_references')

        self.logger.debug("GENERATING TAGS FOR TABLES", extra={"data": log_data})

        if sheet_name_ not in result:
            # GET THE LIST OF TAGS TO BE CREATED
            tags_list = literal_eval(Config.ConfigCls().get_token(sheet_name_, 'TAGS'))
            if sheet_name_ == 'Data Validation' and logical_validation == False:
                    tags_list.pop()
            # CREATE TAGS FOR EACH SHEET
            for tag_ds in tags_list:
                if tag_ds['ROW_POS'] == 18 and source_db_type.lower() == 'mssql':
                    tag_ds['CONTEXT'] = tag_ds['CONTEXT'].replace('Oracle', str(source_db_type))
                
                log_data['tag_ds'] = tag_ds

                self.logger.debug("GENERATING TAGS FOR WORKSHEET", extra={"data": log_data})

                self.create_tag(excel_writer_obj_=excel_writer_obj_, sheet_name_=sheet_name_, tag_ds_=tag_ds)

                self.logger.info("GENERATED TAGS FOR TABLES", extra={"data": ''})

                log_data.pop('tag_ds')

    def validate_paths(self):

        # GET THE SAVE DIRECTORY FOR THE REPORTS
        project_path = str(Path(__file__).parent)

        # GET THE SAVE DIRECTORY NAME
        save_dir_name = str(Config.ConfigCls().get_token('EXCEL_REPORTS', 'SAVE_DIR'))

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

    def generate(self, run_id_):

        log_data = {"run_id": run_id_}
        # CREATE DIRECTORY IF NOT EXISTS AND RETURNS FULL PATH

        self.logger.debug("VALIDATING REPORT PATH", extra={"data": log_data})

        full_path = self.validate_paths()

        log_data['report_dir'] = full_path

        self.logger.info("COMPLETED VALIDATING REPORT PATH", extra={"data": ''})

        self.logger.debug("CREATING EXCEL FILE", extra={"data": log_data})

        # CREATE THE EXCEL OBJECT HERE
        excel_writer_obj = self.create_excel_obj(save_dir_=full_path, run_id_=run_id_)

        self.logger.info("COMPLETED CREATING EXCEL FILE", extra={"data": ''})

        # CREATE MYSQL OBJECT
        db_obj = Postgres.PostgresCls()

        # CONNECT TO THE MYSQL DATABASE
        db_obj.db_connect()
        
        db_obj.cursor.execute(Assessment.get_source_db_type, {'?1': run_id_})
        source_db_type = db_obj.cursor.fetchone()

        # GET THE TYPE OF REPORT TO BE GENERATED
        report_type = self.get_report_type(db_obj_=db_obj, run_id_=run_id_)

        log_data['REPORT_TYPE'] = report_type

        self.logger.debug("COMPLETED RETRIEVING REPORT TYPE", extra={"data": log_data})

        log_data.pop('REPORT_TYPE')

        self.logger.debug("RETRIEVING REPORTS LIST", extra={"data": log_data})

        # GET THE STAGE OF MIGRATION TO GENERATE SUITABLE REPORT
        worksheet_lists = self.get_report_list(db_obj_=db_obj, report_type_=report_type, run_id_=run_id_)

        parameter_execute_status_query = "select count(object_execution_status) from dmap.parameter_execution;"
        db_obj.cursor.execute(parameter_execute_status_query)
        result = db_obj.cursor.fetchone()
        db_obj.cursor.execute(Assessment.get_feature_name, {'?1': run_id_})
        get_feature_details = db_obj.cursor.fetchall()
        worksheet_lists = worksheet_lists + list([item[0] for item in get_feature_details]) if get_feature_details else worksheet_lists
        db_obj.cursor.execute(Assessment.get_db_link_feature_name, {'?1': run_id_})
        get_db_link_feature_details = db_obj.cursor.fetchall()
        if get_db_link_feature_details:
            worksheet_lists.append('DB Link Dependent Objects')

        db_obj.cursor.execute(Assessment.get_sys_dep_obj, {'?1': run_id_})
        get_oracl_sys_dep_obj_details = db_obj.cursor.fetchall()
        if get_oracl_sys_dep_obj_details[0][0] != 0:
            worksheet_lists.append('Oracle Sys Dependency Obj')

        db_obj.cursor.execute(Assessment.get_nested_proc, {'?1': run_id_})
        get_nested_proc_count = db_obj.cursor.fetchall()
        if get_nested_proc_count[0][0] != 0:
            worksheet_lists.append('Nested Procedures & Functions')

        db_obj.cursor.execute(Assessment.get_db_scheduler_job_feature_name, {'?1': run_id_})
        get_db_scheduler_job_feature_details = db_obj.cursor.fetchall()
        if get_db_scheduler_job_feature_details[0][0] != 0:
            worksheet_lists.append('DB Scheduler Job')

        db_obj.cursor.execute(Assessment.get_db_job_feature_name, {'?1': run_id_})
        get_db_job_feature_details = db_obj.cursor.fetchall()
        if get_db_job_feature_details[0][0] != 0:
            worksheet_lists.append('DB Job')

        db_obj.cursor.execute(Assessment.get_histogram_feature_name, {'?1': run_id_})
        get_histogram_feature_details = db_obj.cursor.fetchall()
        if get_histogram_feature_details and get_histogram_feature_details[0][0] != 0:
            worksheet_lists.append('Histograms')

        db_obj.cursor.execute(Assessment.get_synonym_details_feature_name, {'?1': run_id_})
        synonym_details_feature_name = db_obj.cursor.fetchall()
        if synonym_details_feature_name[0][0] != 0:
            worksheet_lists.append('Synonym Details')

        db_obj.cursor.execute(Assessment.get_dep_synonym_details_feature_name, {'?1': run_id_})
        dep_synonym_details_feature_name = db_obj.cursor.fetchall()
        if dep_synonym_details_feature_name[0][0] != 0:
            worksheet_lists.append('Synonym Dependency Details')

        db_obj.cursor.execute(Assessment.get_synonym_details_db_link_feature_name, {'?1': run_id_})
        synonym_db_link_details_feature_name = db_obj.cursor.fetchall()
        if synonym_db_link_details_feature_name[0][0] != 0:
            worksheet_lists.append('Synonym DB Link Details')

        db_obj.cursor.execute(Assessment.get_dep_synonym_db_link_details_feature_name, {'?1': run_id_})
        dep_synonym_db_link_details_feature_name = db_obj.cursor.fetchall()
        if dep_synonym_db_link_details_feature_name[0][0] != 0:
            worksheet_lists.append('Synonym Dep DB Link Details')

        db_obj.cursor.execute(Assessment.get_external_tab_name, {'?1': run_id_})
        get_external_table_details = db_obj.cursor.fetchall()
        worksheet_lists = worksheet_lists + list([item[0] for item in get_external_table_details]) if get_external_table_details else worksheet_lists

        db_obj.cursor.execute(Assessment.get_embedded_sql_name, {'?1': run_id_})
        get_embedded_sql_details = db_obj.cursor.fetchall()
        worksheet_lists = worksheet_lists + list(
            [item[0] for item in get_embedded_sql_details]) if get_embedded_sql_details else worksheet_lists

        if result[0] == 0 and 'Functional Validation Summary' in worksheet_lists:
                worksheet_lists.remove('Functional Validation Summary')

        log_data['worksheet_list'] = worksheet_lists

        self.logger.info("COMPLETED RETRIEVING REPORTS LIST", extra={"data": ''})
        self.logger.debug("COMPLETED RETRIEVING REPORTS LIST", extra={"data": log_data})
        log_data.pop('worksheet_list')
        # GENERATE THE WORKSHEETS FOR THE FILE
        for worksheet in worksheet_lists:
            if worksheet in ['Special Features','Objects Lineage'] and source_db_type[0].lower() == 'mssql':
                continue

            log_data['worksheet'] = worksheet

            self.logger.debug("PREPARING WORKSHEET", extra={"data": log_data})

            self.process_worksheet(
                db_obj_=db_obj,
                sheet_name_=worksheet,
                excel_writer_obj_=excel_writer_obj,
                run_id_=run_id_,
                source_db_type=source_db_type[0]
            )

            self.logger.debug("COMPLETED PREPARING WORKSHEET", extra={"data": log_data})

            log_data.pop('worksheet')

        # DISCONNECT TO THE MYSQL DATABASE
        db_obj.db_disconnect()

        # SAVE THE FILE
        excel_writer_obj.save()

        self.logger.info("COMPLETED SAVING EXCEL FILE", extra={"data": ''})

        # CLOSE THE FILE
        excel_writer_obj.close()

        self.logger.info("COMPLETED CLOSING EXCEL FILE", extra={"data": ''})

    def get_excel_output_file_path(self, run_id_):
        """
        Used for getting the generated file path of excel
        :param run_id_: The run_id_ of the process
        :return: None
        """

        save_dir_ = self.validate_paths()

        dir_list = [struct for idx,struct in enumerate(save_dir_.split(os.sep)) if struct != '' ]

        dir_list.append(r"DMAP_REPORT_" + run_id_ + ".xlsx")

        return os.sep.join(dir_list)


class ExcelReportGeneratorMssql:

    __slots__ = 'logger'

    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('ExcelReportGenerator')

    def get_dataframe_tables(self, db_obj_, query_, run_id_):
        """
        Used to get the dataframe dataset table

        :param db_obj_: Used for connecting to the MySQL database
        :param query_: Used for getting the query information.
        :return:
        """

        # PREPARE THE QUERY HERE
        query_ = query_.replace('?', str(run_id_)).replace('inner join','left join')

        # CREATE THE DATASET FOR THE QUERY
        return pd.read_sql(query_, db_obj_.conn)

    def create_excel_obj(self, save_dir_, run_id_):
        """

        :param save_dir_: Directory location to save the file.
        :param run_id_: the run_id of the file to be created.
        :return: Excel Object from pandas lib.
        """

        file_full_path = str(save_dir_) + os.sep + "DMAP_REPORT_" + run_id_ + ".xlsx"

        return pd.ExcelWriter(file_full_path)

    def get_report_type(self, db_obj_, run_id_):
        """
        Return the Ref. Tag for the user

        :param run_id_: Used for Referencing the contents based on the run_id
        :param db_obj_: Used for Database Connection
        :return: string reference for the excel configuration type
        """

        log_data = {"run_id": run_id_}

        self.logger.info("GETTING REPORT TYPES", extra={"data": ''})
        self.logger.debug("GETTING REPORT TYPES", extra={"data": log_data})

        # GET THE BASE QUERY
        my_query = Config.ConfigCls().get_token('EXCEL_REPORTS', 'GET_TYPE')

        # PREPARE THE QUERY
        my_query = db_obj_.sql_prepare(my_query, str(run_id_))

        log_data['query'] = my_query

        try:

            # self.logger.info("EXECUTING QUERY", extra={"data": log_data})
            # New comment happen

            # EXECUTE THE CURSOR HERE
            db_obj_.cursor.execute(my_query)

            # self.logger.info("EXECUTING QUERY", extra={"data": log_data})

            # GET THE RESULTS
            my_reference = db_obj_.cursor.fetchall()[0][0]

            # self.logger.info("FETCHING RESULTS", extra={"data": log_data})

            log_data.pop('query')

            return Config.ConfigCls().get_token('EXCEL_REPORTS', my_reference)

        # INCASE OF EXCEPTIONS
        except Exception as e:

            log_data['error'] = e

            self.logger.error("QUERY EXECUTION ERROR", extra={"data": log_data})

            log_data.pop('error')

            exit()

    def get_report_list(self, db_obj_, report_type_, run_id_, source_db_type):
        """
        Return the Ref. Tag for the user

        :param run_id_: Used for Referencing the contents based on the run_id
        :param db_obj_: Used for MySQL Database Connection
        :parameter report_type_: Used for getting the type of report to be generated
        :return: string reference for the excel configuration type
        """

        log_data = {"run_id": run_id_}

        self.logger.info("GETTING REPORT LISTS", extra={"data": log_data})

        # GET THE BASE QUERY
        my_query = Config.ConfigCls().get_token('EXCEL_REPORTS', 'GET_REPORT_STAGE')

        # PREPARE THE QUERY
        my_query = db_obj_.sql_prepare(my_query, str(run_id_))

        log_data['query'] = my_query

        try:

            self.logger.debug("EXECUTING QUERY", extra={"data": log_data})

            # EXECUTE THE CURSOR HERE
            db_obj_.cursor.execute(my_query)

            self.logger.debug("FETCHING RESULTS", extra={"data": log_data})

            # GET THE RESULTS
            my_stage = db_obj_.cursor.fetchall()[0][0]

            if my_stage == 'NO_STAGE':

                log_data['STAGE'] = my_stage

                self.logger.error("PROCESS NOT REACHED REQUIRED STAGE", extra={"data": log_data})

                log_data.pop('STAGE')

                self.logger.error("NOT ENOUGH DATA TO GENERATE ANY REPORTS", extra={"data": log_data})

                exit()

            worksheets = list(Config.ConfigCls().get_token(report_type_, my_stage).split(','))

            # GET THE QUERY TO FETCH INTERNAL REPORTS TO BE HIDDEN FROM CLIENT
            my_query = Config.ConfigCls().get_token('EXCEL_REPORTS', 'GET_INTERNAL_REPORTS')

            log_data['query'] = my_query

            self.logger.debug("EXECUTING QUERY", extra={"data": log_data})

            # EXECUTE THE CURSOR HERE
            db_obj_.cursor.execute(my_query)

            self.logger.debug("FETCHING RESULTS", extra={"data": log_data})

            # GET THE RESULTS

            my_reference = db_obj_.cursor.fetchone()
            if my_reference is None:
                return worksheets

            if my_reference[0] != "Y":
                return worksheets

            if my_reference[1] == "":
                return worksheets

            if my_stage == "DISCOVERY_STAGE":
                return worksheets

            internal_ws = my_reference[1].split(',')
            worksheets.extend(internal_ws)
            if source_db_type.lower() == 'mssql':
                worksheets.remove('Special Features')
            return worksheets

        # INCASE OF EXCEPTIONS
        except Exception as e:

            log_data['ERROR'] = e

            self.logger.error("QUERY EXECUTION ERROR", extra={"data": log_data})

            log_data.pop('ERROR')

            exit()

    def create_table(self, db_obj_, excel_writer_obj_, sheet_name_, table_ref_, run_id_):
        global t1_length
        global t2_length
        global t3_length
        global t4_length
        global t5_length
        global schema
        global col_position
        global logical_validation_exists
        global effort_sum
        increase_col_num = False
        make_bold = False
        storage_length = 0
        code_length = 0
        special_obj_length = 0
        log_data = {"run_id": run_id_, "sheet_name" : sheet_name_, "table_references" : table_ref_}

        # GET THE TABLE CONFIGURATION USING TABLE REFERENCE
        table_configs_ = literal_eval(Config.ConfigCls().get_token(sheet_name_, table_ref_))
        self.logger.debug("RETRIEVING DATAFRAME ", extra={"data": log_data})
        self.logger.info("RETRIEVING DATAFRAME ", extra={"data": ''})
        query = Assessment.get_selected_chatgpt_option
        # GET THE DATASET FROM MYSQL DATABASE

        if sheet_name_ == 'Assessment Errors' and table_ref_ == 'T1':

            db_obj_.cursor.execute(query)
            selected_chatgpt_option = db_obj_.cursor.fetchone()
            if selected_chatgpt_option[0] == 'True':
                dataset = self.get_dataframe_tables(db_obj_=db_obj_, query_=table_configs_['CHAT_GPT_QUERY'], run_id_=run_id_)
            else:
                dataset = self.get_dataframe_tables(db_obj_=db_obj_, query_=table_configs_['QUERY'], run_id_=run_id_)
        else:
            dataset = self.get_dataframe_tables(db_obj_=db_obj_, query_=table_configs_['QUERY'], run_id_=run_id_)
        if sheet_name_ == 'Conversion Effort' and table_ref_ == 'T1':
            dataset.fillna(0, inplace=True)
            if len(dataset) > 0:
                d1 = dataset.to_dict(orient='records')[0]
                d2 = pd.DataFrame({"Effort": list(d1.keys()), "Person Hours": list(d1.values())})
                effort_sum = sum(list(d1.values()))
                effort_sum = sum(list(d1.values()))
                dataset = d2
        if (sheet_name_ == 'Discovery Summary' and table_ref_ == 'T1') or (sheet_name_ == 'Assessment Summary' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Schema Validation' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Missing_Storage_Objects' and table_ref_ == 'T1') or (sheet_name_ == 'Missing_Code_Objects' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Conversion Errors' and table_ref_ == 'T1') or (sheet_name_ == 'Conversion Errors' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Err Cat Missing Errors' and table_ref_ == 'T2') or (sheet_name_ == 'Data Validation' and table_ref_ == 'T1') or \
                (sheet_name_ == 'FunctionalValidation Summary' and table_ref_ == 'T1') or (sheet_name_ == 'Complexity Units' and table_ref_ == 'T2'):
            dataset.fillna(0, inplace=True)
            datalist = dataset.to_dict(orient='records')
        elif (sheet_name_ == 'Assessment Errors' and table_ref_ == 'T1'):
            dataset.fillna(' ', inplace=True)

        if (sheet_name_ == 'Discovery Summary' and table_ref_ == 'T1') or \
            (sheet_name_ == 'Assessment Summary' and table_ref_ == 'T1') or \
            (sheet_name_ == 'Assessment Errors' and table_ref_ == 'T1') or \
            (sheet_name_ == 'Schema Validation' and table_ref_ == 'T1') or \
            (sheet_name_ == 'Missing_Storage_Objects' and table_ref_ == 'T1') or \
            (sheet_name_ == 'Missing_Code_Objects' and table_ref_ == 'T1') or \
            (sheet_name_ == 'Conversion Errors' and table_ref_ == 'T1') or \
            (sheet_name_ == 'Conversion Errors' and table_ref_ == 'T1') or \
            (sheet_name_ == 'Err Cat Missing Errors' and table_ref_ == 'T2') or \
            (sheet_name_ == 'Data Validation' and table_ref_ == 'T1') or \
            (sheet_name_ == 'FunctionalValidation Summary' and table_ref_ == 'T1') or \
                (sheet_name_ == 'Complexity Units' and table_ref_ == 'T2'):

            datalist = dataset.to_dict(orient='records')

            if len(datalist) > 0:
                if sheet_name_ in ['Assessment Summary', 'Schema Validation']:
                    report_type = 'assessment' if sheet_name_ == 'Assessment Summary' else 'schemaConversion'
                    datalist = DbUtils().handle_special_objects(datalist, run_id_, report_type)
                objects = DbUtils().separate_objects(datalist, run_id_, "discoverySummary")
                sequenced_objects = DbUtils().object_type_sequence(objects.get('storage_objects'),
                                                                   objects.get('code_objects'), 'discoverySummary')
                sequenced_objects['special_objects'] = objects.get('special_objects')
                grand_total = None
                if sheet_name_ in ['Discovery Summary', 'Assessment Summary']:
                    storage_length = len(sequenced_objects.get('storage_objects'))
                    code_length = len(sequenced_objects.get('code_objects'))
                    special_obj_length = len(sequenced_objects.get('special_objects'))
                    if storage_length > 0:
                        valid_objs = sum(d.get('Total Objects', 0) for d in sequenced_objects.get('storage_objects'))
                        if sheet_name_ == 'Discovery Summary':
                            assessed_objs = sum(d.get('Assessed Objects', 0) for d in sequenced_objects.get('storage_objects'))
                            loc = sum(d.get('Lines of Code', 0) for d in sequenced_objects.get('storage_objects'))
                            sequenced_objects.get('storage_objects').append(
                                {'Object Type': 'Total', 'Total Objects': valid_objs, #'Invalid Objects': invalid_objs,
                                 'Assessed Objects': assessed_objs, 'Lines of Code': loc})
                        else:
                            valid_objs = sum(d.get('Total Objects', 0) for d in sequenced_objects.get('storage_objects'))
                            converted = sum(d.get('Objects Automatically Converted', 0) for d in sequenced_objects.get('storage_objects'))
                            loc = sum(d.get('Lines of Code', 0) for d in sequenced_objects.get('storage_objects'))
                            sequenced_objects.get('storage_objects').append(
                                {'Object Type': 'Total', 'Total Objects': valid_objs, #'Invalid Objects': invalid_objs,
                                 #'Total Objects': total_objs,
                                 'Objects Automatically Converted': converted, 'Lines of Code': loc})


                        sequenced_objects.get('storage_objects').insert(
                            0, {'Object Type': 'Storage Objects'})
                        storage_length = storage_length+2
                    if code_length > 0:
                        valid_objs = sum(d.get('Total Objects', 0) for d in sequenced_objects.get('code_objects'))
                        if sheet_name_ == 'Discovery Summary':
                            assessed_objs = sum(d.get('Assessed Objects', 0) for d in sequenced_objects.get('code_objects'))
                            loc = sum(d.get('Lines of Code', 0) for d in sequenced_objects.get('code_objects'))
                            sequenced_objects.get('code_objects').append(
                                {'Object Type': 'Total', 'Total Objects': valid_objs, #'Invalid Objects': invalid_objs,
                                 'Assessed Objects': assessed_objs, 'Lines of Code': loc})
                        else:
                            valid_objs = sum(d.get('Total Objects', 0) for d in sequenced_objects.get('code_objects'))
                            converted = sum(d.get('Objects Automatically Converted', 0) for d in sequenced_objects.get('code_objects'))
                            loc = sum(d.get('Lines of Code', 0) for d in sequenced_objects.get('code_objects'))
                            sequenced_objects.get('code_objects').append(
                                {'Object Type': 'Total', 'Total Objects': valid_objs, #'Invalid Objects': invalid_objs,
                                 #'Total Objects': total_objs,
                                 'Objects Automatically Converted': converted, 'Lines of Code': loc})

                        sequenced_objects.get('code_objects').insert(
                            0, {'Object Type': 'Code Objects'})
                        code_length = code_length+2
                    if special_obj_length > 0:
                        sequenced_objects['special_objects'] = sorted(sequenced_objects.get('special_objects'),
                                                                      key=lambda i: i['Object Type'])
                        valid_objs = sum(d.get('Total Objects', 0) for d in sequenced_objects.get('special_objects'))
                        if sheet_name_ == 'Discovery Summary':
                            assessed_objs = sum(d.get('Assessed Objects', 0) for d in sequenced_objects.get('special_objects'))
                            loc = sum(d.get('Lines of Code', 0) for d in sequenced_objects.get('special_objects'))
                            sequenced_objects.get('special_objects').append(
                                {'Object Type': 'Total', 'Total Objects': valid_objs, #'Invalid Objects': invalid_objs,
                                 'Assessed Objects': assessed_objs, 'Lines of Code': loc})
                        else:
                            valid_objs = sum(d.get('Total Objects', 0) for d in sequenced_objects.get('special_objects'))
                            converted = sum(d.get('Objects Automatically Converted', 0) for d in sequenced_objects.get('special_objects'))
                            loc = sum(d.get('Lines of Code', 0) for d in sequenced_objects.get('special_objects'))
                            sequenced_objects.get('special_objects').append(
                                {'Object Type': 'Total', 'Total Objects': valid_objs, #'Invalid Objects': invalid_objs,
                                 #'Total Objects': total_objs,
                                 'Objects Automatically Converted': converted, 'Lines of Code': loc})

                        sequenced_objects.get('special_objects').insert(
                            0, {'Object Type': 'Special Objects'})
                        special_obj_length = special_obj_length+2

                    if storage_length > 0 or code_length > 0 or special_obj_length > 0:
                        grand_list = []
                        make_bold = True
                        if storage_length > 0:
                            grand_list.append(sequenced_objects.get('storage_objects')[storage_length-1])
                        if code_length > 0:
                            grand_list.append(sequenced_objects.get('code_objects')[code_length-1])
                        if special_obj_length > 0:
                            grand_list.append(sequenced_objects.get('special_objects')[special_obj_length-1])
                        if len(grand_list) > 0:
                            valid_objs = sum(d.get('Total Objects', 0) for d in grand_list)
                            invalid_objs = sum(d.get('Invalid Objects', 0) for d in grand_list)
                            if sheet_name_ == 'Discovery Summary':
                                assessed_objs = sum(d.get('Assessed Objects', 0) for d in grand_list)
                                loc = sum(d.get('Lines of Code', 0) for d in grand_list)

                                grand_total = {'Object Type': 'Grand Total', 'Total Objects': valid_objs,
                                     #'Invalid Objects': invalid_objs,
                                     'Assessed Objects': assessed_objs, 'Lines of Code': loc}
                            else:
                                valid_objs = sum(d.get('Total Objects', 0) for d in grand_list)
                                converted = sum(d.get('Objects Automatically Converted', 0) for d in grand_list)
                                loc = sum(d.get('Lines of Code', 0) for d in grand_list)
                                grand_total = {'Object Type': 'Grand Total', 'Total Objects': valid_objs,
                                     #'Invalid Objects': invalid_objs,
                                     #'Total Objects': total_objs,
                                               'Objects Automatically Converted': converted, 'Lines of Code': loc}

                elif sheet_name_ in ['Schema Validation']:
                    storage_length = len(sequenced_objects.get('storage_objects'))
                    code_length = len(sequenced_objects.get('code_objects'))
                    special_obj_length = len(sequenced_objects.get('special_objects'))
                    if storage_length > 0:
                        valid_objs = sum(
                            d.get('Source Valid Count', 0) for d in sequenced_objects.get('storage_objects'))
                        invalid_objs = sum(
                            d.get('Source Invalid Count', 0) for d in sequenced_objects.get('storage_objects'))

                        source_objs = sum(d.get('Source Count', 0) for d in sequenced_objects.get('storage_objects'))
                        tcount = sum(d.get('Target Count', 0) for d in sequenced_objects.get('storage_objects'))

                        tnotcount = sum(
                            d.get('Target Not Converted Count', 0) for d in sequenced_objects.get('storage_objects'))
                        sequenced_objects.get('storage_objects').append(
                            {'Object Type': 'Total', 'Source Valid Count': valid_objs,
                             'Source Invalid Count': invalid_objs,
                             'Source Count': source_objs, 'Target Count': tcount,
                             'Target Not Converted Count': tnotcount, 'Manually Validated': '', 'Status': ''})

                        sequenced_objects.get('storage_objects').insert(
                            0, {'Object Type': 'Storage Objects'})
                        storage_length = storage_length + 2
                    if code_length > 0:
                        valid_objs = sum(
                            d.get('Source Valid Count', 0) for d in sequenced_objects.get('code_objects'))
                        invalid_objs = sum(
                            d.get('Source Invalid Count', 0) for d in sequenced_objects.get('code_objects'))

                        source_objs = sum(d.get('Source Count', 0) for d in sequenced_objects.get('code_objects'))
                        tcount = sum(d.get('Target Count', 0) for d in sequenced_objects.get('code_objects'))

                        tnotcount = sum(
                            d.get('Target Not Converted Count', 0) for d in sequenced_objects.get('code_objects'))
                        sequenced_objects.get('code_objects').append(
                            {'Object Type': 'Total', 'Source Valid Count': valid_objs,
                             'Source Invalid Count': invalid_objs,
                             'Source Count': source_objs, 'Target Count': tcount,
                             'Target Not Converted Count': tnotcount,'Manually Validated': '', 'Status': ''})

                        sequenced_objects.get('code_objects').insert(
                            0, {'Object Type': 'code Objects'})
                        code_length = code_length + 2
                    if special_obj_length > 0:
                        valid_objs = sum(
                            d.get('Source Valid Count', 0) for d in sequenced_objects.get('special_objects'))
                        invalid_objs = sum(
                            d.get('Source Invalid Count', 0) for d in sequenced_objects.get('special_objects'))

                        source_objs = sum(d.get('Source Count', 0) for d in sequenced_objects.get('special_objects'))
                        tcount = sum(d.get('Target Count', 0) for d in sequenced_objects.get('special_objects'))

                        tnotcount = sum(
                            d.get('Target Not Converted Count', 0) for d in sequenced_objects.get('special_objects'))
                        sequenced_objects.get('special_objects').append(
                            {'Object Type': 'Total', 'Source Valid Count': valid_objs,
                             'Source Invalid Count': invalid_objs,
                             'Source Count': source_objs, 'Target Count': tcount,
                             'Target Not Converted Count': tnotcount, 'Manually Validated': '', 'Status': ''})

                        sequenced_objects.get('special_objects').insert(
                            0, {'Object Type': 'Storage Objects'})
                        special_obj_length = special_obj_length + 2
                    if storage_length > 0 or code_length > 0 or special_obj_length > 0:
                        grand_list = []
                        make_bold = True
                        if storage_length > 0:
                            grand_list.append(sequenced_objects.get('storage_objects')[storage_length - 1])
                        if code_length > 0:
                            grand_list.append(sequenced_objects.get('code_objects')[code_length - 1])
                        if special_obj_length > 0:
                            grand_list.append(sequenced_objects.get('special_objects')[special_obj_length - 1])
                        if len(grand_list) > 0:
                            valid_objs = sum(d.get('Source Valid Count', 0) for d in grand_list)
                            invalid_objs = sum(d.get('Source Invalid Count', 0) for d in grand_list)
                            source_objs = sum(
                                d.get('Source Count', 0) for d in grand_list)
                            tcount = sum(d.get('Target Count', 0) for d in grand_list)

                            tnotcount = sum(
                                d.get('Target Not Converted Count', 0) for d in
                                grand_list)

                            grand_total = {'Object Type': 'Grand Total', 'Source Valid Count': valid_objs,
                                           'Source Invalid Count': invalid_objs,
                                           'Source Count': source_objs, 'Target Count': tcount,
                                           'Target Not Converted Count': tnotcount, 'Manually Validated': '', 'Status': ''}

                elif sheet_name_ in ['Assessment Errors', 'Error_Details']:
                    storage_length = len(sequenced_objects.get('storage_objects'))
                    code_length = len(sequenced_objects.get('code_objects'))
                    special_obj_length = len(sequenced_objects.get('special_objects'))
                    if storage_length > 0:
                        sequenced_objects.get('storage_objects').insert(0, {'Object Type': 'Storage Objects'})
                        storage_length = storage_length + 1
                    if code_length > 0:
                        sequenced_objects.get('code_objects').insert(
                            0, {'Object Type': 'Code Objects'})
                        code_length = code_length + 1
                    if special_obj_length > 0:
                        sequenced_objects['special_objects'] = sorted(sequenced_objects.get('special_objects'),
                                                                      key=lambda i: i['Object Type'])
                        sequenced_objects.get('special_objects').insert(
                            0, {'Object Type': 'Special Objects'})
                        special_obj_length = special_obj_length + 1

                    if storage_length > 0 or code_length > 0 or special_obj_length > 0:
                        make_bold = True

                objects = sequenced_objects.get('storage_objects')+sequenced_objects.get('code_objects')+sequenced_objects.get('special_objects')
                if grand_total:
                    objects.append(grand_total)
                dataset = pd.DataFrame(objects)
        if sheet_name_ in ['Discovery Summary', 'Assessment Summary'] and table_ref_ == 'T1':
            dataset['Lines of Code'] = dataset['Lines of Code'].replace(0, '')

        dataset_length = len(dataset)

        if sheet_name_ == 'Data Validation' and table_ref_ in ['T3', 'T4', 'T5', 'T6'] and logical_validation_exists:

            table_configs_['COL_POS'] = col_position

        self.logger.debug("COMPLETED RETRIEVING DATAFRAME ", extra={"data": log_data})
        self.logger.info("COMPLETED RETRIEVING DATAFRAME ", extra={"data": ''})

        if sheet_name_ in ['Discovery Summary', 'Assessment Summary']:
            if table_ref_ == 'T1':
                t1_length = len(dataset.index)+8+1
            elif table_ref_ == 'T2':
                t2_length = t1_length+2+dataset_length
                table_configs_['ROW_POS'] = t1_length+2+1
            elif table_ref_ == 'T3':
                t3_length = t2_length+2+dataset_length
                table_configs_['ROW_POS'] = t2_length + 3+1
            elif table_ref_ == 'T4':
                t4_length = t3_length+2+dataset_length
                table_configs_['ROW_POS'] = t3_length + 4+1
            elif table_ref_ == 'T5':
                t5_length = t4_length+2+dataset_length
                table_configs_['ROW_POS'] = t4_length + 5+1

        if sheet_name_ == "Schema Validation" and table_ref_ == 'T1':
            cols = list(dataset.columns.tolist())
            cols.remove('Status')
            cols.insert(6, 'Status')
            dataset = dataset[cols]
            df = dataset.rename(columns={'Target Count': 'Fully Converted', 'Manually Validated': 'Manually Completed'})
            dataset = df

        if table_ref_ not in ['Label', 'Label1','Label_label','Label_label1']:
            # WRITE THE CONTENTS OF THE DATASET TO THE EXCEL
            dataset.to_excel(
                excel_writer_obj_,
                sheet_name=sheet_name_,
                startrow=table_configs_['ROW_POS'],
                startcol=table_configs_['COL_POS'],
                index=False
            )

        self.logger.info("COMPLETED WRITING TO EXCEL ", extra={"data": ''})
        self.logger.debug("COMPLETED WRITING TO EXCEL ", extra={"data": log_data})

        # Get the xlsxwriter workbook and worksheet objects.
        workbook = excel_writer_obj_.book
        worksheet = excel_writer_obj_.sheets[sheet_name_]
        worksheet.hide_gridlines(2)

        if sheet_name_ in ['Discovery Summary', 'Assessment Summary','Schema Dependencies','External Schema References']:
            worksheet.set_column(first_col=0, last_col=4, width=24)
            if sheet_name_ == 'Assessment Summary':
                worksheet.set_column(first_col=5, last_col=5, width=17)
        if sheet_name_ == 'Assessment Errors':
            worksheet.set_column(first_col=6, last_col=6, width=32)
            worksheet.set_column(first_col=7, last_col=7, width=260)
        if sheet_name_ in ['Assessment Errors', 'Conversion Errors']:
            worksheet.set_column(first_col=0, last_col=1, width=24)
            worksheet.set_column(first_col=3, last_col=4, width=24)
            worksheet.set_column(first_col=2, last_col=2, width=15)
            worksheet.set_column(first_col=5, last_col=5, width=15)
        if sheet_name_ in ['Schema Validation']:
            worksheet.set_column(first_col=0, last_col=0, width=24)
            worksheet.set_column(first_col=1, last_col=4, width=24)
            worksheet.set_column(first_col=5, last_col=7, width=12)
        if sheet_name_ in ['Missing_Storage_Objects', 'Missing_Code_Objects']:
            worksheet.set_column(first_col=0, last_col=1, width=24)
            worksheet.set_column(first_col=2, last_col=3, width=24)

        if sheet_name_ in ['Err Cat Effort Analysis']:
            if table_ref_ == 'T1':
                worksheet.set_column(first_col=0, last_col=0, width=24)
                worksheet.set_column(first_col=1, last_col=5, width=18)
            if table_ref_ == 'T2':
                worksheet.set_column(first_col=0, last_col=0, width=24)
                worksheet.set_column(first_col=1, last_col=1, width=15)
                worksheet.set_column(first_col=2, last_col=3, width=24)
                worksheet.set_column(first_col=4, last_col=4, width=18)
                worksheet.set_column(first_col=5, last_col=5, width=24)
                worksheet.set_column(first_col=6, last_col=9, width=18)
                worksheet.set_column(first_col=10, last_col=10, width=24)
        if sheet_name_ in ['Err Cat Missing Errors'] and table_ref_ == 'T2':
            worksheet.set_column(first_col=0, last_col=0, width=24)
            worksheet.set_column(first_col=1, last_col=1, width=18)
            worksheet.set_column(first_col=2, last_col=3, width=24)
        if sheet_name_ in ['Complexity Units'] and table_ref_ == 'T2':
            worksheet.set_column(first_col=0, last_col=0, width=24)
            worksheet.set_column(first_col=1, last_col=1, width=18)
            worksheet.set_column(first_col=2, last_col=3, width=24)
        if sheet_name_ in ['Data Validation', 'FunctionalValidation Summary'] and table_ref_ in ['T1', 'T2', 'T3', 'T4', 'T5', 'T6']:
            worksheet.set_column(first_col=0, last_col=3, width=24)
            worksheet.set_column(first_col=4, last_col=4, width=10)
            worksheet.set_column(first_col=5, last_col=6, width=20)
            worksheet.set_column(first_col=7, last_col=20, width=11)
            worksheet.set_column(first_col=2, last_col=4, width=24)
        if sheet_name_ in ['Conversion Effort'] and table_ref_ == 'T1':
            worksheet.set_column(first_col=0, last_col=0, width=24)
            worksheet.set_column(first_col=1, last_col=4, width=24)
        if sheet_name_ in ['Schema Dependencies'] and table_ref_ == 'T1':
            worksheet.set_column(first_col=2, last_col=2, width=35)


        self.logger.debug("RETRIEVING HEADER FORMATS ", extra={"data": log_data})

        # APPLY THE HEADER OF TABLE FORMATS HERE
        header_text_format = workbook.add_format(table_configs_['header_format'])
        header_text_format.set_align('left')
        header_number_format = workbook.add_format(table_configs_['header_format'])
        header_number_format.set_align('right')
        header_format = workbook.add_format(table_configs_['header_format'])

        self.logger.debug("APPLYING HEADER FORMATS ", extra={"data": log_data})
        number_headers = table_configs_.get('numeric_fields')
        # ADD THE HEADER FORMATS HERE
        mode_format = workbook.add_format(
            {'bold': True, 'text_wrap': False, 'valign': 'center', 'fg_color': '#252D76', 'border': 1,
             'font_color': '#FFFFFF', 'font_size': 12})
        mode_format.set_align('center')
        datalist = dataset.to_dict(orient='records')

        if table_ref_ not in ['Label', 'Label1','Label_label','Label_label1']:
            if sheet_name_ == 'Data Validation' and table_ref_ == 'T2':
                if len(datalist) > 0:
                    logical_validation_exists = True
                    col_position = 7
                    for col_num, value in enumerate(dataset.columns.values):
                        worksheet.merge_range(table_configs_['ROW_POS'] - 1, table_configs_['COL_POS'] + col_num,
                                              table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value,
                                              header_format)
            elif sheet_name_ == 'Data Validation' and table_ref_ in ['T3', 'T4', 'T5', 'T6']:
                if len(datalist) > 0 and logical_validation_exists:
                    increase_col_num = True
                    worksheet.merge_range(table_configs_['ROW_POS'] - 1, table_configs_['COL_POS'],
                                          table_configs_['ROW_POS'] - 1, table_configs_['COL_POS'] + 2,
                                          table_configs_['tag_name'], mode_format)
                    for col_num, value in enumerate(dataset.columns.values):
                        if number_headers and value in number_headers:
                            worksheet.write(table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value,
                                            header_number_format)
                        else:
                            worksheet.write(table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value,
                                            header_text_format)
            else:
                for col_num, value in enumerate(dataset.columns.values):
                    if number_headers and value in number_headers:
                        worksheet.write(table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value, header_number_format)
                    else:
                        worksheet.write(table_configs_['ROW_POS'], table_configs_['COL_POS'] + col_num, value, header_text_format)


        # ADD THE CONTENT FORMATS HERE
        cell_format = workbook.add_format()
        cell_format.set_align('right')
        cell_format.set_align('vcenter')

        cell_text_format = workbook.add_format()
        cell_text_format.set_align('left')
        cell_text_format.set_align('vcenter')

        total_cell_format = workbook.add_format({'bold': True})
        total_cell_format.set_align('right')
        total_cell_format.set_align('vcenter')

        total_text_format = workbook.add_format({'bold': True})
        total_text_format.set_align('left')
        total_text_format.set_align('vcenter')

        # FORMAT THE CELL CONTENTS HERE
        if table_ref_ not in ['Label', 'Label1','Label_label','Label_label1']:
            for row_index, row_values in dataset.iterrows():
                if list(row_values)[0] in ['Total', 'Grand Total']:
                    cell_formatting = total_cell_format
                else:
                    cell_formatting = cell_format

                if sheet_name_ not in ['Assessment Errors', 'Conversion Errors']:
                    # FOR EACH COLUMN REWRITE THE VALUES WITH THE NEW FORMAT
                    for col_index, value in enumerate(list(row_values)):
                        # CHECK IF THE NUMBER IS A STRING OR A FLOAT NUMBER OR A Y/N Flag
                        if sheet_name_ != 'Err Cat Effort Analysis' or table_ref_ != 'T2' or col_index != 0:
                            if str(value).strip().isnumeric() or \
                            str(value).strip().replace('.', '', 1).isdigit():
                                if sheet_name_ == 'Err Cat Effort Analysis' and table_ref_ in ['T2', 'T1']:
                                    f_value = value
                                else:
                                    f_value = int(value)
                                worksheet.write(
                                    table_configs_['ROW_POS'] + 1 + row_index,
                                    table_configs_['COL_POS'] + col_index,
                                    f_value,
                                    cell_formatting
                                )

                            if col_index == 0 and value in ['Total', 'Grand Total']:
                                worksheet.write(
                                    table_configs_['ROW_POS'] + 1 + row_index,
                                    table_configs_['COL_POS'] + col_index,
                                    value,
                                    total_text_format
                                )

        self.logger.debug("APPLIED HEADER FORMATS ", extra={"data": log_data})
        self.logger.info("APPLIED HEADER FORMATS ", extra={"data": ''})

        self.logger.debug("APPLYING BORDER FORMATS ", extra={"data": log_data})
        header_name_format = workbook.add_format(
            {'bottom': 1, 'top': 1, 'left': 1, 'right': 1, 'bold': True, 'text_wrap': False, 'valign': 'top',
             'fg_color': '#252D76', 'font_color': '#FFFFFF', 'font_size': 12})
        plain_content_format = workbook.add_format(
            {'bottom': 1, 'top': 1, 'left': 1, 'right': 1, 'text_wrap': False, 'valign': 'top',
             'font_size': 11})

        if sys.platform.startswith('win') and table_ref_ in ['Label', 'Label1']:
            row_num = 0
            label_values = dataset.values[0].tolist()

            for row_ptr, value in enumerate(dataset.columns.values):
                if value == 'Run Date':
                    format = '%d-%b-%Y %H:%M:%S'
                    if label_values[row_ptr]:
                        formated_time = DbUtils().convert_timezone(label_values[row_ptr], format)
                    else:
                        formated_time = ''
                    worksheet.write(1 , 2, value, header_name_format)
                    worksheet.write(1 , 3, formated_time, plain_content_format)

                else:

                    if value == 'Run ID':
                        worksheet.write(1 + row_num, 0, value, header_name_format)
                        worksheet.write(1 + row_num, 1, str(label_values[row_ptr]), plain_content_format)
                    else:
                        if value == 'Source Database' and get_source_db.lower() == 'oracle':
                            schema = str(label_values[row_ptr]).split('@')[0]
                        if value == 'Target Database':
                            if get_source_db.lower() == 'mssql':
                                schema = str(label_values[row_ptr]).split('.')[0]
                            if label_values[row_ptr] is None:
                                label_values[row_ptr] = ''
                        worksheet.write(1+row_num, 0, value, header_name_format)
                        worksheet.merge_range(first_row=1 + row_num, last_row=1 + row_num,
                                              first_col=1,
                                              last_col=1 + 2,
                                              data=str(label_values[row_ptr]),
                                              cell_format=plain_content_format)
                    row_num += 1
        if not sys.platform.startswith('win') and table_ref_ in ['Label_label', 'Label_label1']:
            row_num = 0
            label_values = dataset.values[0].tolist()
            for row_ptr, value in enumerate(dataset.columns.values):
                if value == 'Run Date':
                    format = '%d-%b-%Y %H:%M:%S'
                    if label_values[row_ptr]:
                        formated_time = DbUtils().convert_timezone(label_values[row_ptr], format)
                    else:
                        formated_time = ''

                    worksheet.write(1, 2, value, header_name_format)
                    worksheet.write(1, 3, formated_time, plain_content_format)
                elif value == 'Run ID':
                    worksheet.write(1, 0, value, header_name_format)
                    worksheet.write(1, 1, str(label_values[row_ptr]), plain_content_format)
                    row_num += 1
                elif value == 'Run Duration':
                    worksheet.write(row_num + 1, 0, value, header_name_format)
                    worksheet.write(row_num + 1, 1, str(label_values[row_ptr]), plain_content_format)
                    row_num += 1
                elif value == 'DMAP Version':
                    worksheet.write(row_num, 2, value, header_name_format)
                    worksheet.write(row_num, 3, str(label_values[row_ptr]), plain_content_format)
                    row_num += 1
                else:
                    if value == 'Source Database' and get_source_db.lower() == 'oracle':
                        schema = str(label_values[row_ptr]).split('@')[0]
                    if value == 'Target Database':
                        if get_source_db.lower() == 'mssql':
                            schema = str(label_values[row_ptr]).split('.')[0]
                        if  label_values[row_ptr] is None:
                            label_values[row_ptr] = ''
                    worksheet.write(row_num, 0, value, header_name_format)
                    worksheet.merge_range(first_row=row_num, last_row=row_num,
                                          first_col=1,
                                          last_col=1 + 2,
                                          data=str(label_values[row_ptr]),
                                          cell_format=plain_content_format)
                    row_num += 1

        if sheet_name_ == 'Data Validation':
            format1 = workbook.add_format({'bg_color': 'red'})

            worksheet.conditional_format('D3:D10000', {'type': 'cell',
                                                'criteria': 'equal to',
                                                'value': '"Failed"',
                                                'format': format1})
            worksheet.conditional_format('D3:D10000', {'type': 'cell',
                                                       'criteria': 'equal to',
                                                       'value': '"Failed"',
                                                       'format': format1})
            worksheet.conditional_format('J3:J10000', {'type': 'cell',
                                                       'criteria': 'equal to',
                                                       'value': '"Failed"',
                                                       'format': format1})
            worksheet.conditional_format('M3:M10000', {'type': 'cell',
                                                       'criteria': 'equal to',
                                                       'value': '"Failed"',
                                                       'format': format1})
            worksheet.conditional_format('P3:P10000', {'type': 'cell',
                                                       'criteria': 'equal to',
                                                       'value': '"Failed"',
                                                       'format': format1})
            worksheet.conditional_format('S3:S10000', {'type': 'cell',
                                                       'criteria': 'equal to',
                                                       'value': '"Failed"',
                                                       'format': format1})

        # ADD THE BORDER FORMATS HERE
        if table_configs_['border']:
            border_fmt = workbook.add_format({'bottom': 1, 'top': 1, 'left': 1, 'right': 1})

            log_data['border_format'] = border_fmt

            worksheet.conditional_format(
                xlsxwriter.utility.xl_range(
                    table_configs_['ROW_POS'],
                    table_configs_['COL_POS'],
                    table_configs_['ROW_POS'] + len(dataset),
                    table_configs_['COL_POS'] + len(dataset.columns) -1
                ),
                {'type': 'no_errors', 'format': border_fmt}
            )

            self.logger.info("APPLIED BORDER FORMATS ", extra={"data": ''})

            log_data.pop('border_format')
        if make_bold:
            merge_range = len(list(dataset.columns)) - 1
            f1 = {'bold': True, 'text_wrap': False, 'valign': 'top', 'fg_color': '#FAFAFA','border': 0}
            f = {'bold': True, 'fg_color': '#C5D9F1'}
            if sheet_name_ in ['Discovery Summary', 'Assessment Summary']:
                format = f
            else:
                format = f1
            if storage_length > 0:
                tag = {'ROW_POS': table_configs_['ROW_POS']+1, 'COL_POS': 0, 'CONTEXT': 'Storage Objects',
                       'Format': format}
                self.create_tag(excel_writer_obj_, sheet_name_, tag)
                merge_format = workbook.add_format({'bold': True, 'fg_color': '#C5D9F1'})
                worksheet.merge_range(table_configs_['ROW_POS'] + 1, 0,
                                      table_configs_['ROW_POS'] + 1, merge_range,
                                      'Storage Objects', merge_format)
                #worksheet.merge_range(table_configs_['ROW_POS'] + 1, 0, table_configs_['ROW_POS'] + 1, len(dataset.columns)-1, 'Storage Objects',format)
            if code_length > 0:
                tag = {'ROW_POS': table_configs_['ROW_POS']+1+storage_length, 'COL_POS': 0, 'CONTEXT': 'Code Objects',
                       'Format': format}
                self.create_tag(excel_writer_obj_, sheet_name_, tag)
                merge_format = workbook.add_format({'bold': True, 'fg_color': '#C5D9F1'})
                worksheet.merge_range(table_configs_['ROW_POS'] + 1 + storage_length, 0,
                                      table_configs_['ROW_POS'] + 1 + storage_length, merge_range,
                                      'Code Objects', merge_format)

            if special_obj_length > 0:
                tag = {'ROW_POS': table_configs_['ROW_POS']+1+storage_length+code_length, 'COL_POS': 0,
                       'CONTEXT': 'Special Objects', 'Format': format}
                self.create_tag(excel_writer_obj_, sheet_name_, tag)
                merge_format = workbook.add_format({'bold': True, 'fg_color': '#C5D9F1'})
                worksheet.merge_range(table_configs_['ROW_POS'] + 1 + storage_length+code_length, 0,
                                      table_configs_['ROW_POS'] + 1 + storage_length+code_length, merge_range,
                                      'Special Objects', merge_format)

        if increase_col_num:
            col_position = col_position+3

    def create_tag(self, excel_writer_obj_, sheet_name_, tag_ds_):

        # Get the xlsxwriter workbook and worksheet objects.
        workbook = excel_writer_obj_.book
        worksheet = excel_writer_obj_.sheets[sheet_name_]

        # APPLY THE HEADER OF TABLE FORMATS HERE
        tag_format = workbook.add_format(tag_ds_['Format'])
        if sheet_name_ in ['Discovery Summary', 'Assessment Summary']:
            if tag_ds_.get('TABLE') == 'T2':
                tag_ds_['ROW_POS'] = t1_length + 1+1
            elif tag_ds_.get('TABLE') == 'T3':
                tag_ds_['ROW_POS'] = t2_length + 2+1
            elif tag_ds_.get('TABLE') == 'T4':
                tag_ds_['ROW_POS'] = t3_length + 3+1
            elif tag_ds_.get('TABLE') == 'T5':
                tag_ds_['ROW_POS'] = t4_length + 4+1
        if tag_ds_['ROW_POS'] == 0:
            tag_ds_['CONTEXT'] = schema+" "+tag_ds_['CONTEXT']

        if sheet_name_ == 'Conversion Effort' and tag_ds_['ROW_POS'] in [8, 18]:
            if tag_ds_['ROW_POS'] == 8:
                tag_ds_['CONTEXT'] = tag_ds_['CONTEXT'].replace('998', str(round(effort_sum)))
            worksheet.merge_range(tag_ds_['ROW_POS'], 0, tag_ds_['ROW_POS'], 3, tag_ds_['CONTEXT'], tag_format)
            cell_width = 90 if tag_ds_['ROW_POS'] == 8 else 170
            worksheet.set_row(tag_ds_['ROW_POS'], cell_width)
        elif sheet_name_ == 'FunctionalValidation Summary' and tag_ds_['ROW_POS'] == 9:
            worksheet.merge_range(tag_ds_['ROW_POS'], 0, tag_ds_['ROW_POS'], 4, tag_ds_['CONTEXT'], tag_format)
            worksheet.set_row(tag_ds_['ROW_POS'], 110)
        else:
            worksheet.write(tag_ds_['ROW_POS'], tag_ds_['COL_POS'], tag_ds_['CONTEXT'], tag_format)

    def process_worksheet(self, db_obj_, sheet_name_, excel_writer_obj_, run_id_):
        """
        Used for processing and creating a worksheet in the workbook

        :param db_obj_: contains the mysql database object
        :param sheet_name_: contains the name of worksheet name
        :param excel_writer_obj_: contains excel object for excel operations
        :return: None
        """

        log_data = {"run_id": run_id_, "sheet_name" : sheet_name_}

        logical_validation = False
        table_list = Config.ConfigCls().get_token(sheet_name_, 'TABLES').split(",")
        if sheet_name_ == 'Data Validation' and 'T2' in table_list:
            q = "select distinct table_name as \"Table\", column_name as \"Column\" from dmap.data_logical_validation WHERE RUN_ID='?' order by table_name, column_name;"
            dataset = self.get_dataframe_tables(db_obj_=db_obj_, query_=q, run_id_=run_id_)
            if len(dataset) > 0:
                logical_validation = True
            else:
                table_list.remove('T2')
                table_list.remove('T3')
                table_list.remove('T4')
                table_list.remove('T5')
                table_list.remove('T6')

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
                table_ref_=table_ref,
                run_id_=run_id_
            )

            self.logger.info("COMPLETED GENERATING TABLES WITH REFERENCES", extra={"data": ''})

            log_data.pop('table_references')

        self.logger.debug("GENERATING TAGS FOR TABLES", extra={"data": log_data})

        # GET THE LIST OF TAGS TO BE CREATED
        tags_list = literal_eval(Config.ConfigCls().get_token(sheet_name_, 'TAGS'))
        if not logical_validation and sheet_name_ == 'Data Validation' and tags_list[-1]['CONTEXT'] == 'Logical Validation Summary':
            tags_list.pop()
        # CREATE TAGS FOR EACH SHEET
        for tag_ds in tags_list:

            log_data['tag_ds'] = tag_ds

            self.logger.debug("GENERATING TAGS FOR WORKSHEET", extra={"data": log_data})

            self.create_tag(excel_writer_obj_=excel_writer_obj_, sheet_name_=sheet_name_, tag_ds_=tag_ds)

            self.logger.info("GENERATED TAGS FOR TABLES", extra={"data": ''})

            log_data.pop('tag_ds')

    def validate_paths(self):

        # GET THE SAVE DIRECTORY FOR THE REPORTS
        project_path = str(Path(__file__).parent)

        # GET THE SAVE DIRECTORY NAME
        save_dir_name = str(Config.ConfigCls().get_token('EXCEL_REPORTS', 'SAVE_DIR'))

        # GET THE FULL DIRECTORY PATH
        save_dir_fullpath = os.path.join(project_path, save_dir_name)

        # CREATE THE DIRECTORY IF NOT EXISTS
        try:
            os.makedirs(save_dir_fullpath, exist_ok=True)
            # print("Directory '%s' validated successfully" % save_dir_name)
            return save_dir_fullpath + os.sep
        except OSError as error:
            print("[ERROR] : Directory '%s' can not be created" % save_dir_name)
            print("[ERROR] : ", error)
            exit()

    def generate(self, run_id_, source_db_type):

        log_data = {"run_id": run_id_}
        # CREATE DIRECTORY IF NOT EXISTS AND RETURNS FULL PATH

        self.logger.debug("VALIDATING REPORT PATH", extra={"data": log_data})

        full_path = self.validate_paths()

        log_data['report_dir'] = full_path

        self.logger.info("COMPLETED VALIDATING REPORT PATH", extra={"data": ''})

        self.logger.debug("CREATING EXCEL FILE", extra={"data": log_data})

        # CREATE THE EXCEL OBJECT HERE
        excel_writer_obj = self.create_excel_obj(save_dir_=full_path, run_id_=run_id_)

        self.logger.info("COMPLETED CREATING EXCEL FILE", extra={"data": ''})

        # CREATE MYSQL OBJECT
        db_obj = Postgres.PostgresCls()

        # CONNECT TO THE MYSQL DATABASE
        db_obj.db_connect()

        # GET THE TYPE OF REPORT TO BE GENERATED
        report_type = self.get_report_type(db_obj_=db_obj, run_id_=run_id_)

        log_data['REPORT_TYPE'] = report_type

        self.logger.debug("COMPLETED RETRIEVING REPORT TYPE", extra={"data": log_data})

        log_data.pop('REPORT_TYPE')

        self.logger.debug("RETRIEVING REPORTS LIST", extra={"data": log_data})

        # GET THE STAGE OF MIGRATION TO GENERATE SUITABLE REPORT
        worksheet_lists = self.get_report_list(db_obj_=db_obj, report_type_=report_type, run_id_=run_id_, source_db_type= source_db_type)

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
                excel_writer_obj_=excel_writer_obj,
                run_id_=run_id_
            )

            self.logger.debug("COMPLETED PREPARING WORKSHEET", extra={"data": log_data})

            log_data.pop('worksheet')

        # DISCONNECT TO THE MYSQL DATABASE
        db_obj.db_disconnect()

        # SAVE THE FILE
        excel_writer_obj.save()

        self.logger.info("COMPLETED SAVING EXCEL FILE", extra={"data": ''})

        # CLOSE THE FILE
        # excel_writer_obj.close()

        self.logger.info("COMPLETED CLOSING EXCEL FILE", extra={"data": ''})

    def get_excel_output_file_path(self, run_id_):
        """
        Used for getting the generated file path of excel
        :param run_id_: The run_id_ of the process
        :return: None
        """

        save_dir_ = self.validate_paths()

        dir_list = [struct for idx,struct in enumerate(save_dir_.split(os.sep)) if struct != '' ]

        dir_list.append(r"DMAP_REPORT_" + run_id_ + ".xlsx")

        return os.sep.join(dir_list)


if __name__ == '__main__':
    ExcelReportGenerator().generate(run_id_='20241204052112')
