# <<<<<<<<<<<<<<<<<<<<< IMPORT STATEMENTS HERE >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
import pandas as pd
import numpy as np

import CodeValidation
from Utils import OracleDatabase, Postgres
from datetime import datetime
import Config
from Queries import Performance_Test


class PerformanceTestParser:
    """
    Used for storing the excel data into the database.
    """

    def __init__(self):
        """
        INITIALIZATION PART
        """
        self.logger = Config.ConfigCls().get_logger('Performance_Test_Parser')

    def process(self, run_id_, excel_location_, object_type_):
        """
        Used for performing the process storing the excel performance test validation inputs.

        :param run_id_: is the specific id for the object storing.
        :param excel_location_: Location with Full excel path for parsing the excel.
        :param object_type_: object type -> function, procedure, view
        :return: returns True or False for process status.
        """
        log_data = {"run_id": run_id_, "obj_type": object_type_}
        try:

            # PARSE THE EXCEL
            self.logger.info("Parsing excel file..'"+str(excel_location_)+"'..", extra={"data": ''})
            my_dataset = self.parser(excel_location_=excel_location_)
            if my_dataset is None:
                return {"status": False}
            else:
                # LOAD THE DATA INTO THE DATABASE
                self.logger.debug("Storing the parser output in db..", extra={"data": log_data})
                objects_:dict = self.store_dataset(dataset_=my_dataset, run_id_=run_id_, object_type_=object_type_)

                # RETURN TRUE FOR PROCESS PASS
                # result = UserDetails.UserDetailsCls().param_json_report(run_id_)
                if objects_ is None:
                    return {"status": True, "invalid_objects": objects_}

                return objects_
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while storing the excel performance test validation inputs.",
                              extra={"data": log_data})
            print(e)
            # RETURN FALSE FOR PROCESS FAIL
            return {"status": False, "message": str(e)}

    def transform_dictionary(self,dictionary_):
        """
        Used for Transforming the dictionary according to the keys

        :param dictionary_: Used for Converting the dictionary keys to different sets.
        :return: Returns the converted dictionary.
        """
        log_data = {"input_dict": dictionary_}
        try:
            # CREATE YOUR SAMPLE DICTIONARY HERE
            t_dictionary = dict()

            # ITERATE THROUGH EACH OF THE KEYS IN THE DICTIONARY
            self.logger.debug("Transforming dictiory..", extra={"data": log_data})
            for key in dictionary_.keys():

                # GET THE OUTPUT FOR THE KEY
                output = Config.ConfigCls().get_token('Performance_Test_Conversion',key.lower())

                if output is not None:
                    t_dictionary[output] = dictionary_[key]

                else:
                    t_dictionary[key] = dictionary_[key]
            log_data["transformed_dict"] = t_dictionary
            return t_dictionary
        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Error occurred while transforming dictionary..", extra={"data": log_data})

    def store_dataset(self, dataset_, run_id_, object_type_):
        """
        Used mainly for storing the dataset into the database information.

        :param dataset_: the dataset which you are going to store into the database
        :return: True or False for process
        """
        log_data = {"run_id": run_id_, "object_type": object_type_}
        try:
            # Parameter validations
            invalid_object_names = []
            parameters_count = []
            for i, r in dataset_.iterrows():
                dataset_dict = dict(r)
                object_name = dataset_dict['OBJECT_NAME']
                param_details = self.get_param_names(run_id_, object_name)
                param_types = param_details.get('param_types').split(',')
                params = param_details.get('param_names').split(',')
                param_values = dataset_dict['ALL_CSV_PARAM'].split(',')
                param_in_out = param_details.get('param_in_out').split(',')
                out_param_count = 0
                if 'OUT' in param_in_out:
                    for p in param_in_out:
                        if p == 'OUT':
                            out_param_count = out_param_count + 1


                filtered_pio = [item for item in param_in_out if item != '']
                filtered_pv = [item for item in param_values if item != '']

                if len(filtered_pv) != len(filtered_pio):
                    parameters_count.append(f'<br><li><span><strong>{object_name}</strong>&nbsp;</span> Expected Input is <strong>{len(filtered_pio)}</strong> ,but got <strong>{len(filtered_pv)}</strong></li>')

                # if param_names_length - out_param_count == param_value_length:
                for c in range(len(params)):
                    if param_types[c].strip().upper() in ['INTEGER', 'SHORTINTEGER', 'LONGINTEGER', 'DECIMAL',
                                                          'SHORTDECIMAL', 'NUMBER'] and (param_in_out[c] != 'OUT' and not param_values[c].strip().replace('.', '').isnumeric()):
                        # if param_in_out[c] != 'OUT' and not param_values[c].strip().replace('.', '').isnumeric():
                        # invalid_object_names.append(object_name)
                        invalid_object_names.append({
                            'invalid_object': object_name,
                            'expected_data_type': param_types[c].strip().upper(),
                            'received': param_values[c]
                        })
                # else:
                #     # invalid_object_names.append(object_name)
                #     print(invalid_object_names)

            if len(parameters_count):
                list_to_str = ''.join(parameters_count)
                html_template = f'<p>The following {object_type_} have parameter mismatches, make the necessary adjustments and re-upload. </p><ul>{list_to_str}</ul>'
                return {'status': False, 'message': html_template}

            if len(invalid_object_names) != 0:
                objects_list = ''.join([
                                           f"<li> {obj['invalid_object']} Expected - {obj['expected_data_type']}, but got: {obj['received']}</li>"
                                           for obj in invalid_object_names])
                html_message = f'<p>The following objects have invalid parameter types:</p><ul>{objects_list}</ul>'
                return {'status': False, 'message': html_message}
            
            # CREATE YOUR DATABASE OBJECT
            db_obj = Postgres.PostgresCls()

            # CREATE A CONNECTION TO THE MYSQL DATABASE
            db_obj.db_connect()

            # BEFORE TRUNCATING DATA FROM PARAMETER TABLE, MOVE DATA TO ARCHIVE TABLE
            self.logger.info("Moving parameter_value_store table data to archive table..", extra={"data": log_data})
            self.copy_parameters_value_store_data_to_archive(run_id=run_id_, object_type=object_type_)
            self.logger.info("Moving parameter_execution table data to archive table..", extra={"data": log_data})
            self.copy_parameters_execution_to_archive(run_id=run_id_, object_type=object_type_)

            # REMOVE ALL THE OLD DATA FOR THE SELECTIVE RUN ID

            my_query = Performance_Test.clear_param_value_store

            print(my_query)
            # EXECUTE THE QUERY
            db_obj.cursor.execute(my_query, {'?1': str(run_id_), '?2': str(object_type_).upper()})
            db_obj.commit_changes()
            self.logger.debug("Deleting the data related to run_id: '"+str(run_id_)+"' and object_type: '"+
                             str(object_type_)+"' from parameter_value_store.", extra={"data": log_data})
            delete_param_exe_query = Performance_Test.clear_param_execution
            print(delete_param_exe_query)
            db_obj.cursor.execute(delete_param_exe_query, {'?1': str(run_id_), '?2': str(object_type_).upper()})

            # COMMIT THE QUERY
            db_obj.commit_changes()
            self.logger.debug("Deleted the data related to run_id: '" + str(run_id_) + "' and object_type: '" +
                              str(object_type_) + "' from parameter_value_store.", extra={"data": log_data})

            created_date_time = datetime.now()
            test_id = int(str(datetime.timestamp(created_date_time)).replace('.', ''), 10)

            # ITERATE THROUGH EACH OF THESE ROWS AND ITEMS
            self.logger.debug("Storing dataset details into performance_value_store table..", extra={"data": log_data})
            for index, row in dataset_.iterrows():

                # INITIALIZE YOUR REQUIRED HASH MAPPINGS TO THE DICTIONARY
                my_dataset_dict = dict(row)

                object_name = my_dataset_dict['OBJECT_NAME']

                my_dataset_dict['test_id'] = test_id
                my_dataset_dict['created_date'] = created_date_time
                my_dataset_dict['run_id'] = run_id_
                my_dataset_dict['object_type'] = object_type_
                try:
                    self.logger.debug("Fetching the parameter names of '"+str(object_name)+"'.", extra={"data": log_data})
                    my_dataset_dict['ALL_CSV_PARAM_NAME'] = self.get_param_names(run_id_, object_name).get('param_names')

                    # TRANSFORM THOSE DICTIONARY ITEMS
                    t_dataset_dict = self.transform_dictionary(dictionary_=my_dataset_dict)

                    # CREATE THE CALL STATEMENT FOR THE MYSQL QUERY
                    my_query = db_obj.generate_procedure_call_null(
                        procedure_name=Performance_Test.proc_store_performance_details,
                        mapped_data=t_dataset_dict)

                    print(my_query)

                    # EXECUTE THE QUERY
                    db_obj.cursor.execute(my_query)

                    # COMMIT THE QUERY
                    db_obj.commit_changes()
                except Exception as error:
                    log_data["error"] = str(error)
                    log_data["mapped_data"] = my_dataset_dict
                    self.logger.error("Exception occurred while inserting parameter values.", extra={"data": log_data})

            # CLOSE CONNECTION TO THE MYSQL DATABASE
            db_obj.db_disconnect()
            self.logger.info("Stored the dataset into the database Successfully.", extra={"data": log_data})
        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while storing dataset values in parameter_value_store.",
                              extra={"data": log_data})
            raise Exception(error)

    def parser(self, excel_location_):
        """
        Used for parsing the excel file.

        :param run_id_: is the specific id for the object storing.
        :param excel_location_: Location with Full excel path for parsing the excel.
        :return: returns a pandas dataframe object for usage.
        """
        log_data = {"input_file": str(excel_location_)}
        try:
            # GET THE INPUT FILE
            input_file = excel_location_

            self.logger.debug("Reading excel file into dataFrame..", extra={"data": log_data})
            # PARSE THE EXCEL FILE INTO THE PANDAS DATA FRAME
            excel_dataset = pd.read_excel(input_file)

            # REPLACE ALL NAN'S WITH null
            excel_dataset = excel_dataset.replace(np.nan, '', regex=True)

            # ITERATE THROUGH EACH OF THE COLUMN NAMES
            self.logger.debug("Fetching the parameter values from dataFrame..", extra={"data": log_data})
            for column_name in excel_dataset.filter(like='Param', axis=1).columns.tolist():

                # IF THE COLUMN IS ALREADY DEFINED IN THE DATASET, THEN APPEND
                if 'ALL_CSV_PARAM' in excel_dataset.columns.tolist():
                    excel_dataset['ALL_CSV_PARAM'] = excel_dataset['ALL_CSV_PARAM'] + "," + excel_dataset[
                        column_name].astype(str)

                # IF THE COLUMN IS NOT DEFINED , CREATE A NEW COLUMN AND ADD THE VALUE TO IT
                else:
                    excel_dataset['ALL_CSV_PARAM'] = excel_dataset[column_name].astype(str)

            self.logger.debug("Getting only required columns ('OBJECT_NAME', 'ALL_CSV_PARAM')..",
                              extra={"data": log_data})
            # RETAIN ONLY THE REQUIRED COLUMNS
            excel_dataset = excel_dataset[['OBJECT_NAME', 'ALL_CSV_PARAM']]

            # REPLACE THE EXCESS COMMAS USED FOR THE APPENDING OPERATIONS
            excel_dataset['ALL_CSV_PARAM'] = excel_dataset['ALL_CSV_PARAM'].str.replace(r'[,]+$', '').astype('str')
            self.logger.debug("parsed excel file into dataFrame..", extra={"data": log_data})
            # RETURNS THE PANDAS DATASET
            return excel_dataset
        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while parsing uploaded performance file..", extra={"data": log_data})
            print("Exception occurred in Performance_Test_Parser: parser ", error)

    def get_param_names(self, run_id, object_name):
        log_data = {"run_id": run_id, "object_name": object_name}
        try:
            param_names = ''
            param_types = ''
            param_in_out = ''
            orc_db = CodeValidation.CodeValidationCls().get_source_db_details(run_id_=run_id)
            db_oracle = OracleDatabase.OracleDatabaseCls()
            db_oracle.db_connect(user_=orc_db.user, pass_=orc_db.password, host_=orc_db.host,
                                 port_=orc_db.port, sid_=orc_db.sid, is_sid=orc_db.is_sid,
                                 db_type=orc_db.db_type,dsn=orc_db.dsn)
            get_obj_arg_statement = str(Performance_Test.fetch_param_names.replace('%(?1)s', orc_db.schema.upper()).
                                        replace('%(?2)s', object_name.upper()))

            log_data["get_obj_arg_query"] = get_obj_arg_statement
            self.logger.debug("Query to fetch object parameter names..", extra={"data": log_data})
            db_oracle.cursor.execute(get_obj_arg_statement)
            res = db_oracle.cursor.fetchall()
            if len(res) > 0:
                param_name_list = [t[6] for t in res]
                param_type_list = [t[10] for t in res]
                param_in_out = [t[14] for t in res]
                param_types = ",".join(param_type_list)
                param_names = ", ".join(param_name_list)
                param_in_out = ",".join(param_in_out)
                
            log_data.pop("get_obj_arg_query")
            log_data["param_names"] = param_names
            self.logger.debug("Fetched parameter names of '"+str(object_name)+"' successfully.", extra={"data": log_data})
            return {"param_names": param_names, "param_types": param_types, "param_in_out": param_in_out}
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while fetching param names of '"+str(object_name)+"'.",
                              extra={"data": log_data})
            print(e)
            return {"param_names": '', "param_types": '', "param_in_out": ''}

    def copy_parameters_value_store_data_to_archive(self, run_id, object_type):
        log_data = {"run_id": run_id, "object_type": object_type}
        try:
            # CREATE YOUR DATABASE OBJECT
            db_obj = Postgres.PostgresCls()

            # CREATE A CONNECTION TO THE MYSQL DATABASE
            db_obj.db_connect()
            self.logger.debug("Preparing query to fetch the data related to run_id: '"+str(run_id)+"' and object_type: '"+
                              str(object_type)+"' from parameter_value_store.", extra={"data": log_data})

            fetch_data_from_value_store = Performance_Test.fetch_param_value_store

            db_obj.cursor.execute(fetch_data_from_value_store, {'?1': str(run_id), '?2': str(object_type)})
            data_from_value_store = db_obj.cursor.fetchall()

            self.logger.debug("storing backup of parameter_value_store in archive table.",
                              extra={"data": log_data})
            for row in data_from_value_store:
                mapped_data = {"TEST_ID": row[0], "OBJECT_ID": row[1], "OBJECT_NAME": row[2],
                               "PARAMETERS_VALUE": row[3],
                               "PARAMETERS_NAME": row[4], "CREATED_DATE": row[5]}
                my_query = db_obj.generate_table_insert(table_name='parameter_value_store_archive',
                                                        limit_keys_=['TEST_ID', 'OBJECT_ID',
                                                                     'OBJECT_NAME', 'PARAMETERS_VALUE',
                                                                     'PARAMETERS_NAME', 'CREATED_DATE'
                                                                     ],
                                                        mapped_data=mapped_data,
                                                        ignore_duplicate=True)
                print(my_query)
                db_obj.cursor.execute(my_query)
                db_obj.commit_changes()
            db_obj.db_disconnect()
            self.logger.debug("Backup of parameter_value_store data completed.", extra={"data": log_data})
        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while taking backup of value store data.", extra={"data": log_data})

    def copy_parameters_execution_to_archive(self, run_id, object_type):
        log_data = {"run_id": run_id, "object_type": object_type}
        try:
            # CREATE YOUR DATABASE OBJECT
            db_obj = Postgres.PostgresCls()

            # CREATE A CONNECTION TO THE MYSQL DATABASE
            db_obj.db_connect()
            self.logger.debug(
                "Preparing query to fetch the data related to run_id: '" + str(run_id) + "' and object_type: '" +
                str(object_type) + "' from parameter_execution table.", extra={"data": log_data})

            fetch_query_from_execution_table = Performance_Test.fetch_param_execution

            db_obj.cursor.execute(fetch_query_from_execution_table, {'?1': str(run_id), '?2':str(object_type)})
            existing_data_in_execution_table = db_obj.cursor.fetchall()
            self.logger.debug("storing backup of parameter_execution data in archive table.", extra={"data": log_data})
            for obj in existing_data_in_execution_table:
                mapped_data_ = {"test_id": obj[0], "object_id": obj[1],
                                "object_execution_status": obj[2], "source_execution_time": obj[3],
                                "target_execution_time": obj[4], "executed_date": obj[5]}
                print(mapped_data_)
                my_query = db_obj.generate_table_insert(table_name='parameter_execution_archive',
                                                        limit_keys_=['test_id', 'object_id',
                                                                     'object_execution_status', 'source_execution_time',
                                                                     'target_execution_time', 'executed_date'],
                                                        mapped_data=mapped_data_,
                                                        ignore_duplicate=True)
                print(my_query)
                db_obj.cursor.execute(my_query)
                db_obj.commit_changes()
            db_obj.db_disconnect()
            self.logger.debug("Backup of parameter_execution data completed.", extra={"data": log_data})
        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while taking backup of parameter_execution data.", extra={"data": log_data})


if __name__ == '__main__':
    my_dataset = PerformanceTestParser().parser(excel_location_='D:\DMAP TEST\performaceBenchMarksfunction.xlsx')
    PerformanceTestParser().store_dataset(run_id_="20201014174536",
                                          object_type_="function",
                                          dataset_=my_dataset)
