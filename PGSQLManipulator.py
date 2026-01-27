from pathlib import Path
import sqlparse
import re

import PGSQLManipulator
from Utils import Utility
import Utils.CommonUtils
import Config
from DmapCore import OMAPManipulateToken


class PGSQLManipulatorCls:

    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('PGSQLManipulator')

    def process(self):
        log_data = {}
        try:
            output_file = str(Path(__file__).cwd() / Config.ConfigCls().getoutputfile())
            output_file_write = open(output_file, 'w')
            file = str(Path(__file__).cwd() / Config.ConfigCls().getinputfile())
            log_data["input_file"] = str(file)
            self.logger.debug("Reading sql statements in file '" + str(file)+"'.", extra={"data": log_data})
            file_data = open(file, 'r').read()
            sql_list = file_data.split(";")
            self.logger.debug("Found "+str(len(sql_list))+"sql statements.", extra={"data": log_data})
            self.logger.debug("Converting stmts in sql file...", extra={"data": log_data})
            construct_list = Utils.CommonUtils.get_construct_list_for_manipulate_token(None, False, False,
                                                                                       ["oracle", "mssql"])
            for idx, stmts in enumerate(sql_list):
                stmts += ';'
                self.logger.debug("Parsing staments..", extra={"data": log_data})
                tmp_stmts = sqlparse.parse(stmts)
                for stmt in tmp_stmts:
                    log_data["stmt"] = str(stmt)
                    for idx, token in enumerate(stmt):
                        self.logger.debug("Checking for 'COMMENT' objs in stmt.", extra={"data": log_data})
                        if Utility.UtilCls().is_comment(token) and re.match(r'^\/\*[\w\W]*\*\/$', str(token).strip(), re.I):
                                ls = str(token).split('/*')
                                content = ""
                                self.logger.debug("Fetching sql statement between the comments.", extra={"data": log_data})
                                for idg, singlecomment in enumerate(ls):
                                    if '.]' in str(singlecomment):
                                        first_part = str(singlecomment).index('.]')
                                        end = str(singlecomment).index('*/')
                                        start = str(singlecomment)[0:first_part] + '.]'
                                        sql_content = str(singlecomment)[first_part + 2:end]
                                        postgres_obj = []
                                        self.logger.debug("Invoking the Manipulate token for transformation",
                                                          extra={"data": log_data})
                                        sql_list = OMAPManipulateToken.OMAPManipulateToken().\
                                            manipulate(statement=sql_content, postgre_obj=postgres_obj,
                                                       construct_list=construct_list)
                                        sql_content = ''.join(map(str, sql_list))
                                        self.logger.debug("Adding comments..", extra={"data": log_data})
                                        if sql_content.strip():
                                            self.logger.debug("Converted by OMAP successfully.", extra={"data": log_data})
                                            content += '/* START OMAP CONVERSION */\n'
                                            content += '/*' + start.strip() + '*/'
                                            content += '\n' + sql_content.strip() + ';'
                                            content += '\n/* END OMAP CONVERSION */\n'
                                        else:
                                            content += '/*' + start.strip() + '*/\n'
                                    else:
                                        if len(ls[idg]) > 0:
                                            content += "/*"+ls[idg]
                                token = content
                        log_data["output_file"] = str(output_file)
                        self.logger.debug("Writing converted tokens into output file.", extra={"data": log_data})
                        log_data.pop("output_file")
                        output_file_write.write(str(token))
            output_file_write.close()

        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while proceesing statements.", extra={"data": log_data})
            print(e)

    if __name__ == '__main__':
        PGSQLManipulator.PGSQLManipulatorCls().process()
