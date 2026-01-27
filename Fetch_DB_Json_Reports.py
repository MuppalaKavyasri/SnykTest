# <<<<<<<<<<<<<<<< IMPORT STATEMENTS HERE >>>>>>>>>>>>>>>>>
# USED FOR PERFORMING DATABASE OPERATIONS
from datetime import datetime

import Config
import Discovery_Phase
from ORA2PG import RunOra2pgAssessment
from Queries import General, Discovery, Assessment,Analytics
from Utils import Postgres

# USED FOR DATAFRAME BASED OPERATIONS
import pandas as pd

# TO PERFORM JSON BASED OPERATIONS
import json
import psycopg2
import psycopg2.extras
import collections
from Utils.DbUtils import DbUtils


def object_percentage_calc(parma_dict: dict) -> dict:
    medium_value = int(parma_dict['mediumObjectPercentage'].strip('%')) if parma_dict['mediumObjectPercentage'] != '%' else 0
    complex_value = int(parma_dict['complexObjectPercentage'].strip('%')) if parma_dict['complexObjectPercentage'] != '%' else 0
    very_complex_value = int(parma_dict['veryComplexObjectPercentage'].strip('%')) if parma_dict['veryComplexObjectPercentage'] != '%' else 0

    remaining_value = 100 - (medium_value + complex_value + very_complex_value)
    parma_dict["simpleObjectPercentage"] = f'{remaining_value}%'

    return parma_dict


class FetchDbJsonCls:
    """
    MAINLY USED FOR PERFORMING TRANSFORMATION OF DATABASE RELATED QUERIES INTO JSON FORMATS
    """

    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('Fetch_DB_Json_Reports')

    def transform(self, run_id):
        """

        :param run_id: The Run ID that is stored in the database and which is to be fetched
        :return: Returns the json formatted data.
        """
        log_data = {"run_id": run_id}

        try:
            # CREATE A DATABASE CONNECTION
            db_obj = Postgres.PostgresCls()

            # CONNECT TO THE DATABASE
            db_obj.db_connect()

            # QUERY TO GET TARGET_ENVIRONMENT, TOOLS_USED
            self.logger.debug("Fetching the target environment and tool details..", extra={"data": log_data})
            db_obj.cursor.execute(General.get_target_env, {'?1': run_id})
            tools_details = db_obj.cursor.fetchall()
            environment = tools_details[0][0]
            tool = tools_details[0][1]
            self.logger.debug("Target env '{}' and tool '{}' used.".format(str(environment).upper(), str(tool).upper()),
                             extra={"data": log_data})

            # GET THE FIRST INITIAL DATASET
            # SAMPLE WORK ON PROCEDURES
            # PREPARE THE QUERY
            self.logger.debug("Fetching the source db version, size, schema...", extra={"data": log_data})

            self.logger.debug("Query to fetch the source db version, size, schema...", extra={"data": log_data})
            # GET THE PRIMARY VERSION OF THE DATASET
            params = dict()
            params['run_id_'] = run_id
            query = db_obj.generate_procedure_call('db_assessment_report', params)
            log_data["fetch_db_version_query"] = query
            db_obj.cursor.execute(query)
            cursor_list = db_obj.cursor.fetchall()[0]
            for c in cursor_list:
                if c is not None:
                    cursor_name = c
                    break
            cursor = db_obj.conn.cursor(cursor_factory=psycopg2.extras.NamedTupleCursor,name = cursor_name)
            db_details_tuple_ = cursor.fetchone()
            param_dict = dict(db_details_tuple_._asdict())
            primary_version_json = object_percentage_calc(param_dict)
            main_json = []
            main_json.append(primary_version_json)
            if len(main_json) and main_json[0]['runDate']:
                format = '%d-%b-%Y %H:%M:%S'
                updated_time = DbUtils().convert_timezone(main_json[0]['runDate'], format)
                main_json[0]['runDate'] = updated_time
            log_data.pop("fetch_db_version_query")
            self.logger.debug("Populating object details in report..", extra={"data": log_data})
            main_json[0]['analyticData'] = dict()
            main_json[0]['analyticData']['Storage Objects'] = list()
            main_json[0]['analyticData']['Code Objects'] = list()
            main_json[0]['analyticData']['Special Objects'] = list()
            main_json[0]['analyticData']['Grand Total'] = list()

            # Code for adding Storage Objects


            db_obj.cursor.execute(General.get_run_duration, {'?1': run_id})
            run_duration = db_obj.cursor.fetchall()
            main_json[0]["run_duration"] = str(run_duration[0][0])

            format = '%Y-%m-%d %H:%M:%S'
            updated_start_time = DbUtils().convert_timezone_with_seconds(run_duration[0][1], format)
            main_json[0]['start_time'] = updated_start_time

            updated_end_time = DbUtils().convert_timezone_with_seconds(run_duration[0][2], format)
            main_json[0]['end_time'] = updated_end_time

            db_obj.cursor.execute(General.get_storage_objects, {'?1': run_id})
            storage_objects = db_obj.cursor.fetchall()
            for storage_obj in storage_objects:
                params['run_id_'] = run_id
                params['object_type_'] = str(storage_obj[0])
                query = db_obj.generate_procedure_call('db_assessment_object_detail', params)
                log_data["fetch_db_version_query"] = query
                db_obj.cursor.execute(query)
                cursor_list = db_obj.cursor.fetchall()[0]
                for c in cursor_list:
                    if c is not None:
                        cursor_name = c
                        break
                cursor = db_obj.conn.cursor(cursor_factory=psycopg2.extras.NamedTupleCursor, name=cursor_name)
                db_details_tuple_ = cursor.fetchone()
                storage_obj_json = dict(db_details_tuple_._asdict())
                main_json[0]['analyticData']['Storage Objects'].append(storage_obj_json)
            params['run_id_'] = run_id
            params['object_category_'] = 'STORAGE OBJECT'
            query = db_obj.generate_procedure_call('db_assessment_object_total', params)
            db_obj.cursor.execute(query)
            cursor_list = db_obj.cursor.fetchall()[0]
            for c in cursor_list:
                if c is not None:
                    cursor_name = c
                    break
            cursor = db_obj.conn.cursor(cursor_factory=psycopg2.extras.NamedTupleCursor, name=cursor_name)
            db_details_tuple_ = cursor.fetchone()
            storage_obj_total_json = dict(db_details_tuple_._asdict())
            main_json[0]['analyticData']['Storage Objects'].append(storage_obj_total_json)

            query = Assessment.assessed_objs.replace('?', str(run_id))
            dataset = pd.read_sql(query, db_obj.conn)
            dataset['Objects Automatically Converted'] = dataset['Objects Automatically Converted'].fillna(0)

            # Code for adding Code Objects
            db_obj.cursor.execute(General.get_code_objects, {'?1': run_id})
            code_objects = db_obj.cursor.fetchall()
            for code_obj in code_objects:
                params['run_id_'] = run_id
                params['object_type_'] = str(code_obj[0])
                query = db_obj.generate_procedure_call('db_assessment_object_detail', params)
                log_data["fetch_db_version_query"] = query
                db_obj.cursor.execute(query)
                cursor_list = db_obj.cursor.fetchall()[0]
                for c in cursor_list:
                    if c is not None:
                        cursor_name = c
                        break
                cursor = db_obj.conn.cursor(cursor_factory=psycopg2.extras.NamedTupleCursor, name=cursor_name)
                db_details_tuple_ = cursor.fetchone()
                code_obj_json = dict(db_details_tuple_._asdict())
                main_json[0]['analyticData']['Code Objects'].append(code_obj_json)

            params['run_id_'] = run_id
            params['object_category_'] = 'CODE OBJECT'
            query = db_obj.generate_procedure_call('db_assessment_object_total', params)
            db_obj.cursor.execute(query)
            cursor_list = db_obj.cursor.fetchall()[0]
            for c in cursor_list:
                if c is not None:
                    cursor_name = c
                    break
            cursor = db_obj.conn.cursor(cursor_factory=psycopg2.extras.NamedTupleCursor, name=cursor_name)
            db_details_tuple_ = cursor.fetchone()
            code_obj_total_json = dict(db_details_tuple_._asdict())
            main_json[0]['analyticData']['Code Objects'].append(code_obj_total_json)

            params['run_id_'] = run_id
            query = db_obj.generate_procedure_call('db_assessment_object_grand_total', params)
            db_obj.cursor.execute(query)
            cursor_list = db_obj.cursor.fetchall()[0]
            for c in cursor_list:
                if c is not None:
                    cursor_name = c
                    break
            cursor = db_obj.conn.cursor(cursor_factory=psycopg2.extras.NamedTupleCursor, name=cursor_name)
            db_details_tuple_ = cursor.fetchone()
            obj_grand_total_json = dict(db_details_tuple_._asdict())
            obj_grand_total_json['simpleObjects'] = int(obj_grand_total_json['simpleObjects'])
            obj_grand_total_json['mediumObjects'] = int(obj_grand_total_json['mediumObjects'])
            obj_grand_total_json['difficultObjects'] = int(obj_grand_total_json['difficultObjects'])
            obj_grand_total_json['complexObjects'] = int(obj_grand_total_json['complexObjects'])

            main_json[0]['analyticData']['Grand Total'].append(obj_grand_total_json)

            main_json[0]['storageObjects'] = list()
            for storage_obj in storage_objects:
                params['run_id_'] = run_id
                params['object_type_'] = str(storage_obj[0])
                query = db_obj.generate_procedure_call('db_assessment_object_conversion', params)
                db_obj.cursor.execute(query)
                cursor_list = db_obj.cursor.fetchall()[0]
                for c in cursor_list:
                    if c is not None:
                        cursor_name = c
                        break
                cursor = db_obj.conn.cursor(cursor_factory=psycopg2.extras.NamedTupleCursor, name=cursor_name)
                db_details_tuple_ = cursor.fetchone()
                storage_obj_conversion_json = dict(db_details_tuple_._asdict())
                main_json[0]['storageObjects'].append(storage_obj_conversion_json)

            main_json[0]['codeObjects'] = list()
            for code_obj in code_objects:
                params['run_id_'] = run_id
                params['object_type_'] = str(code_obj[0])
                query = db_obj.generate_procedure_call('db_assessment_object_conversion', params)
                db_obj.cursor.execute(query)
                cursor_list = db_obj.cursor.fetchall()[0]
                for c in cursor_list:
                    if c is not None:
                        cursor_name = c
                        break
                cursor = db_obj.conn.cursor(cursor_factory=psycopg2.extras.NamedTupleCursor, name=cursor_name)
                db_details_tuple_ = cursor.fetchone()
                code_obj_conversion_json = dict(db_details_tuple_._asdict())
                main_json[0]['codeObjects'].append(code_obj_conversion_json)

            db_obj.cursor.execute(General.get_special_objects, {'?1': run_id})
            special_objects_list = db_obj.cursor.fetchall()
            main_json[0]['specialObjects'] = list()
            for spc_obj in special_objects_list:
                params['run_id_'] = run_id
                params['object_type_'] = str(spc_obj[0])
                query = db_obj.generate_procedure_call('db_assessment_object_conversion', params)
                db_obj.cursor.execute(query)
                cursor_list = db_obj.cursor.fetchall()[0]
                for c in cursor_list:
                    if c is not None:
                        cursor_name = c
                        break
                cursor = db_obj.conn.cursor(cursor_factory=psycopg2.extras.NamedTupleCursor, name=cursor_name)
                db_details_tuple_ = cursor.fetchone()
                spc_obj_conversion_json = dict(db_details_tuple_._asdict())
                main_json[0]['specialObjects'].append(spc_obj_conversion_json)

            self.logger.debug("Populating migration plan details..", extra={"data": log_data})
            main_json[0]['migrationPlan'] = list()
            params['run_id_'] = run_id
            query = db_obj.generate_procedure_call('dbassessment_retrieve_database_migration_plan', params)
            db_obj.cursor.execute(query)
            cursor_list = db_obj.cursor.fetchall()[0]
            for c in cursor_list:
                if c is not None:
                    cursor_name = c
                    break
            cursor = db_obj.conn.cursor(cursor_factory=psycopg2.extras.NamedTupleCursor, name=cursor_name)
            db_details_tuple_ = cursor.fetchall()

            for object in db_details_tuple_:
                main_json[0]['migrationPlan'].append(dict(object._asdict()))

            log_data["migrationPlan"] = main_json[0]['migrationPlan']
            self.logger.debug("Migration plan details..", extra={"data": log_data})

            # ERROR DATA
            self.add_error_data(run_id_=run_id, db_obj=db_obj, code_objects=code_objects,
                                storage_objects=storage_objects, is_assessment=True, main_json_element=main_json)

            complexity_query = Config.ConfigCls().get_token('EXCEL_REPORTS', 'GET_INTERNAL_REPORTS')
            db_obj.cursor.execute(complexity_query)
            show_complexity = db_obj.cursor.fetchall()[0]
            main_json[0]['is_show_complexity'] = show_complexity[0]

            # Sequence creation
            storage_objects = main_json[0]['analyticData']['Storage Objects']
            code_objects = main_json[0]['analyticData']['Code Objects']
            sequenced_objects = DbUtils().object_type_sequence(storage_objects, code_objects, 'assessment')
            main_json[0]['analyticData']['Storage Objects'] = sequenced_objects['storage_objects']
            main_json[0]['analyticData']['Code Objects'] = sequenced_objects['code_objects']
            storage_objects = main_json[0]['storageObjects']
            code_objects = main_json[0]['codeObjects']
            sequenced_objects = DbUtils().object_type_sequence(storage_objects, code_objects, 'assessment')
            main_json[0]['storageObjects'] = sequenced_objects['storage_objects']
            main_json[0]['codeObjects'] = sequenced_objects['code_objects']

            obj_dependency_data = db_obj.sql_prepare(Discovery.get_dependency_data, run_id)
            main_json[0]['Dependencies'] = json.loads(pd.read_sql(sql=obj_dependency_data,
                                                                  con=db_obj.conn).to_json(orient='records'))

            ext_schema_ref_data = db_obj.sql_prepare(Discovery.get_external_schema_references_data, run_id)
            main_json[0]['ExternalSchemaRef'] = json.loads(pd.read_sql(sql=ext_schema_ref_data,
                                                                       con=db_obj.conn).to_json(orient='records'))

            disc_space = db_obj.sql_prepare(Discovery.get_large_objects_and_special_datatypes, run_id, 'LARGE OBJECT')
            main_json[0]['Disc space'] = json.loads(pd.read_sql(sql=disc_space,
                                                                con=db_obj.conn).to_json(orient='records'))

            special_data_types = db_obj.sql_prepare(Discovery.get_large_objects_and_special_datatypes, run_id,'SPECIAL DATATYPE')
            main_json[0]['Special Datatypes'] = json.loads(pd.read_sql(sql=special_data_types,
                                                                       con=db_obj.conn).to_json(orient='records'))

            partition_type_and_count = db_obj.sql_prepare(Discovery.get_partition_type_and_count, run_id)
            main_json[0]['Partition Details'] = json.loads(pd.read_sql(sql=partition_type_and_count,
                                                                   con=db_obj.conn).to_json(orient='records'))

            synonym_data = dict()
            xml_data = dict()
            json_data = dict()
            # XML
            db_obj.cursor.execute(Analytics.get_xml_occurence_val, {'?1': run_id})
            xml_occurrences_values = db_obj.cursor.fetchall()
            xml_occurrences_list = []
            if xml_occurrences_values:
                for xml_occurrence in xml_occurrences_values:
                    xml_occurrence_details = {}
                    xml_occurrence_details['xml_method_name'] = xml_occurrence[0]
                    xml_occurrence_details['xml_occurrence_count'] = xml_occurrence[1]
                    xml_occurrences_list.append(xml_occurrence_details)
            if not xml_occurrences_list:
                xml_data['xml_occurrences_details'] = '0'
                main_json[0]['xml_occurrences_details'] = xml_data['xml_occurrences_details']
            else:
                xml_data['xml_occurrences_details'] = xml_occurrences_list
            main_json[0]['xml_occurrences_details'] = xml_data['xml_occurrences_details']

            # JSON
            db_obj.cursor.execute(Analytics.get_json_occurence_val, {'?1': run_id})
            json_occurrences_values = db_obj.cursor.fetchall()
            json_occurrences_list = []
            if json_occurrences_values:
                for json_occurrence in json_occurrences_values:
                    json_occurrence_details = {}
                    json_occurrence_details['json_method_name'] = json_occurrence[0]
                    json_occurrence_details['json_occurrence_count'] = json_occurrence[1]
                    json_occurrences_list.append(json_occurrence_details)

            if not json_occurrences_list:
                json_data['json_occurrences_details'] = '0'

            else:
                json_data['json_occurrences_details'] = json_occurrences_list
            main_json[0]['json_occurrences_details'] = json_data['json_occurrences_details']

            # synonyms
            # Same DB
            db_obj.cursor.execute(Analytics.get_synonym_same_db, {'?1': run_id})
            get_synonym_samedb_det = db_obj.cursor.fetchall()
            synonym_samedb_ = []
            if get_synonym_samedb_det:
                for same_db_ in get_synonym_samedb_det:
                    syn_samedb_details = {}
                    syn_samedb_details['pvt_syn_s'] = same_db_[1]
                    syn_samedb_details['pvt_syn_dep_s'] = same_db_[2]
                    syn_samedb_details['pub_syn_s'] = same_db_[3]
                    syn_samedb_details['pub_syn_dep_s'] = same_db_[4]
                    synonym_samedb_.append(syn_samedb_details)
            synonym_data['synonym_samedb_details'] = synonym_samedb_
            main_json[0]['synonym_samedb_details'] = synonym_data['synonym_samedb_details']


            db_obj.cursor.execute(Analytics.get_synonym_diff_db, {'?1': run_id})
            get_synonym_diff_db_det = db_obj.cursor.fetchall()
            synonym_diff_db_ = []
            if get_synonym_diff_db_det:
                for diff_db_ in get_synonym_diff_db_det:
                    syn_diff_db_details = {}
                    syn_diff_db_details['pvt_syn_diff'] = diff_db_[1]
                    syn_diff_db_details['pvt_syn_dep_diff'] = diff_db_[2]
                    syn_diff_db_details['pub_syn_diff'] = diff_db_[3]
                    syn_diff_db_details['pub_syn_dep_diff'] = diff_db_[4]
                    synonym_diff_db_.append(syn_diff_db_details)
            elif get_synonym_diff_db_det == [] :
                syn_diff_db_details = {
                    'pvt_syn_diff': 0,
                    'pvt_syn_dep_diff': 0,
                    'pub_syn_diff': 0,
                    'pub_syn_dep_diff': 0
                }
                synonym_diff_db_.append(syn_diff_db_details)
            synonym_data['synonym_diff_db_details'] = synonym_diff_db_
            main_json[0]['synonym_diff_db_details'] = synonym_data['synonym_diff_db_details']


            # DISCONNECT FROM THE DATABASE
            db_obj.db_disconnect()
            # ADD THE FINAL SCHEMA ASSESSMENT ITEMS
            my_schema_assessment = main_json

            # RETURN THE MAIN SCHEMA ASSESSMENT REPORT
            return my_schema_assessment

        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while creating assessment report.", extra={"data": log_data})
            return {}

    def add_error_data(self, run_id_, db_obj, code_objects, storage_objects, is_assessment, main_json_element):
        prev_object_type = ""
        err_list = list()

        code_objects_list = [c[0].lower() for c in code_objects]
        main_json_element[0]['errorData'] = dict()
        main_json_element[0]['errorData']['Storage Objects'] = list()
        main_json_element[0]['errorData']['Code Objects'] = list()

        ora2pg = RunOra2pgAssessment.RunOra2pgAssessmentCls().validate_ora2pg_migration(run_id_=run_id_)

        if is_assessment:
            report_type = 'assessment'
        else:
            report_type = 'schema_conversion'
        tool_type = "ORA2PG" if ora2pg else "SCT"
        query = "SELECT * FROM dmap.db_assessment_report_errors({0},'{1}','{2}','cur_err')"

        query = query.format(run_id_, tool_type,report_type)

        db_obj.cursor.execute(query)
        cursor_list = db_obj.cursor.fetchall()[0]

        for c in cursor_list:
            if c is not None:
                cursor_name = c
                break

        cursor = db_obj.conn.cursor(cursor_factory=psycopg2.extras.NamedTupleCursor, name=cursor_name)
        object_type_errors = cursor.fetchall()

        for row in object_type_errors:

            object_type = row[0]

            if object_type.lower() == 'mview':
                object_type = 'MATERIALIZED VIEW'
            elif object_type.lower() == 'package':
                object_type = 'PACKAGE BODY'
            elif object_type.lower() == 'dblink':
                object_type = 'DATABASE LINK'

            if prev_object_type != object_type and prev_object_type != "":
                object_error = {
                    "object_type": prev_object_type,
                    "errors": err_list
                }

                if prev_object_type.lower() in code_objects_list:
                    main_json_element[0]['errorData']['Code Objects'].append(object_error)
                else:
                    main_json_element[0]['errorData']['Storage Objects'].append(object_error)
                err_list = list()

            prev_object_type = object_type
            err_list.append({
                "error_code": row[1],
                "error_desc": row[2],
                "total_occurrence": row[3],
                "object_names": row[4],
                "complexity": row[5],
                "doc_reference": row[6],
                "rec_action": row[7]
            })

        if prev_object_type != "":
            object_error = {
                "object_type": prev_object_type,
                "errors": err_list
            }

            if prev_object_type.lower() in code_objects_list:
                print("adding code object " + prev_object_type + " to response")
                main_json_element[0]['errorData']['Code Objects'].append(object_error)
            else:
                print("adding storage object " + prev_object_type + " to response")
                main_json_element[0]['errorData']['Storage Objects'].append(object_error)

    def add_element(self, data_json_, main_json_element):
        for index, row in data_json_.iterrows():
            d = dict(row)
            for k in d:
                if d[k] is None:
                    d[k] = 0
            main_json_element.append(d)


if __name__ == '__main__':
    Converted_Json = FetchDbJsonCls().transform(run_id='20241001105603')
    print(Converted_Json)