import os
import subprocess
import sys
from datetime import datetime
from time import sleep

import Config
from Queries import BackUpRestore, General
from Utils import OracleDB, PGDB, Pg_Database_Utils, Postgres, DbConfig, CommonUtils
from Vault import HashicorpVault


class Rehydrate:
    """
    Class provide helper methods to do backup and restore databases
    """

    def __init__(self):
        """
        Initialize object related statements here.
        """
        self.logger = Config.ConfigCls().get_logger('Rehydrate')
        self.ora_utils_path = Config.ConfigCls().get_token('Backup_Restore_DB', 'oracle_utils_path')
        self.pg_utils_path = Config.ConfigCls().get_token('Backup_Restore_DB', 'pg_utils_path')

    def exec_query(self, query_):

        log_data = {"query": query_}
        try:
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            self.logger.debug("Executing query", extra={"data": log_data})

            db_obj.cursor.execute(*query_)
            records = db_obj.cursor.fetchall()
            db_obj.commit_changes()
            self.logger.debug("Query execution success", extra={"data": log_data})
            db_obj.db_disconnect()
            return records
        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while executing query.", extra={"data": log_data})

    def get_source_db_details(self, run_id):
        log_data = {"run_id": run_id}
        try:
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            self.logger.debug("Preparing query to fetch source db details.", extra={"data": log_data})
            sel_query = BackUpRestore.get_source_db_details, {'?1': run_id}
            records = Rehydrate().exec_query(query_= sel_query)
            records = CommonUtils.to_decrypt_source_target_db_passwords(records)
            user_name = ''
            password = ''
            if Config.ConfigCls().get_token('VAULT', 'secret_storage_type').lower() == 'hashi_vault':
                self.logger.info("Fetching source db username, password from vault.", extra={"data": log_data})
                secret_list = HashicorpVault.VaultServiceCls().fetch_secret_list()
                if secret_list and secret_list.get(str(run_id)):
                    user_name = secret_list.get(str(run_id))['SOURCE_DB_USERNAME']
                    password = secret_list.get(str(run_id))['SOURCE_DB_PASSWORD']
                    db_obj.cursor.execute(General.decrypt_password_details,
                                          {'?1': password, '?2': DbConfig.encryption_key})
                    password = db_obj.cursor.fetchone()[0]
            else:
                user_name = records[0][0]
                password = records[0][1]

            if user_name == '' or password == '':
                raise Exception("Source db username/password can't be empty")

            db_type = records[0][6]
            self.logger.info("Source db type: '"+str(db_type)+"'.", extra={"data": log_data})
            if db_type.lower() == 'oracle':
                self.logger.debug("Initializing oracle db object with required parameters", extra={"data": log_data})
                oracle_db = OracleDB.OracleDBClass()
                oracle_db.user = user_name
                oracle_db.password = password
                oracle_db.host = records[0][2]
                oracle_db.port = records[0][3]
                oracle_db.sid = records[0][4]
                oracle_db.schema = str(records[0][5]).upper()
                oracle_db.db_type = records[0][6]
                oracle_db.backup_dir_name = records[0][7]
                oracle_db.service_name = records[0][9]
                oracle_db.is_sid = records[0][10]
                log_data["orcl_obj"] = oracle_db
                self.logger.debug("Initialized oracle db object with required parameters",
                                  extra={"data": log_data})
                return oracle_db
            elif 'postgresql' in db_type.lower():
                self.logger.debug("Initializing postgresql db object with required parameters", extra={"data": log_data})
                pg_db = PGDB.PGDBClass()
                pg_db.db_type = records[0][6]
                pg_db.schema = records[0][5]
                pg_db.host = records[0][2]
                pg_db.port = records[0][3]
                pg_db.user = user_name
                pg_db.password = password
                pg_db.database = records[0][8]
                log_data["pg_obj"] = pg_db
                self.logger.debug("Initialized postgresql db object with required parameters",
                                  extra={"data": log_data})
                db_obj.db_disconnect()
                return pg_db
        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while creating source db object.", extra={"data": log_data})
            raise Exception("Error occurred while getting source db details: " + str(error))

    def get_target_db_details(self, run_id):
        log_data = {"run_id": run_id}
        try:
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            self.logger.debug("Preparing query to fetch target db details.", extra={"data": log_data})
            sel_query = BackUpRestore.get_target_db_details, {'?1': run_id}
            records = Rehydrate().exec_query(query_=sel_query)
            records = CommonUtils.to_decrypt_source_target_db_passwords(records)
            user_name = ''
            password = ''
            if Config.ConfigCls().get_token('VAULT', 'secret_storage_type').lower() == 'hashi_vault':
                self.logger.info("Fetching target db username, password from vault.", extra={"data": log_data})
                # FETCHING TARGET_DB_USERNAME, TARGET_DB_PASSWORD FROM VUALT
                secret_list = HashicorpVault.VaultServiceCls().fetch_secret_list()
                if secret_list and secret_list.get(str(run_id)):
                    user_name = secret_list.get(str(run_id))['TARGET_DB_USERNAME']
                    password = secret_list.get(str(run_id))['TARGET_DB_PASSWORD']
                    db_obj.cursor.execute(General.decrypt_password_details,
                                          {'?1': password, '?2': DbConfig.encryption_key})
                    password = db_obj.cursor.fetchone()[0]
            else:
                user_name = records[0][3]
                password = records[0][4]

            if user_name == '' or password == '':
                raise Exception("Target db username/password can't be empty")

            db_type = records[0][0]
            self.logger.info("Source db type: '" + str(db_type) + "'.", extra={"data": log_data})
            if 'postgresql' in db_type.lower():
                self.logger.debug("Initializing postgresql db object with required parameters", extra={"data": log_data})
                pg_db = PGDB.PGDBClass()
                pg_db.db_type = records[0][0]
                pg_db.host = records[0][1]
                pg_db.port = records[0][2]
                pg_db.user = user_name
                pg_db.password = password
                pg_db.database = records[0][5]
                self.logger.debug("Initialized postgresql db object with required parameters", extra={"data": log_data})
                return pg_db
            elif db_type.lower() == 'oracle':
                self.logger.debug("Initializing orcl db object with required parameters", extra={"data": log_data})
                oracle_db = OracleDB.OracleDBClass()
                oracle_db.user = user_name
                oracle_db.password = password
                oracle_db.host = records[0][1]
                oracle_db.port = records[0][2]
                oracle_db.sid = ''  # TODO - no support in MySQL table now. No column to capture this data for target DB
                oracle_db.schema = ''  # TODO no support in MySQL table now. No column to capture this data for target DB
                oracle_db.db_type = records[0][0]
                oracle_db.backup_dir_name = records[0][6]
                oracle_db.service_name = records[0][7]
                self.logger.debug("Initialized orcl db object with required parameters", extra={"data": log_data})
                db_obj.db_disconnect()
                return oracle_db

        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while creating target db object.", extra={"data": log_data})
            raise Exception("Error occurred while getting target db details: " + str(error))

    def get_backup_list(self, run_id):
        log_data = {"run_id": run_id}
        backup_list = []
        try:
            get_query = BackUpRestore.get_backup_list, {'?1': str(run_id)}
            log_data['query'] = get_query
            self.logger.debug("Prepared query to fetch backup list", extra={"data": log_data})
            records = self.exec_query(query_=get_query)
            for row in records:
                print(row)
                is_source = (bool(row[1]))
                if is_source:
                    type_query = BackUpRestore.get_source_type, {'?1': str(run_id)}
                else:
                    type_query = BackUpRestore.get_target_type, {'?1': str(run_id)}
                type_res = self.exec_query(query_=type_query)
                db_type = type_res[0][0]
                backup_list.append({
                    'backup_id': row[0],
                    'db_type': db_type,
                    'oracle_backup_dir_name': row[2] if row[2] is not None else '',
                    'oracle_service_name': row[3] if row[3] is not None else '',
                    'pg_backup_dir_path': row[4] if row[4] is not None else '',
                    'file_name': row[5],
                    'status': row[6],
                    'logs': row[7] if row[7] is not None else '',
                    'created_date': str(row[8])
                })
            log_data['backup_list'] = backup_list
            self.logger.debug("Returning Backup list", extra={"data": log_data})
            return backup_list
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while fetching backup list", extra={"data": log_data})
            return []

    def get_restore_list(self, run_id):
        log_data = {"run_id": run_id}
        restore_list = []
        try:
            get_query = BackUpRestore.get_restore_list, {'?1': str(run_id)}
            log_data['query'] = get_query
            self.logger.debug("Prepared query to fetch restore list", extra={"data": log_data})
            records = self.exec_query(query_=get_query)
            for row in records:
                is_source = (bool(row[1]))
                if is_source:
                    type_query = BackUpRestore.get_source_type, {'?1': str(run_id)}
                else:
                    type_query = BackUpRestore.get_target_type, {'?1': str(run_id)}
                type_res = self.exec_query(query_=type_query)
                db_type = type_res[0][0]
                restore_list.append({
                    'restore_id': row[0],
                    'db_type': db_type,
                    'oracle_backup_dir_name': row[2] if row[2] is not None else '',
                    'oracle_service_name': row[3] if row[3] is not None else '',
                    'pg_backup_dir_path': row[4] if row[4] is not None else '',
                    'file_name': row[5],
                    'status': row[6],
                    'logs': row[7] if row[7] is not None else '',
                    'created_date': str(row[8])
                })
            log_data['restore_list'] = restore_list
            self.logger.debug("Returning Restore list", extra={"data": log_data})
            return restore_list
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while fetching restore list", extra={"data": log_data})
            return []

    def backup(self, run_id, params):
        log_data = {"run_id": run_id, "params": params}
        try:
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()

            self.logger.debug("Fetch source db details..", extra={"data": log_data})
            source_db_details = Rehydrate().get_source_db_details(run_id)
            self.logger.debug("Fetch target db details..", extra={"data": log_data})
            target_db_details = Rehydrate().get_target_db_details(run_id)

            is_source = True if params["backup_database"] == 'source' or params["backup_database"] == 'both' else False
            is_target = True if params["backup_database"] == 'target' or params["backup_database"] == 'both' else False

            source_backup_output = {}
            if is_source:

                # STORE BACKUP DETAILS
                self.logger.debug("Store backup details", extra={"data": log_data})
                backup_id = int(datetime.now().strftime("%Y%m%d%H%M%S"))
                mapped_data_ = dict()
                mapped_data_['backup_id'] = backup_id
                mapped_data_['run_id'] = str(run_id)
                mapped_data_['is_source'] = int(True)
                mapped_data_['oracle_backup_dir_name'] = params["oracle_backup_dir_name"]
                mapped_data_['oracle_service_name'] = params["oracle_service_name"]
                mapped_data_['pg_backup_dir_path'] = ''
                mapped_data_['file_name'] = params["file_name"]
                mapped_data_['status'] = 'In Progress'
                insert_query = db_obj.generate_table_insert(table_name='db_backup_details',
                                                            limit_keys_=['backup_id', 'run_id', 'is_source',
                                                                         'oracle_backup_dir_name',
                                                                         'oracle_service_name', 'pg_backup_dir_path',
                                                                         'file_name', 'status'],
                                                            mapped_data=mapped_data_)
                log_data["mapping_data"] = mapped_data_
                self.logger.debug("Inserting db backup details ..", extra={"data": log_data})
                self.logger.info("Inserting db backup details ..", extra={"data": ''})
                log_data.pop("mapping_data")
                db_obj.cursor.execute(insert_query)
                db_obj.commit_changes()
                self.logger.debug("Inserted backup info into db_backup_details table", extra={"data": log_data})

                # RUN BACKUP
                unsupported_source = False
                if source_db_details.db_type.lower() == 'oracle':
                    print('Backup: Source DB is Oracle')
                    self.logger.debug("Run backup process", extra={"data": log_data})
                    db_details = {'user': source_db_details.user, 'password': source_db_details.password,
                                  'host': source_db_details.host, 'port': source_db_details.port,
                                  'alias': source_db_details.sid, 'schema': source_db_details.schema,
                                  'service_name': params['oracle_service_name'],
                                  'directory': params["oracle_backup_dir_name"], 'dump_file': params["file_name"]}
                    dummy_db_details = db_details.copy()
                    dummy_db_details['user'] = "XXXXXXX"
                    dummy_db_details['password'] = "XXXXXXX"
                    log_data["db_details"] = dummy_db_details
                    self.logger.info("Initiating Oracle (source db) back up..", extra={"data": log_data})
                    log_data.pop("db_details")
                    source_backup_output = Rehydrate().backup_oracle_db(db_details)
                else:
                    unsupported_source = True
                    source_backup_output = {'success': False,
                                            'details': 'Backup failed as Source DB is not supported yet'}

                # UPDATE STATUS AND LOGS
                self.logger.debug("Update backup details with status and logs", extra={"data": log_data})
                log_data['source_backup_output'] = source_backup_output
                status = "Failed" if unsupported_source else ("Completed" if source_backup_output["success"]
                                                              else "Completed with Errors")
                self.logger.debug("Backup process " + status, extra={"data": log_data})

                db_obj.cursor.execute(BackUpRestore.update_backup_query, {'?1': status, '?2':db_obj.sanitize_input(source_backup_output['details']), '?3':str(backup_id)})
                db_obj.commit_changes()
                log_data.pop("source_backup_output")
                log_data["update_query"] = BackUpRestore.update_backup_query, {'?1': status, '?2':db_obj.sanitize_input(source_backup_output['details']), '?3':str(backup_id)}
                self.logger.debug("Updated backup details with status and logs", extra={"data": log_data})

            target_backup_output = {}
            if is_target:

                # STORE BACKUP DETAILS
                self.logger.debug("Store backup details", extra={"data": log_data})
                sleep(1)
                backup_id = int(datetime.now().strftime("%Y%m%d%H%M%S"))
                mapped_data_ = dict()
                mapped_data_['backup_id'] = backup_id
                mapped_data_['run_id'] = str(run_id)
                mapped_data_['is_source'] = int(False)
                mapped_data_['oracle_backup_dir_name'] = ''
                mapped_data_['oracle_service_name'] = ''
                mapped_data_['pg_backup_dir_path'] = params["pg_backup_dir_path"]
                mapped_data_['file_name'] = params["file_name"]
                mapped_data_['status'] = 'In Progress'
                insert_query = db_obj.generate_table_insert(table_name='db_backup_details',
                                                            limit_keys_=['backup_id', 'run_id', 'is_source',
                                                                         'oracle_backup_dir_name',
                                                                         'oracle_service_name', 'pg_backup_dir_path',
                                                                         'file_name', 'status'],
                                                            mapped_data=mapped_data_)
                log_data["mapping_data"] = mapped_data_
                self.logger.debug("Inserting db backup details ..", extra={"data": log_data})
                log_data.pop("mapping_data")
                db_obj.cursor.execute(insert_query)
                db_obj.commit_changes()
                self.logger.debug("Inserted backup info into db_backup_details table", extra={"data": log_data})

                # RUN BACKUP
                unsupported_target = False
                if 'postgresql' in target_db_details.db_type.lower():
                    if self.path_exists(params["pg_backup_dir_path"]):
                        print('Backup: Target DB is Postgres')
                        self.logger.debug("Run backup process", extra={"data": log_data})
                        db_details = {'user': target_db_details.user, 'schema': source_db_details.schema.lower(),
                                      'host': target_db_details.host, 'port': target_db_details.port,
                                      'dump_file': params["file_name"], 'db_name': target_db_details.database,
                                      'password': target_db_details.password,
                                      'postgres_backup_dir_path': params["pg_backup_dir_path"]}
                        dummy_db_details = db_details.copy()
                        dummy_db_details['user'] = "XXXXXXX"
                        dummy_db_details['password'] = "XXXXXXX"
                        log_data["db_details"] = dummy_db_details
                        self.logger.info("Initiating postgres (target db) back up..", extra={"data": ''})
                        self.logger.debug("Initiating postgres (target db) back up..", extra={"data": log_data})
                        log_data.pop("db_details")
                        target_backup_output = Rehydrate().backup_postgres_db(db_details)
                    else:
                        self.logger.info("Backup failed as specified backup directory ({})"
                                         " doesn't exist".format(params["pg_backup_dir_path"]),
                                         extra={"data": ''})
                        self.logger.debug("Backup failed as specified backup directory ({})"
                                         " doesn't exist".format(params["pg_backup_dir_path"]),
                                         extra={"data": log_data})
                        target_backup_output = {'success': False,
                                                'details': "Backup failed as specified backup directory ({}) "
                                                           "doesn't exist".format(params["pg_backup_dir_path"])}
                else:
                    unsupported_target = True
                    target_backup_output = {'success': False,
                                            'details': 'Backup failed as Target DB is not supported yet'}

                # UPDATE STATUS AND LOGS
                self.logger.debug("Update backup details with status and logs", extra={"data": log_data})
                log_data['target_backup_output'] = target_backup_output
                status = "Failed" if unsupported_target else ("Completed" if target_backup_output["success"]
                                                              else "Completed with Errors")
                self.logger.debug("Backup process is " + status, extra={"data": log_data})
                db_obj.cursor.execute(BackUpRestore.update_backup_query,
                                      {'?1': status, '?2': db_obj.sanitize_input(target_backup_output['details']),
                                       '?3': str(backup_id)})
                db_obj.commit_changes()
                log_data.pop("target_backup_output")
                log_data["update_query"] = BackUpRestore.update_backup_query,{'?1': status, '?2': db_obj.sanitize_input(target_backup_output['details']),'?3': str(backup_id)}
                self.logger.debug("Updated backup details with status and logs", extra={"data": log_data})

            overall_success = True
            if is_source and not source_backup_output['success']:
                overall_success = False
            if is_target and not target_backup_output['success']:
                overall_success = False
            if not is_source and not is_target:
                overall_success = False

            log_data['overall_success'] = overall_success
            self.logger.info("Backup overall process is over", extra={"data": ''})
            self.logger.debug("Backup overall process is over", extra={"data": log_data})
            return overall_success
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while taking backup.", extra={"data": log_data})
            print(e)
            return False

    def restore(self, params):
        log_data = {"params": params}
        try:
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()

            get_query = BackUpRestore.get_backup_restore, {'?1': str(params['backup_id'])}
            log_data['query'] = BackUpRestore.get_backup_restore, {'?1': str(params['backup_id'])}
            self.logger.debug("Prepared query to fetch backup info", extra={"data": log_data})
            records = self.exec_query(query_= get_query)
            if records and len(records):
                backup_id = str(params['backup_id'])
                run_id = str(records[0][0])
                is_source = bool(records[0][1])
                oracle_backup_dir_name = records[0][2]
                oracle_service_name = records[0][3]
                pg_backup_dir_path = records[0][4]
                file_name = records[0][5]

                self.logger.debug("Fetch source db details..", extra={"data": log_data})
                source_db_details = Rehydrate().get_source_db_details(run_id)
                self.logger.debug("Fetch target db details..", extra={"data": log_data})
                target_db_details = Rehydrate().get_target_db_details(run_id)

                source_restore_output = {}
                if is_source:
                    # STORE RESTORE DETAILS
                    self.logger.debug("Store restore details", extra={"data": log_data})
                    restore_id = int(datetime.now().strftime("%Y%m%d%H%M%S"))
                    mapped_data_ = dict()
                    mapped_data_['restore_id'] = restore_id
                    mapped_data_['backup_id'] = str(backup_id)
                    mapped_data_['status'] = 'In Progress'
                    insert_query = db_obj.generate_table_insert(table_name='db_restore_details',
                                                                limit_keys_=['restore_id', 'backup_id', 'status'],
                                                                mapped_data=mapped_data_)

                    log_data["mapping_data"] = mapped_data_
                    self.logger.debug("Inserting db restore details ..", extra={"data": log_data})
                    log_data.pop("mapping_data")
                    db_obj.cursor.execute(insert_query)
                    db_obj.commit_changes()
                    self.logger.debug("Inserted restore info into db_restore_details table", extra={"data": log_data})

                    # RUN RESTORE
                    unsupported_source = False
                    if source_db_details.db_type.lower() == 'oracle':
                        print('Restore: Source DB is Oracle')
                        db_details = {'user': source_db_details.user, 'password': source_db_details.password,
                                      'host': source_db_details.host, 'port': source_db_details.port,
                                      'alias': source_db_details.sid, 'schema': source_db_details.schema,
                                      'service_name': oracle_service_name,
                                      'directory': oracle_backup_dir_name, 'dump_file': file_name}
                        dummy_db_details = db_details.copy()
                        dummy_db_details['user'] = "XXXXXXX"
                        dummy_db_details['password'] = "XXXXXXX"
                        log_data["db_details"] = dummy_db_details
                        self.logger.info("Initiating Oracle (source db) restore..", extra={"data": ''})
                        self.logger.debug("Initiating Oracle (source db) restore..", extra={"data": log_data})
                        log_data.pop("db_details")
                        source_restore_output = Rehydrate().restore_oracle_db(db_details)
                    else:
                        unsupported_source = True
                        source_restore_output = {'success': False,
                                                 'details': 'Restore failed as Source DB is not supported yet'}

                    # UPDATE STATUS AND LOGS
                    self.logger.debug("Update restore details with status and logs", extra={"data": log_data})
                    log_data['source_restore_output'] = source_restore_output
                    status = "Failed" if unsupported_source else ("Completed" if source_restore_output["success"]
                                                                  else "Completed with Errors")
                    self.logger.debug("Restore process " + status, extra={"data": log_data})
                    update_query = BackUpRestore.update_restore_query
                    db_obj.cursor.execute(BackUpRestore.update_restore_query, {'?1': status, '?2': str(
                        db_obj.sanitize_input(source_restore_output['details'])), '?3': str(restore_id)})
                    log_data.pop("source_restore_output")
                    log_data["update_query"] = update_query
                    self.logger.debug("Updated restore details with status and logs", extra={"data": log_data})

                target_restore_output = {}
                if not is_source:

                    # STORE BACKUP DETAILS
                    self.logger.debug("Store restore details", extra={"data": log_data})
                    restore_id = int(datetime.now().strftime("%Y%m%d%H%M%S"))
                    mapped_data_ = dict()
                    mapped_data_['restore_id'] = restore_id
                    mapped_data_['backup_id'] = str(backup_id)
                    mapped_data_['status'] = 'In Progress'
                    insert_query = db_obj.generate_table_insert(table_name='db_restore_details',
                                                                limit_keys_=['restore_id', 'backup_id', 'status'],
                                                                mapped_data=mapped_data_)
                    log_data["mapping_data"] = mapped_data_
                    self.logger.debug("Inserting db restore details ..", extra={"data": log_data})
                    log_data.pop("mapping_data")
                    db_obj.cursor.execute(insert_query)
                    db_obj.commit_changes()
                    self.logger.info("Inserted restore info into db_restore_details table", extra={"data": ''})
                    self.logger.debug("Inserted restore info into db_restore_details table", extra={"data": log_data})

                    # RUN BACKUP
                    unsupported_target = False
                    if 'postgresql' in target_db_details.db_type.lower():
                        if self.path_exists(os.path.join(pg_backup_dir_path, file_name)):
                            print('Restore: Target DB is Postgres')
                            db_details = {'user': target_db_details.user, 'schema': source_db_details.schema.lower(),
                                          'host': target_db_details.host, 'port': target_db_details.port,
                                          'dump_file': file_name, 'db_name': target_db_details.database,
                                          'password': target_db_details.password,
                                          'postgres_backup_dir_path': pg_backup_dir_path}
                            dummy_db_details = db_details.copy()
                            dummy_db_details['user'] = "XXXXXXX"
                            dummy_db_details['password'] = "XXXXXXX"
                            log_data["db_details"] = dummy_db_details
                            self.logger.info("Initiating postgres (target db) restore..", extra={"data": ''})
                            self.logger.debug("Initiating postgres (target db) restore..", extra={"data": log_data})
                            log_data.pop("db_details")
                            target_restore_output = Rehydrate().restore_postgres_db(db_details, run_id)
                        else:
                            self.logger.info("Restore failed as stored backup file ({}) doesn't exist".format(
                                             os.path.join(pg_backup_dir_path, file_name)), extra={"data": ''})
                            self.logger.debug("Restore failed as stored backup file ({}) doesn't exist".format(
                                os.path.join(pg_backup_dir_path, file_name)), extra={"data": log_data})
                            target_restore_output = {'success': False,
                                                     'details': "Restore failed as stored backup file ({}) "
                                                                "doesn't exist".format(
                                                                 os.path.join(pg_backup_dir_path, file_name))}
                    else:
                        unsupported_target = True
                        target_restore_output = {'success': False,
                                                 'details': 'Restore failed as Target DB is not supported yet'}

                    # UPDATE STATUS AND LOGS
                    self.logger.debug("Update restore details with status and logs", extra={"data": log_data})
                    log_data['target_restore_output'] = target_restore_output
                    status = "Failed" if unsupported_target else ("Completed" if target_restore_output["success"]
                                                                  else "Completed with Errors")
                    self.logger.debug("Restore process is " + status, extra={"data": log_data})
                    update_query = BackUpRestore.update_restore_query
                    db_obj.cursor.execute(BackUpRestore.update_restore_query, {'?1': status, '?2': str(db_obj.sanitize_input(target_restore_output['details'])),
                                                                               '?3': str(restore_id)})
                    log_data.pop("target_restore_output")
                    log_data["update_query"] = update_query
                    self.logger.debug("Updated restore details with status and logs", extra={"data": log_data})

                overall_success = True
                if is_source and not source_restore_output['success']:
                    overall_success = False
                if not is_source and not target_restore_output['success']:
                    overall_success = False

                log_data['overall_success'] = overall_success
                self.logger.info("Backup restore process is over", extra={"data": ''})
                db_obj.commit_changes()
                db_obj.db_disconnect()
                return overall_success
            else:
                db_obj.db_disconnect()
                self.logger.info("Restore process failed as request backup_id doesn't exist", extra={"data": ''})
                self.logger.debug("Restore process failed as request backup_id doesn't exist", extra={"data": log_data})
                return False

        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while restoring backup.", extra={"data": log_data})
            print(e)
            return False

    def backup_oracle_db(self, db_details):
        dummy_db_details = db_details.copy()
        dummy_db_details['user'] = "XXXXXXX"
        dummy_db_details['password'] = "XXXXXXX"
        log_data = {"db_details": dummy_db_details}
        output = {'success': '', 'details': ''}
        try:
            ora_export_args = db_details['user'] + '/' + db_details['password'] + '@' + db_details['host'] + \
                              ':' + db_details['port'] + '/' + db_details['service_name'] + \
                              ' SCHEMAS=' + db_details['schema'] + ' DIRECTORY=' + db_details['directory'] + \
                              ' DUMPFILE=' + db_details['dump_file'] + ' REUSE_DUMPFILES=YES'
            print('ora_export_args= ' + ora_export_args)

            if self.ora_utils_path == '':
                cmd = 'expdp ' + ora_export_args
            else:
                cmd = os.path.join(self.ora_utils_path, 'expdp') + ' ' + ora_export_args

            self.logger.debug("Command to take backup of oracle db..", extra={"data": log_data})

            p = subprocess.run(cmd.split(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            error_details = p.stderr.decode('UTF-8')

            if p.returncode != 0:
                output['success'] = False
                output['details'] = error_details
                log_data["result"] = output
                self.logger.debug("Failed to take backup of oracle schema '" + str(db_details['schema']) + ".",
                                  extra={"data": log_data})
                self.logger.info("Failed to take backup of oracle schema '" + str(db_details['schema']) + ".",
                                 extra={"data": ''})
            else:
                output['success'] = True
                output['details'] = "Successfully backup created"
                log_data["result"] = output
                self.logger.debug("Completed backup of oracle schema '" + str(db_details['schema']) + "successfully.",
                                 extra={"data": log_data})
                self.logger.info("Completed backup of oracle schema '" + str(db_details['schema']) + "successfully.",
                                 extra={"data": ''})

            return output
        except Exception as error:
            output['success'] = False
            output['details'] = str(error)
            log_data["result"] = output
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while taking backup of oracle db.", extra={"data": log_data})
            return output

    def restore_oracle_db(self, db_details):
        dummy_db_details = db_details.copy()
        dummy_db_details['user'] = "XXXXXXX"
        dummy_db_details['password'] = "XXXXXXX"
        log_data = {"db_details": dummy_db_details}
        output = {'success': '', 'details': ''}
        try:
            ora_import_args = db_details['user'] + '/' + db_details['password'] + '@' + db_details['host'] + \
                              ':' + db_details['port'] + '/' + db_details['service_name'] + \
                              ' SCHEMAS=' + db_details['schema'] + ' DIRECTORY=' + db_details['directory'] + \
                              ' DUMPFILE=' + db_details['dump_file'] + ' TABLE_EXISTS_ACTION=REPLACE'
            print('ora_import_args= ' + ora_import_args)

            if self.ora_utils_path == '':
                cmd = 'impdp ' + ora_import_args
            else:
                cmd = os.path.join(self.ora_utils_path, 'impdp') + ' ' + ora_import_args

            self.logger.debug("Command to restore oracle db..", extra={"data": log_data})

            p = subprocess.run(cmd.split(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            error_details = p.stderr.decode('UTF-8')

            if p.returncode != 0:
                output['success'] = False
                output['details'] = error_details
                log_data["result"] = output
                self.logger.debug("Failed to restore oracle schema '" + str(db_details['schema']) + ".",
                                  extra={"data": log_data})
                self.logger.info("Failed to restore oracle schema '" + str(db_details['schema']) + ".",
                                 extra={"data": ''})
            else:
                output['success'] = True
                output['details'] = "Successfully restored backup"
                log_data["result"] = output
                self.logger.info("Completed restore of oracle schema '" + str(db_details['schema']) + "successfully.",
                                 extra={"data": ''})
                self.logger.debug("Completed restore of oracle schema '" + str(db_details['schema']) + "successfully.",
                                  extra={"data": log_data})

            return output
        except Exception as error:
            output['success'] = False
            output['details'] = str(error)
            log_data["result"] = output
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while restoring oracle db.", extra={"data": log_data})
            return output

    def backup_postgres_db(self, db_details):
        dummy_db_details = db_details.copy()
        dummy_db_details['user'] = "XXXXXXX"
        dummy_db_details['password'] = "XXXXXXX"
        log_data = {"db_details": dummy_db_details}
        output = {'success': '', 'details': ''}
        try:
            self.logger.debug("Getting postgres backup dir..", extra={"data": log_data})
            backup_dir_path = db_details['postgres_backup_dir_path']
            self.logger.info("Create pg_pass conf file..", extra={"data": log_data})
            pg_conf_path = self.create_pg_pass_conf_file(dir_to_save=backup_dir_path, details=db_details)
            if pg_conf_path:
                self.logger.debug("pg_pass conf file path: '" + str(pg_conf_path) + "'.", extra={"data": log_data})
                os.environ['PGPASSFILE'] = pg_conf_path
                os.chmod(pg_conf_path, 0o600)
                separator = '\\'
                if not sys.platform.startswith('win'):
                    separator = '//'
                pg_export_args = '-w -U ' + db_details['user'] + ' -n ' + db_details['schema'] + ' -h ' \
                                 + db_details['host'] + ' -p ' + db_details['port'] + ' -f ' + backup_dir_path \
                                 + separator \
                                 + db_details['dump_file'] + ' ' + db_details['db_name']
                print('pg_export_args= ' + pg_export_args)

                if self.pg_utils_path == '':
                    cmd = 'pg_dump ' + pg_export_args
                else:
                    cmd = os.path.join(self.pg_utils_path, 'pg_dump') + ' ' + pg_export_args

                self.logger.debug("Command to take backup of postgres db..", extra={"data": log_data})

                p = subprocess.run(cmd.split(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                error_details = p.stderr.decode('UTF-8')

                if p.returncode != 0:
                    output['success'] = False
                    output['details'] = error_details
                    log_data["result"] = output
                    self.logger.debug("Failed to take backup of postgres schema '" + str(db_details['schema']) + ".",
                                      extra={"data": log_data})
                    self.logger.info("Failed to take backup of postgres schema '" + str(db_details['schema']) + ".",
                                     extra={"data": ''})
                else:
                    output['success'] = True
                    output['details'] = "Successfully backup created"
                    log_data["result"] = output
                    self.logger.debug("Completed backup of postgres schema '" + str(db_details['schema']) + "successfully.",
                                      extra={"data": log_data})
                    self.logger.info("Completed backup of postgres schema '" + str(db_details['schema']) + "successfully.",
                                     extra={"data": ''})
            else:
                output['success'] = False
                output['details'] = "Error in creating PGPASSFILE conf file"
                log_data["result"] = output
                self.logger.debug("Failed to create the PGPASSFILE conf file.", extra={"data": log_data})

            return output

        except Exception as error:
            output['success'] = False
            output['details'] = str(error)
            log_data["result"] = output
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while taking backup of postgres db.", extra={"data": log_data})
            return output

    def restore_postgres_db(self, db_details, run_id):
        dummy_db_details = db_details.copy()
        dummy_db_details['user'] = "XXXXXXX"
        dummy_db_details['password'] = "XXXXXXX"
        log_data = {"run_id": run_id, "db_details": dummy_db_details}
        output = {'success': '', 'details': ''}
        try:
            self.logger.debug("Getting postgres backup dir..", extra={"data": log_data})
            backup_dir_path = db_details['postgres_backup_dir_path']
            self.logger.info("Create pg_pass conf file..", extra={"data": log_data})
            pg_conf_path = self.create_pg_pass_conf_file(dir_to_save=backup_dir_path, details=db_details)
            if pg_conf_path:
                self.logger.debug("pg_pass conf file path: '" + str(pg_conf_path) + "'.", extra={"data": log_data})
                os.environ['PGPASSFILE'] = pg_conf_path
                os.chmod(pg_conf_path, 0o600)
                separator = '\\'
                if not sys.platform.startswith('win'):
                    separator = '//'
                pg_import_args = '-w -U ' + db_details['user'] + ' -d ' + db_details['db_name'] \
                                 + ' -h ' + db_details['host'] + ' -p ' + db_details['port'] \
                                 + ' -f ' + backup_dir_path \
                                 + separator \
                                 + db_details['dump_file']
                print('pg_import_args= ' + pg_import_args)

                if self.pg_utils_path == '':
                    cmd = 'psql ' + pg_import_args
                else:
                    cmd = os.path.join(self.pg_utils_path, 'psql') + ' ' + pg_import_args

                print('final cmd= ' + cmd)
                log_data["restore_cmd_pg"] = cmd
                self.logger.debug("Command to restore postgres db..", extra={"data": log_data})

                orc_db = self.get_source_db_details(run_id=run_id)
                curr_schema_name = orc_db.schema.lower()
                bkp_schema_name = curr_schema_name + "_bkp"
                # ALTER CURRENT SCHEMA TO DIFF NAME TO HANDLE ANY ISSUES SO AS TO REVERT BACK
                self.logger.debug("Altering current schema to new name to handle issues and revert",
                                  extra={"data": {"old_schema_name": curr_schema_name, "new_schema_name": bkp_schema_name}})
                print('Postgres - Renaming current schema to new name for handling error and revert back successfully')
                self.alter_pg_schema(run_id_=run_id, old_schema_name=curr_schema_name, new_schema_name=bkp_schema_name)

                p = subprocess.run(cmd.split(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                error_details = p.stderr.decode('UTF-8')

                if p.returncode != 0:
                    print('Postgres - Restore has issues so renaming backup schema to original schema name')
                    # DROP AND RENAME BACKUP SCHEMA TO ACTUAL ONE
                    self.logger.debug("Drop schema by name..", extra={"data": log_data})
                    self.drop_pg_schema_by_name(run_id_=run_id, schema_name=curr_schema_name)
                    self.logger.debug("Altering current schema to new name to handle issues and revert",
                                      extra={"data": {"old_schema_name": curr_schema_name,
                                                      "new_schema_name": bkp_schema_name}})
                    self.alter_pg_schema(run_id_=run_id, old_schema_name=bkp_schema_name,
                                         new_schema_name=curr_schema_name)
                    output['success'] = False
                    output['details'] = error_details
                    log_data["result"] = output
                    self.logger.info("Failed to restoring postgres db '" + str(db_details['db_name']) + ".",
                                     extra={"data": ''})
                    self.logger.debug("Failed to restoring postgres db '" + str(db_details['db_name']) + ".",
                                      extra={"data": log_data})
                else:
                    print('Postgres - Successfully restored, so dropping backup schema created for handling errors')
                    # DROP BACKUP SCHEMA
                    self.logger.debug("Drop schema by name..", extra={"data": log_data})
                    self.drop_pg_schema_by_name(run_id_=run_id, schema_name=bkp_schema_name)
                    output['success'] = True
                    output['details'] = "Successfully restored backup"
                    log_data["result"] = output
                    self.logger.debug("Completed restore of postgres db '" +
                                     str(db_details['db_name']) + "successfully.", extra={"data": log_data})
                    self.logger.info("Completed restore of postgres db '" +
                                     str(db_details['db_name']) + "successfully.", extra={"data": ''})
            else:
                output['success'] = False
                output['details'] = "Error in creating PGPASSFILE conf file"
                log_data["result"] = output
                self.logger.debug("Failed to create the PGPASSFILE conf file.", extra={"data": log_data})

            return output

        except Exception as error:
            output['success'] = False
            output['details'] = str(error)
            log_data["result"] = output
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while restoring postgres db.", extra={"data": log_data})
            return output

    def create_pg_pass_conf_file(self, dir_to_save, details):
        log_data = {"dump_file_name": details["dump_file"], "pg_pass_dir": dir_to_save}
        try:
            conf_file_name = details['dump_file'].split(".")[0] + '.conf'
            file = os.path.join(dir_to_save, conf_file_name)
            self.logger.debug("pg_pass_config_path: '"+str(file)+"'.", extra={"data": log_data})
            wr = open(file, 'w')
            conf_data = details['host'] + ':' + details['port'] + ':' + details['db_name'] + ':' +\
                        details['user'] + ':' + details['password']
            wr.write(conf_data)
            wr.close()
            return file
        except Exception as e:
            print('Exception occurred while creating pg_conf file - ' + str(e))
            return False

    def alter_pg_schema(self, run_id_, old_schema_name, new_schema_name):
        log_data = {"new_name": new_schema_name, "old_name": old_schema_name}
        try:
            pg_db_obj = Pg_Database_Utils.PgDatabaseCls(run_id_)
            pg_db_obj.db_connect()
            alter_schema_query = "ALTER SCHEMA " + old_schema_name.lower() + " RENAME TO " + new_schema_name.lower()

            pg_db_obj.cursor.execute(alter_schema_query)
            self.logger.debug("Altered Schema name Successfully", extra={"data": log_data})
            pg_db_obj.commit_changes()
            pg_db_obj.db_disconnect()
            return True
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while altering pg schema name.", extra={"data": log_data})
            print('Exception occurred while alter pg schema during restore process - ' + str(e))
            return False

    def drop_pg_schema_by_name(self, run_id_, schema_name):
        log_data = {"run_id": run_id_, "schema_name": schema_name}
        try:
            pg_db_obj = Pg_Database_Utils.PgDatabaseCls(run_id_)
            pg_db_obj.db_connect()
            self.logger.debug("Preparing query to drop schema.", extra={"data": log_data})
            drop_schema_query = "DROP SCHEMA " + schema_name.lower() + " CASCADE"
            pg_db_obj.cursor.execute(drop_schema_query)
            self.logger.debug("Dropped Schema '"+str(schema_name)+"' Successfully", extra={"data": log_data})
            pg_db_obj.commit_changes()
            pg_db_obj.db_disconnect()
            return True
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while dropping pg schema '"+str(schema_name)+"'",
                              extra={"data": log_data})
            print('Exception occurred while dropping pg schema during restore process - ' + str(e))
            return False

    def delete_backup_details(self, params):
        log_data = {"params": params}
        try:
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            log_data['delete_query'] = BackUpRestore.delete_backup_id, {'?1': str(params['backup_id'])}
            self.logger.debug("Executing query to delete backup info", extra={"data": log_data})
            db_obj.cursor.execute(BackUpRestore.delete_backup_id, {'?1': str(params['backup_id'])})
            db_obj.commit_changes()
            self.logger.debug("Completed executing query to delete backup info", extra={"data": log_data})
            db_obj.db_disconnect()
            return True
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while deleting backup details'", extra={"data": log_data})
            print('Exception occurred while deleting backup details - ' + str(e))
            return False

    def delete_restore_details(self, params):
        log_data = {"params": params}
        try:
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            log_data['delete_query'] = BackUpRestore.delete_restore_id, {'?1': str(params['restore_id'])}
            self.logger.debug("Executing query to delete restore info", extra={"data": log_data})
            db_obj.cursor.execute(BackUpRestore.delete_restore_id, {'?1': str(params['restore_id'])})
            db_obj.commit_changes()
            self.logger.debug("Completed executing query to delete restore info", extra={"data": log_data})
            db_obj.db_disconnect()
            return True
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while deleting restore details'", extra={"data": log_data})
            print('Exception occurred while deleting restore details - ' + str(e))
            return False

    def path_exists(self, path):
        if os.path.exists(path):
            return True
        else:
            return False


if __name__ == '__main__':
    """db_details = {'user': 'postgres', 'schema': 'generaldb', 'host': 'localhost', 'port': '5433',
                  'dump_file': 'conf_test.sql', 'db_name': 'postgres', 'password': 'postgres'}
    file = Rehydrate().create_pg_pass_conf_file(
        Config.ConfigCls().get_token('Backup_Restore_DB', 'postgres_backup_dir_path'), db_details)
    os.environ['PGPASSFILE'] = file
    result = Rehydrate().backup_postgres_db(db_details)"""
    """result = Rehydrate().alter_pg_schema(run_id_='20200514164344', old_schema_name='rate', new_schema_name='rate_bkp')
    result = Rehydrate().drop_pg_schema_by_name(run_id_='20200514164344', schema_name='demo')"""

    r = Rehydrate()
    """
    r.backup(run_id='20200523001246', params={
        'backup_database': 'source',
        'oracle_backup_dir_name':
            'dbbackup',
        'oracle_service_name': 'orcl',
        'pg_backup_dir_path': '',
        'file_name': 'testtest'
    }) """
    r.restore(params = {'backup_id':'20200525104535'})
