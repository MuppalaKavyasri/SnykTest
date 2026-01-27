import re

import sqlparse
from sqlparse.tokens import Keyword, Token
import Config
import GlobalVarHandle
import RemoveComments


class HandleGlobalTypeCls:
    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('GlobalTypesProcFun')

    def manage_global_type_insertions(self, schema_name, global_types, block_tokens, run_id, all_tables_views, object_name, proc_fun_existing_types, object_type):
        """
        Processes each token in function or procedure ddl
        checks the reference variable in global package type dict
        insert the global package type value into the procedure or function ddl
        """
        try:
            modified_tokens = []
            modified_sql = ''
            i = 0
            is_place = 0
            dec_place = 0
            found_is = False
            found_declare = False
            analyse_tokens_start = False
            pgv_start, pgv_end = False, False
            found_proc_fun = False
            global_all_types_dict = {}
            all_record_types = []
            package_state = ''
            while i < len(block_tokens):
                token = block_tokens[i]
                if str(token.ttype) not in ['Token.Text.Whitespace', 'Token.Text.Whitespace.Newline']:
                    if not pgv_end and (is_place > 0 or dec_place > 0):
                        modified_tokens.insert(max(is_place, dec_place), '\n-- PGV moved types end\n')
                        pgv_end = True

                    if token.ttype is Keyword and token.value.upper() in ['PROCEDURE', 'FUNCTION'] and not found_proc_fun:
                        analyse_tokens_start = True
                        found_proc_fun = True

                    if token.ttype is Keyword and token.value.upper() in ['IS', 'AS'] and not found_is:
                        modified_tokens.append(token)
                        is_place = len(modified_tokens)
                        found_is = True

                    elif token.ttype is Keyword and token.value.upper() in ['DECLARE'] and not found_declare:
                        modified_tokens.append(token)
                        dec_place = len(modified_tokens)
                        found_declare = True

                    # to check global package types
                    elif analyse_tokens_start and token.ttype is Token.Name and \
                            any(token.value.upper() == var_name and schema_name.upper() == schema for schema, pkg, var_name
                                in global_types.keys()):
                        if i > 4 and block_tokens[i - 1].value == '.' and block_tokens[i - 3].value == '.':
                            schema_preceding = str(block_tokens[i - 4])
                            package_preceding = str(block_tokens[i - 2])
                        elif i > 2 and block_tokens[i - 1].value == '.' and block_tokens[i - 3].value != '.':
                            schema_preceding = schema_name
                            package_preceding = str(block_tokens[i - 2])
                        else:
                            # means not package type
                            schema_preceding = ''
                            package_preceding = ''
                        if schema_preceding != '' and package_preceding != '':
                            package_state = f'other package {package_preceding}'
                            if any(token.value.upper() == var_name and schema_preceding.upper() == schema and package_preceding.upper() == pkg for schema, pkg, var_name in global_types.keys()):
                                key = (schema_preceding.upper(), package_preceding.upper(), token.value.upper())
                                dict_value = GlobalVarHandle.GlobalVarHandleCls().insertion_value(global_types, key)
                                if dict_value.strip().lower() not in proc_fun_existing_types:
                                    if '%rowtype' in dict_value.lower() or 'is record' in dict_value.lower():
                                        dict_value = GlobalVarHandle.GlobalVarHandleCls().to_add_pkg_name_for_rowtype_value(package_preceding, dict_value)
                                    if is_place > 0 or dec_place > 0:
                                        max_len = max(is_place, dec_place)
                                        comment_line = f'\n--Dmap moved type {package_state};\n'
                                        modified_tokens.insert(max_len, dict_value)
                                        modified_tokens.insert(max_len, comment_line)
                                        global_types.pop(key, None)
                                        if 'type' in dict_value.lower() and ('is record' in dict_value.lower() or not any(
                                                excluded in dict_value.lower() for excluded in
                                                ['%type', '% type', '%rowtype'])):
                                            modified_tokens, all_record_types = GlobalVarHandle.GlobalVarHandleCls().to_get_collection_type_variable(
                                                schema_preceding, package_preceding, global_types, modified_tokens,
                                                max_len,
                                                dict_value, all_record_types, all_tables_views, package_state,
                                                object_name, object_type, proc_fun_existing_types)
                                        elif '%rowtype' in dict_value.lower():
                                            all_record_types = GlobalVarHandle.GlobalVarHandleCls().to_list_all_record_types(
                                                schema_preceding, package_preceding, dict_value, all_record_types,
                                                all_tables_views, object_name, object_type)
                                            modified_tokens = GlobalVarHandle.GlobalVarHandleCls().to_get_cursor_type_def(
                                                schema_preceding, package_preceding, global_types, modified_tokens,
                                                max_len, dict_value, package_state, proc_fun_existing_types)
                                        else:
                                            modified_tokens, all_record_types = GlobalVarHandle.GlobalVarHandleCls().insert_global_type_to_local_proc(
                                                schema_preceding, package_preceding, global_types, modified_tokens,
                                                max_len, dict_value, all_record_types, all_tables_views, package_state,
                                                object_name, object_type, proc_fun_existing_types)
                                    else:
                                        global_all_types_dict[dict_value] = [schema_preceding, package_preceding,
                                                                             modified_tokens, key]
                                modified_tokens.append(token)
                            else:
                                modified_tokens.append(token)
                        else:
                            modified_tokens.append(token)
                    else:
                        modified_tokens.append(token)
                else:
                    modified_tokens.append(token)
                i += 1
            if not pgv_start and (is_place > 0 or dec_place > 0):
                max_len = max(is_place, dec_place)
                for type_value, key_values in global_all_types_dict.items():
                    comment_line = f'\n--Dmap moved type {package_state};\n'
                    if key_values[3] in global_types:
                        modified_tokens.insert(max_len, type_value)
                        modified_tokens.insert(max_len, comment_line)
                        global_types.pop(key_values[3], None)
                    if 'type' in type_value.lower() and ('is record' in type_value.lower() or not any(
                            excluded in type_value.lower() for excluded in ['%type', '% type', '%rowtype'])):
                        modified_tokens, all_record_types = GlobalVarHandle.GlobalVarHandleCls().to_get_collection_type_variable(
                            key_values[0], key_values[1], global_types, key_values[2], max_len,
                            type_value, all_record_types, all_tables_views, package_state,
                            object_name, object_type, proc_fun_existing_types)

                    elif '%rowtype' in type_value.lower():
                        all_record_types = GlobalVarHandle.GlobalVarHandleCls().to_list_all_record_types(key_values[0], key_values[1], type_value, all_record_types, all_tables_views, object_name, object_type)

                        modified_tokens = GlobalVarHandle.GlobalVarHandleCls().to_get_cursor_type_def(key_values[0], key_values[1],
                                                                                                      global_types, key_values[2],
                                                                                                      max_len, type_value, package_state, proc_fun_existing_types)
                    else:
                        modified_tokens, all_record_types = GlobalVarHandle.GlobalVarHandleCls().insert_global_type_to_local_proc(key_values[0], key_values[1],
                                                                                                                global_types, key_values[2],
                                                                                                                max_len, type_value, all_record_types, all_tables_views, package_state, object_name, object_type, proc_fun_existing_types)
                modified_tokens.insert(max_len, '\n-- PGV moved types start\n')
                pgv_start = True
            modified_tokens = [token for token in modified_tokens if token is not None]
            modified_sql = modified_sql + ''.join(map(str, modified_tokens))
            GlobalVarHandle.GlobalVarHandleCls().mapping_record_types_to_csv_file(run_id, all_record_types)
            return modified_sql
        except Exception as e:
            self.logger.error("Exception occurred while updating global package type to standalone proc or fun",
                              extra={"data": str(e)})

    def process_global_types(self, schema_name, object_name, object_code, run_id_, object_type):
        """
        Converts proc or fun ddl into sqlparse token
        returns the original sql if any error occurred else returns the updated sql
        """
        org_sql = object_code
        log_data = {"schema_name": schema_name, "object_name": object_name}
        try:
            self.logger.info("started updating the global package type to standalone proc or fun",
                             extra={"data": log_data})
            ddl = GlobalVarHandle.GlobalVarHandleCls().remove_comments(object_code, run_id_)
            pattern = r'%#.*?#%'
            ddl = re.sub(pattern, '', ddl)
            proc_fun_existing_types = GlobalVarHandle.GlobalVarHandleCls().to_get_all_existing_proc_fun_types(ddl)
            statements = sqlparse.parse(object_code)
            block_tokens = []
            global_types = GlobalVarHandle.GlobalVarHandleCls().get_types(run_id_, schema_name, is_assessment_=True)
            all_tables_views = GlobalVarHandle.GlobalVarHandleCls().get_all_pg_tables_views_synonym_tables_views(run_id_)
            for statement in statements:
                tokens = list(statement.flatten())
                block_tokens.extend(tokens)
            modified_sql = self.manage_global_type_insertions(schema_name, global_types, block_tokens, run_id_, all_tables_views, object_name, proc_fun_existing_types, object_type)
            self.logger.info("completed updating global package type to standalone proc or fun",
                             extra={"data": log_data})
            return modified_sql
        except Exception as e:
            self.logger.error("Exception occurred while updating global package type to standalone proc or fun",
                              extra={"data": str(e)})
        return org_sql


if __name__ == '__main__':
    converter = HandleGlobalTypeCls()
    object_code = """
    """
    run_id_ = 20241030110834
    schema_name = 'PHTEST'
    object_name = 'RIS_GCVFP_IMP'
    comments_block, object_code = (RemoveComments.RemoveCommentsCls().
                                     to_replace_comments_with_dmap_placeholder(object_code, reset=True,
                                                                               object_type='procedure',
                                                                               run_id=run_id_))
    ddl = converter.process_global_types(schema_name, object_name, object_code, run_id_, object_type='PROCEDURE')
    print(ddl)