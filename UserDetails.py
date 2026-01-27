import time

from pandas import DataFrame

from Queries import General, Analytics, Webform, Service, AnalyticsReport
from Utils import OracleDatabase, pgConnect, Authentication, Postgres, License, Message, Constant, TargetDB, DbConfig, \
    CommonUtils, MSSQLDatabase
import json
from flask import jsonify, request
from time import sleep, strftime
import datetime
import pandas as pd
import numpy as np
import xlrd
from collections import OrderedDict
from ast import literal_eval
import AssessmentRecordCreation
import re
import os.path
import Config
from Vault import HashicorpVault
from Utils.DbUtils import DbUtils
from CodePerformance.PerformanceService import PerformanceService
import shutil
from datetime import date
from Utils import decryptLicense
import yaml
import threading

from MSSQL2PostgreSQLservices.Services.db_setup_service import insert_mssql_db_details
from Utils import MSSQLDatabase, MSSql

def user_login(name, password,url):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    try:
        log_data["emailAddress"] = name
        log_data["password"] = "XXXXXXXX"
        logger.debug("Initializing db..", extra={"data": log_data})
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect(is_worker=True)
        log_data["login_query"] = General.get_user
        logger.debug("Query to get the user details..", extra={"data": log_data})
        db_obj.cursor.execute(General.get_user, {'?1': name, '?2': password})
        rows = db_obj.cursor.fetchall()
        #to fetch the username and password for first-login user
        db_obj.cursor.execute(General.get_user_detail_data)
        rows2 = db_obj.cursor.fetchall()
        # to check if a new user exists then need to create a new account
        if(not rows2):
            db_obj.db_disconnect()
            logger.warning("User not found, create new account",extra={"data": log_data})
            return {"status": Constant.usernotfound}
        if len(rows) > 0:
            val = rows[0]
            log_data.pop("login_query")
            license = dict()
            license['message'] = ''
            license['status'] = "license_active"
            # check license required
            if License.license_required:
                license = Authentication.validate_license(db_obj, False)
            # elif License.license_required and not License.online:
            #     # Need to add logic for validating the license expiry date
            #     license = {'message': 'Activation successful. Valid until 03-Aug-2024 03:29 AM EDT', 'status': 'success'}

            else:
                license = {'status':'license_not_required','message':'License not updating for developer machine'}
            logger.debug("License status:",  extra={"data": license})
            token = Authentication.generate_auth_token(val[0], db_obj)
            if token is None:
                db_obj.db_disconnect()
                return {"status": Constant.failed, "message": "Not able to login"}

            current_date_time = str(datetime.datetime.now())
            if val[2] is None:
                db_obj.cursor.execute(General.update_first_login,
                                      {'?1': token, '?2': current_date_time, '?3': current_date_time, '?4': val[0]})
            else:
                logger.debug("Updating first and last login details..", extra={"data": log_data})
                db_obj.cursor.execute(General.update_last_login, {'?1': token, '?2': current_date_time, '?3': val[0]})

            db_obj.commit_changes()
            db_obj.db_disconnect()
            license_type = get_license_type()
            if license_type == "dmap pro":
                update_pro_master_ip(url)
            return {"status": Constant.success, "user_id": val[0], "user_name": val[1], "auth_token": token,
                           "license_status": license['status'], "license_message": license['message']}
        else:
            db_obj.db_disconnect()
            logger.warning("Invalid login credentials.", extra={"data": log_data})
            return {"status": Constant.failed}
    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while login.", extra={"data": log_data})
        return {"status": Constant.failed}

def get_dmap_node_type():
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {"get_dmap_node_type"}
    node_type = ''
    try:
        yaml_file_path = Config.ConfigCls().get_token('Environment', 'DbConfig.file_path')
        with open(yaml_file_path, "r") as file:
            yaml_data = yaml.safe_load(file)
        node_type = yaml_data['node_type']

    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Failed to get node type.", extra={"data": str(e)})

    return node_type
def update_last_login(user_id_, db_obj_, secs):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {"user_id": user_id_}
    try:
        log_data["fetch_sec_spent_query"] = General.get_sec_spent_by_user_id
        logger.debug("Query to get the time spent by user..", extra={"data": log_data})

        # print('incoming secs = ' + str(secs))
        db_obj_.cursor.execute(General.get_sec_spent_by_user_id, {'?1': user_id_})
        rows = db_obj_.cursor.fetchall()
        if len(rows) > 0:
            log_data.pop("fetch_sec_spent_query")
            sec_spent_so_far = 0 if rows[0][1] is None else rows[0][1]
            total_spent = sec_spent_so_far + int(secs)
            current_date_time = str(datetime.datetime.now())
            db_obj_.cursor.execute(General.update_sec_spent,
                                   {'?1': current_date_time, '?2': total_spent, '?3': total_spent, '?4': user_id_})
            db_obj_.commit_changes()
            db_obj_.db_disconnect()
            logger.debug("updated last_ogin and time spent.", extra={"data": log_data})
            return True
        else:
            db_obj_.db_disconnect()
            logger.warning("No user found with id: '" + str(user_id_) + "'.", extra={"data": log_data})
            return False
    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while updating last login time.", extra={"data": log_data})
        print('Error occurred while updating last login time - ' + str(e))
        return False


def logout_license(user_id_):
    """
    Used for executing the logout process.

    :param user_id_: Used for the user_id reference.
    :return: status of logout
    """
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {"user_id": user_id_}
    try:
        # CREATE DATABASE OBJECT
        db_obj = Postgres.PostgresCls()

        # CONNECT TO THE DATABASE
        db_obj.db_connect(is_worker=True)

        log_data["user_existence_query"] = General.check_user_exist
        logger.debug("Query to check user existence.", extra={"data": log_data})
        # EXECUTE THE QUERY HERE
        db_obj.cursor.execute(General.check_user_exist, {'?1': user_id_})

        if bool(db_obj.cursor.fetchall()[0][0]):
            current_date_time = str(datetime.datetime.now())

            db_obj.cursor.execute(General.update_last_login, {'?1': 'NULL', '?2': current_date_time, '?3': user_id_})
            db_obj.commit_changes()
            db_obj.db_disconnect()
            logger.debug("Updated last login time to '" + current_date_time + "'.", extra={"data": log_data})
            # RETURN TRUE
            return {"status": "success"}

        else:
            db_obj.db_disconnect()
            logger.warning("No user found with user_id: " + str(user_id_), extra={"data": log_data})
            # RETURN FALSE
            return {"status": "Failed"}

    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while doing logout.", extra={"data": logger})
        # RETURN FALSE
        return {"status": "Failed"}


def update(payload):
    logger = Config.ConfigCls().get_logger('UserDetails')
    dummy_payload = payload.copy()
    if payload.get("targetDBPassword"):
        dummy_payload["targetDBPassword"] = "XXXXXX"
    log_data = {"payload": dummy_payload}
    main_json = {}
    try:
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        run_id = str(payload['runId'])
        target_db_host = payload['targetDBHost']
        target_db_type = payload['targetDBType']
        target_db_name = payload['targetDBName']
        target_db_port = payload['targetDBPort']
        target_db_user_name = payload['targetDBUserName']
        target_db_password = payload['targetDBPassword']
        db_obj.cursor.execute(General.encrypt_password_details,
                              {'?1': target_db_password, '?2': DbConfig.encryption_key})
        enc_target_db_password = db_obj.cursor.fetchone()[0]

        # CHECK TARGET DB CONNECTION
        if 'postgres' in target_db_type.lower():
            logger.info("Checking target connection before saving..", extra={"data": ''})
            con_result = pgConnect.PgConnectCls().test_pg_connection(user_=target_db_user_name,
                                                                     pass_=target_db_password,
                                                                     host_=target_db_host, port_=target_db_port,
                                                                     database_=target_db_name)
            if con_result != "SUCCESS":
                log_data["error"] = con_result
                logger.error("Testing target connection failed before saving db config details.",
                             extra={"data": log_data})
                return {'status': 'failed', 'message': con_result}

        logger.debug("Creating mapping data to update the target db details.", extra={"data": log_data})
        mapped_data_ = dict()
        mapped_data_['run_id'] = run_id
        mapped_data_['target_db_host'] = target_db_host
        mapped_data_['target_db_type'] = target_db_type
        mapped_data_['target_db_database'] = target_db_name
        mapped_data_['target_db_port'] = target_db_port
        mapped_data_['target_db_username'] = ''
        mapped_data_['target_db_password'] = ''
        mapped_data_['last_updated_date'] = datetime.datetime.now()

        if Config.ConfigCls().get_token('VAULT', 'secret_storage_type').lower() == 'hashi_vault':
            logger.info("Updating target db username, password from vault.", extra={"data": ''})
            # UPDATING TARGET_DB_USERNAME, TARGET_DB_PASSWORD IN VAULT
            secret_list = HashicorpVault.VaultServiceCls().fetch_secret_list()
            if secret_list and secret_list.get(str(run_id)):
                secret_list.get(str(run_id))['target_db_username'] = target_db_user_name
                secret_list.get(str(run_id))['target_db_password'] = enc_target_db_password
                HashicorpVault.VaultServiceCls().recreate_path(secret_list)
        else:
            mapped_data_['target_db_username'] = target_db_user_name
            mapped_data_['target_db_password'] = enc_target_db_password

        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        log_data["update_target_details_query"] = General.update_db_details_main
        logger.debug("Query to update target db details..", extra={"data": log_data})
        license_type = get_license_type()
        if license_type.lower() == 'dmap' or license_type.lower() == 'trial':
            db_obj.cursor.execute(General.update_db_details_main, {'?1': mapped_data_['target_db_host'],
                                                                   '?2': mapped_data_['target_db_type'],
                                                                   '?3': mapped_data_['target_db_database'],
                                                                   '?4': mapped_data_['target_db_port'],
                                                                   '?5': mapped_data_['target_db_username'],
                                                                   '?6': mapped_data_['target_db_password'],
                                                                   '?7': mapped_data_['run_id']})
        else:
            db_obj.cursor.execute(General.update_db_details_main_and_status, {'?1': mapped_data_['target_db_host'],
                                                                   '?2': mapped_data_['target_db_type'],
                                                                   '?3': mapped_data_['target_db_database'],
                                                                   '?4': mapped_data_['target_db_port'],
                                                                   '?5': mapped_data_['target_db_username'],
                                                                   '?6': mapped_data_['target_db_password'],
                                                                   '?7': mapped_data_['run_id'],
                                                                   '?8': 'Update'})
        db_obj.commit_changes()
        db_obj.db_disconnect()
        item = get_target_dbname(str(mapped_data_['run_id']))
        main_json['status'] = "success"
        main_json['targetDBName'] = item
        main_json["message"] = "Target DB details updated successfully."
        return main_json
    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while updating target db details.", extra={"data": log_data})
        print(e)
        main_json['status'] = "failed"
        main_json["message"] = str(e)
        return main_json


def update_interim(payload):
    logger = Config.ConfigCls().get_logger('UserDetails')
    dummy_payload = payload.copy()
    if payload.get("interimDBPassword"):
        dummy_payload["interimDBPassword"] = "XXXXXX"
    log_data = {"payload": dummy_payload}
    main_json = {}
    try:
        run_id = str(payload['runId'])
        target_db_host = payload['interimDBHost']
        target_db_name = payload['interimDBName']
        target_db_schema = payload['interimDBSchema']
        target_db_port = payload['interimDBPort']
        target_db_user_name = payload['interimDBUserName']
        target_db_password = payload['interimDBPassword']

        con_result = pgConnect.PgConnectCls().test_pg_connection(user_=target_db_user_name,
                                                                 pass_=target_db_password,
                                                                 host_=target_db_host, port_=target_db_port,
                                                                 database_=target_db_name)
        if con_result != "SUCCESS":
            log_data["error"] = con_result
            logger.error("Testing target connection failed before saving db config details.",
                         extra={"data": log_data})
            return {'status': 'failed', 'message': con_result}

        logger.debug("Creating mapping data to update interim db details.", extra={"data": log_data})
        mapped_data_ = dict()
        mapped_data_['run_id'] = run_id
        mapped_data_['target_db_host'] = target_db_host
        mapped_data_['target_db_databse'] = target_db_name
        mapped_data_['target_db_schema'] = target_db_schema
        mapped_data_['target_db_port'] = target_db_port
        mapped_data_['target_db_username'] = ''
        mapped_data_['target_db_password'] = ''

        if Config.ConfigCls().get_token('VAULT', 'secret_storage_type').lower() == 'hashi_vault':
            logger.info("Updating interim db username, password from vault.", extra={"data": ''})
            # UPDATING INTERIM_TARGET_DB_USERNAME, INTERIM_TARGET_DB_PASSWORD FROM VUALT
            secret_list = HashicorpVault.VaultServiceCls().fetch_secret_list()
            if secret_list and secret_list.get(str(run_id)):
                secret_list.get(str(run_id))['interim_target_db_username'] = target_db_user_name
                secret_list.get(str(run_id))['interim_target_db_password'] = target_db_password
                HashicorpVault.VaultServiceCls().recreate_path(secret_list)
        else:
            mapped_data_['target_db_username'] = target_db_user_name
            mapped_data_['target_db_password'] = target_db_password

        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()

        my_query = db_obj.generate_table_insert(table_name='db_details_interim',
                                                limit_keys_=['run_id', 'target_db_host', 'target_db_databse',
                                                             'target_db_schema',
                                                             'target_db_port', 'target_db_username',
                                                             'target_db_password',
                                                             ],
                                                mapped_data=mapped_data_)

        db_obj.cursor.execute(my_query)
        db_obj.commit_changes()
        logger.debug("Checking whether we have interim details of run_id: '" + str(run_id) + "'.",
                     extra={"data": {"run_id": run_id}})
        db_obj.cursor.execute(General.get_interim_count_run_id, {'?1': run_id})
        count = db_obj.cursor.fetchall()
        db_obj.db_disconnect()
        main_json['status'] = "success"
        main_json['interim_status'] = count[0][0]
        print(count[0][0])
        main_json["message"] = "Updated interim db details successfully."
        return main_json
    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while updating interim db details.", extra={"data": log_data})
        print(e)
        main_json['status'] = "failed"
        main_json["message"] = str(e)
        return main_json


def get_target_dbname(run_id_):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {"run_id": run_id_}
    item = None
    try:
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(General.get_target_db_database, {'?1': run_id_})
        ro = db_obj.cursor.fetchall()
        for row in ro:
            item = row[0]

        db_obj.db_disconnect()
        log_data["target_db"] = item
        logger.debug("Fetched target db name: '" + str(item) + "'.", extra={"data": log_data})
        return item
    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while fetching target db name.", extra={"data": log_data})
        print(e)
        return item

def user_signup(payload):
    logger = Config.ConfigCls().get_logger('UserDetails')
    dummy_payload = payload.copy()
    dummy_payload["password"] = "XXXXXXXX"
    log_data = {"payload": dummy_payload}
    try:
        # print("REQUESTS ::>", request.json)
        name = payload['firstName']
        last_name = payload['lasttName']
        email = payload['emailAddress']
        password = payload['password']

        email_format = '^\w+([\.-]?\w+)*@\w+([\.-]?\w+)*(\.\w{2,3})+$'
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect(is_worker=True)
        db_obj.cursor.execute(General.check_users_count)
        users_count = db_obj.cursor.fetchall()
        log_data["email"] = email
        logger.debug("Validating email format..", extra={"data": log_data})
        if users_count[0][0] < 1:
            if re.search(email_format, email):
                log_data.pop("email")
                log_data["password"] = password
                logger.debug("Validating password..", extra={"data": log_data})
                if len(password) != 0:
                    log_data.pop("password")
                    mapped_data_ = dict()
                    mapped_data_['user_name'] = name + ' ' + last_name
                    mapped_data_['password'] = password
                    mapped_data_['email'] = email
                    logger.debug("Inserting user details into the db..", extra={"data": log_data})

                    my_query = db_obj.generate_table_insert(table_name='user_detail',
                                                            limit_keys_=['user_name', 'password', 'email'],
                                                            mapped_data=mapped_data_)
                    if my_query is None:
                        raise Exception("Exception occurs while creating Insert query")

                    db_obj.cursor.execute(my_query)
                    db_obj.commit_changes()
                    db_obj.cursor.execute(General.update_customer_spoc, {'?1': mapped_data_['user_name']})
                    db_obj.commit_changes()
                    db_obj.db_disconnect()
                    status = "success"
                else:
                    logger.warning("Invalid password.enter valid password.", extra={"data": log_data})
                    status = "password null"
            else:
                logger.warning("Invalid email. Enter valid email id.", extra={"data": log_data})
                status = "email format"
        else:
            status = "user_exists"
        return {"status": status}
    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while registering user.", extra={"data": log_data})
        return {"status": "Failed"}
    
def process_mssql_schemas(mapped_data_, excel_upload=False):
    # Step 1: Connect to PostgreSQL
    logger = Config.ConfigCls().get_logger('UtilsService')
    try:
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()

        # Step 2: Extract MSSQL connection parameters
        user_ = mapped_data_['source_db_username']
        pass_ = mapped_data_['source_db_password']
        host_ = mapped_data_['source_db_host']
        port_ = mapped_data_['source_db_port']
        db_name = mapped_data_['source_db_name']
        driver = mapped_data_['source_db_driver']

        # Step 3: Get MSSQL schemas
        res_con = MSSql.MSSqlCls.test_mssql_connection_db_getdata_db_setup(
            user_, pass_, host_, port_, db_name, driver
        )

        result = []

        # Step 4: Process each schema
        for each_variable in res_con:
            schema_name = each_variable[0]

            # Fetch existing schemas from PostgreSQL
            db_obj.cursor.execute(General.get_db_list)
            db_schema_list = db_obj.cursor.fetchall()

            schema_found = False
            for db_schema in db_schema_list:
                if schema_name.lower() == db_schema[0].lower() and host_ == db_schema[1]:
                    schema_found = True
                    break

            # Step 5: If new schema, insert its details
            if not schema_found:
                mapped_data_['run_id'] = int(datetime.datetime.now().strftime("%Y%m%d%H%M%S"))
                time.sleep(1)  # Avoid duplicate timestamps
                mapped_data_['source_db_schema'] = schema_name

                run_id = insert_mssql_db_details(mapped_data_, excel_upload)
                print(run_id)
                db_obj.cursor.execute(General.encrypt_password_details,
                                      {'?1': mapped_data_['source_db_password'], '?2': DbConfig.encryption_key})
                enc_source_db_password = db_obj.cursor.fetchone()[0]
                db_obj.cursor.execute(General.encrypt_password_details,
                                      {'?1': mapped_data_['target_db_password'], '?2': DbConfig.encryption_key})
                enc_target_db_password = db_obj.cursor.fetchone()[0]
                if mapped_data_['target_db_password'] is None or mapped_data_['target_db_password'] == '' or mapped_data_['target_db_password'] == 'nan':
                    enc_target_db_password = None
                    
                try:
                    # update the password with encrypted password
                    db_obj.cursor.execute(Service.update_source_target_password, {'?1': enc_source_db_password,
                                                                                    '?2': enc_target_db_password,
                                                                                    '?3': mapped_data_['run_id']})
                    db_obj.commit_changes()
                    logger.info("Source and Target password are updated with encrypted password.",
                                extra={"data": mapped_data_['run_id']})
                except Exception as e:
                    db_obj.db_connect()
                    db_obj.cursor.execute(Service.delete_row_from_db_details_main,
                                            {'?1': mapped_data_['run_id']})
                    db_obj.commit_changes()
                    raise Exception(f"Error occurred while updating the source and target password : {str(e)}")
                result.append({
                    'status': 'success',
                    'message': 'Submitted Successfully',
                    'run_id': run_id
                })

        return result
    except Exception as e:
        print(f"Error in process_mssql_schemas: {e}")
        return {"status": 'Failed', "message": f" Error in database connection: {str(db_name)}"}
    
def db_config_details_mssql(payload):
    
    log_data = {}
    logger = Config.ConfigCls().get_logger('UtilsService')
    log_data["result"] = payload
    source_db_type = payload['sourceDBType']
    db_obj = Postgres.PostgresCls()
    db_obj.db_connect()
    allow_multiple_source_db_types = Config.ConfigCls().get_token('Environment', 'allow_multiple_source_db_types')
    if allow_multiple_source_db_types.lower() == "false":
        db_obj.cursor.execute(AnalyticsReport.fetch_source_db)
        fetch_db_source = db_obj.cursor.fetchall()
        if fetch_db_source:
            db_source = fetch_db_source[0][0].lower()
            if source_db_type.lower() not in [db_source]:
                return {"status": False,
                        "message": "Error occurred while submitting schema details. Schemas from only one source database type are allowed per node. <br> To submit schema from a different source DB type, please create a new container and submit the schemas there."}
    mapped_data_ = dict()
    
    license_type = get_license_type()
    
    source_db_name = str(payload['sourceDBName']).upper()
    db_obj.cursor.execute(Analytics.get_app_details, {'?1':source_db_name})
    get_app_details = db_obj.cursor.fetchall()
    application_name = get_app_details[0][0] if get_app_details else ''
    application_id = get_app_details[0][1] if get_app_details else ''

    
    db_obj.cursor.execute(Analytics.get_db_details, {'?1': source_db_name})
    get_db_details = db_obj.cursor.fetchall()
    db_name = get_db_details[0][0] if get_db_details else ''

    application_name_to_insert = payload['applicationName'] if 'applicationName' in payload else ''
    application_id_to_insert = payload['appplicationId'] if 'appplicationId' in payload else ''
    
    if application_name.upper() in [application_name_to_insert.upper(),''] and application_id.upper() in [application_id_to_insert.upper(),'']:
        # Commenting logic to get license attributes
        '''
        if License.license_required:
            if License.online:
                analytics_assessment_limit = get_analytics_assessment_limit()
            else:
                analytics_assessment_limit = get_analytics_assessment_limit_for_offline_license()
        else:
                analytics_assessment_limit = {}
        '''
    # Add run_id as the first element
    mapped_data_['run_id'] = int(datetime.datetime.now().strftime("%Y%m%d%H%M%S"))
    mapped_data_['last_updated_date'] = datetime.date.today().strftime('%d-%b-%Y')

    # Map source database details
    mapped_data_['source_db_type'] = payload.get('sourceDBType')
    mapped_data_['source_db_host'] = payload.get('sourceDBHost')
    mapped_data_['source_db_name'] = payload.get('sourceDBName')
    mapped_data_['source_db_schema'] = payload.get('sourceDBSchema', '')
    mapped_data_['source_db_port'] = payload.get('sourceDBPort')
    mapped_data_['source_db_sid_or_sname'] = payload.get('sourceDBSid')
    mapped_data_['source_db_username'] = payload.get('sourceDBUserName')
    mapped_data_['source_db_password'] = payload.get('sourceDBPassword')
    mapped_data_['source_db_driver'] = payload.get('sourceDriverName')
    mapped_data_['user_id'] = payload.get('user_id')
    mapped_data_['worker_sync_status'] = 'Add'
    mapped_data_['application_name'] = payload['applicationName'] if 'applicationName' in payload else ''
    mapped_data_['business_unit'] = payload['businessUnit'] if 'businessUnit' in payload else ''
    mapped_data_['application_id'] = payload['appplicationId'] if 'appplicationId' in payload else ''

    # Map target database details
    mapped_data_['target_db_type'] = payload.get('targetDBType')
    mapped_data_['target_db_host'] = payload.get('targetDBHost')
    mapped_data_['target_db_name'] = payload.get('targetDBName')
    mapped_data_['target_db_port'] = payload.get('targetDBPort')
    mapped_data_['target_db_username'] = payload.get('targetDBUserName')
    mapped_data_['target_db_password'] = payload.get('targetDBPassword')
    mapped_data_['re_upload_schema'] = payload.get('re_upload_schema')
    try:
        if mapped_data_['source_db_schema'] == '':
            result = process_mssql_schemas(mapped_data_)          
            
            app_validation = True
            if license_type == 'dmap pro':
                schema_data = []
                temp_payload = payload
                temp_payload['APPLICATION_ID'] = temp_payload.pop('appplicationId')
                temp_payload['APPLICATION_NAME'] = temp_payload.pop('applicationName')
                temp_payload['SOURCE_DB_NAME'] = temp_payload.pop('sourceDBName')
                schema_data.append(temp_payload)
                app_validation = validate_application_dtls(temp_payload)
            elif license_type == 'dmap enterprise':
                schema_data = []
                temp_payload = payload.copy()
                temp_payload['APPLICATION_ID'] = temp_payload.pop('appplicationId')
                temp_payload['APPLICATION_NAME'] = temp_payload.pop('applicationName')
                temp_payload['APPLICATION_SPOC_NAME'] = temp_payload.pop('applicationSPOCName')
                temp_payload['APPLICATION_SPOC_EMAIL'] = temp_payload.pop('applicationSPOCEmail')
                temp_payload['DB_SPOC_EMAIL'] = temp_payload.pop('databaseSPOCEmail')
                temp_payload['DB_SPOC_NAME'] = temp_payload.pop('databaseSPOCName')
                temp_payload['SOURCE_DB_NAME'] = temp_payload.pop('sourceDBName')
                schema_data.append(temp_payload)
                app_validation = validate_application_dtls(temp_payload)
            if app_validation and license_type == 'dmap enterprise':
                app_load = load_base_app_details(pd.DataFrame.from_dict(schema_data))
                if app_load["status"] == "failed":
                    return {"status": "Failed", "message": app_load["message"]}
                db_load = load_base_db_details(pd.DataFrame.from_dict(schema_data))
                if db_load["status"] == "failed":
                    return {"status": "Failed", "message": db_load["message"]}

                    
        else:
            db_obj.cursor.execute(General.encrypt_password_details,
                                  {'?1': mapped_data_['source_db_password'], '?2': DbConfig.encryption_key})
            enc_source_db_password = db_obj.cursor.fetchone()[0]
            db_obj.cursor.execute(General.encrypt_password_details,
                                  {'?1': mapped_data_['target_db_password'], '?2': DbConfig.encryption_key})
            enc_target_db_password = db_obj.cursor.fetchone()[0]
            if mapped_data_['source_db_type'].lower() == 'mssql':
                db_obj = Postgres.PostgresCls()
                db_obj.db_connect()
                db_obj.cursor.execute(Analytics.select_schema_mssql,
                                    {'?1': mapped_data_['source_db_host'], '?2': mapped_data_['source_db_name'],
                                    '?3': mapped_data_['source_db_schema']})
                rows = db_obj.cursor.fetchall()
                if rows:
                    return {"status": 'Failed',
                                    "message": "Another schema entry with same host,DB name and schema name is already available in database."
                                            "Please edit the connection details or remove the existing record to proceed with this entry."}

            if mapped_data_['target_db_type'] is not None and 'postgres' in mapped_data_['target_db_type'].lower() and mapped_data_['target_db_username'] is not None and mapped_data_['target_db_username'] != '' \
                    and mapped_data_['target_db_password'] is not None and mapped_data_['target_db_password'] != '' and mapped_data_['target_db_host'] is not None and mapped_data_['target_db_host'] != '' \
                    and mapped_data_['target_db_name'] is not None and mapped_data_['target_db_name'] != '' and mapped_data_['target_db_port'] is not None and mapped_data_['target_db_port'] != '':
                target_con_result = pgConnect.PgConnectCls().test_pg_connection(
                    user_=mapped_data_['target_db_username'],
                    pass_=mapped_data_['target_db_password'],
                    host_=mapped_data_['target_db_host'],
                    port_=mapped_data_['target_db_port'],
                    database_=mapped_data_['target_db_name']
            )
            else:
                target_con_result = "SUCCESS"

            source_con_result = MSSQLDatabase.MSSQLDatabaseCls().test_mssql_connection(
                user_=mapped_data_['source_db_username'],
                pass_=mapped_data_['source_db_password'],
                host_=mapped_data_['source_db_host'],
                port_=mapped_data_['source_db_port'],
                db_name=mapped_data_['source_db_name'],
                driver=mapped_data_['source_db_driver'],
                schema_name=mapped_data_['source_db_schema']
            )

            result = []
            
            app_validation = True
            if license_type == 'dmap pro':
                schema_data = []
                temp_payload = payload
                temp_payload['APPLICATION_ID'] = temp_payload.pop('appplicationId')
                temp_payload['APPLICATION_NAME'] = temp_payload.pop('applicationName')
                temp_payload['SOURCE_DB_NAME'] = temp_payload.pop('sourceDBName')
                schema_data.append(temp_payload)
                app_validation = validate_application_dtls(temp_payload)
            elif license_type == 'dmap enterprise':
                schema_data = []
                temp_payload = payload.copy()
                temp_payload['APPLICATION_ID'] = temp_payload.pop('appplicationId')
                temp_payload['APPLICATION_NAME'] = temp_payload.pop('applicationName')
                temp_payload['APPLICATION_SPOC_NAME'] = temp_payload.pop('applicationSPOCName')
                temp_payload['APPLICATION_SPOC_EMAIL'] = temp_payload.pop('applicationSPOCEmail')
                temp_payload['DB_SPOC_EMAIL'] = temp_payload.pop('databaseSPOCEmail')
                temp_payload['DB_SPOC_NAME'] = temp_payload.pop('databaseSPOCName')
                temp_payload['SOURCE_DB_NAME'] = temp_payload.pop('sourceDBName')
                schema_data.append(temp_payload)
                app_validation = validate_application_dtls(temp_payload)
            if app_validation and license_type == 'dmap enterprise':
                app_load = load_base_app_details(pd.DataFrame.from_dict(schema_data))
                if app_load["status"] == "failed":
                    return {"status": "Failed", "message": app_load["message"]}
                db_load = load_base_db_details(pd.DataFrame.from_dict(schema_data))
                if db_load["status"] == "failed":
                    return {"status": "Failed", "message": db_load["message"]}

            if target_con_result == "SUCCESS" and source_con_result == "SUCCESS":
                run_id = insert_mssql_db_details(mapped_data_)
                print(run_id)
                result.append({'status': 'success', 'message': 'Submitted Successfully', 'run_id': run_id})
            elif source_con_result != "SUCCESS":
                log_data["result"] = source_con_result
                logger.error("Failed to Test connection of source db", extra={"data": log_data})
                result.append({'status': 'FAILURE', 'message': source_con_result})
            elif target_con_result != "SUCCESS":
                log_data["result"] = target_con_result
                logger.error("Failed to Test connection of target db", extra={"data": log_data})
                result.append({'status': 'FAILURE', 'message': target_con_result})

            if mapped_data_['target_db_password'] is None or mapped_data_['target_db_password'] == '' or mapped_data_['target_db_password'] == 'nan':
                    enc_target_db_password = None
            try:
                # update the password with encrypted password
                db_obj.cursor.execute(Service.update_source_target_password, {'?1': enc_source_db_password,
                                                                                '?2': enc_target_db_password,
                                                                                '?3': mapped_data_['run_id']})
                db_obj.commit_changes()
                db_obj.db_disconnect()
                logger.info("Source and Target password are updated with encrypted password.",
                            extra={"data": mapped_data_['run_id']})
            except Exception as e:
                db_obj.db_connect()
                db_obj.cursor.execute(Service.delete_row_from_db_details_main,
                                        {'?1': mapped_data_['run_id']})
                db_obj.commit_changes()
                db_obj.db_disconnect()
                raise Exception(f"Error occurred while updating the source and target password : {str(e)}")
        if result == []:
            result.append({'status': 'SUCCESS', 'message': "No new schemas found"})
        if type(result) != list and result['status'] == 'Failed':
            return result
        else:
            return result[0]
    except Exception as e:
        logger.error(f"Error in send_dbconfig_details: {e}", extra={"data": log_data})
        return {"status": 'Failed', "message": str(e)}


def db_config_details(payload):

    license_type = get_license_type()
    not_mandatory_fields = []
    source_db_type = payload['sourceDBType']

    if license_type.lower() == 'dmap' or license_type.lower() == 'trial':
        not_mandatory_fields= ['applicationName','businessUnit','appplicationId',
                               'applicationSPOCName','applicationSPOCEmail','databaseSPOCName','databaseSPOCEmail',
                               'targetDBHost', 'targetDBName', 'targetDBPort', 'targetDBUserName', 'targetDBPassword']
    elif license_type.lower() == 'dmap pro':
        not_mandatory_fields = ['applicationSPOCName', 'applicationSPOCEmail', 'databaseSPOCName', 'databaseSPOCEmail',
                                'targetDBHost', 'targetDBName', 'targetDBPort', 'targetDBUserName', 'targetDBPassword']
    elif license_type.lower() == 'dmap enterprise':
        if source_db_type == 'oracle':
            not_mandatory_fields = ['targetDBHost', 'targetDBName', 'targetDBPort', 'targetDBUserName',
                                    'targetDBPassword', 'sourceDBSchema', 'targetDBSchema','sourcedsn']
        else:
            not_mandatory_fields = ['targetDBHost', 'targetDBName', 'targetDBPort', 'targetDBUserName',
                                    'targetDBPassword', 'sourceDBSchema', 'targetDBSchema','sourceDBSid','sourceDBiSSid'
                                    ,'sourceDBHost']

    logger = Config.ConfigCls().get_logger('UserDetails')
    dummy_payload = payload.copy()
    dummy_payload["sourceDBUserName"] = "XXXXXX"
    dummy_payload["sourceDBPassword"] = "XXXXXX"
    dummy_payload["targetDBUserName"] = "XXXXXX"
    dummy_payload["targetDBPassword"] = "XXXXXX"
    log_data = {"payload": dummy_payload}
    try:
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        allow_multiple_source_db_types = Config.ConfigCls().get_token('Environment', 'allow_multiple_source_db_types')
        if allow_multiple_source_db_types.lower() == "false":
            db_obj.cursor.execute(AnalyticsReport.fetch_source_db)
            fetch_db_source = db_obj.cursor.fetchall()
            if fetch_db_source:
                db_source = fetch_db_source[0][0].lower()
                if source_db_type.lower() not in [db_source]:
                    return {"status": False,
                            "message": "Error occurred while submitting schema details. Schemas from only one source database type are allowed per node. <br> To submit schema from a different source DB type, please create a new container and submit the schemas there."}
        source_db_name = str(payload['sourceDBName']).upper()
        db_obj.cursor.execute(Analytics.get_app_details, {'?1':source_db_name})
        get_app_details = db_obj.cursor.fetchall()
        application_name = get_app_details[0][0] if get_app_details else ''
        application_id = get_app_details[0][1] if get_app_details else ''

        db_obj.cursor.execute(Analytics.get_db_details, {'?1': source_db_name})
        get_db_details = db_obj.cursor.fetchall()
        db_name = get_db_details[0][0] if get_db_details else ''

        application_name_to_insert = payload['applicationName'] if 'applicationName' in payload else ''
        application_id_to_insert = payload['appplicationId'] if 'appplicationId' in payload else ''

        if application_name.upper() in [application_name_to_insert.upper(),''] and application_id.upper() in [application_id_to_insert.upper(),'']:
            # Commenting logic to check application and database upload limit
            '''
            if License.license_required:
                if License.online:
                    analytics_assessment_limit = get_analytics_assessment_limit()
                else:
                    analytics_assessment_limit = get_analytics_assessment_limit_for_offline_license()
                application_count = int(analytics_assessment_limit["application_count"])
                application_count_used = int(analytics_assessment_limit["application_count_used"])
                database_count = int(analytics_assessment_limit["database_count"])
                database_count_used = int(analytics_assessment_limit["database_count_used"])
                
                if application_name == '' and application_count > 0 and application_count == application_count_used:
                    return {"status": "failed",
                            "message": "You have reached the provided application limit. To upgrade, please contact us at dmap@newtglobalcorp.com."}

                if db_name == '' and database_count >0 and database_count == database_count_used:
                    return {"status": "failed",
                            "message": "You have reached the provided database limit. To upgrade, please contact us at dmap@newtglobalcorp.com."}
            else:
                analytics_assessment_limit = {}

            '''


            if not 'sourceDBSchema' in payload:
                payload['sourceDBSchema'] = ''
            if not 'targetDBSchema' in payload:
                payload['targetDBSchema'] = ''

            payload['sourceDBName'] = str(payload['sourceDBName']).upper()
            # print(request.json)
            logger.debug("Reading db configuration details from payload.", extra={"data": "Configuring db details"})
            source_db_host = payload['sourceDBHost'] if 'sourceDBHost' in payload else payload['sourcedsn']

            source_db_name = str(payload['sourceDBName']).upper()
            source_db_schema = str(payload['sourceDBSchema']).upper() if payload['sourceDBSchema'] else ''
            source_db_port = payload['sourceDBPort'] if 'sourceDBPort' in payload else ''
            source_db_sid_or_sname = payload['sourceDBSid']
            source_db_user_name = payload['sourceDBUserName']
            source_db_password = payload['sourceDBPassword']
            source_dsn = payload['sourcedsn'] if 'sourcedsn' in payload else ''
            db_obj.cursor.execute(General.encrypt_password_details,
                                  {'?1': source_db_password, '?2': DbConfig.encryption_key})
            enc_source_db_password = db_obj.cursor.fetchone()[0]
            source_db_is_sid = payload['sourceDBiSSid']
            source_db_backup_directory_name = payload[
                'sourceBackupDirectoryName'] if 'sourceBackupDirectoryName' in payload else ''
            source_db_service_name = payload['sourceServiceName'] if 'sourceServiceName' in payload else ''

            if license_type == 'dmap' or license_type == 'trail':
                logger.debug('License type is dmap or trail, so skipping ')

            else:
                empty_keys = []
                for ele in payload:
                    if payload[ele] is None or payload[ele] == '':
                        empty_keys.append(ele)
                validate_empty_fields = [i for i in empty_keys if  i in empty_keys and i not in not_mandatory_fields]
                if len(validate_empty_fields):
                    return {"status": 'Failed',
                            "message": "Please enter all the mandatory db details."}

                # Commenting logic to check schema upload limit
                #check_total_assessment_count = False
                #if License.license_required and (license_type == 'dmap pro' or license_type == 'dmap enterprise'):
                #    check_total_assessment_count = True
                #    db_obj.cursor.execute(Analytics.get_total_schemas)
                #    count = db_obj.cursor.fetchall()

                #if check_total_assessment_count and count[0][0] >= assessment_count - assessment_count_used:
                #    return {"status": 'Failed', "message": "You have reached maximum allowed schemas limit.Please remove any of the entry to proceed with this schema."}

                if payload['sourceDBSchema']:
                    if source_db_type.lower() == 'oracle':
                        db_obj.cursor.execute(Analytics.select_schema,
                                              {'?1': source_db_host, '?2': source_db_name,
                                               '?3': source_db_schema})
                        rows = db_obj.cursor.fetchall()
                    else:
                        db_obj.cursor.execute(Analytics.select_dsn_schema,
                                              {'?1': source_dsn, '?2': source_db_name,
                                               '?3': source_db_schema})
                        rows = db_obj.cursor.fetchall()
                    if rows:
                        return {"status": 'Failed',
                                "message": "Another schema entry with same host,DB name and schema name is already available in database."
                                           "Please edit the connection details or remove the existing record to proceed with this entry."}

            # CHECK SOURCE DB CONNECTION
            if source_db_type is not None and source_db_type.lower() =='oracle' and source_db_user_name is not None and source_db_user_name != '' \
                    and source_db_password is not None and source_db_password != '' and source_db_host is not None and source_db_host != '' \
                    and source_db_port is not None and source_db_port != '' and source_db_sid_or_sname is not None and source_db_sid_or_sname != '':
                logger.info("Checking source connection before saving..",
                            extra={"data": ''})
                if payload['sourceDBSchema'] == '':
                    con_result = OracleDatabase.OracleDatabaseCls().test_oracle_connection_db(
                        user_=source_db_user_name, pass_=source_db_password, host_=source_db_host,
                        port_=source_db_port, sid_=source_db_sid_or_sname, is_sid=source_db_is_sid)
                else:
                    con_result = OracleDatabase.OracleDatabaseCls().test_oracle_connection(
                        user_=source_db_user_name, pass_=source_db_password, host_=source_db_host, port_=source_db_port,
                        sid_=source_db_sid_or_sname, schema_name=source_db_schema, is_sid=source_db_is_sid,
                        db_name=source_db_name)
                if con_result != "SUCCESS":
                    log_data["error"] = "Failed source db connection: " + con_result
                    logger.error("Testing source connection failed before saving db config details.",
                                 extra={"data": log_data})
                    return {"status": 'Failed', "message": "Failed source db connection: " + con_result}
            elif source_db_type is not None and 'oracle atp' in source_db_type.lower() and source_db_user_name is not None and source_db_user_name != '' \
                    and source_db_password is not None and source_db_password != '' and source_dsn is not None and source_dsn != '':
                logger.info("Checking source connection before saving..",
                            extra={"data": ''})
                if payload['sourceDBSchema'] == '':
                    con_result = OracleDatabase.OracleDatabaseCls().test_oracle_atp_connection_db(
                        user_=source_db_user_name, pass_=source_db_password, dsn_=source_dsn)
                else:
                    con_result = OracleDatabase.OracleDatabaseCls().test_oracle_atp_connection(
                        user_=source_db_user_name, pass_=source_db_password, dsn_=source_dsn,
                        schema_name=source_db_schema)
                if con_result != "SUCCESS":
                    log_data["error"] = "Failed source db connection: " + con_result
                    logger.error("Testing source connection failed before saving db config details.",
                                 extra={"data": log_data})
                    return {"status": 'Failed', "message": "Failed source db connection: " + con_result}
            else:
                return {"status": 'Failed', "message": "Please enter all the required source db details. "}

            target_db_host = payload['targetDBHost']
            target_db_type = payload['targetDBType']
            target_db_name = payload['targetDBName']
            target_db_port = payload['targetDBPort']
            target_db_user_name = payload['targetDBUserName']
            target_db_password = payload['targetDBPassword']
            db_obj.cursor.execute(General.encrypt_password_details,
                                  {'?1': target_db_password, '?2': DbConfig.encryption_key})
            enc_target_db_password = db_obj.cursor.fetchone()[0]
            target_db_backup_directory_name = payload[
                'targetBackupDirectoryName'] if 'targetBackupDirectoryName' in payload else ''
            target_db_service_name = payload['targetServiceName'] if 'targetServiceName' in payload else ''

            # CHECK TARGET DB CONNECTION
            if target_db_type is not None and 'postgres' in target_db_type.lower() and target_db_user_name is not None and target_db_user_name != '' \
                    and target_db_password is not None and target_db_password != '':
                logger.info("Checking target connection before saving..",
                            extra={"data": ''})
                con_result = pgConnect.PgConnectCls().test_pg_connection(user_=target_db_user_name,
                                                                         pass_=target_db_password,
                                                                         host_=target_db_host, port_=target_db_port,
                                                                         database_=target_db_name)
                if con_result != "SUCCESS":
                    log_data["error"] = "Failed target db connection: " + con_result
                    logger.error("Testing target connection failed before saving db config details.",
                                 extra={"data": log_data})
                    return {"status": 'Failed', "message": "Failed target db connection: " + con_result}


            elif len(target_db_host) == 0 and len(target_db_name) == 0 and len(target_db_port) ==0 and len(target_db_user_name) ==0 and len(target_db_password) ==0:
                logger.debug('Length is 0, so skipping ')

            elif None not in (target_db_host, target_db_name, target_db_port, target_db_user_name,target_db_password):
                log_data["error"] = "Testing target db details."
                logger.error("Testing target db config details.",extra={"data": log_data})
                return {"status": 'Failed', "message": "Please enter all the target db details." }

            user_id = payload['user_id']
            target_environment = payload['targetEnv']
            tools_used = payload['toolTobeUsed']
            logger.debug("Fetching username..", extra={"data": log_data})

            db_obj.cursor.execute(General.get_user_name, {'?1': user_id})
            user_name = db_obj.cursor.fetchall()

            if payload['sourceDBSchema'] == '':
                if source_db_type.lower() == 'oracle':
                    res_con = OracleDatabase.OracleDatabaseCls().test_oracle_connection_db_get_data_db_setup(
                        user_=source_db_user_name,
                        pass_=source_db_password,
                        host_=source_db_host,
                        port_=source_db_port,
                        sid_=source_db_sid_or_sname,
                        is_sid=source_db_is_sid)
                else:
                    res_con = OracleDatabase.OracleDatabaseCls().test_oracle_atp_connection_db_get_data_db_setup(user_=source_db_user_name,
                                                                                              pass_=source_db_password,
                                                                                              dsn_=source_dsn)
                # Commenting logic to check schema upload limit
                '''
                new_schemas_count = len(res_con)
                if License.license_required:
                    db_obj.cursor.execute(Analytics.get_total_schemas)
                    existing_schema_count = db_obj.cursor.fetchall()
                    if existing_schema_count:
                        all_schema_count = int(existing_schema_count[0][0])
                    else:
                        all_schema_count = 0
                    
                    
                    allowed_schema_count = int(analytics_assessment_limit["assessment_count"])
                    assessment_count_used = int(analytics_assessment_limit["assessment_count_used"])
                    if all_schema_count + new_schemas_count > allowed_schema_count - assessment_count_used:
                        return {"status": 'Failed',
                                "message": "You have reached maximum allowed schemas limit.Please remove any of the schema from the database you entered or "
                                           "perform schema assessment."}
                '''
                for each_variable in res_con:
                    schema_name = each_variable[0]
                    db_obj.cursor.execute(General.get_db_list)
                    db_schema_list = db_obj.cursor.fetchall()

                    schema_found = False
                    for db_schema in db_schema_list:
                        if schema_name == db_schema[0] and source_db_host == db_schema[1] and source_db_sid_or_sname == db_schema[2]:
                            schema_found = True
                            break
                    if not schema_found:
                        logger.debug("Creating mapping data to insert in db_details_main table in db.", extra={"data": log_data})
                        mapped_data_ = dict()
                        mapped_data_['source_db_type'] = source_db_type
                        mapped_data_['source_db_host'] = source_db_host
                        mapped_data_['source_db_name'] = source_db_name
                        mapped_data_['source_db_schema'] = schema_name
                        mapped_data_['source_db_port'] = source_db_port
                        mapped_data_['source_db_sid_or_sname'] = source_db_sid_or_sname
                        mapped_data_['source_db_is_sid'] = source_db_is_sid
                        mapped_data_['source_db_username'] = ''
                        mapped_data_['source_db_password'] = ''
                        mapped_data_['source_db_backup_directory_name'] = source_db_backup_directory_name
                        mapped_data_['source_db_servicename'] = source_db_service_name

                        mapped_data_['target_db_type'] = target_db_type
                        mapped_data_['target_db_host'] = target_db_host
                        mapped_data_['target_db_databse'] = target_db_name
                        mapped_data_['target_db_port'] = target_db_port
                        mapped_data_['target_db_username'] = ''
                        mapped_data_['target_db_password'] = ''
                        mapped_data_['target_db_backup_directory_name'] = target_db_backup_directory_name
                        mapped_data_['target_db_servicename'] = target_db_service_name

                        mapped_data_['run_id'] = int(datetime.datetime.now().strftime("%Y%m%d%H%M%S"))
                        new_run_id = mapped_data_['run_id']
                        db_obj.cursor.execute(General.fetch_run_id)
                        fetch_run_ids = db_obj.cursor.fetchall()
                        existing_run_ids = [row[0] for row in fetch_run_ids]
                        while new_run_id in existing_run_ids:
                            new_run_id += 1
                        mapped_data_['run_id'] = new_run_id

                        mapped_data_['created_date'] = datetime.datetime.now()
                        mapped_data_['last_updated_date'] = datetime.datetime.now()
                        mapped_data_['migration_stage'] = 'Discovery'
                        mapped_data_['status'] = 'Not Started'
                        mapped_data_['user_id'] = str(user_id)
                        mapped_data_['created_by'] = str(user_name[0][0])
                        mapped_data_['target_environment'] = target_environment
                        mapped_data_['tools_used'] = tools_used
                        mapped_data_['application_name'] = payload['applicationName'] if 'applicationName' in payload else ''
                        mapped_data_['business_unit'] = payload['businessUnit'] if 'businessUnit' in payload else ''
                        mapped_data_['application_id'] = payload['appplicationId'] if 'appplicationId' in payload else ''
                        mapped_data_['worker_sync_status'] = 'Add'

                        if Config.ConfigCls().get_token('VAULT', 'secret_storage_type').lower() == 'hashi_vault':
                            logger.info("Storing source, target db username, password in vault.", extra={"data": ''})
                            # INSERTING SOURCE, TARGET DB USERNAME AND PASSWORD IN HASHI VAULT
                            secret_dict = {mapped_data_['run_id']: {'source_db_username': source_db_user_name,
                                                                    'source_db_password': enc_source_db_password,
                                                                    'target_db_username': target_db_user_name,
                                                                    'target_db_password': enc_target_db_password}}
                            HashicorpVault.VaultServiceCls().insert_secret_to_vault(secret_dict)
                        else:
                            mapped_data_['source_db_username'] = source_db_user_name
                            mapped_data_['source_db_password'] = source_db_password
                            mapped_data_['target_db_username'] = target_db_user_name
                            mapped_data_['target_db_password'] = target_db_password

                        app_validation = True
                        if license_type == 'dmap pro':
                            schema_data = []
                            temp_payload = payload
                            temp_payload['APPLICATION_ID'] = temp_payload.pop('appplicationId')
                            temp_payload['APPLICATION_NAME'] = temp_payload.pop('applicationName')
                            temp_payload['SOURCE_DB_NAME'] = temp_payload.pop('sourceDBName')
                            schema_data.append(temp_payload)
                            app_validation = validate_application_dtls(temp_payload)
                        elif license_type == 'dmap enterprise':
                            schema_data = []
                            temp_payload = payload.copy()
                            temp_payload['APPLICATION_ID'] = temp_payload.pop('appplicationId')
                            temp_payload['APPLICATION_NAME'] = temp_payload.pop('applicationName')
                            temp_payload['APPLICATION_SPOC_NAME'] = temp_payload.pop('applicationSPOCName')
                            temp_payload['APPLICATION_SPOC_EMAIL'] = temp_payload.pop('applicationSPOCEmail')
                            temp_payload['DB_SPOC_EMAIL'] = temp_payload.pop('databaseSPOCEmail')
                            temp_payload['DB_SPOC_NAME'] = temp_payload.pop('databaseSPOCName')
                            temp_payload['SOURCE_DB_NAME'] = temp_payload.pop('sourceDBName')
                            schema_data.append(temp_payload)
                            app_validation = validate_application_dtls(temp_payload)
                        if app_validation:
                            if license_type == 'dmap enterprise':
                                app_load = load_base_app_details(pd.DataFrame.from_dict(schema_data))
                                if app_load["status"] == "failed":
                                    return {"status": "Failed", "message": app_load["message"]}
                                db_load = load_base_db_details(pd.DataFrame.from_dict(schema_data))
                                if db_load["status"] == "failed":
                                    return {"status": "Failed", "message": db_load["message"]}
                            my_query = db_obj.generate_table_insert(table_name='db_details_main',
                                                                    limit_keys_=['user_id', 'source_db_type', 'source_db_name',
                                                                                 'source_db_host', 'target_db_type',
                                                                                 'source_db_schema', 'source_db_port', 'source_db_sid_or_sname',
                                                                                 'source_db_username', 'source_db_password',
                                                                                 'source_db_backup_directory_name',
                                                                                 'source_db_servicename',
                                                                                 'target_db_host', 'target_db_databse', 'run_id',
                                                                                 'target_db_port', 'target_db_username',
                                                                                 'target_db_password', 'target_db_backup_directory_name',
                                                                                 'target_db_servicename',
                                                                                 'created_date', 'created_by', 'target_environment',
                                                                                 'tools_used',
                                                                                 'last_updated_date', 'migration_stage', 'status',
                                                                                 'source_db_is_sid','application_name','business_unit',
                                                                                 'application_id','worker_sync_status'],
                                                                    mapped_data=mapped_data_)
                            if my_query is None:
                                raise Exception("Exception occurs while creating Insert query")

                            log_data["mapping_data"] = mapped_data_
                            logger.debug("Query to insert db configuration details ..", extra={"data": log_data})
                            log_data.pop("mapping_data")
                            db_obj.db_connect()
                            db_obj.cursor.execute(my_query)

                            # COMMIT THE CHANGES.
                            db_obj.commit_changes()
                            try:
                                # update the password with encrypted password
                                db_obj.cursor.execute(Service.update_source_target_password, {'?1': enc_source_db_password,
                                                                                              '?2': enc_target_db_password,
                                                                                              '?3': mapped_data_['run_id']})
                                db_obj.commit_changes()
                                logger.info("Source and Target password are updated with encrypted password.",
                                            extra={"data": mapped_data_['run_id']})
                            except Exception as e:
                                db_obj.db_connect()
                                db_obj.cursor.execute(Service.delete_row_from_db_details_main,
                                                      {'?1': mapped_data_['run_id']})
                                db_obj.commit_changes()
                                raise Exception(f"Error occurred while updating the source and target password : {str(e)}")

                            if license_type == 'dmap enterprise':
                                load_base_tco_details()

                            create_schema_status(mapped_data_['run_id'])
                            temp_priorities = dict()
                            temp_priorities[mapped_data_['run_id']] = dict()
                            AssessmentRecordCreation.AssessmentRecordCreation().add_merge_priorities(
                                priorities_=temp_priorities)
                        else:
                            return {"status": "Failed",
                                "message": "One application id should be mapped with one application name. Vice versa."}
            elif payload['sourceDBSchema'] != '':
                logger.debug("Creating mapping data to insert in db_details_main table in db.", extra={"data": log_data})
                mapped_data_ = dict()
                mapped_data_['source_db_type'] = source_db_type
                mapped_data_['source_db_host'] = source_db_host
                mapped_data_['source_db_name'] = source_db_name
                mapped_data_['source_db_schema'] = source_db_schema
                mapped_data_['source_db_port'] = source_db_port
                mapped_data_['source_db_sid_or_sname'] = source_db_sid_or_sname
                mapped_data_['source_db_is_sid'] = source_db_is_sid
                mapped_data_['source_db_username'] = ''
                mapped_data_['source_db_password'] = ''
                mapped_data_['source_db_backup_directory_name'] = source_db_backup_directory_name
                mapped_data_['source_db_servicename'] = source_db_service_name
                mapped_data_['source_dsn'] = source_dsn

                mapped_data_['target_db_type'] = target_db_type
                mapped_data_['target_db_host'] = target_db_host
                mapped_data_['target_db_databse'] = target_db_name
                mapped_data_['target_db_port'] = target_db_port
                mapped_data_['target_db_username'] = ''
                mapped_data_['target_db_password'] = ''
                mapped_data_['target_db_backup_directory_name'] = target_db_backup_directory_name
                mapped_data_['target_db_servicename'] = target_db_service_name

                mapped_data_['run_id'] = int(datetime.datetime.now().strftime("%Y%m%d%H%M%S"))
                mapped_data_['created_date'] = datetime.datetime.now()
                mapped_data_['last_updated_date'] = datetime.datetime.now()
                mapped_data_['migration_stage'] = 'Discovery'
                mapped_data_['status'] = 'Not Started'
                mapped_data_['user_id'] = str(user_id)
                mapped_data_['created_by'] = str(user_name[0][0])
                mapped_data_['target_environment'] = target_environment
                mapped_data_['tools_used'] = tools_used
                mapped_data_['application_name'] = payload['applicationName'] if 'applicationName' in payload else ''
                mapped_data_['business_unit'] = payload['businessUnit'] if 'businessUnit' in payload else ''
                mapped_data_['application_id'] = payload['appplicationId'] if 'appplicationId' in payload else ''
                mapped_data_['worker_sync_status'] = 'Add'

                if Config.ConfigCls().get_token('VAULT', 'secret_storage_type').lower() == 'hashi_vault':
                    logger.info("Storing source, target db username, password in vault.", extra={"data": ''})
                    # INSERTING SOURCE, TARGET DB USERNAME AND PASSWORD IN HASHI VAULT
                    secret_dict = {mapped_data_['run_id']: {'source_db_username': source_db_user_name,
                                                            'source_db_password': enc_source_db_password,
                                                            'target_db_username': target_db_user_name,
                                                            'target_db_password': enc_target_db_password}}
                    HashicorpVault.VaultServiceCls().insert_secret_to_vault(secret_dict)
                else:
                    mapped_data_['source_db_username'] = source_db_user_name
                    mapped_data_['source_db_password'] = source_db_password
                    mapped_data_['target_db_username'] = target_db_user_name
                    mapped_data_['target_db_password'] = target_db_password

                app_validation = True
                if license_type == 'dmap pro':
                    schema_data = []
                    temp_payload = payload
                    temp_payload['APPLICATION_ID'] = temp_payload.pop('appplicationId')
                    temp_payload['APPLICATION_NAME'] = temp_payload.pop('applicationName')
                    temp_payload['SOURCE_DB_NAME'] = temp_payload.pop('sourceDBName')
                    schema_data.append(temp_payload)
                    app_validation = validate_application_dtls(temp_payload)
                elif license_type == 'dmap enterprise':
                    schema_data = []
                    temp_payload = payload
                    temp_payload['APPLICATION_ID'] = temp_payload.pop('appplicationId')
                    temp_payload['APPLICATION_NAME'] = temp_payload.pop('applicationName')
                    temp_payload['APPLICATION_SPOC_NAME'] = temp_payload.pop('applicationSPOCName')
                    temp_payload['APPLICATION_SPOC_EMAIL'] = temp_payload.pop('applicationSPOCEmail')
                    temp_payload['DB_SPOC_EMAIL'] = temp_payload.pop('databaseSPOCEmail')
                    temp_payload['DB_SPOC_NAME'] = temp_payload.pop('databaseSPOCName')
                    temp_payload['SOURCE_DB_NAME'] = temp_payload.pop('sourceDBName')
                    schema_data.append(temp_payload)
                    app_validation = validate_application_dtls(temp_payload)
                if app_validation:
                    my_query = db_obj.generate_table_insert(table_name='db_details_main',
                                                            limit_keys_=['user_id', 'source_db_type', 'source_db_name',
                                                                         'source_db_host', 'target_db_type',
                                                                         'source_db_schema', 'source_db_port',
                                                                         'source_db_sid_or_sname',
                                                                         'source_db_username', 'source_db_password',
                                                                         'source_db_backup_directory_name',
                                                                         'source_db_servicename','source_dsn',
                                                                         'target_db_host', 'target_db_databse', 'run_id',
                                                                         'target_db_port', 'target_db_username',
                                                                         'target_db_password',
                                                                         'target_db_backup_directory_name',
                                                                         'target_db_servicename',
                                                                         'created_date', 'created_by', 'target_environment',
                                                                         'tools_used',
                                                                         'last_updated_date', 'migration_stage', 'status',
                                                                         'source_db_is_sid', 'application_name',
                                                                         'business_unit',
                                                                         'application_id', 'worker_sync_status'],
                                                            mapped_data=mapped_data_)
                    if my_query is None:
                        raise Exception("Exception occurs while creating Insert query")

                    log_data["mapping_data"] = mapped_data_
                    logger.debug("Query to insert db configuration details ..", extra={"data": log_data})
                    log_data.pop("mapping_data")
                    db_obj.db_connect()
                    db_obj.cursor.execute(my_query)

                    # COMMIT THE CHANGES.
                    db_obj.commit_changes()
                    try:
                        # update the password with encrypted password
                        db_obj.cursor.execute(Service.update_source_target_password, {'?1': enc_source_db_password,
                                                                                      '?2': enc_target_db_password,
                                                                                      '?3': mapped_data_['run_id']})
                        db_obj.commit_changes()
                        logger.info("Source and Target password are updated with encrypted password.",
                                    extra={"data": mapped_data_['run_id']})
                    except Exception as e:
                        db_obj.db_connect()
                        db_obj.cursor.execute(Service.delete_row_from_db_details_main,
                                              {'?1': mapped_data_['run_id']})
                        db_obj.commit_changes()
                        raise Exception(f"Error occurred while updating the source and target password : {str(e)}")

                    if license_type == 'dmap enterprise':
                        app_load = load_base_app_details(pd.DataFrame.from_dict(schema_data))
                        if app_load["status"] == "failed":
                            DbUtils().delete(mapped_data_['run_id'])
                            return {"status": "Failed", "message": app_load["message"]}
                        db_load = load_base_db_details(pd.DataFrame.from_dict(schema_data))
                        if db_load["status"] == "failed":
                            DbUtils().delete(mapped_data_['run_id'])
                            return {"status": "Failed", "message": db_load["message"]}
                        load_base_tco_details()

                    create_schema_status(mapped_data_['run_id'])
                    temp_priorities = dict()
                    temp_priorities[mapped_data_['run_id']] = dict()
                    AssessmentRecordCreation.AssessmentRecordCreation().add_merge_priorities(priorities_=temp_priorities)
            else:
                return {"status": "Failed",
                 "message": "One application id should be mapped with one application name. Vice versa."}
            db_obj.db_disconnect()
            # ADD THE SCHEMA STATUS ENTRY FOR THE RUN ID
            # create_schema_status(mapped_data_['run_id'])
            #
            # # ADD THE MERGE DETAILS ENTRY HERE AS WELL FOR THE RUN ID
            # logger.debug("Adding default merge priorities..", extra={"data": log_data})
            # temp_priorities = dict()
            # temp_priorities[mapped_data_['run_id']] = dict()
            # print(temp_priorities)
            # AssessmentRecordCreation.AssessmentRecordCreation().add_merge_priorities(priorities_=temp_priorities)
            # Commenting logic to update schema upload limit
            '''
            if payload['sourceDBSchema'] == '':
                schema_count = new_schemas_count
            else:
                schema_count = 1
            if License.license_required:
                # Schema saved successfully in DMAP - Updating meter attribute
                license_update = CommonUtils.update_schema_assessment_limit(schema_count)
                if license_update["status"] == "failed":
                    return {"status": "Failed","message":license_update["message"]}
            '''
            return {"status": "success", "runId": mapped_data_['run_id']}
        else:
            return {"status": "Failed", "message":"Database " +'"'+ source_db_name + '"' +" must be map with application_name " +'"'+application_name +'"'+ " & application_id "+'"' +application_id + "." }

    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while configuring db details.", extra={"data": log_data})
        print(e)
        return {"status": "Failed"}



def update_app_limits(payload):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    try:
        is_app_loc_increment = payload['is_app_loc_increment']
        app_loc = payload['app_loc']
        is_app_increment = payload['is_app_increment']
        app_increment = payload['app_increment']
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(General.get_license_by_status, (DbConfig.encryption_key, Constant.Active))
        rows = db_obj.cursor.fetchall()
        if rows[0] is None:
            message = Message.parse_message(Message.license_new)
            logger.info("No active license found", extra={"data": "license_not_found"})
            raise Exception(message)
        meter_dict = dict()
        license_details = License.update_activation(rows[0][2], rows[0][5], meter_dict)

        if license_details['status'] == Constant.Active:
            logger.info("License Status: ", extra={"data": license_details['status']})
            if is_app_loc_increment or is_app_increment:
                if is_app_increment:
                    meter_dict[License.features_list[9]] = app_increment
                if is_app_loc_increment:
                    meter_dict[License.features_list[5]] = app_loc
            for feature in license_details['activation_meter_attribute']:
                if is_app_loc_increment and feature.get("name") == License.features_list[5]:
                    meter_dict[License.features_list[5]] = feature.get("uses") + app_loc
                if is_app_increment and feature.get("name") == License.features_list[9]:
                    meter_dict[License.features_list[9]] = feature.get("uses") + app_increment

            license_details = License.update_activation(rows[0][2], rows[0][5], meter_dict)
            if license_details['status'] == Constant.Failed:
                return {"status":"failed","message":"You have reached the provided database limit. To upgrade, "
                                                    "please contact us at dmap@newtglobalcorp.com."}
            else:
                return {"status":"success"}
    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while updating app limits in cryptlex.", extra={"data": log_data})
        print(e)
        return {"status": "failed", "message":"Exception occurred while updating app limits in cryptlex: "+str(e)}
def db_list(user_id):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {"user_id": user_id}
    try:
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        active_worker_nodes = []
        node_name = Config.ConfigCls().get_node_name()
        if node_name == 'VM0':
            db_obj.cursor.execute(Analytics.get_active_worker_node_names)
            nodes = db_obj.cursor.fetchall()
            active_worker_nodes = [node[0] for node in nodes]
            items = []
            db_obj.cursor.execute(General.db_details_main_by_user_id, {'?1': user_id})
            ro = db_obj.cursor.fetchall()
        else:
            items = []
            db_obj.cursor.execute(General.db_details_main_by_node_name, {'?1': node_name})
            ro = db_obj.cursor.fetchall()
        for row in ro:
            db_obj.cursor.execute(General.db_details_interim_count, {'?1': row[1]})
            count = db_obj.cursor.fetchall()
            format = '%Y-%m-%d %H:%M:%S'
            last_updated = DbUtils().convert_date(str(row[5]), format)
            items.append(
                {'createdBy': row[0], 'runId': row[1], 'sourceDBName': row[2], 'sourceDBSchema': row[3],
                 'targetDBName': row[4], 'lastUpdated': last_updated, 'step': row[6], 'stepStatus': row[7],
                 'toolsUsed': row[8], 'migrationStep': row[9], 'target_env': row[10], 'target_db_type': row[11],
                 'errors': row[12], 'interim_status': count[0][0], 'assessmentStartTime': row[13],
                 'assessmentEndTime': row[14], 'SchemaConversionStartTime': row[15],
                 'SchemaConversionEndTime': row[16],'sourceDbHost':row[17],'businessUnit':row[18],
                 'applicationName':row[19],'workerNode':row[20],'active_worker_nodes':active_worker_nodes, 'source_db_type': row[21]})

        update_last_login(user_id_=user_id, db_obj_=db_obj,
                          secs=Config.ConfigCls().get_token('DB_LIST', 'REFRESH_FREQUENCY_IN_SECS'))
        return json.dumps(items)
    except Exception as e:
        log_data["error"] = str(e)
        if str(e).startswith("could not connect to server"):
            message = "Please check master node container status"
        else:
            message = str(e)
        logger.error("Exception occurred while getting dblist of specific user.", extra={"data": log_data})
        print(e)
        return {"status": "Failed", "message": message}

def prep_json_report(run_id_):
    """
    Mainly used for prepping the json report
    :return: String formatted json.
    """
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {"run_id": run_id_}
    # SET THE MAIN JSON FORMAT HERE
    main_json = dict()
    # PERFORMANCE APPEND TAG
    main_json['performance'] = list()
    try:
        # CREATE THE DATABASE CLASS OBJECT
        db_obj = Postgres.PostgresCls()

        # CONNECT TO THE DB
        db_obj.db_connect()
        # GETTING RUNID
        logger.debug("getting performance threshold values..", extra={"data": log_data})
        # NAME OF THE OBJECT
        for type_object in ['Function', 'View', 'Procedure']:

            if type_object == 'View':
                logger.debug("Preparing performance test report of 'Views'", extra={"data": log_data})
                # CREATE THE INITIAL TYPE DICTIONARY
                my_type_obj_json = dict()

                # GET THE NAME LIST AND ITS TYPE
                my_type_obj_json['name'] = type_object

                my_type_obj_json['performance'] = list()
                # GET THE QUERY
                logger.debug("Creating query to get the source and target execution times of views in db.",
                             extra={"data": log_data})

                # GET THE DATASET
                data_set = pd.read_sql(sql=General.view_performance_report, params={'?1': run_id_, '?2': 'VIEW'},
                                       con=db_obj.conn)
                logger.info("Calculating the performance levels of views using threshold values.",
                            extra={"data": ''})
                result = PerformanceService().get_threshold_values(run_id_=run_id_)
                lower_threshold_value = result['lower']
                upper_threshold_value = result['upper']
                data_set.sort_values(by= ['label'],inplace=True)
                for index, row in data_set.iterrows():
                    row = row.replace(np.nan, '', regex=False)
                    if index == 0:
                        # print('TYPE= ' + type_object + ', TEST_RUN_ID= ' + str(row['testId']))
                        test_run_threshold_values = PerformanceService().get_thresholds_by_test_run_id(
                            test_run_id_=row['testId'])
                        if test_run_threshold_values is not None:
                            lower_threshold_value = test_run_threshold_values['lower']
                            upper_threshold_value = test_run_threshold_values['upper']
                    if row['targetTime'] and row['sourceTime']:
                        low = (row['sourceTime'] * float(lower_threshold_value)) / 100
                        medium = (row['sourceTime'] * float(upper_threshold_value)) / 100
                        diff = row['targetTime'] - row['sourceTime']
                        if diff <= low:
                            row['color'] = "Green"
                        elif low < diff <= medium:
                            row['color'] = "orange"
                        else:
                            row['color'] = "Red"
                        my_type_obj_json['performance'].append(dict(row))
                    else:
                        row['color'] = "Green"
                        my_type_obj_json['performance'].append(dict(row))

                my_type_obj_json['thresholds'] = {
                    'lower': lower_threshold_value,
                    'upper': upper_threshold_value
                }

                main_json['performance'].append(my_type_obj_json)

            else:
                logger.debug("Preparing performance test report of '" + str(type_object) + "'..",
                             extra={"data": log_data})
                # CREATE THE INITIAL TYPE DICTIONARY
                my_type_obj_json = dict()

                # GET THE NAME LIST AND ITS TYPE
                my_type_obj_json['name'] = type_object

                # GET THE PERFORMANCE OPTION
                my_type_obj_json['performance'] = list()

                # GET THE DATASET
                data_set = pd.read_sql(sql=General.list_performance_report,
                                       params={'?1': run_id_, '?2': type_object.upper()}, con=db_obj.conn)

                result = PerformanceService().get_threshold_values(run_id_=run_id_)
                lower_threshold_value = result['lower']
                upper_threshold_value = result['upper']
                data_set.sort_values(by=['label'], inplace=True)
                for index, row in data_set.iterrows():
                    if index == 0:
                        test_run_threshold_values = PerformanceService().get_thresholds_by_test_run_id(
                            test_run_id_=row['testId'])
                        if test_run_threshold_values is not None:
                            lower_threshold_value = test_run_threshold_values['lower']
                            upper_threshold_value = test_run_threshold_values['upper']

                    row = row.replace(np.nan, '', regex=False)
                    # GET THE ROW ITEM PARAMS
                    my_params = row['params']

                    # CREATE A TEMPORARY LIST ITEM
                    my_temp_list = list()

                    if my_params:
                        # GET THE ROW ITEM PARAM_NAMES
                        try:
                            my_param_names = row['paramNames'].split(',')
                        except Exception as e:
                            my_param_names = []

                        # SPLIT THE ITEMS BY COMMA,
                        logger.debug("Formatting param name and values in dict form", extra={"data": log_data})
                        for idx, item in enumerate(my_params.split(',')):
                            my_temp_dict = dict()
                            try:
                                param_name = my_param_names[idx]
                            except Exception as e:
                                param_name = ""
                            my_temp_dict['value'] = item
                            my_temp_dict['name'] = param_name
                            my_temp_list.append(my_temp_dict)

                    row['params'] = my_temp_list
                    if row['targetTime'] and row['sourceTime']:
                        low = (row['sourceTime'] * float(lower_threshold_value)) / 100
                        medium = (row['sourceTime'] * float(upper_threshold_value)) / 100
                        diff = row['targetTime'] - row['sourceTime']
                        if diff <= low:
                            row['color'] = "Green"
                        elif low < diff <= medium:
                            row['color'] = "orange"
                        else:
                            row['color'] = "Red"
                    else:
                        row['color'] = "Green"
                    # REMOVE PARAM_NAMES FROM THE FINAL JSON
                    if 'paramNames' in row.keys():
                        del row['paramNames']

                    my_type_obj_json['performance'].append(dict(row))

                my_type_obj_json['thresholds'] = {
                    'lower': lower_threshold_value,
                    'upper': upper_threshold_value
                }

                main_json['performance'].append(my_type_obj_json)

        main_json["header_info"] = DbUtils().get_report_header_info(run_id=run_id_)

        db_obj.db_disconnect()
        return main_json
    except Exception as error:
        log_data["error"] = str(error)
        logger.error("Exception occurred while creating performance test report.", extra={"data": log_data})
        main_json["error"] = "error occurred in code performance test"
        return main_json


def get_merge_priorities(run_id_):
    """
    Mainly used to get the merge priorities

    :param run_id: The run_id of the postgres properties file.
    :return: String formatted json.
    """
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {"run_id": run_id_}
    try:
        # CREATE THE DATABASE OBJECT
        db_obj = Postgres.PostgresCls()

        log_data["get_merge_priority_query"] = General.get_merge_priority_mapping
        logger.debug("Query to fetch merge priorities..", extra={"data": log_data})
        # CONNECT TO THE DATABASE
        db_obj.db_connect()
        # EXECUTE YOUR QUERY AND GET YOUR DATASET HERE
        dataset = pd.read_sql(sql=General.get_merge_priority_mapping, params={'?1': run_id_}, con=db_obj.conn)

        # DEFINE YOUR FORMATTED DICTIONARY
        items = OrderedDict()

        # ITERATE THROUGH THE DATASET
        for index, row in dataset.iterrows():

            my_items = dict(row)

            # USE THE BELOW INORDER TO MAIN THE ORDER
            maintain_input_order = Config.ConfigCls().get_token('Database', 'MERGE_ORDER_MAINTAIN')
            # CREATE LOCAL MAINTAINED OUTPUT ORDER
            output_formatted_dict = OrderedDict()

            # ITERATE THROUGH THE KEYS AND FORMAT INPUTS HERE
            logger.debug("Formatting the keys and inputs..", extra={"data": log_data})
            for key in literal_eval(maintain_input_order):
                # GET THE INPUTS HERE
                output_formatted_dict[my_items.get(key.lower())] = str(key).lower()

                # ADD THE ITEMS FOR THE CURRENT RUN_ID
            items[run_id_] = output_formatted_dict

        # DISCONNECT TO THE DATABASE HERE
        db_obj.db_disconnect()

        # RETURN THE JSON FORMATTED CONTENT
        return json.dumps(items)

    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while getting the merge priorities.", extra={"data": log_data})
        print("[ERROR] : UserDetails : get_merge_priorities : ", e)
        return {"status": "Failed"}


def param_json_report(run_id_):
    """
    Mainly used for prepping the json report
    :return: String formatted json.
    """
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {"run_id": run_id_}

    # SET THE MAIN JSON FORMAT HERE
    main_json = dict()

    # PERFORMANCE APPEND TAG
    main_json['performance'] = list()

    try:
        # CREATE THE DATABASE CLASS OBJECT
        db_obj = Postgres.PostgresCls()
        # CONNECT TO THE DB
        db_obj.db_connect()

        # NAME OF THE OBJECT
        for type_object in ['Function', 'View', 'Procedure']:

            if type_object == 'View':
                logger.debug("Preparing performance test report of 'Views'", extra={"data": log_data})
                # CREATE THE INITIAL TYPE DICTIONARY
                my_type_obj_json = dict()

                # GET THE NAME LIST AND ITS TYPE
                my_type_obj_json['name'] = type_object

                # GET THE QUERY
                logger.debug("Creating query to get the obj name, source and target execution times of views in db.",
                             extra={"data": log_data})

                # GET THE DATA SET
                data_set = pd.read_sql(sql=General.pre_view_performance_report, params={'?1': run_id_, '?2': 'VIEW'},
                                       con=db_obj.conn)

                my_type_obj_json['performance'] = json.loads(data_set.to_json(orient='records'))

                main_json['performance'].append(my_type_obj_json)

            else:
                logger.debug("Preparing performance test report of '" + str(type_object) + "'..",
                             extra={"data": log_data})
                # CREATE THE INITIAL TYPE DICTIONARY
                my_type_obj_json = dict()

                # GET THE NAME LIST AND ITS TYPE
                my_type_obj_json['name'] = type_object

                # GET THE PERFORMANCE OPTION
                my_type_obj_json['performance'] = list()

                # GET THE DATA SET
                data_set = pd.read_sql(sql=General.pre_list_performance_report,
                                       params={'?1': run_id_, '?2': type_object.upper()}, con=db_obj.conn)

                logger.debug("Formatting param name and values in dict form", extra={"data": log_data})
                data_set.sort_values(by=['label'], inplace=True)
                for index, row in data_set.iterrows():

                    # GET THE ROW ITEM PARAMS
                    my_params = row['params']

                    # CREATE A TEMPORARY LIST ITEM
                    my_temp_list = list()

                    if my_params:
                        # GET THE ROW ITEM PARAM_NAMES
                        try:
                            my_param_names = row['paramNames'].split(',')
                        except Exception as e:
                            my_param_names = []

                        # SPLIT THE ITEMS BY COMMA,
                        for idx, item in enumerate(my_params.split(',')):
                            my_temp_dict = dict()
                            try:
                                param_name = my_param_names[idx]
                            except Exception as e:
                                param_name = ""
                            my_temp_dict['value'] = item
                            my_temp_dict['name'] = param_name
                            my_temp_list.append(my_temp_dict)

                    row['params'] = my_temp_list

                    # REMOVE PARAM_NAMES FROM THE FINAL JSON
                    if 'paramNames' in row.keys():
                        del row['paramNames']

                    my_type_obj_json['performance'].append(dict(row))

                main_json['performance'].append(my_type_obj_json)

        return main_json
    except Exception as error:
        log_data["error"] = str(error)
        logger.error("Exception occurred while fetching object names in performance test report.",
                     extra={"data": log_data})
        main_json["error"] = "error occurred"
        return main_json

def activate_license(license_key, user_name,url):
    logger = Config.ConfigCls().get_logger('Service')
    log_data = {}
    metadata_dict = dict()
    metadata_dict['email'] = user_name
    # activation license key
    if License.online:
        license_detail = License.activation(license_key, metadata_dict)
        if license_detail['status'] != Constant.Active and license_detail['status'] != Constant.Suspend:
            return {'status': Constant.failed, 'message': license_detail['error_message']}
    if not License.online and License.license_required:
        license_detail = License.activate_offline(license_key)
        if license_detail['status'] != Constant.Active and license_detail['status'] != Constant.Suspend:
            return {'status': Constant.failed, 'message': license_detail['error_message']}
    try:

        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(General.update_license_status, {'?1': Constant.Expired, '?2': Constant.Active})
        format = '%Y-%m-%d %H:%M:%S'
        data_map = dict()
        if License.online:
            activation_updated_time = DbUtils().convert_timezone(
                datetime.datetime.fromtimestamp(license_detail['activation_date']).strftime(
                    "%Y-%m-%d %H:%M:%S"), format)
            expire_updated_time = DbUtils().convert_timezone(
                datetime.datetime.fromtimestamp(license_detail['expiry_date']).strftime(
                    "%Y-%m-%d %H:%M:%S"), format)
            data_map['license_id'] = license_detail['license_id']
            data_map['license_key'] = license_key
            data_map['license_status'] = license_detail['status']
            data_map['license_threshold'] = license_detail['threshold']
            data_map['activation_id'] = license_detail['activation_id']
            data_map['activation_date'] = activation_updated_time
            data_map['valid_upto'] = expire_updated_time
            data_map['offerings'] = license_detail['offerings']
            data_map['enable_validation'] = license_detail['enable_validation']
            if license_detail['license_type'] == 'DMAP Basic':
                data_map['license_type'] = 'DMAP'
            else:
                data_map['license_type'] = license_detail['license_type']
        # for offline license implementation
        else:
            activation_updated_time = DbUtils().convert_timezone(
                datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), format)
            expiry_date = decryptLicense.getofflinevalues(license_key,1)
            license_type = decryptLicense.getofflinevalues(license_key, 2)
            offerings = decryptLicense.getofflinevalues(license_key, 3)
            expire_updated_time = DbUtils().convert_timezone(
                datetime.datetime.fromtimestamp(int(datetime.datetime.strptime(expiry_date, '%Y%m%d').timestamp())).strftime(
                    "%Y-%m-%d %H:%M:%S"), format)

            data_map['license_id'] = 'license_id'
            data_map['license_key'] = license_key
            data_map['license_status'] = 'Active'
            data_map['license_threshold'] = '30'
            data_map['activation_id'] = 'activation_id'
            data_map['activation_date'] = activation_updated_time
            data_map['valid_upto'] = expire_updated_time
            data_map['offerings'] = offerings
            data_map['enable_validation'] = 'Enabled'
            data_map['license_type'] = license_type

        my_query = db_obj.generate_table_insert(table_name='license_detail', mapped_data=data_map,
                                                limit_keys_=['license_id', 'license_type', 'license_key',
                                                             'license_status', 'license_threshold', 'activation_id',
                                                             'issued_date', 'activation_date', 'valid_upto', 'offerings',
                                                             'enable_validation'
                                                             ]
                                                )
        db_obj.cursor.execute(my_query)
        db_obj.commit_changes()
        if License.online:
            db_obj.cursor.execute(General.update_encrypt_data,(license_detail['encrypted_license'], license_detail['encrypted_offerings']))
        else:
            db_obj_ = Postgres.PostgresCls()
            db_obj_.db_connect(is_worker=True)
            conn = db_obj_.conn
            cursor = conn.cursor()
            cursor.execute(General.encrypt_license_details, (license_key, DbConfig.encryption_key))
            encrypted_license = cursor.fetchone()[0]
            cursor.execute(General.encrypt_license_details, (offerings, DbConfig.encryption_key))
            encrypted_offerings = cursor.fetchone()[0]
            db_obj.cursor.execute(General.update_encrypt_data,(encrypted_license, encrypted_offerings))
            conn.commit()
            cursor.close()
            db_obj_.db_disconnect()
        db_obj.commit_changes()
        logger.debug("License activated successfully. Valid upto: " + data_map['valid_upto'], extra={"data": log_data})
        message = Message.parse_message(Message.license_activation, data_map['valid_upto'])
        license_type = get_license_type()
        if License.online:
            for metadata in license_detail['license_metadata']:
                if metadata.get('key') == 'user-name':
                    customer_spoc = metadata.get('value')
                    db_obj.cursor.execute(General.update_customer_spoc, {'?1': customer_spoc})
                    db_obj.commit_changes()
        if license_type == "dmap pro":
            update_pro_master_ip(url)
        db_obj.db_disconnect()
        return {'status': Constant.success, 'message': message}
    except Exception as error:
        log_data["error"] = str(error)
        logger.error("Exception occurred while creating license", extra={"data": log_data})
        return {'status': Constant.failed, 'message': str(error)}


def get_license_details():
    logger = Config.ConfigCls().get_logger('Service')
    log_data = {}
    try:
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect(is_worker=True)
        db_obj.cursor.execute(General.get_license_key)
        license_key_type = db_obj.cursor.fetchall()
        if len(license_key_type[0][0]) == 41:
            db_obj.cursor.execute(General.get_license_details)
        else:
            params = {
                'encryption_key': DbConfig.encryption_key
            }
            db_obj.cursor.execute(General.get_license_details_encrypt, params)
        rows = db_obj.cursor.fetchall()
        history = []
        current = []
        meter_dict = dict()
        for row in rows:
            if row[8].lower() not in ['standard', 'premium', 'worker']:
                offering = 'premium'
            else:
                offering = row[8].lower()
            if row[3] == Constant.Active:
                features_detail = []
                license_details = License.update_activation(row[2], row[5], meter_dict)
                if license_details['status'] == Constant.Failed:
                    return jsonify(status=Constant.failed, message=license_details['error_message'])

                features_detail.append({'feature': 'User Activation Limit',
                                        'allowed': license_details['allowed_activation'],
                                        'used': license_details['used_activation']})
                for feature in license_details['license_meter_attribute']:
                    features_detail.append({'feature': feature.get("name").replace("-"," ").capitalize(),
                                            'allowed': feature.get("allowedUses"),
                                            'used': feature.get("totalUses")})

                format = '%Y-%m-%d %H:%M:%S'
                current_activatedon = DbUtils().convert_timezone(str(row[6]), format)
                current_valid_upto = DbUtils().convert_timezone(str(row[7]), format)

                current.append({'licenseType': row[1].lower(),'licenseType_UI': row[1], 'licenseKey': row[2], 'licenseStatus': row[3],
                                'activation_id': row[5], 'activatedOn': current_activatedon, 'validUpto': current_valid_upto,
                                'featuresDetail': features_detail, 'offering':offering
                                })

            else:
                format = '%Y-%m-%d %H:%M:%S'
                history_activated_on = DbUtils().convert_timezone(str(row[6]), format)
                history_valid_upto = DbUtils().convert_timezone(str(row[7]), format)
                history.append({'licenseType': row[1], 'licenseKey': row[2], 'licenseStatus': row[3],
                                'activation_id': row[5], 'activatedOn': history_activated_on,
                                'validUpto': history_valid_upto, 'offering':offering})

        return json.dumps({'history': history, 'current': current})

    except Exception as error:
        log_data["error"] = str(error)
        logger.error("Exception occurred while getting license details", extra={"data": log_data})
        return jsonify(status=Constant.failed, message=str(error))

def get_app_license_details():
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    try:

        license_required = License.license_required
        license_attributues = {}
        if license_required:
            license_details = get_analytics_assessment_limit()
            license_attributues['app_loc_conversion'] = license_details['app_loc_conversion']
            license_attributues['app_loc_conversion_used'] = license_details['app_loc_conversion_used']
            license_attributues['app_assessment_limit'] = license_details['app_assessment_limit']
            license_attributues['app_assessment_used'] = license_details['app_assessment_used']
        return json.dumps({'license_required': license_required, 'license_attributues': license_attributues})

    except Exception as error:
        log_data["error"] = str(error)
        logger.error("Exception occurred while getting app license details", extra={"data": log_data})
        return jsonify(status=Constant.failed, message=str(error))

def update_app_license_details(payload):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    try:
        app_assessment_count = payload['app_assessment_count']
        is_app_assessment = payload['is_app_assessment']
        is_app_loc = payload['is_app_loc']
        app_assessment_loc = payload['app_assessment_loc']
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(General.get_license_by_status, (DbConfig.encryption_key, Constant.Active))
        rows = db_obj.cursor.fetchall()
        if rows[0] is None:
            message = Message.parse_message(Message.license_new)
            logger.info("No active license found", extra={"data": "license_not_found"})
            raise Exception(message)
        meter_dict = dict()
        license_details = License.update_activation(rows[0][2], rows[0][5], meter_dict)

        if license_details['status'] == Constant.Active:
            logger.info("License Status: ", extra={"data": license_details['status']})
            if is_app_assessment:
                meter_dict[License.features_list[9]] = app_assessment_count
                for feature in license_details['activation_meter_attribute']:
                    if feature.get("name") == License.features_list[3]:
                        meter_dict[License.features_list[9]] = feature.get("uses") + app_assessment_count
                        break
            if is_app_loc:
                meter_dict[License.features_list[5]] = app_assessment_loc
                for feature in license_details['activation_meter_attribute']:
                    if feature.get("name") == License.features_list[3]:
                        meter_dict[License.features_list[5]] = feature.get("uses") + app_assessment_loc
                        break
            license_details = License.update_activation(rows[0][2], rows[0][5], meter_dict)
            if license_details['status'] == Constant.Failed:
                return {"status": "failed",
                        "message": "You have reached the provided app limits. To upgrade, "
                                   "please contact us at dmap@newtglobalcorp.com."}
            else:
                return {"status": "success"}
    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while updating app limits in cryptlex.", extra={"data": log_data})
        print(e)
        return {"status": "failed",
                "message": "Exception occurred while updating app limits in cryptlex: " + str(e)}
def db_create_target_db(payload):
    logger = Config.ConfigCls().get_logger('UserDetails')
    dummy_payload = payload.copy()
    dummy_payload["sourceDBUserName"] = "XXXXXX"
    dummy_payload["sourceDBPassword"] = "XXXXXX"
    dummy_payload["administratorLogin"] = "XXXXXX"
    dummy_payload["administratorLoginPassword"] = "XXXXXX"
    log_data = {"payload": dummy_payload}
    try:
        # print(request.json)
        logger.debug("Reading source db configuration details from payload.", extra={"data": "Configuring db details"})
        source_db_host = payload['sourceDBHost']
        source_db_type = payload['sourceDBType']
        source_db_name = payload['sourceDBName']
        source_db_schema = payload['sourceDBSchema']
        source_db_port = payload['sourceDBPort']
        source_db_sid_or_sname = payload['sourceDBSid']
        source_db_user_name = payload['sourceDBUserName']
        source_db_password = payload['sourceDBPassword']
        source_db_is_sid = payload['sourceDBiSSid']
        source_db_backup_directory_name = payload[
            'sourceBackupDirectoryName'] if 'sourceBackupDirectoryName' in payload else ''
        source_db_service_name = payload['sourceServiceName'] if 'sourceServiceName' in payload else ''

        user_id = payload['user_id']
        target_db_type = payload['targetDBType']
        target_environment = payload['targetEnv']
        tools_used = payload['toolTobeUsed']
        logger.debug("Fetching username..", extra={"data": log_data})
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(General.get_user_name, {'?1': user_id})
        user_name = db_obj.cursor.fetchall()
        logger.debug("Creating mapping data to insert in db_details_main table in db.", extra={"data": log_data})
        mapped_data_ = dict()
        mapped_data_['source_db_type'] = source_db_type
        mapped_data_['source_db_host'] = source_db_host
        mapped_data_['source_db_name'] = source_db_name
        mapped_data_['source_db_schema'] = source_db_schema
        mapped_data_['source_db_port'] = source_db_port
        mapped_data_['source_db_sid_or_sname'] = source_db_sid_or_sname
        mapped_data_['source_db_is_sid'] = source_db_is_sid
        mapped_data_['source_db_username'] = ''
        mapped_data_['source_db_password'] = ''
        mapped_data_['source_db_backup_directory_name'] = source_db_backup_directory_name
        mapped_data_['source_db_servicename'] = source_db_service_name

        mapped_data_['target_db_type'] = target_db_type

        mapped_data_['run_id'] = int(datetime.datetime.now().strftime("%Y%m%d%H%M%S"))
        mapped_data_['created_date'] = datetime.datetime.now()
        mapped_data_['last_updated_date'] = datetime.datetime.now()
        mapped_data_['migration_stage'] = 'Target DB Creation'
        mapped_data_['status'] = 'In Progress'
        mapped_data_['user_id'] = str(user_id)
        mapped_data_['created_by'] = str(user_name[0][0])
        mapped_data_['target_environment'] = target_environment
        mapped_data_['tools_used'] = tools_used

        if Config.ConfigCls().get_token('VAULT', 'secret_storage_type').lower() == 'hashi_vault':
            logger.info("Storing source, target db username, password in vault.", extra={"data": ''})
            # INSERTING SOURCE, TARGET DB USERNAME AND PASSWORD IN HASHI VAULT
            secret_dict = {mapped_data_['run_id']: {'source_db_username': source_db_user_name,
                                                    'source_db_password': source_db_password}}
            HashicorpVault.VaultServiceCls().insert_secret_to_vault(secret_dict)
        else:
            mapped_data_['source_db_username'] = source_db_user_name
            mapped_data_['source_db_password'] = source_db_password

        my_query = db_obj.generate_table_insert(table_name='db_details_main',
                                                limit_keys_=['user_id', 'source_db_type', 'source_db_name',
                                                             'source_db_host', 'target_db_type',
                                                             'source_db_schema', 'source_db_port', 'source_db_sid_or_sname',
                                                             'source_db_username', 'source_db_password',
                                                             'source_db_backup_directory_name',
                                                             'source_db_servicename',
                                                             'run_id', 'created_date', 'created_by',
                                                             'target_environment', 'tools_used',
                                                             'last_updated_date', 'migration_stage', 'status',
                                                             'source_db_is_sid'],
                                                mapped_data=mapped_data_)
        if my_query is None:
            raise Exception("Exception occurs while creating Insert query")

        db_obj.db_connect()
        db_obj.cursor.execute(my_query)

        # COMMIT THE CHANGES.
        db_obj.commit_changes()

        db_obj.db_disconnect()

        # ADD THE SCHEMA STATUS ENTRY FOR THE RUN ID
        create_schema_status(mapped_data_['run_id'])

        # ADD THE MERGE DETAILS ENTRY HERE AS WELL FOR THE RUN ID
        logger.debug("Adding default merge priorities..", extra={"data": log_data})
        temp_priorities = dict()
        temp_priorities[mapped_data_['run_id']] = dict()
        AssessmentRecordCreation.AssessmentRecordCreation().add_merge_priorities(priorities_=temp_priorities)

        target_db = TargetDB.TargetDBClass()
        target_db.az_username = payload['az_username']
        target_db.az_password = payload['az_password']
        target_db.rg_name = payload['rgName']
        target_db.rg_location = payload['rgLocation']
        target_db.server_name = payload['serverName']
        target_db.administrator_login = payload['administratorLogin']
        target_db.administrator_password = payload['administratorLoginPassword']
        target_db.sku_name = payload['skuName']
        target_db.sku_family = payload['skuFamily']
        target_db.sku_size = str(int(payload['skuSizeMB']) * 1024)
        target_db.default_db = payload['defaultdb']
        target_db.postgresql_version = payload['postgresqlVersion']
        target_db.backup_retention_days = payload['backupRetentionDays']
        target_db.public_ip_start = payload['publicipstart']
        target_db.public_ip_end = payload['publicipend']
        target_db.postgresql_port = "5432"
        target_db.postgresql_host = ""
        target_db.run_id = mapped_data_['run_id']

        Azure_Cli_Main.DmapAzureCli().process(target_db)
        check_update_targetdb(target_db)

        return jsonify(status="success")
    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while configuring db details.", extra={"data": log_data})
        print(e)
        return jsonify(status="Failed")


def check_update_targetdb(target_db):
    mapped_data_ = dict()
    mapped_data_['run_id'] = target_db.run_id
    mapped_data_['target_db_host'] = target_db.postgresql_host
    mapped_data_['target_db_database'] = target_db.default_db
    mapped_data_['target_db_port'] = target_db.postgresql_port
    mapped_data_['target_db_username'] = target_db.administrator_login + '@' + target_db.server_name
    mapped_data_['target_db_password'] = target_db.administrator_password
    con_result = pgConnect.PgConnectCls().test_pg_connection(user_=mapped_data_['target_db_username'],
                                                             pass_=mapped_data_['target_db_password'],
                                                             host_=mapped_data_['target_db_host'],
                                                             port_=mapped_data_['target_db_port'],
                                                             database_=mapped_data_['target_db_database'])
    print('check_update_targetdb con_result: ' + str(con_result))
    if con_result == 'SUCCESS':
        db_postgre_obj = Postgres.PostgresCls()
        db_postgre_obj.db_connect()
        db_postgre_obj.cursor.execute(General.encrypt_password_details,
                                      {'?1': mapped_data_['target_db_password'], '?2': DbConfig.encryption_key})
        enc_password = db_postgre_obj.cursor.fetchone()[0]
        mapped_data_['target_db_password'] = enc_password
        db_postgre_obj.cursor.execute(General.update_target_db_details, {'?1': mapped_data_['target_db_host'],
                                                                         '?2': 'Discovery',
                                                                         '?3': mapped_data_['target_db_database'],
                                                                         '?4': mapped_data_['target_db_port'],
                                                                         '?5': mapped_data_['target_db_username'],
                                                                         '?6': mapped_data_['target_db_password'],
                                                                         '?7': 'Not Started',
                                                                         '?8': mapped_data_['run_id']})
        db_postgre_obj.commit_changes()
        db_postgre_obj.db_disconnect()


def get_azure_location():
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    items = []
    try:
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        items = []
        log_data["query"] = General.get_azure_locations
        logger.debug("Fetching all Azure locations.", extra={"data": log_data})
        db_obj.cursor.execute(General.get_azure_locations)
        ro = db_obj.cursor.fetchall()
        for row in ro:
            items.append(
                {'locationName': row[0], 'locationCode': row[1]})
        db_obj.db_disconnect()
        return items
    except Exception as error:
        log_data["error"] = str(error)
        logger.error("Exception occurred while fetching Azure locations.", extra={"data": log_data})
        return items


def azure_login(user_name_: str, password_: str):
    print("Inside azure_login")
    command_string = "login -u {user_name} -p {password}".format(
        user_name=user_name_,
        password=password_
    )
    args = command_string.split()
    cli = get_default_cli()
    cli.invoke(args)
    command_log = list()
    if cli.result.result:
        command_log.append({'request_Status': 'PASS', 'response': cli.result.result, 'error': 'None'})
    elif cli.result.error:
        command_log.append({'request_Status': 'FAIL', 'response': None, 'error': cli.result.error})
    else:
        command_log.append({'request_Status': 'UNKNOWN', 'response': None, 'error': 'UNKNOWN'})

    return command_log


def azure_logout():
    print("Inside azure_logout")
    command_string = "logout"
    args = command_string.split()
    cli = get_default_cli()
    cli.invoke(args)
    command_log = list()
    if cli.result.result:
        command_log.append({'request_Status': 'PASS', 'response': cli.result.result, 'error': 'None'})
    elif cli.result.error:
        command_log.append({'request_Status': 'FAIL', 'response': None, 'error': cli.result.error})
    else:
        command_log.append({'request_Status': 'UNKNOWN', 'response': None, 'error': 'UNKNOWN'})

    return command_log


def update_ora2pg_data_migration_settings(payload):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {"payload": payload}
    pg_db_obj = Postgres.PostgresCls()
    pg_db_obj.db_connect()
    try:
        logger.debug("Creating mapping data to insert ora2pg migration settings details in db", extra={"data": log_data})
        mapped_data_ = dict()
        run_id = payload['run_id']
        pg_db_obj.cursor.execute(General.get_source_db_type, {'?1': run_id})
        source_db_type = pg_db_obj.cursor.fetchone()[0]
        mapped_data_['?1'] = payload['run_id']
        if payload['ignore_dmap_settings'] == 1:
            mapped_data_['?2'] = payload['ignore_dmap_settings']
            log_data["mapping_data"] = mapped_data_
            pg_db_obj.cursor.execute(General.update_ignore_migration_settings, mapped_data_)
        else:
            mapped_data_['?2'] = payload['allow_tables']
            mapped_data_['?3'] = payload['user_selected_table']
            mapped_data_['?4'] = payload['table_list']
            mapped_data_['?5'] = payload['drop_fkey']
            mapped_data_['?6'] = payload['truncate_table']
            mapped_data_['?7'] = payload['disable_triggers']
            mapped_data_['?8'] = payload['migration_mode']
            mapped_data_['?9'] = payload['dump_output_filename']
            mapped_data_['?10'] = payload['dump_file_per_table']
            mapped_data_['?11'] = payload['generate_dump_only']
            mapped_data_['?12'] = payload['ignore_dmap_settings']
            mapped_data_['?13'] = payload['mig_quick_test']
            mapped_data_['?14'] = payload['jobs']
            mapped_data_['?15'] = payload['oracleCopies'] if source_db_type.lower() != 'mssql' else None
            mapped_data_['?16'] = payload['parallelTables']
            mapped_data_['?17'] = payload['parallelismDegree']
            mapped_data_['?18'] = payload['parallelMinRows']
            mapped_data_['?19'] = payload['dataLimit']

            log_data["mapping_data"] = mapped_data_
            pg_db_obj.cursor.execute(General.update_ora2PG_migration_settings, mapped_data_)

        logger.debug("Query to update ora2pg migration settings details ..", extra={"data": log_data})
        log_data.pop("mapping_data")

        # COMMIT THE CHANGES.
        pg_db_obj.commit_changes()

        pg_db_obj.db_disconnect()

        return "success"
    except Exception as e:
        pg_db_obj.db_disconnect()
        print(str(e))
        log_data["error"] = str(e)
        logger.error("Exception occurred while inserting ora2pg migration settings details  for run_id={}".format(payload['run_id']),
                          extra={"data": log_data})
        return "failed"


def get_ora2pg_data_migration_settings(run_id):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {"run_id": run_id}
    try:
        quick_test_count = Config.ConfigCls().get_token('ORA2PG', 'datamigration.quicktest.count')
        file_path = str(Config.ConfigCls().get_token('ORA2PG', 'datamigration.conf.file')) + str(run_id)+'.conf'

        conf_file = Config.ConfigCls().get_token('ORA2PG', 'conf.file')
        my_conf_file = Config.ConfigCls().get_token('ORA2PG', 'datamigration.myconf.file') + str(run_id) + ".conf"

        if os.path.isfile(my_conf_file) is False:
            shutil.copyfile(conf_file, my_conf_file)

        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(General.get_source_db_type, {'?1': run_id})
        source_db_type = db_obj.cursor.fetchone()[0]
        logger.debug("Getting table names in source database run_id: " + str(run_id), extra={"data": log_data})
        db_obj.cursor.execute(General.get_source_table_names, {'?1': run_id})
        source_db_tables = []
        items = []
        tables= db_obj.cursor.fetchall()
        for table in tables:
            source_db_tables.append(table[0])
        db_obj.cursor.execute(General.get_ora2PG_migration_settings, {'?1': run_id})
        migration_details = db_obj.cursor.fetchall()
        for migration_detail in migration_details:
            items.append(
                {'run_id': migration_detail[0], 'allow_tables': migration_detail[1], 'user_selected_table': migration_detail[2], 'table_list': migration_detail[3],
                 'drop_fkey': migration_detail[4], 'truncate_table': migration_detail[5], 'disable_triggers': migration_detail[6], 'migration_mode': migration_detail[7],
                 'last_log_filename': migration_detail[8],'mig_start_time':migration_detail[9],'mig_end_time':migration_detail[10],'source_db_tables':source_db_tables,
                 'generate_dump_only':migration_detail[11],'dump_output_filename':migration_detail[12],
                 'dump_file_per_table':migration_detail[13],'ignore_dmap_settings':migration_detail[14],'file_path':file_path,
                 'mig_quick_test':migration_detail[15],'quick_test_count':quick_test_count,'mig_jobs':migration_detail[16],'mig_oracle_copies':migration_detail[17],
                 'mig_parallel_tables':migration_detail[18],'mig_parallelism_degree':migration_detail[19],
                 'mig_parallel_min_rows':migration_detail[20],'mig_data_limit':migration_detail[21]})
        if(source_db_type.lower() == 'mssql'):
            del items[0]['mig_oracle_copies']
        return json.dumps(items)

    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Exception occurred while getting  Ora2PG Migration Settings of specific runId.", extra={"data": log_data})
        print(e)
        return jsonify(status="failed")


def get_user_name():
    logger = Config.ConfigCls().get_logger('Service')
    log_data = {}
    try:
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect(is_worker = True)
        db_obj.cursor.execute(General.get_user_name)
        rows = db_obj.cursor.fetchall()
        if len(rows) > 0:
            user_name = rows[0][0]
            if len(user_name) > 0:
                return json.dumps({'status': 'success', 'username': user_name})
            else:
                return json.dumps({'status': Constant.failed, 'message':
                                  'No user account in DMAP, please create a new account'})
        else:
            return json.dumps({'status': Constant.failed, 'message':
                              'No user account in DMAP, please create a new account'})

    except Exception as error:
        log_data["error"] = str(error)
        logger.error("Exception occurred while getting user name", extra={"data": log_data})
        return jsonify(status=Constant.failed, message=str(error))


def reset_password(password):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    try:
        log_data["password"] = "XXXXXXXX"
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(General.check_user_exists)
        rows = db_obj.cursor.fetchall()
        print(rows[0][0])
        if rows[0][0] > 0:
            db_obj.cursor.execute(General.reset_password, {'?1': password})
            db_obj.commit_changes()
            yaml_file_path = Config.ConfigCls().get_token('Environment', 'DbConfig.file_path')
            with open(yaml_file_path, "r") as file:
                yaml_data = yaml.safe_load(file)
            node_type = yaml_data['node_type']
            if node_type and node_type[0][0] == 'analytics_master':
                db_obj.cursor.execute(General.update_master_worker_password, {'?1': password})
                db_obj.commit_changes()
            db_obj.db_disconnect()
            return json.dumps({"status": Constant.success})
        else:
            db_obj.db_disconnect()
            return json.dumps({"status": "Failed", "message": "No user found to update the password"})
    except Exception as e:
        print(e)
        log_data["error"] = str(e)
        logger.error("Exception occurred while password reset.", extra={"data": log_data})
        return json.dumps({"status": Constant.failed})

def process_schema_details_excel(user_id, file):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    try:
        input_file = Config.ConfigCls().get_token('Source_Schema_Details', 'input_SourceFile')
        log_data["default_input_file"] = input_file
        logger.debug("Loading uploaded file details into the default input file {}".format(input_file),
                     extra={"data": log_data})

        # Writing input excel data to common template
        with open(input_file, 'wb') as fh:
            fh.write(file.read())

        excel_file = pd.ExcelFile(input_file)

        sheet_names = excel_file.sheet_names

        for sheet in sheet_names:
            result = multiple_schema_details(user_id, input_file,sheet)
            if not result["status"]:
                return result

        return {"status": True}
    except Exception as e:
        log_data["error"] = str(e)
        logger.error("Error occurred while uploading schema details", extra={"data": log_data})
        return {"status": False,
                "message": "Error occurred while uploading schema details.Please fill the file with correct format as sample template"}

def multiple_schema_details(user_id, input_file,sheet_name):
    license_type = get_license_type()
    not_mandatory_fields = []
    expected_columns = []
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    
    db_obj = Postgres.PostgresCls()
    db_obj.db_connect()

    my_excel = pd.ExcelFile(input_file)
    excel_dataset = pd.read_excel(my_excel, header=2,sheet_name=sheet_name)

    excel_dataset = excel_dataset[
        ~excel_dataset["Application Name"].str.startswith(("Based on the source database type", "dmap_sample_"),
                                                          na=False)
    ]

    excel_dataset = excel_dataset.dropna(how="all")
    if "Source DB Port" in excel_dataset.columns:
        excel_dataset = excel_dataset.astype({
            "Source DB Port": "Int64",  # capital I, allows NaN
            "Target DB Port": "Int64"
        })
    else:
        excel_dataset = excel_dataset.astype({
            "Target DB Port": "Int64"
        })
    if "Is SID used" in excel_dataset.columns:
        excel_dataset["Is SID used"] = excel_dataset["Is SID used"].astype(bool)


    source_db_type_col = excel_dataset['Source DB Type']
    if source_db_type_col.nunique() == 1:
        source_db_type = source_db_type_col.iloc[0].lower()
    else:
        if excel_dataset.empty:
            return {"status":True}
        return {"status": False,
                "message": "Error occurred while uploading schema details.Found multiple values in 'Source DB Type' column. It should be either Oracle or Oracle ATP or MSSQL"}

    allow_multiple_source_db_types = Config.ConfigCls().get_token('Environment', 'allow_multiple_source_db_types')
    if allow_multiple_source_db_types.lower() == "false":
        db_obj.cursor.execute(AnalyticsReport.fetch_source_db)
        fetch_db_source = db_obj.cursor.fetchall()
        if fetch_db_source:
            db_source = fetch_db_source[0][0].lower()
            if source_db_type not in [db_source]:
                return {"status": False,
                        "message": "Error occurred while uploading schema details. Schemas from only one source database type are allowed per node. <br> To upload schemas from a different source DB type, please create a new container and submit the schemas there."}

    return_value = {"status": True, "message": ""}
    if sheet_name == 'MSSQL Connection Details':
        flag = False
        excel_dataset = excel_dataset.replace({pd.NA: None})
        excel_dataset = excel_dataset.replace(np.nan, '', regex=True)
        excel_headers_mapping = {
            'Application Name': 'APPLICATION_NAME', 'Business Unit': 'BUSINESS_UNIT',
            'Application ID': 'APPLICATION_ID', 'Source DB Type': 'SOURCE_DB_TYPE',
            'Source DB IP': 'SOURCE_DB_HOST', 'Source DB Port': 'SOURCE_DB_PORT',
            'Source DB Name': 'SOURCE_DB_NAME',
            'Source DB Schema': 'SOURCE_DB_SCHEMA', 'Is SID used': 'SOURCE_DB_IS_SID',
            'Source DB Driver': 'SOURCE_DB_DRIVER', 'SID or Service name': 'SOURCE_DB_SID_OR_SNAME',
            'Source DB Username': 'SOURCE_DB_USERNAME',
            'Source DB Password': 'SOURCE_DB_PASSWORD', 'Data Source Name': 'SOURCE_DSN',
            'Target Database Type': 'TARGET_DB_TYPE', 'Target DB IP': 'TARGET_DB_HOST',
            'Target DB Name': 'TARGET_DB_DATABASE',
            'Target DB Port': 'TARGET_DB_PORT', 'Target DB Username': 'TARGET_DB_USERNAME',
            'Target DB Password': 'TARGET_DB_PASSWORD',
            'Application SPOC Name': 'APPLICATION_SPOC_NAME', 'Application SPOC Email': 'APPLICATION_SPOC_EMAIL',
            'Database SPOC Name': 'DB_SPOC_NAME',
            'Database SPOC Email': 'DB_SPOC_EMAIL'}

        expected_columns = [
            'APPLICATION_NAME', 'BUSINESS_UNIT', 'APPLICATION_ID',
            'SOURCE_DB_TYPE', 'SOURCE_DB_DRIVER', 'SOURCE_DB_NAME',
            'SOURCE_DB_USERNAME', 'SOURCE_DB_PASSWORD', 'TARGET_DB_TYPE',
            'TARGET_DB_HOST', 'TARGET_DB_DATABASE', 'TARGET_DB_PORT',
            'TARGET_DB_USERNAME', 'TARGET_DB_PASSWORD',
            'APPLICATION_SPOC_NAME', 'APPLICATION_SPOC_EMAIL',
            'DB_SPOC_NAME', 'DB_SPOC_EMAIL'
        ]
        not_mandatory_fields = [
            'TARGET_DB_HOST', 'TARGET_DB_DATABASE', 'TARGET_DB_PORT',
            'TARGET_DB_USERNAME', 'TARGET_DB_PASSWORD', 'LOCATION',
            'MISCELLANEOUS_1', 'MISCELLANEOUS_2', 'SOURCE_DB_SCHEMA'
        ]
        new_columns = []
        for col in excel_dataset.columns:
            if pd.isna(col) or str(col).startswith("Unnamed"):  # blank column
                new_columns.append(None)
            else:
                new_columns.append(excel_headers_mapping.get(col, None))

        excel_dataset.columns = new_columns
        for col in excel_dataset.values:
            mapped_data_mssql = dict()
            mapped_data_mssql['application_name']=col[0]
            mapped_data_mssql['business_unit'] = col[1]
            mapped_data_mssql['application_id'] = col[2]
            mapped_data_mssql['source_db_type'] = col[3]
            mapped_data_mssql['source_db_host'] = col[4]
            mapped_data_mssql['source_db_name'] = col[5]
            mapped_data_mssql['source_db_schema'] = '' if pd.isna(col[6]) or col[6] == '' else col[6]
            mapped_data_mssql['source_db_driver'] = col[7]
            mapped_data_mssql['source_db_username'] = col[8]
            mapped_data_mssql['source_db_password'] = col[9]
            mapped_data_mssql['target_db_type'] = None if col[10] in ('', 'nan') else col[10]
            mapped_data_mssql['target_db_host'] = None if col[11] in ('', 'nan') else col[11]
            mapped_data_mssql['target_db_name'] = None if col[12] in ('', 'nan') else col[12]
            mapped_data_mssql['target_db_port'] = None if col[13] in ('', 'nan') else col[13]
            mapped_data_mssql['target_db_username'] = None if col[14] in ('', 'nan') else col[14]
            mapped_data_mssql['target_db_password'] = None if col[15] in ('', 'nan') else col[15]
            mapped_data_mssql['Application SPOC Name'] = col[16]
            mapped_data_mssql['Application SPOC Email'] = col[17]
            mapped_data_mssql['Database SPOC Name'] = col[18]
            mapped_data_mssql['Database SPOC Email'] = col[19]
            mapped_data_mssql['source_db_port'] = col[20]
            mapped_data_mssql['user_id'] = user_id
            mapped_data_mssql['worker_sync_status'] = 'Add'
            mapped_data_mssql['source_db_sid_or_sname'] = ''
            mapped_data_mssql['run_id'] = int(datetime.datetime.now().strftime("%Y%m%d%H%M%S"))
            mapped_data_mssql['created_date'] = datetime.datetime.now()
            mapped_data_mssql['last_updated_date'] = datetime.datetime.now()

            excel_columns = [c for c in excel_dataset.columns if c]

            mandatory_columns = [col for col in expected_columns if col not in not_mandatory_fields]

            missing_columns = []
            for col in mandatory_columns:
                if col not in excel_dataset.columns:
                    missing_columns.append(col)
                    continue
                series = excel_dataset[col]
                # to check column exists but all values empty or NaN
                if series.isna().all() or all(str(v).strip() == "" for v in series.fillna('')):
                    missing_columns.append(col)

            if missing_columns:
                return {
                    "status": False,
                    "message": (
                            "Error occurred while uploading schema details. "
                            "Below mandatory columns are missing in the Excel sheet:<br>"
                            + ", ".join(missing_columns)
                    )
                }
            if mapped_data_mssql['source_db_schema'] == '':
                result = process_mssql_schemas(mapped_data_ = mapped_data_mssql, excel_upload=True)
                # Commenting logic to get license attributes
                '''
                if License.license_required:
                    if License.online:
                        analytics_assessment_limit = get_analytics_assessment_limit()
                    else :
                        analytics_assessment_limit = get_analytics_assessment_limit_for_offline_license()
                else:
                    analytics_assessment_limit = {}
                '''
                app_validation = True
                if license_type == 'dmap pro':
                    schema_data = []
                    temp_payload = {}
                    temp_payload['APPLICATION_ID'] = str(mapped_data_mssql['application_id'])
                    temp_payload['APPLICATION_NAME'] = mapped_data_mssql['application_name']
                    temp_payload['SOURCE_DB_NAME'] =   mapped_data_mssql['source_db_name']
                    schema_data.append(temp_payload)
                    app_validation = validate_application_dtls(temp_payload)
                elif license_type == 'dmap enterprise':
                    schema_data = []
                    temp_payload = {}
                    temp_payload['APPLICATION_ID'] = str(mapped_data_mssql['application_id'])
                    temp_payload['APPLICATION_NAME'] = mapped_data_mssql['application_name']
                    temp_payload['APPLICATION_SPOC_NAME'] = mapped_data_mssql['Application SPOC Name']
                    temp_payload['APPLICATION_SPOC_EMAIL'] = mapped_data_mssql['Application SPOC Email']
                    temp_payload['DB_SPOC_EMAIL'] = mapped_data_mssql['Database SPOC Email']
                    temp_payload['DB_SPOC_NAME'] = mapped_data_mssql['Database SPOC Name']
                    temp_payload['SOURCE_DB_NAME'] = mapped_data_mssql['source_db_name']
                    schema_data.append(temp_payload)
                    app_validation = validate_application_dtls(temp_payload)
                if app_validation and license_type == 'dmap enterprise':
                    app_load = load_base_app_details(pd.DataFrame.from_dict(schema_data))
                    if app_load["status"] == "failed":
                        return {"status": "Failed", "message": app_load["message"]}
                    db_load = load_base_db_details(pd.DataFrame.from_dict(schema_data))
                    if db_load["status"] == "failed":
                        return {"status": "Failed", "message": db_load["message"]}
                if type(result) != list and  result['status'] == 'Failed' :
                    return_value['status'] = False
                    return_value['message'] +=  result['message'] + ", "
                    continue
                elif result == []:
                    continue
                else:
                    flag = True
            else:
                insert_mssql_db_details(mapped_data_mssql, excel_upload=True)
                # Commenting logic to get license attributes
                '''
                if License.license_required:
                    if License.online:
                        analytics_assessment_limit = get_analytics_assessment_limit()
                    else :
                        analytics_assessment_limit = get_analytics_assessment_limit_for_offline_license()
                else:
                    analytics_assessment_limit = {}
                '''
                app_validation = True
                if license_type == 'dmap pro':
                    schema_data = []
                    temp_payload = {}
                    temp_payload['APPLICATION_ID'] = str(mapped_data_mssql['application_id'])
                    temp_payload['APPLICATION_NAME'] = mapped_data_mssql['application_name']
                    temp_payload['SOURCE_DB_NAME'] =   mapped_data_mssql['source_db_name']
                    schema_data.append(temp_payload)
                    app_validation = validate_application_dtls(temp_payload)
                elif license_type == 'dmap enterprise':
                    schema_data = []
                    temp_payload = {}
                    temp_payload['APPLICATION_ID'] = str(mapped_data_mssql['application_id'])
                    temp_payload['APPLICATION_NAME'] = mapped_data_mssql['application_name']
                    temp_payload['APPLICATION_SPOC_NAME'] = mapped_data_mssql['Application SPOC Name']
                    temp_payload['APPLICATION_SPOC_EMAIL'] = mapped_data_mssql['Application SPOC Email']
                    temp_payload['DB_SPOC_EMAIL'] = mapped_data_mssql['Database SPOC Email']
                    temp_payload['DB_SPOC_NAME'] = mapped_data_mssql['Database SPOC Name']
                    temp_payload['SOURCE_DB_NAME'] = mapped_data_mssql['source_db_name']
                    schema_data.append(temp_payload)
                    app_validation = validate_application_dtls(temp_payload)
                if app_validation and license_type == 'dmap enterprise':
                    app_load = load_base_app_details(pd.DataFrame.from_dict(schema_data))
                    if app_load["status"] == "failed":
                        return {"status": "Failed", "message": app_load["message"]}
                    db_load = load_base_db_details(pd.DataFrame.from_dict(schema_data))
                    if db_load["status"] == "failed":
                        return {"status": "Failed", "message": db_load["message"]}
                db_obj.cursor.execute(General.encrypt_password_details,
                                  {'?1': mapped_data_mssql['source_db_password'], '?2': DbConfig.encryption_key})
                enc_source_db_password = db_obj.cursor.fetchone()[0]
                db_obj.cursor.execute(General.encrypt_password_details,
                                    {'?1': mapped_data_mssql['target_db_password'], '?2': DbConfig.encryption_key})
                enc_target_db_password = db_obj.cursor.fetchone()[0]
                if mapped_data_mssql['target_db_password'] is None or mapped_data_mssql['target_db_password'] == '':
                        enc_target_db_password = None
                try:
                    # update the password with encrypted password
                    db_obj.cursor.execute(Service.update_source_target_password, {'?1': enc_source_db_password,
                                                                                    '?2': enc_target_db_password,
                                                                                    '?3': mapped_data_mssql['run_id']})
                    db_obj.commit_changes()
                    logger.info("Source and Target password are updated with encrypted password.",
                                extra={"data": mapped_data_mssql['run_id']})
                except Exception as e:
                    db_obj.db_connect()
                    db_obj.cursor.execute(Service.delete_row_from_db_details_main,
                                            {'?1': mapped_data_mssql['run_id']})
                    db_obj.commit_changes()
                    raise Exception(f"Error occurred while updating the source and target password : {str(e)}")     
                time.sleep(1)
                
        threading.Thread(target=validate_schemas).start()
        if flag == True and return_value['status'] == False:
            return_value['message'] = "Partially uploaded schemas, " + return_value['message']
        db_obj.db_disconnect()
        return return_value


    if license_type.lower() == 'dmap' or license_type.lower() == 'trial':
        not_mandatory_fields = ['APPLICATION_NAME', 'BUSINESS_UNIT',
                                'APPLICATION_ID',
                                'APPLICATION_SPOC_NAME', 'APPLICATION_SPOC_EMAIL', 'DB_SPOC_NAME', 'DB_SPOC_EMAIL',
                                'TARGET_DB_HOST', 'TARGET_DB_DATABSE', 'TARGET_DB_PORT', 'TARGET_DB_USERNAME',
                                'TARGET_DB_PASSWORD','LOCATION', 'MISCELLANEOUS_1', 'MISCELLANEOUS_2', 'SOURCE_DB_SCHEMA']
        expected_columns = ['SOURCE_DB_TYPE', 'SOURCE_DB_HOST', 'SOURCE_DB_PORT', 'SOURCE_DB_NAME',
                            'SOURCE_DB_IS_SID',
                            'SOURCE_DB_SID_OR_SNAME', 'SOURCE_DB_USERNAME', 'SOURCE_DB_PASSWORD', 'TARGET_DB_TYPE',
                            'TARGET_DB_HOST',
                            'TARGET_DB_DATABASE', 'TARGET_DB_PORT', 'TARGET_DB_USERNAME', 'TARGET_DB_PASSWORD']
    elif license_type.lower() == 'dmap pro':
        not_mandatory_fields = ['APPLICATION_SPOC_NAME', 'APPLICATION_SPOC_EMAIL', 'DB_SPOC_NAME', 'DB_SPOC_EMAIL',
                                'TARGET_DB_HOST', 'TARGET_DB_DATABSE', 'TARGET_DB_PORT', 'TARGET_DB_USERNAME',
                                'TARGET_DB_PASSWORD','LOCATION', 'MISCELLANEOUS_1', 'MISCELLANEOUS_2','SOURCE_DB_SCHEMA']
        expected_columns = ['APPLICATION_NAME', 'BUSINESS_UNIT', 'APPLICATION_ID',
                            'SOURCE_DB_TYPE', 'SOURCE_DB_HOST', 'SOURCE_DB_PORT', 'SOURCE_DB_NAME',
                            'SOURCE_DB_IS_SID',
                            'SOURCE_DB_SID_OR_SNAME', 'SOURCE_DB_USERNAME', 'SOURCE_DB_PASSWORD', 'TARGET_DB_TYPE',
                            'TARGET_DB_HOST',
                            'TARGET_DB_DATABASE', 'TARGET_DB_PORT', 'TARGET_DB_USERNAME', 'TARGET_DB_PASSWORD']
    elif license_type.lower() == 'dmap enterprise':
        not_mandatory_fields = ['TARGET_DB_HOST', 'TARGET_DB_DATABSE', 'TARGET_DB_PORT', 'TARGET_DB_USERNAME',
                                'TARGET_DB_PASSWORD','LOCATION', 'MISCELLANEOUS_1', 'MISCELLANEOUS_2', 'SOURCE_DB_SCHEMA']
        if source_db_type.lower() == 'oracle':
            expected_columns = ['APPLICATION_NAME', 'BUSINESS_UNIT', 'APPLICATION_ID',
                                'SOURCE_DB_TYPE', 'SOURCE_DB_HOST', 'SOURCE_DB_PORT', 'SOURCE_DB_NAME',
                                'SOURCE_DB_IS_SID',
                                'SOURCE_DB_SID_OR_SNAME', 'SOURCE_DB_USERNAME', 'SOURCE_DB_PASSWORD', 'TARGET_DB_TYPE',
                                'TARGET_DB_HOST',
                                'TARGET_DB_DATABASE', 'TARGET_DB_PORT', 'TARGET_DB_USERNAME', 'TARGET_DB_PASSWORD',
                                'APPLICATION_SPOC_NAME',
                                'APPLICATION_SPOC_EMAIL', 'DB_SPOC_NAME', 'DB_SPOC_EMAIL']
        else:
            expected_columns = ['APPLICATION_NAME', 'BUSINESS_UNIT', 'APPLICATION_ID',
                                'SOURCE_DB_TYPE', 'SOURCE_DSN', 'SOURCE_DB_NAME',
                                'SOURCE_DB_USERNAME', 'SOURCE_DB_PASSWORD', 'TARGET_DB_TYPE',
                                'TARGET_DB_HOST',
                                'TARGET_DB_DATABASE', 'TARGET_DB_PORT', 'TARGET_DB_USERNAME', 'TARGET_DB_PASSWORD',
                                'APPLICATION_SPOC_NAME',
                                'APPLICATION_SPOC_EMAIL', 'DB_SPOC_NAME', 'DB_SPOC_EMAIL']

    excel_headers_mapping = {'Application Name':'APPLICATION_NAME','Business Unit':'BUSINESS_UNIT','Application ID':'APPLICATION_ID',
                             'Source DB Type':'SOURCE_DB_TYPE','Source DB IP':'SOURCE_DB_HOST','Source DB Port':'SOURCE_DB_PORT',
                             'Source DB Name':'SOURCE_DB_NAME','Source DB Schema':'SOURCE_DB_SCHEMA','Is SID used':'SOURCE_DB_IS_SID','SID or Service name':'SOURCE_DB_SID_OR_SNAME',
                             'Source DB Username':'SOURCE_DB_USERNAME','Source DB Password':'SOURCE_DB_PASSWORD','Data Source Name':'SOURCE_DSN',
                             'Target Database Type':'TARGET_DB_TYPE',
                             'Target DB IP':'TARGET_DB_HOST','Target DB Name':'TARGET_DB_DATABASE',
                             'Target DB Port':'TARGET_DB_PORT','Target DB Username':'TARGET_DB_USERNAME','Target DB Password':'TARGET_DB_PASSWORD',
                             'Application SPOC Name':'APPLICATION_SPOC_NAME','Application SPOC Email':'APPLICATION_SPOC_EMAIL',
                             'Database SPOC Name':'DB_SPOC_NAME','Database SPOC Email':'DB_SPOC_EMAIL'}
    try:

        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()

        # Getting Analytics Assessment Limit from Cryptlex
        # Commenting logic to get license attributes
        '''
        if License.license_required:
            if License.online:
                analytics_assessment_limit = get_analytics_assessment_limit()
            else :
                analytics_assessment_limit = get_analytics_assessment_limit_for_offline_license()
        else:
            analytics_assessment_limit = {}
        '''
        # Reading excel data to pandas dataframe
        logger.debug("Reading config details from default input file..", extra={"data": log_data})

        old_columns = excel_dataset.columns
        new_column_names = []
        for column in old_columns:
            if not column.startswith("Unnamed"):
                new_column_names.append(excel_headers_mapping[column])
            else:
                new_column_names.append(column)
        excel_dataset.columns = new_column_names
        excel_columns = []
        for col in excel_dataset.columns:
            excel_columns.append(col)
        missing_columns = []
        for column in expected_columns:
            if column not in excel_columns:
                missing_columns.append(column)

        if len(missing_columns):
            return {"status": False,
                    "message": "Error occured while uploading schema details.Below columns are missing in excel.Please add and upload it again"
                               " <br>" + ', '.join(missing_columns)}

        if 'SOURCE_DB_HOST' not in excel_dataset.columns:
            # Create it by copying from 'SOURCE_DSN'
            excel_dataset['SOURCE_DB_HOST'] = excel_dataset['SOURCE_DSN']
        # REPLACE ALL NAN'S WITH null
        #excel_dataset = excel_dataset.replace(np.nan, '', regex=True)
        excel_dataset = excel_dataset.replace({pd.NA: None})
        exclude_cols = ["Source DB Port", "Target DB Port"]
        excel_dataset.loc[:, ~excel_dataset.columns.isin(exclude_cols)] = (
            excel_dataset.loc[:, ~excel_dataset.columns.isin(exclude_cols)]
            .replace(np.nan, '', regex=True)
        )

        if source_db_type == 'oracle':
            excel_dataset['SOURCE_DB_PORT'] = excel_dataset['SOURCE_DB_PORT'].apply(str)
        excel_dataset['TARGET_DB_PORT'] = excel_dataset['TARGET_DB_PORT'].apply(str)
        excel_dataset['APPLICATION_ID'] = excel_dataset['APPLICATION_ID'].apply(str)
        excel_dataset['BUSINESS_UNIT'] = excel_dataset['BUSINESS_UNIT'].apply(str)
        excel_dataset['APPLICATION_NAME'] = excel_dataset['APPLICATION_NAME'].apply(str)

        if 'TARGET_DB_DATABASE' in excel_dataset.columns:
            excel_dataset = excel_dataset.rename(columns={'TARGET_DB_DATABASE': 'TARGET_DB_DATABSE'})
        if 'SOURCE_DB_NAME' in excel_dataset.columns:
            excel_dataset['SOURCE_DB_NAME'] = excel_dataset['SOURCE_DB_NAME'].str.upper()
        if 'SOURCE_DB_SCHEMA' in excel_dataset.columns:
            excel_dataset['SOURCE_DB_SCHEMA'] = excel_dataset['SOURCE_DB_SCHEMA'].str.upper()

        nan_empty_keys = excel_dataset.columns[excel_dataset.isnull().any()].tolist()
        empty_values = excel_dataset.columns[excel_dataset.eq('').any()].tolist()
        empty_keys = nan_empty_keys + empty_values
        validate_empty_fields = [i for i in empty_keys if i in empty_keys and i not in not_mandatory_fields]
        if len(validate_empty_fields):
            return {"status": False,
                    "message": "Please enter all the mandatory db details."}

        failed_attempts = []
        for index,row in excel_dataset.iterrows():
            if row['SOURCE_DB_SCHEMA'] == '':
                source_db_user_name = row['SOURCE_DB_USERNAME']
                source_db_password = row['SOURCE_DB_PASSWORD']
                source_db_port = row['SOURCE_DB_PORT']
                if source_db_type.lower() == 'oracle':
                    source_db_sid_or_sname = row['SOURCE_DB_SID_OR_SNAME']
                    source_db_is_sid = row['SOURCE_DB_IS_SID']
                    source_db_host = row['SOURCE_DB_HOST']
                    res_con = OracleDatabase.OracleDatabaseCls().test_oracle_connection_db_get_data(
                        user_=source_db_user_name,
                        pass_=source_db_password,
                        host_=source_db_host,
                        port_=source_db_port,
                        sid_=source_db_sid_or_sname,
                        is_sid=source_db_is_sid)
                else:
                    source_dsn = row['SOURCE_DSN']
                    res_con = OracleDatabase.OracleDatabaseCls().test_oracle_atp_connection_db_get_data(
                        user_=source_db_user_name,
                        pass_=source_db_password,
                        dsn_=source_dsn)

                res_res, res = res_con
                if res == "Success":
                    sorted_res = sorted(res_res, key=lambda x: x[0].lower(), reverse=True)
                    for each_variable in sorted_res:
                        schema_name = each_variable[0]
                        db_obj.cursor.execute(General.get_db_list)
                        db_schema_list = db_obj.cursor.fetchall()

                        schema_found = False
                        for db_schema in db_schema_list:
                            if schema_name == db_schema[0] and ((source_db_type.lower() == 'oracle' and source_db_host == db_schema[1] and source_db_sid_or_sname == db_schema[2]) or \
                                                                (source_db_type.lower() == 'oracle atp' and source_dsn.lower() == db_schema[3].lower())):
                                schema_found = True

                                db_obj.cursor.execute(Analytics.get_total_schemas)
                                count = db_obj.cursor.fetchall()

                                delete_schema_count = 0
                                error_rows = []
                                applid_mismatch = []

                                check_total_assessment_count = False
                                if License.license_required and (license_type == 'dmap pro' or license_type == 'dmap enterprise'):
                                    check_total_assessment_count = True

                                row['SOURCE_DB_SCHEMA'] = schema_name
                                excel_dataset_records = excel_dataset.to_dict('records')

                                existing_schemas = get_analytics_schema_details(True)
                                add_or_update_schemas = []
                                delete_schemas = []

                                # Getting existing DB records
                                if existing_schemas['status'] != "failed":
                                    schema_dataset_records = existing_schemas['data_set']

                                    row['SOURCE_DB_SCHEMA'] = schema_name
                                    row_dict = [row.to_dict()]

                                    #excel_dataset_records = excel_dataset.to_dict('records')
                                    #excel_dataset_records = row_dict.to_dict('records')
                                    # Checking for updated or additional records in Excel
                                    for schema in row_dict:
                                        if schema not in schema_dataset_records:
                                            add_or_update_schemas.append(schema)
                                    # Checking for deleted records in Database
                                    for schema in schema_dataset_records:
                                        if schema not in row_dict:
                                            if source_db_type == "oracle":
                                                db_obj.cursor.execute(Analytics.get_worker_sync_status,
                                                                      {'?1': schema['SOURCE_DB_HOST'],
                                                                       '?2': schema['SOURCE_DB_NAME'],
                                                                       '?3': schema['SOURCE_DB_SCHEMA']})
                                            else:
                                                db_obj.cursor.execute(Analytics.get_dsn_worker_sync_status,
                                                                      {'?1': schema['SOURCE_DSN'],
                                                                       '?2': schema['SOURCE_DB_NAME'],
                                                                       '?3': schema['SOURCE_DB_SCHEMA']})
                                            rows = db_obj.cursor.fetchall()

                                            if int(rows[0][0]) > 0:
                                                delete_schema_count = delete_schema_count + 1
                                            delete_schemas.append(schema)
                                else:
                                    return {"status": False}

                                if len(add_or_update_schemas) > 0:
                                    new_entries_count = find_new_entries(add_or_update_schemas,source_db_type)
                                else:
                                    new_entries_count = 0
                                # Commenting logic to check schema upload limit
                                '''
                                if check_total_assessment_count:
                                    if (new_entries_count + int(count[0][0])) <= int(assessment_count) - int(assessment_count_used):
                                        logger.debug('checkTotalAssessmentCount')
                                    else:
                                        return {"status": False,
                                                "message": "DMAP license allows you to run assessment for " + str(
                                                    assessment_count) + " schemas. Please remove additional entries from excel file and upload again."
                                                                        "<br>If you wish to increase the schema assessment limit, then please contact your DMAP sales representative."}
                                '''
                                not_updated_source_schemas = []
                                not_updated_target_schemas = []
                                if len(add_or_update_schemas) > 0:
                                    app_id_mismatch = []
                                    for schema in add_or_update_schemas:
                                        if source_db_type.lower() == 'oracle':
                                            db_obj.cursor.execute(Analytics.select_schema,
                                                                  {'?1': schema['SOURCE_DB_HOST'],
                                                                   '?2': schema['SOURCE_DB_NAME'],
                                                                   '?3': schema['SOURCE_DB_SCHEMA']})
                                        else:
                                            db_obj.cursor.execute(Analytics.select_dsn_schema,
                                                                  {'?1': schema['SOURCE_DSN'],
                                                                   '?2': schema['SOURCE_DB_NAME'],
                                                                   '?3': schema['SOURCE_DB_SCHEMA']})
                                        rows = db_obj.cursor.fetchall()

                                        if len(rows) > 0 and (
                                                license_type == 'dmap pro' or license_type == 'dmap enterprise'):

                                            worker_sync_status = find_worker_sync_status(schema)
                                            if worker_sync_status['status'] == 'success':
                                                sync_status = worker_sync_status['sync_status']
                                            else:
                                                sync_status = 'Update'

                                            db_obj.cursor.execute(General.encrypt_password_details,
                                                                  {'?1': schema['SOURCE_DB_PASSWORD'], '?2': DbConfig.encryption_key})
                                            enc_source_db_password = db_obj.cursor.fetchone()[0]
                                            db_obj.cursor.execute(General.encrypt_password_details,
                                                                  {'?1': schema['TARGET_DB_PASSWORD'], '?2': DbConfig.encryption_key})
                                            enc_target_db_password = db_obj.cursor.fetchone()[0]
                                            if source_db_type.lower() == 'oracle':
                                                params = {
                                                    '?1': sync_status, '?2': schema['APPLICATION_NAME'],
                                                    '?3': schema['BUSINESS_UNIT'],
                                                    '?6': schema['SOURCE_DB_TYPE'],
                                                    '?7': schema['SOURCE_DB_PORT'],
                                                    '?8': schema['SOURCE_DB_IS_SID'], '?9': schema['SOURCE_DB_SID_OR_SNAME'],
                                                    '?10': schema['SOURCE_DB_USERNAME'],
                                                    '?11': enc_source_db_password, '?12': schema['TARGET_DB_TYPE'],
                                                    '?13': schema['TARGET_DB_HOST'],
                                                    '?14': schema['TARGET_DB_DATABSE'], '?15': schema['TARGET_DB_PORT'],
                                                    '?16': schema['TARGET_DB_USERNAME'],
                                                    '?17': enc_target_db_password, '?18': schema['SOURCE_DB_HOST'],
                                                    '?19': schema['SOURCE_DB_NAME'],
                                                    '?20': schema['SOURCE_DB_SCHEMA'],
                                                    '?21': datetime.datetime.now(),
                                                    '?22': schema['APPLICATION_ID']
                                                }
                                            else:
                                                params = {
                                                    '?1': sync_status, '?2': schema['APPLICATION_NAME'],
                                                    '?3': schema['BUSINESS_UNIT'],
                                                    '?6': schema['SOURCE_DB_TYPE'],
                                                    '?7': schema['SOURCE_DSN'],
                                                    '?10': schema['SOURCE_DB_USERNAME'],
                                                    '?11': enc_source_db_password, '?12': schema['TARGET_DB_TYPE'],
                                                    '?13': schema['TARGET_DB_HOST'],
                                                    '?14': schema['TARGET_DB_DATABSE'], '?15': schema['TARGET_DB_PORT'],
                                                    '?16': schema['TARGET_DB_USERNAME'],
                                                    '?17': enc_target_db_password, '?18': schema['SOURCE_DSN'],
                                                    '?19': schema['SOURCE_DB_NAME'],
                                                    '?20': schema['SOURCE_DB_SCHEMA'],
                                                    '?21': datetime.datetime.now(),
                                                    '?22': schema['APPLICATION_ID']
                                                }
                                            if validate_application_dtls(schema):
                                                if sync_status == 'Update':
                                                    result = is_update_allowed(schema)
                                                    if result["status"] == "success":
                                                        if result["is_source_changed"] is False and result[
                                                            "is_target_changed"] is False:
                                                            if source_db_type.lower() == 'oracle':
                                                                db_obj.cursor.execute(Analytics.update_schema_details, params)
                                                            else:
                                                                db_obj.cursor.execute(Analytics.update_dsn_schema_details,
                                                                                      params)
                                                            db_obj.commit_changes()
                                                        else:
                                                            if result["is_source_changed"] is True and result[
                                                                "is_target_changed"] is True:
                                                                if (result["source_can_change"] and result[
                                                                    "target_can_change"]) or (
                                                                        result["is_target_password_changed"] and result[
                                                                    "target_password_can_change"]) or (
                                                                        result["is_source_password_changed"] and result[
                                                                    "source_password_can_change"]):
                                                                    if source_db_type.lower() == 'oracle':
                                                                        db_obj.cursor.execute(
                                                                            Analytics.update_schema_details, params)
                                                                    else:
                                                                        db_obj.cursor.execute(
                                                                            Analytics.update_dsn_schema_details,
                                                                            params)
                                                                    db_obj.commit_changes()
                                                                else:
                                                                    not_updated_source_schemas.append(str(result["run_id"]))
                                                            elif result["is_source_changed"] is False and result[
                                                                "is_target_changed"] is True:
                                                                if (result["target_can_change"]) or (
                                                                        result["is_target_password_changed"] and result[
                                                                    "target_password_can_change"]):
                                                                    if source_db_type.lower() == 'oracle':
                                                                        db_obj.cursor.execute(
                                                                            Analytics.update_schema_details, params)
                                                                    else:
                                                                        db_obj.cursor.execute(
                                                                            Analytics.update_dsn_schema_details,
                                                                            params)
                                                                    db_obj.commit_changes()
                                                                else:
                                                                    not_updated_target_schemas.append(str(result["run_id"]))
                                                            elif result["is_source_changed"] is True and result[
                                                                "is_target_changed"] is False:
                                                                if (result["source_can_change"]) or (
                                                                        result["is_source_password_changed"] and result[
                                                                    "source_password_can_change"]):
                                                                    if source_db_type.lower() == 'oracle':
                                                                        db_obj.cursor.execute(
                                                                            Analytics.update_schema_details, params)
                                                                    else:
                                                                        db_obj.cursor.execute(
                                                                            Analytics.update_dsn_schema_details,
                                                                            params)
                                                                    db_obj.commit_changes()
                                                                else:
                                                                    not_updated_source_schemas.append(str(result["run_id"]))

                                                else:
                                                    if source_db_type.lower() == 'oracle':
                                                        db_obj.cursor.execute(Analytics.update_schema_details, params)
                                                    else:
                                                        db_obj.cursor.execute(Analytics.update_dsn_schema_details,
                                                                              params)
                                                    db_obj.commit_changes()
                                            else:
                                                applid_mismatch.append(schema)
                                        else:
                                            validating_null = excel_schema_validation(schema, not_mandatory_fields)
                                            source_db_name = schema['source_db_name']
                                            db_obj.cursor.execute(Analytics.get_app_details,
                                                                  {'?1': source_db_name.upper()})
                                            get_app_details = db_obj.cursor.fetchall()
                                            if get_app_details:
                                                application_name = get_app_details[0][0]
                                                application_id = get_app_details[0][1]
                                                if schema['APPLICATION_NAME'] == application_name and schema['APPLICATION_ID'] == application_id:
                                                    if validating_null.get('status'):
                                                        if validate_application_dtls(schema):
                                                            result = insert_schema_details(user_id, schema)
                                                            db_obj.commit_changes()
                                                            if result:
                                                                logger.debug('multiple_schema_details - Result')

                                                            else:
                                                                return {"status": False}
                                                        else:
                                                            applid_mismatch.append(schema)
                                                    else:
                                                        error_rows.append(validating_null.get("empty_value_details"))
                                                else:
                                                    app_id_mismatch.append(
                                                        (source_db_name, application_name, application_id))
                                            else:
                                                result = insert_schema_details(user_id, schema)
                                                db_obj.commit_changes()
                                                if result:
                                                    logger.debug('multiple_schema_details - Result')

                                                else:
                                                    return {"status": False}

                                    # Update License parameters
                                    if License.license_required:
                                        license_update = CommonUtils.update_schema_assessment_limit(new_entries_count)
                                        if license_update["status"] == "failed":
                                            return {"status": "Failed", "message": license_update["message"]}
                                    if app_id_mismatch:
                                        message = "Following Databases must be mapped with the Existing Application_name & Application_id: \n" + '\n, '.join(
                                            f"{source_db} (Application_name: {app_name}, Application_ID: {app_id})" for
                                            source_db, app_name, app_id in
                                            app_id_mismatch)
                                        return {
                                            "status": False,
                                            "message": message
                                        }
                                break
                        if not schema_found:
                            updated_row = row.copy()  # Create a copy of the current row
                            # Update the 'SOURCE_DB_SCHEMA' value with schema_name
                            updated_row['SOURCE_DB_SCHEMA'] = schema_name
                            unique_keys = '-'.join(
                                [str(updated_row['SOURCE_DB_HOST']), str(updated_row['SOURCE_DB_NAME']), str(schema_name)])
                            excel_dataset_records = updated_row.to_dict()
                            error_rows = []
                            applid_mismatch = []

                            temp_data_map = dict(updated_row)
                            # Checking for Null or undefined values in a schema record
                            validate_null = excel_schema_validation(temp_data_map, not_mandatory_fields)
                            if validate_null.get('status'):
                                if validate_application_dtls(temp_data_map):
                                    result = insert_schema_details(user_id, temp_data_map)
                                    if result:
                                        logger.debug('multiple_schema_details - Result')

                                    else:
                                        return {"status": False}
                                else:
                                    applid_mismatch.append(temp_data_map)
                            else:
                                error_rows.append(validate_null.get('empty_value_details'))

                else:
                    failed_attempts.append(source_db_sid_or_sname.upper())

        if license_type == 'dmap enterprise':
            app_load = load_base_app_details(excel_dataset)
            if app_load["status"] == "failed":
                return {"status": False, "message": app_load["message"]}
            db_load = load_base_db_details(excel_dataset)
            if db_load["status"] == "failed":
                return {"status": False, "message": db_load["message"]}
            load_base_tco_details()

        if failed_attempts:
            return {
                "status": False,
                "message": "Schemas loaded partially due to invalid credentials."
                           "Please check the connection details for below databases and reupload the excel " + ', '.join(failed_attempts)
            }

        db_obj.cursor.execute(General.clear_schema_merge)
        db_obj.commit_changes()
        db_obj.cursor.execute(General.clear_schema)
        db_obj.commit_changes()

        if source_db_type.lower() == 'oracle':
            excel_dataset['Unique_Keys'] = excel_dataset['SOURCE_DB_HOST'].map(str) + '-' + excel_dataset[
                'SOURCE_DB_NAME'].map(str) + '-' + excel_dataset['SOURCE_DB_SCHEMA'].map(str)
        else:
            excel_dataset['Unique_Keys'] = excel_dataset['SOURCE_DSN'].map(str) + '-' + excel_dataset[
                'SOURCE_DB_NAME'].map(str) + '-' + excel_dataset['SOURCE_DB_SCHEMA'].map(str)
        unique_keys, duplicate_keys = is_unique(excel_dataset['Unique_Keys'])
        excel_dataset.drop('Unique_Keys', inplace=True, axis=1)
        if unique_keys:

            excel_dataset_records = excel_dataset.to_dict('records')

            # Checking Duplicates within excel records
            res_list = []
            for i in range(len(excel_dataset_records)):
                if excel_dataset_records[i] not in excel_dataset_records[i + 1:]:
                    res_list.append(excel_dataset_records[i])

            # Throwing an exception if there is any duplicates found in excel
            if len(excel_dataset_records) != len(res_list):
                return {"status": False,
                        "message": "Duplicate schema entries found in excel. Please remove duplicate schemas and try again."}

            # Getting schema records count from database without worker_sync_status as 'Delete'
            db_obj.cursor.execute(Analytics.get_total_schemas)
            count = db_obj.cursor.fetchall()

            delete_schema_count = 0
            error_rows = []
            applid_mismatch = []

            check_total_assessment_count = False
            if License.license_required and (license_type == 'dmap pro' or license_type == 'dmap enterprise'):
                check_total_assessment_count = True
            # If zero entries found inserting records directly with worker_sync_status as 'Add'
            if int(count[0][0]) == 0:
                # Commenting logic to check schema upload limit
                '''
                if check_total_assessment_count:
                    # Checking whether total number of rows in excel is less than allowed schema count
                    if len(excel_dataset_records) <= int(assessment_count) - int(assessment_count_used):
                        logger.debug('multiple_schema_details - length, checkTotalAssessmentCount ')

                    else:
                        return {"status": False,
                                "message": "Uploaded schemas count is higher than the allowed schemas.Please remove some of the entries and try again."}
                '''
                # Inserting schema records into database
                app_name_mismatch = []
                for index, row in excel_dataset.iterrows():
                    temp_data_map = dict(row)
                    # Checking for Null or undefined values in a schema record
                    validate_null = excel_schema_validation(temp_data_map, not_mandatory_fields)
                    source_db_name = temp_data_map['SOURCE_DB_NAME']
                    db_obj.cursor.execute(Analytics.get_app_details, {'?1': source_db_name.upper()})
                    get_app_details = db_obj.cursor.fetchall()
                    if get_app_details:
                        application_name = get_app_details[0][0]
                        application_id = get_app_details[0][1]
                        if temp_data_map['APPLICATION_NAME'] == application_name and temp_data_map['APPLICATION_ID'] == application_id:
                            if validate_null.get('status'):
                                if validate_application_dtls(temp_data_map):
                                    result = insert_schema_details(user_id, temp_data_map)
                                    db_obj.commit_changes()
                                    if result:
                                        logger.debug('multiple_schema_details - length, checkTotalAssessmentCount ')

                                    else:
                                        return {"status": False}
                                else:
                                    applid_mismatch.append(temp_data_map)
                            else:
                                error_rows.append(validate_null.get('empty_value_details'))
                        else:
                            app_name_mismatch.append((source_db_name, application_name, application_id))
                    else:
                        result = insert_schema_details(user_id, temp_data_map)
                        db_obj.commit_changes()
                        if result:
                            logger.debug('multiple_schema_details - length, checkTotalAssessmentCount ')

                        else:
                            return {"status": False}
                # Update License parameters
                if License.license_required and len(excel_dataset):
                    license_update = CommonUtils.update_schema_assessment_limit(len(excel_dataset))
                if license_type == 'dmap enterprise':
                    app_load = load_base_app_details(excel_dataset)
                    if app_load["status"] == "failed":
                        return {"status": False, "message": app_load["message"]}
                    db_load = load_base_db_details(excel_dataset)
                    if db_load["status"] == "failed":
                        return {"status": False, "message": db_load["message"]}
                    load_base_tco_details()

                if app_name_mismatch:
                    message = "Following Databases must be mapped with the Existing Application_name & Application_id: \n" + '\n, '.join(
                        f"{source_db} (Application_name: {app_name}, Application_ID: {app_id})" for
                        source_db, app_name, app_id in
                        app_name_mismatch)
                    return {
                        "status": False,
                        "message": message
                    }

                if len(error_rows) == 0 and len(applid_mismatch) == 0:
                    if license_type == 'dmap enterprise':
                        app_load = load_base_app_details(excel_dataset)
                        if app_load["status"] == "failed":
                            return {"status": False, "message": app_load["message"]}
                        db_load = load_base_db_details(excel_dataset)
                        if db_load["status"] == "failed":
                            return {"status": False, "message": db_load["message"]}
                        load_base_tco_details()
                    threading.Thread(target=validate_schemas).start()
                    return {"status": True}
                elif len(error_rows) > 0 and len(applid_mismatch) == 0:
                    return {"status": False,
                            "message": "Null or undefined values found for some of the records .Please fill all the fields"}

                if len(error_rows) == 0 and len(applid_mismatch) > 0:
                    return {"status": False,
                            "message": "One application id should be mapped with one application name. Vice versa."}
                else:
                    return {"status": False,
                            "message": "Null or undefined values found for some of the records .Please fill all the fields"}
            else:

                existing_schemas = get_analytics_schema_details(True)
                add_or_update_schemas = []
                delete_schemas = []

                # Getting existing DB records
                if existing_schemas['status'] != "failed":
                    schema_dataset_records = existing_schemas['data_set']

                    # Checking for updated or additional records in Excel
                    for schema in excel_dataset_records:
                        if schema not in schema_dataset_records:
                            add_or_update_schemas.append(schema)
                    # Checking for deleted records in Database
                    for schema in schema_dataset_records:
                        if schema not in excel_dataset_records and schema['SOURCE_DB_SCHEMA'] != '':
                            if source_db_type.lower() == 'oracle':
                                db_obj.cursor.execute(Analytics.get_worker_sync_status,
                                                      {'?1': schema['SOURCE_DB_HOST'], '?2': schema['SOURCE_DB_NAME'],
                                                       '?3': schema['SOURCE_DB_SCHEMA']})
                            else:
                                db_obj.cursor.execute(Analytics.get_dsn_worker_sync_status,
                                                      {'?1': schema['SOURCE_DSN'], '?2': schema['SOURCE_DB_NAME'],
                                                       '?3': schema['SOURCE_DB_SCHEMA']})
                            rows = db_obj.cursor.fetchall()

                            if int(rows[0][0]) > 0:
                                delete_schema_count = delete_schema_count + 1
                            delete_schemas.append(schema)
                else:
                    return {"status": False}

                if len(add_or_update_schemas) > 0:
                    # Checking whether the record needs to add or update
                    new_entries_count = find_new_entries(add_or_update_schemas,source_db_type)
                else:
                    new_entries_count = 0
                # Checking whether new records count is less than the analytics schema count or not by considerin follow points:
                # Counting new entries alone from excel by leaving modified entries
                # Counting existing schema records from database
                # Removing count of deleted schemas from excel that are already existing in db by updating its worker_sync_status as 'Delete'
                if check_total_assessment_count:
                    # Checking whether total number of rows in excel is less than allowed schema count
                    #Commenting logic to check schema upload limit
                    '''
                    if (new_entries_count + int(count[0][0])) <= int(assessment_count) - int(assessment_count_used):
                        logger.debug('multiple_schema_details - length, checkTotalAssessmentCount ')

                    else:
                        return {"status": False,
                                "message": "DMAP license allows you to run assessment for " + str(
                                    assessment_count) + " schemas. Please remove additional entries from excel file and upload again."
                                                        "<br>If you wish to increase the schema assessment limit, then please contact your DMAP sales representative."}
                    '''
                not_updated_source_schemas = []
                not_updated_target_schemas = []
                if len(add_or_update_schemas) > 0:
                    application_name_mismatch = []
                    for schema in add_or_update_schemas:
                        if source_db_type.lower() == 'oracle':
                            db_obj.cursor.execute(Analytics.select_schema,
                                                  {'?1': schema['SOURCE_DB_HOST'], '?2': schema['SOURCE_DB_NAME'],
                                                   '?3': schema['SOURCE_DB_SCHEMA']})
                        else:
                            db_obj.cursor.execute(Analytics.select_dsn_schema,
                                                  {'?1': schema['SOURCE_DSN'],
                                                   '?2': schema['SOURCE_DB_NAME'],
                                                   '?3': schema['SOURCE_DB_SCHEMA']})
                        rows = db_obj.cursor.fetchall()

                        # Checking whether record is already present in database, if yes then updating the record with modified values
                        # or inserting the record as new entry
                        if len(rows) > 0 and (license_type == 'dmap pro' or license_type == 'dmap enterprise'):
                            # If there is chane in APPLICATION_NAME,BUSINESS_UNIT,MISCELLANEOUS_1,MISCELLANEOUS_2 not updating
                            # worker_sync_status to 'Update'
                            worker_sync_status = find_worker_sync_status(schema)
                            if worker_sync_status['status'] == 'success':
                                sync_status = worker_sync_status['sync_status']
                            else:
                                sync_status = 'Update'

                            db_obj.cursor.execute(General.encrypt_password_details,
                                                  {'?1': schema['SOURCE_DB_PASSWORD'], '?2': DbConfig.encryption_key})
                            enc_source_db_password = db_obj.cursor.fetchone()[0]
                            db_obj.cursor.execute(General.encrypt_password_details,
                                                  {'?1': schema['TARGET_DB_PASSWORD'], '?2': DbConfig.encryption_key})
                            enc_target_db_password = db_obj.cursor.fetchone()[0]
                            if source_db_type.lower() == 'oracle':
                                params = {
                                    '?1': sync_status, '?2': schema['APPLICATION_NAME'], '?3': schema['BUSINESS_UNIT'],
                                    '?6': schema['SOURCE_DB_TYPE'],
                                    '?7': schema['SOURCE_DB_PORT'],
                                    '?8': schema['SOURCE_DB_IS_SID'], '?9': schema['SOURCE_DB_SID_OR_SNAME'],
                                    '?10': schema['SOURCE_DB_USERNAME'],
                                    '?11': enc_source_db_password, '?12': schema['TARGET_DB_TYPE'],
                                    '?13': schema['TARGET_DB_HOST'],
                                    '?14': schema['TARGET_DB_DATABSE'], '?15': schema['TARGET_DB_PORT'],
                                    '?16': schema['TARGET_DB_USERNAME'],
                                    '?17': enc_target_db_password, '?18': schema['SOURCE_DB_HOST'],
                                    '?19': schema['SOURCE_DB_NAME'],
                                    '?20': schema['SOURCE_DB_SCHEMA'],
                                    '?21': datetime.datetime.now(),
                                    '?22': schema['APPLICATION_ID'],
                                }
                            else:
                                params = {
                                    '?1': sync_status, '?2': schema['APPLICATION_NAME'], '?3': schema['BUSINESS_UNIT'],
                                    '?6': schema['SOURCE_DB_TYPE'],
                                    '?7': schema['SOURCE_DSN'],
                                    '?10': schema['SOURCE_DB_USERNAME'],
                                    '?11': enc_source_db_password, '?12': schema['TARGET_DB_TYPE'],
                                    '?13': schema['TARGET_DB_HOST'],
                                    '?14': schema['TARGET_DB_DATABSE'], '?15': schema['TARGET_DB_PORT'],
                                    '?16': schema['TARGET_DB_USERNAME'],
                                    '?17': enc_target_db_password, '?18': schema['SOURCE_DSN'],
                                    '?19': schema['SOURCE_DB_NAME'],
                                    '?20': schema['SOURCE_DB_SCHEMA'],
                                    '?21': datetime.datetime.now(),
                                    '?22': schema['APPLICATION_ID'],
                                }
                            if validate_application_dtls(schema):
                                if sync_status == 'Update':
                                   result = is_update_allowed(schema)
                                   if result["status"] == "success":
                                       if result["is_source_changed"] is False and result["is_target_changed"] is False:
                                           if source_db_type.lower() == 'oracle':
                                               db_obj.cursor.execute(Analytics.update_schema_details, params)
                                           else:
                                               db_obj.cursor.execute(Analytics.update_dsn_schema_details,
                                                                     params)
                                           db_obj.commit_changes()
                                       else:
                                           if result["is_source_changed"] is True and result["is_target_changed"] is True:
                                               if (result["source_can_change"] and result["target_can_change"]) or (result["is_target_password_changed"] and result["target_password_can_change"]) or (result["is_source_password_changed"] and result["source_password_can_change"]):
                                                   if source_db_type.lower() == 'oracle':
                                                       db_obj.cursor.execute(Analytics.update_schema_details, params)
                                                   else:
                                                       db_obj.cursor.execute(Analytics.update_dsn_schema_details,
                                                                             params)
                                                   db_obj.commit_changes()
                                               # elif result["is_target_password_changed"] and result["target_password_can_change"]:
                                               #     db_obj.cursor.execute(Analytics.update_schema_details, params)
                                               #     db_obj.commit_changes()
                                               # elif result["is_source_password_changed"] and result[
                                               #     "source_password_can_change"]:
                                               #     db_obj.cursor.execute(Analytics.update_schema_details, params)
                                               #     db_obj.commit_changes()
                                               else:
                                                   not_updated_source_schemas.append(str(result["run_id"]))
                                           elif result["is_source_changed"] is False and result["is_target_changed"] is True:
                                               if (result["target_can_change"]) or (result["is_target_password_changed"] and result[
                                                   "target_password_can_change"]):
                                                   if source_db_type.lower() == 'oracle':
                                                       db_obj.cursor.execute(Analytics.update_schema_details, params)
                                                   else:
                                                       db_obj.cursor.execute(Analytics.update_dsn_schema_details,
                                                                             params)
                                                   db_obj.commit_changes()
                                               # elif result["is_target_password_changed"] and result[
                                               #     "target_password_can_change"]:
                                               #     db_obj.cursor.execute(Analytics.update_schema_details, params)
                                               #     db_obj.commit_changes()
                                               else:
                                                   not_updated_target_schemas.append(str(result["run_id"]))
                                           elif result["is_source_changed"] is True and result["is_target_changed"] is False:
                                               if (result["source_can_change"]) or (result["is_source_password_changed"] and result[
                                                   "source_password_can_change"]):
                                                   if source_db_type.lower() == 'oracle':
                                                       db_obj.cursor.execute(Analytics.update_schema_details, params)
                                                   else:
                                                       db_obj.cursor.execute(Analytics.update_dsn_schema_details,
                                                                             params)
                                                   db_obj.commit_changes()
                                               # elif result["is_source_password_changed"] and result[
                                               #     "source_password_can_change"]:
                                               #     db_obj.cursor.execute(Analytics.update_schema_details, params)
                                               #     db_obj.commit_changes()
                                               else:
                                                   not_updated_source_schemas.append(str(result["run_id"]))
                                else:
                                    if source_db_type.lower() == 'oracle':
                                        db_obj.cursor.execute(Analytics.update_schema_details, params)
                                    else:
                                        db_obj.cursor.execute(Analytics.update_dsn_schema_details,
                                                              params)
                                    db_obj.commit_changes()
                            else:
                                applid_mismatch.append(schema)
                        else:
                            validating_null = excel_schema_validation(schema, not_mandatory_fields)
                            if validating_null.get('status'):
                                if validate_application_dtls(schema):
                                    if schema['SOURCE_DB_SCHEMA'] != '':
                                        source_db_name = schema['SOURCE_DB_NAME']
                                        db_obj.cursor.execute(Analytics.get_app_details, {'?1': source_db_name.upper()})
                                        get_app_details = db_obj.cursor.fetchall()
                                        if get_app_details:
                                            application_name = get_app_details[0][0]
                                            application_id = get_app_details[0][1]
                                            if schema['APPLICATION_NAME'] == application_name and schema['APPLICATION_ID'] == application_id:
                                                result = insert_schema_details(user_id, schema)
                                                db_obj.commit_changes()
                                                if result:
                                                    logger.debug(
                                                        'multiple_schema_details - length, checkTotalAssessmentCount ')

                                                else:
                                                    return {"status": False}
                                            else:
                                                application_name_mismatch.append((source_db_name, application_name, application_id))
                                        else:
                                            result = insert_schema_details(user_id, schema)
                                            db_obj.commit_changes()
                                            if result:
                                                logger.debug('multiple_schema_details - Result ')
                                            else:
                                                return {"status": False}
                                else:
                                    applid_mismatch.append(schema)
                            else:
                                error_rows.append(validating_null.get("empty_value_details"))

                    if license_type == 'dmap enterprise':
                        app_load = load_base_app_details(excel_dataset)
                        if app_load["status"] == "failed":
                            return {"status": False, "message": app_load["message"]}
                        db_load = load_base_db_details(excel_dataset)
                        if db_load["status"] == "failed":
                            return {"status": False, "message": db_load["message"]}
                        load_base_tco_details()

                    if application_name_mismatch:
                        message = "Following Databases must be mapped with the Existing Application_name & Application_id: \n" + '\n, '.join(
                            f"{source_db} (Application_name: {app_name}, Application_ID: {app_id})" for source_db, app_name, app_id in
                            application_name_mismatch)
                        return {
                            "status": False,
                            "message": message
                        }

                    if len(error_rows) == 0 and len(applid_mismatch) == 0:
                        if license_type == 'dmap enterprise':
                            app_load = load_base_app_details(excel_dataset)
                            if app_load["status"] == "failed":
                                return {"status": False, "message": app_load["message"]}
                            db_load = load_base_db_details(excel_dataset)
                            if db_load["status"] == "failed":
                                return {"status": False, "message": db_load["message"]}
                            load_base_tco_details()
                        if len(not_updated_source_schemas) or len(not_updated_target_schemas):
                            source_runid = ', '.join(not_updated_source_schemas)
                            if len(not_updated_target_schemas):
                                target_runid = ', '.join(not_updated_target_schemas)
                                run_ids = source_runid+', '+target_runid
                            else:
                                run_ids = source_runid
                            return {"status": False,
                                    "message": "File uploaded successfully. Schema Details of below runIds are not updated at this moment.Please try again later: " + run_ids}
                        else:
                            threading.Thread(target=validate_schemas).start()
                            return {"status": True}
                    elif len(error_rows) > 0 and len(applid_mismatch) == 0:
                        return {"status": False,
                                "message": "Null or undefined values found for some of the records .Please fill all the fields"}

                    if len(error_rows) == 0 and len(applid_mismatch) > 0:
                        return {"status": False,
                                "message": "One application id should be mapped with one application name. Vice versa."}
                    else:
                        return {"status": False,
                                "message": "Null or undefined values found for some of the records .Please fill all the fields"}


            db_obj.cursor.execute(General.clear_schema_merge)
            db_obj.commit_changes()
            db_obj.cursor.execute(General.clear_schema)
            db_obj.commit_changes()

            if license_type == 'dmap enterprise':
                app_load = load_base_app_details(excel_dataset)
                if app_load["status"] == "failed":
                    return {"status": False,"message":app_load["message"]}
                db_load = load_base_db_details(excel_dataset)
                if db_load["status"] == "failed":
                    return {"status": False,"message":db_load["message"]}
                load_base_tco_details()
            threading.Thread(target=validate_schemas).start()
            return {"status": True}

        else:
            duplicates = []
            for d in duplicate_keys:
                duplicates.append('/'.join(d.split('-')))
            if source_db_type.lower() == 'oracle':
                return {"status": False,
                        "message": "Hostname, Database Name and Schema name combination shall be unique. Please resolve "
                                   "below duplicate entries and try again.<br>" + "<br>".join(duplicates)}
            else:
                return {"status": False,
                        "message": "DSN, Database Name and Schema name combination shall be unique. Please resolve "
                                   "below duplicate entries and try again."}


    except Exception as error:
        log_data["error"] = str(error)
        logger.error("Exception occurred while inserting schema details using file upload.", extra={"data": log_data})
        return {"status": False, "message": "Unable to upload the excel file. \nDetailed exception is: " + str(error)}

def is_update_allowed(schema):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    try:
        schema = dict((k.upper(), v) for k, v in schema.items())
        response = {}
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(General.get_run_id, {'?1': schema['SOURCE_DB_HOST'],'?2': schema['SOURCE_DB_NAME'],
                                                   '?3': schema['SOURCE_DB_SCHEMA']})
        result = db_obj.cursor.fetchall()
        run_id = result[0][0]

        source_db_columns = ['source_db_type','source_db_host','source_db_port','source_db_username',
                          'source_db_schema','source_db_sid_or_sname','source_db_is_sid','source_db_password']
        target_db_columns = ['target_db_type','target_db_host','target_db_port','target_db_username','target_db_databse']
        source_password_columns = ['source_db_password']
        target_password_columns = ['target_db_password']

        orc_db = DbUtils().get_source_db_details(run_id_=run_id)
        pg_db = DbUtils().get_target_db_details(run_id_=run_id)
        db_details = {}
        db_details['SOURCE_DB_TYPE'] = orc_db.db_type
        db_details['SOURCE_DB_HOST'] = orc_db.host
        db_details['SOURCE_DB_PORT'] = orc_db.port
        db_details['SOURCE_DB_USERNAME'] = orc_db.user
        db_details['SOURCE_DB_PASSWORD'] = orc_db.password
        db_details['SOURCE_DB_NAME'] = orc_db.dbName
        db_details['SOURCE_DB_SCHEMA'] = orc_db.schema
        db_details['SOURCE_DB_IS_SID'] = orc_db.is_sid
        db_details['SOURCE_DB_SID_OR_SNAME'] = orc_db.sid

        db_details['TARGET_DB_TYPE'] = pg_db.db_type
        db_details['TARGET_DB_HOST'] = pg_db.host
        db_details['TARGET_DB_PORT'] = pg_db.port
        db_details['TARGET_DB_USERNAME'] = pg_db.user
        db_details['TARGET_DB_PASSWORD'] = pg_db.password
        db_details['TARGET_DB_DATABSE'] = pg_db.database

        db_obj.cursor.execute(General.get_current_stage_and_status, {'?1': run_id})
        result = db_obj.cursor.fetchall()
        migration_stage = result[0][0]
        status = result[0][1]
        comp_keys = ['SOURCE_DB_TYPE','SOURCE_DB_HOST','SOURCE_DB_PORT','SOURCE_DB_USERNAME','SOURCE_DB_PASSWORD',
                     'SOURCE_DB_NAME','SOURCE_DB_SCHEMA','SOURCE_DB_IS_SID','SOURCE_DB_SID_OR_SNAME','TARGET_DB_TYPE',
                     'TARGET_DB_HOST','TARGET_DB_PORT','TARGET_DB_USERNAME','TARGET_DB_PASSWORD','TARGET_DB_DATABSE']

        source_changed_columns = []
        target_changed_columns = []
        source_password_changed_columns = []
        target_password_changed_columns = []
        for key in comp_keys:
            if schema.get(key) != db_details.get(key):
                if key.lower() in source_db_columns:
                    source_changed_columns.append(key)
                elif key.lower() in target_db_columns:
                    target_changed_columns.append(key)
                elif key.lower() in source_password_columns:
                    source_password_changed_columns.append(key)
                elif key.lower() in target_password_columns:
                    target_password_changed_columns.append(key)

        allow_source_details = False
        allow_target_details = False
        allow_source_password = True
        allow_target_password = True

        if migration_stage == 'Discovery' or migration_stage == 'Assessment':
            allow_target_details = True

        if migration_stage == 'Discovery' and status == 'Not Started':
            allow_source_details = True
        if migration_stage == 'Validation' and status == 'Error':
            allow_source_details = True
            allow_target_details = True

        if migration_stage in( 'Discovery','Assessment') and status =='In Progress':
            allow_source_password = False
        elif migration_stage in ('Schema Conversion','Data Migration') and  status =='In Progress':
            allow_source_password = False
            allow_target_password = False


        response["is_source_changed"] = False if len(source_changed_columns) == 0 and len(source_password_changed_columns) == 0 else True
        response["is_source_password_changed"] = False if len(source_password_changed_columns) == 0 else True
        response["is_target_changed"] = False if len(target_changed_columns) == 0 and len(
            target_password_changed_columns) == 0 else True
        response["is_target_password_changed"] = False if len(target_password_changed_columns) == 0 else True

        response["source_can_change"] = True if allow_source_details else False
        response["target_can_change"] = True if allow_target_details else False
        response["source_password_can_change"] = True if allow_source_password else False
        response["target_password_can_change"] = True if allow_target_password else False
        response["status"] = "success"
        response["run_id"] = run_id
        return response
    except Exception as error:
        log_data["error"] = str(error)
        logger.error("Exception occurred while checking whether schema is allowed for update.", extra={"data": log_data})
        return {"status": "failed", "message": "Exception occurred while checking whether schema is allowed for update: " + str(error)}

def find_new_entries(schemas,source_db_type):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    db_obj = Postgres.PostgresCls()
    db_obj.db_connect()
    try:
        update_schema_count = 0
        new_schema_count = 0

        for schema in schemas:
            if source_db_type.lower() == 'oracle':
                db_obj.cursor.execute(Analytics.select_schema,
                          {'?1': schema['SOURCE_DB_HOST'], '?2': schema['SOURCE_DB_NAME'],
                                           '?3': schema['SOURCE_DB_SCHEMA']})
            else:
                db_obj.cursor.execute(Analytics.select_dsn_schema,
                                      {'?1': schema['SOURCE_DSN'],
                                       '?2': schema['SOURCE_DB_NAME'],
                                       '?3': schema['SOURCE_DB_SCHEMA']})
            rows = db_obj.cursor.fetchall()
            if len(rows) > 0:
                update_schema_count = update_schema_count + 1
            else:
                new_schema_count = new_schema_count + 1

        return new_schema_count
    except Exception as error:
        log_data["error"] = str(error)
        logger.error(
            "Exception occurred while inserting schema details of " , extra={"data": log_data})
        return 0


def validate_application_dtls(data_map):
    db_obj = Postgres.PostgresCls()
    db_obj.db_connect()
    db_obj.cursor.execute(Analytics.get_appl_by_app_id, {'?1': data_map['APPLICATION_ID']})
    names = db_obj.cursor.fetchall()
    if names and len(names) == 1:
        if names[0][0] == data_map['APPLICATION_NAME']:
            return True
        else:
            return False
    elif names and len(names) > 1:
        return False
    else:
        db_obj.cursor.execute(Analytics.get_appl_by_app_name, {'?1': data_map['APPLICATION_NAME']})
        ids = db_obj.cursor.fetchall()
        if ids and len(ids) == 1:
            if ids[0][0] == data_map['APPLICATION_ID']:
                return True
            else:
                return False
        else:
            return True


def is_unique(s):
    duplicate_keys = []
    unique_keys = []
    a = s.to_numpy()
    if (len(set(a)) == len(a)):
        return True, duplicate_keys
    else:
        for item in a:
            if item in unique_keys:
                duplicate_keys.append(item)
            else:
                unique_keys.append(item)
        return False, duplicate_keys


def validate_schemas():
    logger = Config.ConfigCls().get_logger('Validate Schema')
    log_data = {}
    try:
        db_obj_ = Postgres.PostgresCls()
        db_obj_.db_connect()
        db_obj_.cursor.execute(General.get_all_schemas)
        schema_details = db_obj_.cursor.fetchall()
        schema_details = CommonUtils.to_decrypt_source_target_db_passwords(schema_details)
        if schema_details:
            for row in schema_details:
                source_db_run_id = row[8]
                db_obj_.cursor.execute(General.update_status, {'?1': source_db_run_id})
                db_obj_.commit_changes()

                source_db_host = row[0]
                source_db_port = row[1]
                source_db_sid = row[2]
                source_db_user_name = row[3]
                source_db_password = row[4]
                source_db_schema_name = row[5]
                source_db_name = row[6]
                source_db_is_sid = row[7]
                source_db_type = row[14]
                source_dsn = row[15]

                if source_db_type.lower() == 'oracle':
                    con_result = OracleDatabase.OracleDatabaseCls().test_oracle_connection(
                        user_=source_db_user_name, pass_=source_db_password, host_=source_db_host, port_=source_db_port,
                        sid_=source_db_sid, schema_name=source_db_schema_name, is_sid=source_db_is_sid, db_name=source_db_name)
                elif source_db_type.lower() == 'mssql':
 
                    db_obj_.cursor.execute(General.get_driver_for_mssql, {'?1': source_db_run_id})
                    driver = db_obj_.cursor.fetchone()[0]
                    db_oracle = MSSQLDatabase.MSSQLDatabaseCls()
                    con_result = db_oracle.test_mssql_connection(user_=source_db_user_name, pass_=source_db_password, host_=source_db_host, port_=source_db_port,
                             db_name=source_db_name, driver=driver,schema_name= source_db_schema_name)
                else:
                    con_result = OracleDatabase.OracleDatabaseCls().test_oracle_atp_connection(
                        user_=source_db_user_name, pass_=source_db_password, dsn_=source_dsn,schema_name=source_db_schema_name)
                target_db_host = '' if str(row[9]) == 'NaN' else row[9]
                target_db_name = '' if str(row[10]) == 'NaN' else row[10]
                target_db_port = '' if str(row[11]) == 'NaN' else row[11]
                target_db_user_name = '' if str(row[12]) == 'NaN' else row[12]
                target_db_password = '' if str(row[13]) == 'NaN' else row[13]

                if target_db_host and target_db_name and target_db_port and target_db_user_name and target_db_password:
                    target_db_details = pgConnect.PgConnectCls().test_pg_connection(user_=target_db_user_name,
                                                                             pass_=target_db_password,
                                                                             host_=target_db_host, port_=target_db_port,
                                                                             database_=target_db_name)

                else:
                    target_db_details = "SUCCESS"
                if con_result == "SUCCESS" and target_db_details == "SUCCESS":
                    db_obj_.cursor.execute(General.update_success_status, {'?1': source_db_run_id})
                    db_obj_.commit_changes()
                else:
                    if con_result != "SUCCESS":
                        db_obj_.cursor.execute(General.update_failed_status, {'?1': source_db_run_id, '?2': con_result})
                        db_obj_.commit_changes()
                    if target_db_details != "SUCCESS":
                        db_obj_.cursor.execute(General.update_failed_status,
                                               {'?1': source_db_run_id, '?2': target_db_details})
                        db_obj_.commit_changes()

    except Exception as error:
        log_data["error"] = str(error)
        logger.error(
            "Exception occurred while Validating the Schema's", extra={"data": log_data})

def validate_schema_worker(node_name):
    logger = Config.ConfigCls().get_logger('Validate Schema For Worker')
    log_data = {}
    try:
        db_obj_ = Postgres.PostgresCls()
        db_obj_.db_connect()
        db_obj_.cursor.execute(General.get_schemas_to_validate, {'?1': node_name})
        schema_details = db_obj_.cursor.fetchall()
        schema_details = CommonUtils.to_decrypt_source_target_db_passwords(schema_details)
        if schema_details:
            for row in schema_details:
                source_db_run_id = row[8]
                db_obj_.cursor.execute(General.update_status, {'?1': source_db_run_id})
                db_obj_.commit_changes()
                source_db_host = row[0]
                source_db_port = row[1]
                source_db_sid = row[2]
                source_db_user_name = row[3]
                source_db_password = row[4]
                source_db_schema_name = row[5]
                source_db_name = row[6]
                source_db_is_sid = row[7]
                source_db_type = row[14]
                source_dsn = row[15]
                if source_db_type.lower() == 'oracle':
                    con_result = OracleDatabase.OracleDatabaseCls().test_oracle_connection(
                        user_=source_db_user_name, pass_=source_db_password, host_=source_db_host, port_=source_db_port,
                        sid_=source_db_sid, schema_name=source_db_schema_name, is_sid=source_db_is_sid, db_name=source_db_name)
                elif source_db_type.lower() == 'mssql':
                    db_obj_.cursor.execute(General.get_driver_for_mssql, {'?1': source_db_run_id})
                    driver = db_obj_.cursor.fetchone()[0]
                    db_oracle = MSSQLDatabase.MSSQLDatabaseCls()
                    con_result = db_oracle.test_mssql_connection(user_=source_db_user_name, pass_=source_db_password, host_=source_db_host, port_=source_db_port,
                             db_name=source_db_name, driver=driver,schema_name= source_db_schema_name)
                else:
                    con_result = OracleDatabase.OracleDatabaseCls().test_oracle_atp_connection(
                        user_=source_db_user_name, pass_=source_db_password, dsn_=source_dsn,schema_name=source_db_schema_name)

                target_db_host = '' if str(row[9]) == 'NaN' else row[9]
                target_db_name = '' if str(row[10]) == 'NaN' else row[10]
                target_db_port = '' if str(row[11]) == 'NaN' else row[11]
                target_db_user_name = '' if str(row[12]) == 'NaN' else row[12]
                target_db_password = '' if str(row[13]) == 'NaN' else row[13]
                if target_db_host and target_db_name and target_db_port and target_db_user_name and target_db_password:
                    target_db_details = pgConnect.PgConnectCls().test_pg_connection(user_=target_db_user_name,
                                                                             pass_=target_db_password,
                                                                             host_=target_db_host, port_=target_db_port,
                                                                             database_=target_db_name)
                else:
                    target_db_details =  "SUCCESS"
                if con_result == "SUCCESS" and target_db_details == "SUCCESS":
                    db_obj_.cursor.execute(General.update_success_status, {'?1': source_db_run_id})
                    db_obj_.commit_changes()
                else:
                    if con_result != "SUCCESS":
                        db_obj_.cursor.execute(General.update_failed_status_validate, {'?1': source_db_run_id, '?2': con_result})
                        db_obj_.commit_changes()
                    if target_db_details != "SUCCESS":
                        db_obj_.cursor.execute(General.update_failed_status_validate,
                                               {'?1': source_db_run_id, '?2': target_db_details})
                        db_obj_.commit_changes()
    except Exception as error:
        log_data["error"] = str(error)
        logger.error(
            "Exception occurred while Validating the Schema's For Worker", extra={"data": log_data})

def insert_schema_details(user_id,temp_data_map):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    data_map = dict()
    db_obj = Postgres.PostgresCls()
    db_obj.db_connect()
    for v in temp_data_map:
        data_map[v.lower()] = temp_data_map[v]
    sleep(1)
    db_obj.cursor.execute(General.get_user_name, {'?1': user_id})
    user_name = db_obj.cursor.fetchall()
    data_map['last_updated'] = datetime.datetime.now()
    data_map['worker_sync_status'] = 'Add'
    data_map['run_id'] = int(datetime.datetime.now().strftime("%Y%m%d%H%M%S"))
    data_map['user_id'] = user_id
    data_map['migration_stage'] = 'Validation'
    data_map['status'] = 'In Queue'
    data_map['created_date'] = datetime.datetime.now()
    data_map['last_updated_date'] = datetime.datetime.now()
    data_map['created_by'] = str(user_name[0][0])
    data_map['target_environment'] = 'Azure'
    data_map['tools_used'] = 'ORA2PG'
    db_obj.cursor.execute(General.encrypt_password_details,
                          {'?1': data_map['source_db_password'], '?2': DbConfig.encryption_key})
    enc_source_db_password = db_obj.cursor.fetchone()[0]
    db_obj.cursor.execute(General.encrypt_password_details,
                          {'?1': data_map['target_db_password'], '?2': DbConfig.encryption_key})
    enc_target_db_password = db_obj.cursor.fetchone()[0]
    try:
        if Config.ConfigCls().get_token('VAULT', 'secret_storage_type').lower() == 'hashi_vault':
            logger.debug("Storing source, target db username, password in vault.", extra={"data": {}})
            # INSERTING SOURCE, TARGET DB USERNAME AND PASSWORD IN HASHI VAULT
            secret_dict = {data_map['run_id']: {'source_db_username': data_map.get('source_db_username'),
                                                'source_db_password': enc_source_db_password,
                                                'target_db_username': data_map.get('target_db_username'),
                                                'target_db_password': enc_target_db_password}}
            HashicorpVault.VaultServiceCls().insert_secret_to_vault(secret_dict)
            data_map['source_db_username'] = ''
            data_map['source_db_password'] = ''
            data_map['target_db_username'] = ''
            data_map['target_db_password'] = ''
        my_query = db_obj.generate_table_insert(table_name='db_details_main',
                                                mapped_data=data_map,
                                                limit_keys_=['run_id','user_id', 'source_db_type',
                                                             'source_db_schema', 'source_db_name',
                                                             'source_db_host', 'source_db_port',
                                                             'source_db_is_sid', 'source_db_sid_or_sname',
                                                             'source_db_password', 'source_db_username','source_dsn',
                                                             'target_db_type', 'target_db_databse', 'target_db_host',
                                                             'target_db_port', 'target_db_username',
                                                             'target_db_password' ,'migration_stage','status','created_date',
                                                             'last_updated_date','created_by','target_environment','tools_used',
                                                             'application_name','business_unit',
                                                             'application_id','worker_sync_status'
                                                             ])
        db_obj.cursor.execute(my_query)
        db_obj.commit_changes()
        # update the password with encrypted password
        try:
            # update the password with encrypted password
            db_obj.cursor.execute(Service.update_source_target_password, {'?1': enc_source_db_password,
                                                                          '?2': enc_target_db_password,
                                                                          '?3': data_map['run_id']})
            db_obj.commit_changes()
            logger.info("Source and Target password are updated with encrypted password.",
                        extra={"data": data_map['run_id']})
        except Exception as e:
            db_obj.db_connect()
            db_obj.cursor.execute(Service.delete_row_from_db_details_main,
                                  {'?1': data_map['run_id']})
            db_obj.commit_changes()
            raise Exception(f"Error occurred while updating the source and target password : {str(e)}")

        # ADD THE SCHEMA STATUS ENTRY FOR THE RUN ID
        create_schema_status(data_map['run_id'])

        # ADD THE MERGE DETAILS ENTRY HERE AS WELL FOR THE RUN ID
        logger.debug("Adding default merge priorities..", extra={"data": log_data})
        temp_priorities = dict()
        temp_priorities[data_map['run_id']] = dict()
        AssessmentRecordCreation.AssessmentRecordCreation().add_merge_priorities(priorities_=temp_priorities)
        db_obj.db_disconnect()
        return True
    except Exception as error:
        log_data["error"] = str(error)
        logger.error(
            "Exception occurred while inserting schema details of " , extra={"data": log_data})
        return False


def excel_schema_validation(temp_data_map,not_mandatory_fields):
    """if temp_data_map['SOURCE_DB_TYPE'] != '' and temp_data_map['SOURCE_DB_HOST'] != '' and temp_data_map['SOURCE_DB_NAME'] != '' and \
                temp_data_map['SOURCE_DB_SCHEMA'] != '' and temp_data_map['SOURCE_DB_PORT'] != '' and temp_data_map['SOURCE_DB_SID_OR_SNAME'] != '' and \
                temp_data_map['SOURCE_DB_IS_SID'] != '' and temp_data_map['SOURCE_DB_USERNAME'] != '' and temp_data_map['SOURCE_DB_PASSWORD'] != '' and \
                temp_data_map['TARGET_DB_TYPE'] != '' and temp_data_map['SOURCE_DB_TYPE'] != '' and temp_data_map['SOURCE_DB_HOST'] != '' \
                and temp_data_map['SOURCE_DB_NAME'] != '' and \
                str(temp_data_map['SOURCE_DB_SCHEMA']).isspace() is False and str(temp_data_map['SOURCE_DB_PORT']).isspace() is False and str(
                temp_data_map['SOURCE_DB_SID_OR_SNAME']).isspace() is False and \
                    str(temp_data_map['SOURCE_DB_IS_SID']).isspace() is False and str(temp_data_map['SOURCE_DB_USERNAME']).isspace() is False and str(
                temp_data_map['SOURCE_DB_PASSWORD']).isspace() is False and \
                    str(temp_data_map['TARGET_DB_TYPE']).isspace() is False:"""
    temp = []
    temp.append(temp_data_map)
    dataset = pd.DataFrame.from_dict(temp)
    nan_empty_keys = dataset.columns[dataset.isnull().any()].tolist()
    empty_values = dataset.columns[dataset.eq('').any()].tolist()
    empty_keys = nan_empty_keys + empty_values
    validate_empty_fields = [i for i in empty_keys if i in empty_keys and i not in not_mandatory_fields]
    empty_values = []
    for key, value in temp_data_map.items():
        if (key not in ['MISCELLANEOUS_1', 'MISCELLANEOUS_2']) and str(temp_data_map[key]) == '':
            # if str(temp_data_map[key]) == '':
            empty_values.append(key)
    if len(validate_empty_fields) == 0:
        return {"status": True}
    else:
        unique = str(temp_data_map['SOURCE_DB_HOST'])+'/'+str(temp_data_map['SOURCE_DB_NAME'])+'/'+str(temp_data_map['SOURCE_DB_SCHEMA'])
        return {"status": False, "empty_value_details": {"unique": unique, "empty_values": empty_values}}


def get_analytics_assessment_limit():
    license_details_str = get_license_details()
    license_details_json = json.loads(license_details_str)
    current = license_details_json['current']
    feature_details = current[0]['featuresDetail']
    assessment_count = 0
    assessment_count_used = 0
    database_count = 0
    database_count_used = 0
    database_size = 0
    database_size_used = 0
    application_count = 0
    application_count_used = 0
    app_loc_conversion = 0
    app_loc_conversion_used = 0
    app_assessment_limit = 0
    app_assessment_used = 0
    for feature in feature_details:
        if "Analytics schema assessment limit" in feature['feature'] and  feature['feature'] == "Analytics schema assessment limit":
            assessment_count = feature['allowed']
            assessment_count_used = feature['used']
        if feature['feature'] == "Databases limit":
            database_count = feature['allowed']
            database_count_used = feature['used']
        if feature['feature'] == "Database size limit mb":
            database_size = feature['allowed']
            database_size_used = feature['used']
        if feature['feature'] == "Applications limit":
            application_count = feature['allowed']
            application_count_used = feature['used']
        if feature['feature']== "App loc conversion limit":
            app_loc_conversion = feature['allowed']
            app_loc_conversion_used = feature['used']
        if feature['feature']== "Applications assessment limit":
            app_assessment_limit = feature['allowed']
            app_assessment_used = feature['used']
    return {"assessment_count":assessment_count,"assessment_count_used":assessment_count_used,
            'database_count':database_count,'database_count_used':database_count_used,
            'database_size':database_size,'database_size_used':database_size_used,
            'application_count':application_count,'application_count_used':application_count_used,
            'app_loc_conversion':app_loc_conversion,'app_loc_conversion_used':app_loc_conversion_used,
            'app_assessment_limit':app_assessment_limit,'app_assessment_used':app_assessment_used}

def get_analytics_assessment_limit_for_offline_license():
    db_obj_ = Postgres.PostgresCls()
    db_obj_.db_connect(is_worker=True)
    conn = db_obj_.conn
    cursor = conn.cursor()
    try:
        db_obj_.cursor.execute(General.get_decrypted_license_details,
                               {'?1': DbConfig.encryption_key, '?2': Constant.Active})
        rows = db_obj_.cursor.fetchall()

        db_obj_.db_disconnect()
        app_loc_conversion = int(decryptLicense.getofflinevalues(rows[0][0],5))
        app_assessment_limit = int(decryptLicense.getofflinevalues(rows[0][0], 6))
        application_count = int(decryptLicense.getofflinevalues(rows[0][0], 7))
        assessment_count = int(decryptLicense.getofflinevalues(rows[0][0],8))
        database_size = int(decryptLicense.getofflinevalues(rows[0][0], 9))
        database_count = int(decryptLicense.getofflinevalues(rows[0][0], 10))


        return {"assessment_count": assessment_count, "assessment_count_used": 0,
         'database_count': database_count, 'database_count_used': 0,
         'database_size': database_size, 'database_size_used': 0,
         'application_count': application_count, 'application_count_used': 0,
         'app_loc_conversion': app_loc_conversion, 'app_loc_conversion_used': 0,
         'app_assessment_limit': app_assessment_limit, 'app_assessment_used': 0}
    except Exception as error:
        conn.commit()
        cursor.close()
        db_obj_.db_disconnect()
        return 0

def get_analytics_schema_details(delete_flag):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    try:
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        schema_params = {'?key': DbConfig.encryption_key}
        if delete_flag:
            data_set = pd.read_sql(sql=Analytics.get_schema_details_without_delete_status, params=schema_params, con=db_obj.conn)
        else:
            data_set = pd.read_sql(sql=Analytics.get_schema_details, params=schema_params, con=db_obj.conn)
        data_set.columns = map(str.upper, data_set.columns)
        schema_dataset_records = data_set.to_dict('records')
        return {"status": "success", "data_set": schema_dataset_records}
    except Exception as error:
        log_data["error"] = str(error)
        logger.error("Exception occurred while fetching schema details.", extra={"data": log_data})
        return {"status": "failed"}

def find_worker_sync_status(schema):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    try:
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        schema_params = {
            '?1': schema['SOURCE_DB_HOST'],
            '?2': schema['SOURCE_DB_NAME'],
            '?3': schema['SOURCE_DB_SCHEMA'],
            '?key': DbConfig.encryption_key
        }

        db_obj.cursor.execute(Analytics.get_worker_sync_statuss,schema_params)
        rows = db_obj.cursor.fetchall()
        if len(rows) > 1:
            for row in rows:
                if row[0] != 'Delete':
                    worker_sync_status = row[0]
        else:
            worker_sync_status = rows[0][0]
        data_set = pd.read_sql(sql=Analytics.get_non_updated_details, params=schema_params, con=db_obj.conn)
        data_set.columns = map(str.upper, data_set.columns)
        schema_dataset_records = data_set.to_dict('records')
        common_pairs = dict()
        not_common_pairs = dict()
        fields_to_check = ['SOURCE_DB_TYPE','SOURCE_DB_PORT','SOURCE_DB_IS_SID','SOURCE_DB_SID_OR_SNAME','SOURCE_DB_USERNAME','SOURCE_DB_PASSWORD'
                           'TARGET_DB_TYPE','TARGET_DB_HOST','TARGET_DB_DATABSE','TARGET_DB_PORT','TARGET_DB_USERNAME','TARGET_DB_PASSWORD']
        if len(schema_dataset_records) > 0:
            for key in schema:
                if (key in schema_dataset_records[0] and schema[key] == schema_dataset_records[0][key]):
                    common_pairs[key] = schema[key]
                else:
                    not_common_pairs[key] = schema[key]
        else:
            return {"status": "success", "sync_status": 'Add'}
        if len(not_common_pairs) > 0 and any(name in not_common_pairs for name in fields_to_check):
            # if any(name in not_common_pairs for name in fields_to_check):
            worker_sync_status = 'Update'

        db_obj.db_disconnect()
        return {"status":"success","sync_status":worker_sync_status}
    except Exception as error:
        db_obj.db_disconnect()
        log_data["error"] = str(error)
        logger.error("Exception occurred while fetching schema details.", extra={"data": log_data})
        return {"status": "failed"}

def find_worker_sync_status_validation(schema):
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    try:
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        schema_params = {
            '?1': schema['SOURCE_DB_HOST'],
            '?2': schema['SOURCE_DB_NAME'],
            '?3': schema['SOURCE_DB_SCHEMA'],
            '?key': DbConfig.encryption_key
        }

        db_obj.cursor.execute(Analytics.get_worker_sync_statuss,schema_params)
        rows = db_obj.cursor.fetchall()
        if len(rows) > 1:
            for row in rows:
                if row[0] != 'Delete':
                    worker_sync_status = row[0]
        else:
            worker_sync_status = rows[0][0]
        data_set = pd.read_sql(sql=Analytics.get_non_updated_details, params=schema_params, con=db_obj.conn)
        data_set.columns = map(str.upper, data_set.columns)
        schema_dataset_records = data_set.to_dict('records')
        common_pairs = dict()
        not_common_pairs = dict()
        fields_to_check = ['SOURCE_DB_TYPE','SOURCE_DB_PORT','SOURCE_DB_IS_SID','SOURCE_DB_SID_OR_SNAME','SOURCE_DB_USERNAME','SOURCE_DB_PASSWORD'
                           'TARGET_DB_TYPE','TARGET_DB_HOST','TARGET_DB_DATABSE','TARGET_DB_PORT','TARGET_DB_USERNAME','TARGET_DB_PASSWORD']
        if len(schema_dataset_records) > 0:
            for key in schema:
                if (key in schema_dataset_records[0] and schema[key] == schema_dataset_records[0][key]):
                    common_pairs[key] = schema[key]
                else:
                    not_common_pairs[key] = schema[key]
        else:
            return {"status": "success", "sync_status": 'Add'}
        if len(not_common_pairs) > 0 and any(name in not_common_pairs for name in fields_to_check):
            # if any(name in not_common_pairs for name in fields_to_check):
            worker_sync_status = 'Update'

        db_obj.db_disconnect()
        return {"status":"success","sync_status":worker_sync_status}
    except Exception as error:
        db_obj.db_disconnect()
        log_data["error"] = str(error)
        logger.error("Exception occurred while fetching schema details.", extra={"data": log_data})
        return {"status": "failed"}

def load_base_app_details(data,analytics_assessment_limit= None):
    schema_data = data.to_dict('records')
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    db_obj = Postgres.PostgresCls()
    db_obj.db_connect()
    db_obj_ = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
    db_obj_.db_connect()
    try:
        dmap_apps = []
        analytics_apps = []
        analytics_app_id = []
        db_obj.cursor.execute(Analytics.get_dmap_unique_apps)
        dmap_rows = db_obj.cursor.fetchall()
        if len(dmap_rows):
            for row in dmap_rows:
                dmap_apps.append({"appId":row[0],"appName":row[1],"bunit":row[2]})
        db_obj_.cursor.execute(Analytics.get_analytics_unique_apps)
        analytics_rows = db_obj_.cursor.fetchall()
        if len(analytics_rows):
            for row in analytics_rows:
                analytics_apps.append({"appId":row[0],"appName":row[1],"bunit":row[2]})
                analytics_app_id.append(row[0])
        newly_added_apps = [item for item in dmap_apps if item not in analytics_apps]
        deleted_apps = [item for item in analytics_apps if item not in dmap_apps]
        today = date.today()
        if len(newly_added_apps):
            # Commenting logic to check application upload limit
            '''
            if License.license_required:
                application_count = analytics_assessment_limit["application_count"]
                application_count_used = analytics_assessment_limit["application_count_used"]
                if application_count > 0 and application_count - application_count_used < len(newly_added_apps):
                    return {"status": "failed","message":"You have reached the provided application limit. To upgrade, please contact us at dmap@newtglobalcorp.com."}
            '''
            for app in newly_added_apps:
                if app['appId'] in analytics_app_id:
                    db_obj_.cursor.execute(Analytics.update_app_bunit,
                                           {'?1': app["appId"],
                                            '?2': app['bunit']})
                    db_obj_.commit_changes()
                else:
                    application_spoc_name = ''
                    application_spoc_email = ''
                    for rec in schema_data:
                        if rec["APPLICATION_ID"] == app['appId']:
                            application_spoc_name = rec["APPLICATION_SPOC_NAME"]
                            application_spoc_email = rec["APPLICATION_SPOC_EMAIL"]
                    data_map = {'bu_name':app['bunit'],'application_id':app['appId'],
                                'application_name':app['appName'],'application_questionnaire_status':'Not Started',
                                'last_updated_date':str(datetime.datetime.now()),
                                'application_spoc_name':application_spoc_name, 'application_spoc_email':application_spoc_email,
                                'application_email_reminder_date': datetime.datetime.strptime(str(today), '%Y-%m-%d')
                                }
                    my_query = db_obj_.generate_table_insert(table_name='db_application_status',
                                                            mapped_data=data_map,
                                                            limit_keys_=['bu_name','application_id',
                                                                         'application_name',
                                                                         'application_questionnaire_status',
                                                                         'last_updated_date',
                                                                         'application_spoc_name','application_spoc_email',
                                                                         'application_email_reminder_date'
                                                                         ])
                    db_obj_.cursor.execute(my_query)
                    db_obj_.commit_changes()
            # Commenting logic to update application limit
            '''
            if License.license_required and License.online:
                license_update = CommonUtils.update_applications_limit(len(newly_added_apps))
                if license_update["status"] == "failed":
                    return {"status": "failed",
                            "message": "You have reached the provided application limit. To upgrade, please contact us at dmap@newtglobalcorp.com."}
            '''
        if len(deleted_apps):
            for app in deleted_apps:
                db_obj_.cursor.execute(Analytics.delete_app, {'?1': app["appId"]})
                db_obj_.commit_changes()

                db_obj_.cursor.execute(Analytics.delete_app_details, {'?1': app["appId"]})
                db_obj_.commit_changes()
            # Commenting logic to update application limit
            '''
            if License.license_required:
                license_update = CommonUtils.update_applications_limit(len(deleted_apps),delete_count=True)
            '''
        update_app_name_email_details(schema_data)

        db_obj.db_disconnect()
        db_obj_.db_disconnect()
        return {"status": "success"}
    except Exception as error:
        db_obj.db_disconnect()
        db_obj_.db_disconnect()
        log_data["error"] = str(error)
        logger.error("Exception occurred while loading base app details.", extra={"data": log_data})
        return {"status": "failed"}

def load_base_db_details(data,analytics_assessment_limit=None):
    schema_data = data.to_dict('records')
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    db_obj = Postgres.PostgresCls()
    db_obj.db_connect()
    db_obj_ = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
    db_obj_.db_connect()
    try:
        dmap_dbs = []
        analytics_dbs = []
        analytics_db_id = []
        db_obj.cursor.execute(Analytics.get_dmap_dbs)
        dmap_rows = db_obj.cursor.fetchall()
        if len(dmap_rows):
            for row in dmap_rows:
                dmap_dbs.append({"dbName": row[0],"bunit":row[1],"appName":row[2]})
        db_obj_.cursor.execute(Analytics.get_analytics_dbs)
        analytics_rows = db_obj_.cursor.fetchall()
        if len(analytics_rows):
            for row in analytics_rows:
                analytics_dbs.append({"dbName": row[0], "bunit": row[1],"appName":row[2]})
                analytics_db_id.append(row[0])
        deleted_dbs = difference_db_lists(dmap_dbs,analytics_dbs)
        newly_added_dbs = difference_db_lists(analytics_dbs,dmap_dbs)
        if len(newly_added_dbs):
            # Commenting logic to check database upload limit
            '''
            if License.license_required:
                database_count = analytics_assessment_limit["database_count"]
                database_count_used = analytics_assessment_limit["database_count_used"]
                if database_count > 0 and database_count - database_count_used < len(newly_added_dbs):
                    return {"status": "failed","message":"You have reached the provided database limit. To upgrade, please contact us at dmap@newtglobalcorp.com."}
            '''
            for db in newly_added_dbs:
                if db['dbName'] in analytics_db_id:
                    db_obj_.cursor.execute(Analytics.update_app_bunit,
                                           {'?1': db["dbName"],
                                            '?2': db['bunit']})
                    db_obj_.commit_changes()
                else:
                    db_spoc_name = ''
                    db_spoc_email = ''
                    for rec in schema_data:
                        if rec["SOURCE_DB_NAME"] == db['dbName']:
                            db_spoc_name = rec["DB_SPOC_NAME"]
                            db_spoc_email = rec["DB_SPOC_EMAIL"]
                    today = date.today()
                    data_map = {
                        'bu_name': db['bunit'],
                        'application_name': db["appName"],
                        'db_name': db['dbName'],
                        'db_spoc_name': db_spoc_name,
                        'db_spoc_email': db_spoc_email,
                        'db_questionnaire_status': 'Not Started',
                        'db_questionnaire_last_updated_date': str(datetime.datetime.now()),
                        'db_email_reminder_date': datetime.datetime.strptime(str(today), '%Y-%m-%d'),
                        'db_details_settings_script_status': 'Pending',
                        'db_details_settings_script_updated_date': str(datetime.datetime.now()),
                        'db_general_analysis_script_status': 'Pending',
                        'db_general_analysis_script_updated_date': str(datetime.datetime.now()),
                        'db_memory_analysis_script_status': 'Pending',
                        'db_memory_analysis_script_updated_date': str(datetime.datetime.now()),
                        'db_storage_analysis_script_status': 'Pending',
                        'db_storage_analysis_script_updated_date': str(datetime.datetime.now()),
                        'awr_analysis_script_status': 'Pending',
                        'awr_analysis_script_updated_date': str(datetime.datetime.now())
                    }

                    my_query = db_obj_.generate_table_insert(table_name='db_database_status',
                                                             mapped_data=data_map,
                                                             limit_keys_=['bu_name', 'application_name', 'db_name', 'db_spoc_name',
                                                                            'db_spoc_email', 'db_questionnaire_status',
                                                                            'db_questionnaire_last_updated_date',
                                                                            'db_email_reminder_date',
                                                                            'db_details_settings_script_status',
                                                                            'db_details_settings_script_updated_date',
                                                                            'db_general_analysis_script_status',
                                                                            'db_general_analysis_script_updated_date',
                                                                            'db_memory_analysis_script_status',
                                                                            'db_memory_analysis_script_updated_date',
                                                                            'db_storage_analysis_script_status',
                                                                            'db_storage_analysis_script_updated_date',
                                                                            'awr_analysis_script_status',
                                                                            'awr_analysis_script_updated_date'
                                                                          ])
                    db_obj_.cursor.execute(my_query)
                    db_obj_.commit_changes()
            # Commenting logic to update database upload limit
            '''
            if License.license_required and License.online:
                license_update = CommonUtils.update_database_limit(len(newly_added_dbs))
                if license_update["status"] == "failed":
                    return {"status": "failed", "message": "You have reached the provided database limit. To upgrade, please contact us at dmap@newtglobalcorp.com."}
            '''
        if len(deleted_dbs):
            for db in deleted_dbs:
                db_obj_.cursor.execute(Analytics.delete_db, {'?1': db["dbName"]})
                db_obj_.commit_changes()

                db_obj_.cursor.execute(Analytics.delete_db_details, {'?1': db["dbName"]})
                db_obj_.commit_changes()
            # Commenting logic to update database upload limit
            '''
            if License.license_required:
                license_update = CommonUtils.update_database_limit(len(deleted_dbs),delete_count=True)
            '''
        update_db_name_email_details(schema_data)
        db_obj.db_disconnect()
        db_obj_.db_disconnect()
        return {"status": "success"}
    except Exception as error:
        db_obj.db_disconnect()
        db_obj_.db_disconnect()
        log_data["error"] = str(error)
        logger.error("Exception occurred while loading base db details.", extra={"data": log_data})
        return {"status": "failed"}

def difference_db_lists(list_a,list_b):
    list_values = []
    reuslt = []
    for i in list_a:
        list_values.append(i['dbName'])
    for i in list_b:
        if i['dbName'] not in list_values:
            reuslt.append(i)

    return reuslt

def load_base_tco_details():
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    db_obj_ = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
    db_obj_.db_connect()
    try:
        db_obj_.cursor.execute(Analytics.get_tco_details)
        tco_rows = db_obj_.cursor.fetchall()
        if int(tco_rows[0][0]) == 0:
            today = date.today()
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            db_obj.cursor.execute(General.get_user_name)
            rows = db_obj.cursor.fetchall()
            if len(rows) > 0:
                user_name = rows[0][0]
            else:
                user_name = ''
            db_obj.db_disconnect()
            data_map = {'tco_questionnaire_status': 'Not Started',
                        'last_updated_date':str(datetime.datetime.now()),
                        'tco_email_reminder_date':datetime.datetime.strptime(str(today), '%Y-%m-%d'),
                        'tco_email_recipients':user_name}
            my_query = db_obj_.generate_table_insert(table_name='db_tco_status',
                                                     mapped_data=data_map,
                                                     limit_keys_=['tco_questionnaire_status', 'last_updated_date','tco_email_reminder_date','tco_email_recipients'])
            db_obj_.cursor.execute(my_query)
            db_obj_.commit_changes()

        db_obj_.db_disconnect()
        return {"status": "success"}
    except Exception as error:
        db_obj_.db_disconnect()
        log_data["error"] = str(error)
        logger.error("Exception occurred while loading base tco details.", extra={"data": log_data})
        return {"status": "failed"}

def update_app_name_email_details(schema_data):
    db_obj_ = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
    db_obj_.db_connect()
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    try:

        analytics_status_apps = []
        db_obj_.cursor.execute(Analytics.get_unique_apps)
        analytics_rows = db_obj_.cursor.fetchall()
        if len(analytics_rows):
            for row in analytics_rows:
                analytics_status_apps.append({"appId": row[0], "appName": row[1]})
        if len(analytics_status_apps):
            for app in analytics_status_apps:
                db_obj_.cursor.execute(Analytics.check_app_status,
                                       {'?1': app['appId']})
                app_status = db_obj_.cursor.fetchall()
                if app_status:
                    status = app_status[0][0]
                else:
                    status = ''
                application_spoc_name = ''
                application_spoc_email = ''
                for rec in schema_data:
                    if rec["APPLICATION_ID"] == app['appId']:
                        application_spoc_name = rec["APPLICATION_SPOC_NAME"]
                        application_spoc_email = rec["APPLICATION_SPOC_EMAIL"]

                if status not in ['Complete','In Progress']:
                    db_obj_.cursor.execute(Analytics.update_app_name_email,
                                           {'?1': app["appId"], '?2': application_spoc_name, '?3': application_spoc_email})
                    db_obj_.commit_changes()

        analytics_applications = []
        db_obj_.cursor.execute(Analytics.get_unique_apps_application_detail)
        analytics_rows = db_obj_.cursor.fetchall()
        if len(analytics_rows):
            for row in analytics_rows:
                analytics_applications.append({"appId": row[0], "appName": row[1]})
        if len(analytics_applications):
            for app in analytics_applications:
                db_obj_.cursor.execute(Analytics.check_app_status,
                                       {'?1': app['appId']})
                app_status = db_obj_.cursor.fetchall()
                if app_status:
                    status = app_status[0][0]
                else:
                    status = ''
                application_spoc_name = ''
                application_spoc_email = ''
                for rec in schema_data:
                    if rec["APPLICATION_ID"] == app['appId']:
                        application_spoc_name = rec["APPLICATION_SPOC_NAME"]
                        application_spoc_email = rec["APPLICATION_SPOC_EMAIL"]
                if status not in ['Complete', 'In Progress']:
                    db_obj_.cursor.execute(Analytics.update_app_name_email_application_detail,
                                           {'?1': app["appId"], '?2': application_spoc_name, '?3': application_spoc_email})
                    db_obj_.commit_changes()

    except Exception as error:
        db_obj_.db_disconnect()
        log_data["error"] = str(error)
        logger.error("Exception occurred while loading base app details.", extra={"data": log_data})
        return {"status": "failed"}


def update_db_name_email_details(schema_data):
    db_obj_ = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
    db_obj_.db_connect()
    logger = Config.ConfigCls().get_logger('UserDetails')
    log_data = {}
    try:
        db_status_apps = []
        db_obj_.cursor.execute(Analytics.get_unique_dbs)
        analytics_rows = db_obj_.cursor.fetchall()
        if len(analytics_rows):
            for row in analytics_rows:
                db_status_apps.append({"dbName": row[0]})
        if len(db_status_apps):
            for db in db_status_apps:
                db_obj_.cursor.execute(Webform.check_db_status,
                                      {'?1': db['dbName'].lower()})
                db_status = db_obj_.cursor.fetchall()
                if db_status:
                    status = db_status[0][0]
                else:
                    status = ''
                spoc_name = ''
                spoc_email = ''
                for rec in schema_data:
                    if rec["SOURCE_DB_NAME"] == db['dbName']:
                        spoc_name = rec["DB_SPOC_NAME"]
                        spoc_email = rec["DB_SPOC_EMAIL"]
                if status not in ['Complete', 'In Progress']:
                    db_obj_.cursor.execute(Analytics.update_db_name_email,
                                           {'?1': db["dbName"], '?2': spoc_name, '?3': spoc_email})
                    db_obj_.commit_changes()

        analytics_dbs = []
        db_obj_.cursor.execute(Analytics.get_unique_dbs_database_detail)
        analytics_rows = db_obj_.cursor.fetchall()
        if len(analytics_rows):
            for row in analytics_rows:
                analytics_dbs.append({"dbName": row[0]})
        if len(analytics_dbs):
            for db in analytics_dbs:
                db_obj_.cursor.execute(Webform.check_db_status,
                                       {'?1': db['dbName'].lower()})
                db_status = db_obj_.cursor.fetchall()
                if db_status:
                    status = db_status[0][0]
                else:
                    status = ''
                spoc_name = ''
                spoc_email = ''
                for rec in schema_data:
                    if rec["SOURCE_DB_NAME"] == db['dbName']:
                        spoc_name = rec["DB_SPOC_NAME"]
                        spoc_email = rec["DB_SPOC_EMAIL"]
                if status not in ['Complete', 'In Progress']:
                    db_obj_.cursor.execute(Analytics.update_db_name_email_database_detail,
                                           {'?1': db["dbName"], '?2': spoc_name, '?3': spoc_email})
                    db_obj_.commit_changes()

    except Exception as error:
        db_obj_.db_disconnect()
        log_data["error"] = str(error)
        logger.error("Exception occurred while loading base db details.", extra={"data": log_data})
        return {"status": "failed"}


def get_license_type():
    logger = Config.ConfigCls().get_logger('UserDetails')
    db_obj = Postgres.PostgresCls()
    db_obj.db_connect(is_worker=True)
    license_type = None
    try:
        if License.license_required:
            db_obj.cursor.execute(General.get_license_type)
            license_ = db_obj.cursor.fetchall()
            if license_:
                license_type = str(license_[0][0]).lower()
            return license_type
        else:
            return 'dmap enterprise'
    except Exception as e:
        logger.error("Exception occurred while getting license type.", extra={"data": str(e)})
        return license_type

def get_offering():
    logger = Config.ConfigCls().get_logger('UserDetails')
    db_obj = Postgres.PostgresCls()
    db_obj.db_connect(is_worker=True)
    offering = None
    try:
        if License.license_required:
            db_obj.cursor.execute(General.get_offering)
            offering_ = db_obj.cursor.fetchall()
            if offering_:
                offering = str(offering_[0][0]).lower()
            if offering not in ['standard', 'premium', 'worker']:
                offering = 'premium'
            return offering
        else:
            return 'premium'
    except Exception as e:
        logger.error("Exception occurred while getting license type.", extra={"data": str(e)})
        return offering

def update_pro_master_ip(requesturl):
    logger = Config.ConfigCls().get_logger('UserDetails')
    db_obj = Postgres.PostgresCls()
    db_obj.db_connect()
    try:
        url = str(requesturl).split(':')
        request_url = str(url[1]).replace('//', '')
        db_obj.cursor.execute(General.update_master_ip,{'?1': request_url})
        db_obj.commit_changes()
        return "success"
    except Exception as e:
        logger.error("Exception occurred while getting license type.", extra={"data": str(e)})
        return "failed"

def create_schema_status(run_id):
    logger = Config.ConfigCls().get_logger('UserDetails')
    try:
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        logger.info("Inserting record to schema status table.", extra={"data": ''})
        data_map = {'run_id':run_id,'schema_validation_status': 'Not Started',
                    'data_validation_status': 'Not Started',
                    'logical_validation_status': 'Not Started',
                    'view_execution_status': 'Not Started','function_execution_status': 'Not Started',
                    'procedure_execution_status': 'Not Started'}

        my_query = db_obj.generate_table_insert(table_name='schema_status',
                                                mapped_data=data_map,
                                                limit_keys_=['run_id', 'schema_validation_status',
                                                             'data_validation_status', 'logical_validation_status',
                                                             'view_execution_status', 'function_execution_status',
                                                             'procedure_execution_status'])
        db_obj.cursor.execute(my_query)
        db_obj.commit_changes()
    except Exception as e:
        logger.error("Exception occurred while inserting record to schema status table.", extra={"data": str(e)})
        return "failed"

if __name__ == '__main__':
    payload = []
    temp_payload = {}
    res = get_analytics_assessment_limit_for_offline_license()
    print(res,"res")
