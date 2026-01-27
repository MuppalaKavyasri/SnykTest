import decimal
import re
from datetime import datetime

import pandas

import Config
from Queries import PPT_queries, AnalyticsReport
from Utils import Postgres

class FetchPptDetailsCls:
    def __init__(self):
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(PPT_queries.select_currency_type)
        currency = db_obj.cursor.fetchall()
        self.logger = Config.ConfigCls().get_logger('PPTGenerationCls')
        self.currencysymbol = currency[0][0].split(' ')[0] if currency else '$'

    def fetch_ppt_data(self):
        date_created = datetime.now().strftime('%d %b %Y')
        result = {}
        query_mapping = {'[Customer]': PPT_queries.customer, 'Customer_Exec_Name': PPT_queries.customer, 'svgVal': PPT_queries.svgVal,
                         'onPrem': PPT_queries.onPrem, 'azrCst': PPT_queries.azrCst, "migCst": PPT_queries.migCst, 'bunits': PPT_queries.bunits,
                         'oracle_dbs': PPT_queries.oracle_dbs, 'total_db': PPT_queries.total_db, 'apps': PPT_queries.apps, 'azureSingleServer': PPT_queries.azureSingleServer,
                         'fullyConverted': PPT_queries.fullyConverted, '[hyperscale]': PPT_queries.hyperscale, '[applications]': PPT_queries.applications,
                         'businessAreas': PPT_queries.businessAreas, 'selectedSchemas': PPT_queries.selectedSchemas, 'oracleDbs': PPT_queries.oracleDbs,
                         'oracle_db_object_analysis': PPT_queries.oracle_db_object_analysis,
                         'db_schemas': PPT_queries.db_schemas, 'dmap_person_hours': PPT_queries.dmap_person_hours, 'oracle_schemas': PPT_queries.oracle_schemas,
                         'dmap_automated_percent': PPT_queries.dmap_automated_percent, 'Cost_SC': PPT_queries.Cost_SC, 'Cost_DM': PPT_queries.Cost_DM,
                         'Cost_AR': PPT_queries.Cost_AR, 'Cost_AM': PPT_queries.Cost_AM, 'Cost_TL': PPT_queries.Cost_TL, 'Cost_DL': PPT_queries.Cost_DL,
                         'Cost_MC': PPT_queries.Cost_MC, 'tco_comparison_years': PPT_queries.tco_comparison_years,'yr_cst':PPT_queries.tco_comparison_years
                         }

        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj_ = Postgres.PostgresCls(is_oneclick_db=True, schema_name="analytics")
        db_obj_.db_connect()
        db_obj.cursor.execute(PPT_queries.fetch_slide_variables)
        variable_names = db_obj.cursor.fetchall()
        if variable_names is not None:
            for variable in variable_names:
                try:
                    if variable[0] in query_mapping.keys():
                        db_obj_.cursor.execute(query_mapping.get(variable[0]))
                        variable_data = db_obj_.cursor.fetchall()
                        if variable_data is not None:
                            result[variable[0]] = variable_data[0][0]
                            if variable[0] == 'total_db':
                                val = variable_data[0][0]
                                result[variable[0]] = str("{:0,}".format(val))
                            if variable[0] in ['Cost_SC', 'Cost_DM', 'Cost_AR', 'Cost_AM', 'Cost_TL', 'Cost_DL', 'Cost_MC']:
                                val = variable_data[0][0]
                                result[variable[0]] = self.currencysymbol+str("{:0,}".format(val)) if val is not None else ''
                            if variable[0] in ['svgVal','onPrem','azrCst','migCst']:
                                val =(float(variable_data[0][0]) / 1000000)
                                val_1 = round(val,2)
                                result[variable[0]] = self.currencysymbol + str(val_1)+ ' M'
                        else:
                            result[variable[0]] = ''
                except Exception as e:
                    self.logger.error("Failed to fetch "+variable[0], extra={"data": str(e)})
                    db_obj_.cursor.execute("rollback")
        result = self.oracle_footprint(db_obj_, result)
        result = self.schema_conversion_estimates(db_obj, db_obj_, result)
        result = self.data_migration_estimates(db_obj, db_obj_, result)
        result = self.application_remediation_estimates(db_obj_, result)
        result = self.application_cloud_migration(db_obj_, result)
        result = self.slide_14_db_object_analysis(db_obj_, result)
        result = self.application_details(db_obj_, result)
        result = self.oracle_cost_projection(db_obj_, result)
        result = self.hw_sw_cost_production(db_obj_, result)
        result = self.production_other_cost(db_obj_, result)
        result = self.onprem_license_cost(db_obj_, result)
        result = self.azure_postgres_db_cost(db_obj_, result)
        result = self.roi_summary(db_obj_, result)
        result['Date_Created'] = date_created

        if int(result['azureSingleServer']) !=0 and int(result['[hyperscale]']) !=0 :
            azure_db_word = 'DB' if int(result['azureSingleServer']) == 1 else 'DBs'
            hs_db_word = 'DB' if int(result['[hyperscale]']) == 1 else 'DBs'
            result['azureSingleServer'] = str(result['azureSingleServer']) +' Oracle '+azure_db_word+' can be migrated to Azure Single Server and remaining '+str(result['[hyperscale]']) +' '+hs_db_word+' to Hyperscale Server Group'
        elif int(result['azureSingleServer']) !=0 and int(result['[hyperscale]']) ==0:
            db_word = 'DB' if int(result['azureSingleServer']) == 1 else 'DBs'
            result['azureSingleServer'] = str(result['azureSingleServer']) + ' Oracle '+db_word+' can be migrated to Azure Single Server'
        elif int(result['azureSingleServer']) ==0 and int(result['[hyperscale]']) !=0:
            db_word = 'DB' if int(result['[hyperscale]']) == 1 else 'DBs'
            result['azureSingleServer'] = str(result['[hyperscale]']) + ' Oracle '+db_word+' can be migrated to Hyperscale Server Group'
        else:
            result['azureSingleServer'] = '0 Oracle DBs can be migrated to Azure Single Server and remaining 0 DBs to Hyperscale Server Group'
        return result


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


    def oracle_cost_projection(self,oneclick_db, result_dict):
        mapping_fields = {'total_cost_of_production': PPT_queries.total_cost_of_production, 'all_environments_cost': PPT_queries.all_environments_cost,
                          'orcl_svr_count': PPT_queries.orcl_svr_count, 'total_cpu': PPT_queries.total_cpu, 'cpu_cores_total': PPT_queries.total_cpu_cores,
                          'db_LR': PPT_queries.db_LR}

        for entry in mapping_fields.keys():
            try:
                oneclick_db.cursor.execute(mapping_fields.get(entry))
                values = oneclick_db.cursor.fetchall()
                if values:
                    if entry not in result_dict.keys():
                        if entry in ['total_cost_of_production', 'all_environments_cost']:
                            result_dict[entry] = self.currencysymbol+str("{:,}".format(values[0][0])) if values[0][0] else ''
                        else:
                            result_dict[entry] = values[0][0]
                else:
                    result_dict[entry] = ''
            except Exception as e:
                oneclick_db.cursor.execute("rollback")
                self.logger.error("Exception occurred while fetching " + entry, extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.env_summary)
            server = oneclick_db.cursor.fetchall()
            if server:
                result_dict['ha_cost_percent'] = str("{:,}".format(server[0][0]))+'%' if server[0][0] else ''
                result_dict['dr_cost_percent'] = str("{:,}".format(server[0][1]))+'%' if server[0][1] else ''
                result_dict['dt_cost_percent'] = str("{:,}".format(server[0][2]))+'%' if server[0][2] else ''
                result_dict['others_cost_percent'] = str("{:,}".format(server[0][3]))+'%' if server[0][3] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating environment summary data.", extra={"data": str(e)})


        try:
            oneclick_db.cursor.execute(PPT_queries.server_hw)
            servers = oneclick_db.cursor.fetchall()
            if servers is not None:
                for server in servers:
                    result_dict['1_SHW'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_SHW'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_SHW'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_SHW'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_SHW'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_SHW'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating sever hw data.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.hardware_refresh)
            servers = oneclick_db.cursor.fetchall()
            if len(servers):
                    result_dict['1_HR'] = self.currencysymbol+str("{:,}".format(round(servers[0][0]))) if servers[0][0] else ''
                    result_dict['2_HR'] = self.currencysymbol+str("{:,}".format(round(servers[0][1]))) if servers[0][1] else ''
                    result_dict['3_HR'] = self.currencysymbol+str("{:,}".format(round(servers[0][2]))) if servers[0][2] else ''
                    result_dict['4_HR'] = self.currencysymbol+str("{:,}".format(round(servers[0][3]))) if servers[0][3] else ''
                    result_dict['5_HR'] = self.currencysymbol+str("{:,}".format(round(servers[0][4]))) if servers[0][4] else ''
                    result_dict['T_HR'] = self.currencysymbol+str("{:,}".format(round(servers[0][5]))) if servers[0][5] else ''

        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating sever hardware refresh data.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.storage_maintenance_growth)
            storages = oneclick_db.cursor.fetchall()
            if storages is not None:
                for server in storages:
                    result_dict['1_Storage'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_Storage'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_Storage'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_Storage'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_Storage'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_Storage'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating Storage cost data.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.db_license_support)
            licenses = oneclick_db.cursor.fetchall()
            if licenses is not None:
                for server in licenses:
                    result_dict['1_Database'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_Database'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_Database'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_Database'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_Database'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_Database'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating db license data.", extra={"data": str(e)})

        try:
            # Network maintenance cost
            oneclick_db.cursor.execute(PPT_queries.nw_hw_maintenance)
            networks = oneclick_db.cursor.fetchall()
            if networks is not None:
                for server in networks:
                    result_dict['1_NHW'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_NHW'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_NHW'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_NHW'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_NHW'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_NHW'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating network maintenance cost.", extra={"data": str(e)})

        try:
            # Power cost
            oneclick_db.cursor.execute(PPT_queries.power_cost)
            power_dtls = oneclick_db.cursor.fetchall()
            if power_dtls is not None:
                for server in power_dtls:
                    result_dict['1_Power'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_Power'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_Power'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_Power'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_Power'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_Power'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating Power maintenance cost.", extra={"data": str(e)})

        try:
            # Facilitate & Data center cost
            oneclick_db.cursor.execute(PPT_queries.facilitate_datacenter_cost)
            cost_dtls = oneclick_db.cursor.fetchall()
            if cost_dtls is not None:
                for server in cost_dtls:
                    result_dict['1_Facilities'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_Facilities'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_Facilities'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_Facilities'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_Facilities'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_Facilities'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating data center facility cost.", extra={"data": str(e)})

        try:
            # Server Administration labor cost
            oneclick_db.cursor.execute(PPT_queries.administration_labour)
            admin_labour_cost = oneclick_db.cursor.fetchall()
            if admin_labour_cost is not None:
                for server in admin_labour_cost:
                    result_dict['1_SAL'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_SAL'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_SAL'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_SAL'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_SAL'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_SAL'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating server administration labour cost.", extra={"data": str(e)})

        try:
            # Production cost
            oneclick_db.cursor.execute(PPT_queries.production_cost)
            prod_cost = oneclick_db.cursor.fetchall()
            if prod_cost is not None:
                for server in prod_cost:
                    result_dict['1_PCost'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_PCost'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_PCost'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_PCost'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_PCost'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_PCost'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
                    result_dict['1_Production'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_Production'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_Production'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_Production'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_Production'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_Production'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating production cost.", extra={"data": str(e)})

        try:
            # High Availability
            oneclick_db.cursor.execute(PPT_queries.ha)
            ha = oneclick_db.cursor.fetchall()
            if ha is not None:
                for server in ha:
                    result_dict['1_HA'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_HA'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_HA'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_HA'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_HA'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_HA'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating HA details.", extra={"data": str(e)})

        try:
            # Disaster Recovery Cost
            oneclick_db.cursor.execute(PPT_queries.dr_cost)
            dr_cost = oneclick_db.cursor.fetchall()
            if dr_cost is not None:
                for server in dr_cost:
                    result_dict['1_DR'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_DR'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_DR'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_DR'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_DR'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_DR'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating disaster recovery cost.", extra={"data": str(e)})

        try:
            # Dev test Cost
            oneclick_db.cursor.execute(PPT_queries.dev_test_cost)
            dev_cost = oneclick_db.cursor.fetchall()
            if dev_cost is not None:
                for server in dev_cost:
                    result_dict['1_Dev_Test'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_Dev_Test'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_Dev_Test'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_Dev_Test'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_Dev_Test'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_Dev_Test'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating dev & test cost.", extra={"data": str(e)})

        try:
            # Other Cost
            oneclick_db.cursor.execute(PPT_queries.other_costs)
            other_costs = oneclick_db.cursor.fetchall()
            if other_costs is not None:
                for server in other_costs:
                    result_dict['1_Other_Env'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_Other_Env'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_Other_Env'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_Other_Env'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_Other_Env'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_Other_Env'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating other cost details.", extra={"data": str(e)})

        try:
            # Total Cost
            oneclick_db.cursor.execute(PPT_queries.total_costs)
            total_costs = oneclick_db.cursor.fetchall()
            if total_costs is not None:
                for server in total_costs:
                    result_dict['1_TCost'] = self.currencysymbol+str("{:,}".format(round(server[0]))) if server[0] else ''
                    result_dict['2_TCost'] = self.currencysymbol+str("{:,}".format(round(server[1]))) if server[1] else ''
                    result_dict['3_TCost'] = self.currencysymbol+str("{:,}".format(round(server[2]))) if server[2] else ''
                    result_dict['4_TCost'] = self.currencysymbol+str("{:,}".format(round(server[3]))) if server[3] else ''
                    result_dict['5_TCost'] = self.currencysymbol+str("{:,}".format(round(server[4]))) if server[4] else ''
                    result_dict['T_TCost'] = self.currencysymbol+str("{:,}".format(round(server[5]))) if server[5] else ''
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

    def slide_14_db_object_analysis(self,oneclick_db, result_dict):
        app_list = []
        try:
            query = AnalyticsReport.db_summary
            conversion_dataset = self.get_dataframe_tables(db_obj_=oneclick_db, query_=query)
            total_objects = int(conversion_dataset["Total Objects (Code + Storage + Special)"].sum())
            total_convertible_objects = int(conversion_dataset["Total Convertible Objects"].sum())

            dataset = pandas.read_sql(PPT_queries.oracle_db_object_analysis, oneclick_db.conn)
            dataset.loc['Total'] = dataset.sum(numeric_only=True, axis=0)
            dataset.fillna('', inplace=True)
            dataset.at['Total', 'Business Unit'] = 'Total'
            dataset.at['Total', '% Conversion'] = str(round((total_convertible_objects/total_objects) * 100))+'%'
            dataset['Tables'] = dataset['Tables'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset['Table Partitions'] = dataset['Table Partitions'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset['LOBs'] = dataset['LOBs'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset['Types'] = dataset['Types'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset['SP+FN'] = dataset['SP+FN'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset['LOC Code Objects'] = dataset['LOC Code Objects'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset['schema'] = dataset['schema'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset['DB Size (GB)'] = dataset['DB Size (GB)'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            dataset['Schema Conversion Effort (Man-Hrs)'] = dataset['Schema Conversion Effort (Man-Hrs)'].apply(lambda x: "{:,}".format(int(x)) if x != '' else '')
            apps = dataset.to_dict(orient='records')
            if apps is not None:
                for app in apps:
                    app_list.append(list(app.values()))

        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating db object analysis details.", extra={"data": str(e)})

        result_dict['oracle_db_object_analysis'] = app_list
        return result_dict


    def azure_postgres_db_cost(self,oneclick_db, result_dict):
        result_dict['dr_percent'] = '3%'
        try:
            oneclick_db.cursor.execute(PPT_queries.single_server_dtls)
            server_data = oneclick_db.cursor.fetchall()
            if server_data is not None:
                result_dict['SS_compute'] = self.currencysymbol+str("{:,}".format(int(server_data[0][0]))) if server_data[0][0] else ''
                result_dict['SS_Storage'] = self.currencysymbol+str("{:,}".format(int(server_data[0][1]))) if server_data[0][1] else ''
                result_dict['SS_HA'] = self.currencysymbol+str("{:,}".format(int(server_data[0][2]))) if server_data[0][2] else ''
                result_dict['SS_DR'] = self.currencysymbol+str("{:,}".format(int(server_data[0][3]))) if server_data[0][3] else ''
                result_dict['SS_DevNE'] = self.currencysymbol+str("{:,}".format(int(server_data[0][4]))) if server_data[0][4] else ''
                result_dict['SS_Annual'] = self.currencysymbol+str("{:,}".format(int(server_data[0][5]))) if server_data[0][5] else ''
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
                result_dict['HS_WN'] = str("{:,}".format(int(server_data[0][0]))) if server_data[0][0] else '0'
                result_dict['HS_CN'] = str("{:,}".format(int(server_data[0][1]))) if server_data[0][1] else '0'
                result_dict['HS_Cores'] = str("{:,}".format(int(server_data[0][2]))) if server_data[0][2] else '0'
                result_dict['HS_Stg'] = str("{:,}".format(int(server_data[0][3]))) if server_data[0][3] else '0'
                result_dict['HS_DB'] = str("{:,}".format(int(server_data[0][4]))) if server_data[0][4] else '0'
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

        try:
            oneclick_db.cursor.execute(PPT_queries.single_server_data)
            server_data = oneclick_db.cursor.fetchall()
            if server_data:
                result_dict['SS_Dbs'] = "{:,}".format(int(server_data[0][0])) if server_data[0][0] else ''
                result_dict['SS_Cores'] = "{:,}".format(int(server_data[0][1])) if server_data[0][1] else ''
                result_dict['SS_Stg'] = "{:,}".format(server_data[0][2]) if server_data[0][2] else ''

        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating single server data.", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.single_server_appls)
            server_app = oneclick_db.cursor.fetchall()
            if server_app:
                result_dict['SS_Apps'] = "{:,}".format(int(server_app[0][0])) if server_app[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while populating single server applications.", extra={"data": str(e)})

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

    def roi_summary(self,oneclick_db, result_dict):
        mapping_fields = {'sav_percent': PPT_queries.savings_percent,
                          'sav_years': PPT_queries.sav_years, 'T_OTMC': PPT_queries.T_OTMC}

        for entry in mapping_fields.keys():
            try:
                oneclick_db.cursor.execute(mapping_fields.get(entry))
                values = oneclick_db.cursor.fetchall()
                if values:
                    if entry not in result_dict.keys():
                        if entry == 'T_OTMC':
                            result_dict[entry] = self.currencysymbol+str("{:,}".format(int(values[0][0]))) if values[0][0] else ''
                        else:
                            result_dict[entry] = values[0][0]
                else:
                    result_dict[entry] = ''
            except Exception as e:
                oneclick_db.cursor.execute("rollback")
                self.logger.error("Exception occurred while fetching " + entry, extra={"data": str(e)})

        ccop_1 = None
        ccop_2 = None
        ccop_3 = None
        ccop_4 = None
        ccop_5 = None
        try:
            oneclick_db.cursor.execute(PPT_queries.on_prem_current_cost)
            on_prem_cost = oneclick_db.cursor.fetchall()
            if on_prem_cost:
                result_dict['1_CCOP'] = self.currencysymbol+str("{:,}".format(round(on_prem_cost[0][0]))) if on_prem_cost[0][0] else ''
                ccop_1 = on_prem_cost[0][0]
                result_dict['2_CCOP'] = self.currencysymbol+str("{:,}".format(round(on_prem_cost[0][1]))) if on_prem_cost[0][1] else ''
                ccop_2 = on_prem_cost[0][1]
                result_dict['3_CCOP'] = self.currencysymbol+str("{:,}".format(round(on_prem_cost[0][2]))) if on_prem_cost[0][2] else ''
                ccop_3 = on_prem_cost[0][2]
                result_dict['4_CCOP'] = self.currencysymbol+str("{:,}".format(round(on_prem_cost[0][3]))) if on_prem_cost[0][3] else ''
                ccop_4 = on_prem_cost[0][3]
                result_dict['5_CCOP'] = self.currencysymbol+str("{:,}".format(round(on_prem_cost[0][4]))) if on_prem_cost[0][4] else ''
                ccop_5 = on_prem_cost[0][4]
                oneclick_db.cursor.execute(PPT_queries.all_environments_cost)
                total_env_cost = oneclick_db.cursor.fetchall()
                if total_env_cost:
                    result_dict['T_CCOP'] = self.currencysymbol + str("{:,}".format(round(total_env_cost[0][0]))) if total_env_cost[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating on pren current cost", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.azure_cost_year)
            azure_cost_year = oneclick_db.cursor.fetchall()
            if azure_cost_year:
                result_dict['1_PDBAC'] = self.currencysymbol+str("{:,}".format(round(azure_cost_year[0][0]))) if azure_cost_year[0][0] else ''
                result_dict['2_PDBAC'] = self.currencysymbol+str("{:,}".format(round(azure_cost_year[0][0]))) if azure_cost_year[0][0] else ''
                result_dict['3_PDBAC'] = self.currencysymbol+str("{:,}".format(round(azure_cost_year[0][0]))) if azure_cost_year[0][0] else ''
                result_dict['4_PDBAC'] = self.currencysymbol+str("{:,}".format(round(azure_cost_year[0][0]))) if azure_cost_year[0][0] else ''
                result_dict['5_PDBAC'] = self.currencysymbol+str("{:,}".format(round(azure_cost_year[0][0]))) if azure_cost_year[0][0] else ''
                if azure_cost_year[0][0]:
                    t_pdbac = (azure_cost_year[0][0]*5) if azure_cost_year[0][0] else 0
                    result_dict['T_PDBAC'] = self.currencysymbol+str("{:,}".format(round(azure_cost_year[0][0]*5))) if azure_cost_year[0][0] else ''
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating on azure cost", extra={"data": str(e)})

        try:
            oneclick_db.cursor.execute(PPT_queries.one_time_migration)
            one_time_migration = oneclick_db.cursor.fetchall()
            if one_time_migration:
                result_dict['1_OTMC'] = self.currencysymbol+str("{:,}".format(round(one_time_migration[0][0]))) if one_time_migration[0][0] else ''
                result_dict['T_OTMC'] = self.currencysymbol+str("{:,}".format(round(one_time_migration[0][0]))) if one_time_migration[0][0] else ''
                t_otmc = (one_time_migration[0][0]) if one_time_migration[0][0] else 0
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating on pren current cost", extra={"data": str(e)})

        investment_1st = None
        investment = None
        try:
            # 1st year investment
            oneclick_db.cursor.execute(PPT_queries.total_investment_1st)
            year1 = oneclick_db.cursor.fetchall()
            year_total = 0
            if year1:
                result_dict['1_TI'] = self.currencysymbol+str("{:,}".format(round(year1[0][0]))) if year1[0][0] else ''
                investment_1st = year1[0][0]
                if year1[0][0] is not None:
                    year_total = year_total + year1[0][0]
            # remaining years investment
            oneclick_db.cursor.execute(PPT_queries.total_investment)
            year = oneclick_db.cursor.fetchall()
            if year:
                investment = year[0][0]
                result_dict['2_TI'] = self.currencysymbol+str("{:,}".format(round(year[0][0]))) if year[0][0] else ''
                result_dict['3_TI'] = self.currencysymbol+str("{:,}".format(round(year[0][0]))) if year[0][0] else ''
                result_dict['4_TI'] = self.currencysymbol+str("{:,}".format(round(year[0][0]))) if year[0][0] else ''
                result_dict['5_TI'] = self.currencysymbol+str("{:,}".format(round(year[0][0]))) if year[0][0] else ''
                if year[0][0] is not None:
                    year_total = year_total + year[0][0]

            result_dict['T_TI'] = self.currencysymbol+str("{:,}".format(round(t_pdbac+t_otmc)))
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
            if ccop_1 is not None:
                if investment_1st is None:
                    result_dict['1_Sav'] = ccop_1
                else:
                    result_dict['1_Sav'] = ccop_1 - investment_1st
                saving1 = result_dict['1_Sav']
                result_dict['1_Sav'] = self.currencysymbol+str("{:,}".format(round(result_dict['1_Sav']))) if result_dict['1_Sav'] else ''
            # 2st year
            if ccop_2 is not None:
                if investment is None:
                    result_dict['2_Sav'] = ccop_2
                else:
                    result_dict['2_Sav'] = ccop_2 - investment
                saving2 = result_dict['2_Sav']
                result_dict['2_Sav'] = self.currencysymbol + str("{:,}".format(round(result_dict['2_Sav']))) if result_dict['2_Sav'] else ''

            # 3st year
            if ccop_3 is not None:
                if investment is None:
                    result_dict['3_Sav'] = ccop_3
                else:
                    result_dict['3_Sav'] = ccop_3 - investment
                saving3 = result_dict['3_Sav']
                result_dict['3_Sav'] = self.currencysymbol + str("{:,}".format(round(result_dict['3_Sav']))) if result_dict['3_Sav'] else ''

            # 4t year
            if ccop_4 is not None:
                if investment is None:
                    result_dict['4_Sav'] = ccop_4
                else:
                    result_dict['4_Sav'] = ccop_4 - investment
                saving4 = result_dict['4_Sav']
                result_dict['4_Sav'] = self.currencysymbol+str("{:,}".format(round(result_dict['4_Sav']))) if result_dict['4_Sav'] else ''
            # 5th year
            if ccop_5 is not None:
                if investment is None:
                    result_dict['5_Sav'] = ccop_5
                else:
                    result_dict['5_Sav'] = ccop_5 - investment
                saving5 = result_dict['5_Sav']
                result_dict['5_Sav'] = self.currencysymbol+str("{:,}".format(round(result_dict['5_Sav']))) if result_dict['5_Sav'] else ''
            saving_list = [saving1, saving2, saving3, saving4, saving5]
            total_savings = 0
            for item in saving_list:
                if item is not None:
                    total_savings = total_savings + item
            if total_savings > 0:
                result_dict['T_Sav'] = self.currencysymbol+str("{:,}".format(round(total_savings))) if total_savings else ''
                t_sav = int(total_savings) if total_savings else 0
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating savings", extra={"data": str(e)})

        # Saving % calculation
        try:
            saving_percent = 0
            if saving1 is not None and ccop_1 is not None:
                psav_1 = round((saving1 / ccop_1) * 100, 0)
                result_dict['1_PSav'] = str(psav_1) + '%'
                saving_percent = saving_percent + psav_1
            if saving2 is not None and ccop_2 is not None:
                psav_2 = round((saving2 / ccop_2) * 100, 0)
                result_dict['2_PSav'] = str(psav_2) + '%'
                saving_percent = saving_percent + psav_2
            if saving3 is not None and ccop_3 is not None:
                psav_3 = round((saving3 / ccop_3) * 100, 0)
                result_dict['3_PSav'] = str(psav_3) + '%'
                saving_percent = saving_percent + psav_3
            if saving4 is not None and ccop_4 is not None:
                psav_4 = round((saving4 / ccop_4) * 100, 0)
                result_dict['4_PSav'] = str(psav_4) + '%'
                saving_percent = saving_percent + psav_4
            if saving5 is not None and ccop_5 is not None:
                psav_5 = round((saving5 / ccop_5) * 100, 0)
                result_dict['5_PSav'] = str(psav_5) + '%'
                saving_percent = saving_percent + psav_5
            if saving_percent > 0:
                result_dict['T_PSav'] = result_dict['sav_percent']
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating saving percentage", extra={"data": str(e)})

        try:
            if saving1 is not None and investment_1st is not None:
                result_dict['1_ROI'] = str(round((saving1/investment_1st)*100, 0))+'%'
            if saving2 is not None and investment is not None:
                result_dict['2_ROI'] = str(round((saving2 / investment) * 100, 0))+'%'
            if saving3 is not None and investment is not None:
                result_dict['3_ROI'] = str(round((saving3 / investment) * 100, 0))+'%'
            if saving4 is not None and investment is not None:
                result_dict['4_ROI'] = str(round((saving4 / investment) * 100, 0))+'%'
            if saving5 is not None and investment is not None:
                result_dict['5_ROI'] = str(round((saving5 / investment) * 100, 0))+'%'

            result_dict['T_ROI'] = str(round((t_sav/t_ti)*100))+'%'
        except Exception as e:
            oneclick_db.cursor.execute("rollback")
            self.logger.error("Exception occurred while calculating roi percentage", extra={"data": str(e)})

        # savings after 1st year
        try:
            orcl_cost1 = None
            azure_cost = 0
            mig_cost = 0
            oneclick_db.cursor.execute(PPT_queries.oracle_cost_1year)
            oracle_cost1 = oneclick_db.cursor.fetchall()
            if oracle_cost1:
                orcl_cost1 = oracle_cost1[0][0]
            oneclick_db.cursor.execute(PPT_queries.azure_cst)
            azure_cst = oneclick_db.cursor.fetchall()
            if azure_cst:
                azure_cost = azure_cst[0][0]
            oneclick_db.cursor.execute(PPT_queries.one_time_migration)
            mig_cst = oneclick_db.cursor.fetchall()
            if mig_cst and mig_cst[0][0] is not None:
                mig_cost = mig_cst[0][0]
            if orcl_cost1 is not None:
                result_dict['sav_af_1st'] = self.currencysymbol+str("{:,}".format(round(orcl_cost1 - (azure_cost + mig_cost))))
            result_dict['sav_af_5th'] = result_dict['T_Sav']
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
    r = FetchPptDetailsCls().fetch_ppt_data()
    print(r)