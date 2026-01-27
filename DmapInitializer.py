
import os
import sys
import requests
import Config
import Utils.CommonUtils
from Configs import UpdateOra2pg
from Configs.DMAPImageVersionConfig import DMAPImageVersionConfig
from DMKit.DataMigration import DataMigrationCls
from Utils import Postgres, DbConfig
from Queries import Analytics
from Utils.Analytics import AnalyticsUtils
from Utils.DbUtils import DbUtils
from DmapInitializerUtils import DmapInitializerutils
from Utils import BackupRestore
from pathlib import Path
from services import about_service, db_app_intake_service, db_pre_assessment_service, genai_service

class DmapInitializer:

    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('DmapInitializer')

    def process(self, bg_scheduler):
        log_data = {}

        self.logger.info("Python services started..", extra={"data": log_data})
        UpdateOra2pg.UpdateOra2pgConfig().update_ora2pg()

        self.logger.info("Ora2pg files are updated..", extra={"data": log_data})
        UpdateOra2pg.UpdateOra2pgConfig().update_tomcat()
        node_type = AnalyticsUtils().get_dmap_node_type()
        if node_type == 'analytics_master' or node_type == '':
            self.logger.info("Checking if Analytics DB exists or not", extra={"data": log_data})
            analytics_db_exists = AnalyticsUtils().db_exists()
            if not analytics_db_exists:
                self.logger.info("Analytics DB doesn't exist. Creating..", extra={"data": log_data})
                AnalyticsUtils().create_db_schema()
                self.logger.info("Created Analytics DB and schema..", extra={"data": log_data})

            # Commenting out App migration schema creation code - 29/02/24 - PT
            # app_migration_schema_exists = AppRemediationCls().schema_exists()
            # if not app_migration_schema_exists:
            #     self.logger.info("app migration schema doesn't exist. Creating..", extra={"data": log_data})
            #     AppRemediationCls().create_app_migration_schema()
            #     self.logger.info("Created App migration schema..", extra={"data": log_data})

            dm_db_exists = DataMigrationCls().db_exists()
            if not dm_db_exists:
                self.logger.info("Datamigration DB doesn't exist. Creating..", extra={"data": log_data})
                AnalyticsUtils().create_dm_db_schema()
                self.logger.info("Created Datamigration DB and schema..", extra={"data": log_data})
            assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
            self.logger.info("Creating DMAP Extension schema..", extra={"data": log_data})
            db_details = {'user': DbConfig.assessment_db_user, 'schema': 'dmap_extension',
                          'host': assessment_db_host, 'port': assessment_db_port,
                          'db_name': DbConfig.assessment_db_name,
                          'password': DbConfig.assessment_db_password,
                          'schema_file_path': os.path.join(
                              os.path.abspath(os.path.join(Path(__file__), os.pardir)),
                              'Resources', 'dmap_extension.sql')}
            DmapInitializerutils().create_extension_schema(db_details)
            db_details = {'user': DbConfig.assessment_db_user, 'schema': 'dmap_extension',
                          'host': assessment_db_host, 'port': assessment_db_port,
                          'db_name': DbConfig.assessment_db_name,
                          'password': DbConfig.assessment_db_password,
                          'schema_file_path': os.path.join(
                              os.path.abspath(os.path.join(Path(__file__), os.pardir)),
                              'Resources', 'dmap_extension_mssql.sql')}
            DmapInitializerutils().create_extension_schema(db_details)
            self.logger.info("Created DMAP Extension schema..", extra={"data": log_data})

            self.logger.info("Creating extensions..", extra={"data": log_data})
            # AnalyticsUtils().create_extensions()
            self.logger.info("Created extension..", extra={"data": log_data})

            self.logger.info("Updating DMAP & OneClick Database with latest version queries", extra={"data": log_data})
            # CHECK DATABASE SCHEMA AND UPDATE TO LATEST IF ANY NEW CHANGES EXISTS

            db_process_status = DmapInitializerutils().dmap_db_initialize()
            if db_process_status is False:
                print("DMAP SCHEMA VERSION UPDATE NOT DONE")
                self.logger.info("DMAP Schema Version update not done", extra={"data": log_data})
            else:
                self.logger.info("DMAP Schema Version update done", extra={"data": log_data})
                print("Checking DMAP Image Version")
                self.logger.info("Checking DMAP Image compatibility version", extra={"data": log_data})
                DMAPImageVersionConfig().check_dmap_image_version()

            analytics_db_process_status = DmapInitializerutils().analytics_db_initialize()

            if analytics_db_process_status is False:
                print("ANALYTICS SCHEMA VERSION UPDATE NOT DONE")
                self.logger.info("ANALYTICS Schema Version update not done", extra={"data": log_data})
            else:
                print("ANALYTICS SCHEMA VERSION CHECK DONE")
                self.logger.info("ANALYTICS Schema Version Check done", extra={"data": log_data})

            dm_db_process_status = DmapInitializerutils().dm_db_initialize()

            if dm_db_process_status is False:
                print("DATAMIGRATION SCHEMA VERSION UPDATE NOT DONE")
                self.logger.info("DATAMIGRATION Schema Version update not done", extra={"data": log_data})
            else:
                print("DATAMIGRATION SCHEMA VERSION CHECK DONE")
                self.logger.info("DATAMIGRATION Schema Version Check done", extra={"data": log_data})

            self.logger.info("Loading OMAP modules into cache..", extra={"data": log_data})
            Utils.CommonUtils.load_omap_modules_to_cache()

            # SENDING DMAP HOST DETAILS TO APP NODE
            self.send_dmap_details_to_app_node()

            # Dropping all DMAP backup schemas which generated during Restore process
            BackupRestore.drop_dmap_backup_schemas()

            if not sys.platform.startswith('win'):
                # Updating DMAP-Version in DB.
                dmap_version = about_service.get_dmap_image_details()
                for orv in dmap_version:
                    dmap_image_version = orv['image_version']
                    dmap_binary_version = orv['binary_version']
                    db_obj = Postgres.PostgresCls()
                    db_obj.db_connect()
                    db_obj.cursor.execute(Analytics.update_dmap_version, {'dmap_image_version': dmap_image_version,
                                                                          'dmap_binary_version': dmap_binary_version})
                    db_obj.commit_changes()

            db_app_intake_service.update_status_to_error()
        # MARK SCHEMA STATUS AS "ERROR" WHOSE STATUS IS IN "IN PROGRESS"
        DbUtils().move_schema_in_progress_status_to_error(
            message="Cleanup done during DMAP service startup.Moving schemas status to Error")

        # MARK BACKUP STATUS AS "ERROR" WHOSE STATUS IS IN "IN PROGRESS"
        DbUtils().move_backup_in_progress_status_to_error(
            message="Cleanup done during DMAP service startup.Moving backup status to Error")

        db_pre_assessment_service.move_preassessment_to_error(
            message="Cleanup done during DMAP service startup. Moving status to Error")

            # MARK DMAP BACKUP AS "Not started" WHOSE STATUS IS IN "IN PROGRESS"
            # self.check_backup_status()

        # MARK WORKER PROCESS STATUS AS "ERROR" WHOSE STATUS IS IN "RUNNING"
        AnalyticsUtils().move_worker_process_status_to_error(
            message="Cleanup done during DMAP service startup.Moving Worker process status to Error")

        # MARK BACKUP WORKER NODE PROCESS STATUS AS "ERROR" WHOSE STATUS IS IN "RUNNING"
        AnalyticsUtils().move_backup_worker_node_process_status_to_error(
            message="Cleanup done during DMAP service startup.Moving Backup Worker node process status to Error")

        AnalyticsUtils().move_analytics_process_status_to_error(
            message="Cleanup done during DMAP service startup.Moving Analytics process status to Error")

        # RUN DIFFERENT BACKGROUND PROCESSES BASED ON NODE TYPE
        # NOTE: KEEP ADDING CODE UNDER THIS METHOD WHICH IS TO RUN IN THE BACKGROUND 
        AnalyticsUtils().start_background_process()
        bg_scheduler.add_job(genai_service.check_chatgpt_token_status, 'interval', minutes=120)


    def check_backup_status(self):
        self.logger.info("Check DMAP Backup status..", extra={"data": {}})
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(Analytics.status_backup)
        backup_status = db_obj.cursor.fetchall()
        status = backup_status[0][0]
        if status not in ['Not started','Completed']:
            db_obj.cursor.execute(Analytics.update_current_backup_status_inProgress)
            db_obj.commit_changes()


    def send_dmap_details_to_app_node(self):
        self.logger.info("Sending DMAP host details to APP Node..", extra={"data": {}})
        try:
            if sys.platform.startswith('win'):
                ip = str(Config.ConfigCls().get_token('Environment', 'ext.service.ip'))
                port = str(Config.ConfigCls().get_token('Environment', 'ext.service.port'))
                dmap_port = str(Config.ConfigCls().get_token('Environment', 'service.port'))
                db_port = str(Config.ConfigCls().get_token('Environment', 'dmap.db'))
            else:
                ip = str(os.environ['APP_IP'])
                port = str(os.environ['APP_PORT'])
                dmap_port = str(os.environ['SERVICE_PORT'])
                db_port = str(os.environ['DB_PORT'])

            try:
                dmap_timeout = int(Config.ConfigCls().get_token('DMAP Backend', 'dmap_timeout'))
                url = 'http://' + ip + ':' + port + '/appapi/submit_dmap_details'
                self.logger.info("Sending GET request to URL:", extra={"data": str(url)})
                headers = {"Content-Type": "application/json"}
                payload = {'dmap_port': dmap_port, 'db_port': db_port}
                res = requests.post(url=url, json=payload, headers=headers, timeout=dmap_timeout)
                self.logger.info("Received response with status code:", extra={"data": str(res.status_code)})
                if res.json().get('status') == "success":
                    self.logger.info("DMAP host details saved in APP schema..", extra={'data': {}})
                    return {"status": "success"}
                else:
                    self.logger.info("Failed to save DMAP host details in APP schema..", extra={'data': {}})
                    return {"status": "failed"}
            except Exception as e:
                self.logger.info("Error while sending DMAP host details to APP Node..", extra={'data': str(e)})
                return {"status": "failed"}
        except Exception as e:
            self.logger.info("Error while reading DMAP host details..", extra={'data': str(e)})
            return {"status": "failed"}


if __name__ == '__main__':
    db_details = {}
    # DmapInitializer().create_extension_schema(db_details)