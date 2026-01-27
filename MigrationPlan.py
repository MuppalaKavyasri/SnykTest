# <<<<<<<<<<<<<<<< IMPORT STATEMENTS HERE >>>>>>>>>>>>>>>>>
# USED FOR PERFORMING DATABASE OPERATIONS
import Config
from Utils import Postgres


class MigrationPlanCls:

    def __init__(self):
        self.logger = Config.ConfigCls().get_logger("MigrationPlan")

    def process(self, run_id_):
        log_data = {"run_id": run_id_}
        try:
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            self.logger.debug("Preparing query to do the data migration plan..", extra={"data": log_data})
            params = dict()
            params['run_id_'] = run_id_
            query = db_obj.generate_procedure_call('db_migration_plan', params)
            log_data["migration_query"] = query
            self.logger.debug("Query to get data migrate plan..", extra={"data": log_data})
            db_obj.cursor.execute(query)
            records = db_obj.cursor.fetchall()
            db_obj.commit_changes()
            db_obj.db_disconnect()
            log_data["records"] = records
            self.logger.debug("data migration query executed successfully.", extra={"data": log_data})
            return records
        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while doing db migration plan.", extra={"data": log_data})
            raise Exception("Error occurred in migration plan: "+str(error))
        
    def process_mssql(self, run_id_):
        log_data = {"run_id": run_id_}
        try:
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            self.logger.debug("Preparing query to do the data migration plan..", extra={"data": log_data})
            params = dict()
            params['run_id_'] = run_id_
            query = db_obj.generate_procedure_call_mssql('db_migration_plan', params)
            log_data["migration_query"] = query
            self.logger.debug("Query to get data migrate plan..", extra={"data": log_data})
            db_obj.cursor.execute(query)
            records = db_obj.cursor.fetchall()
            db_obj.commit_changes()
            db_obj.db_disconnect()
            log_data["records"] = records
            self.logger.debug("data migration query executed successfully.", extra={"data": log_data})
            return records
        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while doing db migration plan.", extra={"data": log_data})
            raise Exception("Error occurred in migration plan: "+str(error))  


if __name__ == '__main__':
    MigrationPlanCls().process(run_id_='20191021205920')
