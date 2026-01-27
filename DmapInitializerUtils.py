import Config
import os
import shutil
import subprocess
import fileinput
from pathlib import Path
from urllib.parse import quote
from Utils import Postgres
from OnPremDBVersioner import OnPremDBVersioner, AnalyticsDBVersioner, DMDBVersioner
from Queries import Analytics

class DmapInitializerutils:
    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('DmapInitializerUtils')

    def create_extension_schema(self, db_details):
        self.logger.debug('Creating DMAP Extension schema..', extra={"data": {}})
        try:
            for task in ['Schema']:
                self.logger.debug(f'Creating DMAP Extension {task}', extra={"data": {}})

                if not db_details['password'].isalnum():
                    db_details['password'] = db_details['password'].encode()
                pg_cmd_str = '--dbname=postgresql://{}:{}@{}:{}/{}'.format(db_details['user'],
                                                                           quote(db_details['password']),
                                                                           db_details['host'], db_details['port'],
                                                                           db_details['db_name'])
                pg_dump_path = Config.ConfigCls().get_token('BackupRestore', 'pg_dump_path')
                if pg_dump_path == '':
                    cmd = 'psql'
                else:
                    cmd = os.path.join(pg_dump_path, 'psql')
                process = subprocess.Popen(
                    [cmd, pg_cmd_str, '-f', db_details['schema_file_path']], stdout=subprocess.PIPE
                )
                process.communicate()[0]
                print(f'DMAP Extension {task} creation process output:::' + str(process.returncode))
                if process.returncode != 0:
                    self.logger.info(f"Failed to create DMAP Extension {task}",
                                     extra={"data": format(process.returncode)})
                    raise Exception(f"Failed to create DMAP Extension {task}")
                else:
                    self.logger.info(f"Completed creating DMAP Extension {task}",
                                     extra={"data": format(process.returncode)})

            return True
        except Exception as e:
            self.logger.error("Exception occurred while creating DMAP Extension schema", extra={"data": str(e)})
            raise Exception(f"Exception occurred while creating DMAP Extension schema - {str(e)}")

    def pg_cron_scripts(self, db_details, parent_directory):
        self.logger.debug('Loading PG Cron Script..')
        try:
            pg_cmd_str = '--dbname=postgresql://{}:{}@{}:{}/{}'.format(db_details['user'], db_details['password'],
                                                                           db_details['host'], db_details['port'],
                                                                           db_details['db_name'])
            pg_dump_path = Config.ConfigCls().get_token('BackupRestore', 'pg_dump_path')
            if pg_dump_path == '':
                cmd = 'psql'
            else:
                cmd = os.path.join(pg_dump_path, 'psql')
            db_details['schema_file_path'] = os.path.join(
                parent_directory,
                'Resources', 'pg_cron_scripts.sql'
            )
            process = subprocess.Popen(
                    [cmd, pg_cmd_str, '-f', db_details['schema_file_path']], stdout=subprocess.PIPE
                )
            process.communicate()[0]
            print(f'PG Cron Script creation process output:::' + str(process.returncode))
            if process.returncode != 0:
                self.logger.info(f"Failed to load PG Cron Script ", extra={"data": format(process.returncode)})
                raise Exception(f"Failed to load PG Cron Script ")
            else:
                self.logger.info(f"Completed loading the PG Cron Script ", extra={"data": format(process.returncode)})
            return True
        except Exception as e:
            self.logger.error("Exception occurred while creating App_migration schema", extra={"data": str(e)})
    def dmap_db_initialize(self):
        self.logger.info("Initializing DMAP DB..", extra={"data": {}})
        return OnPremDBVersioner.OnPremDBVersioner().db_version_compare_update()

    def analytics_db_initialize(self):
        self.logger.info("Initializing ANALYTICS DB..", extra={"data": {}})
        return AnalyticsDBVersioner.AnalyticsDBVersioner().db_version_compare_update()

    def dm_db_initialize(self):
        self.logger.info("Initializing DATAMIGRATION DB..", extra={"data": {}})
        return DMDBVersioner.DMDBVersioner().db_version_compare_update()

    def update_db_ui_service_ports(self):
        self.logger.info("Updating the DB UI and Service Port..", extra={"data": {}})
        ui_port = os.environ['UI_PORT']
        service_port = os.environ['SERVICE_PORT']
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(Analytics.update_db_ui_service_port, {'?1': service_port, '?2': ui_port})
        db_obj.cursor.execute(Analytics.update_db_service_port, {'?1': service_port})
        db_obj.db_disconnect()

    def update_backup_status(self):
        try:
            self.logger.info("Updating DMAP Backup status as Completed after restoration..", extra={"data": {}})
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            db_obj.cursor.execute(Analytics.move_backup_in_progress_status_to_error, {'?1': 'Completed'})
            db_obj.commit_changes()
        except Exception as e:
            self.logger.error("Exception occurred while updating Backup status", extra={"data": str(e)})


    def update_app_node_service_port(self,app_details):
        self.logger.info("Updating the App Node and Service Port..", extra={"data": {}})
        app_service_port = app_details[0][1]
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(Analytics.update_app_service_port, {'?1': app_service_port})
        db_obj.db_disconnect()

