import decimal
import re
from datetime import datetime

import pandas
import psycopg2

import Config
from Queries import PPT_queries, Businesscase_Queries, AnalyticsReport, GeneratePDFData
from Utils import Postgres

class PPTDetailsFetchCls:
    def __init__(self):
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(PPT_queries.select_currency_type)
        currency = db_obj.cursor.fetchall()
        self.logger = Config.ConfigCls().get_logger('PPTGenerationCls')
        self.currencysymbol = currency[0][0].split(' ')[0] if currency else '$'

    def fetch_ppt_data(self,app_name):

        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj_ = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
        db_obj_.db_connect()

        db_obj_.cursor.execute(Businesscase_Queries.get_app_id, {'?1':app_name})
        get_app_id = db_obj_.cursor.fetchall()
        app_id = get_app_id[0][0]
        db_obj_.cursor.execute(Businesscase_Queries.source_db_name, {'?1': app_name})
        get_source_db_name = db_obj_.cursor.fetchall()
        db_names = [db[0].upper() for db in get_source_db_name]
        source_db_name = f"('{db_names[0]}')" if len(db_names) == 1 else str(tuple(db_names))

        date_created = datetime.now().strftime('%d %b %Y')
        result = {}
        query_mapping = {
            'Oracle Prod cost': Businesscase_Queries.oracle_prod_cost,
            'Oracle Env cost': Businesscase_Queries.oracle_env_cost,
            'App Prod Cost': Businesscase_Queries.app_prod_cost,
            'App Env cost': Businesscase_Queries.app_env_cost,
            'Azure DB Cost': Businesscase_Queries.azure_postgres_db_cost,
            'Azure App Cost': Businesscase_Queries.azure_application_cost,
            'Current On-Premise Cost': Businesscase_Queries.legacy_onpremise,
            'Saving Over 5 Years data': Businesscase_Queries.savings_over_5years,
            '[Customer]': Businesscase_Queries.app_name,
            'Customer_Exec_Name': Businesscase_Queries.app_owner_name,
            'app_spoc_name': Businesscase_Queries.app_owner_name,
            'db_spoc_name': Businesscase_Queries.db_spoc,
            'app_owner': Businesscase_Queries.app_owner_name,
            'lines_of_code': Businesscase_Queries.lines_of_code,
            'oracle_version': Businesscase_Queries.db_version,
            'os_version': Businesscase_Queries.os_version,
            'dbnoofcpus': Businesscase_Queries.db_num_cpu,
            'dbnocores': Businesscase_Queries.db_num_cores,
            'db_ram': Businesscase_Queries.db_ram_gb,
            'db_storage_capacity': Businesscase_Queries.db_provisioned_storage,
            'db_utilized_storage': Businesscase_Queries.db_utilized_storage,
            'sourcedbname': Businesscase_Queries.oracle_source_db_name,
            'sourcedbname1': Businesscase_Queries.oracle_source_db_name,
            'schemacomplexity': Businesscase_Queries.schema_complexity,

            '[db_name]': Businesscase_Queries.oracle_source_db_name,
            '[db_version]': Businesscase_Queries.database_version,
            '[server_location]': Businesscase_Queries.database_server_location,

            '[no_of_server]':Businesscase_Queries.no_of_schemas,
            #'oracle_database': Businesscase_Queries.schema_details,
            'CPU': Businesscase_Queries.cpu_usage,
            'SGA': Businesscase_Queries.SGA_PGA,
            'Read IOPS': Businesscase_Queries.Read_IOPS,
            'Write IOPS': Businesscase_Queries.Write_IOPS,
            'Read MB': Businesscase_Queries.Read_Throughput,
            'Write MB': Businesscase_Queries.Write_Throughput,
            'prodoraclecost': Businesscase_Queries.prod_oracle_cost,
            'totaloraclecost': Businesscase_Queries.total_oracle_cost,
            'growthpercentage': Businesscase_Queries.growth_percentage,
            'dbservercount': Businesscase_Queries.db_num_cpu,
            'oraclenoofcores':Businesscase_Queries.db_num_cores,
            'oracleramsize':Businesscase_Queries.db_ram_gb,
            'oraclelicense': Businesscase_Queries.db_LR,
            'license': Businesscase_Queries.Licensing_factor,
            'oracleHA':Businesscase_Queries.env_summary_details_ha,
            'oracleDR':Businesscase_Queries.env_summary_details_dr,
            'oracleDevTest':Businesscase_Queries.env_summary_details_dev_test,
            'oracle_per': Businesscase_Queries.env_summary_details_others,
            'oracle_prod_compute':Businesscase_Queries.prod_cost_details_compute,
            'oracle_prod_refresh':Businesscase_Queries.prod_cost_details_hw_refresh,
            'oracle_prod_storage':Businesscase_Queries.prod_cost_details_storage,
            'oracle_prod_license':Businesscase_Queries.prod_cost_details_license,
            'oracle_prod_network':Businesscase_Queries.prod_cost_details_network,
            'oracle_prod_power': Businesscase_Queries.prod_cost_details_power,
            'oracle_prod_facility': Businesscase_Queries.prod_cost_details_facility,
            'oracle_prod_labor': Businesscase_Queries.prod_cost_details_labor,
            'oracle_env_production': Businesscase_Queries.env_wise_cost_production,
            'oracle_env_HA': Businesscase_Queries.env_wise_cost_ha,
            'oracle_env_DR': Businesscase_Queries.env_wise_cost_dr,
            'oracle_env_DevTest': Businesscase_Queries.env_wise_cost_dev_test,
            'oracle_env_other': Businesscase_Queries.env_wise_cost_other,
            'prodappcost': Businesscase_Queries.prod_app_cost,
            'totalappcost': Businesscase_Queries.prod_total_cost,
            'growthperapp': Businesscase_Queries.growth_percentage_app,

            'app_HA': Businesscase_Queries.env_summary_onpremise_ha,
            'app_DR': Businesscase_Queries.env_summary_onpremise_dr,
            'app_Dev_Test': Businesscase_Queries.env_summary_onpremise_dev_test,
            'app_Others': Businesscase_Queries.env_summary_onpremise_others,
            'app_prod_compute': Businesscase_Queries.production_cost_compute,
            'app_prod_refresh': Businesscase_Queries.production_cost_hw_refresh,
            'app_prod_storage': Businesscase_Queries.production_cost_storage,
            'app_prod_network': Businesscase_Queries.production_cost_network,
            'app_prod_power': Businesscase_Queries.production_cost_power,
            'app_prod_facility': Businesscase_Queries.production_cost_facility,
            'app_prod_labor': Businesscase_Queries.production_cost_facility_labor,
            'app_env_production': Businesscase_Queries.env_wise_cost_onpremise_production,
            'app_env_HA': Businesscase_Queries.env_wise_cost_onpremise_ha,
            'app_env_DR': Businesscase_Queries.env_wise_cost_onpremise_dr,
            'app_env_DevTest': Businesscase_Queries.env_wise_cost_onpremise_dev_test,
            'app_env_other': Businesscase_Queries.env_wise_cost_onpremise_other,
            'target_instance':Businesscase_Queries.target_app_server_details_instance,
            'target_cores':Businesscase_Queries.target_app_server_details_cores,
            'target_ram':Businesscase_Queries.target_app_server_details_ram,
            'target_storage':Businesscase_Queries.target_app_server_details_storage,

            'oracle_db':Businesscase_Queries.source_db_size,
            'db1_or_db': Businesscase_Queries.db1_sr_dbsize,
            'db2_or_db': Businesscase_Queries.db2_sr_dbsize,
            'db3_or_db': Businesscase_Queries.db3_sr_dbsize,
            'oracle_cores':Businesscase_Queries.cores_oracle,
            'db1_cor_or': Businesscase_Queries.db1_cor_or,
            'db2_cor_or': Businesscase_Queries.db2_cor_or,
            'db3_cor_or': Businesscase_Queries.db3_cor_or,
            'oracle_ram':Businesscase_Queries.RAM_oracle,
            'db1_or_ram': Businesscase_Queries.db1_ram_or,
            'db2_or_ram': Businesscase_Queries.db2_ram_or,
            'db3_or_ram': Businesscase_Queries.db3_ram_or,
            'oracle_storage':Businesscase_Queries.oracle_storage,
            'db1_or_storage': Businesscase_Queries.db1_or_storage,
            'db1_or_storage': Businesscase_Queries.db2_or_storage,
            'db1_or_storage': Businesscase_Queries.db3_or_storage,

            'postgres_Tier':Businesscase_Queries.tier_cores_RAM_storage_server_tier,
            'db1_pg_tier': Businesscase_Queries.db1_tier_cores_RAM_storage_server_tier,
            'db2_pg_tier': Businesscase_Queries.db2_tier_cores_RAM_storage_server_tier,
            'db3_pg_tier': Businesscase_Queries.db3_tier_cores_RAM_storage_server_tier,

            'postgres_cores':Businesscase_Queries.tier_cores_RAM_storage_server_core,
            'db1_pg_cor': Businesscase_Queries.db1_tier_cores_RAM_storage_server_core,
            'db2_pg_cor': Businesscase_Queries.db2_tier_cores_RAM_storage_server_core,
            'db3_pg_cor': Businesscase_Queries.db3_tier_cores_RAM_storage_server_core,

            'postgres_ram':Businesscase_Queries.tier_cores_RAM_storage_memory_gb,
            'db1_pg_ram': Businesscase_Queries.db1_tier_cores_RAM_storage_memory_gb,
            'db2_pg_ram': Businesscase_Queries.db2_tier_cores_RAM_storage_memory_gb,
            'db3_pg_ram': Businesscase_Queries.db3_tier_cores_RAM_storage_memory_gb,

            'postgres_storage':Businesscase_Queries.tier_cores_RAM_storage,
            'db1_pg_storage': Businesscase_Queries.db1_tier_cores_RAM_storage,
            'db2_pg_storage': Businesscase_Queries.db1_tier_cores_RAM_storage,
            'db3_pg_storage': Businesscase_Queries.db1_tier_cores_RAM_storage,

            'dbgrowthper':Businesscase_Queries.db_growth_percentage,
            'azuredbcost':Businesscase_Queries.azure_db_cost,
            'appgrowthper':Businesscase_Queries.app_growth_percentage,
            'azureappcost':Businesscase_Queries.azure_app_cost,
            'db_compute':Businesscase_Queries.azure_postgres_db_cost_compute,
            'db_storage':Businesscase_Queries.azure_postgres_db_cost_storage,
            'db_HA':Businesscase_Queries.azure_postgres_db_cost_ha,
            'db_DR':Businesscase_Queries.azure_postgres_db_cost_dr,
            'db_nonprod':Businesscase_Queries.azure_postgres_db_cost_non_prod,
            'app_compute':Businesscase_Queries.azure_application_cost_compute_prod,
            'app_storage':Businesscase_Queries.azure_application_cost_storage_prod,
            'azure_app_HA':Businesscase_Queries.azure_application_cost_ha,
            'azure_app_DR':Businesscase_Queries.azure_application_cost_dr,
            'app_nonprod':Businesscase_Queries.azure_application_cost_non_prod,
            'noofschemas':Businesscase_Queries.num_schema,

            'schemacom':Businesscase_Queries.migration_complexity,
            'schemaconeffort':Businesscase_Queries.schema_eff,
            'cloud_migration_eff':Businesscase_Queries.schema_effort,
            'noofdb':Businesscase_Queries.num_db,
            'utilizedstorage':Businesscase_Queries.DB_utilized_storage,
            'dmcomplexity':Businesscase_Queries.app_cloud_complexity,
            'dmconeffort':Businesscase_Queries.dm_effort,
            'data_migration_eff':Businesscase_Queries.dm_effort,
            'appcomp':Businesscase_Queries.app_sql_complexity,
            'appmigeffort':Businesscase_Queries.app_sql_effort,
            'app_sql_remediation_eff':Businesscase_Queries.app_sql_effort,
            'appcloudcom':Businesscase_Queries.app_cloud_complexity,
            'appcloudmigeff':Businesscase_Queries.app_cloud_effort,
            'schema_conversion_eff':Businesscase_Queries.app_cloud_effort,
            'onboardingeff':Businesscase_Queries.onboarding_effort,
            'targetarcheff':Businesscase_Queries.target_arch_effort,
            'dmeff':Businesscase_Queries.data_migration_planning_effort,
            'uatduration':Businesscase_Queries.uat_duration_week,
            'uateff':Businesscase_Queries.uat_effort,
            'cutovereffort':Businesscase_Queries.cutover_planning_effort,
            'warrantyduration':Businesscase_Queries.warranty_duration_week,
            'warrantyeff':Businesscase_Queries.warranty_effort,
            'cpu_fact': Businesscase_Queries.db_num_cores,
            'noupc': Businesscase_Queries.noupc,
            'nomar': Businesscase_Queries.nomar,
            'noorp': Businesscase_Queries.noorp,
            'noitu': Businesscase_Queries.noitu,
            'noser': Businesscase_Queries.noser,
            'schemaconvper': Businesscase_Queries.schema_conversion_per,

        }
        query_mapping_dmap = {
            'dbloc': Businesscase_Queries.db_loc,
            'numinterfaces': Businesscase_Queries.num_interface,
            'app_overview': Businesscase_Queries.application_description,
            'no_of_interfaces': Businesscase_Queries.no_of_interface,
            'techstack': Businesscase_Queries.tech_stack,
            'Platform_transformation': Businesscase_Queries.platform_transformation,
            'cicd_desc': Businesscase_Queries.cicd,
            'security_desc': Businesscase_Queries.security,
            'cutover_status': Businesscase_Queries.cutOver_options,
            'cutover_time': Businesscase_Queries.cutOver_window,
            'design_docs': Businesscase_Queries.design_doc,
            'no_of_testcases': Businesscase_Queries.test_cases,
            'percentage_testcases_documented': Businesscase_Queries.test_cases_automated,
            'percentage_testcases_automated': Businesscase_Queries.test_cases_documented,
            'code_status': Businesscase_Queries.code,
            'noofservers': Businesscase_Queries.number_of_servers,
            'noofcores': Businesscase_Queries.number_of_cores,
            'sizeofram': Businesscase_Queries.ram_size,
            'storagecapacity': Businesscase_Queries.total_provisioned_storage,
            'app_server_count': Businesscase_Queries.server_count_code,
            'app_no_of_cores': Businesscase_Queries.CPU_cores,
            'app_ram_size': Businesscase_Queries.ram,
            'app_license': Businesscase_Queries.storage,

            #'app_license': Businesscase_Queries.total_provisioned_storage,
            'java_cores': Businesscase_Queries.cores,
            'java_ram': Businesscase_Queries.RAM_proposed_target,
            'java_storage': Businesscase_Queries.storage,
            'java_units': Businesscase_Queries.units,
            'oracle_units': Businesscase_Queries.units,
            'postgers_units': Businesscase_Queries.units,
            'target_units': Businesscase_Queries.units,
            'storage': Businesscase_Queries.ppt_Storage
            # 'tot_files': Businesscase_Queries.total_files,
            # 'loc': Businesscase_Queries.application_LOC,
            # 'scanned': Businesscase_Queries.files_scanned,
            # 'esqls': Businesscase_Queries.embedded_SQLs,
            # 'sqlcon': Businesscase_Queries.SQls_converted,
            # 'conv': Businesscase_Queries.auto_conversion,
            # 'exe_code': Businesscase_Queries.exe_code,
            # 'dead_code': Businesscase_Queries.dead_code
        }

        db_obj.cursor.execute(Businesscase_Queries.fetch_slide_variables)
        variable_names = db_obj.cursor.fetchall()
        #print(source_db_name,"appname")
        if variable_names is not None:
            for variable in variable_names:
                try:
                    if variable[0] in query_mapping.keys():
                        db_obj_.cursor.execute((query_mapping.get(variable[0]).replace('%(?1)s', "'"+app_id+"'").replace('%(?2)s',"'"+app_name+"'").replace('%(?3)s',source_db_name)))
                        variable_data = db_obj_.cursor.fetchall()
                        if variable_data is not None and len(variable_data) > 0:
                            result[variable[0]] = variable_data[0][0]

                            if variable[0] in ['oracle_prod_compute', 'oracle_prod_refresh', 'oracle_prod_storage',
                                               'oracle_prod_license', 'oracle_prod_network', 'oracle_prod_power',
                                               'oracle_prod_facility', 'oracle_prod_labor', 'oracle_env_production',
                                               'oracle_env_HA', 'oracle_env_DR', 'oracle_env_DevTest',
                                               'oracle_env_other', 'db_compute', 'db_storage', 'db_HA', 'db_DR',
                                               'db_nonprod', 'app_compute', 'app_storage', 'azure_app_HA',
                                               'azure_app_DR', 'app_nonprod']:
                                val = f"${variable_data[0][0]}"
                                result[variable[0]] = str(val)

                            if variable[0] in ['schemacomplexity']:
                                if variable_data[0][0] == 'S':
                                    result[variable[0]] = '"' + "Simple" + '"'
                                elif variable_data[0][0] == 'M':
                                    result[variable[0]] = '"' + "Medium" + '"'
                                elif variable_data[0][0] == 'L':
                                    result[variable[0]] = '"' + "Large" + '"'
                                elif variable_data[0][0] == 'XS':
                                    result[variable[0]] = '"' + "Extra Small" + '"'
                                elif variable_data[0][0] == 'XL':
                                    result[variable[0]] = '"' + "Extra Large" + '"'

                        else:
                            result[variable[0]] = ''
                    elif variable[0] in query_mapping_dmap.keys():
                        db_obj.cursor.execute((query_mapping_dmap.get(variable[0]).replace('%(?1)s',
                                                                                       "'" + app_id + "'").replace(
                            '%(?2)s', "'" + app_name + "'").replace('%(?3)s',  source_db_name )))
                        variable_data = db_obj.cursor.fetchall()
                        if variable_data is not None and len(variable_data) > 0 :
                            result[variable[0]] = variable_data[0][0]
                            if variable[0] in ['percentage_testcases_documented', 'percentage_testcases_automated']:
                                val = variable_data[0][0] + "%"
                                result[variable[0]] = str(val)
                        else:
                            result[variable[0]] = ''
                except Exception as e:
                    self.logger.error("Failed to fetch "+variable[0], extra={"data": str(e)})
                    db_obj_.cursor.execute("rollback")
        result = self.slide_5_schema_details(result, source_db_name)
        result = self.slide_14_cost_details(db_obj_, result, app_name, source_db_name)
        result = self.oracle_cost_projection(db_obj,db_obj_, result,app_name)
        result = self.roi_summary(db_obj_, result,app_name)
        result = self.azure_postgres_db_cost(db_obj_, result, app_name, source_db_name)
        result = self.generate_sql_actions(result,db_obj_,app_name)
        result['Date_Created'] = date_created
        #print(result)
        return result

    def generate_sql_actions(self, result_dict,db_obj_,app_name):
        global run_ids
        result = {}
        try:
            run_ids= []
            db_obj_.cursor.execute(Businesscase_Queries.get_source_db, {'?1': app_name})
            get_all_schemas = db_obj_.cursor.fetchall()
            for schema_row in get_all_schemas:
                schema_name = schema_row[0]
                db_obj_.cursor.execute(Businesscase_Queries.get_run_id,{'?1': schema_name})
                run_ids.extend([row[0] for row in db_obj_.cursor.fetchall()])
            total_sql_actions = 0

            storage_objects_total_simple_sql_actions = 0
            storage_objects_total_medium_sql_actions = 0
            storage_objects_total_complex_sql_actions = 0

            code_objects_total_simple_sql_actions = 0
            code_objects_total_medium_sql_actions = 0
            code_objects_total_complex_sql_actions = 0

            prev_object_type = ""
            err_list = list()
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            db_obj_ = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
            db_obj_.db_connect()
            db_obj_.cursor.execute(GeneratePDFData.get_code_objects, {'?1': tuple(run_ids)})
            code_objects = db_obj_.cursor.fetchall()
            code_objects_list = [c[0].lower() for c in code_objects]

            db_obj.db_disconnect()
            db_obj_.db_disconnect()
            object_type_errors = []
            for run_id_ in run_ids:
                db_obj_ = Postgres.PostgresCls(is_oneclick_db=True, schema_name='analytics')
                db_obj_.db_connect()

                tool_type = "ORA2PG"
                report_type = 'assessment'
                query = "SELECT * FROM analytics.db_assessment_report_errors({0},'{1}','{2}','cur_err')"

                query = query.format(run_id_, tool_type, report_type)

                db_obj_.cursor.execute(query)
                cursor_list = db_obj_.cursor.fetchall()[0]

                for c in cursor_list:
                    if c is not None:
                        cursor_name = c
                        break

                cursor = db_obj_.conn.cursor(cursor_factory=psycopg2.extras.NamedTupleCursor, name=cursor_name)
                object_type_errors_ = cursor.fetchall()
                object_type_errors = object_type_errors + object_type_errors_
                db_obj_.db_disconnect()

            main_json_element = {}
            main_json_element['errorData'] = dict()
            main_json_element['errorData']['Storage Objects'] = list()
            main_json_element['errorData']['Code Objects'] = list()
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
                        main_json_element['errorData']['Code Objects'].append(object_error)
                    else:
                        main_json_element['errorData']['Storage Objects'].append(object_error)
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
                if row[5] == 'Simple':
                    if object_type.lower() in code_objects_list:
                        code_objects_total_simple_sql_actions = code_objects_total_simple_sql_actions + int(row[3])
                    else:
                        storage_objects_total_simple_sql_actions = storage_objects_total_simple_sql_actions + int(
                            row[3])
                elif row[5] == 'Medium':
                    if object_type.lower() in code_objects_list:
                        code_objects_total_medium_sql_actions = code_objects_total_medium_sql_actions + int(row[3])
                    else:
                        storage_objects_total_medium_sql_actions = storage_objects_total_medium_sql_actions + int(
                            row[3])
                else:
                    if object_type.lower() in code_objects_list:
                        code_objects_total_complex_sql_actions = code_objects_total_complex_sql_actions + int(row[3])
                    else:
                        storage_objects_total_complex_sql_actions = storage_objects_total_complex_sql_actions + int(
                            row[3])

            total_sql_actions = storage_objects_total_simple_sql_actions + code_objects_total_simple_sql_actions + \
                                storage_objects_total_medium_sql_actions + code_objects_total_medium_sql_actions + \
                                storage_objects_total_complex_sql_actions + code_objects_total_complex_sql_actions
            result['sqlaction'] = total_sql_actions
            result_dict.update(result)
            return result_dict
        except Exception as e:
            self.logger.error("Exception occurred while generating Schema Conversion Summary.",
                              extra={"data": str(e)})
            raise Exception(f"Exception occurred while generating Schema Conversion Summary. - {str(e)}")

    def schema_conversion_estimates(self,dmap_db, oneclick_db, result_dict):
        dmap_db.cursor.execute(PPT_queries.fetch_schema_estimate_variables)
        variable_names = dmap_db.cursor.fetchall()
        single_value_variables = {'oracle_dbs': PPT_queries.oracle_dbs, 'oracle_schemas': PPT_queries.oracle_schemas,
                                  'dmap_person_hours': PPT_queries.dmap_person_hours, 'dmap_automated_percent': PPT_queries.dmap_automated_percent}
        if variable_names is not None:
            for variable in variable_names:
                try:
                    if variable[0] in single_value_variables.keys():
                        oneclick_db.cursor.execute(single_value_variables.get(variable[0]))
                        var_data = oneclick_db.cursor.fetchall()
                        if var_data is not None and variable[0] not in result_dict.keys():
                            result_dict[variable[0]] = var_data[0][0]

                except Exception as e:
                    self.logger.error("Failed to fetch " + variable[0], extra={"data": str(e)})
                    oneclick_db.cursor.execute("rollback")
                    if variable[0] not in result_dict.keys():
                        result_dict[variable[0]] = ''
        if result_dict['dmap_automated_percent']:
            automated_percent = result_dict['dmap_automated_percent'].rpartition('%')[0]
            result_dict['dmap_partially_converted_percent'] = str(100 - int(automated_percent)) + '%'
        # Populating Oracle Database Schema Complexity Criterion values
        try:
            oneclick_db.cursor.execute(PPT_queries.oracle_database_schema_complexity_criterion)
            complexity_values = oneclick_db.cursor.fetchall()
            if complexity_values is not None:
                for complexity in complexity_values:
                    if str(complexity[0]).lower() == 'xxs':
                        result_dict['Xxs_c_tbls'] = '<'+str(complexity[1]).split('-')[1]
                        result_dict['Xxs_c_obj'] = '<'+str(complexity[2]).split('-')[1]
                        result_dict['Xxs_dtypes'] = '0' if str(complexity[3]).split('-')[1] == ' 0' else '<'+str(complexity[3]).split('-')[1]
                    elif str(complexity[0]).lower() == 'xs':
                        result_dict['Xs_c_tbls'] = '<'+str(complexity[1]).split('-')[1]
                        result_dict['Xs_c_obj'] = '<'+str(complexity[2]).split('-')[1]
                        result_dict['Xs_dtypes'] = '<'+str(complexity[3]).split('-')[1]
                    elif str(complexity[0]).lower() == 's':
                        result_dict['S_c_tbls'] = '<'+str(complexity[1]).split('-')[1]
                        result_dict['S_c_obj'] ='<'+str(complexity[2]).split('-')[1]
                        result_dict['S_dtypes'] = '<'+str(complexity[3]).split('-')[1]
                    elif str(complexity[0]).lower() == 'm':
                        result_dict['M_c_tbls'] = '<'+str(complexity[1]).split('-')[1]
                        result_dict['M_c_obj'] = '<'+str(complexity[2]).split('-')[1]
                        result_dict['M_dtypes'] = '<'+str(complexity[3]).split('-')[1]
                    elif str(complexity[0]).lower() == 'c':
                        result_dict['C_c_tbls'] = '<'+str(complexity[1]).split('-')[1]
                        result_dict['C_c_obj'] = '<'+str(complexity[2]).split('-')[1]
                        result_dict['C_dtypes'] = '<'+str(complexity[3]).split('-')[1]
                    elif str(complexity[0]).lower() == 'vc':
                        result_dict['Vc_c_tbls'] = '<'+str(complexity[1]).split('-')[1]
                        result_dict['Vc_c_obj'] = '<'+str(complexity[2]).split('-')[1]
                        result_dict['Vc_dtypes'] = '<'+str(complexity[3]).split('-')[1]
        except Exception as e:
            self.logger.error("Failed to fetch Schema Complexity Criterion", extra={"data": str(e)})
            oneclick_db.cursor.execute("rollback")

        try:
            oneclick_db.cursor.execute(PPT_queries.assessment_summary_data)
            summary = oneclick_db.cursor.fetchall()
            if summary is not None:
                for data in summary:
                    if str(data[1]).lower() == 'xxs':
                        result_dict['Xxs_dbs'] = data[0]
                        result_dict['Xxs_sms'] = data[2]
                        result_dict['Xxs_loc'] = data[3]
                        result_dict['Xxs_tbls'] = data[4]
                        result_dict['Xxs_obj'] = data[5]
                        result_dict['Xxs_lobj'] = data[6]
                        result_dict['Xxs_ph'] = data[7]
                    elif str(data[1]).lower() == 'xs':
                        result_dict['Xs_dbs'] = data[0]
                        result_dict['Xs_sms'] = data[2]
                        result_dict['Xs_loc'] = data[3]
                        result_dict['Xs_tbls'] = data[4]
                        result_dict['Xs_obj'] = data[5]
                        result_dict['Xs_lobj'] = data[6]
                        result_dict['Xs_ph'] = data[7]
                    elif str(data[1]).lower() == 's':
                        result_dict['S_dbs'] = data[0]
                        result_dict['S_sms'] = data[2]
                        result_dict['S_loc'] = data[3]
                        result_dict['S_tbls'] = data[4]
                        result_dict['S_obj'] = data[5]
                        result_dict['S_lobj'] = data[6]
                        result_dict['S_ph'] = data[7]
                    elif str(data[1]).lower() == 'm':
                        result_dict['M_dbs'] = data[0]
                        result_dict['M_sms'] = data[2]
                        result_dict['M_loc'] = data[3]
                        result_dict['M_tbls'] = data[4]
                        result_dict['M_obj'] = data[5]
                        result_dict['M_lobj'] = data[6]
                        result_dict['M_ph'] = data[7]
                    elif str(data[1]).lower() == 'c':
                        result_dict['C_dbs'] = data[0]
                        result_dict['C_sms'] = data[2]
                        result_dict['C_loc'] = data[3]
                        result_dict['C_tbls'] = data[4]
                        result_dict['C_obj'] = data[5]
                        result_dict['C_lobj'] = data[6]
                        result_dict['C_ph'] = data[7]
                    elif str(data[1]).lower() == 'vc':
                        result_dict['Vc_dbs'] = data[0]
                        result_dict['Vc_sms'] = data[2]
                        result_dict['Vc_loc'] = data[3]
                        result_dict['Vc_tbls'] = data[4]
                        result_dict['Vc_obj'] = data[5]
                        result_dict['Vc_lobj'] = data[6]
                        result_dict['Vc_ph'] = data[7]
        except Exception as e:
            self.logger.error("Failed to fetch Schema assessment summary Criterion", extra={"data": str(e)})
            oneclick_db.cursor.execute("rollback")

        try:
            oneclick_db.cursor.execute(PPT_queries.schema_conversion_effort_summary)
            schema_conversion_effort_summary_data = oneclick_db.cursor.fetchall()
            schema_conversion_effort_summary_chart_data = []
            if schema_conversion_effort_summary_data:
                schema_conversion_effort_summary_chart_data.append(int(schema_conversion_effort_summary_data[0][0]))
                schema_conversion_effort_summary_chart_data.append(int(schema_conversion_effort_summary_data[0][1]))
                schema_conversion_effort_summary_chart_data.append(int(schema_conversion_effort_summary_data[0][2]))
            else:
                schema_conversion_effort_summary_chart_data.append(0)
                schema_conversion_effort_summary_chart_data.append(0)
                schema_conversion_effort_summary_chart_data.append(0)

            result_dict['Schema Conversion'] = {"categories": ['DMAP', 'Ora2PG', 'Manually'],
                                                "series": tuple(schema_conversion_effort_summary_chart_data),
                                                "series_name": "Schema Conversion"}

        except Exception as e:
            oneclick_db.cursor.execute("rollback")

        return result_dict


    def data_migration_estimates(self,dmap_db, oneclick_db, result_dict):
        try:
            dmap_db.cursor.execute(PPT_queries.fetch_db_migration_estimate_variables)
            variable_names = dmap_db.cursor.fetchall()
            single_value_variables = {'oracle_dbs': PPT_queries.oracle_dbs, 'oracle_schemas': PPT_queries.oracle_schemas,
                                      'azure_non_prod_dmap_hours': PPT_queries.azure_non_prod_dmap_hours}
            if variable_names is not None:
                for variable in variable_names:
                    try:
                        if variable[0] in single_value_variables.keys():
                            oneclick_db.cursor.execute(single_value_variables.get(variable[0]))
                            var_data = oneclick_db.cursor.fetchall()
                            if var_data is not None:
                                if variable[0] not in result_dict.keys():
                                    if variable[0] == 'azure_non_prod_dmap_hours':
                                        result_dict[variable[0]] = round(var_data[0][0], 0)
                                    else:
                                        result_dict[variable[0]] = var_data[0][0]
                            else:
                                if variable[0] not in result_dict.keys():
                                    result_dict[variable[0]] = ''
                    except Exception as e:
                        oneclick_db.cursor.execute("rollback")
                        if variable[0] not in result_dict.keys():
                            result_dict[variable[0]] = ''
                if result_dict.get('azure_non_prod_dmap_hours'):
                    oneclick_db.cursor.execute(PPT_queries.get_db_complexity_total)
                    db_total = oneclick_db.cursor.fetchall()
                    result_dict['average_effort_per_db'] = round(result_dict['azure_non_prod_dmap_hours']/int(db_total[0][0]), 0)
                    oneclick_db.cursor.execute(PPT_queries.get_db_schema_complexity_total)
                    db_schema_total = oneclick_db.cursor.fetchall()
                    result_dict['average_effort_per_schema'] = round(result_dict['azure_non_prod_dmap_hours']/int(db_schema_total[0][0]), 0)
                # PopulatingDatabase Db Size  Criterion values
                try:
                    oneclick_db.cursor.execute(PPT_queries.db_migration_row1)
                    db_size = oneclick_db.cursor.fetchall()
                    if db_size is not None:
                        for size in db_size:
                            if size[0].lower() == 'xxs':
                                result_dict['Xxs_dbsize'] = '<'+str(size[1]) if size[1] else ''
                            elif size[0].lower() == 'xs':
                                result_dict['Xs_dbsize'] = '<'+str(size[1]) if size[1] else ''
                            elif size[0].lower() == 's':
                                result_dict['S_dbsize'] = '<'+str(size[1]) if size[1] else ''
                            elif size[0].lower() == 'm':
                                result_dict['M_dbsize'] = '<'+str(size[1]) if size[1] else ''
                            elif size[0].lower() == 'c':
                                result_dict['C_dbsize'] = '<'+str(size[1]) if size[1] else ''
                            elif size[0].lower() == 'vc':
                                result_dict['Vc_dbsize'] = '<'+str(size[1]) if size[1] else ''
                except Exception as e:
                    self.logger.error("Failed to fetch Db size Criterion", extra={"data": str(e)})
                    oneclick_db.cursor.execute("rollback")


                try:
                    oneclick_db.cursor.execute(PPT_queries.db_migration_row2)
                    dbs = oneclick_db.cursor.fetchall()
                    if dbs is not None:
                        for db in dbs:
                            if db[0].lower() == 'xxs':
                                result_dict['Xxs_cdbs'] = db[1] if db[1] else ''
                            elif db[0].lower() == 'xs':
                                result_dict['Xs_cdbs'] = db[1] if db[1] else ''
                            elif db[0].lower() == 's':
                                result_dict['S_cdbs'] = db[1] if db[1] else ''
                            elif db[0].lower() == 'm':
                                result_dict['M_cdbs'] = db[1] if db[1] else ''
                            elif db[0].lower() == 'c':
                                result_dict['C_cdbs'] = db[1] if db[1] else ''
                            elif db[0].lower() == 'vc':
                                result_dict['Vc_cdbs'] = db[1] if db[1] else ''
                except Exception as error:
                    self.logger.error("Failed to fetch Db's against size Criterion", extra={"data": str(error)})
                    oneclick_db.cursor.execute("rollback")

                try:
                    oneclick_db.cursor.execute(PPT_queries.db_migration_row3)
                    apps = oneclick_db.cursor.fetchall()
                    if apps is not None:
                        for size in apps:
                            if size[0].lower() == 'xxs':
                                result_dict['Xxs_apps'] = size[1] if size[1] else ''
                            elif size[0].lower() == 'xs':
                                result_dict['Xs_apps'] = size[1] if size[1] else ''
                            elif size[0].lower() == 's':
                                result_dict['S_apps'] = size[1] if size[1] else ''
                            elif size[0].lower() == 'm':
                                result_dict['M_apps'] = size[1] if size[1] else ''
                            elif size[0].lower() == 'c':
                                result_dict['C_apps'] = size[1] if size[1] else ''
                            elif size[0].lower() == 'vc':
                                result_dict['Vc_apps'] = size[1] if size[1] else ''
                except Exception as e:
                    self.logger.error("Failed to fetch apps against db size Criterion", extra={"data": str(e)})
                    oneclick_db.cursor.execute("rollback")

                try:
                    oneclick_db.cursor.execute(PPT_queries.effort_table)
                    migration_efforts = oneclick_db.cursor.fetchall()
                    if migration_efforts is not None:
                        for effort in migration_efforts:
                            if str(effort[0]).lower() == 'xxs':
                                result_dict['Xxs_ILoad'] = effort[1] if effort[1] else ''
                                result_dict['Xxs_EPE'] = effort[2] if effort[2] else ''
                                result_dict['Xxs_vds'] = effort[3] if effort[3] else ''
                                result_dict['Xxs_UT'] = effort[4] if effort[4] else ''
                                result_dict['Xxs_ST'] = effort[5] if effort[5] else ''
                                result_dict['Xxs_effort'] = effort[6] if effort[6] else ''
                            elif str(effort[0]).lower() == 'xs':
                                result_dict['Xs_ILoad'] = effort[1] if effort[1] else ''
                                result_dict['Xs_EPE'] = effort[2] if effort[2] else ''
                                result_dict['Xs_vds'] = effort[3] if effort[3] else ''
                                result_dict['Xs_UT'] = effort[4] if effort[4] else ''
                                result_dict['Xs_ST'] = effort[5] if effort[5] else ''
                                result_dict['Xs_effort'] = effort[6] if effort[6] else ''
                            elif str(effort[0]).lower() == 's':
                                result_dict['S_ILoad'] = effort[1] if effort[1] else ''
                                result_dict['S_EPE'] = effort[2] if effort[2] else ''
                                result_dict['S_vds'] = effort[3] if effort[3] else ''
                                result_dict['S_UT'] = effort[4] if effort[4] else ''
                                result_dict['S_ST'] = effort[5] if effort[5] else ''
                                result_dict['S_effort'] = effort[6] if effort[6] else ''
                            elif str(effort[0]).lower() == 'm':
                                result_dict['M_ILoad'] = effort[1] if effort[1] else ''
                                result_dict['M_EPE'] = effort[2] if effort[2] else ''
                                result_dict['M_vds'] = effort[3] if effort[3] else ''
                                result_dict['M_UT'] = effort[4] if effort[4] else ''
                                result_dict['M_ST'] = effort[5] if effort[5] else ''
                                result_dict['M_effort'] = effort[6] if effort[6] else ''
                            elif str(effort[0]).lower() == 'c':
                                result_dict['C_ILoad'] = effort[1] if effort[1] else ''
                                result_dict['C_EPE'] = effort[2] if effort[2] else ''
                                result_dict['C_vds'] = effort[3] if effort[3] else ''
                                result_dict['C_UT'] = effort[4] if effort[4] else ''
                                result_dict['C_ST'] = effort[5] if effort[5] else ''
                                result_dict['C_effort'] = effort[6] if effort[6] else ''
                            elif str(effort[0]).lower() == 'vc':
                                result_dict['Vc_ILoad'] = effort[1] if effort[1] else ''
                                result_dict['Vc_EPE'] = effort[2] if effort[2] else ''
                                result_dict['Vc_vds'] = effort[3] if effort[3] else ''
                                result_dict['Vc_UT'] = effort[4] if effort[4] else ''
                                result_dict['Vc_ST'] = effort[5] if effort[5] else ''
                                result_dict['Vc_effort'] = effort[6] if effort[6] else ''
                except Exception as error:
                    self.logger.error("Failed to fetch Db migration effort table data", extra={"data": str(error)})
                    oneclick_db.cursor.execute("rollback")

        except Exception as e:
            self.logger.error("Failed to populate Db migration data", extra={"data": str(e)})
            oneclick_db.cursor.execute("rollback")
        return result_dict


    def application_remediation_estimates(self,oneclick_db, result_dict):
        single_value_entries = {'apps': PPT_queries.apps, 'person_hours_to_azure_postgres_db': PPT_queries.person_hours_to_azure_postgres_db}

        for entry in single_value_entries.keys():
            try:
                oneclick_db.cursor.execute(single_value_entries.get(entry))
                values = oneclick_db.cursor.fetchall()
                if values is not None:
                    if entry not in result_dict.keys():
                        result_dict[entry] = values[0][0]
                else:
                    result_dict[entry] = ''
            except Exception as e:
                self.logger.error("Exception occurred while fetching "+entry, extra={"data": str(e)})
                oneclick_db.cursor.execute("rollback")

        try:
            oneclick_db.cursor.execute(PPT_queries.application_remediation_estimates_row1)
            details = oneclick_db.cursor.fetchall()
            if details is not None:
                for data in details:
                    value = ''
                    if data[1]:
                        value = str(data[1]).replace('.0', '') if '.0' in str(data[1]) else data[1]

                    if str(data[0]).lower() == 'xxs':
                        result_dict['Xxs_CC_sql'] = '<'+str(value).split('-')[1]
                    elif str(data[0]).lower() == 'xs':
                        result_dict['Xs_CC_sql'] = '<'+str(value).split('-')[1]
                    elif str(data[0]).lower() == 's':
                        result_dict['S_CC_sql'] = '<'+str(value).split('-')[1]
                    elif str(data[0]).lower() == 'm':
                        result_dict['M_CC_sql'] = '<'+str(value).split('-')[1]
                    elif str(data[0]).lower() == 'c':
                        result_dict['C_CC_sql'] = '<'+str(value).split('-')[1]
                    elif str(data[0]).lower() == 'vc':
                        result_dict['Vc_CC_sql'] = '<'+str(value).split('-')[1]
        except Exception as e:
            self.logger.error("Exception occurred while fetching SQL line data" , extra={"data": str(e)})
            oneclick_db.cursor.execute("rollback")

        try:
            oneclick_db.cursor.execute(PPT_queries.application_remediation_estimates_row2)
            applications = oneclick_db.cursor.fetchall()
            if applications is not None:
                for app in applications:
                    if str(app[0]).lower() == "xxs":
                        result_dict["Xxs_appls"] = app[1]
                    elif str(app[0]).lower() == "xs":
                        result_dict["Xs_appls"] = app[1]
                    elif str(app[0]).lower() == "s":
                        result_dict["S_appls"] = app[1]
                    elif str(app[0]).lower() == "m":
                        result_dict["M_appls"] = app[1]
                    elif str(app[0]).lower() == "c":
                        result_dict["C_appls"] = app[1]
                    elif str(app[0]).lower() == "vc":
                        result_dict["Vc_appls"] = app[1]
        except Exception as e:
            self.logger.error("Exception occurred while fetching applications against sql lines", extra={"data": str(e)})
            oneclick_db.cursor.execute("rollback")

        try:
            oneclick_db.cursor.execute(PPT_queries.application_remediation_estimates_row3)
            apps = oneclick_db.cursor.fetchall()
            if apps is not None:
                for app in apps:
                    if str(app[0]).lower() == "xxs":
                        result_dict["Xxs_sql_ac"] = app[1]
                    elif str(app[0]).lower() == "xs":
                        result_dict["Xs_sql_ac"] = app[1]
                    elif str(app[0]).lower() == "s":
                        result_dict["S_sql_ac"] = app[1]
                    elif str(app[0]).lower() == "m":
                        result_dict["M_sql_ac"] = app[1]
                    elif str(app[0]).lower() == "c":
                        result_dict["C_sql_ac"] = app[1]
                    elif str(app[0]).lower() == "vc":
                        result_dict["Vc_sql_ac"] = app[1]
        except Exception as e:
            self.logger.error("Exception occurred while fetching applications against sql lines", extra={"data": str(e)})
            oneclick_db.cursor.execute("rollback")

        try:
            oneclick_db.cursor.execute(PPT_queries.application_remediation_effort)
            efforts = oneclick_db.cursor.fetchall()
            if efforts is not None:
                for effort in efforts:
                    if str(effort[0]).lower() == "xxs":
                        result_dict["Xxs_SOK"] = effort[1]
                        result_dict["Xxs_rem_sql"] = effort[2]
                        result_dict["Xxs_SOT"] = effort[3]
                        result_dict["Xxs_CI"] = effort[4]
                        result_dict["Xxs_EA"] = effort[5]
                    elif str(effort[0]).lower() == "xs":
                        result_dict["Xs_SOK"] = effort[1]
                        result_dict["Xs_rem_sql"] = effort[2]
                        result_dict["Xs_SOT"] = effort[3]
                        result_dict["Xs_CI"] = effort[4]
                        result_dict["Xs_EA"] = effort[5]
                    elif str(effort[0]).lower() == "s":
                        result_dict["S_SOK"] = effort[1]
                        result_dict["S_rem_sql"] = effort[2]
                        result_dict["S_SOT"] = effort[3]
                        result_dict["S_CI"] = effort[4]
                        result_dict["S_EA"] = effort[5]
                    elif str(effort[0]).lower() == "m":
                        result_dict["M_SOK"] = effort[1]
                        result_dict["M_rem_sql"] = effort[2]
                        result_dict["M_SOT"] = effort[3]
                        result_dict["M_CI"] = effort[4]
                        result_dict["M_EA"] = effort[5]
                    elif str(effort[0]).lower() == "c":
                        result_dict["C_SOK"] = effort[1]
                        result_dict["C_rem_sql"] = effort[2]
                        result_dict["C_SOT"] = effort[3]
                        result_dict["C_CI"] = effort[4]
                        result_dict["C_EA"] = effort[5]
                    elif str(effort[0]).lower() == "vc":
                        result_dict["Vc_SOK"] = effort[1]
                        result_dict["Vc_rem_sql"] = effort[2]
                        result_dict["Vc_SOT"] = effort[3]
                        result_dict["Vc_CI"] = effort[4]
                        result_dict["Vc_EA"] = effort[5]

        except Exception as e:
            self.logger.error("Exception occurred while fetching application remediation efforts", extra={"data": str(e)})
            oneclick_db.cursor.execute("rollback")

        return result_dict


    def application_cloud_migration(self,oneclick_db, result_dict):

        single_value_entries = {'apps': PPT_queries.apps,
                                'person_hours_to_azure_cloud': PPT_queries.person_hours_to_azure_cloud}

        for entry in single_value_entries.keys():
            try:
                oneclick_db.cursor.execute(single_value_entries.get(entry))
                values = oneclick_db.cursor.fetchall()
                if values is not None:
                    if entry not in result_dict.keys():
                        result_dict[entry] = values[0][0]
                else:
                    result_dict[entry] = ''
            except Exception as e:
                oneclick_db.cursor.execute("rollback")
                self.logger.error("Exception occurred while fetching " + entry, extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.app_cloud_migration_row1)
            locs = oneclick_db.cursor.fetchall()
            if locs is not None:
                for app in locs:
                    if str(app[0]).lower() == "xxs":
                        result_dict["Xxs_cc_LOC"] = '<'+str(app[1]).split('to')[1]
                    elif str(app[0]).lower() == "xs":
                        result_dict["Xs_cc_LOC"] = '<'+str(app[1]).split('to')[1]
                    elif str(app[0]).lower() == "s":
                        result_dict["S_cc_LOC"] = '<'+str(app[1]).split('to')[1]
                    elif str(app[0]).lower() == "m":
                        result_dict["M_cc_LOC"] = '<'+str(app[1]).split('to')[1]
                    elif str(app[0]).lower() == "c":
                        result_dict["C_cc_LOC"] = '<'+str(app[1]).split('to')[1]
                    elif str(app[0]).lower() == "vc":
                        result_dict["Vc_cc_LOC"] = '<'+str(app[1]).split('to')[1]
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while fetching LOC criterion", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.app_cloud_migration_row2)
            applications = oneclick_db.cursor.fetchall()
            for app in applications:
                if str(app[0]).lower() == "xxs":
                    result_dict["Xxs_cappls"] = app[1]
                elif str(app[0]).lower() == "xs":
                    result_dict["Xs_cappls"] = app[1]
                elif str(app[0]).lower() == "s":
                    result_dict["S_cappls"] = app[1]
                elif str(app[0]).lower() == "m":
                    result_dict["M_cappls"] = app[1]
                elif str(app[0]).lower() == "c":
                    result_dict["C_cappls"] = app[1]
                elif str(app[0]).lower() == "vc":
                    result_dict["Vc_cappls"] = app[1]
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while fetching applications against LOC", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.app_cloud_migration_effort)
            efforts = oneclick_db.cursor.fetchall()
            if efforts is not None:
                for app in efforts:
                    if str(app[0]).lower() == "xxs":
                        result_dict["Xxs_CA"] = app[1]
                        result_dict["Xxs_CC"] = app[2]
                        result_dict["Xxs_CICD"] = app[3]
                        result_dict["Xxs_STA"] = app[4]
                        result_dict["Xxs_C_EA"] = app[5]
                    elif str(app[0]).lower() == "xs":
                        result_dict["Xs_CA"] = app[1]
                        result_dict["Xs_CC"] = app[2]
                        result_dict["Xs_CICD"] = app[3]
                        result_dict["Xs_STA"] = app[4]
                        result_dict["Xs_C_EA"] = app[5]
                    elif str(app[0]).lower() == "s":
                        result_dict["S_CA"] = app[1]
                        result_dict["S_CC"] = app[2]
                        result_dict["S_CICD"] = app[3]
                        result_dict["S_STA"] = app[4]
                        result_dict["S_C_EA"] = app[5]
                    elif str(app[0]).lower() == "m":
                        result_dict["M_CA"] = app[1]
                        result_dict["M_CC"] = app[2]
                        result_dict["M_CICD"] = app[3]
                        result_dict["M_STA"] = app[4]
                        result_dict["M_C_EA"] = app[5]
                    elif str(app[0]).lower() == "c":
                        result_dict["C_CA"] = app[1]
                        result_dict["C_CC"] = app[2]
                        result_dict["C_CICD"] = app[3]
                        result_dict["C_STA"] = app[4]
                        result_dict["C_C_EA"] = app[5]
                    elif str(app[0]).lower() == "vc":
                        result_dict["Vc_CA"] = app[1]
                        result_dict["Vc_CC"] = app[2]
                        result_dict["Vc_CICD"] = app[3]
                        result_dict["Vc_STA"] = app[4]
                        result_dict["Vc_C_EA"] = app[5]

        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while fetching application cloud complexity efforts", extra={"data": str(e)})
        return result_dict


    def oracle_cost_projection(self,dmap_db, oneclick_db, result_dict,app_name):
        mapping_fields = {'db_env_cost': Businesscase_Queries.total_cost_of_production, 'est_cost': Businesscase_Queries.all_environments_cost,
                          'db_server_count': Businesscase_Queries.orcl_svr_count, 'processor': Businesscase_Queries.total_cpu, 'total_cores': Businesscase_Queries.total_cpu_cores,
                          'app_count': Businesscase_Queries.svr_count,
                          'ram': Businesscase_Queries.total_cpu,
                          'cpu_cores': Businesscase_Queries.total_cpu_cores}

        for entry in mapping_fields.keys():
            dmap_query = ['storage']
            try:
                if entry not in dmap_query:
                    oneclick_db.cursor.execute(mapping_fields.get(entry))
                    values = oneclick_db.cursor.fetchall()
                    if values:
                        if entry not in result_dict.keys():
                            if entry in ['db_env_cost', 'est_cost']:
                                result_dict[entry] = self.currencysymbol+str("{:,}".format(values[0][0])) if values[0][0] else ''
                            else:
                                result_dict[entry] = values[0][0]
                    else:
                        result_dict[entry] = ''
                elif entry:
                    dmap_db.cursor.execute(mapping_fields[entry])
                    values_ = dmap_db.cursor.fetchall()
                    result_dict[entry] = values_[0][0]
            except Exception as e:
                oneclick_db.cursor.execute("rollback")
                self.logger.error("Exception occurred while fetching " + entry, extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(Businesscase_Queries.env_summary)
            server = oneclick_db.cursor.fetchall()
            if server:
                result_dict['oHA'] = str("{:,}".format(server[0][0]))+'%' if server[0][0] else '0%'
                result_dict['oDR'] = str("{:,}".format(server[0][1]))+'%' if server[0][1] else '0%'
                result_dict['oDev_Test'] = str("{:,}".format(server[0][2]))+'%' if server[0][2] else '0%'
                result_dict['orcl_per'] = str("{:,}".format(server[0][3]))+'%' if server[0][3] else '0%'
                print(result_dict['orcl_per'], 'result_dict[orcl_per]')
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating environment summary data.", extra={"data": str(e)})


        try:
            oneclick_db.cursor.execute(Businesscase_Queries.server_hw)
            servers = oneclick_db.cursor.fetchall()
            if servers is not None:
                for server in servers:
                    result_dict['[1_SHW]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['[2_SHW]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['[3_SHW]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['[4_SHW]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['[5_SHW]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['[T_SHW]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
                    print(result_dict)
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating sever hw data.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(Businesscase_Queries.hardware_refresh)
            servers = oneclick_db.cursor.fetchall()
            if len(servers):
                    result_dict['[mg_y1]'] = self.currencysymbol+str("{:,}".format(round(servers[0][0]))) if servers[0][0] else '$0'
                    result_dict['[mg_y2]'] = self.currencysymbol+str("{:,}".format(round(servers[0][1]))) if servers[0][1] else '$0'
                    result_dict['[mg_y3]'] = self.currencysymbol+str("{:,}".format(round(servers[0][2]))) if servers[0][2] else '$0'
                    result_dict['[mg_y4]'] = self.currencysymbol+str("{:,}".format(round(servers[0][3]))) if servers[0][3] else '$0'
                    result_dict['[mg_y5]'] = self.currencysymbol+str("{:,}".format(round(servers[0][4]))) if servers[0][4] else '$0'
                    result_dict['[tot_mg]'] = self.currencysymbol+str("{:,}".format(round(servers[0][5]))) if servers[0][5] else '$0'

        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating sever hardware refresh data.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(Businesscase_Queries.storage_maintenance_growth)
            storages = oneclick_db.cursor.fetchall()
            if storages is not None:
                for server in storages:
                    result_dict['[sm_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['[sm_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['[sm_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['[sm_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['[sm_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['[tot_sm]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating Storage cost data.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(Businesscase_Queries.db_license_support)
            licenses = oneclick_db.cursor.fetchall()
            if licenses is not None:
                for server in licenses:
                    result_dict['[dl_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['[dl_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['[dl_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['[dl_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['[dl_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['[tot_dl]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating db license data.", extra={"data": str(e)})

        try:
            # Network maintenance cost
            oneclick_db.cursor.execute(Businesscase_Queries.nw_hw_maintenance)
            networks = oneclick_db.cursor.fetchall()
            if networks is not None:
                for server in networks:
                    result_dict['[nm_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['[nm_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['[nm_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['[nm_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['[nm_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['[tot_nm]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating network maintenance cost.", extra={"data": str(e)})

        try:
            # Power cost
            oneclick_db.cursor.execute(Businesscase_Queries.power_cost)
            power_dtls = oneclick_db.cursor.fetchall()
            if power_dtls is not None:
                for server in power_dtls:
                    result_dict['[pow_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['[pow_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['[pow_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['[pow_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['[pow_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['[tot_pow]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating Power maintenance cost.", extra={"data": str(e)})

        try:
            # Facilitate & Data center cost
            oneclick_db.cursor.execute(Businesscase_Queries.facilitate_datacenter_cost)
            cost_dtls = oneclick_db.cursor.fetchall()
            if cost_dtls is not None:
                for server in cost_dtls:
                    result_dict['[fac_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['[fac_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['[fac_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['[fac_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['[fac_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['[tot_fac]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating data center facility cost.", extra={"data": str(e)})

        try:
            # Server Administration labor cost
            oneclick_db.cursor.execute(Businesscase_Queries.administration_labour)
            admin_labour_cost = oneclick_db.cursor.fetchall()
            if admin_labour_cost is not None:
                for server in admin_labour_cost:
                    result_dict['[ser_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['[ser_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['[ser_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['[ser_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['[ser_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['[tot_ser]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating server administration labour cost.", extra={"data": str(e)})

        try:
            # Production cost
            oneclick_db.cursor.execute(Businesscase_Queries.production_cost)
            prod_cost = oneclick_db.cursor.fetchall()
            if prod_cost is not None:
                for server in prod_cost:
                    result_dict['[total_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else '0'
                    result_dict['[total_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else '0'
                    result_dict['[total_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else '0'
                    result_dict['[total_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else '0'
                    result_dict['[total_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else '0'
                    result_dict['[grand_total]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else '0'
                    result_dict['[prod_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else '0'
                    result_dict['[prod_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else '0'
                    result_dict['[prod_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else '0'
                    result_dict['[prod_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else '0'
                    result_dict['[prod_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else '0'
                    result_dict['[tot_prod]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else '0'
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating production cost.", extra={"data": str(e)})

        try:
            # High Availability
            oneclick_db.cursor.execute(Businesscase_Queries.ha)
            ha = oneclick_db.cursor.fetchall()
            if ha is not None:
                for server in ha:
                    result_dict['[ha_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['[ha_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['[ha_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['[ha_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['[ha_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['[tot_ha]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating HA details.", extra={"data": str(e)})

        try:
            # Disaster Recovery Cost
            oneclick_db.cursor.execute(Businesscase_Queries.dr_cost)
            dr_cost = oneclick_db.cursor.fetchall()
            if dr_cost is not None:
                for server in dr_cost:
                    result_dict['[dr_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['[dr_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['[dr_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['[dr_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['[dr_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['[tot_dr]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating disaster recovery cost.", extra={"data": str(e)})

        try:
            # Dev test Cost
            oneclick_db.cursor.execute(Businesscase_Queries.dev_test_cost)
            dev_cost = oneclick_db.cursor.fetchall()
            if dev_cost is not None:
                for server in dev_cost:
                    result_dict['[drv_test_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['[drv_test_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['[drv_test_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['[drv_test_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['[drv_test_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['[tot_test]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating dev & test cost.", extra={"data": str(e)})

        try:
            # Other Cost
            oneclick_db.cursor.execute(Businesscase_Queries.other_costs)
            other_costs = oneclick_db.cursor.fetchall()
            if other_costs is not None:
                for server in other_costs:
                    result_dict['[other_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['[other_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['[other_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['[other_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['[other_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['[tot_other]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating other cost details.", extra={"data": str(e)})

        try:
            # Total Cost
            oneclick_db.cursor.execute(Businesscase_Queries.total_costs)
            total_costs = oneclick_db.cursor.fetchall()
            if total_costs is not None:
                for server in total_costs:
                    result_dict['[tot_y1]'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['[tot_y2]'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['[tot_y3]'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['[tot_y4]'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['[tot_y5]'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['[grand_tot]'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_server_hw
            oneclick_db.cursor.execute(Businesscase_Queries.app_server_hw)
            app_server_hw = oneclick_db.cursor.fetchall()
            if app_server_hw is not None:
                for server in app_server_hw:
                    result_dict['[1_ASHW]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[2_ASHW]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[3_ASHW]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[4_ASHW]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[5_ASHW]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[T_ASHW]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_hardware_refresh
            oneclick_db.cursor.execute(Businesscase_Queries.app_hardware_refresh)
            app_hardware_refresh = oneclick_db.cursor.fetchall()
            if app_hardware_refresh is not None:
                for server in app_hardware_refresh:
                    result_dict['[Ahr_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[Ahr_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[Ahr_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[Ahr_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[Ahr_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[tot_AHR]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_storage_maintenance_growth
            oneclick_db.cursor.execute(Businesscase_Queries.app_storage_maintenance_growth)
            app_storage_maintenance_growth = oneclick_db.cursor.fetchall()
            if app_storage_maintenance_growth is not None:
                for server in app_storage_maintenance_growth:
                    result_dict['[Asm_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[Asm_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[Asm_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[Asm_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[Asm_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[tot_Asm]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_nw_hw_maintenance
            oneclick_db.cursor.execute(Businesscase_Queries.app_nw_hw_maintenance)
            app_nw_hw_maintenance = oneclick_db.cursor.fetchall()
            if app_nw_hw_maintenance is not None:
                for server in app_nw_hw_maintenance:
                    result_dict['[Anm_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[Anm_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[Anm_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[Anm_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[Anm_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[tot_Anm]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_power_cost
            oneclick_db.cursor.execute(Businesscase_Queries.app_power_cost)
            app_power_cost = oneclick_db.cursor.fetchall()
            if app_power_cost is not None:
                for server in app_power_cost:
                    result_dict['[Apow_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[Apow_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[Apow_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[Apow_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[Apow_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[tot_Apow]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_facilitate_datacenter_cost
            oneclick_db.cursor.execute(Businesscase_Queries.app_facilitate_datacenter_cost)
            app_facilitate_datacenter_cost = oneclick_db.cursor.fetchall()
            if app_facilitate_datacenter_cost is not None:
                for server in app_facilitate_datacenter_cost:
                    result_dict['[Afac_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[Afac_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[Afac_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[Afac_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[Afac_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[tot_Afac]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_administration_labour
            oneclick_db.cursor.execute(Businesscase_Queries.app_administration_labour)
            app_administration_labour = oneclick_db.cursor.fetchall()
            if app_administration_labour is not None:
                for server in app_administration_labour:
                    result_dict['[Aser_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[Aser_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[Aser_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[Aser_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[Aser_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[tot_Aser]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_annual_production_cost
            oneclick_db.cursor.execute(Businesscase_Queries.app_annual_production_cost)
            app_annual_production_cost = oneclick_db.cursor.fetchall()
            if app_annual_production_cost is not None:
                for server in app_annual_production_cost:
                    result_dict['[A_total_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[A_total_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[A_total_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[A_total_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[A_total_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[A_grand_total]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_environment_production
            oneclick_db.cursor.execute(Businesscase_Queries.app_environment_production)
            app_environment_production = oneclick_db.cursor.fetchall()
            if app_environment_production is not None:
                for server in app_environment_production:
                    result_dict['[Aprod_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[Aprod_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[Aprod_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[Aprod_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[Aprod_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[tot_Aprod]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_ha
            oneclick_db.cursor.execute(Businesscase_Queries.app_ha)
            app_ha = oneclick_db.cursor.fetchall()
            if app_ha is not None:
                for server in app_ha:
                    result_dict['[Aha_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[Aha_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[Aha_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[Aha_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[Aha_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[tot_Aha]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_dr_cost
            oneclick_db.cursor.execute(Businesscase_Queries.app_dr_cost)
            app_dr_cost = oneclick_db.cursor.fetchall()
            if app_dr_cost is not None:
                for server in app_dr_cost:
                    result_dict['[Adr_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[Adr_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[Adr_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[Adr_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[Adr_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[tot_Adr]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_dev_test_cost
            oneclick_db.cursor.execute(Businesscase_Queries.app_dev_test_cost)
            app_dev_test_cost = oneclick_db.cursor.fetchall()
            if app_dev_test_cost is not None:
                for server in app_dev_test_cost:
                    result_dict['[Adrv_test_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[Adrv_test_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[Adrv_test_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[Adrv_test_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[Adrv_test_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[tot_Adrv_test]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # app_other_costs
            oneclick_db.cursor.execute(Businesscase_Queries.app_other_costs)
            app_other_costs = oneclick_db.cursor.fetchall()
            if app_other_costs is not None:
                for server in app_other_costs:
                    result_dict['[A_other_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[A_other_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[A_other_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[A_other_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[A_other_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[tot_A_other]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        try:
            # Total Cost
            oneclick_db.cursor.execute(Businesscase_Queries.app_total_costs)
            app_total_costs = oneclick_db.cursor.fetchall()
            if app_total_costs is not None:
                for server in app_total_costs:
                    result_dict['[A_tot_y1]'] = self.currencysymbol + str("{:,}".format(round(server[0]))) if server[
                        0] else ''
                    result_dict['[A_tot_y2]'] = self.currencysymbol + str("{:,}".format(round(server[1]))) if server[
                        1] else ''
                    result_dict['[A_tot_y3]'] = self.currencysymbol + str("{:,}".format(round(server[2]))) if server[
                        2] else ''
                    result_dict['[A_tot_y4]'] = self.currencysymbol + str("{:,}".format(round(server[3]))) if server[
                        3] else ''
                    result_dict['[A_tot_y5]'] = self.currencysymbol + str("{:,}".format(round(server[4]))) if server[
                        4] else ''
                    result_dict['[A_grand_tot]'] = self.currencysymbol + str("{:,}".format(round(server[5]))) if server[
                        5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost details.", extra={"data": str(e)})

        return result_dict

    def application_details(self,oneclick_db, result_dict):
        app_list = []
        try:
            dataset = pandas.read_sql(PPT_queries.application_details, oneclick_db.conn)
            dataset.loc['Total'] = dataset.sum(numeric_only=True, axis=0)
            dataset.fillna('', inplace=True)
            dataset.at['Total', 'Business Unit'] = 'Total'
            dataset['LOC'] = dataset['LOC'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset['DBs'] = dataset['DBs'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset['TBLs'] = dataset['TBLs'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset['App Remediation Effort (Hrs)'] = dataset['App Remediation Effort (Hrs)'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset['Cloud Migration Effort (Hrs)'] = dataset['Cloud Migration Effort (Hrs)'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset["Owner"] = dataset.apply(self.get_owner_name, axis=1)
            apps = dataset.to_dict(orient='records')
            if apps is not None:
                for app in apps:
                    app_list.append(list(app.values()))

        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating application details.", extra={"data": str(e)})
        result_dict['application_details'] = app_list
        return result_dict


    def oracle_footprint(self,oneclick_db, result_dict):
        mapping_fields = {'[ttlBunits]': PPT_queries.ttlBunits, '[ttlApps]': PPT_queries.ttlApps, '[dbs]': PPT_queries.dbs, '[schemas]': PPT_queries.schemas,
                         '[db_size]': PPT_queries.db_size, '[total_obts]': PPT_queries.total_obts, '[ttl_tables]': PPT_queries.ttl_tables, '[db_loc]': PPT_queries.db_loc,
                         '[app_loc]': PPT_queries.app_loc, '[servers]': PPT_queries.servers, '[cpu_cores]': PPT_queries.cpu_cores, '[servers_sockets]': PPT_queries.servers_sockets,
                         '[disk_storage]': PPT_queries.disk_storage}

        for entry in mapping_fields.keys():
            try:
                oneclick_db.cursor.execute(mapping_fields.get(entry))
                values = oneclick_db.cursor.fetchall()
                if values:
                    if entry not in result_dict.keys():
                        result_dict[entry] = "{:,}".format(values[0][0])
                else:
                    result_dict[entry] = ''
            except Exception as e:
                oneclick_db.cursor.execute("rollback")
                self.logger.error("Exception occurred while fetching " + entry, extra={"data": str(e)})

        try:
            dataset = pandas.read_sql(PPT_queries.application_tech_stack, oneclick_db.conn)
            sorted_df = dataset.sort_values(by=['count'], ascending=False).head(5)
            if "application_tech_stack" in sorted_df.columns and "count" in sorted_df.columns:
                result_dict['Application Count by Tech Stack (Top 5)'] = {"categories": sorted_df['application_tech_stack'].tolist(),
                                                              "series": tuple(sorted_df['count'].tolist()), "series_name": "Application Count by Tech Stack (Top 5)"}

        except Exception as e:
            oneclick_db.cursor.execute("rollback")

        try:
            dataset = pandas.read_sql(PPT_queries.Services_Application_Count, oneclick_db.conn)
            sorted_df = dataset.sort_values(by=['count'], ascending=False).head(5)
            if "business_unit" in sorted_df.columns and "count" in sorted_df.columns:
                result_dict['Application Count by BU (Top 5)'] = {"categories": sorted_df['business_unit'].tolist(),
                                                                  "series": tuple(sorted_df['count'].tolist()),
                                                                  "series_name": "Application Count by BU (Top 5)"}

        except Exception as e:
            oneclick_db.cursor.execute("rollback")

        try:
            dset = pandas.read_sql(PPT_queries.server_configuration_1, oneclick_db.conn)
            dset = dset.reindex(index=dset.index[::-1])
            if len(dset) > 0:
                if len(dset) > 4:
                    for index, row in enumerate(dset[0:4].to_dict('records')):
                        result_dict['[server_'+str(index+1)+'_configuration]'] = 'CPU:'+str(row.get('cpu'))+' cores |'+' Sockets :'+str(row.get('socket'))+'| Disk :'+str(row.get('disk'))+' TB | RAM: '+str(int(row.get('ram'))) +' GB'
                        result_dict['[server_' + str(index + 1) + '_count]'] = row.get('d')
                else:
                    for index, row in enumerate(dset.to_dict('records')):
                        result_dict['[server_'+str(index+1)+'_configuration]'] = 'CPU:'+str(row.get('cpu'))+' cores |'+' Sockets :'+str(row.get('socket'))+'| Disk :'+str(row.get('disk'))+' TB | RAM: '+str(row.get('ram')) +' GB'
                        result_dict['[server_' + str(index + 1) + '_count]'] = row.get('d')

        except Exception as e:
            oneclick_db.cursor.execute("rollback")

        return result_dict


    def hw_sw_cost_production(self,oneclick_db, result_dict):
        try:
            # Cost drivers
            oneclick_db.cursor.execute(PPT_queries.slide_35_cost_drivers)
            cost_dtls = oneclick_db.cursor.fetchall()
            if cost_dtls is not None:
                for cost in cost_dtls:
                    result_dict['1_SNG'] = str("{:,}".format(round(cost[0]))) if cost[0] else ''
                    result_dict['1_SNA'] = str("{:,}".format(int(cost[1]))) if cost[1] else ''
                    result_dict['2_SNG'] = str("{:,}".format(round(cost[2]))) if cost[2] else ''
                    result_dict['2_SNA'] = str("{:,}".format(int(cost[3]))) if cost[3] else ''
                    result_dict['3_SNG'] = str("{:,}".format(round(cost[4]))) if cost[4] else ''
                    result_dict['3_SNA'] = str("{:,}".format(int(cost[5]))) if cost[5] else ''
                    result_dict['4_SNG'] = str("{:,}".format(round(cost[6]))) if cost[6] else ''
                    result_dict['4_SNA'] = str("{:,}".format(int(cost[7]))) if cost[7] else ''
                    result_dict['5_SNG'] = str("{:,}".format(round(cost[8]))) if cost[8] else ''
                    result_dict['5_SNA'] = str("{:,}".format(int(cost[9]))) if cost[9] else ''
                    result_dict['1_CCG'] = str("{:,}".format(round(cost[10]))) if cost[10] else ''
                    result_dict['1_CCNA'] = str("{:,}".format(int(cost[11]))) if cost[11] else ''
                    result_dict['2_CCG'] = str("{:,}".format(round(cost[12]))) if cost[12] else ''
                    result_dict['2_CCNA'] = str("{:,}".format(int(cost[13]))) if cost[13] else ''
                    result_dict['3_CCG'] = str("{:,}".format(round(cost[14]))) if cost[14] else ''
                    result_dict['3_CCNA'] = str("{:,}".format(int(cost[15]))) if cost[15] else ''
                    result_dict['4_CCG'] = str("{:,}".format(round(cost[16]))) if cost[16] else ''
                    result_dict['4_CCNA'] = str("{:,}".format(int(cost[17]))) if cost[17] else ''
                    result_dict['5_CCG'] = str("{:,}".format(round(cost[18]))) if cost[18] else ''
                    result_dict['5_CCNA'] = str("{:,}".format(int(cost[19]))) if cost[19] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating driver cost details.", extra={"data": str(e)})



        try:
            # support per License cost
            oneclick_db.cursor.execute(PPT_queries.support_per_icense)
            licenses = oneclick_db.cursor.fetchall()
            if licenses is not None:
                for license in licenses:
                    result_dict['1_SL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else license[0]
                    result_dict['2_SL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else license[0]
                    result_dict['3_SL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else license[0]
                    result_dict['4_SL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else license[0]
                    result_dict['5_SL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else license[0]
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating support license cost details.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.cost_per_license)
            cost_license = oneclick_db.cursor.fetchall()
            if cost_license:
                for license in cost_license:
                    result_dict['1_CPL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else 0
                    result_dict['2_CPL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else 0
                    result_dict['3_CPL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else 0
                    result_dict['4_CPL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else 0
                    result_dict['5_CPL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else 0
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating cost per license details.", extra={"data": str(e)})

        try:
            # S/W OS License
            oneclick_db.cursor.execute(PPT_queries.sw_os_license)
            os_license = oneclick_db.cursor.fetchall()
            if os_license is not None:
                for license in os_license:
                    result_dict['1_OSL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else ''
                    result_dict['2_OSL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else ''
                    result_dict['3_OSL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else ''
                    result_dict['4_OSL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else ''
                    result_dict['5_OSL'] = self.currencysymbol+str("{:,}".format(round(license[0]))) if license[0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating s/w os license details.", extra={"data": str(e)})

        try:
            # S/W OS cores per socket
            oneclick_db.cursor.execute(PPT_queries.sw_os_cores_per_socket)
            os_cores = oneclick_db.cursor.fetchall()
            if os_cores is not None:
                for core in os_cores:
                    result_dict['1_ACS'] = "{:,}".format(round(core[0])) if core[0] else ''
                    result_dict['2_ACS'] = "{:,}".format(round(core[0])) if core[0] else ''
                    result_dict['3_ACS'] = "{:,}".format(round(core[0])) if core[0] else ''
                    result_dict['4_ACS'] = "{:,}".format(round(core[0])) if core[0] else ''
                    result_dict['5_ACS'] = "{:,}".format(round(core[0])) if core[0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating s/w os core per socket details.", extra={"data": str(e)})

        try:
            # S/W OS license count
            oneclick_db.cursor.execute(PPT_queries.sw_os_license_count)
            os_license_count = oneclick_db.cursor.fetchall()
            if os_license_count is not None:
                for core in os_license_count:
                    result_dict['1_SOLC'] = int(core[0]) if core[0] else ''
                    result_dict['2_SOLC'] = int(core[1]) if core[1] else ''
                    result_dict['3_SOLC'] = int(core[2]) if core[2] else ''
                    result_dict['4_SOLC'] = int(core[3]) if core[3] else ''
                    result_dict['5_SOLC'] = int(core[4]) if core[4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating os license count details.", extra={"data": str(e)})

        try:
            # S/W OS Annual Cost
            oneclick_db.cursor.execute(PPT_queries.sw_os_annual_cost)
            os_annual_cost = oneclick_db.cursor.fetchall()
            if os_annual_cost is not None:
                for core in os_annual_cost:
                    result_dict['1_SAC'] = self.currencysymbol+str("{:,}".format(round(core[0]))) if core[0] else ''
                    result_dict['2_SAC'] = self.currencysymbol+str("{:,}".format(round(core[1]))) if core[1] else ''
                    result_dict['3_SAC'] = self.currencysymbol+str("{:,}".format(round(core[2]))) if core[2] else ''
                    result_dict['4_SAC'] = self.currencysymbol+str("{:,}".format(round(core[3]))) if core[3] else ''
                    result_dict['5_SAC'] = self.currencysymbol+str("{:,}".format(round(core[4]))) if core[4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating os annual cost details.", extra={"data": str(e)})

        try:
            # H/W refresh for year1
            oneclick_db.cursor.execute(PPT_queries.hw_refresh_year1)
            hw_refresh_compute = oneclick_db.cursor.fetchall()
            if hw_refresh_compute is not None:
                for core in hw_refresh_compute:
                    result_dict['1_HWSto'] = self.currencysymbol+str("{:,}".format(round(core[1]))) if core[1] else str(self.currencysymbol)+'0'
                    result_dict['1_HWN'] = self.currencysymbol+str("{:,}".format(round(core[2]))) if core[2] else str(self.currencysymbol)+'0'
                    result_dict['1_HWRef'] = self.currencysymbol+str("{:,}".format(round(core[3]))) if core[3] else str(self.currencysymbol)+'0'
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating 1st year hardware refresh details.", extra={"data": str(e)})

        try:
            # H/W refresh for year2
            oneclick_db.cursor.execute(PPT_queries.hw_refresh_year2)
            hw_refresh_compute = oneclick_db.cursor.fetchall()
            if hw_refresh_compute is not None:
                for core in hw_refresh_compute:

                    result_dict['2_HWSto'] = self.currencysymbol+str("{:,}".format(round(core[1]))) if core[1] else str(self.currencysymbol)+'0'
                    result_dict['2_HWN'] = self.currencysymbol+str("{:,}".format(round(core[2]))) if core[2] else str(self.currencysymbol)+'0'
                    result_dict['2_HWRef'] = self.currencysymbol+str("{:,}".format(round(core[3]))) if core[3] else str(self.currencysymbol)+'0'
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating 2nd year hardware refresh details.", extra={"data": str(e)})

        try:
            # H/W refresh for year3
            oneclick_db.cursor.execute(PPT_queries.hw_refresh_year3)
            hw_refresh_compute = oneclick_db.cursor.fetchall()
            if hw_refresh_compute is not None:
                for core in hw_refresh_compute:
                    result_dict['3_HWSto'] = self.currencysymbol+str("{:,}".format(round(core[1]))) if core[1] else str(self.currencysymbol)+'0'
                    result_dict['3_HWN'] = self.currencysymbol+str("{:,}".format(round(core[2]))) if core[2] else str(self.currencysymbol)+'0'
                    result_dict['3_HWRef'] = self.currencysymbol+str("{:,}".format(round(core[3]))) if core[3] else str(self.currencysymbol)+'0'
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating 3nd year hardware refresh details.", extra={"data": str(e)})

        try:
            # H/W refresh for year4
            oneclick_db.cursor.execute(PPT_queries.hw_refresh_year4)
            hw_refresh_compute = oneclick_db.cursor.fetchall()
            if hw_refresh_compute is not None:
                for core in hw_refresh_compute:
                    result_dict['4_HWSto'] = self.currencysymbol+str("{:,}".format(round(core[1]))) if core[1] else str(self.currencysymbol)+'0'
                    result_dict['4_HWN'] = self.currencysymbol+str("{:,}".format(round(core[2]))) if core[2] else str(self.currencysymbol)+'0'
                    result_dict['4_HWRef'] = self.currencysymbol+str("{:,}".format(round(core[3]))) if core[3] else str(self.currencysymbol)+'0'
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating 4rth year hardware refresh details.", extra={"data": str(e)})

        try:
            # H/W refresh for year5
            oneclick_db.cursor.execute(PPT_queries.hw_refresh_year5)
            hw_refresh_compute = oneclick_db.cursor.fetchall()
            if hw_refresh_compute is not None:
                for core in hw_refresh_compute:
                    result_dict['5_HWSto'] = self.currencysymbol+str("{:,}".format(round(core[1]))) if core[1] else str(self.currencysymbol)+'0'
                    result_dict['5_HWN'] = self.currencysymbol+str("{:,}".format(round(core[2]))) if core[2] else str(self.currencysymbol)+'0'
                    result_dict['5_HWRef'] = self.currencysymbol+str("{:,}".format(round(core[3]))) if core[3] else str(self.currencysymbol)+'0'
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating 5th year hardware refresh details.", extra={"data": str(e)})

        try:
            # S/W-H/W Hardware Refresh Compute cost
            oneclick_db.cursor.execute(PPT_queries.hw_compute)
            core_cost = oneclick_db.cursor.fetchall()
            if core_cost:
                result_dict['1_HWComp'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][0]))) if core_cost[0][0] else str(self.currencysymbol)+'0'
                result_dict['2_HWComp'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][1]))) if core_cost[0][1] else str(self.currencysymbol)+'0'
                result_dict['3_HWComp'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][2]))) if core_cost[0][2] else str(self.currencysymbol)+'0'
                result_dict['4_HWComp'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][3]))) if core_cost[0][3] else str(self.currencysymbol)+'0'
                result_dict['5_HWComp'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][4]))) if core_cost[0][4] else str(self.currencysymbol)+'0'
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating software hardware compute cost details.", extra={"data": str(e)})
        try:
            # S/W-H/W core cost
            oneclick_db.cursor.execute(PPT_queries.sw_hw_core_cost)
            core_cost = oneclick_db.cursor.fetchall()
            if core_cost:
                result_dict['1_HWCC'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][0]))) if core_cost[0][0] else ''
                result_dict['2_HWCC'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][0]))) if core_cost[0][0] else ''
                result_dict['3_HWCC'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][0]))) if core_cost[0][0] else ''
                result_dict['4_HWCC'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][0]))) if core_cost[0][0] else ''
                result_dict['5_HWCC'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][0]))) if core_cost[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating software hardware core cost details.", extra={"data": str(e)})

        try:
            # Existing hardware value
            oneclick_db.cursor.execute(PPT_queries.existing_hw_value)
            existing_hw_value = oneclick_db.cursor.fetchall()
            if existing_hw_value:
                result_dict['1_HWVal'] = self.currencysymbol+str("{:,}".format(round(existing_hw_value[0][0]))) if existing_hw_value[0][0] else ''
                result_dict['2_HWVal'] = self.currencysymbol+str("{:,}".format(round(existing_hw_value[0][1]))) if existing_hw_value[0][1] else ''
                result_dict['3_HWVal'] = self.currencysymbol+str("{:,}".format(round(existing_hw_value[0][2]))) if existing_hw_value[0][2] else ''
                result_dict['4_HWVal'] = self.currencysymbol+str("{:,}".format(round(existing_hw_value[0][3]))) if existing_hw_value[0][3] else ''
                result_dict['5_HWVal'] = self.currencysymbol+str("{:,}".format(round(existing_hw_value[0][4]))) if existing_hw_value[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating existing hardware value details.", extra={"data": str(e)})

        try:
            # maintenance cost as % of hardware
            oneclick_db.cursor.execute(PPT_queries.maintenance_cost_as_per_hw)
            core_cost = oneclick_db.cursor.fetchall()
            if core_cost:
                result_dict['1_HWPMain'] = str(core_cost[0][0])+'%' if core_cost[0][0] else core_cost[0][0]
                result_dict['2_HWPMain'] = str(core_cost[0][0])+'%' if core_cost[0][0] else core_cost[0][0]
                result_dict['3_HWPMain'] = str(core_cost[0][0])+'%' if core_cost[0][0] else core_cost[0][0]
                result_dict['4_HWPMain'] = str(core_cost[0][0])+'%' if core_cost[0][0] else core_cost[0][0]
                result_dict['5_HWPMain'] = str(core_cost[0][0])+'%' if core_cost[0][0] else core_cost[0][0]
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating maintenance cost as % of hardware details.", extra={"data": str(e)})

        try:
            # s/w h/w maintenance
            oneclick_db.cursor.execute(PPT_queries.sw_hw_maintenance)
            core_cost = oneclick_db.cursor.fetchall()
            if core_cost is not None:
                result_dict['1_HWMain'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][0]))) if core_cost[0][0] else ''
                result_dict['2_HWMain'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][1]))) if core_cost[0][1] else ''
                result_dict['3_HWMain'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][2]))) if core_cost[0][2] else ''
                result_dict['4_HWMain'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][3]))) if core_cost[0][3] else ''
                result_dict['5_HWMain'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][4]))) if core_cost[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating maintenance cost.", extra={"data": str(e)})

        try:
            # s/w h/w os license cost
            oneclick_db.cursor.execute(PPT_queries.sw_hw_os_license)
            core_cost = oneclick_db.cursor.fetchall()
            if core_cost:
                result_dict['1_HWOSL'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][0]))) if core_cost[0][0] else ''
                result_dict['2_HWOSL'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][1]))) if core_cost[0][1] else ''
                result_dict['3_HWOSL'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][2]))) if core_cost[0][2] else ''
                result_dict['4_HWOSL'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][3]))) if core_cost[0][3] else ''
                result_dict['5_HWOSL'] = self.currencysymbol+str("{:,}".format(round(core_cost[0][4]))) if core_cost[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating sw hw os license cost.", extra={"data": str(e)})

        try:
            # anticipated new core growth
            oneclick_db.cursor.execute(PPT_queries.anticipated_core_growth)
            core_growth = oneclick_db.cursor.fetchall()
            if core_growth:
                result_dict['1_HWAN'] = "{:,}".format(int(core_growth[0][0])) if core_growth[0][0] else 0
                result_dict['2_HWAN'] = "{:,}".format(int(core_growth[0][1])) if core_growth[0][1] else 0
                result_dict['3_HWAN'] = "{:,}".format(int(core_growth[0][2])) if core_growth[0][2] else 0
                result_dict['4_HWAN'] = "{:,}".format(int(core_growth[0][3])) if core_growth[0][3] else 0
                result_dict['5_HWAN'] = "{:,}".format(int(core_growth[0][4])) if core_growth[0][4] else 0
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating anticipated new core growth.", extra={"data": str(e)})

        try:
            # cost for new capacity
            oneclick_db.cursor.execute(PPT_queries.cost_for_new_capacity)
            core_growth = oneclick_db.cursor.fetchall()
            if core_growth is not None:
                result_dict['1_HWCN'] = self.currencysymbol+str("{:,}".format(int(core_growth[0][0]))) if core_growth[0][0] else ''
                result_dict['2_HWCN'] = self.currencysymbol+str("{:,}".format(int(core_growth[0][1]))) if core_growth[0][1] else ''
                result_dict['3_HWCN'] = self.currencysymbol+str("{:,}".format(int(core_growth[0][2]))) if core_growth[0][2] else ''
                result_dict['4_HWCN'] = self.currencysymbol+str("{:,}".format(int(core_growth[0][3]))) if core_growth[0][3] else ''
                result_dict['5_HWCN'] = self.currencysymbol+str("{:,}".format(int(core_growth[0][4]))) if core_growth[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating cost for new capacity.", extra={"data": str(e)})

        try:
            # total cost of s/w & h/w
            oneclick_db.cursor.execute(PPT_queries.sw_hw_total_cost)
            total_cost = oneclick_db.cursor.fetchall()
            if total_cost:
                result_dict['1_HWT'] = self.currencysymbol+str("{:,}".format(round(total_cost[0][0]))) if total_cost[0][0] else ''
                result_dict['2_HWT'] = self.currencysymbol+str("{:,}".format(round(total_cost[0][1]))) if total_cost[0][1] else ''
                result_dict['3_HWT'] = self.currencysymbol+str("{:,}".format(round(total_cost[0][2]))) if total_cost[0][2] else ''
                result_dict['4_HWT'] = self.currencysymbol+str("{:,}".format(round(total_cost[0][3]))) if total_cost[0][3] else ''
                result_dict['5_HWT'] = self.currencysymbol+str("{:,}".format(round(total_cost[0][4]))) if total_cost[0][4] else ''

        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total cost of s/w & h/w.", extra={"data": str(e)})

        try:
            # s/w & h/w value of installed compute
            oneclick_db.cursor.execute(PPT_queries.hw_sw_installed_compute)
            total_cost = oneclick_db.cursor.fetchall()
            if total_cost:
                result_dict['1_INHHW'] = self.currencysymbol+str("{:,}".format(round(total_cost[0][0]))) if total_cost[0][0] else '$0'
                result_dict['2_INHHW'] = self.currencysymbol+str("{:,}".format(round(total_cost[0][1]))) if total_cost[0][1] else '$0'
                result_dict['3_INHHW'] = self.currencysymbol+str("{:,}".format(round(total_cost[0][2]))) if total_cost[0][2] else '$0'
                result_dict['4_INHHW'] = self.currencysymbol+str("{:,}".format(round(total_cost[0][3]))) if total_cost[0][3] else '$0'
                result_dict['5_INHHW'] = self.currencysymbol+str("{:,}".format(round(total_cost[0][4]))) if total_cost[0][4] else '$0'
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating s/w & h/w value of installed compute.", extra={"data": str(e)})

        try:
            # n/w cost as percentage of hw/sw
            oneclick_db.cursor.execute(PPT_queries.nw_cost_as_per_hw_sw)
            nw_cost = oneclick_db.cursor.fetchall()
            if nw_cost:
                result_dict['1_NHNHW'] = str(nw_cost[0][0])+'%' if nw_cost[0][0] else ''
                result_dict['2_NHNHW'] = str(nw_cost[0][0])+'%' if nw_cost[0][0] else ''
                result_dict['3_NHNHW'] = str(nw_cost[0][0])+'%' if nw_cost[0][0] else ''
                result_dict['4_NHNHW'] = str(nw_cost[0][0])+'%' if nw_cost[0][0] else ''
                result_dict['5_NHNHW'] = str(nw_cost[0][0])+'%' if nw_cost[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating n/w cost as percentage of hw/sw.", extra={"data": str(e)})

        try:
            # n/w hardware value
            oneclick_db.cursor.execute(PPT_queries.hw_value_of_nw)
            nw_cost = oneclick_db.cursor.fetchall()
            if nw_cost is not None:
                result_dict['1_VNHHW'] = self.currencysymbol+str("{:,}".format(round(nw_cost[0][0]))) if nw_cost[0][0] else ''
                result_dict['2_VNHHW'] = self.currencysymbol+str("{:,}".format(round(nw_cost[0][1]))) if nw_cost[0][1] else ''
                result_dict['3_VNHHW'] = self.currencysymbol+str("{:,}".format(round(nw_cost[0][2]))) if nw_cost[0][2] else ''
                result_dict['4_VNHHW'] = self.currencysymbol+str("{:,}".format(round(nw_cost[0][3]))) if nw_cost[0][3] else ''
                result_dict['5_VNHHW'] = self.currencysymbol+str("{:,}".format(round(nw_cost[0][4]))) if nw_cost[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating n/w hardware value", extra={"data": str(e)})

        result_dict["1_NHHC"] = result_dict["2_NHHC"] = result_dict["3_NHHC"] = result_dict["4_NHHC"] = result_dict["5_NHHC"]= 0
        try:
            # maintenance cost as percentage of h/w
            oneclick_db.cursor.execute(PPT_queries.nw_maintenance_per_hw)
            nw_cost = oneclick_db.cursor.fetchall()
            if nw_cost is not None:
                result_dict["1_MPNH"]=result_dict["2_MPNH"]=result_dict["3_MPNH"]=result_dict["4_MPNH"]=result_dict["5_MPNH"]=str(nw_cost[0][0])+'%' if nw_cost[0][0] else nw_cost[0][0]
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating maintenance cost as percentage of h/w", extra={"data": str(e)})

        try:
            # n/w maintenance
            oneclick_db.cursor.execute(PPT_queries.nw_maintenance)
            nw_maintenance = oneclick_db.cursor.fetchall()
            if nw_maintenance is not None:
                result_dict['1_MNH'] = self.currencysymbol+str("{:,}".format(round(nw_maintenance[0][0]))) if nw_maintenance[0][0] else ''
                result_dict['2_MNH'] = self.currencysymbol+str("{:,}".format(round(nw_maintenance[0][1]))) if nw_maintenance[0][1] else ''
                result_dict['3_MNH'] = self.currencysymbol+str("{:,}".format(round(nw_maintenance[0][2]))) if nw_maintenance[0][2] else ''
                result_dict['4_MNH'] = self.currencysymbol+str("{:,}".format(round(nw_maintenance[0][3]))) if nw_maintenance[0][3] else ''
                result_dict['5_MNH'] = self.currencysymbol+str("{:,}".format(round(nw_maintenance[0][4]))) if nw_maintenance[0][4] else ''

                result_dict['1_NHAC'] = result_dict['1_MNH']
                result_dict['2_NHAC'] = result_dict['2_MNH']
                result_dict['3_NHAC'] = result_dict['3_MNH']
                result_dict['4_NHAC'] = result_dict['4_MNH']
                result_dict['5_NHAC'] = result_dict['5_MNH']
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating n/w maintenance", extra={"data": str(e)})

        try:
            # storage cost per GB
            oneclick_db.cursor.execute(PPT_queries.storage_cost_gb)
            s_cost = oneclick_db.cursor.fetchall()
            if s_cost is not None:
                result_dict["1_LSD"]=result_dict["2_LSD"]=result_dict["3_LSD"]=result_dict["4_LSD"]=result_dict["5_LSD"]=self.currencysymbol+str("{:,}".format(round(s_cost[0][0]))) if s_cost[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating Storage cost per GB", extra={"data": str(e)})

        try:
            # cost of total capacity
            oneclick_db.cursor.execute(PPT_queries.total_capacity_cost)
            c_cost = oneclick_db.cursor.fetchall()
            if c_cost:
                result_dict['1_StCTC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][0]))) if c_cost[0][0] else ''
                result_dict['2_StCTC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][1]))) if c_cost[0][1] else ''
                result_dict['3_StCTC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][2]))) if c_cost[0][2] else ''
                result_dict['4_StCTC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][3]))) if c_cost[0][3] else ''
                result_dict['5_StCTC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][4]))) if c_cost[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating cost of total capacity", extra={"data": str(e)})

        try:
            # new capacity storage cost
            oneclick_db.cursor.execute(PPT_queries.new_capacity_storage_cost)
            c_cost = oneclick_db.cursor.fetchall()
            if c_cost:
                result_dict['1_StCNC'] = self.currencysymbol+str("{:,}".format(int(c_cost[0][0]))) if c_cost[0][0] else ''
                result_dict['2_StCNC'] = self.currencysymbol+str("{:,}".format(int(c_cost[0][1]))) if c_cost[0][1] else ''
                result_dict['3_StCNC'] = self.currencysymbol+str("{:,}".format(int(c_cost[0][2]))) if c_cost[0][2] else ''
                result_dict['4_StCNC'] = self.currencysymbol+str("{:,}".format(int(c_cost[0][3]))) if c_cost[0][3] else ''
                result_dict['5_StCNC'] = self.currencysymbol+str("{:,}".format(int(c_cost[0][4]))) if c_cost[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating new capacity storage cost", extra={"data": str(e)})

        try:
            # storage cost maintenance percentage
            oneclick_db.cursor.execute(PPT_queries.storage_cost_maintenance_percentage)
            s_cost = oneclick_db.cursor.fetchall()
            if s_cost:
                scost = decimal.Decimal(s_cost[0][0]).normalize()
                result_dict["1_PSMC"]=result_dict["2_PSMC"]=result_dict["3_PSMC"]=result_dict["4_PSMC"]=result_dict["5_PSMC"]=str(scost)+'%' if s_cost[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating storage cost maintenance percentage", extra={"data": str(e)})

        try:
            # storage maintenance cost
            oneclick_db.cursor.execute(PPT_queries.storage_maintenance_cost)
            c_cost = oneclick_db.cursor.fetchall()
            if c_cost:
                result_dict['1_SMC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][0]))) if c_cost[0][0] else ''
                result_dict['2_SMC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][1]))) if c_cost[0][1] else ''
                result_dict['3_SMC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][2]))) if c_cost[0][2] else ''
                result_dict['4_SMC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][3]))) if c_cost[0][3] else ''
                result_dict['5_SMC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][4]))) if c_cost[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating storage maintenance cost", extra={"data": str(e)})

        try:
            # storage annual cost
            oneclick_db.cursor.execute(PPT_queries.storage_annual_cost)
            c_cost = oneclick_db.cursor.fetchall()
            if c_cost is not None:
                result_dict['1_StAC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][0]))) if c_cost[0][0] else ''
                result_dict['2_StAC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][1]))) if c_cost[0][1] else ''
                result_dict['3_StAC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][2]))) if c_cost[0][2] else ''
                result_dict['4_StAC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][3]))) if c_cost[0][3] else ''
                result_dict['5_StAC'] = self.currencysymbol+str("{:,}".format(round(c_cost[0][4]))) if c_cost[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating storage annual cost", extra={"data": str(e)})

        return result_dict


    def production_other_cost(self,oneclick_db, result_dict):
        try:
            # Watts per core
            oneclick_db.cursor.execute(PPT_queries.watts_core)
            watts = oneclick_db.cursor.fetchall()
            if watts:
                result_dict['1_ECW'] = "{:,}".format(round(watts[0][0])) if watts[0][0] else ''
                result_dict['2_ECW'] = "{:,}".format(round(watts[0][0])) if watts[0][0] else ''
                result_dict['3_ECW'] = "{:,}".format(round(watts[0][0])) if watts[0][0] else ''
                result_dict['4_ECW'] = "{:,}".format(round(watts[0][0])) if watts[0][0] else ''
                result_dict['5_ECW'] = "{:,}".format(round(watts[0][0])) if watts[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating Watts per core", extra={"data": str(e)})

        try:
            # CPU CORE COUNT
            oneclick_db.cursor.execute(PPT_queries.elec_cpu_cores)
            cpu_cores = oneclick_db.cursor.fetchall()
            if cpu_cores:
                result_dict['1_ECC'] = "{:,}".format(round(cpu_cores[0][0])) if cpu_cores[0][0] else ''
                result_dict['2_ECC'] = "{:,}".format(round(cpu_cores[0][1])) if cpu_cores[0][1] else ''
                result_dict['3_ECC'] = "{:,}".format(round(cpu_cores[0][2])) if cpu_cores[0][2] else ''
                result_dict['4_ECC'] = "{:,}".format(round(cpu_cores[0][3])) if cpu_cores[0][3] else ''
                result_dict['5_ECC'] = "{:,}".format(round(cpu_cores[0][4])) if cpu_cores[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating CPU core count", extra={"data": str(e)})

        try:
            # Watts per year
            oneclick_db.cursor.execute(PPT_queries.watts_per_year)
            watts_year = oneclick_db.cursor.fetchall()
            if watts_year is not None:
                result_dict['1_EW'] = "{:,}".format(round(watts_year[0][0])) if watts_year[0][0] else ''
                result_dict['2_EW'] = "{:,}".format(round(watts_year[0][1])) if watts_year[0][1] else ''
                result_dict['3_EW'] = "{:,}".format(round(watts_year[0][2])) if watts_year[0][2] else ''
                result_dict['4_EW'] = "{:,}".format(round(watts_year[0][3])) if watts_year[0][3] else ''
                result_dict['5_EW'] = "{:,}".format(round(watts_year[0][4])) if watts_year[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating Watts per year", extra={"data": str(e)})


        try:
            # COST PER KW
            oneclick_db.cursor.execute(PPT_queries.elec_cost_kw)
            elec_cost_kw = oneclick_db.cursor.fetchall()
            if elec_cost_kw is not None:
                result_dict['1_KEC'] = self.currencysymbol+str(elec_cost_kw[0][0]) if elec_cost_kw[0][0] else ''
                result_dict['2_KEC'] = self.currencysymbol+str(elec_cost_kw[0][0]) if elec_cost_kw[0][0] else ''
                result_dict['3_KEC'] = self.currencysymbol+str(elec_cost_kw[0][0]) if elec_cost_kw[0][0] else ''
                result_dict['4_KEC'] = self.currencysymbol+str(elec_cost_kw[0][0]) if elec_cost_kw[0][0] else ''
                result_dict['5_KEC'] = self.currencysymbol+str(elec_cost_kw[0][0]) if elec_cost_kw[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating cst per kw", extra={"data": str(e)})

        try:
            # Total electricity cost
            oneclick_db.cursor.execute(PPT_queries.total_elec_cost)
            elec_cost = oneclick_db.cursor.fetchall()
            if elec_cost is not None:
                result_dict['1_ETC'] = self.currencysymbol+str("{:,}".format(round(elec_cost[0][0]))) if elec_cost[0][0] else ''
                result_dict['2_ETC'] = self.currencysymbol+str("{:,}".format(round(elec_cost[0][1]))) if elec_cost[0][1] else ''
                result_dict['3_ETC'] = self.currencysymbol+str("{:,}".format(round(elec_cost[0][2]))) if elec_cost[0][2] else ''
                result_dict['4_ETC'] = self.currencysymbol+str("{:,}".format(round(elec_cost[0][3]))) if elec_cost[0][3] else ''
                result_dict['5_ETC'] = self.currencysymbol+str("{:,}".format(round(elec_cost[0][4]))) if elec_cost[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total electricity cost", extra={"data": str(e)})

        try:
            # labour servers
            oneclick_db.cursor.execute(PPT_queries.labour_servers)
            server = oneclick_db.cursor.fetchall()
            if server is not None:
                itser_1 = int(server[0][0])
                result_dict['1_ITSer'] = "{:,}".format(round(server[0][0])) if server[0][0] else ''
                itser_2 = int(server[0][0])
                result_dict['2_ITSer'] = "{:,}".format(round(server[0][0])) if server[0][0] else ''
                itser_3 = int(server[0][0])
                result_dict['3_ITSer'] = "{:,}".format(round(server[0][0])) if server[0][0] else ''
                itser_4 = int(server[0][0])
                result_dict['4_ITSer'] = "{:,}".format(round(server[0][0])) if server[0][0] else ''
                itser_5 = int(server[0][0])
                result_dict['5_ITSer'] = "{:,}".format(round(server[0][0])) if server[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating Labour servers", extra={"data": str(e)})

        try:
            # server maintenance per FTE
            oneclick_db.cursor.execute(PPT_queries.ser_maint_per_fte)
            server = oneclick_db.cursor.fetchall()
            if server is not None:
                itsm_1 = int(server[0][0])
                result_dict['1_ITSM'] = "{:,}".format(round(server[0][0])) if server[0][0] else ''
                itsm_2 = int(server[0][0])
                result_dict['2_ITSM'] = "{:,}".format(round(server[0][0])) if server[0][0] else ''
                itsm_3 = int(server[0][0])
                result_dict['3_ITSM'] = "{:,}".format(round(server[0][0])) if server[0][0] else ''
                itsm_4 = int(server[0][0])
                result_dict['4_ITSM'] = "{:,}".format(round(server[0][0])) if server[0][0] else ''
                itsm_5 = int(server[0][0])
                result_dict['5_ITSM'] = "{:,}".format(round(server[0][0])) if server[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating server maintenance per FTE", extra={"data": str(e)})

        try:
            # server maintenance per FTE
            oneclick_db.cursor.execute(PPT_queries.required_fte)
            server = oneclick_db.cursor.fetchall()
            if server is not None:
                result_dict['1_ITFR'] = itser_1 / itsm_1
                result_dict['2_ITFR'] = itser_2 / itsm_2
                result_dict['3_ITFR'] = itser_3 / itsm_3
                result_dict['4_ITFR'] = itser_4 / itsm_4
                result_dict['5_ITFR'] = itser_5 / itsm_5
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating FTE data", extra={"data": str(e)})

        try:
            # FTE Admin cost per year
            oneclick_db.cursor.execute(PPT_queries.cost_admin_per_fte)
            server = oneclick_db.cursor.fetchall()
            if server is not None:
                result_dict['1_ITFA'] = self.currencysymbol+str("{:,}".format(round(server[0][0]))) if server[0][0] else ''
                result_dict['2_ITFA'] = self.currencysymbol+str("{:,}".format(round(server[0][0]))) if server[0][0] else ''
                result_dict['3_ITFA'] = self.currencysymbol+str("{:,}".format(round(server[0][0]))) if server[0][0] else ''
                result_dict['4_ITFA'] = self.currencysymbol+str("{:,}".format(round(server[0][0]))) if server[0][0] else ''
                result_dict['5_ITFA'] = self.currencysymbol+str("{:,}".format(round(server[0][0]))) if server[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating FTE Admin cost per year", extra={"data": str(e)})

        try:
            # Total IT Labour cost
            oneclick_db.cursor.execute(PPT_queries.total_it_labour_cost)
            server = oneclick_db.cursor.fetchall()
            if server is not None:
                result_dict['1_ITT'] = self.currencysymbol+str("{:,}".format(round(server[0][0]))) if server[0][0] else ''
                result_dict['2_ITT'] = self.currencysymbol+str("{:,}".format(round(server[0][1]))) if server[0][1] else ''
                result_dict['3_ITT'] = self.currencysymbol+str("{:,}".format(round(server[0][2]))) if server[0][2] else ''
                result_dict['4_ITT'] = self.currencysymbol+str("{:,}".format(round(server[0][3]))) if server[0][3] else ''
                result_dict['5_ITT'] = self.currencysymbol+str("{:,}".format(round(server[0][4]))) if server[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating Total IT Labour cost", extra={"data": str(e)})

        try:
            # CPU's per rank unit
            oneclick_db.cursor.execute(PPT_queries.cpu_rank_unit)
            cpu = oneclick_db.cursor.fetchall()
            if cpu is not None:
                result_dict['1_Fdcac'] = "{:,}".format(round(cpu[0][0])) if cpu[0][0] else ''
                result_dict['2_Fdcac'] = "{:,}".format(round(cpu[0][0])) if cpu[0][0] else ''
                result_dict['3_Fdcac'] = "{:,}".format(round(cpu[0][0])) if cpu[0][0] else ''
                result_dict['4_Fdcac'] = "{:,}".format(round(cpu[0][0])) if cpu[0][0] else ''
                result_dict['5_Fdcac'] = "{:,}".format(round(cpu[0][0])) if cpu[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating CPU's per rank unit", extra={"data": str(e)})

        try:
            # Total CPUs
            oneclick_db.cursor.execute(PPT_queries.total_cpus)
            cpu = oneclick_db.cursor.fetchall()
            if cpu is not None:
                result_dict['1_Fdcc'] = "{:,}".format(round(cpu[0][0])) if cpu[0][0] else ''
                result_dict['2_Fdcc'] = "{:,}".format(round(cpu[0][1])) if cpu[0][1] else ''
                result_dict['3_Fdcc'] = "{:,}".format(round(cpu[0][2])) if cpu[0][2] else ''
                result_dict['4_Fdcc'] = "{:,}".format(round(cpu[0][3])) if cpu[0][3] else ''
                result_dict['5_Fdcc'] = "{:,}".format(round(cpu[0][4])) if cpu[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total CPU's", extra={"data": str(e)})

        try:
            # RU's required
            oneclick_db.cursor.execute(PPT_queries.rus_required)
            rus = oneclick_db.cursor.fetchall()
            if rus is not None:
                result_dict['1_Fdcr'] = "{:,}".format(int(rus[0][0])) if rus[0][0] else ''
                result_dict['2_Fdcr'] = "{:,}".format(int(rus[0][1])) if rus[0][1] else ''
                result_dict['3_Fdcr'] = "{:,}".format(int(rus[0][2])) if rus[0][2] else ''
                result_dict['4_Fdcr'] = "{:,}".format(int(rus[0][3])) if rus[0][3] else ''
                result_dict['5_Fdcr'] = "{:,}".format(int(rus[0][4])) if rus[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating RU's required", extra={"data": str(e)})

        try:
            # Avg cost per RU
            oneclick_db.cursor.execute(PPT_queries.avg_cost_per_ru)
            rus = oneclick_db.cursor.fetchall()
            if rus is not None:
                result_dict['1_Fdcaa'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
                result_dict['2_Fdcaa'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
                result_dict['3_Fdcaa'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
                result_dict['4_Fdcaa'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
                result_dict['5_Fdcaa'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
                result_dict['1_Fdsaa'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
                result_dict['2_Fdsaa'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
                result_dict['3_Fdsaa'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
                result_dict['4_Fdsaa'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
                result_dict['5_Fdsaa'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating Avg cost per RU", extra={"data": str(e)})

        try:
            # Rack cost
            oneclick_db.cursor.execute(PPT_queries.rack_cost)
            rus = oneclick_db.cursor.fetchall()
            if rus is not None:
                result_dict['1_Fdrc'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
                result_dict['2_Fdrc'] = self.currencysymbol+str("{:,}".format(round(rus[0][1]))) if rus[0][1] else ''
                result_dict['3_Fdrc'] = self.currencysymbol+str("{:,}".format(round(rus[0][2]))) if rus[0][2] else ''
                result_dict['4_Fdrc'] = self.currencysymbol+str("{:,}".format(round(rus[0][3]))) if rus[0][3] else ''
                result_dict['5_Fdrc'] = self.currencysymbol+str("{:,}".format(round(rus[0][4]))) if rus[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating Total rack cost", extra={"data": str(e)})

        try:
            # Avg storage per rack
            oneclick_db.cursor.execute(PPT_queries.avg_tb_per_ru)
            rus = oneclick_db.cursor.fetchall()
            if rus is not None:
                result_dict['1_Fdsat'] = "{:,}".format(round(rus[0][0])) if rus[0][0] else ''
                result_dict['2_Fdsat'] = "{:,}".format(round(rus[0][0])) if rus[0][0] else ''
                result_dict['3_Fdsat'] = "{:,}".format(round(rus[0][0])) if rus[0][0] else ''
                result_dict['4_Fdsat'] = "{:,}".format(round(rus[0][0])) if rus[0][0] else ''
                result_dict['5_Fdsat'] = "{:,}".format(round(rus[0][0])) if rus[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating Avg storage per rack", extra={"data": str(e)})
        try:
            # required rack units
            oneclick_db.cursor.execute(PPT_queries.rack_units_required)
            rus = oneclick_db.cursor.fetchall()
            if rus is not None:
                result_dict['1_Fdsru'] = "{:,}".format(int(rus[0][0])) if rus[0][0] else ''
                result_dict['2_Fdsru'] = "{:,}".format(int(rus[0][1])) if rus[0][1] else ''
                result_dict['3_Fdsru'] = "{:,}".format(int(rus[0][2])) if rus[0][2] else ''
                result_dict['4_Fdsru'] = "{:,}".format(int(rus[0][3])) if rus[0][3] else ''
                result_dict['5_Fdsru'] = "{:,}".format(int(rus[0][4])) if rus[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating required rack units", extra={"data": str(e)})


        try:
            # storage rack cost
            oneclick_db.cursor.execute(PPT_queries.storage_rack_cost)
            rus = oneclick_db.cursor.fetchall()
            if rus is not None:
                result_dict['1_Fdssr'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
                result_dict['2_Fdssr'] = self.currencysymbol+str("{:,}".format(round(rus[0][1]))) if rus[0][1] else ''
                result_dict['3_Fdssr'] = self.currencysymbol+str("{:,}".format(round(rus[0][2]))) if rus[0][2] else ''
                result_dict['4_Fdssr'] = self.currencysymbol+str("{:,}".format(round(rus[0][3]))) if rus[0][3] else ''
                result_dict['5_Fdssr'] = self.currencysymbol+str("{:,}".format(round(rus[0][4]))) if rus[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating storage rack cost", extra={"data": str(e)})

        try:
            # storage + compute rack cost
            oneclick_db.cursor.execute(PPT_queries.compute_storage_total_cost)
            rus = oneclick_db.cursor.fetchall()
            if rus is not None:
                result_dict['1_FDTC'] = self.currencysymbol+str("{:,}".format(round(rus[0][0]))) if rus[0][0] else ''
                result_dict['2_FDTC'] = self.currencysymbol+str("{:,}".format(round(rus[0][1]))) if rus[0][1] else ''
                result_dict['3_FDTC'] = self.currencysymbol+str("{:,}".format(round(rus[0][2]))) if rus[0][2] else ''
                result_dict['4_FDTC'] = self.currencysymbol+str("{:,}".format(round(rus[0][3]))) if rus[0][3] else ''
                result_dict['5_FDTC'] = self.currencysymbol+str("{:,}".format(round(rus[0][4]))) if rus[0][4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating storage and compute rack cost", extra={"data": str(e)})
        return result_dict

    def get_dataframe_tables(self,db_obj_, query_):
            """
            Used to get the dataframe dataset table

            :param db_obj_: Used for connecting to the MySQL database
            :param query_: Used for getting the query information.
            :return:
            """

            # PREPARE THE QUERY HERE

            # CREATE THE DATASET FOR THE QUERY
            return pandas.read_sql(query_, db_obj_.conn)

    def slide_5_schema_details(self,  result_dict, source_db):
        db_obj = Postgres.PostgresCls()
        db_obj_ = Postgres.PostgresCls(is_oneclick_db=True, schema_name="analytics")
        result = {}
        try:
            db_obj_.db_connect()
            db_obj.db_connect()
            query = Businesscase_Queries.schema_details.replace('%(?3)s', source_db)
            db_obj_.cursor.execute(query)
            get_data = db_obj_.cursor.fetchall()
            # Initialize values to zero
            result['[tab_oc]'] = 0
            result['[tab_oac]'] = 0
            result['[tab_loc]'] = 'NA'

            result['[gtt_oc]'] = 0
            result['[gtt_oac]'] = 0
            result['[gtt_loc]'] = 'NA'

            result['[seq_oc]'] = 0
            result['[seq_oac]'] = 0
            result['[seq_loc]'] = 'NA'

            result['[idx_oc]'] = 0
            result['[idx_oac]'] = 0
            result['[idx_loc]'] = 'NA'

            result['[pro_oc]'] = 0
            result['[pro_oac]'] = 0
            result['[pro_loc]'] = 0

            result['[vie_oc]'] = 0
            result['[vie_oac]'] = 0
            result['[vie_loc]'] = 0

            result['[fun_oc]'] = 0
            result['[fun_oac]'] = 0
            result['[fun_loc]'] = 0

            result['[tri_oc]'] = 0
            result['[tri_oac]'] = 0
            result['[tri_loc]'] = 0
            for row in get_data:
                if row[1] is not None and row[1] == 'TABLE':
                    result['[tab_oc]'] = row[2] if row[2] is not None else 0
                    result['[tab_oac]'] = row[3] if row[3] is not None else 0
                    result['[tab_loc]'] = 'NA' #int(row[4]) if row[4] is not None else 'NA' comments: Changing this to NA as we're not showing LOC for storage / data objects
                if row[1] is not None and row[1] == 'GTT':
                    result['[gtt_oc]'] = row[2] if row[2] is not None else 0
                    result['[gtt_oac]'] = row[3] if row[3] is not None else 0
                    result['[gtt_loc]'] = 'NA' #int(row[4]) if row[4] is not None else 'NA'
                if row[1] is not None and row[1] == 'SEQUENCE':
                    result['[seq_oc]'] = row[2] if row[2] is not None else 0
                    result['[seq_oac]'] = row[3] if row[3] is not None else 0
                    result['[seq_loc]'] = 'NA' #int(row[4]) if row[4] is not None else 'NA'
                if row[1] is not None and row[1] == 'INDEX':
                    result['[idx_oc]'] = row[2] if row[2] is not None else 0
                    result['[idx_oac]'] = row[3] if row[3] is not None else 0
                    result['[idx_loc]'] = 'NA' #int(row[4]) if row[4] is not None else 'NA'
                if row[1] is not None and row[1] == 'PROCEDURE':
                    result['[pro_oc]'] = row[2] if row[2] is not None else 0
                    result['[pro_oac]'] = row[3] if row[3] is not None else 0
                    result['[pro_loc]'] = int(row[4]) if row[4] is not None else 0
                if row[1] is not None and row[1] == 'VIEW':
                    result['[vie_oc]'] = row[2] if row[2] is not None else 0
                    result['[vie_oac]'] = row[3] if row[3] is not None else 0
                    result['[vie_loc]'] = int(row[4]) if row[4] is not None else 0
                if row[1] is not None and row[1] == 'FUNCTION':
                    result['[fun_oc]'] = row[2] if row[2] is not None else 0
                    result['[fun_oac]'] = row[3] if row[3] is not None else 0
                    result['[fun_loc]'] = int(row[4]) if row[4] is not None else 0
                if row[1] is not None and row[1] == 'TRIGGER':
                    result['[tri_oc]'] = row[2] if row[2] is not None else 0
                    result['[tri_oac]'] = row[3] if row[3] is not None else 0
                    result['[tri_loc]'] = int(row[4]) if row[4] is not None else 0

            result['[tot_oc]'] = result['[tab_oc]'] + result['[gtt_oc]'] + result['[seq_oc]'] + result['[idx_oc]'] + result['[pro_oc]'] + result['[vie_oc]'] + result['[fun_oc]'] + result['[tri_oc]']
            result['[tot_oac]'] = result['[tab_oac]'] + result['[gtt_oac]'] + result['[seq_oac]'] + result['[idx_oac]'] + result['[pro_oac]'] + result['[vie_oac]'] + result['[fun_oac]'] + result['[tri_oac]']
            result['[tot_loc]'] = result['[pro_loc]'] + result['[vie_loc]'] + result['[fun_loc]'] + result['[tri_loc]']
        except Exception as e:
            db_obj.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating oracle database details.", extra={"data": str(e)})

        db_obj.db_disconnect()
        result_dict.update(result)
        return result_dict

    def slide_14_cost_details(self, db_obj_, result_dict, app_name, db_name):
        result = {}
        try:
            db_obj_.cursor.execute(Businesscase_Queries.savings_over_5years_text_data.replace('%(?2)s',  f"'{app_name}'").replace('%(?1)s', f"'{db_name}'"))
            get_data = db_obj_.cursor.fetchall()
            if get_data:
                result['onpremisecost'] = self.currencysymbol+str("{:,}".format(int(get_data[0][0]))) if get_data[0][0] else '0'#int(round(get_data[0][0])) if get_data is not None else 0
                result['investmentcost'] = self.currencysymbol+str("{:,}".format(int(get_data[0][1]))) if get_data[0][1] else '0'
                result['migcost'] = self.currencysymbol+str("{:,}".format(int(get_data[0][2]))) if get_data[0][2] else '0'
                result['saving'] = self.currencysymbol+str("{:,}".format(int(get_data[0][3]))) if get_data[0][3] else '0'
                result['savingper'] = self.currencysymbol+str("{:,}".format(int(get_data[0][4]))) if get_data[0][4] else '0'
                result['roiper'] = self.currencysymbol+str("{:,}".format(int(get_data[0][5]))) if get_data[0][5] else '0'

        except Exception as e:
            self.logger.error("Exception occurred while populating roi app moderization details.", extra={"data": str(e)})

        result_dict.update(result)
        return result_dict



    def azure_postgres_db_cost(self,oneclick_db, result_dict, app_name, source_db):
        result_dict['dr_percent'] = '3%'
        try:
            oneclick_db.cursor.execute(PPT_queries.single_server_dtls.replace('%(?1)s', f"'{app_name}'"))
            server_data = oneclick_db.cursor.fetchall()

            oneclick_db.cursor.execute(PPT_queries.app_cost_azure.replace('%(?1)s', f"'{app_name}'"))
            app_cost_azure = oneclick_db.cursor.fetchall()
            result_dict['tot_cost_5years'] = self.currencysymbol+str("{:,}".format(int(app_cost_azure[0][0]))) if app_cost_azure[0][0] else '0'
            if server_data is not None:
                result_dict['[compute_annual]'] = self.currencysymbol+str("{:,}".format(int(server_data[0][0]))) if server_data[0][0] else '0'
                result_dict['[storage_annual]'] = self.currencysymbol+str("{:,}".format(int(server_data[0][1]))) if server_data[0][1] else '0'
                result_dict['[ha_annual]'] = self.currencysymbol+str("{:,}".format(int(server_data[0][2]))) if server_data[0][2] else '0'
                result_dict['[dr_annual]'] = self.currencysymbol+str("{:,}".format(int(server_data[0][3]))) if server_data[0][3] else '0'
                result_dict['[other_annual]'] = self.currencysymbol+str("{:,}".format(int(server_data[0][4]))) if server_data[0][4] else '0'
                result_dict['[tot_annual]'] = self.currencysymbol+str("{:,}".format(int(server_data[0][5]))) if server_data[0][5] else '0'
            oneclick_db.cursor.execute(PPT_queries.azure_app_cost.replace('%(?1)s', f"'{app_name}'"))
            azure_data = oneclick_db.cursor.fetchall()
            if azure_data is not None:
                result_dict['[a_compute_annual]'] = self.currencysymbol + str("{:,}".format(int(azure_data[0][0]))) if \
                azure_data[0][0] else ''
                result_dict['[a_storage_annual]'] = self.currencysymbol + str("{:,}".format(int(azure_data[0][1]))) if \
                azure_data[0][1] else ''
                result_dict['[a_ha_annual]'] = self.currencysymbol + str("{:,}".format(int(azure_data[0][2]))) if \
                azure_data[0][2] else ''
                result_dict['[a_dr_annual]'] = self.currencysymbol + str("{:,}".format(int(azure_data[0][3]))) if \
                azure_data[0][3] else ''
                result_dict['[a_other_annual]'] = self.currencysymbol + str("{:,}".format(int(azure_data[0][4]))) if \
                azure_data[0][4] else ''
                result_dict['[a_tot_annual]'] = self.currencysymbol + str("{:,}".format(int(azure_data[0][5]))) if \
                azure_data[0][5] else ''
            oneclick_db.cursor.execute(PPT_queries.azure_DB_5_year_cost.replace('%(?2)s', source_db))
            azure_cost = oneclick_db.cursor.fetchall()
            if azure_cost is not None:
                result_dict['[db_compute_5years]'] = self.currencysymbol + str("{:,}".format(int(azure_cost[0][0]))) if \
                azure_cost[0][0] else '0'
                result_dict['[db_storage_5years]'] = self.currencysymbol + str("{:,}".format(int(azure_cost[0][1]))) if \
                azure_cost[0][1] else '0'
                result_dict['[db_ha_5years]'] = self.currencysymbol + str("{:,}".format(int(azure_cost[0][2]))) if \
                azure_cost[0][2] else '0'
                result_dict['[db_dr_5years]'] = self.currencysymbol + str("{:,}".format(int(azure_cost[0][3]))) if \
                azure_cost[0][3] else '0'
                result_dict['[db_other_5years]'] = self.currencysymbol + str("{:,}".format(int(azure_cost[0][4]))) if \
                azure_cost[0][4] else '0'
                result_dict['[db_tot_5years]'] = self.currencysymbol + str("{:,}".format(int(azure_cost[0][5]))) if \
                azure_cost[0][5] else '0'
            oneclick_db.cursor.execute(PPT_queries.azure_APP_5_year_cost.replace('%(?2)s', f"'{app_name}'"))
            azure_cost = oneclick_db.cursor.fetchall()
            if azure_cost is not None:
                result_dict['[app_compute_5years]'] = self.currencysymbol + str("{:,}".format(int(azure_cost[0][0]))) if \
                azure_cost[0][0] else '0'
                result_dict['appstor5yrs'] = self.currencysymbol + str("{:,}".format(int(azure_cost[0][1]))) if \
                azure_cost[0][1] else '0'
                result_dict['[app_ha_5years]'] = self.currencysymbol + str("{:,}".format(int(azure_cost[0][2]))) if \
                azure_cost[0][2] else '0'
                result_dict['[app_dr_5years]'] = self.currencysymbol + str("{:,}".format(int(azure_cost[0][3]))) if \
                azure_cost[0][3] else '0'
                result_dict['[app_other_5years]'] = self.currencysymbol + str("{:,}".format(int(azure_cost[0][4]))) if \
                azure_cost[0][4] else '0'
                result_dict['[app_tot_5years]'] = self.currencysymbol + str("{:,}".format(int(azure_cost[0][5]))) if \
                azure_cost[0][5] else '0'
            oneclick_db.cursor.execute(PPT_queries.application_serve_details.replace('%(?1)s', f"'{app_name}'"))
            azure_server = oneclick_db.cursor.fetchall()
            if azure_server is not None:
                result_dict['Fs_db'] =  azure_server[0][0] if \
                azure_server[0][0] else '0'
                result_dict['Fs_cre'] = str("{:,}".format(int(azure_server[0][1]))) if \
                azure_server[0][1] else '0'
                result_dict['Fs_mem'] = str("{:,}".format(int(azure_server[0][2]))) if \
                azure_server[0][2] else '0'
                result_dict['Fs_stor'] = str("{:,}".format(int(azure_server[0][3]))) if \
                azure_server[0][3] else '0'
                print(result_dict['Fs_stor'], '--- F_STOR ---')
            oneclick_db.cursor.execute(PPT_queries.Flexible_serve_details.replace('%(?1)s', source_db))
            azure_server = oneclick_db.cursor.fetchall()
            if azure_server is not None:
                result_dict['app_db'] =  azure_server[0][0] if \
                azure_server[0][0] else '0'
                result_dict['app_cre'] = azure_server[0][1] if \
                azure_server[0][1] else '0'
                result_dict['app_mem'] = azure_server[0][2] if \
                azure_server[0][2] else '0'
                result_dict['app_stor'] = azure_server[0][3] if \
                azure_server[0][3] else '0'
            oneclick_db.cursor.execute(PPT_queries.hyperscale_server_group.replace('%(?2)s', source_db))
            server_group = oneclick_db.cursor.fetchall()
            if server_group:
                result_dict['Hs_wn'] = str("{:,}".format(int(server_group[0][0]))) if server_group[0][0] else '2'
                result_dict['Hs_cn'] = str("{:,}".format(int(server_group[0][1]))) if server_group[0][1] else '2'
                result_dict['Hs_cre'] = str("{:,}".format(int(server_group[0][2]))) if server_group[0][2] else '2'
                result_dict['Hs_stor'] = str("{:,}".format(int(server_group[0][3]))) if server_group[0][3] else '2'
                result_dict['Hs_db'] = str("{:,}".format(int(server_group[0][4]))) if server_group[0][4] else '2'
                result_dict['Hs_app'] = str("{:,}".format(int(server_group[0][4]))) if server_group[0][4] else '2'
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating single server details.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.license_type)
            license_ = oneclick_db.cursor.fetchall()
            if license_:
                result_dict['azure_license_type'] = license_[0][0]
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating single server details.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.server_type)
            server_types = oneclick_db.cursor.fetchall()
            server_type = []
            if server_types:
                for sever in server_types:
                    if sever[0] is not None:
                        server_type.append(sever[0])
            result_dict['config_types'] = ', '.join(server_type)
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating server type.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.hyperscale_server_dtls)
            server_data = oneclick_db.cursor.fetchall()
            if server_data is not None:
                result_dict['HS_Compute'] = self.currencysymbol+str("{:,}".format(int(server_data[0][0]))) if server_data[0][0] else ''
                result_dict['HS_Storage'] = self.currencysymbol+str("{:,}".format(int(server_data[0][1]))) if server_data[0][1] else ''
                result_dict['HS_HA'] = self.currencysymbol+str("{:,}".format(int(server_data[0][2]))) if server_data[0][2] else ''
                result_dict['HS_DR'] = self.currencysymbol+str("{:,}".format(int(server_data[0][3]))) if server_data[0][3] else ''
                result_dict['HS_DevNE'] = self.currencysymbol+str("{:,}".format(int(server_data[0][4]))) if server_data[0][4] else ''
                result_dict['HS_Annual'] = self.currencysymbol+str("{:,}".format(int(server_data[0][5]))) if server_data[0][5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating hyperscale server details.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.total_server_dtls)
            server_data = oneclick_db.cursor.fetchall()
            if server_data is not None:
                result_dict['To_Cmpte'] = self.currencysymbol+str("{:,}".format(int(server_data[0][0]))) if server_data[0][0] else ''
                result_dict['To_Storage'] = self.currencysymbol+str("{:,}".format(int(server_data[0][1]))) if server_data[0][1] else ''
                result_dict['To_HA'] = self.currencysymbol+str("{:,}".format(int(server_data[0][2]))) if server_data[0][2] else ''
                result_dict['To_DR'] = self.currencysymbol+str("{:,}".format(int(server_data[0][3]))) if server_data[0][3] else ''
                result_dict['To_DevNE'] = self.currencysymbol+str("{:,}".format(int(server_data[0][4]))) if server_data[0][4] else ''
                result_dict['To_Annual'] = self.currencysymbol+str("{:,}".format(int(server_data[0][5]))) if server_data[0][5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating all server details.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.hyperscale_server_data)
            server_data = oneclick_db.cursor.fetchall()
            if server_data:
                # Hs_wn
                result_dict['Hs_wn'] = str("{:,}".format(int(server_data[0][0]))) if server_data[0][0] else '0'
                result_dict['Hs_cn'] = str("{:,}".format(int(server_data[0][1]))) if server_data[0][1] else '0'
                result_dict['Hs_cre'] = str("{:,}".format(int(server_data[0][2]))) if server_data[0][2] else '0'
                result_dict['Hs_stor'] = str("{:,}".format(int(server_data[0][3]))) if server_data[0][3] else '0'
                result_dict['Hs_db'] = str("{:,}".format(int(server_data[0][4]))) if server_data[0][4] else '0'
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating hyperscale server data.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.hyper_server_appls)
            server_app = oneclick_db.cursor.fetchall()
            if server_app:
                result_dict['HS_Apps'] = "{:,}".format(int(server_app[0][0])) if server_app[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating hyperscale server applications.", extra={"data": str(e)})


        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating single server data.", extra={"data": str(e)})

        return result_dict


    def onprem_license_cost(self,oneclick_db, result_dict):
        try:
            # License cost
            oneclick_db.cursor.execute(PPT_queries.slide_35_license)
            licenses = oneclick_db.cursor.fetchall()
            if licenses is not None:
                for license in licenses:
                    result_dict['1_LC'] = "{:,}".format(round(license[0])) if license[0] else ''
                    result_dict['2_LC'] = "{:,}".format(round(license[1])) if license[1] else ''
                    result_dict['3_LC'] = "{:,}".format(round(license[2])) if license[2] else ''
                    result_dict['4_LC'] = "{:,}".format(round(license[3])) if license[3] else ''
                    result_dict['5_LC'] = "{:,}".format(round(license[4])) if license[4] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating license cost details.", extra={"data": str(e)})

        try:
            # support per License cost
            oneclick_db.cursor.execute(PPT_queries.support_cost)
            licenses = oneclick_db.cursor.fetchall()
            if licenses is not None:
                for license in licenses:
                    result_dict['1_SC'] = self.currencysymbol + str("{:,}".format(round(license[0]))) if license[0] else \
                    license[0]
                    result_dict['2_SC'] = self.currencysymbol + str("{:,}".format(round(license[1]))) if license[1] else \
                    license[1]
                    result_dict['3_SC'] = self.currencysymbol + str("{:,}".format(round(license[2]))) if license[2] else \
                    license[2]
                    result_dict['4_SC'] = self.currencysymbol + str("{:,}".format(round(license[3]))) if license[3] else \
                    license[3]
                    result_dict['5_SC'] = self.currencysymbol + str("{:,}".format(round(license[4]))) if license[4] else \
                    license[4]
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating support cost details.", extra={"data": str(e)})

        try:
            # New Licenses
            oneclick_db.cursor.execute(PPT_queries.new_license)
            new_licenses = oneclick_db.cursor.fetchall()
            if new_licenses:
                for license in new_licenses:
                    result_dict['1_NL'] = "{:,}".format(round(license[0])) if license[0] else 0
                    result_dict['2_NL'] = "{:,}".format(round(license[1])) if license[1] else 0
                    result_dict['3_NL'] = "{:,}".format(round(license[2])) if license[2] else 0
                    result_dict['4_NL'] = "{:,}".format(round(license[3])) if license[3] else 0
                    result_dict['5_NL'] = "{:,}".format(round(license[4])) if license[4] else 0
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating New License details.", extra={"data": str(e)})

        try:
            # Total New License cost
            oneclick_db.cursor.execute(PPT_queries.total_new_license_cost)
            total_license = oneclick_db.cursor.fetchall()
            if total_license is not None:
                for license in total_license:
                    result_dict['1_CNL'] = self.currencysymbol + str("{:,}".format(round(license[0]))) if license[0] else 0
                    result_dict['2_CNL'] = self.currencysymbol + str("{:,}".format(round(license[1]))) if license[1] else 0
                    result_dict['3_CNL'] = self.currencysymbol + str("{:,}".format(round(license[2]))) if license[2] else 0
                    result_dict['4_CNL'] = self.currencysymbol + str("{:,}".format(round(license[3]))) if license[3] else 0
                    result_dict['5_CNL'] = self.currencysymbol + str("{:,}".format(round(license[4]))) if license[4] else 0
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total new license cost details.",
                              extra={"data": str(e)})

        try:
            # Total License Support Cost
            oneclick_db.cursor.execute(PPT_queries.total_license_support_cost)
            total_license = oneclick_db.cursor.fetchall()
            if total_license is not None:
                for license in total_license:
                    result_dict['1_TLSC'] = self.currencysymbol + str("{:,}".format(round(license[0]))) if license[0] else 0
                    result_dict['2_TLSC'] = self.currencysymbol + str("{:,}".format(round(license[1]))) if license[1] else 0
                    result_dict['3_TLSC'] = self.currencysymbol + str("{:,}".format(round(license[2]))) if license[2] else 0
                    result_dict['4_TLSC'] = self.currencysymbol + str("{:,}".format(round(license[3]))) if license[3] else 0
                    result_dict['5_TLSC'] = self.currencysymbol + str("{:,}".format(round(license[4]))) if license[4] else 0
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating total license support cost details.",
                              extra={"data": str(e)})

        oneclick_db.cursor.execute(PPT_queries.Discount_DL)
        disc_dl = oneclick_db.cursor.fetchall()
        if disc_dl:
            disc_dl_val = decimal.Decimal(disc_dl[0][0]).normalize()
            result_dict['1_DL'] = result_dict['2_DL'] = result_dict['3_DL'] =result_dict['4_DL'] = result_dict['5_DL'] = str(round(disc_dl_val)) + '%'
            result_dict['1_OD'] = result_dict['2_OD'] = result_dict['3_OD'] = result_dict['4_OD'] = result_dict['5_OD'] = str(round(disc_dl_val)) + '%'

        oneclick_db.cursor.execute(PPT_queries.SUL_Percent)
        sul_per = oneclick_db.cursor.fetchall()
        if sul_per is not None:
            result_dict['1_SUL'] = result_dict['2_SUL'] = result_dict['3_SUL'] = result_dict['4_SUL'] = result_dict['5_SUL'] = str(round(sul_per[0][0])) + '%'

        oneclick_db.cursor.execute(PPT_queries.List_DL)
        list_dl = oneclick_db.cursor.fetchall()
        if list_dl:
            result_dict['database_license_ee'] = self.currencysymbol + str("{:,}".format(round(list_dl[0][0])))

        return result_dict

    def roi_summary(self,oneclick_db, result_dict,app_name):
        global t_sav, t_ti, t_pdbac, t_otmc
        mapping_fields = {'sav_percent': Businesscase_Queries.savings_percent,
                          'sav_years': Businesscase_Queries.sav_years, 'Ot_tot': Businesscase_Queries.T_OTMC}

        for entry in mapping_fields.keys():
            try:
                oneclick_db.cursor.execute(mapping_fields.get(entry))
                values = oneclick_db.cursor.fetchall()
                if values:
                    if entry not in result_dict.keys():
                        if entry == 'Ot_tot':
                            result_dict[entry] = self.currencysymbol+str("{:,}".format(int(values[0][0]))) if values[0][0] else ''
                        else:
                            result_dict[entry] = values[0][0]
                else:
                    result_dict[entry] = ''
            except Exception as e:
                oneclick_db.cursor.execute("rollback")
                self.logger.error("Exception occurred while fetching " + entry, extra={"data": str(e)})

        cc_y1 = None
        cc_y2 = None
        cc_y3 = None
        cc_y4 = None
        cc_y5 = None
        try:
            oneclick_db.cursor.execute(Businesscase_Queries.on_prem_current_cost)
            on_prem_cost = oneclick_db.cursor.fetchall()
            if on_prem_cost:
                result_dict['Cc_y1'] = self.currencysymbol+str("{:,}".format(round(on_prem_cost[0][0]))) if on_prem_cost[0][0] else ''
                cc_y1 = on_prem_cost[0][0]
                result_dict['Cc_y2'] = self.currencysymbol+str("{:,}".format(round(on_prem_cost[0][1]))) if on_prem_cost[0][1] else ''
                cc_y2 = on_prem_cost[0][1]
                result_dict['Cc_y3'] = self.currencysymbol+str("{:,}".format(round(on_prem_cost[0][2]))) if on_prem_cost[0][2] else ''
                cc_y3 = on_prem_cost[0][2]
                result_dict['Cc_y4'] = self.currencysymbol+str("{:,}".format(round(on_prem_cost[0][3]))) if on_prem_cost[0][3] else ''
                cc_y4 = on_prem_cost[0][3]
                result_dict['Cc_y5'] = self.currencysymbol+str("{:,}".format(round(on_prem_cost[0][4]))) if on_prem_cost[0][4] else ''
                cc_y5 = on_prem_cost[0][4]
                '''
                lis = [on_prem_cost[0][0], on_prem_cost[0][1], on_prem_cost[0][2], on_prem_cost[0][3], on_prem_cost[0][4]]
                for l in lis:
                    if l is not None:
                        total = total + l
                if total > 0:
                    result_dict['T_CCOP'] = self.currencysymbol+str("{:,}".format(int(total))) if total else ''
                '''
                oneclick_db.cursor.execute(Businesscase_Queries.all_environments_cost)
                total_env_cost = oneclick_db.cursor.fetchall()
                if total_env_cost:
                    result_dict['Cc_tot'] = self.currencysymbol + str("{:,}".format(round(total_env_cost[0][0]))) if total_env_cost[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating on pren current cost", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(Businesscase_Queries.azure_cost_year)
            azure_cost_year = oneclick_db.cursor.fetchall()
            if azure_cost_year:
                result_dict['Ac_y1'] = self.currencysymbol+str("{:,}".format(round(azure_cost_year[0][0]))) if azure_cost_year[0][0] else ''
                result_dict['Ac_y2'] = self.currencysymbol+str("{:,}".format(round(azure_cost_year[0][0]))) if azure_cost_year[0][0] else ''
                result_dict['Ac_y3'] = self.currencysymbol+str("{:,}".format(round(azure_cost_year[0][0]))) if azure_cost_year[0][0] else ''
                result_dict['Ac_y4'] = self.currencysymbol+str("{:,}".format(round(azure_cost_year[0][0]))) if azure_cost_year[0][0] else ''
                result_dict['Ac_y5'] = self.currencysymbol+str("{:,}".format(round(azure_cost_year[0][0]))) if azure_cost_year[0][0] else ''
                if azure_cost_year[0][0]:
                    t_pdbac = (azure_cost_year[0][0]*5) if azure_cost_year[0][0] else 0
                    result_dict['Ac_tot'] = self.currencysymbol+str("{:,}".format(round(azure_cost_year[0][0]*5))) if azure_cost_year[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating on azure cost", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(Businesscase_Queries.one_time_migration,{'?1': app_name})
            one_time_migration = oneclick_db.cursor.fetchall()
            if one_time_migration:
                result_dict['Ot_y1'] = self.currencysymbol+str("{:,}".format(round(one_time_migration[0][0]))) if one_time_migration[0][0] else ''
                result_dict['Ot_tot'] = self.currencysymbol+str("{:,}".format(round(one_time_migration[0][0]))) if one_time_migration[0][0] else ''
                t_otmc = (one_time_migration[0][0]) if one_time_migration[0][0] else 0
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating on pren current cost", extra={"data": str(e)})

        investment_1st = None
        investment = None
        try:
            # 1st year investment
            oneclick_db.cursor.execute(Businesscase_Queries.total_investment_1st)
            year1 = oneclick_db.cursor.fetchall()
            year_total = 0
            if year1:
                result_dict['Ti_y1'] = self.currencysymbol+str("{:,}".format(round(year1[0][0]))) if year1[0][0] else '$0'
                investment_1st = year1[0][0]
                if year1[0][0] is not None:
                    year_total = year_total + year1[0][0]
            # remaining years investment
            oneclick_db.cursor.execute(Businesscase_Queries.total_investment)
            year = oneclick_db.cursor.fetchall()
            if year:
                investment = year[0][0]
                result_dict['Ti_y2'] = self.currencysymbol+str("{:,}".format(round(year[0][0]))) if year[0][0] else ''
                result_dict['Ti_y3'] = self.currencysymbol+str("{:,}".format(round(year[0][0]))) if year[0][0] else ''
                result_dict['Ti_y4'] = self.currencysymbol+str("{:,}".format(round(year[0][0]))) if year[0][0] else ''
                result_dict['Ti_y5'] = self.currencysymbol+str("{:,}".format(round(year[0][0]))) if year[0][0] else ''
                if year[0][0] is not None:
                    year_total = year_total + year[0][0]

            result_dict['Ti_tot'] = self.currencysymbol+str("{:,}".format(round(t_pdbac+t_otmc)))
            t_ti = int(t_pdbac+t_otmc)
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating total investment", extra={"data": str(e)})

        # Saving Calculations
        saving1 = None
        saving2 = None
        saving3 = None
        saving4 = None
        saving5 = None
        try:
            #1st year
            if cc_y1 is not None:
                if investment_1st is None:
                    result_dict['S_y1'] = cc_y1
                else:
                    result_dict['S_y1'] = cc_y1 - investment_1st
                saving1 = result_dict['S_y1']
                result_dict['S_y1'] = self.currencysymbol+str("{:,}".format(round(result_dict['S_y1']))) if result_dict['S_y1'] else ''
            # 2st year
            if cc_y2 is not None:
                if investment is None:
                    result_dict['S_y2'] = cc_y2
                else:
                    result_dict['S_y2'] = cc_y2 - investment
                saving2 = result_dict['S_y2']
                result_dict['S_y2'] = self.currencysymbol + str("{:,}".format(round(result_dict['S_y2']))) if result_dict['S_y2'] else ''

            # 3st year
            if cc_y3 is not None:
                if investment is None:
                    result_dict['S_y3'] = cc_y3
                else:
                    result_dict['S_y3'] = cc_y3 - investment
                saving3 = result_dict['S_y3']
                result_dict['S_y3'] = self.currencysymbol + str("{:,}".format(round(result_dict['S_y3']))) if result_dict['S_y3'] else ''

            # 4t year
            if cc_y4 is not None:
                if investment is None:
                    result_dict['S_y4'] = cc_y4
                else:
                    result_dict['S_y4'] = cc_y4 - investment
                saving4 = result_dict['S_y4']
                result_dict['S_y4'] = self.currencysymbol+str("{:,}".format(round(result_dict['S_y4']))) if result_dict['S_y4'] else ''
            # 5th year
            if cc_y5 is not None:
                if investment is None:
                    result_dict['S_y5'] = cc_y5
                else:
                    result_dict['S_y5'] = cc_y5 - investment
                saving5 = result_dict['S_y5']
                result_dict['S_y5'] = self.currencysymbol+str("{:,}".format(round(result_dict['S_y5']))) if result_dict['S_y5'] else ''
            saving_list = [saving1, saving2, saving3, saving4, saving5]
            total_savings = 0
            for item in saving_list:
                if item is not None:
                    total_savings = total_savings + item
            if total_savings > 0:
                result_dict['S_tot'] = self.currencysymbol+str("{:,}".format(round(total_savings))) if total_savings else ''
                t_sav = int(total_savings) if total_savings else 0
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating savings", extra={"data": str(e)})

        # Saving % calculation
        try:
            saving_percent = 0
            if saving1 is not None and cc_y1 is not None:
                psav_1 = round((saving1 / cc_y1) * 100, 0)
                result_dict['Sp_y1'] = str(psav_1) + '%'
                saving_percent = saving_percent + psav_1
            if saving2 is not None and cc_y2 is not None:
                psav_2 = round((saving2 / cc_y2) * 100, 0)
                result_dict['Sp_y2'] = str(psav_2) + '%'
                saving_percent = saving_percent + psav_2
            if saving3 is not None and cc_y2 is not None:
                psav_3 = round((saving3 / cc_y2) * 100, 0)
                result_dict['Sp_y3'] = str(psav_3) + '%'
                saving_percent = saving_percent + psav_3
            if saving4 is not None and cc_y4 is not None:
                psav_4 = round((saving4 / cc_y4) * 100, 0)
                result_dict['Sp_y4'] = str(psav_4) + '%'
                saving_percent = saving_percent + psav_4
            if saving5 is not None and cc_y5 is not None:
                psav_5 = round((saving5 / cc_y5) * 100, 0)
                result_dict['Sp_y5'] = str(psav_5) + '%'
                saving_percent = saving_percent + psav_5
            if saving_percent > 0:
                total_per = psav_5 + psav_4 + psav_3 + psav_2 + psav_1
                percentage = (total_per / 500) * 100
                rounded_percentage = round(percentage)
                debug_res = result_dict['sav_percent'] if result_dict['sav_percent'] else f'{rounded_percentage}%'
                result_dict['Sp_tot'] = debug_res
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating saving percentage", extra={"data": str(e)})

        try:
            if saving1 is not None and investment_1st is not None:
                result_dict['Roi_y1'] = str(round((saving1/investment_1st)*100, 0))+'%'
            if saving2 is not None and investment is not None:
                result_dict['Roi_y2'] = str(round((saving2 / investment) * 100, 0))+'%'
            if saving3 is not None and investment is not None:
                result_dict['Roi_y3'] = str(round((saving3 / investment) * 100, 0))+'%'
            if saving4 is not None and investment is not None:
                result_dict['Roi_y4'] = str(round((saving4 / investment) * 100, 0))+'%'
            if saving5 is not None and investment is not None:
                result_dict['Roi_y5'] = str(round((saving5 / investment) * 100, 0))+'%'

            result_dict['Roi_tot'] = str(round((t_sav/t_ti)*100))+'%'
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating roi percentage", extra={"data": str(e)})

        # savings after 1st year
        try:
            orcl_cost1 = None
            azure_cost = 0
            mig_cost = 0
            oneclick_db.cursor.execute(Businesscase_Queries.oracle_cost_1year)
            oracle_cost1 = oneclick_db.cursor.fetchall()
            if oracle_cost1:
                orcl_cost1 = oracle_cost1[0][0]
            oneclick_db.cursor.execute(Businesscase_Queries.azure_cst)
            azure_cst = oneclick_db.cursor.fetchall()
            if azure_cst:
                azure_cost = azure_cst[0][0]
            oneclick_db.cursor.execute(Businesscase_Queries.one_time_migration, {'?1': app_name})
            mig_cst = oneclick_db.cursor.fetchall()
            if mig_cst and mig_cst[0][0] is not None:
                mig_cost = mig_cst[0][0]
            if orcl_cost1 is not None:
                result_dict['sav_af_1st'] = self.currencysymbol+str("{:,}".format(round(orcl_cost1 - (azure_cost + mig_cost))))
            result_dict['sav_af_5th'] = result_dict['T_Sav'] if 'T_Sav' in result_dict else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating 1st and 5th year savings", extra={"data": str(e)})
        return result_dict

    def get_owner_name(self,df):
        owner = df["Owner"]
        owner_st = owner.split()
        if len(owner_st):
            for word in owner_st:
                if '@' in word:
                    find_word = word
                    break
            owner_name = re.split(find_word, owner)
            if len(owner_name):
                df["Owner"] = owner_name[0].strip()
            else:
                df["Owner"] = owner
        return df["Owner"]

if __name__ == '__main__':
    db_obj_ = Postgres.PostgresCls(is_oneclick_db=True, schema_name="analytics")
    db_obj_.db_connect()

    db_obj = Postgres.PostgresCls(is_oneclick_db=False, schema_name="analytics")
    db_obj.db_connect()
    r = PPTDetailsFetchCls().fetch_ppt_data()
