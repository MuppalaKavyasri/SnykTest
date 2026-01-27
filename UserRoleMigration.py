import os

import numpy as np
import pandas as pd

import Config
from DmapInitializerUtils import DmapInitializerutils
from ORA2PG import PgTargetLoader_aug_temp
from Queries import Service, UserRoles
from Utils import Postgres, CommonUtils, OracleDatabase
from Utils.DbUtils import DbUtils


class UserRoleMigration:

    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('DmapInitializer')
        self.mappings = [
            {
                "oracle_query": UserRoles.get_dmap_oracle_roles_src,
                "postgres_table": "dmap_oracle_roles_src",
                "columns": ["role", "password_required", "common", "oracle_maintained", "inherited", "implicit"]
            },
            {
                "oracle_query": UserRoles.get_role_sys_privs,
                "postgres_table": "dmap_oracle_role_sys_privs_src",
                "columns": ["role_name", "sys_priv_name"]
            },
            {
                "oracle_query": UserRoles.get_role_role_privs,
                "postgres_table": "dmap_oracle_role_role_privs_src",
                "columns": ["role", "granted_role", "admin_option"]
            },
            {
                "oracle_query": UserRoles.get_role_role_privs_hierarchy,
                "postgres_table": "dmap_oracle_role_role_privs_hierarchy_src",
                "columns": ["root_role_name", "role", "granted_role","level"]
            },
            {
                "oracle_query": UserRoles.get_role_tab_privs_indirect,
                "postgres_table": "dmap_oracle_role_tab_privs_indirect_src",
                "columns": ["role", "owner", "table_name", "column_name","type", "privilege", "grantable"]
            },
            {
                "oracle_query": UserRoles.get_role_tab_privs_direct,
                "postgres_table": "dmap_oracle_role_tab_privs_direct_src",
                "columns": ["role", "owner", "table_name", "column_name","type", "privilege", "grantable"]
            }
        ]

        self.users_mapping = [
            {
                "oracle_query": UserRoles.get_dmap_oracle_user_role_privs_src,
                "postgres_table": "dmap_oracle_user_role_privs_src",
                "columns": ["grantee", "granted_role", "admin_option"]
            },
            {
                "oracle_query": UserRoles.get_dmap_oracle_user_sys_privs_src,
                "postgres_table": "dmap_oracle_user_sys_privs_src",
                "columns": ["grantee", "privilege", "admin_option"]
            },
            {
                "oracle_query": UserRoles.get_dmap_oracle_user_tab_privs_src,
                "postgres_table": "dmap_oracle_user_tab_privs_src",
                "columns": ["grantee", "owner", "table_name", "type", "grantor", "privilege", "grantable"]
            },
            {
                "oracle_query": UserRoles.get_dmap_oracle_dba_pkg_procedures_src,
                "postgres_table": "dmap_oracle_dba_pkg_procedures_src",
                "columns": ["owner", "object_name", "procedure_name", "overload", "object_type", "object_type_derived", "deterministic", "authid"]
            }
        ]

    def create_dmap_tables(self,run_id):
        log_data = {"run_id": run_id}
        try:
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            master_files = ['user_migration_dmap_DDL_src.sql','user_migration_dmap_DDL_tgt.sql',
                            'user_migration_dmap_ref_DML.sql','p_dmap_users_roles_mig_main.sql',
                            'p_dmap_users_roles_mig_execute_script.sql','p_dmap_users_roles_mig_modify_owner.sql']
            db_obj.cursor.execute(Service.get_target_details, {'?1': run_id})
            target_details = db_obj.cursor.fetchall()
            target_details = CommonUtils.to_decrypt_source_target_db_passwords(target_details)
            if len(target_details):
                parent_directory = os.path.abspath(os.path.join(os.path.dirname(__file__)))
                for sql in master_files:
                    db_details = {'user': target_details[0][0], 'schema': 'dmap_extension',
                                  'host': target_details[0][1], 'port': target_details[0][2],
                                  'db_name': target_details[0][3],
                                  'password': target_details[0][4],
                                  'schema_file_path': os.path.join(
                                      parent_directory,
                                      'Resources','User_Roles', sql)}
                    DmapInitializerutils().create_extension_schema(db_details)
                self.logger.info("Created DMAP Master Details..", extra={"data": log_data})
        except Exception as e:
            self.logger.error("Error while creating DMAP master tables.", extra={'data': str(e)})

    def populate_user_roles_table(self,run_id):
        try:
            #Populating ROLES
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()


            orc_db_ = DbUtils().get_source_db_details(run_id_=run_id)

            db_oracle = OracleDatabase.OracleDatabaseCls()
            db_oracle.db_connect(user_=orc_db_.user, pass_=orc_db_.password, host_=orc_db_.host, port_=orc_db_.port,
                                 sid_=orc_db_.sid, is_sid=orc_db_.is_sid,db_type=orc_db_.db_type,dsn=orc_db_.dsn)
            pg_loader = PgTargetLoader_aug_temp.PgTargetLoader(run_id_=run_id)
            pg_loader.connect_to_db()

            pg_loader.pg_obj.cursor.execute(UserRoles.fetch_all_schemas)
            all_schemas = pg_loader.pg_obj.cursor.fetchall()
            schema_names = ', '.join(f"'{item[0].upper()}'" for item in all_schemas)

            for mapping in self.mappings:
                oracle_query = mapping["oracle_query"]
                postgres_table = mapping["postgres_table"]
                columns = mapping["columns"]

                # Fetch data from Oracle
                data = self.fetch_oracle_data(oracle_query, db_oracle)

                # Insert data into PostgreSQL
                if data:
                    self.insert_into_postgres(postgres_table, columns, data, pg_loader)

            for mapping in self.users_mapping:

                query_ = mapping["oracle_query"].format(
                    schema_names=schema_names)
                oracle_query = query_
                postgres_table = mapping["postgres_table"]
                columns = mapping["columns"]

                # Fetch data from Oracle
                data = self.fetch_oracle_data(oracle_query, db_oracle)

                # Insert data into PostgreSQL
                if data:
                    self.insert_into_postgres(postgres_table, columns, data, pg_loader)


        except Exception as e:
            self.logger.error("Error while populating DMAP User Role tables.", extra={'data': str(e)})

    def fetch_oracle_data(self,oracle_query, db_oracle):
        try:
            db_oracle.cursor.execute(oracle_query)
            rows = db_oracle.cursor.fetchall()
            return rows
        except Exception as e:
            self.logger.error("Error while fetching user and roles details from oracle.", extra={'data': str(e)})
            return []


    def insert_into_postgres(self,postgres_table, columns, data, pg_loader):
        try:
            truncate_table = f"TRUNCATE TABLE dmap_extension.{postgres_table}"
            pg_loader.pg_obj.cursor.execute(truncate_table)
            pg_loader.pg_obj.commit_changes()
            placeholders = ", ".join(["%s"] * len(columns))
            column_names = ", ".join(columns)
            insert_query = f"INSERT INTO dmap_extension.{postgres_table} ({column_names}) VALUES ({placeholders})"
            pg_loader.pg_obj.cursor.executemany(insert_query, data)
            pg_loader.pg_obj.commit_changes()
        except Exception as e:
            self.logger.error("Error while loading user and roles details from oracle.", extra={'data': str(e)})

    def migrate_users(self, payload):
        db_name = payload['dbName']
        try:
            self.update_user_migration_status(db_name,'In Progress')
            log_data = {"db_name": db_name}
            self.logger.info("Migrating Users.... ", extra={"data": log_data})
            get_run_id = self.get_run_id(db_name)
            if get_run_id['status'] == 'success':
                run_id = get_run_id['run_id']
            else:
                return {"status": "failed", "message": get_run_id['message']}

            self.create_dmap_tables(run_id)
            self.populate_user_roles_table(run_id)

            pg_loader = PgTargetLoader_aug_temp.PgTargetLoader(run_id_=run_id)
            pg_loader.connect_to_db()
            pg_loader.pg_obj.cursor.execute("SET search_path TO dmap_extension;CALL dmap_extension.p_dmap_users_roles_mig_main('"+db_name+"')")
            pg_loader.pg_obj.commit_changes()

            pg_loader.pg_obj.cursor.execute(UserRoles.fetch_all_schemas)
            all_schemas = pg_loader.pg_obj.cursor.fetchall()
            for schema in all_schemas:
                params = "'"+schema[0]+"','"+schema[1]+"','"+db_name+"'"
                pg_loader.pg_obj.cursor.execute("SET search_path TO dmap_extension;CALL dmap_extension.p_dmap_users_roles_mig_modify_owner(" + params + ")")
                pg_loader.pg_obj.commit_changes()

            self.update_user_migration_status(db_name, 'Completed')
            return {"status":"success"}
        except Exception as e:
            self.update_user_migration_status(db_name, 'Error')
            self.logger.error("Error while migrating users.", extra={'data': str(e)})
            return {"status": "failed", "message": str(e)}

    def update_user_migration_status(self,db_name,status):
        try:
            db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
            db_obj.db_connect()
            db_obj.cursor.execute(UserRoles.update_user_migration_status,{'?1':status,'?2':db_name})
            db_obj.commit_changes()
        except Exception as e:
            self.logger.error("Error while updating user migration status.", extra={'data': str(e)})
            return {"status": "failed", "message": str(e)}

    def get_user_migration_status(self):
        try:
            user_migrations = []
            db_obj = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
            db_obj.db_connect()
            db_obj.cursor.execute(UserRoles.get_user_migration_status)
            get_user_migration_status = db_obj.cursor.fetchall()
            if get_user_migration_status:
                for user in get_user_migration_status:
                    user_migrations.append({'db_name':user[0],'migration_status':user[1]})
            return {"status": "success", "data": user_migrations}
        except Exception as e:
            self.logger.error("Error while creating DMAP master tables.", extra={'data': str(e)})
            return {"status": "failed", "data": []}

    def upload_user_mapping(self,params,file):
        try:
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            db_name = params.get('db_name')
            input_file = Config.ConfigCls().get_token('User_Migration', 'input_File')
            with open(input_file, 'wb') as fh:
                fh.write(file.read())

            my_excel = pd.ExcelFile(input_file)
            excel_dataset = pd.read_excel(my_excel, sheet_name="User Mappings")
            # REPLACE ALL NAN'S WITH null
            excel_dataset = excel_dataset.replace(np.nan, '', regex=True)
            get_run_id = self.get_run_id(db_name)
            if get_run_id['status'] == 'success':
                run_id = get_run_id['run_id']
            else:
                return {"status": False,"message":get_run_id['message']}
            pg_loader = PgTargetLoader_aug_temp.PgTargetLoader(run_id_=run_id)
            pg_loader.connect_to_db()
            pg_loader.pg_obj.cursor.execute(UserRoles.is_dmap_extesnion_schema_exists)
            result = pg_loader.pg_obj.cursor.fetchall()
            if len(result) and result[0][0] == 1:
                exists = True
            else:
                exists = False

            pg_loader.pg_obj.cursor.execute(UserRoles.is_user_tab_exists)
            tab_result = pg_loader.pg_obj.cursor.fetchall()
            if len(tab_result) and tab_result[0][0] == 1:
                tables_exists = True
            else:
                tables_exists = False

            if not exists or not tables_exists:
                self.create_dmap_tables(run_id)
            pg_loader.pg_obj.cursor.execute(UserRoles.truncate_users)
            pg_loader.pg_obj.commit_changes()
            for index, row in excel_dataset.iterrows():
                source_db = row['Source Database']
                target_db = row['Target Database']
                oracle_user = row['Source User']
                postgres_user = row['Target User']
                insert_query = UserRoles.insert_users.replace('?1',oracle_user).replace('?2',postgres_user).replace('?3',source_db).replace('?4',target_db)
                pg_loader.pg_obj.cursor.execute(insert_query)
                pg_loader.pg_obj.commit_changes()

            excel_dataset = pd.read_excel(my_excel, sheet_name="Role Mappings")
            # REPLACE ALL NAN'S WITH null
            excel_dataset = excel_dataset.replace(np.nan, '', regex=True)
            pg_loader.pg_obj.cursor.execute(UserRoles.truncate_roles)
            pg_loader.pg_obj.commit_changes()
            for index, row in excel_dataset.iterrows():
                source_db = row['Source Database']
                target_db = row['Target Database']
                oracle_role = row['Source Role']
                postgres_role = row['Target Role']
                insert_query = UserRoles.insert_roles.replace('?1', oracle_role).replace('?2', postgres_role).replace(
                    '?3', source_db).replace('?4', target_db)
                pg_loader.pg_obj.cursor.execute(insert_query)
                pg_loader.pg_obj.commit_changes()
            return {"status": True}
        except Exception as e:
            self.logger.error("Error while uploading user & role mappings.", extra={'data': str(e)})
            return {"status":False,"message":str(e)}

    def get_run_id(self,db_name):
        try:
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            db_obj.cursor.execute(UserRoles.get_db_target_details, {'?1': db_name})
            get_db_target_details = db_obj.cursor.fetchall()
            if get_db_target_details:
                run_id = get_db_target_details[0][0]
            else:
                return {"status": "failed",
                        "message": 'Target details not found. Please provide target details for at least one '
                                   'schema of ' + db_name + ' database'}
            return {"status": "success","run_id":run_id}
        except Exception as e:
            self.logger.error("Error occurred while fetching run_id for given db.", extra={'data': str(e)})
            return {"status": "failed","message":str(e)}

if __name__ == '__main__':
    #UserRoleMigration().migrate_users({'dbName':'ORCLDEV'})
    res = UserRoleMigration().get_user_migration_status()
    print(res)
    #UserRoleMigration().populate_user_roles_table(20241113143556)