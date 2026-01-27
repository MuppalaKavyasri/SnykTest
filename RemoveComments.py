import os
import re
import shutil

import pandas as pd
import sqlparse

import Config
import json

class RemoveCommentsCls:
    counter = 0
    package_block = {}
    procedure_block = {}
    function_block = {}
    trigger_block = {}
    table_block = {}
    view_block = {}

    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('RemoveComments')

    @classmethod
    def to_return_initialized_variables(cls, object_type):
        try:
            if object_type.lower() == 'package':
                RemoveCommentsCls.counter, RemoveCommentsCls.package_block = 0, {}
                return RemoveCommentsCls.counter, RemoveCommentsCls.package_block
            elif object_type.lower() == 'procedure':
                RemoveCommentsCls.counter, RemoveCommentsCls.procedure_block = 0, {}
                return RemoveCommentsCls.counter, RemoveCommentsCls.procedure_block
            elif object_type.lower() == 'function':
                RemoveCommentsCls.counter, RemoveCommentsCls.function_block = 0, {}
                return RemoveCommentsCls.counter, RemoveCommentsCls.function_block
            elif object_type.lower() == 'trigger':
                RemoveCommentsCls.counter, RemoveCommentsCls.trigger_block = 0, {}
                return RemoveCommentsCls.counter, RemoveCommentsCls.trigger_block
            elif object_type.lower() == 'table':
                RemoveCommentsCls.counter, RemoveCommentsCls.table_block = 0, {}
                return RemoveCommentsCls.counter, RemoveCommentsCls.table_block
            elif object_type.lower() == 'view':
                RemoveCommentsCls.counter, RemoveCommentsCls.view_block = 0, {}
                return RemoveCommentsCls.counter, RemoveCommentsCls.view_block
            else:
                raise ValueError(f'Invalid object_type: {object_type}')
        except Exception as e:
            print(str(e))

    @classmethod
    def to_return_updated_variables(cls, run_id, object_type):
        try:
            if object_type.lower() == 'package':
                if len(RemoveCommentsCls.package_block) > 0:
                    return RemoveCommentsCls.counter, RemoveCommentsCls.package_block
                else:
                    RemoveCommentsCls.package_block, RemoveCommentsCls.counter = RemoveCommentsCls().to_read_comments_block_json_file(run_id=run_id,
                                                                                          object_type=object_type)
                    return RemoveCommentsCls.counter, RemoveCommentsCls.package_block
            elif object_type.lower() == 'procedure':
                if len(RemoveCommentsCls.procedure_block) > 0:
                    return RemoveCommentsCls.counter, RemoveCommentsCls.procedure_block
                else:
                    RemoveCommentsCls.procedure_block, RemoveCommentsCls.counter = RemoveCommentsCls().to_read_comments_block_json_file(run_id=run_id,
                                                                                          object_type=object_type)
                    return RemoveCommentsCls.counter, RemoveCommentsCls.procedure_block
            elif object_type.lower() == 'function':
                if len(RemoveCommentsCls.function_block) > 0:
                    return RemoveCommentsCls.counter, RemoveCommentsCls.function_block
                else:
                    RemoveCommentsCls.function_block, RemoveCommentsCls.counter = RemoveCommentsCls().to_read_comments_block_json_file(run_id=run_id,
                                                                                          object_type=object_type)
                    return RemoveCommentsCls.counter, RemoveCommentsCls.function_block
            elif object_type.lower() == 'trigger':
                if len(RemoveCommentsCls.trigger_block) > 0:
                    return RemoveCommentsCls.counter, RemoveCommentsCls.trigger_block
                else:
                    RemoveCommentsCls.trigger_block, RemoveCommentsCls.counter = RemoveCommentsCls().to_read_comments_block_json_file(run_id=run_id,
                                                                                          object_type=object_type)
                    return RemoveCommentsCls.counter, RemoveCommentsCls.trigger_block
            elif object_type.lower() == 'table':
                if len(RemoveCommentsCls.table_block) > 0:
                    return RemoveCommentsCls.counter, RemoveCommentsCls.table_block
                else:
                    RemoveCommentsCls.table_block, RemoveCommentsCls.counter = RemoveCommentsCls().to_read_comments_block_json_file(run_id=run_id,
                                                                                          object_type=object_type)
                    return RemoveCommentsCls.counter, RemoveCommentsCls.table_block
            elif object_type.lower() == 'view':
                if len(RemoveCommentsCls.view_block) > 0:
                    return RemoveCommentsCls.counter, RemoveCommentsCls.view_block
                else:
                    RemoveCommentsCls.view_block, RemoveCommentsCls.counter = RemoveCommentsCls().to_read_comments_block_json_file(run_id=run_id,
                                                                                          object_type=object_type)
                    return RemoveCommentsCls.counter, RemoveCommentsCls.view_block
            else:
                raise ValueError(f'Invalid object_type: {object_type}')
        except Exception as e:
            print(str(e))

    def to_replace_comments_with_dmap_placeholder(self, plsql_code, reset, object_type, run_id):
        comments_block = {}
        original_ddl = plsql_code
        try:
            if '\r\n' in plsql_code or '\\r\\n' in plsql_code:
                plsql_code = plsql_code.replace('\r\n', '').replace('\\r\\n', '')

            # self.logger.info('started replacing comments with dmap placeholders', extra={'data': object_type})
            if reset:
                RemoveCommentsCls.counter, comments_block = RemoveCommentsCls.to_return_initialized_variables(object_type)
            else:
                RemoveCommentsCls.counter, comments_block = RemoveCommentsCls.to_return_updated_variables(run_id,
                                                                                                          object_type)

            ignore_patterns = [
                r"-- REVOKE ALL ON.*?;",
                r"--DMAP Converted Package End",
                r"-- PGV moved types start",
                r"-- PGV moved types end",
                r"--\s*PRAGMA\s+AUTONOMOUS_TRANSACTION\s*;",
                r'--Dmap moved type (?:current package|other package)\s+\w+;',
                r"--.*?\|\|",
                r"--[-]*\';$",
            ]
            single_quotes_pattern = {
                "%#raise_notice_pattern_1#%": r"''\''",
                "%#raise_notice_pattern_2#%": r"''\\''",
                "%#raise_notice_pattern_3#%": r"'\'",
                "%#raise_notice_pattern_4#%": r"'\\'",
                "%#single_quote_pattern_5#%": r"'\'"
            }

            body_pattern = r'\$body\$'
            replaced_str = re.sub(body_pattern, '$#body#$', str(plsql_code), flags=re.IGNORECASE)
            replaced_str = replaced_str.replace('$$', '$##$')

            # replace below patterns in ddl
            pattern1 = r"(RAISE NOTICE\s+'.*?)(''\\'')(.*)"        # ''\''
            pattern2 = r"(RAISE NOTICE\s+'.*?)(''\\\\'')(.*)"      # ''\\''
            pattern3 = r"(RAISE NOTICE\s+'.*?)('\\')(.*)"          # '\'
            pattern4 = r"(RAISE NOTICE\s+'.*?)('\\\\')(.*)"        # '\\'

            replaced_str = re.sub(pattern1, r"\1%#raise_notice_pattern_1#%\3", replaced_str)
            replaced_str = re.sub(pattern2, r"\1%#raise_notice_pattern_2#%\3", replaced_str)
            replaced_str = re.sub(pattern3, r"\1%#raise_notice_pattern_3#%\3", replaced_str)
            replaced_str = re.sub(pattern4, r"\1%#raise_notice_pattern_4#%\3", replaced_str)

            replaced_str = replaced_str.replace(r"'\'", "%#single_quote_pattern_5#%")

            pragma_flag = False
            match = re.search(r"--\s*PRAGMA\s+AUTONOMOUS_TRANSACTION\s*;", replaced_str, flags=re.IGNORECASE)
            if match:
                pragma_flag = True

            statements = sqlparse.parse(replaced_str)
            for statement in statements:
                tokens = list(statement.flatten())
                i = 0
                while i < len(tokens):
                    if str(tokens[i].ttype) in ['Token.Comment.Multiline', 'Token.Comment.Single']:
                        placeholder = f'%#dmap_comment_{RemoveCommentsCls.counter}#%'
                        comment = str(tokens[i].value)
                        # to replace single quotes values in raise notice
                        if any(key in comment for key in single_quotes_pattern):
                            for key, value in single_quotes_pattern.items():
                                if key in comment:
                                    modified_comment = comment.replace(key, value)
                                    replaced_str = re.sub(re.escape(comment), modified_comment, replaced_str, count=1)
                                    comment = modified_comment

                        matched = any(re.search(pattern, comment, re.IGNORECASE) for pattern in ignore_patterns)
                        if not matched:
                            if pragma_flag:
                                pg_comment = comment.replace("'", "''")
                                replaced_str = re.sub(re.escape(comment), lambda _: pg_comment, replaced_str, count=1)
                                comment = comment.replace("'", "''")

                            comments_block[placeholder] = comment
                            if comment.endswith('\n'):
                                replaced_str = re.sub(re.escape(comment), placeholder + '\n', replaced_str, count=1)
                                RemoveCommentsCls.counter += 1
                            else:
                                replaced_str = re.sub(re.escape(comment), placeholder, replaced_str, count=1)
                                RemoveCommentsCls.counter += 1
                    i += 1

            replaced_str = replaced_str.replace('$##$', '$$')
            replaced_str = replaced_str.replace('$#body#$', '$body$')
            for key, value in single_quotes_pattern.items():
                replaced_str = replaced_str.replace(key, value)
            return comments_block, replaced_str

        except Exception as e:
            self.logger.error('Exception occurred while replacing comments', extra={'data': str(e)})
            return comments_block, original_ddl

    def to_replace_dmap_placeholders_with_actual_comments(self, comments_block, plsql_code):
        modified_sql = plsql_code
        try:
            for placeholder, value in comments_block.items():
                modified_sql = re.sub(re.escape(placeholder), lambda match: value, modified_sql)
            return modified_sql
        except Exception as e:
            self.logger.error('Exception occurred while replacing dmap placeholders', extra={'data': str(e)})
            return plsql_code

    def to_save_comments_block_to_json_files(self, run_id, object_type, comments_block):
        self.logger.info('Saving comments_block dictionary into the json file', extra={'data': f'{run_id}, {object_type}'})
        try:
            file_name = f'{object_type.upper()}_{run_id}_placeholders.json'
            dump_dir_name = str(Config.ConfigCls().get_token('ORA2PG', 'dump.dir.format')) + str(run_id)
            full_dir_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'), dump_dir_name)
            file_name_path = os.path.join(full_dir_path, file_name)

            with open(file_name_path, 'w') as file:
                json.dump(comments_block, file)
        except Exception as e:
            self.logger.error('Exception occurred while saving comments to json file', extra={'data': str(e)})

    def to_read_comments_block_json_file(self, run_id,  object_type):
        self.logger.info('Reading comments_block dictionary from json file', extra={'data': f'{run_id}, {object_type}'})
        comments_block = {}
        try:
            file_name = f'{object_type.upper()}_{run_id}_placeholders.json'
            dump_dir_name = str(Config.ConfigCls().get_token('ORA2PG', 'dump.dir.format')) + str(run_id)
            full_dir_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'), dump_dir_name)
            file_name_path = os.path.join(full_dir_path, file_name)
            with open(file_name_path, 'r') as file:
                comments_block = json.load(file)
            return comments_block, RemoveCommentsCls.counter
        except Exception as e:
            self.logger.error('Exception occurred while reading comments from json file', extra={'data': str(e)})
            return comments_block, RemoveCommentsCls.counter

    def replace_dmap_placeholders_in_input_file_and_create_output_file(self, run_id):
        try:
            dump_dir_name = str(Config.ConfigCls().get_token('ORA2PG', 'dump.dir.format')) + str(run_id)
            full_dir_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'), dump_dir_name)
            sql_files = [file for file in os.listdir(full_dir_path) if file.endswith('.sql')]

            for file in sql_files:
                obj_type = file.split('_')[0]
                if obj_type.lower() not in ['package', 'procedure', 'function', 'trigger', 'table', 'view']:
                    continue

                file_path = os.path.join(full_dir_path, file)
                output_file_name = f'Output_{file}'
                output_file_path = os.path.join(full_dir_path, output_file_name)
                comments_block, ddl = self.to_replace_comments_with_dmap_placeholder(plsql_code='', reset=False,
                                                                                    object_type=obj_type, run_id=run_id)

                with open(file_path, 'r') as file_r:
                    sql = file_r.read()

                converted_sql = self.to_replace_dmap_placeholders_with_actual_comments(comments_block, sql)
                with open(output_file_path, 'w') as file_w:
                    file_w.write(converted_sql)
        except Exception as e:
            self.logger.error("Exception occurred while creating output file based on input file",
                              extra={'data': str(run_id)})

    def create_all_construct_dmap_file_by_reading_dat_files(self, run_id,custom_type=None):
        try:
            self.logger.info("Started creating all construct dmap file", extra={'data': run_id})
            dump_dir_name = str(Config.ConfigCls().get_token('ORA2PG', 'dump.dir.format')) + str(run_id)
            full_dir_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'), dump_dir_name)
            if custom_type:
                object_types = [custom_type.upper()]
            else:
                object_types = ['TABLE', 'FUNCTION', 'PROCEDURE', 'TRIGGER', 'VIEW', 'PACKAGE']
            for object_type in object_types:
                source_file = os.path.join(full_dir_path, f"{object_type}_output_part_report_all_constructs_dmap.sql")
                destination_file = os.path.join(full_dir_path, f"{object_type}_output_part_report_all_constructs_dmap_bk.sql")
                try:
                    shutil.copyfile(source_file, destination_file)
                except Exception as e:
                    self.logger.error("Exception occurred while copying all construct dmap file ",
                                      extra={'data': str(e)})
                file_path = os.path.join(full_dir_path, f"{object_type}_output_part_report_LOAD_CACHE.DAT")
                dat_df = pd.read_csv(file_path, index_col=0)
                if 'DMAP_OUTPUT' in dat_df.columns:
                    dat_df = dat_df[
                        dat_df['OBJECT_NAME'].notna() & (dat_df['OBJECT_NAME'].astype(str).str.strip() != '')]
                    dataset_ = dat_df[['DMAP_OUTPUT']].dropna()
                    sql = dataset_.to_csv(
                        path_or_buf=None,
                        header=False,
                        index=False,
                        encoding='utf-8',
                        sep=' ',
                        quoting=0,
                        quotechar=' ',
                        line_terminator='\n'
                    )
                    with open(source_file, 'w') as file_w:
                        file_w.write(sql)
            self.logger.info("Created all construct dmap file", extra={'data': run_id})
        except Exception as e:
            self.logger.error("Exception occurred while creating all construct dmap file", extra={'data': str(e)})


if __name__ == '__main__':
    run_id = ""
    RemoveCommentsCls().create_all_construct_dmap_file_by_reading_dat_files('20250312065923')