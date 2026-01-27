import csv
import re
from tokenize import Single

import sqlparse
from sqlparse.tokens import Keyword, Text, Comment, Whitespace, Token
from sqlparse.sql import Identifier, IdentifierList
import os

from Utils import OracleDatabase, Postgres, Utility, DbConfig, Pg_Database_Utils, OracleDB, CommonUtils
from Queries import Assessment
import Config
import subprocess
import time
import shutil

from Utils.DbUtils import DbUtils


class GlobalVarHandleCls:
    """
    This class handles the processing of PL/SQL code to manage global variables, cursor declarations,
    types declarations operations.
    Processes variable gets and sets in the PL/SQL code, manages global variables and local variables shadowing
    global ones.
    - Moves global variables as local variables
    - Moves global types as local types
    - Moves global cursors as local cusors
    - Extracts global variables and inserts them to Dmap internal table
    - Introduces procedural call to Dmap based internal GTT for session wise data
    - Replaces get and set patterns of global variables in plsql code
    - Has an attribute called oracle_data_types to identify the global vars defined with Default types in plsql code
    """

    def __init__(self):
        self.logger = Config.ConfigCls().get_logger('GlobalVarHandle')
        self.var_str = ''
        self.oracle_data_types = [
            "NUMBER", "FLOAT", "BINARY_FLOAT", "BINARY_DOUBLE", "DATE", "TIMESTAMP",
            "CHAR", "VARCHAR2", "NCHAR", "NVARCHAR2", "CLOB", "NCLOB", "RAW",
            "LONG RAW", "BLOB", "BFILE", "ROWID", "UROWID", "XMLTYPE", "JSON",
            "SDO_GEOMETRY", "BOOLEAN", "VARCHAR", "DECIMAL"
        ]

    def process(self, run_id_, schema_name, package_body_name, plsqlcode, package_no, orc_db_, is_assessment_):
        """
            Main method of the GlobalVarHandleCls class for processing PL/SQL code.
            This method orchestrates the processing of PL/SQL code by calling several helper methods in sequence.
            This method is the main point to execute this whole class.
        Args:
        run_id_(str)
        schema_name(str)
        package_body_name(str): Name of the package
        plsqlcode(str): pre-processed plsqlcode
        Returns:
            str: The modified PL/SQL code after processing.
        Raises:
            Exception: If an error occurs during the processing of the PL/SQL code.
        """
        try:

            log_data = {"run_id": run_id_, "Schema Name": schema_name, "Package Name": package_body_name}
            self.logger.info("Started processing of Variables for ", extra={"data": log_data})
            print(f'{package_body_name} - {package_no} - PROCESS Begins')
            # Fetch vars and modify one time bloack if any
            plsqlcode_quotes_removed = self.remove_quotes_from_comments(plsqlcode, package_body_name)
            var_str, modified_sql, body, temp_var_str, one_time_block_flag = self.fetch_global_var(
                plsqlcode_quotes_removed, schema_name, package_body_name, run_id_, orc_db_, package_no,
                is_assessment_)  # plsqlcode,self.var_str
            self.logger.info(f"finished processing of fetch_global_var for {package_body_name}", extra={"data": ''})
            # If no body then skip all subsequent process
            if body is not None and body.strip() != '':
                cursor = ''  # self.managing_cursors(modified_sql, run_id_)
                # Move global cursors as local cursors before begin
                modified_sql = self.manage_plsql_modifications(modified_sql, cursor, 'Cursors', run_id_)
                # Create gtt call for session wise data
                gtt = self.generate_gtt_string(plsqlcode, schema_name, package_body_name, run_id_, is_assessment_)
                # Append gtt call for session wise data after begin
                modified_sql = self.manage_plsql_modifications(modified_sql, gtt, 'gtt', run_id_)
                # Add one time block call
                if one_time_block_flag == 'Y':
                    # Create one_time_block_flag call for session wise data
                    otb_proc = self.generate_otb_string(plsqlcode, schema_name, package_body_name, run_id_)
                    # Append gtt call for session wise data after begin
                    modified_sql = self.manage_plsql_modifications(modified_sql, otb_proc, 'gtt', run_id_)

                    # Move global types as local types before begin
                # modified_sql = self.combinednew_code(modified_sql,run_id_,package_body_name)
            else:
                modified_sql = plsqlcode
            self.logger.info(f"exiting main process of global_var for {package_body_name}", extra={"data": ''})

            return modified_sql
        except Exception as e:
            # Handle any exceptions
            log_data = {"run_id": run_id_, "package_body_name": package_body_name, "Exception": str(e)}
            self.logger.error("Failed to process Packages", extra={"data": log_data})
            print(f"Error ocurred in while starting the main process for package modifications")
            modified_sql = plsqlcode
            return modified_sql

    def remove_quotes_from_comments(self, plsqlcode, package_body_name):
        """
            This method is used to remove quotes ' or " from plsql code as ora2pg runs into issue dealing with them
            Returns:
            str: The modified PL/SQL code after processing.
        """
        try:
            log_data = {"Package Name": package_body_name}
            self.logger.info("Removing quotes from comments for  ", extra={"data": log_data})
            parsed_sql = sqlparse.parse(plsqlcode)

            for statement in parsed_sql:
                # Check if the statement contains any token of comment type
                if any(token.ttype in sqlparse.tokens.Comment for token in statement.flatten()):
                    for token in statement.flatten():
                        if token.ttype in sqlparse.tokens.Comment:
                            # Remove quotes within comments
                            token.value = token.value.replace("'", "").replace('"', '')

            # Reconstruct the modified SQL statement
            modified_sql = ''.join(str(statement) for statement in parsed_sql)
            return modified_sql

        except Exception as e:
            # Handle any exceptions
            log_data = {"package_body_name": package_body_name, "Exception": str(e)}
            self.logger.error("Failed to remove quotes from plsqlcode", extra={"data": log_data})
            modified_sql = plsqlcode
            return modified_sql

    def generate_gtt_string(self, plsqlcode, schema_name, package_body_name, run_id_, is_assessment_):
        """
    Generate a GTT (Global Temporary Table) statement for each procedure or function in a PL/SQL package.
    This method searches for the package name in the given PL/SQL code and constructs a GTT statement
    for each procedure or function within the package.
    Returns:
        str or None: The GTT statement if the package name is found, otherwise None.
    Raises:
        Exception: If an error occurs during the process of generating the GTT statement.
    """
        try:
            log_data = {"run_id": run_id_, "package_body_name": package_body_name}
            self.logger.info("GTT statement", extra={"data": log_data})
            if is_assessment_:
                assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
                pg_conn_info = {
                    "user": DbConfig.assessment_db_user,
                    "password": DbConfig.assessment_db_password,
                    "host": assessment_db_host,
                    "database": DbConfig.assessment_db_name,
                    "port": assessment_db_port
                }
                post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_, pg_conn_info=pg_conn_info)
                post_obj.db_connect()
            else:
                post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_=run_id_)
                post_obj.db_connect()

            params = {'?1': schema_name, '?2': package_body_name}
            post_obj.cursor.execute(Assessment.to_run_gtt, params)
            results = post_obj.cursor.fetchall()
            gtt_results = results[0][0]
            post_obj.db_disconnect()
            if gtt_results != 0:
                return "call dmap_extension.pkg_var_dmap_tab_to_gtt_init('{}', '{}');".format(schema_name,
                                                                                              package_body_name)
            else:
                return " -- Package Does not have Global Variables "

        except Exception as e:
            # Handle any exceptions
            log_data = {"run_id": run_id_, "Exception": e}
            self.logger.exception("GTT statement", extra={"data": log_data})
            print(f"generate_gtt_string: An error occurred: {e}")

    def generate_otb_string(self, plsqlcode, schema_name, package_body_name, run_id_):
        """
    Generate a GTT (Global Temporary Table) statement for each procedure or function in a PL/SQL package.
    This method searches for the package name in the given PL/SQL code and constructs a GTT statement
    for each procedure or function within the package.
    Returns:
        str or None: The GTT statement if the package name is found, otherwise None.
    Raises:
        Exception: If an error occurs during the process of generating the GTT statement.
    """
        try:
            log_data = {"run_id": run_id_, "package_body_name": package_body_name}
            self.logger.info("GTT statement", extra={"data": log_data})
            return f"call {schema_name}.{package_body_name}_dmap_test_onetime_block_init();"
        except Exception as e:
            # Handle any exceptions
            log_data = {"run_id": run_id_, "Exception": e}
            self.logger.exception("GTT statement", extra={"data": log_data})
            print(f"generate_gtt_string: An error occurred: {e}")

    def remove_comments(self, plsql_code, run_id_):
        """
            Remove both single-line and multi-line comments from PL/SQL code.
            Args:
            plsql_code (str): Original PL/SQL code.
            Returns:
            str: Plsqlcode with comments removed
            """
        org_ddl = plsql_code
        try:
            log_data = {"run_id": run_id_}
            self.logger.info("removing comments", extra={"data": log_data})
            """
            Remove both single-line and multi-line comments from PL/SQL code.
            """
            # Remove multi-line comments
            no_multiline_comments = re.sub(r'/\*.*?\*/', '', plsql_code, flags=re.DOTALL)
            # Remove single-line comments
            no_comments = re.sub(r'--.*$', '', no_multiline_comments, flags=re.MULTILINE)
            # print(no_comments)
            return no_comments
        except Exception as e:
            # Handle any exceptions
            log_data = {"run_id": run_id_, "Exception": str(e)}
            self.logger.error("Error occured while removing comments from plsqlcode", extra={"data": log_data})
            print(f"remove_comments: An error occurred: {e}")
            return org_ddl

    def extract_declaration_code(self, plsql_code, run_id_):  # extract_declaration_code():
        """
        Splits the PL/SQL code for spec, body, variable declaration part and actual business logic part of objects like Procedure/Function:
        - Splits the code for ease of modifications.
        - Variables are always defined either in full spec or till first occurence of PROCEDURE|FUNCTION in body.
        - Also excludes CREATE ddl statements so that we have minimum tokens to go through.

        Args:
        plsql_code (str): Original PL/SQL code.
        run_id: For loggers

        Returns: str(body_without_create), str(spec_global_code), str(body_globals_code), str(spec_code), str(body_globals_code_with_createstmt), str(object_code)
        str: Splitted PL/SQL code into 6 parts.
         - body_without_create stament: All body without CREATE ddl.
         - spec without_create stament: Here we will have variables declaration of spec.
         - body_globals_code: Here we will have variables declaration of body.
         - spec_code: All spec
         - body_globals_code_with_createstmt: Body without PROCEDURE|FUNCTION business logic
         - object_code: PROCEDURE|FUNCTION business logic from body
        """
        try:
            log_data = {"run_id": run_id_}
            self.logger.info("Extracting different components of plsql", extra={"data": log_data})

            # Splitting Package into Spec and Body part
            spec_body_split = re.split(
                r"(?=CREATE(?:\s+OR\s+REPLACE)?(?:\s+EDITIONABLE|\s+NONEDITIONABLE)?\s+PACKAGE\s+BODY)", plsql_code,
                flags=re.IGNORECASE | re.DOTALL)
            spec_code, body_code = spec_body_split[0], spec_body_split[1] if len(spec_body_split) > 1 else ""

            # Splitting spec further to remove Create Statement
            spec_split = re.split(
                r"\s*CREATE(?:\s+OR\s+REPLACE)?(?:\s+EDITIONABLE|\s+NONEDITIONABLE)?\s+PACKAGE\b(?:.*?)\s+(?:IS|AS)\s+",
                spec_code, flags=re.IGNORECASE | re.DOTALL)
            spec_global_code = spec_split[1] if len(spec_split) > 1 else spec_split[0]

            body_without_create = ''
            body_globals_code_with_createstmt = ''
            body_globals_code = ''
            object_code = ''
            # Splitting body to extract without Create Statement
            if body_code is not None and body_code.strip() != '':
                body_split = re.split(
                    r"\s*CREATE(?:\s+OR\s+REPLACE)?(?:\s+EDITIONABLE|\s+NONEDITIONABLE)?\s+PACKAGE\s+BODY\b(?:.*?)\s+(?:IS|AS)",
                    body_code, flags=re.IGNORECASE | re.DOTALL)
                body_without_create = body_split[1] if len(body_split) > 1 else body_split[0]

                # Splitting body to extracct part where we can define global vars with and without Create Statement
                match = re.search(r"(PROCEDURE|FUNCTION)\s+(\w+)\b(.*?)(?:IS|AS)", body_code, re.IGNORECASE | re.DOTALL)

                if match:
                    body_globals_code_with_createstmt = body_code[:match.start()]
                    object_code = body_code[match.start():]

                split = re.split(
                    r"CREATE(?:\s+OR\s+REPLACE)?(?:\s+EDITIONABLE|\s+NONEDITIONABLE)?\s+PACKAGE\s+BODY\b(?:.*?)\s+(?:IS|AS)\s+",
                    body_globals_code_with_createstmt, flags=re.IGNORECASE | re.DOTALL)
                body_globals_code = split[1] if len(split) > 1 else split[0]

            return str(body_without_create), str(spec_global_code), str(body_globals_code), str(spec_code), str(
                body_globals_code_with_createstmt), str(object_code)

        except Exception as e:
            # Handle any exceptions
            print(f"An error occurred: {e}")
            log_data["error"] = str(e)
            self.logger.error("error occured while extracting declaration code", extra={"data": log_data})
            print(f"extract_declaration_code: An error occurred: {e}")

    def fetch_global_var(self, plsql_code, schema_name, package_name, run_id_, orc_db_, package_no, is_assessment_):
        log_data = {"run_id": run_id_}
        self.logger.info("fetching global variables", extra={"data": log_data})
        """ Extracts global variables from PL/SQL code, processes them, and generates insert queries.

    This method takes PL/SQL code as input and extracts global variable declarations from both the specification
    and body sections. It then processes these declarations to identify the variables' attributes such as name,
    type, and whether they are declared in a one-time block. Next, it generates insert queries to store these
    variables' details in the database.
    Returns:
        tuple, str: A tuple containing the concatenated string of global variable declarations and the modified PL/SQL code.
    """
        try:
            plsql_without_comments = self.remove_comments(plsql_code, run_id_)
            body_split, spec_globals_code, body_globals_code, spec_code, extracted_text_upperbdy, object_code = self.extract_declaration_code(
                plsql_without_comments, run_id_)
            spec_split = spec_globals_code
            body_split = body_split
            pattern = r'%#.*?#%'
            spec_globals_code = re.sub(pattern, '', spec_globals_code).strip()
            body_globals_code = re.sub(pattern, '', body_globals_code).strip()
            parsed_spec = sqlparse.parse(spec_globals_code)
            parsed_body = sqlparse.parse(body_globals_code)
            spec_vars = []
            body_vars = []
            spec_var_str = ''
            body_var_str = ''
            temp_var_str = ''
            if body_split is not None and body_split.strip() != '':
                plsqlcode, one_time_block_flag = self.check_one_time_block(plsql_code, schema_name, package_name,
                                                                           run_id_)
            else:
                plsqlcode = plsql_code
                one_time_block_flag = 'N'

            serially_reusable = 'N'
            if (re.search(r'PRAGMA SERIALLY_REUSABLE;', str(spec_split), re.IGNORECASE) or
                    re.search(r'PRAGMA SERIALLY_REUSABLE;', str(body_split), re.IGNORECASE)):
                serially_reusable = 'Y'

            for spec_stmt in parsed_spec:
                global_var_present_spec = self.likely_var_declaration(spec_stmt, run_id_)
                if global_var_present_spec:
                    permanent_spec_vars, temp_vars = self.extract_var_details(spec_stmt, run_id_, serially_reusable,
                                                                              is_assessment_, orc_db_, is_spec=True,
                                                                              one_time_block_flag=one_time_block_flag,
                                                                              schema_name=schema_name,
                                                                              package_name=package_name)
                    spec_vars.append(permanent_spec_vars)
                    spec_var_str += f"{spec_stmt}\n"
                    temp_var_str += f"{temp_vars}\n"
                else:
                    spec_stmt_str = str(spec_stmt)
                    spec_stmt_str = spec_stmt_str.replace(" ", "").replace("\n", "").replace("\t", "")
                    if not spec_stmt_str.lower().startswith(("procedure", "function", "end", "pragma", "/")):
                        # if all(keyword not in spec_stmt_str.lower() for keyword in ['procedure', 'function', 'end', 'pragma']):
                        self.managing_addls_gvc(schema_name, package_name, run_id_, spec_stmt, serially_reusable,
                                                is_assessment_)

            if body_split is not None and body_split.strip() != '':
                for body_stmt in parsed_body:
                    global_var_present_body = self.likely_var_declaration(body_stmt, run_id_)
                    if global_var_present_body:
                        permanent_body_vars, temp_vars = self.extract_var_details(body_stmt, run_id_, serially_reusable,
                                                                                  is_assessment_, orc_db_,
                                                                                  is_spec=False,
                                                                                  one_time_block_flag=one_time_block_flag,
                                                                                  schema_name=schema_name,
                                                                                  package_name=package_name)
                        body_vars.append(permanent_body_vars)
                        body_var_str += f"{body_stmt}\n"
                        temp_var_str += f"{temp_vars}\n"
                    else:
                        body_stmt_str = str(body_stmt)
                        body_stmt_str = body_stmt_str.replace(" ", "").replace("\n", "").replace("\t", "")
                        if not body_stmt_str.lower().startswith(("procedure", "function", "end", "pragma", "/")):
                            self.managing_addls_gvc(schema_name, package_name, run_id_, body_stmt, serially_reusable,
                                                    is_assessment_)

            self.var_str = spec_var_str + body_var_str
            all_vars = spec_vars + body_vars
            self.generate_insert_queries(all_vars, spec_split, body_split, spec_vars,
                                         body_vars, run_id_, package_name, package_no, is_assessment_,
                                         serially_reusable)
            return self.var_str, plsqlcode, body_split, temp_var_str, one_time_block_flag
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("fetch_global_var: Error occured while fetching global vars", extra={"data": log_data})
            raise Exception("fetch_global_var: Error occurred ." + str(e))

    def likely_var_declaration(self, statement, run_id_):
        self.logger.info("Identifying likely_variable declarartions", extra={"data": ''})
        """
            Identifies if an incoming sql parsed statement is contains variable declaration
            - Every statement that contains variable declaration requires 2 things - variable name and variable datatype
            - Function will inspect the respective tokesn in statement
            - Will look for identifier and datatype token
            - Datatype will either be Oracle default datatype like varchar2 or the statement will contain %type in the tokens.
            Args:
            statement (object): sql parsed statement
            Returns:
            Boolean

            """
        try:
            has_identifier = False
            has_direct_datatype = False
            has_ref_datatype = False
            datatype_flag = False
            # Taking only the actual used data types and exculding few Data types like INTERVAL YEAR TO MONTH etc

            tokens = list(statement.flatten())
            token_no = 0
            for token in tokens:
                if str(token.ttype) not in ['Token.Text.Whitespace', 'Token.Text.Whitespace.Newline']:
                    token_no += 1
                    if token.value == '%' and token.ttype is Token.Operator:
                        datatype_flag = True
                    if (any(word in token.value.lower() for word in
                            ["procedure", "function", "cursor"]) and token.ttype is Token.Keyword) or (
                            token.value.lower() == 'type' and datatype_flag == False and token.ttype is Token.Keyword) or (
                            token.value.lower() == 'subtype' and token_no == 1):
                        return False
                    else:
                        if str(token.ttype) not in ['Token.Text.Whitespace', 'Token.Text.Whitespace.Newline']:
                            if token.ttype is Token.Name or isinstance(token, Identifier):
                                has_identifier = True
                            if token.ttype is Token.Name.Builtin or token.value.strip().upper() in self.oracle_data_types:
                                has_direct_datatype = True
                            if (token.value.upper() in ['TYPE'] and token.ttype is Token.Keyword):
                                has_ref_datatype = True

            return has_identifier and (has_direct_datatype or has_ref_datatype)
        except Exception as e:
            self.log_data["error"] = str(e)
            self.logger.error(
                "likely_var_declaration:Exception occured while analysing the parsed token for variable declaration",
                extra={"data": str(e)})
            print(
                "likely_var_declaration:Exception occured while analysing the parsed token for variable declaration. Exception detail - ",
                str(e))

    def extract_var_details(self, statement, run_id_, serially_reusable, is_assessment_, orc_db_, is_spec,
                            one_time_block_flag, schema_name, package_name):
        log_data = {"run_id": run_id_}
        self.logger.info("Identifies extract_var_details declarartion", extra={"data": ''})

        """   
    This method parses a PL/SQL statement using a regular expression pattern to identify variable declarations.
    It extracts information such as variable name, data type, default value, and assignment type (direct or reference).
    If the data type includes a %TYPE reference, it queries the database to retrieve the actual data type.
    The extracted variable details are returned as a list of dictionaries.
    Returns:
        list: A list of dictionaries, with each dictionary representing a variable and its details.
            Each dictionary contains the following keys:
                - 'schemaname': The schema name associated with the variable.
                - 'package_name': The package name associated with the variable.
                - 'var_name': The name of the variable.
                - 'var_dt': The data type of the variable.
                - 'var_value': The default value assigned to the variable (if any).
                - 'decl_block': Indicates whether the variable is declared in the package specification ('SPEC')
                               or body ('BODY').
                - 'assign_type': Specifies the type of assignment for the variable ('DIRECT' or 'REFERENCE').
                - 'has_one_time_block': Flag indicating whether a one-time block is present ('Y') or not ('N').
    """
        try:
            pattern = re.compile(
                r"\s*\b(?P<name>[\w$#.\"]+)\s+"  # Variable name
                r"(?P<constant>CONSTANT\s+)?"  # Optional CONSTANT keyword
                r"(?P<datatype>[a-zA-Z0-9_#.]+(?:\s*\(\d+(?:\s+BYTE|\s+CHAR)?(?:[.,]\d+)?\))?(?:\s*%TYPE)?)\s*"
                # r"(?P<datatype>[a-zA-Z0-9_#.]+(\s*\(\s*\d+\))?(\s*%TYPE)?)\s*"  # Data type, with optional precision or %TYPE
                r"(DEFAULT\s+(?P<default>.*?))?"  # Optional DEFAULT value
                r"(?::=)?\s*(?P<value>[^;]*)?;",  # Optional assignment with :=
                re.IGNORECASE
            )

            variables = []
            temp_vars = ''
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()

            for match in pattern.finditer(str(statement)):
                name = match.group('name')
                datatype = match.group('datatype')
                value = match.group('value').strip().strip("'")
                decl_block = 'SPEC' if is_spec else 'BODY'
                temp_vars = ''
                assign_type = self.value_type(value)
                if '%type' in datatype.lower():
                    variables, temp_vars = self.determine_datatype(run_id_, schema_name, package_name, name, value,
                                                                   datatype, decl_block, assign_type,
                                                                   one_time_block_flag, statement, serially_reusable,
                                                                   is_assessment_, orc_db_)
                else:
                    datatype = re.sub(r'\([^)]*\)', '', datatype)
                    # Insert the original datatype when %TYPE is not present
                    variables.append({
                        "schemaname": schema_name,
                        "package_name": package_name,
                        "var_name": name,
                        "var_dt": datatype,
                        "var_value": value,
                        "decl_block": decl_block,
                        "assign_type": assign_type,
                        "has_one_time_block": one_time_block_flag
                    })
                    temp_vars += f'{name}_temp' + ' ' + datatype + ' ;'

            db_obj.commit_changes()
            db_obj.db_disconnect()

            return variables, temp_vars
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while executing query.", extra={"data": log_data})
            raise Exception("extract_var_details: Error occurred while executing query." + str(e))

    def determine_datatype(self, run_id_, schema_name, package_name, name, value, datatype, decl_block, assign_type,
                           one_time_block_flag, statement, serially_reusable, is_assessment_, orc_db_):
        variables = []
        temp_vars = ''
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        try:

            if '%type' in datatype.lower():
                table_column_parts = datatype.lower().split('%type')
                if len(table_column_parts) > 1:
                    if '.' in table_column_parts[0]:
                        table_column_parts = table_column_parts[0].strip().split('.')
                        if len(table_column_parts) == 2:
                            table, column = table_column_parts
                            params_end = {'?1': run_id_, '?2': table, '?3': column}
                            db_obj.cursor.execute(Assessment.check_table_query, params_end)
                            result = db_obj.cursor.fetchone()
                            if result is not None:
                                db_obj.cursor.execute(Assessment.fetch_dt_query, params_end)
                                result = db_obj.cursor.fetchone()
                                updated_dt_type = result[0]
                                variables.append({
                                    "schemaname": schema_name,
                                    "package_name": package_name,
                                    "var_name": name,
                                    "var_dt": updated_dt_type if updated_dt_type else None,
                                    "var_value": value,
                                    "decl_block": decl_block,
                                    "assign_type": assign_type,
                                    "has_one_time_block": one_time_block_flag
                                })
                                temp_vars += f'{name}_temp' + ' ' + updated_dt_type + ' ;'
                            else:
                                self.managing_addls_gvc(schema_name, package_name, run_id_, statement,
                                                        serially_reusable, is_assessment_)

                        elif len(table_column_parts) == 3:
                            schema_name, table, column = table_column_parts
                            params_end = {'?1': run_id_, '?2': schema_name, '?3': table, '?4': column}
                            # cursor.execute(check_table_query, (table,))
                            db_obj.cursor.execute(Assessment.check_table_query1, params_end)
                            result = db_obj.cursor.fetchone()
                            if result is not None:
                                db_obj.cursor.execute(Assessment.get_source_dt, params_end)
                                result = db_obj.cursor.fetchone()
                                updated_dt_type = result[0]

                                variables.append({
                                    "schemaname": schema_name,
                                    "package_name": package_name,
                                    "var_name": name,
                                    "var_dt": updated_dt_type if updated_dt_type else None,
                                    "var_value": value,
                                    "decl_block": decl_block,
                                    "assign_type": assign_type,
                                    "has_one_time_block": one_time_block_flag
                                })
                                temp_vars += f'{name}_temp' + ' ' + updated_dt_type + ' ;'
                            else:
                                self.managing_addls_gvc(schema_name, package_name, run_id_, statement,
                                                        serially_reusable, is_assessment_)

                    elif '.' not in table_column_parts[0]:
                        self.managing_addls_gvc(schema_name, package_name, run_id_, statement, serially_reusable,
                                                is_assessment_)
            return variables, temp_vars
        except Exception as e:
            raise Exception("determine_datatype: Error occurred." + str(e))

    def checking_synonyms(self, schema_name, table, column, package_name, name, value, decl_block, assign_type,
                          one_time_block_flag, orc_db_):
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        variables = []
        temp_vars = ""
        db_oracle = OracleDatabase.OracleDatabaseCls()
        db_oracle.db_connect(user_=orc_db_.user, pass_=orc_db_.password, host_=orc_db_.host, port_=orc_db_.port,
                             sid_=orc_db_.sid, is_sid=orc_db_.is_sid,
                             db_type=orc_db_.db_type,dsn=orc_db_.dsn)
        try:
            params = {'1': schema_name, '2': table}
            db_oracle.cursor.execute(Assessment.fetch_synonyms, params)
            result = db_oracle.cursor.fetchall()
            for item in result:
                synonym_name = item[3]
                params = {'1': schema_name, '2': synonym_name}
                db_oracle.cursor.execute(Assessment.get_synonym_type, params)
                get_all_synonyms = db_oracle.cursor.fetchall()
                for synonym in get_all_synonyms:
                    object_name = synonym[1]
                    params_end = {'?1': run_id_, '?2': object_name, '?3': column}
                    db_obj.cursor.execute(Assessment.check_table_query, params_end)
                    result = db_obj.cursor.fetchone()
                    if result is not None:
                        db_obj.cursor.execute(Assessment.fetch_dt_query, params_end)
                        result = db_obj.cursor.fetchone()
                        updated_dt_type = result[0]
                        variables.append({
                            "schemaname": schema_name,
                            "package_name": package_name,
                            "var_name": name,
                            "var_dt": updated_dt_type if updated_dt_type else None,
                            "var_value": value,
                            "decl_block": decl_block,
                            "assign_type": assign_type,
                            "has_one_time_block": one_time_block_flag
                        })
                        temp_vars += f'{name}_temp' + ' ' + updated_dt_type + ' ;'

        except Exception as e:
            raise Exception("checking_synonyms: Error occurred." + str(e))

        db_oracle.commit_changes()
        db_oracle.db_disconnect()
        db_obj.commit_changes()
        db_obj.db_disconnect()
        return variables, temp_vars

    def value_type(self, value):
        try:
            if value is not None:
                if '.' in value and not value.startswith("'"):
                    try:
                        assign_type = 'DIRECT'
                    except ValueError:
                        assign_type = 'REFERENCE'
                else:
                    assign_type = 'DIRECT'
            else:
                assign_type = 'DIRECT'
        except Exception as e:
            raise Exception("value_type: Error occurred." + str(e))
        return assign_type

    def process_cross_ref_vars(self, run_id_):
        self.logger.info("Started processing of cross ref Variables for ", extra={"data": ''})
        assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
        pg_conn_info = {
            "user": DbConfig.assessment_db_user,
            "password": DbConfig.assessment_db_password,
            "host": assessment_db_host,
            "database": DbConfig.assessment_db_name,
            "port": assessment_db_port
        }
        post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_, pg_conn_info=pg_conn_info)
        post_obj.db_connect()
        all_obj_queries = []  # List to store all insert queries

        try:
            while True:
                post_obj.cursor.execute(Assessment.checkingtype)
                types = post_obj.cursor.fetchall()
                break_flag = True
                total_types = len(types)
                self.logger.info(f"Starting a new loop with with break = {break_flag} and total types ={total_types}",
                                 extra={"data": ''})
                for t in types:
                    schema_name = t[0]
                    package_name = t[1]
                    var_name = t[2]
                    var_dt = t[3]
                    var_value = t[4]
                    decl_block = t[5]
                    assign_type = t[6]
                    has_one_time_block = t[7]
                    assign_type = self.value_type(var_value)
                    self.logger.info(f"Starting loop for {schema_name}.{package_name}.{var_name}", extra={"data": ''})
                    param = {'?1': schema_name, '?2': package_name}
                    post_obj.cursor.execute(Assessment.get_one_time, param)
                    has_one_time_block = post_obj.cursor.fetchall()
                    if len(has_one_time_block) > 0:
                        has_one_time_block = has_one_time_block[0][0]
                    else:
                        has_one_time_block = 'N'

                    if '%type' in var_dt.lower():
                        table_column_parts = var_dt.lower().split('%type')
                        if len(table_column_parts) > 1 and ('.' in table_column_parts[0]):
                            table_column_parts = table_column_parts[0].strip().split('.')
                            if len(table_column_parts) == 2:
                                package, variable = table_column_parts
                                self.logger.debug(
                                    f"processing vars in different package same schema, package = {package} and var = {variable}",
                                    extra={"data": ''})
                                params = {'?1': schema_name.upper(), '?2': package.upper(), '?3': variable.upper()}
                                self.logger.debug(
                                    f"processing vars in different package same schema, params = {params}",
                                    extra={"data": ''})
                                post_obj.cursor.execute(Assessment.get_pkg_dt, params)
                                self.logger.debug(
                                    f"fetch query = {str(post_obj.cursor.mogrify(Assessment.get_pkg_dt, params))}",
                                    extra={"data": ''})
                                result = post_obj.cursor.fetchall()
                                self.logger.debug(f"length of result = {len(result)}", extra={"data": ''})
                                self.logger.debug(f"break_flag outside if result = {break_flag}", extra={"data": ''})
                                if result is not None and len(result) != 0:
                                    break_flag = False
                                    self.logger.debug(f"break_flag inside if condition= {break_flag}",
                                                      extra={"data": ''})
                                    result = result[0][0]
                                    self.logger.debug(f"actual_datatype = {result}", extra={"data": ''})
                                    params1 = {'?1': schema_name.upper(), '?2': package_name.upper(),
                                               '?3': var_name.upper()}
                                    post_obj.cursor.execute(Assessment.delete_updated_dt, params1)
                                    post_obj.commit_changes()
                                    self.logger.debug(
                                        f"delete query = {str(post_obj.cursor.mogrify(Assessment.delete_updated_dt, params1))}",
                                        extra={"data": ''})
                                    params2 = {
                                        '?1': schema_name.upper(), '?2': package_name.upper(), '?3': var_name.upper(),
                                        '?4': result,
                                        '?5': var_value, '?6': decl_block, '?7': assign_type, '?8': has_one_time_block
                                    }
                                    query = Assessment.insert_global_vars
                                    all_obj_queries.append({"query": query, "params": params2})  # Collecting queries
                                    # Log the collected queries for debugging
                                    self.logger.debug(f"Collected query: {query} with params: {params2}",
                                                      extra={"data": ''})
                            elif len(table_column_parts) == 3:
                                schema, package, variable = table_column_parts
                                self.logger.debug(
                                    f"processing variables in different package and schema, schema = {schema} & package = {package} & var = {variable}",
                                    extra={"data": ''})
                                params = {'?1': schema.upper(), '?2': package.upper(), '?3': variable.upper()}
                                self.logger.debug(f"processing vars in different package and schema, params = {params}",
                                                  extra={"data": ''})
                                post_obj.cursor.execute(Assessment.get_pkg_dt, params)
                                self.logger.debug(
                                    f"fetch query = {str(post_obj.cursor.mogrify(Assessment.get_pkg_dt, params))}",
                                    extra={"data": ''})
                                result = post_obj.cursor.fetchall()
                                self.logger.debug(f"length of result = {len(result)}", extra={"data": ''})
                                self.logger.debug(f"break_flag outside if result = {break_flag}", extra={"data": ''})
                                if result is not None and len(result) != 0:
                                    break_flag = False
                                    self.logger.debug(f"break_flag inside if condition= {break_flag}",
                                                      extra={"data": ''})
                                    result = result[0][0]
                                    self.logger.debug(f"actual_datatype = {result}", extra={"data": ''})
                                    params1 = {'?1': schema_name.upper(), '?2': package_name.upper(),
                                               '?3': var_name.upper()}
                                    post_obj.cursor.execute(Assessment.delete_updated_dt, params1)
                                    post_obj.commit_changes()
                                    self.logger.debug(
                                        f"delete query = {str(post_obj.cursor.mogrify(Assessment.delete_updated_dt, params1))}",
                                        extra={"data": ''})
                                    params2 = {
                                        '?1': schema_name.upper(), '?2': package_name.upper(), '?3': var_name.upper(),
                                        '?4': result,
                                        '?5': var_value, '?6': decl_block, '?7': assign_type, '?8': has_one_time_block
                                    }
                                    query = Assessment.insert_global_vars
                                    all_obj_queries.append({"query": query, "params": params2})  # Collecting queries

                                    # Log the collected queries for debugging
                                    self.logger.debug(f"Collected query: {query} with params: {params2}",
                                                      extra={"data": ''})
                        elif len(table_column_parts) > 1:
                            try:
                                variable = table_column_parts[0].strip()
                                self.logger.debug(f"processing variables in same package same schema, var = {variable}",
                                                  extra={"data": ''})
                                params = {'?1': schema_name.upper(), '?2': package_name.upper(), '?3': variable.upper()}
                                self.logger.debug(f"processing vars in  same package same schema, params = {params}",
                                                  extra={"data": ''})
                                post_obj.cursor.execute(Assessment.get_pkg_dt, params)
                                self.logger.debug(
                                    f"fetch query = {str(post_obj.cursor.mogrify(Assessment.get_pkg_dt, params))}",
                                    extra={"data": ''})
                                result = post_obj.cursor.fetchall()
                                self.logger.debug(f"length of result = {len(result)}", extra={"data": ''})
                                self.logger.debug(f"break_flag outside if result {break_flag}", extra={"data": ''})
                                if result is not None and len(result) != 0:
                                    break_flag = False
                                    self.logger.debug(f"break_flag inside if condition= {break_flag}",
                                                      extra={"data": ''})
                                    result = result[0][0]
                                    self.logger.debug(f"actual_datatype = {result}", extra={"data": ''})
                                    params1 = {'?1': schema_name.upper(), '?2': package_name.upper(),
                                               '?3': var_name.upper()}
                                    post_obj.cursor.execute(Assessment.delete_updated_dt, params1)
                                    post_obj.commit_changes()
                                    self.logger.debug(
                                        f"delete query = {str(post_obj.cursor.mogrify(Assessment.delete_updated_dt, params1))}",
                                        extra={"data": ''})
                                    params2 = {
                                        '?1': schema_name.upper(), '?2': package_name.upper(), '?3': var_name.upper(),
                                        '?4': result,
                                        '?5': var_value, '?6': decl_block, '?7': assign_type, '?8': has_one_time_block
                                    }
                                    query = Assessment.insert_global_vars
                                    all_obj_queries.append({"query": query, "params": params2})  # Collecting queries

                                    # Log the collected queries for debugging
                                    self.logger.debug(f"Collected query: {query} with params: {params2}",
                                                      extra={"data": ''})
                            except Exception as e:
                                self.logger.error(
                                    "Error occured in moving same package ref vars from addl to main table ",
                                    extra={"data": e})

                self.logger.debug(f"break_flag before the actual break check = {break_flag}", extra={"data": ''})
                if break_flag:
                    break

            # Log total number of collected queries
            self.logger.debug(f"Total collected queries: {len(all_obj_queries)}")
            for query_data in all_obj_queries:
                try:
                    post_obj.cursor.execute(query_data["query"], query_data["params"])
                except Exception as e:
                    self.logger.error(
                        f"process_cross_ref_vars: Failed to execute new_query: {query_data['query']}. Error: {e}")
            post_obj.commit_changes()

        except Exception as e:
            self.logger.error("process_cross_ref_vars: Exception occurred", extra={"data": e})
        finally:
            post_obj.db_disconnect()

    def generate_sql_insert_file(self,schema_name,run_id_,is_assessment_=True, object_type='package'):
        try:
            if is_assessment_:
                assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
                pg_conn_info = {
                    "user": DbConfig.assessment_db_user,
                    "password": DbConfig.assessment_db_password,
                    "host": assessment_db_host,
                    "database": DbConfig.assessment_db_name,
                    "port": assessment_db_port
                }
                post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_, pg_conn_info=pg_conn_info)
                post_obj.db_connect()
            else:
                post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_=run_id_)
                post_obj.db_connect()
            # Construct the package dump directory and full path to the SQL file directory
            dump_package_dir = str(Config.ConfigCls().get_token('ORA2PG', f'{object_type}.dump.dir.format')) + str(run_id_)
            full_package_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'),
                                             dump_package_dir)
            # Check if the directory exists
            if os.path.exists(full_package_path):
                sql_file_name = os.path.join(full_package_path, f'Global_INSERT_statements.sql')
                select_query = f"SELECT * FROM dmap_extension.t_dmap_pkg_var where schemaname = '{schema_name}';"
                post_obj.cursor.execute(select_query)
                rows = post_obj.cursor.fetchall()

                select_query2 = f"SELECT * FROM dmap_extension.t_dmap_pkg_var_addls where schemaname = '{schema_name}';"
                post_obj.cursor.execute(select_query2)
                rows2 = post_obj.cursor.fetchall()

                # Generate INSERT statements
                with open(sql_file_name, 'w') as sql_file:
                    for row in rows:
                        # Format each value correctly, handling NULLs and quotes for strings
                        values = ', '.join([f"'{self._sanitize_value(value)}'" for value in row])
                        insert_query = f"INSERT INTO dmap_extension.t_dmap_pkg_var  VALUES ({values});\n"
                        sql_file.write(insert_query)

                    for row2 in rows2:
                        # Format each value correctly, handling NULLs and quotes for strings
                        values = ', '.join([f"'{self._sanitize_value(value)}'" for value in row2])
                        insert_query2 = f"INSERT INTO dmap_extension.t_dmap_pkg_var_addls  VALUES ({values});\n"
                        sql_file.write(insert_query2)

                self.logger.debug(f"Saved collected INSERT queries to {sql_file_name}")

                # Disconnect from the database
                post_obj.db_disconnect()

        except Exception as e:
            self.logger.error("Exception occurred while creating SQL file with INSERT statements",
                              extra={"data": str(e)})

    def _sanitize_value(self, value):
        """
        Sanitizes the value to handle special cases like multiline strings and single quotes.
        """
        if value is None:
            return ''

        # Convert value to string and escape single quotes by replacing ' with ''
        value_str = str(value).replace("'", "''")

        # Replace newline characters with a space (or you can choose to remove them entirely)
        value_str = value_str.replace('\n', ' ')

        return value_str
    def check_one_time_block(self, plsql_code, schema_name, package_name, run_id_):
        log_data = {"run_id": run_id_}
        self.logger.info("checking one time block is present or not", extra={"data": log_data})
        """Checks if there is a one-time block in the provided PL/SQL code and modifies the code accordingly.
    This method examines the given PL/SQL code to determine if it contains a one-time block. If a one-time block is found,
    it wraps the block with additional logic to ensure it executes only once. The method then removes the original
    one-time block from the code and returns the modified PL/SQL code along with a flag indicating whether a one-time block
    was detected.
    Returns:
        tuple: A tuple containing the modified PL/SQL code and a flag ('Y' or 'N') indicating whether a one-time block
        was detected.
    """
        try:
            original_plsqlcode = plsql_code
            plsql_code = self.remove_comments(plsql_code, run_id_)

            begin_index = plsql_code.lower().rfind("begin")
            end_index = plsql_code.lower().rfind("end")
            if begin_index == -1 or end_index == -1:
                return original_plsqlcode, 'N'
            end_count = plsql_code.lower().count("end", begin_index, end_index + 3)
            if end_count == 1 or (end_count >= 2 and any(
                    plsql_code.lower()[end_index + 3:].strip().startswith(keyword) for keyword in
                    ["loop", "case", "if"])):

                before_time_block = f""" PROCEDURE dmap_test_onetime_block_init ()
            IS

                l_one_time_block_invoked TEXT;

            BEGIN
                l_one_time_block_invoked := dmap_extension.f_dmap_get_pkg_var('{schema_name}','{package_name}', 'ONE_TIME_BLOCK_INVOKED', NULL);

                IF l_one_time_block_invoked IS NULL THEN\n"""
                # print(ddl_text[begin_index+5:end_index])
                after_time_block = before_time_block + plsql_code[begin_index + 5:end_index]
                time_block = after_time_block + f""" 
                call dmap_extension.p_dmap_set_pkg_var('{schema_name}','{package_name}', 'ONE_TIME_BLOCK_INVOKED', NULL, NULL, 'Y');
                END IF;
                EXCEPTION 
                WHEN OTHERS THEN
                raise notice ' error %', sqlerrm;
                null;
                END dmap_test_onetime_block_init;\n	 """
                # Extracting the remaining PL/SQL code with comments removing one time block
                remove_time_block = plsql_code[:begin_index] + plsql_code[end_index + len("end"):]
                package_body_index = remove_time_block.lower().find("package body")
                plsqlcode = ''
                # If "package body" is found, proceed to find the first procedure or function within it
                if package_body_index != -1:
                    # Find the index of the first procedure or function after "package body"
                    first_proc_func_index = min(
                        [i for i in [remove_time_block.lower().find("procedure ", package_body_index),
                                     remove_time_block.lower().find("function ", package_body_index)] if
                         i != -1])

                    # If a procedure or function is found, insert the time block after it
                    if first_proc_func_index != -1:
                        # Insert the time block after the first procedure or function
                        plsqlcode = remove_time_block[:first_proc_func_index] + time_block + remove_time_block[
                                                                                             first_proc_func_index:]
                        one_time_block_flag = 'Y'
                        # print(plsqlcode)
                return plsqlcode.strip(), one_time_block_flag

            else:
                one_time_block_flag = 'N'
                return original_plsqlcode, one_time_block_flag
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("check_one_time_block:Exception occurred while checking one time block.",
                              extra={"data": log_data})
            raise Exception("check_one_time_block: Error occurred." + str(e))

    def generate_insert_queries(self, variables, spec_split, body_split, spec_vars, body_vars, run_id_, package_name,
                                package_no, is_assessment_, serially_reusable):
        log_data = {"run_id": run_id_, "is_assessment": is_assessment_}
        self.logger.info("generate_insert_queries:checking one time block is present or not", extra={"data": log_data})

        """
    Generates and executes SQL INSERT queries to insert variable details into a database table.
    This method constructs INSERT queries to insert variable details (such as schemaname,package_name, var_name, var_dt,var_value,decl_block,assign_type, has_one_time_block)
    into the database table 't_dmap_pkg_var'. It iterates over a list of variables and constructs the INSERT queries
    using parameterized values. The INSERT queries are executed using a database cursor.
    Returns:
        bool: True if the variables are defined after a PRAGMA SERIALLY_REUSABLE declaration; otherwise, False.
    """

        if is_assessment_:
            assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
            pg_conn_info = {
                "user": DbConfig.assessment_db_user,
                "password": DbConfig.assessment_db_password,
                "host": assessment_db_host,
                "database": DbConfig.assessment_db_name,
                "port": assessment_db_port
            }
            post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_, pg_conn_info=pg_conn_info)
            post_obj.db_connect()
        else:
            post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_=run_id_)
            post_obj.db_connect()

        try:
            variables_after_pragma = []
            if re.search(r'PRAGMA SERIALLY_REUSABLE;', str(spec_split), re.IGNORECASE) or re.search(
                    r'PRAGMA SERIALLY_REUSABLE;', str(body_split), re.IGNORECASE):
                if re.search(r'PRAGMA SERIALLY_REUSABLE;', str(spec_split), re.IGNORECASE):
                    variables_after_pragma.extend(spec_vars)
                if re.search(r'PRAGMA SERIALLY_REUSABLE;', str(body_split), re.IGNORECASE):
                    variables_after_pragma.extend(body_vars)

                obj_queries = []
                for var in variables_after_pragma:
                    if not var:  # Skip if var is an empty list
                        continue
                    query = """INSERT INTO dmap_extension.t_dmap_pkg_var_addls (schemaname, package_name, var_name, var_dt, var_value, decl_block, assign_type, has_one_time_block,serially_reusable)
                    VALUES (%(?1)s, %(?2)s, %(?3)s, %(?4)s, %(?5)s, %(?6)s, %(?7)s,%(?8)s,%(?9)s)
                     ON CONFLICT (schemaname, package_name, var_name) DO NOTHING """
                    params = {

                        '?1': var[0]['schemaname'].upper(),
                        '?2': var[0]["package_name"].upper(),
                        '?3': var[0]["var_name"].upper(),
                        '?4': var[0]["var_dt"],
                        '?5': var[0]["var_value"],
                        '?6': var[0]['decl_block'],
                        '?7': var[0]['assign_type'],
                        '?8': var[0]['has_one_time_block'],
                        '?9': serially_reusable}
                    obj_queries.append({"query": query, "params": params})
                for query_data in obj_queries:
                    post_obj.cursor.execute(query_data["query"], query_data["params"])
                post_obj.commit_changes()
                post_obj.db_disconnect()

            else:

                query = Assessment.insert_global_vars
                obj_queries = []
                for var in variables:
                    if not var:  # Skip if var is an empty list

                        continue
                    params = {

                        '?1': var[0]['schemaname'].upper(),
                        '?2': var[0]["package_name"].upper(),
                        '?3': var[0]["var_name"].upper(),
                        '?4': var[0]["var_dt"],
                        '?5': var[0]["var_value"],
                        '?6': var[0]['decl_block'],
                        '?7': var[0]['assign_type'],
                        '?8': var[0]['has_one_time_block']}

                    obj_queries.append({"query": query, "params": params})
                for query_data in obj_queries:
                    post_obj.cursor.execute(query_data["query"], query_data["params"])
                # Commit the transaction
                post_obj.commit_changes()
                post_obj.db_disconnect()
        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("generate_insert_queries:Exception occurred while executing query.",
                              extra={"data": log_data})
            raise Exception("generate_insert_queries: Error occurred while executing query." + str(error))

    def manage_plsql_modifications(self, plsql_code, new_text, type, run_id_,obj_type='Package'):
        log_data = {"run_id": run_id_, "type": type}
        self.logger.info(
            "manage_plsql_modifications:insert the text after each boundary marker in each procedure/function.",
            extra={"data": log_data})

        """
           Inserts text into PLSQL code based on whether a boundary marker exists:
           - If the boundary marker does not exist, insert the text before the first 'BEGIN' in each procedure/function.
           - If the boundary marker exists, insert the text after each boundary marker in each procedure/function.
           - If the incoming text is procedure to create GTTt, it gets appended after Begin
           - Also appends comments as per the text that needs to be appended.
           - If e.g we are appending global vars as local vars before begin we will insert comment like "Inserting Global vars as local vars"
           Args:
           object_code (str): Original PL/SQL code.
           new_text (str): Text to be inserted.

           Returns:
           str: Modified PL/SQL code.
           """
        try:
            if new_text is not None and new_text.strip() != '' and obj_type=='Package':

                body_without_create, spec_global_code, body_globals_code, spec_code, body_globals_code_with_createstmt, object_code = self.extract_declaration_code(
                    plsql_code, run_id_)
                declaration_code = spec_code + body_globals_code_with_createstmt
                # Define the boundary marker
                start_marker = f'--DMAP Conversion Comment: Global {type} moved as local {type}\n'
                boundary_marker = "--DMAP Conversion Comment: Declaration Boundary Ends\n"
                gtt_boundary = "--DMAP Conversion Comment: GTT Declaration added\n" if 'dmap_test_onetime_block_init' not in new_text else ''
                pattern = re.compile(rf"{boundary_marker}")

                # Check for existing boundary marker in the entire code
                boundary_exists = pattern.search(object_code)
                # Parse the PL/SQL code
                statements = sqlparse.parse(object_code)
                modified_sql = ''

                for statement in statements:
                    tokens = list(statement.flatten())
                    # Iterate over the parsed tokens and modify as needed
                    modified_tokens = []
                    for token in tokens:
                        # If the incoming text is gtt then append it after Begin else before
                        if type == 'gtt':
                            modified_tokens.append(token)
                        if str(token.ttype) not in ['Token.Text.Whitespace', 'Token.Text.Whitespace.Newline']:
                            # Detect the start of a procedure or function
                            if token.ttype is Keyword and token.value.upper() in ['PROCEDURE', 'FUNCTION']:
                                object_start = True
                            if token.ttype is Token.Name and 'dmap_test_onetime_block_init' in token.value and 'dmap_test_onetime_block_init' in new_text:
                                object_start = False
                            # Insert text after the first 'BEGIN' if no boundary marker exists globally
                            if token.ttype is Keyword and token.value.upper() == 'BEGIN' and object_start:
                                if not boundary_exists and type != 'gtt':
                                    modified_tokens.append(
                                        sqlparse.sql.Token(Text,
                                                           f"\n{start_marker}    {new_text}\n    {boundary_marker}"))
                                if type == 'gtt':
                                    modified_tokens.append(
                                        sqlparse.sql.Token(Text, f"\n  {new_text}\n    {gtt_boundary}"))
                                object_start = False
                            # If the boundary exists, insert new text after the boundary marker
                            elif token.ttype is Token.Comment.Single and boundary_marker.strip() in token.value and boundary_exists and type != 'gtt':
                                modified_tokens.append(sqlparse.sql.Token(Text, f"\n{start_marker}    {new_text}\n"))
                        if type != 'gtt':
                            modified_tokens.append(token)
                    # Rebuild the PL/SQL code from modified tokens
                    modified_sql = modified_sql + ''.join(map(str, modified_tokens))
                return declaration_code + modified_sql
            elif new_text is not None and new_text.strip() != '' and obj_type!='Package':
                object_start = False
                modified_sql = ''
                start_marker = f'--DMAP Conversion Comment: Global {type} moved as local {type}\n'
                boundary_marker = "--DMAP Conversion Comment: Declaration Boundary Ends\n"
                statements = sqlparse.parse(plsql_code)
                for statement in statements:
                    tokens = list(statement.flatten())
                    # Iterate over the parsed tokens and modify as needed
                    modified_tokens = []
                    for token in tokens:
                        if str(token.ttype) not in ['Token.Text.Whitespace', 'Token.Text.Whitespace.Newline']:
                            # Detect the start of a procedure or function
                            if token.ttype is Keyword and token.value.upper() in ['PROCEDURE', 'FUNCTION']:
                                object_start = True
                            # Insert text after the first 'BEGIN' 
                            elif token.ttype is Keyword and token.value.upper() == 'BEGIN' and object_start:
                                object_start = False
                                modified_tokens.append(sqlparse.sql.Token(Text,f"\n{start_marker}    {new_text}\n    {boundary_marker}"))
                        modified_tokens.append(token)    
                    modified_sql = modified_sql + ''.join(map(str, modified_tokens))
                return modified_sql                
            else:
                return plsql_code
        except Exception as e:
            self.logger.error("manage_plsql_modifications:Exception occured while appending text after Begin",
                              extra={"data": str(e)})
            print("Exception occured while appending text after Begin. Exception detail - ", e)

    def managing_cursors(self, plsql_code, run_id_):
        log_data = {"run_id": run_id_}
        self.logger.info("Extracted cursor declarations as a string.", extra={"data": log_data})

        """
    Parse PL/SQL code to extract cursor declarations.
    This method parses the given PL/SQL code to extract cursor declarations and returns them as a string.
    Returns:
        str: Extracted cursor declarations as a string.

    Raises:
        Exception: If an error occurs during the parsing process.
    """
        try:
            extracted_cursors = ''
            # Iterate over tokens in the parsed SQL
            plsql_without_comments = self.remove_comments(plsql_code, run_id_)
            body_split, spec_split, body_globals_code, spec_code, extracted_text_upperbdy, object_code = self.extract_declaration_code(
                plsql_without_comments, run_id_)
            combined_data = spec_split + body_globals_code
            parsed_sql = sqlparse.parse(combined_data)
            for statement in parsed_sql:
                token_number = 0
                tokens = list(statement.flatten())
                for token in tokens:
                    if str(token.ttype) not in ['Token.Text.Whitespace', 'Token.Text.Whitespace.Newline']:
                        token_number += 1
                        # Check if the token is an identifier indicating cursor and types declaration
                        if token.ttype is Token.Keyword and token.value.upper() == 'CURSOR' and token_number == 1:
                            extracted_cursors += str(statement) + '\n'
                            break
            return extracted_cursors
        except Exception as e:
            # Handle any exceptions
            print(f"An error occurred: {e}")
            log_data["error"] = str(e)
            self.logger.error("Error ocurrred while extracting CURSORs", extra={"data": log_data})
            print(f"parsing4rCURSOR: An error occurred: {e}")

    # Function to extract details from a likely variable declaration statement
    def extract_local_var_details(self, statement, run_id_):
        log_data = {"run_id": run_id_, "statement": statement}
        self.logger.info("Extracting local variable details from following statement", extra={"data": log_data})

        """
        Extracts variables from a statement that is likely a variable declaration statement if an incoming
        - Every statement that contains variable declaration requires 2 things - variable name and variable datatype
        - Function will inspect the respective tokesn in statement
        - Will look for identifier and datatype token
        - Datatype will either be Oracle default datatype like varchar2 or the statement will contain %type in the tokens.
        Args:
        statement (str): sql statement
        Returns:
        Dict containing variable information
        """

        try:

            pattern = re.compile(
                r"\s*\b(?P<name>\w+)\s+"  # Variable name
                r"(?P<constant>CONSTANT\s+)?"  # Optional CONSTANT keyword
                r"(?P<datatype>[a-zA-Z0-9_#.]+(\s*\(\s*\d+\))?(%TYPE)?)\s*"  # Data type, with optional precision or %TYPE
                r"(DEFAULT\s+(?P<default>.*?))?"  # Optional DEFAULT value
                r"(?::=)?\s*(?P<value>[^;]*)?;",  # Optional assignment with :=
                re.IGNORECASE
            )

            variables = {}

            for match in pattern.finditer(str(statement)):
                # Extracting the groups from each match
                name = match.group('name')
                datatype = match.group('datatype')
                value = match.group('value')

                variables = ({
                    "name": name,
                    "datatype": datatype,
                    "value": value
                })

            return variables
        except Exception as e:
            self.logger.error("Exception occured while extracting variables information from sql statement",
                              extra={"data": log_data})
            print("Exception occured while extracting variables information from sql statement. Exception detail - ", e)

    def extract_local_vars(self, object_code, run_id_):
        log_data = {"run_id": run_id_}
        self.logger.info(
            "Every statement that contains variable declaration requires 2 things - variable name and variable datatype",
            extra={"data": log_data})

        """
        Extracts local variables from the provided PLSQL's splitted code
        - These variables are searched after the Procedure and before the Begin keywords in body of each Package.
        - Precisely the local vars will be between IS|AS keyword and BEGIN or DMAP Comment that we add in previous steps
        Args:
        object_code (str): Part of splitted PL/SQL code.
        Returns:
        List: List of local vars.
        """
        try:
            pattern = re.compile(
                r'\b(PROCEDURE|FUNCTION) (\w+)\b(.*?)(?:IS|AS)\s+(.*?)(?:--DMAP Conversion Comment: Global|\s+BEGIN\s+)',
                re.IGNORECASE | re.DOTALL
            )
            local_vars = []
            for match in pattern.finditer(object_code):
                content = match.group(1)
                code_without_comments = self.remove_comments(content, run_id_)
                statements = sqlparse.parse(code_without_comments)
                for statement in statements:
                    local_var_present = self.likely_var_declaration(statement, run_id_)
                    if local_var_present:
                        variables = self.extract_local_var_details(statement, run_id_)
                        local_vars.append(variables['name'])

                return local_vars
        except Exception as e:
            self.logger.error("Exception occurred while fetching local vars", extra={"data": log_data})
            print("Exception occurred while fetching GVs and data mapping ", e)

    def extract_global_vars(self, schema_name, run_id_, is_assessment_):
        log_data = {"schema": schema_name}
        self.logger.info("Extracting  GVs as wells as Oracle to PG Datatype Mapping from Dmap DB",
                         extra={"data": log_data})
        """
        Extracts  GVs as wells as Oracle to PG Datatype Mapping from Dmap DB
        - Extracts the GVs based on Schema
        Args:
        schema_name(str)
        package_name(str)
        Returns:
        list(of tuples), dict
        """
        try:

            if is_assessment_:
                assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
                pg_conn_info = {
                    "user": DbConfig.assessment_db_user,
                    "password": DbConfig.assessment_db_password,
                    "host": assessment_db_host,
                    "database": DbConfig.assessment_db_name,
                    "port": assessment_db_port
                }
                post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_, pg_conn_info=pg_conn_info)
                post_obj.db_connect()
            else:
                post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_=run_id_)
                post_obj.db_connect()

            post_obj.cursor.execute(Assessment.get_global_vars, {'?1': schema_name})
            global_vars = post_obj.cursor.fetchall()
            post_obj.db_disconnect()

            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            db_obj.cursor.execute(Assessment.get_data_types)
            data_type_mapping = db_obj.cursor.fetchall()
            data_type_map = {key: value for key, value in data_type_mapping}
            data_type_map['DATE'] = 'TIMESTAMP WITHOUT TIME ZONE'

            db_obj.db_disconnect()
            return global_vars, data_type_map

        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while fetching GVs and data mapping", extra={"data": log_data})
            print("Exception occurred while fetching GVs and data mapping ", error)

    def subprocess_get_set(self, schema_name, pkg_name, statement, variables_found, global_vars, object_type,
                           data_type_map, run_id_, temp_vars_str, type='Package'):
        """
        Modifies the incoming sql statement
        - Replaces all get patterns with standard get function of DMAP
        - Repalces 5 types of set patterns
         - If set pattern is with Select into statement it replaces the original variable with a temp var and then moves the value of temp var to original var using Set Proc of DMAP
         - If set pattern is with Fetch cursor into variable statement then same as above
         - If the set pattern is Direct Assignment then the pattern is just changed with Set Proc of DMAP
         - If the set pattern is Function Assignment then same thing done as in Select into cluase
         - If the set pattern is a procedure call then first the temp var is initiated with original var in db then original var is repalced with temp var and then Set Proc of DMAP is called
        Args:
        object_code (str): PL/SQL code.
        schema_name,pkg_name,statement,variables_found, global_vars , object_type, data_type_map
        Returns:
        List: List of local vars.
        """
        log_data = {"pkg_name": pkg_name}
        self.logger.info(
            "subprocess_get_set: Replacing all get or set patterns with standard get or set function of DMAP",
            extra={"data": log_data})
        try:
            flags = re.IGNORECASE | re.MULTILINE
            var_names = {key[2].upper() for key in global_vars.keys()}
            if type == 'Package':
                flags |= re.DOTALL
            modified_statement = statement
            keyword_type = 'call'

            # Case 1 Handling SELECT INTO Assignment Using regex, e.g., Select count(*) into x;
            select_into_pattern = (
                fr"SELECT\s+.+?\s+INTO\s+(.+?)\s+FROM\s+.+?\s*;"
            )

            match = re.search(select_into_pattern, str(modified_statement), flags)

            if match:
                temp_vars = []
                set_procs = []
                original_select_into = match.group(0)
                vars_str = match.group(1)
                into_vars_list = [var.strip() for var in vars_str.split(',')]
                run_process = False

                for var in into_vars_list:
                    parts = var.split('.')
                    var_name = parts[-1]
                    if var_name in variables_found:
                        schema = parts[-3] if len(parts) > 2 else schema_name
                        package_name = parts[-2] if len(parts) > 1 else pkg_name
                        key = (schema.upper(), package_name.upper(), var_name.upper())
                        temp_var = f"{var_name}_temp"
                        var_type = global_vars.get(key, ('None', 'None'))[0]
                        if var_type != 'None':
                            temp_vars_str.append(f'{temp_var} {var_type} ;')
                        has_otb = global_vars.get(key, ('None', 'None'))[1]
                        temp_vars.append(temp_var)
                        set_procs.append(
                            f"\n {keyword_type} dmap_extension.p_dmap_set_pkg_var('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}',({temp_var})::text, '{has_otb}');")
                    else:
                        temp_vars.append(var)

                    # Replace original variable name in the SELECT INTO statement with temp variable
                modified_into_vars = ', '.join(temp_vars)
                modified_select_into = re.sub(fr"INTO\s+.+?\s+FROM", f"INTO {modified_into_vars} FROM",
                                              original_select_into, flags=re.IGNORECASE | re.DOTALL)
                modified_statement = str(modified_statement).replace(original_select_into, modified_select_into)
                for set_proc in set_procs:
                    modified_statement += set_proc

            # Case 2 Handling SELECT INTO Assignment Using regex, e.g., Select count(*) into x;
            fetch_into_pattern = (
                fr"FETCH\s+.+\s+INTO\s+(.+?)\s*;"
            )

            match = re.search(fetch_into_pattern, str(modified_statement), flags)

            if match:
                temp_vars = []
                set_procs = []
                original_fetch_into = match.group(0)
                vars_str = match.group(1)
                fetch_vars_list = [var.strip() for var in vars_str.split(',')]
                run_process = False

                for var in fetch_vars_list:
                    parts = var.split('.')
                    var_name = parts[-1]
                    if var_name in variables_found:
                        schema = parts[-3] if len(parts) > 2 else schema_name
                        package_name = parts[-2] if len(parts) > 1 else pkg_name
                        key = (schema.upper(), package_name.upper(), var_name.upper())
                        temp_var = f"{var_name}_temp"
                        var_type = global_vars.get(key, ('None', 'None'))[0]
                        if var_type != 'None':
                            temp_vars_str.append(f'{temp_var} {var_type} ;')
                        has_otb = global_vars.get(key, ('None', 'None'))[1]
                        temp_vars.append(temp_var)
                        set_procs.append(
                            f"\n {keyword_type} dmap_extension.p_dmap_set_pkg_var('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}',({temp_var})::text, '{has_otb}');")
                    else:
                        temp_vars.append(var)

                    # Replace original variable name in the SELECT INTO statement with temp variable
                modified_fetch_vars = ', '.join(temp_vars)
                modified_fetch_into = re.sub(fr"INTO\s+.+?\s*;", f"INTO {modified_fetch_vars} ;", original_fetch_into,
                                             flags=re.IGNORECASE | re.DOTALL)
                modified_statement = str(modified_statement).replace(original_fetch_into, modified_fetch_into)
                for set_proc in set_procs:
                    modified_statement += set_proc
            # Case 3 & 4 Handling Direct/Function Assignment, e.g., x := 5 or x:= Func(5);
            for variable in variables_found:
                var_name = variable

                direct_assignment_pattern = (
                    rf"(?:(?P<schema>\w+)\.)?(?:(?P<package>\w+)\.)?{re.escape(var_name)}\s*:=\s*(.+?)\s*;"
                )
                match = re.search(direct_assignment_pattern, str(modified_statement), flags)
                if match:
                    original_assignment = match.group(0)
                    if match.group('schema') and match.group('package'):
                        schema = match.group('schema')
                        package_name = match.group('package')
                    else:
                        schema = schema_name
                        package_name = match.group('schema') if match.group('schema') else pkg_name
                    key = (schema.upper(), package_name.upper(), var_name.upper())
                    var_type = global_vars.get(key, ('None', 'None'))[0]
                    has_otb = global_vars.get(key, ('None', 'None'))[1]
                    assignment = match.group(3).strip()
                    temp_var = f"{var_name}_temp"
                    if var_type != 'None':
                        temp_vars_str.append(f'{temp_var} {var_type} ;')

                    # Check for function call (look for a name followed by (parameters))
                    if re.match(r"\w+\s*\(.*\)", assignment) and not assignment.startswith("'"):
                        # It's a function call, use a temp var
                        modified_direct_assignment = re.sub(
                            fr"(?:(?P<schema>\w+)\.)?(?:(?P<package>\w+)\.)?{re.escape(var_name)}\s*:=\s*",
                            f"{temp_var} := ", original_assignment, flags=re.IGNORECASE)
                        modified_statement = str(modified_statement).replace(original_assignment,
                                                                             modified_direct_assignment)
                        modified_statement += f"\n {keyword_type} dmap_extension.p_dmap_set_pkg_var('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}',({temp_var})::text, '{has_otb}');"
                    else:
                        # Check for string literals starting with ' for Direct Assignment
                        # Assume it's a numeric, boolean, or simple variable assignment
                        modified_direct_assignment = re.sub(direct_assignment_pattern,
                                                            f"\n {keyword_type} dmap_extension.p_dmap_set_pkg_var('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}',({assignment})::text, '{has_otb}');"
                                                            , original_assignment, flags=re.IGNORECASE)
                        modified_statement = str(modified_statement).replace(original_assignment,
                                                                             modified_direct_assignment)

            # Case 5 Handling Procedure OUT Assignment, e.g. Proc(10,x), Will also handle Function patterns of same usage;
            # proc_call_pattern = (
            #     fr"^(?!.*dbms_output\.put_line).*\b([a-zA-Z][\w$#]*)\s*\(([^)]+)\)\s*;$"
            # )
            proc_call_pattern = (
                r"^(?!.*dbms_output\.put_line)(?!.*\bCONSTANT\b)"
                r".*?\b([a-zA-Z][\w$#]*)\s*\(([^)]+)\)\s*;$"
            )
            match = re.search(proc_call_pattern, str(modified_statement), flags)
            if match:
                temp_vars = []
                get_fns = []
                set_procs = []
                ignore_keywords = ['RTRIM', 'LTRIM']
                original_proc_call = match.group(0)
                proc_name = match.group(1)
                args_str = match.group(2)
                args_list = [var.strip() for var in args_str.split(',')]
                run_process = False

                for var in args_list:
                    base_var_name = var
                    if '=>' in base_var_name:
                        match_base_var_name = re.search(r'=>\s*([\w\.]+)', base_var_name)
                        if match_base_var_name:
                            base_var_name = match_base_var_name.group(1).strip()
                            base_var_name = base_var_name.split('.')[-1]
                    else:
                        base_var_name = var.split('.')[-1]
                    if base_var_name in variables_found:
                        run_process = True
                        break
                if run_process is True and proc_name.upper() not in ignore_keywords:
                    for arg in args_list:
                        assignment_flag = False
                        var_name_with_assignment = ''
                        parts = arg.split('.')
                        var_name = parts[-1]
                        if '=>' in var_name:
                            match_var_name = re.search(r'=>\s*(\w+)', var_name)
                            if match_var_name:
                                var_name = match_var_name.group(1).strip()
                                var_name_with_assignment = re.sub(r'=>\s*\w+', f'=> {var_name}_temp',
                                                                  var_name_with_assignment)
                        if var_name in variables_found:
                            parts = arg.split('.')
                            schema = parts[-3] if len(parts) > 2 else schema_name
                            if len(parts) > 1:
                                if '=>' in parts[-2]:
                                    package_name = parts[-2].split('=>')[-1].strip()
                                else:
                                    package_name = parts[-2].strip()
                            else:
                                package_name = pkg_name
                            var_name = parts[-1]
                            if '=>' in var_name:
                                assignment_flag = True
                                var_name_with_assignment = var_name
                                match_var_name = re.search(r'=>\s*(\w+)', var_name)
                                if match_var_name:
                                    var_name = match_var_name.group(1).strip()
                                    var_name_with_assignment = re.sub(r'=>\s*\w+', f'=> {var_name}_temp',
                                                                      var_name_with_assignment)

                            key = (schema.upper(), package_name.upper(), var_name.upper())
                            temp_var = f"{var_name}_temp"
                            var_type = global_vars.get(key, ('None', 'None'))[0]
                            if var_type != 'None':
                                temp_vars_str.append(f'{temp_var} {var_type} ;')
                            mapped_type = data_type_map.get(var_type.upper(), var_type)
                            raw_has_otb = global_vars.get(key, ('None', 'None'))[1]
                            # Normalize value
                            if raw_has_otb in (None, '', 'None'):
                                has_otb = ''
                            else:
                                has_otb = str(raw_has_otb).strip()

                            if assignment_flag:
                                temp_vars.append(var_name_with_assignment)
                            else:
                                temp_vars.append(temp_var)
                            get_fns.append(
                                f"\n {temp_var} := dmap_extension.f_dmap_get_pkg_var('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}', '{has_otb}')::{mapped_type};")
                            set_procs.append(
                                f"\n {keyword_type} dmap_extension.p_dmap_set_pkg_var('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}',({temp_var})::text, '{has_otb}');")
                        else:
                            temp_vars.append(arg)
                    modified_proc_args = ', '.join(temp_vars)
                    modified_proc_call = re.sub(fr"\(([^)]+)\)", f"({modified_proc_args})", original_proc_call,
                                                flags=re.IGNORECASE)
                    for get_fn in get_fns:
                        modified_statement = f'{get_fn}' + str(modified_statement)
                    modified_statement = str(modified_statement).replace(original_proc_call, modified_proc_call)
                    for set_proc in set_procs:
                        modified_statement += set_proc
            # adding alias name if not present in select especially in pivot or unpivot scenario
            pivot_pattern = (
                r"\((SELECT .*?)\)\s*(PIVOT|UNPIVOT)"
            )
            match = re.search(pivot_pattern, str(modified_statement), re.IGNORECASE|re.DOTALL)
            if match:
                select_query = match.group(1)
                select_query = self.add_alias_to_select(select_query, var_names)
                # Replace the matched SELECT query with the modified one
                modified_statement = re.sub(
                    re.escape(match.group(1)), select_query, str(modified_statement), count=1
                )
            # Get Patterns
            modified_tokens = []
            parsed_modified_statement = sqlparse.parse(str(modified_statement))
            for parsed_statement in parsed_modified_statement:
                temp_tokens = []
                tokens_to_remove = []
                tokens = list(parsed_statement.flatten())
                i = 0
                in_insert_values = False
                in_pivot_unpivot = False
                parenthesis_count = 0
                while i < len(tokens):
                    token = tokens[i]
                    if token.ttype is Token.Keyword.DML and token.value.upper() == 'INSERT':
                            in_insert_values = True
                    if in_insert_values and token.value.upper() =='VALUES':
                        in_insert_values = False
                    elif token.ttype is Token.Name and token.value.upper() in ("PIVOT", "UNPIVOT"):
                        in_pivot_unpivot = True
                    if in_pivot_unpivot:
                        if token.ttype is Token.Punctuation and token.value == '(':
                            parenthesis_count += 1
                        elif token.ttype is Token.Punctuation and token.value == ')':
                            parenthesis_count -= 1
                            if parenthesis_count == 0:  # Matched closing parenthesis
                                in_pivot_unpivot = False
                    if token.ttype is Token.Name and token.value in variables_found and not in_insert_values and not in_pivot_unpivot and tokens[i-2].value.upper()!='REC':
                    # if token.ttype is Token.Name and token.value in variables_found:
                        if i > 4 and tokens[i - 1].value == '.' and tokens[i - 3].value == '.':
                            schema = str(tokens[i - 4])
                            package_name = str(tokens[i - 2])
                            tokens_to_remove += [i - 4, i - 3, i - 2, i - 1]
                        elif i > 2 and tokens[i - 1].value == '.' and tokens[i - 3].value != '.':
                            schema = schema_name
                            package_name = str(tokens[i - 2])
                            tokens_to_remove += [i - 2, i - 1]
                        else:
                            schema = schema_name
                            package_name = pkg_name
                        var_name = token.value
                        key = (schema.upper(), package_name.upper(), var_name.upper())
                        var_type = global_vars.get(key, ('None', 'None'))[0]
                        mapped_type = data_type_map.get(var_type.upper(), var_type)
                        if var_type != 'None':
                            raw_has_otb = global_vars.get(key, ('None', 'None'))[1]
                            if raw_has_otb in (None, '', 'None'):
                                has_otb = ''
                            else:
                                has_otb = str(raw_has_otb).strip()

                            new_token = f"dmap_extension.f_dmap_get_pkg_var('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}', '{has_otb}')::{mapped_type}"
                            temp_tokens.append(sqlparse.sql.Token(Text, f'{new_token}'))
                        else:
                            temp_tokens.append(token)
                    else:
                        temp_tokens.append(token)
                    i += 1
                tokens_to_remove.sort(reverse=True)
                for index in tokens_to_remove:
                    temp_tokens.pop(index)
                modified_tokens.extend(temp_tokens)
            modified_code = ''.join(map(str, modified_tokens))
            return str(modified_code), temp_vars_str
        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error(
                "Exception occurred while Replaces all get/set patterns with standard get/set patterns of DMAP",
                extra={"data": log_data})
            print("Exception occurred while Replaces all get patterns with standard get function of DMAP ", error)


    def process_var_gets_sets(self, modified_plsqlcode, schema_name, run_id_, is_assessment_=True,is_utility=None):
        """
        Processes variable gets and sets in the PL/SQL code, managing global variables and local variables shadowing
        global ones.
        Returns:
            str: Modified PL/SQL code after processing variable gets and sets.
        """
        log_data = {"run_id": run_id_, "schema_name": schema_name}
        self.logger.info("processing var gets and sets", extra={"data": log_data})
        modified_plsqlcode = re.sub(r'/;', r'/', modified_plsqlcode)
        comments_block, modified_plsqlcode = CommonUtils.to_replace_comments_with_dmap_placeholder_for_pgv(modified_plsqlcode)
        # Fetch Global Vars from DB
        global_vars, data_type_map = self.extract_global_vars(schema_name, run_id_, is_assessment_=True)
        global_vars = global_vars or []
        data_type_map = data_type_map or {}
        dmap_modified_pkgs = ''
        dmap_file_name = None
        if is_utility is None:
            pattern = r"--DMAP Converted Package - (.+?) Start \n(.*?)\n--DMAP Converted Package End"
            matches = re.finditer(pattern, modified_plsqlcode, re.IGNORECASE | re.DOTALL)
        else:
            pattern = r"--DMAP Converted Package - (.+?) Start \n(.*?)\n--DMAP_File_Name - (.+?)\n--DMAP Converted Package End"
            matches = re.finditer(pattern, modified_plsqlcode, re.IGNORECASE | re.DOTALL)
        pk = 0
        for match in matches:
            try:
                pk += 1
                pkg_temp_vars = []
                pkg_temp_var_str = ''
                pkg_name = match.group(1)
                print(f'{pkg_name} - {pk} - PRocess Var Get set Begins')
                plsqlcode = match.group(2)
                if is_utility is not None:
                    dmap_file_name = match.group(3)
                # Split plsql code
                body_without_create, spec_global_code, body_globals_code, spec_code, body_globals_code_with_createstmt, object_code = self.extract_declaration_code(
                    plsqlcode, run_id_)
                declaration_code = spec_code + body_globals_code_with_createstmt

                # Split commentless plsql code
                plsql_without_comments = self.remove_comments(plsqlcode, run_id_)
                cr_body_without_create, cr_spec_global_code, cr_body_globals_code, cr_spec_code, cr_body_globals_code_with_createstmt, cr_object_code = self.extract_declaration_code(
                    plsql_without_comments, run_id_)
                if cr_object_code is not None and cr_object_code.strip() != '':
                    local_vars = self.extract_local_vars(cr_object_code, run_id_)
                    # Filter local variables shadowing global variables
                    local_vars = local_vars or []
                    global_dict = {
                        (schema_name, package_name, var_name): (var_type, otb)
                        for schema, package_name, var_name, var_type, otb in global_vars
                        if not (schema == schema_name and package_name == pkg_name and var_name in local_vars)
                    }
                    statements = sqlparse.parse(object_code)
                    invoke_subprocess = False
                    gtt_boundary_end = False
                    modified_object_code = ''
                    object_type = ''
                    boundary_marker = "--DMAP Conversion Comment: GTT Declaration added\n"
                    for statement in statements:
                        # print(statement)
                        temp_vars_str = []
                        stmt_temp_vars = []
                        assignment_var = False
                        invoke_subprocess = False
                        variables_found = []
                        check_var = False
                        tokens = list(statement.flatten())
                        i = 0
                        while i < len(tokens):
                            token = tokens[i]
                            if str(token.ttype) in ['Token.Keyword', 'Token.Comment.Single', 'Token.Name'] or token.value == ':=' or token.value ==';':
                                if token.ttype is Token.Keyword and token.value.upper() in ['PROCEDURE', 'FUNCTION']:
                                    object_type = token.value.upper()
                                    check_var = True
                                    gtt_boundary_end = False
                                if token.ttype is Token.Comment.Single and boundary_marker.strip() in token.value:
                                    gtt_boundary_end = True
                                    check_var = False
                                if check_var and token.ttype is Token.Assignment and token.value == ":=" and not gtt_boundary_end :
                                    assignment_var = True
                                if check_var and token.ttype is Token.Name and not gtt_boundary_end and assignment_var and any(
                                        token.value.upper() == var_name for schema, package, var_name in
                                        global_dict.keys()) and token.value not in variables_found:
                                        variables_found.append(token.value)
                                        invoke_subprocess = True
                                if check_var and assignment_var and token.value == ';':
                                    assignment_var = False
                                if token.ttype is Token.Name and any(
                                        token.value.upper() == var_name for schema, package, var_name in
                                        global_dict.keys()) and gtt_boundary_end:
                                    if i > 4 and tokens[i - 1].value == '.' and tokens[i - 3].value == '.':
                                        schema_preceding = str(tokens[i - 4])
                                        package_preceding = str(tokens[i - 2])
                                    elif i > 2 and tokens[i - 1].value == '.' and tokens[i - 3].value != '.':
                                        schema_preceding = schema_name
                                        package_preceding = str(tokens[i - 2])
                                    else:
                                        schema_preceding = schema_name
                                        package_preceding = pkg_name
                                    if any(
                                            schema_preceding.upper() == schema and package_preceding.upper() == pkg and token.value.upper() == var_name
                                            for schema, pkg, var_name in global_dict.keys()):
                                        invoke_subprocess = True
                                        if token.value not in variables_found:
                                            variables_found.append(token.value)
                            i += 1
                        if invoke_subprocess:
                            try:
                                modified_sql, stmt_temp_vars = self.subprocess_get_set(schema_name, pkg_name, statement,
                                                                                       variables_found, global_dict,
                                                                                       object_type, data_type_map,
                                                                                       run_id_, temp_vars_str)
                            except Exception as e:
                                modified_sql = str(statement)
                        else:
                            modified_sql = str(statement)

                        modified_object_code += modified_sql

                        # Add statement's global temp vars to package list only if they don't already exist
                        for element in stmt_temp_vars:
                            if element.strip().lower() not in pkg_temp_vars:
                                pkg_temp_vars.append(element.strip().lower())
                                pkg_temp_var_str += f'{element} \n'

                    modified_plsql = declaration_code + modified_object_code

                    # Insert temp vars created in pattern change as a local ref
                    if pkg_temp_var_str is not None and pkg_temp_var_str.strip() != '':
                        modified_plsql = self.manage_plsql_modifications(modified_plsql, pkg_temp_var_str,
                                                                         'Temp Variables', run_id_)

                    dmap_modified_pkgs = f'\n /* DMAP Converted Package - {pkg_name} Start */ \n' + modified_plsql + '\n--DMAP Converted Package End\n'
                else:
                    dmap_modified_pkgs = f'\n /* DMAP Converted Package - {pkg_name} Start */ \n' + plsqlcode + '\n--DMAP Converted Package End\n'


            except Exception as error:
                log_data["error"] = str(error)
                self.logger.error("Exception occurred while Processing variable gets and sets in the PL/SQL code",
                                  extra={"data": log_data})
                print(
                    f"Exception occurred while Processes variable gets and sets in the PL/SQL code, managing global variables for package {pkg_name}",
                    error)
                dmap_modified_pkgs = '\n--Issue in Modified PL/SQL code\n'

            # Start processing type changes in the modified sql code
            try:
                dmap_processed_pkg_ddl = self.process_types(run_id_, dmap_modified_pkgs, pkg_name, schema_name,
                                                            is_assessment_)
                dmap_processed_pkg_ddl = CommonUtils.to_replace_placeholders_with_comments_for_pgv(comments_block, dmap_processed_pkg_ddl)
            except Exception as e:
                log_data = {"run_id": run_id_, "schema_name": schema_name, "package_name": pkg_name}
                self.logger.error(f"Exception occurred while writing DMAP modified packages to file.",
                                  extra={"data": log_data})
                dmap_modified_pkgs = CommonUtils.to_replace_placeholders_with_comments_for_pgv(comments_block, dmap_modified_pkgs)
                dmap_processed_pkg_ddl = dmap_modified_pkgs

            # Writing the dmap processed package to a file for further process by ora2pg
            # comments_block, ddl = (RemoveComments.RemoveCommentsCls().
            #                                           to_replace_comments_with_dmap_placeholder('', reset=False,
            #                                                                                     object_type='package',
            #                                                                                     run_id=run_id_))
            # dmap_processed_pkg_ddl = (RemoveComments.RemoveCommentsCls().
            #                           to_replace_dmap_placeholders_with_actual_comments(comments_block,
            #                                                                             dmap_processed_pkg_ddl))
            self.write_package_to_file(run_id_, dmap_processed_pkg_ddl, pkg_name, pk,dmap_file_name=dmap_file_name)

    def process_var_gets_sets_other_object_types(self, plsqlcode, schema_name, run_id_, obj_type, is_assessment_=True):
        """
        Processes variable gets and sets in the PL/SQL code, managing global variables and local variables shadowing
        global ones.
        Returns:
            str: Modified PL/SQL code after processing variable gets and sets.
        """
        log_data = {"run_id": run_id_, "schema_name": schema_name,"object_type": obj_type}
        self.logger.info("processing var gets and sets for other objects with ", extra={"data": log_data})
        # Fetch Global Vars from DB
        global_vars, data_type_map = self.extract_global_vars(schema_name, run_id_, is_assessment_=True)
        global_vars = global_vars or []
        data_type_map = data_type_map or {}
        pattern = rf"--DMAP Converted {obj_type} - (.+?) Start \n(.*?)\n--DMAP Converted {obj_type} Completed"
        matches = re.finditer(pattern, plsqlcode , re.IGNORECASE | re.DOTALL)
        pk = 0
        authid_patterns = [r'AUTHID\s+DEFINER', r'AUTHID\s+CURRENT_USER']
        for match in matches:
            try:
                pk += 1
                obj_temp_vars = []
                obj_temp_var_str = ''
                pkg_name = match.group(1)
                print(f'{pkg_name} - {pk} - PRocess Var Get set Begins')
                plsqlcode = match.group(2)
                if plsqlcode is not None and plsqlcode.strip() != '':
                    global_dict = {
                        (schema_name, package_name, var_name): (var_type, otb)
                        for schema, package_name, var_name, var_type, otb in global_vars
                    }
                    for authid_pattern in authid_patterns:
                        plsqlcode = re.sub(authid_pattern, '', plsqlcode, flags=re.IGNORECASE | re.DOTALL)
                    statements = sqlparse.parse(plsqlcode)
                    invoke_subprocess = False
                    gtt_boundary_end = False
                    modified_plsql = ''
                    object_type = obj_type
                    boundary_marker = ["BEGIN"]
                    for statement in statements:
                        # print(statement)
                        temp_vars_str = []
                        stmt_temp_vars = []
                        invoke_subprocess = False
                        variables_found = []
                        assignment_var = False
                        check_var = False
                        tokens = list(statement.flatten())
                        i = 0
                        while i < len(tokens):
                            token = tokens[i]
                            if str(token.ttype) in ['Token.Keyword',  'Token.Name'] or token.value == ':=' or token.value ==';':
                                check_var = True
                                if token.ttype is Token.Keyword and token.value.upper() in boundary_marker  :
                                    gtt_boundary_end = True
                                    check_var = False
                                if check_var and token.ttype is Token.Assignment and token.value == ":=" and not gtt_boundary_end:
                                    assignment_var = True
                                if check_var and token.ttype is Token.Name and not gtt_boundary_end and assignment_var and any(
                                        token.value.upper() == var_name for schema, package, var_name in
                                        global_dict.keys()) and token.value not in variables_found:
                                        variables_found.append(token.value)
                                        invoke_subprocess = True
                                if check_var and assignment_var and token.value == ';':
                                    assignment_var = False
                                if token.ttype is Token.Name and any(
                                        token.value.upper() == var_name for schema, package, var_name in
                                        global_dict.keys()) and gtt_boundary_end:
                                    if i > 4 and tokens[i - 1].value == '.' and tokens[i - 3].value == '.':
                                        schema_preceding = str(tokens[i - 4])
                                        package_preceding = str(tokens[i - 2])
                                    elif i > 2 and tokens[i - 1].value == '.' and tokens[i - 3].value != '.':
                                        schema_preceding = schema_name
                                        package_preceding = str(tokens[i - 2])
                                    else:
                                        schema_preceding = 'blank_dmap_schema'
                                        package_preceding = 'blank_dmap_pkg'
                                    if any(
                                            schema_preceding.upper() == schema and package_preceding.upper() == pkg and token.value.upper() == var_name
                                            for schema, pkg, var_name in global_dict.keys()):
                                        invoke_subprocess = True
                                        if token.value not in variables_found:
                                            variables_found.append(token.value)
                            i += 1
                        if invoke_subprocess:
                            try:
                                modified_sql, stmt_temp_vars = self.subprocess_get_set(schema_name, pkg_name, statement,
                                                                                       variables_found, global_dict,
                                                                                       object_type, data_type_map,
                                                                                       run_id_, temp_vars_str, obj_type)
                            except Exception as e:
                                modified_sql = str(statement)
                        else:
                            modified_sql = str(statement)

                        modified_plsql += modified_sql
                        # Add statement's global temp vars to package list only if they don't already exist
                        for element in stmt_temp_vars:
                            if element.strip().lower() not in obj_temp_vars:
                                obj_temp_vars.append(element.strip().lower())
                                obj_temp_var_str += f'{element} \n'


                    # Insert temp vars created in pattern change as a local ref
                    if obj_temp_var_str is not None and obj_temp_var_str.strip() != '':
                        modified_plsql = self.manage_plsql_modifications(modified_plsql, obj_temp_var_str,
                                                                         'Temp Variables', run_id_,obj_type='Other')

                    dmap_modified_pkgs = f'\n /* DMAP Converted {obj_type} - {pkg_name} Start */ \n' + modified_plsql + f'\n--DMAP Converted {obj_type} Completed\n'
                else:
                    dmap_modified_pkgs = f'\n /* DMAP Converted {obj_type} - {pkg_name} Start */ \n' + plsqlcode + f'\n--DMAP Converted {obj_type} Completed\n'


            except Exception as error:
                log_data["error"] = str(error)
                self.logger.error(f"Exception occurred while Processing variable gets and sets in the PL/SQL code for object_type = {obj_type}",
                                  extra={"data": log_data})
                print(
                    f"Exception occurred while Processes variable gets and sets in the PL/SQL code, managing global variables for {obj_type} {pkg_name}",
                    error)
                dmap_modified_pkgs = f'\n /*Conversion had issues, DMAP Unconverted {obj_type} - {pkg_name} Start */ \n' + plsqlcode + f'\n--DMAP Converted {obj_type} Completed\n'


            # Writing the dmap processed package to a file for further process by ora2pg
            # comments_block, ddl = (RemoveComments.RemoveCommentsCls().
            #                                           to_replace_comments_with_dmap_placeholder('', reset=False,
            #                                                                                     object_type=f'{obj_type.lower()}',run_id=run_id_))
            # dmap_processed_obj_ddl = (RemoveComments.RemoveCommentsCls().
            #                           to_replace_dmap_placeholders_with_actual_comments(comments_block,
            #                                                                             dmap_modified_pkgs))
            self.write_package_to_file(run_id_, dmap_modified_pkgs,pkg_name,pk, obj_type)



    def write_package_to_file(self, run_id_, dmap_processed_object_ddl, pkg_name, pkg_no, object_type='package',dmap_file_name=None):
        log_data = {"run_id": run_id_,"object_type": object_type}
        self.logger.info(f"writing PGV modified {object_type} to file with ", extra={"data": log_data})
        dump_package_dir = str(Config.ConfigCls().get_token('ORA2PG', f'{object_type.lower()}.dump.dir.format')) + str(run_id_)
        full_package_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'), dump_package_dir)
        try:
            if not os.path.exists(full_package_path):
                os.mkdir(full_package_path)
            if dmap_file_name is None:
                clean_pkg_name = re.sub(r'[^a-zA-Z0-9]', '', pkg_name) + str(f'_{pkg_no}')
                package_ddl_file_name = os.path.join(full_package_path, f"{clean_pkg_name}_DMAP_{object_type.upper()}_ddl.sql")
            else:
                clean_pkg_name = dmap_file_name
                package_ddl_file_name = os.path.join(full_package_path, f"{clean_pkg_name}_DMAP_PACKAGE_ddl.sql")
            package_mode = 'w'  # if not os.path.exists(package_ddl_file_name) or package_no==1  else 'a'
            print(f'-----This is DMap processed {object_type} -----\n',dmap_processed_object_ddl)
            with open(package_ddl_file_name, package_mode, encoding='utf-8') as package_sql_file:
                if dmap_processed_object_ddl:
                    package_sql_file.write(dmap_processed_object_ddl)
                else:
                    package_sql_file.write('\n--Modified PL/SQL code\n')
        except Exception as e:
            self.logger.error(f"Exception occurred while writing DMAP modified packages to file.",
                              extra={"data": str(e)})


    def process_types(self, run_id_, dmap_modified_pkgs, pkg_name, schema_name, is_assessment_):
        global_types_dict = self.get_types(run_id_, schema_name, is_assessment_)
        all_tables_views = self.get_all_pg_tables_views_synonym_tables_views(run_id_)
        processed_sql_for_types = self.process_proc_func_block(run_id_, schema_name, pkg_name, dmap_modified_pkgs,
                                                               global_types_dict, all_tables_views)
        return processed_sql_for_types

    def get_types(self, run_id_, schema_name, is_assessment_):
        if is_assessment_:
            assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
            pg_conn_info = {
                "user": DbConfig.assessment_db_user,
                "password": DbConfig.assessment_db_password,
                "host": assessment_db_host,
                "database": DbConfig.assessment_db_name,
                "port": assessment_db_port
            }
            post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_, pg_conn_info=pg_conn_info)
            post_obj.db_connect()
        else:
            post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_=run_id_)
            post_obj.db_connect()
        post_obj.cursor.execute(Assessment.get_global_types, {'?1': schema_name})
        rows = post_obj.cursor.fetchall()
        global_types = {
            (schema.upper(), package_name.upper(), var_name.upper()): (custom_type_def)
            for schema, package_name, var_name, custom_type_def in rows
        }
        post_obj.db_disconnect()
        return global_types

    def process_proc_func_block(self, run_id_, schema_name, pkg_name, dmap_processed_pkg_ddl, global_types_dict,
                                all_tables_views):
        try:
            """
            Extract business logic code
            Breaks the code into separate Procs and Funcs blocks
            Processes each block and checks for presence of any variable defined with global type or global type variable
            Adds the definition of the type in the blocks wherever required
            Whenever a statement contains PROC|FUNC and IS|AS keyword, this method will start analysing the tokens
            Whenever a token with BEGIN keyword comes we will stop analysing tokens because 
            """
            ebody_without_create, spec_global_code, body_globals_code, spec_code, body_globals_code_with_createstmt, object_code = self.extract_declaration_code(
                dmap_processed_pkg_ddl, run_id_)
            declaration_code = spec_code + body_globals_code_with_createstmt
            declaration_code = self.extract_rowtype_statements(declaration_code, run_id_)
            statements = sqlparse.parse(object_code)
            modified_sql = ''
            block_tokens = []
            for statement in statements:
                tokens = list(statement.flatten())
                has_procedure_function = any(
                    token.value.upper() in ["PROCEDURE", "FUNCTION"] and token.ttype == Token.Keyword for token in
                    tokens)
                has_is_as = any(
                    token.value.upper() in ["IS", "AS"] and token.ttype == Token.Keyword for token in tokens)
                if has_procedure_function and has_is_as:
                    if block_tokens != []:
                        l_types_dict = global_types_dict.copy()
                        ddl = ''.join(map(str, block_tokens))
                        ddl = self.remove_comments(ddl, run_id_)
                        pattern = r'%#.*?#%'
                        ddl = re.sub(pattern, '', ddl)
                        proc_fun_name = self.get_proc_fun_name(ddl)
                        proc_fun_name = f'{pkg_name}_{proc_fun_name}'
                        proc_fun_existing_types = self.to_get_all_existing_proc_fun_types(ddl)
                        modified_sql += self.manage_type_insertions(schema_name, pkg_name, l_types_dict, block_tokens,
                                                                    run_id_, all_tables_views, proc_fun_name,
                                                                    proc_fun_existing_types, object_type='package')
                    block_tokens = []
                    block_tokens.extend(tokens)
                else:
                    block_tokens.extend(tokens)
                # Iterate over the minimum required tokens and modify as needed

            if block_tokens != []:
                l_types_dict = global_types_dict.copy()
                ddl = ''.join(map(str, block_tokens))
                pattern = r'%#.*?#%'
                ddl = re.sub(pattern, '', ddl)
                pattern = r'%#.*?#%'
                ddl = re.sub(pattern, '', ddl)
                proc_fun_name = self.get_proc_fun_name(ddl)
                proc_fun_name = f'{pkg_name}_{proc_fun_name}'
                proc_fun_existing_types = self.to_get_all_existing_proc_fun_types(ddl)
                modified_sql += self.manage_type_insertions(schema_name, pkg_name, l_types_dict, block_tokens, run_id_,
                                                            all_tables_views, proc_fun_name, proc_fun_existing_types, object_type='package')

            return declaration_code + modified_sql

        except Exception as e:
            # Handle any exceptions
            log_data = {"run_id": run_id_, "Exception": e}
            self.logger.info("spliting each function and procedure", extra={"data": log_data})
            print(f"procandfucnsplit_to_append_typeORvar:  error occurred: {e}")

    def get_proc_fun_name(self, ddl):
        try:
            proc_fun_name = ''
            pattern = r'\b(?:PROCEDURE|FUNCTION)\s+(\w+)\s*\('
            match = re.search(pattern, ddl, flags=re.IGNORECASE | re.MULTILINE)
            if match:
                proc_fun_name = match.group(1)
            return proc_fun_name
        except Exception as e:
            self.logger.error("Exception occurred while fetching procedure or function name", extra={'data': str(e)})

    def insertion_value(self, dict, token):
        """
        Used to insert the dict value based on the token provided
        """
        dict_value = dict.get(token).strip()
        if dict_value is not None:
            return '\n' + dict_value + '\n'
        else:
            return None

    def manage_type_insertions(self, schema_name, pkg_name, l_types_dict, block_tokens, run_id, all_tables_views,
                               proc_fun_name, proc_fun_existing_types, object_type):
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
            global_types = {}
            all_record_types = []
            package_state = ''
            while i < len(block_tokens):
                token = block_tokens[i]
                if str(token.ttype) not in ['Token.Text.Whitespace', 'Token.Text.Whitespace.Newline']:
                    if not pgv_end and (is_place > 0 or dec_place > 0):
                        modified_tokens.insert(max(is_place, dec_place), '\n-- PGV moved types end\n')
                        pgv_end = True

                    if token.ttype is Keyword and token.value.upper() in ['PROCEDURE',
                                                                          'FUNCTION'] and not found_proc_fun:
                        analyse_tokens_start = True
                        modified_tokens.append(token)
                        found_proc_fun = True

                    elif token.ttype is Keyword and token.value.upper() in ['IS', 'AS'] and not found_is:
                        modified_tokens.append(token)
                        is_place = len(modified_tokens)
                        found_is = True

                    elif token.ttype is Keyword and token.value.upper() in ['DECLARE'] and not found_declare:
                        modified_tokens.append(token)
                        dec_place = len(modified_tokens)
                        found_declare = True

                    # to get the package level type for variable
                    elif analyse_tokens_start and token.ttype is Token.Name and \
                            any(token.value.upper() == var_name for schema, package, var_name in l_types_dict.keys()):
                        # Get preceding schema and package name
                        if i > 4 and block_tokens[i - 1].value == '.' and block_tokens[i - 3].value == '.':
                            schema_preceding = str(block_tokens[i - 4])
                            package_preceding = str(block_tokens[i - 2])
                        elif i > 2 and block_tokens[i - 1].value == '.' and block_tokens[i - 3].value != '.':
                            schema_preceding = schema_name
                            package_preceding = str(block_tokens[i - 2])
                        else:
                            schema_preceding = schema_name
                            package_preceding = pkg_name
                        package_state = f'current package {pkg_name}' if package_preceding == pkg_name else f'other package {package_preceding}'
                        if any(
                                schema_preceding.upper() == schema and package_preceding.upper() == pkg and token.value.upper() == var_name
                                for schema, pkg, var_name in l_types_dict.keys()):
                            key = (schema_preceding.upper(), package_preceding.upper(), token.value.upper())
                            dict_value = self.insertion_value(l_types_dict, key)
                            if dict_value.strip().lower() not in proc_fun_existing_types:
                                if '%rowtype' in dict_value.lower() or 'is record' in dict_value.lower():
                                    dict_value = self.to_add_pkg_name_for_rowtype_value(package_preceding, dict_value)
                                if is_place > 0 or dec_place > 0:
                                    max_len = max(is_place, dec_place)
                                    comment_line = f'\n--Dmap moved type {package_state};\n'
                                    modified_tokens.insert(max_len, dict_value)
                                    modified_tokens.insert(max_len, comment_line)
                                    l_types_dict.pop(key, None)
                                    if 'type' in dict_value.lower() and ('is record' in dict_value.lower() or not any(
                                            excluded in dict_value.lower() for excluded in
                                            ['%type', '% type', '%rowtype'])):
                                        modified_tokens, all_record_types = self.to_get_collection_type_variable(
                                            schema_preceding, package_preceding, l_types_dict, modified_tokens, max_len,
                                            dict_value, all_record_types, all_tables_views, package_state,
                                            proc_fun_name,
                                            object_type, proc_fun_existing_types)

                                    elif '%rowtype' in dict_value.lower():
                                        all_record_types = self.to_list_all_record_types(schema_preceding,
                                                                                         package_preceding, dict_value,
                                                                                         all_record_types,
                                                                                         all_tables_views,
                                                                                         proc_fun_name, object_type)
                                        modified_tokens = self.to_get_cursor_type_def(schema_preceding,
                                                                                      package_preceding,
                                                                                      l_types_dict, modified_tokens,
                                                                                      max_len, dict_value,
                                                                                      package_state,
                                                                                      proc_fun_existing_types)
                                    else:
                                        # to get parent level type
                                        modified_tokens, all_record_types = self.insert_global_type_to_local_proc(
                                            schema_preceding, package_preceding, l_types_dict, modified_tokens, max_len,
                                            dict_value, all_record_types, all_tables_views, package_state,
                                            proc_fun_name,
                                            object_type, proc_fun_existing_types)
                                else:
                                    global_types[dict_value] = [schema_preceding, package_preceding,
                                                                modified_tokens, key]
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
                for type_value, key_values in global_types.items():
                    comment_line = f'\n--Dmap moved type {package_state};\n'
                    if key_values[3] in l_types_dict:
                        modified_tokens.insert(max_len, type_value)
                        modified_tokens.insert(max_len, comment_line)
                        l_types_dict.pop(key_values[3], None)
                    if 'type' in type_value.lower() and ('is record' in type_value.lower() or not any(
                            excluded in type_value.lower() for excluded in ['%type', '% type', '%rowtype'])):
                        modified_tokens, all_record_types = self.to_get_collection_type_variable(key_values[0],
                                                                                                 key_values[1],
                                                                                                 l_types_dict,
                                                                                                 key_values[2],
                                                                                                 max_len,
                                                                                                 type_value,
                                                                                                 all_record_types,
                                                                                                 all_tables_views,
                                                                                                 package_state,
                                                                                                 proc_fun_name,
                                                                                                 object_type,
                                                                                                 proc_fun_existing_types)

                    elif '%rowtype' in type_value.lower():
                        all_record_types = self.to_list_all_record_types(key_values[0],
                                                                         key_values[1], type_value,
                                                                         all_record_types, all_tables_views,
                                                                         proc_fun_name, object_type)
                        modified_tokens = self.to_get_cursor_type_def(key_values[0], key_values[1], l_types_dict,
                                                                      key_values[2], max_len, type_value, package_state, proc_fun_existing_types)
                    else:
                        # to get parent level type
                        modified_tokens, all_record_types = self.insert_global_type_to_local_proc(key_values[0],
                                                                                                  key_values[1],
                                                                                                  l_types_dict,
                                                                                                  key_values[2],
                                                                                                  max_len,
                                                                                                  type_value,
                                                                                                  all_record_types,
                                                                                                  all_tables_views,
                                                                                                  package_state,
                                                                                                  proc_fun_name,
                                                                                                  object_type, proc_fun_existing_types)

                modified_tokens.insert(max_len, '\n-- PGV moved types start\n')
                pgv_start = True
            modified_tokens = [token for token in modified_tokens if token is not None]
            modified_sql = modified_sql + ''.join(map(str, modified_tokens))
            # to update all record types to csv file
            self.mapping_record_types_to_csv_file(run_id, all_record_types)
            return modified_sql
        except Exception as e:
            self.logger.error("Exception occurred while updating global type into the proc or fun",
                              extra={"data": str(e)})

    def insert_global_type_to_local_proc(self, schema_preceding, package_preceding, l_types_dict, modified_tokens,
                                         max_len, dict_value, all_record_types, all_tables_views, package_state,
                                         proc_fun_name, object_type, proc_fun_existing_types):
        """
        recursively checks the parent level type value in global package type dict
        insert the global package type value into the procedure or function ddl
        """
        try:
            package_name = ''
            tokens = dict_value.split()
            for value in tokens:
                value = value.strip().strip(';')
                parts = value.split('.')
                if len(parts) == 3:
                    schema_preceding = parts[0]
                    package_preceding = parts[1]
                    var = parts[2]
                elif len(parts) == 2:
                    package_preceding = parts[0]
                    var = parts[1]
                else:
                    var = value

                if package_state != '' and 'current package' in package_state:
                    values = package_state.split('current package')
                    package_name = values[1].strip()
                package_state = f'current package {package_name}' if package_preceding == package_name else f'other package {package_preceding}'

                if any(
                        schema_preceding.upper() == schema and package_preceding.upper() == pkg and var.upper() == var_name
                        for schema, pkg, var_name in l_types_dict.keys()):
                    key = (schema_preceding.upper(), package_preceding.upper(), var.upper())
                    dict_value = self.insertion_value(l_types_dict, key)
                    if dict_value.strip().lower() not in proc_fun_existing_types:
                        if '%rowtype' in dict_value.lower() or 'is record' in dict_value.lower():
                            dict_value = self.to_add_pkg_name_for_rowtype_value(package_preceding, dict_value)
                        comment_line = f'\n--Dmap moved type {package_state};\n'
                        modified_tokens.insert(max_len, dict_value)
                        modified_tokens.insert(max_len, comment_line)
                        l_types_dict.pop(key, None)

                        if 'type' in dict_value.lower() and not any(
                                excluded in dict_value.lower() for excluded in ['%type', '% type', '%rowtype']):
                            modified_tokens, all_record_types = self.to_get_collection_type_variable(schema_preceding,
                                                                                                     package_preceding,
                                                                                                     l_types_dict,
                                                                                                     modified_tokens,
                                                                                                     max_len,
                                                                                                     dict_value,
                                                                                                     all_record_types,
                                                                                                     all_tables_views,
                                                                                                     package_state,
                                                                                                     proc_fun_name,
                                                                                                     object_type, proc_fun_existing_types)
                        else:
                            all_record_types = self.to_list_all_record_types(schema_preceding,
                                                                             package_preceding, dict_value,
                                                                             all_record_types, all_tables_views,
                                                                             proc_fun_name, object_type)
                            modified_tokens, all_record_types = self.insert_global_type_to_local_proc(schema_preceding,
                                                                                                      package_preceding,
                                                                                                      l_types_dict,
                                                                                                      modified_tokens,
                                                                                                      max_len,
                                                                                                      dict_value,
                                                                                                      all_record_types,
                                                                                                      all_tables_views,
                                                                                                      package_state,
                                                                                                      proc_fun_name,
                                                                                                      object_type, proc_fun_existing_types)

            return modified_tokens, all_record_types
        except Exception as e:
            self.logger.error("Exception occurred while checking the parent level type", extra={"data": str(e)})

    def to_add_pkg_name_for_rowtype_value(self, package_name, dict_value):
        try:
            row_type_pattern = r'(\w+)\s+(\w+(\.\w+)?)%rowtype\s*;'
            record_type_pattern = r'TYPE\s+(\w+)\s+IS\s+RECORD\s*\((.*?)\);'
            row_type_match = re.search(row_type_pattern, dict_value, flags=re.IGNORECASE)
            record_type_match = re.search(record_type_pattern, dict_value, flags=re.IGNORECASE | re.DOTALL)
            updated_name, var_name = '', ''
            if row_type_match:
                var_name = row_type_match.group(1)
                updated_name = f'{package_name}.{var_name}'
            elif record_type_match:
                var_name = record_type_match.group(1)
                updated_name = f'{package_name}.{var_name}'
            if updated_name != '' and var_name != '':
                dict_value = re.sub(re.escape(var_name), updated_name, dict_value)
            return dict_value
        except Exception as e:
            self.logger.error("Exception occurred while adding package name to rowtype value", extra={'data': str(e)})
        return dict_value

    def to_get_collection_type_variable(self, schema_preceding, package_preceding, l_types_dict, modified_tokens,
                                        max_len, dict_value, all_record_types, all_tables_views, package_state,
                                        proc_fun_name, object_type, proc_fun_existing_types):
        """
        checks the type of another global package type value
        insert the global package type value into the procedure or function ddl
        """
        try:
            parts = dict_value.lower().split('of')
            if len(parts) > 1:
                value = parts[1]
                if 'INDEX BY' in value.upper():
                    var = value.upper().split('INDEX BY')[0]
                else:
                    var = value
                var = var.strip().strip(';')
                if any(
                        schema_preceding.upper() == schema and package_preceding.upper() == pkg and var.upper() == var_name
                        for schema, pkg, var_name in l_types_dict.keys()):
                    key = (schema_preceding.upper(), package_preceding.upper(), var.upper())
                    dict_value = self.insertion_value(l_types_dict, key)
                    if dict_value.strip().lower() not in proc_fun_existing_types:
                        if 'is record' in dict_value.lower():
                            all_record_types = self.to_list_all_record_types(schema_preceding, package_preceding,
                                                                             dict_value,
                                                                             all_record_types, all_tables_views,
                                                                             proc_fun_name, object_type)
                        comment_line = f'\n--Dmap moved type {package_state};\n'
                        modified_tokens.insert(max_len, dict_value)
                        modified_tokens.insert(max_len, comment_line)
                        l_types_dict.pop(key, None)
            elif 'is record' in dict_value.lower():
                all_record_types = self.to_list_all_record_types(schema_preceding, package_preceding,
                                                                 dict_value,
                                                                 all_record_types, all_tables_views,
                                                                 proc_fun_name, object_type)
            return modified_tokens, all_record_types
        except Exception as e:
            self.logger.error("Exception occurred while checking type of another type", extra={"data", str(e)})

    def to_get_cursor_type_def(self, schema_preceding, package_preceding, l_types_dict, modified_tokens, max_len,
                               dict_value, package_state, proc_fun_existing_types):
        """
        insert the global level cursor type value into the procedure or function ddl
        """
        try:
            pattern = r'\b(\w+)%rowtype\b'
            var_name = ''
            match = re.search(pattern, dict_value, flags=re.IGNORECASE)
            if match:
                var_name = match.group(1)
            if var_name != '' and any(
                    schema_preceding.upper() == schema and package_preceding.upper() == pkg and var_name.upper() == var
                    for schema, pkg, var in l_types_dict.keys()):
                key = (schema_preceding.upper(), package_preceding.upper(), var_name.upper())
                dict_value = self.insertion_value(l_types_dict, key)
                if dict_value.strip().lower() not in proc_fun_existing_types:
                    comment_line = f'\n--Dmap moved type {package_state};\n'
                    modified_tokens.insert(max_len, dict_value)
                    modified_tokens.insert(max_len, comment_line)
                    l_types_dict.pop(key, None)
            return modified_tokens

        except Exception as e:
            self.logger.error("Exception occurred while moving cursor type", extra={'data': str(e)})

    def mapping_record_types_to_csv_file(self, run_id_, all_record_types):
        """
        insert the updated variable names into cav file
        """
        try:
            self.logger.info("Updating all record types to csv file started", extra={'data': str(run_id_)})
            record_file_name = os.path.join(Config.ConfigCls().get_token('CollectionTypes', 'recordtype.file'))
            file_name = self.target_file_path(run_id_, record_file_name)
            dir_path = os.path.dirname(file_name)
            os.makedirs(dir_path, exist_ok=True)
            file_exists = os.path.exists(file_name)
            # to avoid duplicates
            existing_records = set()
            if file_exists:
                with open(file_name, mode='r', newline='') as f:
                    reader = csv.reader(f)
                    next(reader)
                    for row in reader:
                        existing_records.add(tuple(row))

            with open(file_name, mode='a' if file_exists else 'w', newline='') as file:
                writer = csv.writer(file)
                if not file_exists:
                    columns = ['schema_name', 'package_name', 'recordtype_name', 'updated_recordtype_name',
                               'procedure_name', 'object_type']
                    writer.writerow(columns)
                for value in all_record_types:
                    if tuple(value) not in existing_records:
                        writer.writerow(value)
                        existing_records.add(tuple(value))
            self.logger.info("Updating all record types to csv file completed", extra={'data': str(run_id_)})
        except Exception as e:
            self.logger.error("Exception occurred while updating record types to csv file", extra={'data': str(e)})

    def target_file_path(self, run_id_, file_name):
        """
            Generates the target path for a DDL file based on the run ID and file name.
            Args:
                run_id_ (str), file_name (str).
            Returns:
                str: The full path for the DDL file.
        """
        dump_dir_name = str(Config.ConfigCls().get_token('ORA2PG', 'package.dump.dir.format')) + str(run_id_)
        full_dir_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'), dump_dir_name)
        ddl_file_name = os.path.join(full_dir_path, file_name)
        return ddl_file_name

    def to_list_all_record_types(self, schema_name, package_name, dict_value, all_record_types, all_tables_views,
                                 proc_fun_name, object_type):
        """
        checking is record type and %rowtype patterns
        """
        try:
            record_type_pattern = r'TYPE\s+(?:\w+\.)?(\w+)\s+IS\s+RECORD\s*\((.*?)\);'

            row_type_pattern = r'(?:\w+\.)?(\w+)\s+(\w+(\.\w+)?)%rowtype\s*;'

            record_match = re.search(record_type_pattern, dict_value, flags=re.IGNORECASE | re.DOTALL)
            rowtype_match = re.search(row_type_pattern, dict_value, flags=re.IGNORECASE)

            if rowtype_match:
                var_name = rowtype_match.group(1)
                table_name = rowtype_match.group(2)
                updated_var_name = f'{package_name}_{var_name}'
                if table_name in all_tables_views:
                    all_record_types.append(
                        [schema_name, package_name, var_name, updated_var_name, proc_fun_name, object_type])

            elif record_match:
                var_name = record_match.group(1)
                updated_var_name = f'{package_name}_{var_name}'
                all_record_types.append(
                    [schema_name, package_name, var_name, updated_var_name, proc_fun_name, object_type])

            return all_record_types
        except Exception as e:
            self.logger.error("Exception occurred while checking is record and %rowtype patterns",
                              extra={'data': str(e)})

    def get_all_pg_tables_views_synonym_tables_views(self, run_id_):
        """
        Fetch all postgresql tables and views and oracle synonym tables and views
        """
        try:
            self.logger.info("Fetching all tables and views and synonym tables and views", extra={'data': str(run_id_)})
            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            orc_db_ = DbUtils().get_source_db_details(run_id_=run_id_)
            db_oracle = OracleDatabase.OracleDatabaseCls()
            db_oracle.db_connect(user_=orc_db_.user, pass_=orc_db_.password, host_=orc_db_.host, port_=orc_db_.port,
                                 sid_=orc_db_.sid, is_sid=orc_db_.is_sid,db_type=orc_db_.db_type,dsn=orc_db_.dsn)

            all_tables_views = []
            # get all synonyms tables and views
            params = {'1': orc_db_.user.upper()}
            db_oracle.cursor.execute(Assessment.get_all_synonym_table_view, params)
            result = db_oracle.cursor.fetchall()
            for value in result:
                all_tables_views.append(value[0])
            # get all pg tables and views
            pg_params = {'?1': run_id_}
            db_obj.cursor.execute(Assessment.get_all_pg_table_view, pg_params)
            pg_result = db_obj.cursor.fetchall()
            for value in pg_result:
                all_tables_views.append(value[0])

            return all_tables_views
        except Exception as e:
            self.logger.error("Exception occurred while fetching all tables and views and synonym tables and views",
                              extra={'data': str(e)})

    def to_get_all_existing_proc_fun_types(self, ddl):
        types_list = []
        try:
            self.logger.info('Capturing all types in a proc or fun block to a list', extra={'data': ''})
            pattern = r'(?:IS|AS)\s+(.*)\bBEGIN\b'
            match = re.search(pattern, ddl, flags=re.IGNORECASE | re.DOTALL)
            if match:
                ddl_content = match.group(1).strip()
                lines = ddl_content.splitlines()
                types_list = [line.strip().lower() for line in lines if line.strip()]
            return types_list
        except Exception as e:
            self.logger.error("Exception occurred while capturing all types in proc or fun", extra={'data': str(e)})
            return types_list

    def process_ora2pg(self, run_id_, schema, object_type='package', pgv_main_method = True):
        log_data = {"run_id": run_id_, "object_type": object_type}
        self.logger.info("processing ora2pg output files in PGV for", extra={"data": log_data})
        try:
            conf_file = Config.ConfigCls().get_token('ORA2PG', 'conf.file')

            # Generating bat file
            ora2pg_run_file_package = Config.ConfigCls().get_token('ORA2PG', 'dump.file') + f'{object_type.upper()}' + run_id_
            ora2pg_run_file_package = ora2pg_run_file_package + Config.ConfigCls().get_token('ORA2PG', 'extension')

            # Generating ora2pg outputs for each package
            packageddlpath = os.path.join(
                Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'),
                str(Config.ConfigCls().get_token('ORA2PG', f'{object_type.lower()}.dump.dir.format')) + str(run_id_)
            )
            for input_file in os.listdir(packageddlpath):
                try:
                    if input_file.endswith(f'_DMAP_{object_type.upper()}_ddl.sql'):
                        input_pkg_file = os.path.join(packageddlpath, input_file)
                        output_pkg_file = os.path.join(packageddlpath, 'Output_' + str(input_file))
                        cmd_package = "ora2pg -c " + conf_file + " -i " + input_pkg_file + " -o " + output_pkg_file + " -t " + object_type.upper() + " -n " + schema
                        Utility.UtilCls().write_to_file(ora2pg_run_file_package, cmd_package)

                        if Config.ConfigCls().get_token('ORA2PG', 'run') == '':
                            status_package = subprocess.Popen(
                                ['cmd', '/c',
                                 Config.ConfigCls().get_token('ORA2PG', 'run') + " " + ora2pg_run_file_package],
                                env=os.environ,
                                cwd=Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path')
                            )
                        else:
                            status_package = subprocess.Popen(
                                [Config.ConfigCls().get_token('ORA2PG', 'run'), ora2pg_run_file_package],
                                env=os.environ,
                                cwd=Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path')
                            )

                        while status_package.poll() is None:
                            time.sleep(1)
                except Exception as e:
                    self.logger.error(
                        f"Exception occurred while creating Ora2PG output file for {object_type} {packageddlpath}",
                        extra={"data": str(e)})

            # Generating the final single output file that DMAP requires for further processing
            if pgv_main_method:
                try:
                    final_package_file = os.path.join(packageddlpath, f'{object_type.upper()}_output_part_report.sql')
                    mode = 'w'
                    with open(final_package_file, mode) as output_file:
                        for input_file in os.listdir(packageddlpath):
                            try:
                                if input_file.endswith(f'_DMAP_{object_type.upper()}_ddl.sql') and input_file.startswith('Output_'):
                                    input_pkg_file = os.path.join(packageddlpath, input_file)
                                    with open(input_pkg_file, 'r') as ip_file:
                                        modified_sql = ip_file.read()
                                        output_file.write(modified_sql)
                            except Exception as e:
                                self.logger.error(
                                    f"Error in appending {packageddlpath} to final output Packet_output_report file ",
                                    extra={"data": str(e)})

                except Exception as e:
                    self.logger.error(f"Exception occurred while creating final Ora2PG package file ",
                                      extra={"data": str(e)})

        except Exception as e:
            self.logger.error(f"Exception occurred in process_ora2pg method", extra={"data": str(e)})

    def process_schema_conversion(self, run_id_, orc_db_, re_run_flag):
        log_data = {"run_id": run_id_, "re_run_flag": re_run_flag}
        self.logger.info("schema conversion process for packages started", extra={"data": log_data})
        if re_run_flag is True:
            try:
                db_obj = Postgres.PostgresCls()
                db_obj.db_connect()
                db_obj.cursor.execute(Assessment.get_schema_name, {'?1': run_id_})
                list_data = db_obj.cursor.fetchall()
                schema_name = list_data[0][0]
                db_obj.cursor.execute(Assessment.get_package_body_objects_list, {'?1': run_id_})
                pk_records = db_obj.cursor.fetchall()
                # Check if package folder exists
                dump_package_dir = str(Config.ConfigCls().get_token('ORA2PG', 'package.dump.dir.format')) + str(
                    run_id_)
                full_package_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'),
                                                 dump_package_dir)
                if os.path.exists(full_package_path):
                    shutil.rmtree(full_package_path)
                # Create new package folder
                os.makedirs(full_package_path)
                # Check if no package records exist in DB
                if pk_records is None or len(pk_records) == 0:
                    oracle_ddl_file_name = os.path.join(full_package_path, 'PACKAGE_output_part_report.sql')
                    mode = 'w'
                    with open(oracle_ddl_file_name, mode) as sql_file:
                        sql_file.write('\n--Empty_DDLS\n')

                package_no = 0
                modified_pkg_plsql = ''
                for row in pk_records:
                    if row != (None,):
                        package_no += 1
                        package_body_name = row[0]
                        db_oracle = OracleDatabase.OracleDatabaseCls()
                        db_oracle.db_connect(user_=orc_db_.user, pass_=orc_db_.password, host_=orc_db_.host,
                                             port_=orc_db_.port,
                                             sid_=orc_db_.sid, is_sid=orc_db_.is_sid,
                                             db_type=orc_db_.db_type,dsn=orc_db_.dsn)

                        db_oracle.cursor.execute(Assessment.set_session)
                        db_oracle.commit_changes()
                        params = {
                            'schema_name': str(schema_name),
                            'package_body_name': str(package_body_name)
                        }

                        db_oracle.cursor.execute(Assessment.get_package_body_ddl, params)
                        records = db_oracle.cursor.fetchall()
                        plsqlcode = records[0][1]
                        plsqlcode = str(plsqlcode)

                        modified_plsql = str(
                            GlobalVarHandleCls().process(run_id_, schema_name, package_body_name, plsqlcode, package_no,
                                                         orc_db_, is_assessment_=False))
                        modified_pkg_plsql += f'\n--DMAP Converted Package - {package_body_name} Start \n' + modified_plsql + '\n--DMAP Converted Package End\n'
                        if package_no == len(pk_records):
                            GlobalVarHandleCls().process_cross_ref_vars(run_id_)
                            # Change pattern of vars get and set to Dmap modified get and set
                            GlobalVarHandleCls().process_var_gets_sets(modified_pkg_plsql, schema_name, run_id_, False)
                            GlobalVarHandleCls().generate_sql_insert_file(schema_name, run_id_)
                            # Invoke ora2pg for the package files created in previous step
                            GlobalVarHandleCls().process_ora2pg(run_id_, schema_name)
                        db_oracle.commit_changes()
                        db_oracle.db_disconnect()

            except Exception as e:
                self.logger.error("Exception occurred while Getting source DDL for Package Body.",
                                  extra={"data": str(e)})
                return {"status": 'failed', 'message': str(e)}
        else:
            try:
                is_assessment_ = False
                # Construct the package dump directory and full path to the SQL file directory
                dump_package_dir = str(Config.ConfigCls().get_token('ORA2PG', 'package.dump.dir.format')) + str(run_id_)
                full_package_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'),
                                                 dump_package_dir)

                # Iterate over the files in the package path
                for file_name in os.listdir(full_package_path):
                    if 'Global_INSERT_statements' in file_name and file_name.endswith('.sql'):
                        sql_file_name = os.path.join(full_package_path, file_name)

                        try:
                            # Open the SQL file in read mode
                            with open(sql_file_name, 'r') as sql_file:
                                sql_commands = sql_file.read()

                            if sql_commands:
                                # Determine the connection parameters based on `is_assessment_` flag
                                if is_assessment_:
                                    assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
                                    pg_conn_info = {
                                        "user": DbConfig.assessment_db_user,
                                        "password": DbConfig.assessment_db_password,
                                        "host": assessment_db_host,
                                        "database": DbConfig.assessment_db_name,
                                        "port": assessment_db_port
                                    }
                                    post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_, pg_conn_info=pg_conn_info)
                                    post_obj.db_connect()
                                else:
                                    post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_=run_id_)
                                    post_obj.db_connect()
                                try:
                                    # Execute the entire SQL script
                                    post_obj.cursor.execute(sql_commands)
                                    post_obj.commit_changes()
                                    self.logger.info(f"Successfully executed SQL file: {file_name}", extra={"data": ''})
                                except Exception as e:
                                    self.logger.error(f"Error executing SQL file {file_name}: {str(e)}", extra={"data": str(e)})
                                finally:
                                    post_obj.db_disconnect()

                        except FileNotFoundError as e:
                            self.logger.error(f"SQL file not found: {e}", extra={"data": str(e)})
                        except Exception as e:
                            self.logger.error(f"Error reading SQL file {file_name}: {e}", extra={"data": str(e)})

            except Exception as e:
                self.logger.error("Exception occurred while executing queries from SQL.", extra={"data": str(e)})

    def managing_addls_gvc(self, schema_name, package_name, run_id_, spec_stmt, serially_reusable, is_assessment_):
        if is_assessment_:
            assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
            pg_conn_info = {
                "user": DbConfig.assessment_db_user,
                "password": DbConfig.assessment_db_password,
                "host": assessment_db_host,
                "database": DbConfig.assessment_db_name,
                "port": assessment_db_port
            }
            post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_, pg_conn_info=pg_conn_info)
            post_obj.db_connect()
        else:
            post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_=run_id_)
            post_obj.db_connect()
        try:
            spec_stmt_str = str(spec_stmt)
            cleaned_spec_stmt = spec_stmt_str.replace(" ", "").replace("\n", "")
            cleaned_spec_stmt = cleaned_spec_stmt.strip().lower()
            if cleaned_spec_stmt.startswith(("type", "cursor", "subtype")):
                extracted_types = []
                extracted_type_names = []
                token_number = 0
                tokens = list(spec_stmt.flatten())
                for token in tokens:
                    if str(token.ttype) not in ['Token.Text.Whitespace', 'Token.Text.Whitespace.Newline']:
                        token_number += 1
                        if token.ttype is Token.Keyword and token.value.upper() in ['TYPE', 'CURSOR',
                                                                                    'SUBTYPE'] and token_number == 1:
                            extracted_types.append(str(spec_stmt))
                            extracted_types = ''.join(extracted_types)
                            custom_type = token.value.upper()
                        if str(spec_stmt) in extracted_types and token_number == 2 and token.ttype is Token.Name:
                            extracted_type_names.append(token.value)
                            for var_name in extracted_type_names:
                                params = {'?1': schema_name, '?2': package_name, '?3': var_name,
                                          '?4': serially_reusable, '?5': custom_type, '?6': extracted_types}
                                try:
                                    post_obj.cursor.execute(Assessment.insert_gvc_addl_tc, params)
                                except Exception as e:
                                    print(
                                        f"managing_addls_gvc:t_dmap_pkg_var_addls:Error occurred while inserting into the table: {e}")
            else:

                pattern = re.compile(
                    r"\s*\b(?P<name>[\w$#.\"]+)\s+"  # Variable name
                    r"(?P<constant>CONSTANT\s+)?"  # Optional CONSTANT keyword
                    r"(?P<datatype>[a-zA-Z0-9_#.]+(?:\(\d+(?:\s+BYTE|\s+CHAR)?(?:[.,]\d+)?\))?(?:\s*%TYPE)?)\s*"
                    # r"(?P<datatype>[a-zA-Z0-9_#.]+(\s*\(\s*\d+\))?(\s*%TYPE)?)\s*"  # Data type, with optional precision or %TYPE
                    r"(DEFAULT\s+(?P<default>.*?))?"  # Optional DEFAULT value
                    r"(?::=)?\s*(?P<value>[^;]*)?;",  # Optional assignment with :=
                    re.IGNORECASE
                )
                for match in pattern.finditer(str(spec_stmt_str)):
                    try:
                        name = match.group('name').upper()
                        datatype = match.group('datatype').upper()
                        value = match.group('value').strip("'").upper()
                        params = {'?1': schema_name, '?2': package_name, '?3': name, '?4': datatype, '?5': value,
                                  '?6': serially_reusable, '?7': spec_stmt_str}
                        post_obj.cursor.execute(Assessment.insert_gvc_addls, params)
                    except Exception as e:
                        print(
                            f"managing_addls_gvc:t_dmap_pkg_var_addls:Error occurred while inserting into the table: {e}")

            post_obj.commit_changes()
            post_obj.db_disconnect()
        except Exception as e:
            self.logger.error("managing_addls_gvc:Exception occurred while executing managing_addls_gvc.",
                              extra={"data": str(e)})

    def replace_delimiters(self, ddl):
        # Match $...$ delimiters and replace with $##...##$
        pattern = r'\$(\w*)\$'

        def replacement(match):
            tag = match.group(1)  # Capture tag, if any
            return f'$#DMAP#{tag}#DMAP#$'

        return re.sub(pattern, replacement, ddl)

    def revert_delimiters(self, ddl):
        # Match $##...##$ delimiters and revert back to $...$
        pattern = r'\$#DMAP#(\w*)#DMAP#\$'

        def replacement(match):
            tag = match.group(1)  # Capture tag, if any
            return f'${tag}$'

        return re.sub(pattern, replacement, ddl)

    def process_var_gets_sets_for_other_objs(self, run_id_, is_assessment_=True):
        """
        Processes variable gets and sets in the PL/SQL code in objects other than Packages like Procs,Funcs and triggers
        Returns:
            str: Modified PL/SQL code after processing variable gets and sets.
        """
        # get schema name
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()
        db_obj.cursor.execute(Assessment.get_schema_name, {'?1': run_id_})
        list_data = db_obj.cursor.fetchall()
        schema_name = list_data[0][0]

        log_data = {"run_id": run_id_, "schema_name": schema_name}
        self.logger.info("processing var gets and sets for other object types", extra={"data": log_data})
        # Fetch Global Vars from DB
        global_vars, data_type_map = self.extract_global_vars(schema_name, run_id_, is_assessment_=True)
        global_vars = global_vars or []
        data_type_map = data_type_map or {}
        global_dict = {
            (schema_name, package_name, var_name): (var_type, otb)
            for schema_name, package_name, var_name, var_type, otb in global_vars
        }
        other_objs = ['PROCEDURE', 'FUNCTION', 'TRIGGER']
        dump_dir_name = str(Config.ConfigCls().get_token('ORA2PG', 'dump.dir.format')) + str(run_id_)
        full_dir_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'), dump_dir_name)
        for object in other_objs:
            try:
                object_file_name = os.path.join(full_dir_path, f"{object}_output_part_report.sql")
                mode = 'r'
                with open(object_file_name, mode, encoding='utf-8') as obj_sql_file:
                    print(f'{object} - Process Var Get set Begins')
                    raw_object_ddl = obj_sql_file.read()
                # Change $tag$ patterns to $##tag##$
                object_ddl = self.replace_delimiters(raw_object_ddl)
                statements = sqlparse.parse(object_ddl)
                invoke_subprocess = False
                modified_object_code = ''
                object_type = ''
                boundary_marker = "BEGIN"
                boundary_end = False
                for statement in statements:
                    # print(statement)
                    temp_vars_str = []
                    invoke_subprocess = False
                    variables_found = []
                    tokens = list(statement.flatten())
                    i = 0
                    while i < len(tokens):
                        token = tokens[i]
                        if str(token.ttype) in ['Token.Keyword', 'Token.Keyword.DDL', 'Token.Comment.Single',
                                                'Token.Name']:
                            if token.ttype in ['Token.Keyword',
                                               'Token.Keyword.DDL'] and 'CREATE' in token.value.upper():
                                object_type = object
                                boundary_end = False
                            elif token.ttype is Token.Keyword and boundary_marker.strip() in token.value:
                                boundary_end = True
                            elif token.ttype is Token.Name and any(
                                    token.value.upper() == var_name for schema, package, var_name in
                                    global_dict.keys()) and boundary_end:
                                if i > 4 and tokens[i - 1].value == '.' and tokens[i - 3].value == '.':
                                    schema_preceding = str(tokens[i - 4])
                                    package_preceding = str(tokens[i - 2])
                                elif i > 2 and tokens[i - 1].value == '.' and tokens[i - 3].value != '.':
                                    schema_preceding = schema_name
                                    package_preceding = str(tokens[i - 2])
                                else:
                                    schema_preceding = 'blank_dmap_schema'
                                    package_preceding = 'blank_dmap_pkg'
                                if any(
                                        schema_preceding.upper() == schema and package_preceding.upper() == pkg and token.value.upper() == var_name
                                        for schema, pkg, var_name in global_dict.keys()):
                                    invoke_subprocess = True
                                    if token.value not in variables_found:
                                        variables_found.append(token.value)
                        i += 1
                    if invoke_subprocess:
                        try:
                            modified_sql, stmt_temp_vars = self.subprocess_get_set(schema_name, package_preceding,
                                                                                   statement, variables_found,
                                                                                   global_dict,
                                                                                   object_type, data_type_map, run_id_,
                                                                                   temp_vars_str, object)
                        except Exception as e:
                            modified_sql = str(statement)
                    else:
                        modified_sql = str(statement)

                    modified_object_code += modified_sql
                final_object_code = self.revert_delimiters(modified_object_code)
                # Write modfied object back to same file
                self.write_object_to_file(run_id_, final_object_code, object)

            except Exception as error:
                log_data["error"] = str(error)
                self.logger.error(
                    "Exception occurred while Processing variable gets and sets in the PL/SQL code for other object types like Procs,Funcs and triggers",
                    extra={"data": log_data})
                print(
                    f"Exception occurred while Processes variable gets and sets in the PL/SQL code for other object types like Procs,Funcs and triggers",
                    error)
                self.write_object_to_file(run_id_, raw_object_ddl, object)

    def write_object_to_file(self, run_id_, dmap_processed_object_ddl, object_type):
        dump_dir_name = str(Config.ConfigCls().get_token('ORA2PG', 'dump.dir.format')) + str(run_id_)
        full_dir_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'), dump_dir_name)
        try:
            object_ddl_file_name = os.path.join(full_dir_path, f"{object_type}_output_part_report.sql")
            mode = 'w'
            with open(object_ddl_file_name, mode, encoding='utf-8') as object_sql_file:
                if dmap_processed_object_ddl:
                    object_sql_file.write(dmap_processed_object_ddl)
                else:
                    object_sql_file.write('\n--Modified PL/SQL code\n')
        except Exception as e:
            self.logger.error(f"Exception occurred while writing DMAP modified objects to file.",
                              extra={"data": str(e)})

    def extract_rowtype_statements(self, body_globals_code_with_createstmt, run_id):
        try:
            lines = body_globals_code_with_createstmt.split('\n')
            pattern = re.compile(r'(\w+)\s+(\w+(\.\w+)?)%rowtype\s*;', re.IGNORECASE)
            pattern_1 = re.compile(r'cursor\s+(\w+)', re.IGNORECASE)
            modified_lines = []
            for line in lines:
                match = pattern.search(line)
                match_cursor = pattern_1.search(line)
                if match:
                    variable_name = match.group(1)
                    replacement = f"{variable_name}_dmap_rowtype"
                    line = line.replace(match.group(1), replacement)
                elif match_cursor:
                    variable_name = match_cursor.group(1)
                    replacement = f"{variable_name}_dmap_rowtype"
                    line = line.replace(match_cursor.group(1), replacement)
                modified_lines.append(line)
            modified_sql_code = '\n'.join(modified_lines)
            return modified_sql_code
        except Exception as e:
            return body_globals_code_with_createstmt
        # finally:
        #     db_obj.db_disconnect()

    def to_handle_row_type(self, run_id, modified_tokens, max_len, dict_value):
        db_obj = Postgres.PostgresCls()
        db_obj.db_connect()

        try:
            pattern = r'\b(\w+)%rowtype\b'
            rep_value = ''
            match = re.search(pattern, dict_value, flags=re.IGNORECASE)
            if match:
                tab_name = match.group(1)
                db_obj.cursor.execute(Assessment.get_table_details, {'?1': run_id, '?2': tab_name.upper()})
                get_data = db_obj.cursor.fetchone()[0]
                if get_data != 0:
                    rep_value = re.sub(f'{match.group(0)}', f'{tab_name}[0]', dict_value, flags=re.IGNORECASE)
                    # modified_tokens.insert(max_len, rep_value)
                    if 0 <= max_len + 1 < len(modified_tokens):
                        modified_tokens[max_len + 1] = rep_value
            return modified_tokens

        except Exception as e:
            print(str(e))
        finally:
            db_obj.db_disconnect()

    def process_schema_conversion_other_object_types(self, run_id, orc_db_, re_run_flag):
        log_data = {'run_id': run_id, 're_run_flag': re_run_flag}
        self.logger.info("Schema conversion process started for other objects types", extra={'data': log_data})
        try:
            self.process_schema_conversion_for_procedure(run_id, orc_db_, re_run_flag)
            self.process_schema_conversion_for_function(run_id, orc_db_, re_run_flag)
        except Exception as e:
            self.logger.error("Exception occurred while getting source ddl for other object types",
                              extra={'data': str(e)})
            return {'status': 'failed', 'message': str(e)}

    def process_schema_conversion_for_procedure(self, run_id, orc_db_, re_run_flag):
        log_data = {'run_id': run_id, 're_run_flag': re_run_flag}
        self.logger.info("Schema conversion process started for procedure objects", extra={'data': log_data})
        if re_run_flag is True:
            try:
                db_obj = Postgres.PostgresCls()
                db_obj.db_connect()
                db_obj.cursor.execute(Assessment.get_schema_name, {'?1': run_id})

                list_data = db_obj.cursor.fetchall()
                schema_name = list_data[0][0]

                db_obj.cursor.execute(Assessment.get_procedure_objects, {'?1': run_id})
                records = db_obj.cursor.fetchall()

                procedure_no = 0
                modified_proc_plsql = ''
                # Check if procedure folder exists
                dump_proc_dir = str(Config.ConfigCls().get_token('ORA2PG', 'procedure.dump.dir.format')) + str(
                    run_id)
                full_proc_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'),
                                              dump_proc_dir)
                if os.path.exists(full_proc_path):
                    shutil.rmtree(full_proc_path)
                # Create new procedure folder
                os.makedirs(full_proc_path)
                # Check if no procedure records exist in DB
                if records is None or len(records) == 0:
                    oracle_ddl_file_name = os.path.join(full_proc_path, 'PROCEDURE_output_part_report.sql')
                    mode = 'w'
                    with open(oracle_ddl_file_name, mode) as sql_file:
                        sql_file.write('\n--Empty_DDLS\n')
                for row in records:
                    procedure_name = row[0]
                    procedure_no += 1
                    db_oracle = OracleDatabase.OracleDatabaseCls()
                    db_oracle.db_connect(user_=orc_db_.user, pass_=orc_db_.password, host_=orc_db_.host,
                                         port_=orc_db_.port,
                                         sid_=orc_db_.sid, is_sid=orc_db_.is_sid,
                                         db_type=orc_db_.db_type,dsn=orc_db_.dsn)
                    db_oracle.cursor.execute(Assessment.set_session)
                    db_oracle.commit_changes()
                    params = {
                        'schema_name': str(schema_name),
                        'procedure_name': str(procedure_name)
                    }
                    try:
                        db_oracle.cursor.execute(Assessment.get_procedure_ddl, params)
                        procedure_list = db_oracle.cursor.fetchall()
                        for each_procedure in procedure_list:
                            procedure_ddl = str(each_procedure[1])

                            procedure_name = each_procedure[0]

                            # Start PGV base process
                            modified_proc_plsql += f'\n--DMAP Converted Procedure - {procedure_name} Start \n' + procedure_ddl + '\n--DMAP Converted Procedure Completed\n'

                        # Change PGV patterns in Procedures when last procedure is looped
                        # Write each changed ddl to a file with one Proc in one file
                        # With each file as Input generate its Ora2PG output and create one single output file
                        if procedure_no == len(records):
                            # Change pattern of vars get and set to Dmap modified get and set
                            self.logger.info("started processing of variable get sets from Assessment record creation for Procedures",
                                             extra={"data": ''})
                            GlobalVarHandleCls().process_var_gets_sets_other_object_types(modified_proc_plsql, schema_name, run_id,'Procedure')
                            GlobalVarHandleCls().generate_sql_insert_file(schema_name, run_id, object_type='procedure')
                            # Invoke ora2pg for the procedure files created in previous step
                            self.logger.info("started processing of ora2pg variable output files from Assessment record creation for Procedure",
                                             extra={"data": ''})
                            GlobalVarHandleCls().process_ora2pg(run_id, schema_name, 'Procedure')
                        db_oracle.commit_changes()
                        db_oracle.db_disconnect()
                        db_obj.db_disconnect()
                    except Exception as e:
                        self.logger.error("Exception occurred while getting source ddl for other procedure objects",
                                          extra={'data': str(e)})
            except Exception as e:
                self.logger.error("Exception occurred during schema conversion for procedure objects",
                                  extra={'data': str(e)})
        else:
            try:
                is_assessment_ = False
                # Construct the procedure dump directory and full path to the SQL file directory
                dump_proc_dir = str(Config.ConfigCls().get_token('ORA2PG', 'procedure.dump.dir.format')) + str(run_id)
                full_proc_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'),
                                                 dump_proc_dir)

                # Iterate over the files in the procedure path
                for file_name in os.listdir(full_proc_path):
                    if 'Global_INSERT_statements' in file_name and file_name.endswith('.sql'):
                        sql_file_name = os.path.join(full_proc_path, file_name)
                        try:
                            with open(sql_file_name, 'r') as sql_file:
                                sql_commands = sql_file.read()
                            if sql_commands:
                                # Determine the connection parameters based on `is_assessment_` flag
                                if is_assessment_:
                                    assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
                                    pg_conn_info = {
                                        "user": DbConfig.assessment_db_user,
                                        "password": DbConfig.assessment_db_password,
                                        "host": assessment_db_host,
                                        "database": DbConfig.assessment_db_name,
                                        "port": assessment_db_port
                                    }
                                    post_obj = Pg_Database_Utils.PgDatabaseCls(run_id, pg_conn_info=pg_conn_info)
                                    post_obj.db_connect()
                                else:
                                    post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_=run_id)
                                    post_obj.db_connect()
                                try:
                                    # Execute the entire SQL script
                                    post_obj.cursor.execute(sql_commands)
                                    post_obj.commit_changes()
                                    self.logger.info(f"Successfully executed SQL file: {file_name}")
                                except Exception as e:
                                    self.logger.error(f"Error executing SQL file {file_name}: {str(e)}")
                                finally:
                                    post_obj.db_disconnect()
                        except FileNotFoundError as e:
                            self.logger.error("SQL file not found", extra={'data': str(e)})
                        except Exception as e:
                            self.logger.error(f"Error reading SQL file {file_name}", extra={'data': str(e)})
            except Exception as e:
                self.logger.error("Exception occurred while executing queries from SQL", extra={'data': str(e)})

    def process_schema_conversion_for_function(self, run_id, orc_db_, re_run_flag):
        log_data = {'run_id': run_id, 're_run_flag': re_run_flag}
        self.logger.info("Schema conversion process started for function objects", extra={'data': log_data})
        if re_run_flag is True:
            try:
                db_obj = Postgres.PostgresCls()
                db_obj.db_connect()
                db_obj.cursor.execute(Assessment.get_schema_name, {'?1': run_id})
                print(db_obj.cursor.mogrify(Assessment.get_schema_name, {'?1': run_id}))
                list_data = db_obj.cursor.fetchall()
                schema_name = list_data[0][0]

                print(db_obj.cursor.mogrify(Assessment.get_function_objects, {'?1': run_id}))
                db_obj.cursor.execute(Assessment.get_function_objects, {'?1': run_id})
                records = db_obj.cursor.fetchall()

                function_no = 0
                modified_func_plsql = ''
                # Check if procedure folder exists
                dump_func_dir = str(Config.ConfigCls().get_token('ORA2PG', 'function.dump.dir.format')) + str(
                    run_id)
                full_func_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'),
                                              dump_func_dir)
                if os.path.exists(full_func_path):
                    shutil.rmtree(full_func_path)
                # Create new procedure folder
                os.makedirs(full_func_path)
                # Check if no procedure records exist in DB
                if records is None or len(records) == 0:
                    oracle_ddl_file_name = os.path.join(full_func_path, 'FUNCTION_output_part_report.sql')
                    mode = 'w'
                    with open(oracle_ddl_file_name, mode) as sql_file:
                        sql_file.write('\n--Empty_DDLS\n')
                for row in records:
                    function_name = row[0]
                    function_no += 1
                    db_oracle = OracleDatabase.OracleDatabaseCls()
                    db_oracle.db_connect(user_=orc_db_.user, pass_=orc_db_.password, host_=orc_db_.host,
                                         port_=orc_db_.port,
                                         sid_=orc_db_.sid, is_sid=orc_db_.is_sid,
                                         db_type=orc_db_.db_type,dsn=orc_db_.dsn)
                    db_oracle.cursor.execute(Assessment.set_session)
                    db_oracle.commit_changes()
                    params = {
                        'schema_name': str(schema_name),
                        'function_name': str(function_name)
                    }
                    try:
                        db_oracle.cursor.execute(Assessment.get_function_ddl, params)
                        function_list = db_oracle.cursor.fetchall()
                        for each_function in function_list:
                            function_ddl = str(each_function[1])
                            function_name = each_function[0]

                            # Start PGV base process
                            modified_func_plsql += f'\n--DMAP Converted Function - {function_name} Start \n' + function_ddl + '\n--DMAP Converted Function Completed\n'

                        # Change PGV patterns in Functions when last function is looped
                        # Write each changed ddl to a file with one Func in one file
                        # With each file as Input generate its Ora2PG output and create one single output file
                        if function_no == len(records):
                            # Change pattern of vars get and set to Dmap modified get and set
                            self.logger.info("started processing of variable get sets from Assessment record creation for Functions",
                                             extra={"data": ''})
                            GlobalVarHandleCls().process_var_gets_sets_other_object_types(modified_func_plsql, schema_name, run_id,'Function')
                            GlobalVarHandleCls().generate_sql_insert_file(schema_name, run_id, object_type='function')
                            # Invoke ora2pg for the procedure files created in previous step
                            self.logger.info("started processing of ora2pg variable output files from Assessment record creation for Functions",
                                             extra={"data": ''})
                            GlobalVarHandleCls().process_ora2pg(run_id, schema_name, 'Function')
                        db_oracle.commit_changes()
                        db_oracle.db_disconnect()
                        db_obj.db_disconnect()
                    except Exception as e:
                        self.logger.error("Exception occurred while getting source ddl for other Function objects",
                                          extra={'data': str(e)})
            except Exception as e:
                self.logger.error("Exception occurred during schema conversion for Function objects",
                                  extra={'data': str(e)})
        else:
            try:
                is_assessment_ = False
                # Construct the Function dump directory and full path to the SQL file directory
                dump_func_dir = str(Config.ConfigCls().get_token('ORA2PG', 'function.dump.dir.format')) + str(run_id)
                full_func_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'),
                                                 dump_func_dir)

                # Iterate over the files in the procedure path
                for file_name in os.listdir(full_func_path):
                    if 'Global_INSERT_statements' in file_name and file_name.endswith('.sql'):
                        sql_file_name = os.path.join(full_func_path, file_name)
                        try:
                            with open(sql_file_name, 'r') as sql_file:
                                sql_commands = sql_file.read()
                            if sql_commands:
                                # Determine the connection parameters based on `is_assessment_` flag
                                if is_assessment_:
                                    assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
                                    pg_conn_info = {
                                        "user": DbConfig.assessment_db_user,
                                        "password": DbConfig.assessment_db_password,
                                        "host": assessment_db_host,
                                        "database": DbConfig.assessment_db_name,
                                        "port": assessment_db_port
                                    }
                                    post_obj = Pg_Database_Utils.PgDatabaseCls(run_id, pg_conn_info=pg_conn_info)
                                    post_obj.db_connect()
                                else:
                                    post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_=run_id)
                                    post_obj.db_connect()
                                try:
                                    # Execute the entire SQL script
                                    post_obj.cursor.execute(sql_commands)
                                    post_obj.commit_changes()
                                    self.logger.info(f"Successfully executed SQL file: {file_name}")
                                except Exception as e:
                                    self.logger.error(f"Error executing SQL file {file_name}: {str(e)}")
                                finally:
                                    post_obj.db_disconnect()
                        except FileNotFoundError as e:
                            self.logger.error("SQL file not found", extra={'data': str(e)})
                        except Exception as e:
                            self.logger.error(f"Error reading SQL file {file_name}", extra={'data': str(e)})
            except Exception as e:
                self.logger.error("Exception occurred while executing queries from SQL", extra={'data': str(e)})


    def process_trigger(self, run_id_, schema_name, triggername, plsqlcode, is_assessment_):
        """
            Main method of the GlobalVarHandleCls class for processing PL/SQL code.
            This method orchestrates the processing of PL/SQL code by calling several helper methods in sequence.
            This method is the main point to execute this whole class.
        """
        try:
            log_data = {"run_id": run_id_, "Schema Name": schema_name, "Package Name": triggername}
            self.logger.info("Started processing of Variables for Compound Trigger ", extra={"data": log_data})
            print(f'{triggername} - PROCESS Begins')
            gtt = self.generate_gtt_string_trigger( schema_name, triggername, run_id_, is_assessment_)
            # Append gtt call for session wise data after begin
            modified_sql = self.modification_sql_compound_trigger(plsqlcode, gtt, run_id_,'GTT',schema_name)
            self.logger.info(f"finished processing of fetch_global_var for {triggername}", extra={"data": ''})
            return modified_sql
        except Exception as e:
            log_data = {"run_id": run_id_, "package_body_name": triggername, "Exception": str(e)}
            self.logger.error("Failed to process Cpmpound Trigger", extra={"data": log_data})
            modified_sql = plsqlcode
            return modified_sql


    def generate_gtt_string_trigger(self, schema_name, triggername, run_id_, is_assessment_):
        """
        Generate a GTT (Global Temporary Table) statement for each procedure or function in a PL/SQL package.
        This method searches for the package name in the given PL/SQL code and constructs a GTT statement
        for each procedure or function within the package.
        Returns:
        str or None: The GTT statement if the package name is found, otherwise None.
        Raises:
        Exception: If an error occurs during the process of generating the GTT statement.
        """
        try:
            log_data = {"run_id": run_id_, "package_body_name": triggername}
            self.logger.info("GTT statement", extra={"data": log_data})
            if is_assessment_:
                assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
                pg_conn_info = {
                    "user": DbConfig.assessment_db_user,
                    "password": DbConfig.assessment_db_password,
                    "host": assessment_db_host,
                    "database": DbConfig.assessment_db_name,
                    "port": assessment_db_port
                }
                post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_, pg_conn_info=pg_conn_info)
                post_obj.db_connect()
            else:
                post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_=run_id_)
                post_obj.db_connect()
            params = {'?1': schema_name.lower(), '?2': triggername.lower()}
            post_obj.cursor.execute(Assessment.to_run_gtt_trigger, params)
            results = post_obj.cursor.fetchall()
            gtt_results = results[0][0]
            post_obj.db_disconnect()
            if gtt_results != 0:
                return "call dmap_extension.pkg_var_dmap_tab_to_gtt_init('{}', '{}');".format(schema_name.lower(),
                                                                                              triggername.lower())
            else:
                return " -- Package Does not have Global Variables "
        except Exception as e:
            log_data = {"run_id": run_id_, "Exception": e}
            self.logger.exception("GTT statement", extra={"data": log_data})
            print(f"generate_gtt_string: An error occurred: {e}")


    def modification_sql_compound_trigger(self,plsql_code, new_text, run_id_,obj_type,schema_name):
        log_data = {"schema": schema_name, "Object Type": "Compound Trigger"}
        try:
            if new_text is not None and new_text.strip() != '' and obj_type == 'GTT':
                object_start = False
                modified_sql = ''
                start_marker = f'--DMAP Conversion Comment: Global gtt moved as local gtt \n'
                boundary_marker = "--DMAP Conversion Comment: Declaration Boundary Ends\n"
                statements = sqlparse.parse(plsql_code)
                for statement in statements:
                    tokens = list(statement.flatten())
                    # Iterate over the parsed tokens and modify as needed
                    modified_tokens = []
                    for token in tokens:
                        if str(token.ttype) not in ['Token.Text.Whitespace', 'Token.Text.Whitespace.Newline']:
                            # Detect the start of a procedure or function
                            if token.ttype is Token.Comment.Single and token.value.strip() in ['--startcompoundtrigger']:
                                    object_start = True
                            # Insert text after the first 'BEGIN'
                            elif token.ttype is Keyword and token.value.upper() == 'BEGIN' and object_start:
                                object_start = False
                                modified_tokens.append(token)
                                modified_tokens.append(
                                    sqlparse.sql.Token(Text, f"\n{start_marker}    {new_text}\n    {boundary_marker}"))
                                continue
                        modified_tokens.append(token)
                    modified_sql = modified_sql + ''.join(map(str, modified_tokens))
                return modified_sql
            elif new_text is not None and new_text.strip() != '' and obj_type == 'TRIGGER':
                object_start = False
                modified_sql = ''
                start_marker = f'--DMAP Conversion Comment: Global Variable moved as local Variable\n'
                boundary_marker = "--DMAP Conversion Comment: Declaration Boundary Ends\n"
                statements = sqlparse.parse(plsql_code)
                for statement in statements:
                    tokens = list(statement.flatten())
                    # Iterate over the parsed tokens and modify as needed
                    modified_tokens = []
                    for token in tokens:
                        if str(token.ttype) not in ['Token.Text.Whitespace', 'Token.Text.Whitespace.Newline']:
                            # Detect the start of a procedure or function
                            if (token.ttype is Token.Comment.Single and token.value.strip() in ['--startcompoundtrigger']):
                                object_start = True
                            # Insert text after the first 'BEGIN'
                            elif token.ttype is Keyword and token.value.upper() == 'BEGIN' and object_start:
                                object_start = False
                                modified_tokens.append(
                                    sqlparse.sql.Token(Text, f"\n{start_marker}    {new_text}\n    {boundary_marker}"))
                        modified_tokens.append(token)
                    modified_sql = modified_sql + ''.join(map(str, modified_tokens))
                return modified_sql
            else:
                return plsql_code
        except Exception as e:
            log_data["error"] = str(e)
            self.logger.error("Exception occurred while fetching GVs  for compound trigger and data mapping", extra={"data": log_data})
            return plsql_code

    def process_global_for_compound_trigger(self, plsqlcode, schema_name, triggername, run_id,is_assessment):
        log_data = {"schema": schema_name,"Object Name": triggername, "Object Type": "Compound Trigger"}
        try:
            modified_pkg_plsql= f'\n--startcompoundtrigger\n' + plsqlcode
            modified_pkg_plsql = self.process_trigger(run_id, schema_name, triggername,modified_pkg_plsql, is_assessment)
            modified_pkg_plsql = f'\n--DMAP Converted TRIGGER - {triggername} Start \n' + modified_pkg_plsql + '\n--DMAP Converted TRIGGER End\n'
            modified_pkg_plsql = GlobalVarHandleCls().process_var_gets_sets_for_compound_trigger(modified_pkg_plsql, schema_name, triggername,run_id,'TRIGGER', is_assessment)
            modified_pkg_plsql = modified_pkg_plsql.replace("\n--startcompoundtrigger", "")
            return modified_pkg_plsql
        except Exception as e:
            self.logger.error(
                f"Exception occurred while processing Compound Trigger,{e}",
                extra={"data": log_data})
            return plsqlcode
    def extract_global_vars_triggers(self, schema_name, run_id_, is_assessment_):
        log_data = {"schema": schema_name}
        self.logger.info("Extracting  GVs for compound triggers as wells as Oracle to PG Datatype Mapping from Dmap DB",
                         extra={"data": log_data})
        """
        Extracts  GVs as wells as Oracle to PG Datatype Mapping from Dmap DB
        - Extracts the GVs based on Schema
        Args:
        schema_name(str)
        package_name(str)
        Returns:
        list(of tuples), dict
        """
        try:
            if is_assessment_:
                assessment_db_host, assessment_db_port = Postgres.PostgresCls().get_host_and_port()
                pg_conn_info = {
                    "user": DbConfig.assessment_db_user,
                    "password": DbConfig.assessment_db_password,
                    "host": assessment_db_host,
                    "database": DbConfig.assessment_db_name,
                    "port": assessment_db_port
                }
                post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_, pg_conn_info=pg_conn_info)
                post_obj.db_connect()
            else:
                post_obj = Pg_Database_Utils.PgDatabaseCls(run_id_=run_id_)
                post_obj.db_connect()

            post_obj.cursor.execute(Assessment.get_global_vars_triggers, {'?1': schema_name.lower()})
            global_vars = post_obj.cursor.fetchall()
            post_obj.db_disconnect()

            db_obj = Postgres.PostgresCls()
            db_obj.db_connect()
            db_obj.cursor.execute(Assessment.get_data_types)
            data_type_mapping = db_obj.cursor.fetchall()
            data_type_map = {key: value for key, value in data_type_mapping}
            data_type_map['DATE'] = 'TIMESTAMP WITHOUT TIME ZONE'

            db_obj.db_disconnect()
            return global_vars, data_type_map

        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error("Exception occurred while fetching GVs  for compound trigger and data mapping", extra={"data": log_data})
            print("Exception occurred while fetching GVs for compound trigger and data mapping ", error)

    def process_var_gets_sets_for_compound_trigger(self, plsqlcode, schema_name,triggername, run_id_, obj_type, is_assessment_=True):
        """
        Processes variable gets and sets in the PL/SQL code, managing global variables and local variables shadowing
        global ones.
        Returns:
            str: Modified PL/SQL code after processing variable gets and sets.
        """
        log_data = {"run_id": run_id_, "schema_name": schema_name,"object_type": obj_type}
        self.logger.info("processing var gets and sets for Compound Trigger with ", extra={"data": log_data})
        # Fetch Global Vars from DB
        global_vars, data_type_map = self.extract_global_vars_triggers(schema_name, run_id_, is_assessment_=True)
        global_vars = global_vars or []
        data_type_map = data_type_map or {}
        pattern = rf"--DMAP Converted {obj_type} - (.+?) Start \n(.*?)\n--DMAP Converted {obj_type} End"
        matches = re.finditer(pattern, plsqlcode , re.IGNORECASE | re.DOTALL)
        pk = 0
        authid_patterns = [r'AUTHID\s+DEFINER', r'AUTHID\s+CURRENT_USER']
        for match in matches:
            try:
                pk += 1
                obj_temp_vars = []
                obj_temp_var_str = ''
                pkg_name = match.group(1)
                print(f'{pkg_name} - {pk} - PRocess Var Get set Begins')
                plsqlcode = match.group(2)
                if plsqlcode is not None and plsqlcode.strip() != '':
                    global_dict = {
                        (schema_name.upper(), package_name.upper(), var_name.upper()): (var_type)
                        for schema, package_name, var_name, var_type in global_vars
                    }
                    for authid_pattern in authid_patterns:
                        plsqlcode = re.sub(authid_pattern, '', plsqlcode, flags=re.IGNORECASE | re.DOTALL)
                    statements = sqlparse.parse(plsqlcode)
                    invoke_subprocess = False
                    gtt_boundary_end = False
                    modified_plsql = ''
                    object_type = ''
                    boundary_marker = ["BEGIN"]
                    for statement in statements:
                        temp_vars_str = []
                        stmt_temp_vars = []
                        invoke_subprocess = False
                        variables_found = []
                        tokens = list(statement.flatten())
                        i = 0
                        while i < len(tokens):
                            token = tokens[i]
                            if str(token.ttype) in ['Token.Keyword',  'Token.Name'] or token.value == ':=' or token.value ==';':
                                if token.ttype is Token.Keyword and token.value.upper() in boundary_marker  :
                                    gtt_boundary_end = True
                                if token.ttype is Token.Name and any(
                                        token.value.upper() == var_name.upper() for schema, package, var_name in
                                        global_dict.keys()) and gtt_boundary_end:
                                    if i > 4 and tokens[i - 1].value == '.' and tokens[i - 3].value == '.':
                                        schema_preceding = str(tokens[i - 4])
                                        package_preceding = str(tokens[i - 2])
                                    elif i > 2 and tokens[i - 1].value == '.' and tokens[i - 3].value != '.':
                                        schema_preceding = schema_name
                                        package_preceding = str(tokens[i - 2])
                                    else:
                                        schema_preceding = schema_name
                                        package_preceding = triggername
                                    if any(
                                            schema_preceding.upper() == schema.upper() and package_preceding.upper() == pkg.upper() and token.value.upper() == var_name.upper()
                                            for schema, pkg, var_name in global_dict.keys()):
                                        invoke_subprocess = True
                                        if token.value not in variables_found:
                                            variables_found.append(token.value)
                            i += 1
                        if invoke_subprocess:
                            try:
                                modified_sql, stmt_temp_vars = self.subprocess_get_set_for_compound_trigger(schema_name, triggername, statement,
                                                                                       variables_found, global_dict,
                                                                                       'COMPOUND TRIGGER', data_type_map,
                                                                                       run_id_, temp_vars_str, obj_type)
                            except Exception as e:
                                modified_sql = str(statement)
                        else:
                            modified_sql = str(statement)

                        modified_plsql += modified_sql
                        # Add statement's global temp vars to package list only if they don't already exist
                        for element in stmt_temp_vars:
                            if element.strip().lower() not in obj_temp_vars:
                                obj_temp_vars.append(element.strip().lower())
                                obj_temp_var_str += f'{element} \n'

                    # Insert temp vars created in pattern change as a local ref
                    if obj_temp_var_str is not None and obj_temp_var_str.strip() != '':
                        modified_plsql = self.modification_sql_compound_trigger(modified_plsql, obj_temp_var_str
                                                                         , run_id_,'TRIGGER',schema_name)


                return modified_plsql

            except Exception as error:
                log_data["error"] = str(error)
                self.logger.error(f"Exception occurred while Processing variable gets and sets in the PL/SQL code for object_type = {obj_type}",
                                  extra={"data": log_data})
                return plsqlcode


    def subprocess_get_set_for_compound_trigger(self, schema_name, triggername, statement, variables_found, global_vars, object_type,
                           data_type_map, run_id_, temp_vars_str, type='TRIGGER'):
        """
        Modifies the incoming sql statement
        - Replaces all get patterns with standard get function of DMAP
        - Repalces 5 types of set patterns
        """
        log_data = {"pkg_name": triggername}
        self.logger.info(
            "subprocess_get_set: Replacing all get or set patterns with standard get or set function of DMAP",
            extra={"data": log_data})
        try:
            flags = re.IGNORECASE | re.MULTILINE
            var_names = {key[2].upper() for key in global_vars.keys()}
            if type == 'Package':
                flags |= re.DOTALL
            modified_statement = statement
            keyword_type = 'call'
            # Case 1 Handling SELECT INTO Assignment Using regex, e.g., Select count(*) into x;
            select_into_pattern = (
                fr"SELECT\s+.+?\s+INTO\s+(.+?)\s+FROM\s+.+?\s*;"
            )
            match = re.search(select_into_pattern, str(modified_statement), flags)
            if match:
                temp_vars = []
                set_procs = []
                original_select_into = match.group(0)
                vars_str = match.group(1)
                into_vars_list = [var.strip() for var in vars_str.split(',')]
                run_process = False
                for var in into_vars_list:
                    parts = var.split('.')
                    var_name = parts[-1]
                    if var_name in variables_found:
                        schema = parts[-3] if len(parts) > 2 else schema_name
                        triggername = parts[-2] if len(parts) > 1 else triggername
                        key = (schema.upper(), triggername.upper(), var_name.upper())
                        temp_var = f"{var_name}_temp"
                        var_type = global_vars.get(key, 'None')
                        if var_type != 'None':
                            temp_vars_str.append(f'{temp_var} {var_type} ;')
                        temp_vars.append(temp_var)
                        set_procs.append(
                            f"\n {keyword_type} dmap_extension.p_dmap_set_comp_trg('{schema.upper()}' , '{triggername.upper()}', '{var_name.upper()}', '{var_type}',({temp_var})::text);")
                    else:
                        temp_vars.append(var)
                    # Replace original variable name in the SELECT INTO statement with temp variable
                modified_into_vars = ', '.join(temp_vars)
                modified_select_into = re.sub(fr"INTO\s+.+?\s+FROM", f"INTO {modified_into_vars} FROM",
                                              original_select_into, flags=re.IGNORECASE | re.DOTALL)
                modified_statement = str(modified_statement).replace(original_select_into, modified_select_into)
                for set_proc in set_procs:
                    modified_statement += set_proc
            # Case 2 Handling SELECT INTO Assignment Using regex, e.g., Select count(*) into x;
            fetch_into_pattern = (
                fr"FETCH\s+.+\s+INTO\s+(.+?)\s*;"
            )
            match = re.search(fetch_into_pattern, str(modified_statement), flags)
            if match:
                temp_vars = []
                set_procs = []
                original_fetch_into = match.group(0)
                vars_str = match.group(1)
                fetch_vars_list = [var.strip() for var in vars_str.split(',')]
                run_process = False
                for var in fetch_vars_list:
                    parts = var.split('.')
                    var_name = parts[-1]
                    if var_name in variables_found:
                        schema = parts[-3] if len(parts) > 2 else schema_name
                        package_name = parts[-2] if len(parts) > 1 else triggername
                        key = (schema.upper(), package_name.upper(), var_name.upper())
                        temp_var = f"{var_name}_temp"
                        var_type = global_vars.get(key, 'None')
                        if var_type != 'None':
                            temp_vars_str.append(f'{temp_var} {var_type} ;')
                        temp_vars.append(temp_var)
                        set_procs.append(
                            f"\n {keyword_type} dmap_extension.p_dmap_set_comp_trg('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}',({temp_var})::text);")
                    else:
                        temp_vars.append(var)

                    # Replace original variable name in the SELECT INTO statement with temp variable
                modified_fetch_vars = ', '.join(temp_vars)
                modified_fetch_into = re.sub(fr"INTO\s+.+?\s*;", f"INTO {modified_fetch_vars} ;", original_fetch_into,
                                             flags=re.IGNORECASE | re.DOTALL)
                modified_statement = str(modified_statement).replace(original_fetch_into, modified_fetch_into)
                for set_proc in set_procs:
                    modified_statement += set_proc
            # Case 3 & 4 Handling Direct/Function Assignment, e.g., x := 5 or x:= Func(5);
            for variable in variables_found:
                var_name = variable

                direct_assignment_pattern = (
                    rf"(?:(?P<schema>\w+)\.)?(?:(?P<package>\w+)\.)?{re.escape(var_name)}\s*:=\s*(.+?)\s*;"
                )
                match = re.search(direct_assignment_pattern, str(modified_statement), flags)
                if match:
                    original_assignment = match.group(0)
                    if match.group('schema') and match.group('package'):
                        schema = match.group('schema')
                        package_name = match.group('package')
                    else:
                        schema = schema_name
                        package_name = match.group('schema') if match.group('schema') else triggername
                    key = (schema.upper(), package_name.upper(), var_name.upper())
                    var_type = global_vars.get(key, 'None')
                    assignment = match.group(3).strip()
                    temp_var = f"{var_name}_temp"
                    if var_type != 'None':
                        temp_vars_str.append(f'{temp_var} {var_type} ;')
                    # Check for function call (look for a name followed by (parameters))
                    if re.match(r"\w+\s*\(.*\)", assignment) and not assignment.startswith("'"):
                        # It's a function call, use a temp var
                        modified_direct_assignment = re.sub(
                            fr"(?:(?P<schema>\w+)\.)?(?:(?P<package>\w+)\.)?{re.escape(var_name)}\s*:=\s*",
                            f"{temp_var} := ", original_assignment, flags=re.IGNORECASE)
                        modified_statement = str(modified_statement).replace(original_assignment,
                                                                             modified_direct_assignment)
                        modified_statement += f"\n {keyword_type} dmap_extension.p_dmap_set_comp_trg('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}',({temp_var})::text);"
                    else:
                        # Check for string literals starting with ' for Direct Assignment
                        # Assume it's a numeric, boolean, or simple variable assignment
                        modified_direct_assignment = re.sub(direct_assignment_pattern,
                                                            f"\n {keyword_type} dmap_extension.p_dmap_set_comp_trg('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}',({assignment})::text);"
                                                            , original_assignment, flags=re.IGNORECASE)
                        modified_statement = str(modified_statement).replace(original_assignment,
                                                                             modified_direct_assignment)

            # Case 5 Handling Procedure OUT Assignment, e.g. Proc(10,x), Will also handle Function patterns of same usage;
            proc_call_pattern = (
                fr"^(?!.*(dbms_output\.put_line|VALUES)).*\b([a-zA-Z][\w$#]*)\s*\(([^)]+)\)\s*;$"
            )
            match = re.search(proc_call_pattern, str(modified_statement), flags)
            if match:
                temp_vars = []
                get_fns = []
                set_procs = []
                ignore_keywords = ['RTRIM', 'LTRIM']
                original_proc_call = match.group(0)
                proc_name = match.group(1)
                args_str = match.group(2)
                args_list = [var.strip() for var in args_str.split(',')]
                run_process = False
                for var in args_list:
                    base_var_name = var.split('.')[-1]
                    if base_var_name in variables_found:
                        run_process = True
                        break
                if run_process is True and proc_name.upper() not in ignore_keywords:
                    for arg in args_list:
                        parts = arg.split('.')
                        var_name = parts[-1]
                        if var_name in variables_found:
                            parts = arg.split('.')
                            if len(parts) > 1 and parts[-2].lower() == 'rec':
                                continue
                            schema = parts[-3] if len(parts) > 2 else schema_name
                            package_name = parts[-2] if len(parts) > 1 else triggername
                            var_name = parts[-1]
                            key = (schema.upper(), package_name.upper(), var_name.upper())
                            temp_var = f"{var_name}_temp"
                            var_type = global_vars.get(key, 'None')
                            if var_type != 'None':
                                temp_vars_str.append(f'{temp_var} {var_type} ;')
                            mapped_type = data_type_map.get(var_type.upper(), var_type)
                            temp_vars.append(temp_var)
                            get_fns.append(
                                f"\n {temp_var} := dmap_extension.f_dmap_get_comp_trg_var('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}')::{mapped_type};")
                            set_procs.append(
                                f"\n {keyword_type} dmap_extension.p_dmap_set_comp_trg('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}',({temp_var})::text);")
                        else:
                            temp_vars.append(arg)
                    modified_proc_args = ', '.join(temp_vars)
                    modified_proc_call = re.sub(fr"\(([^)]+)\)", f"({modified_proc_args})", original_proc_call,
                                                flags=re.IGNORECASE)
                    for get_fn in get_fns:
                        modified_statement = f'{get_fn}' + str(modified_statement)
                    modified_statement = str(modified_statement).replace(original_proc_call, modified_proc_call)
                    for set_proc in set_procs:
                        modified_statement += set_proc
            # adding alias name if not present in select especially in pivot or unpivot scenario
            pivot_pattern = (
                r"\((SELECT .*?)\)\s*(PIVOT|UNPIVOT)"
            )
            match = re.search(pivot_pattern, str(modified_statement), re.IGNORECASE|re.DOTALL)
            if match:
                select_query = match.group(1)
                select_query = self.add_alias_to_select(select_query, var_names)
                # Replace the matched SELECT query with the modified one
                modified_statement = re.sub(
                    re.escape(match.group(1)), select_query, str(modified_statement), count=1
                )
            # Get Patterns
            modified_tokens = []
            parsed_modified_statement = sqlparse.parse(str(modified_statement))
            for parsed_statement in parsed_modified_statement:
                tokens_to_remove = []
                tokens = list(parsed_statement.flatten())
                i = 0
                in_insert_values = False
                in_pivot_unpivot = False
                parenthesis_count = 0
                while i < len(tokens):
                    token = tokens[i]
                    if token.ttype is Token.Keyword.DML and token.value.upper() == 'INSERT':
                            in_insert_values = True
                    if in_insert_values and token.value.upper() =='VALUES':
                        in_insert_values = False
                    elif token.ttype is Token.Name and token.value.upper() in ("PIVOT", "UNPIVOT"):
                        in_pivot_unpivot = True
                    if in_pivot_unpivot:
                        if token.ttype is Token.Punctuation and token.value == '(':
                            parenthesis_count += 1
                        elif token.ttype is Token.Punctuation and token.value == ')':
                            parenthesis_count -= 1
                            if parenthesis_count == 0:  # Matched closing parenthesis
                                in_pivot_unpivot = False
                    if token.ttype is Token.Name and token.value in variables_found and not in_insert_values and not in_pivot_unpivot and tokens[i-2].value.upper() not in ['REC',':NEW',':OLD']:
                        if i > 4 and tokens[i - 1].value == '.' and tokens[i - 3].value == '.':
                            schema = str(tokens[i - 4])
                            package_name = str(tokens[i - 2])
                            tokens_to_remove += [i - 4, i - 3, i - 2, i - 1]
                        elif i > 2 and tokens[i - 1].value == '.' and tokens[i - 3].value != '.':
                            schema = schema_name
                            package_name = str(tokens[i - 2])
                            tokens_to_remove += [i - 2, i - 1]
                        else:
                            schema = schema_name
                            package_name = triggername
                        var_name = token.value
                        key = (schema.upper(), package_name.upper(), var_name.upper())
                        var_type = global_vars.get(key, 'None')
                        if var_type != 'None' and not any(var.lower().startswith(var_name.lower() + "_temp") for var in temp_vars_str):
                            temp_vars_str.append(f'{var_name}_temp {var_type} ;')
                        if var_type != 'None':
                            mapped_type = data_type_map.get(var_type.upper(), var_type)
                            new_token = f"dmap_extension.f_dmap_get_comp_trg_var('{schema.upper()}' , '{package_name.upper()}', '{var_name.upper()}', '{var_type}')::{mapped_type}"
                        else:
                            new_token = token.value
                        modified_tokens.append(sqlparse.sql.Token(Text, f'{new_token}'))
                    else:
                        modified_tokens.append(token)
                    i += 1
                tokens_to_remove.sort(reverse=True)
                for index in tokens_to_remove:
                    modified_tokens.pop(index)
            modified_code = ''.join(map(str, modified_tokens)).replace("_addalias", "")
            return str(modified_code), temp_vars_str
        except Exception as error:
            log_data["error"] = str(error)
            self.logger.error(
                "Exception occurred while Replaces all get/set patterns with standard get/set patterns of DMAP",
                extra={"data": log_data})
            print("Exception occurred while Replaces all get patterns with standard get function of DMAP ", error)

    def add_alias_to_select(self, query, var_names):
        parsed = sqlparse.parse(query)
        try:
            modified_query = ""
            for statement in parsed:
                new_tokens = []
                in_select = False
                for token in statement.tokens:
                    if token.ttype is Token.Keyword.DML and token.value.upper() == "SELECT":
                        in_select = True
                    if in_select and token.ttype is Keyword and token.value.upper() == "FROM":
                        in_select = False
                    if in_select and isinstance(token, IdentifierList):
                        new_identifiers = []
                        for identifier in token.get_identifiers():
                            if identifier.has_alias() or identifier.get_real_name() == '*':
                                alias_name = identifier.get_alias()
                                if alias_name and alias_name.upper()  in var_names:
                                    match = re.match(r"(DECODE\(.*?\))\s*(\w+)$", str(identifier), re.IGNORECASE)
                                    if match:
                                        new_alias = f"{alias_name}_addalias"  # Modify alias
                                        full_expression = str(identifier).rsplit(alias_name, 1)[
                                            0].strip()
                                        new_identifiers.append(f"{full_expression} AS {new_alias}")
                                    else:
                                        new_identifiers.append(str(identifier))
                                else:
                                    new_identifiers.append(str(identifier))
                            else:
                                match = re.match(r"(DECODE\(.*?\))\s*(\w+)$", str(identifier), re.IGNORECASE)
                                if match:
                                    full_expression, alias_name = match.groups()
                                    new_alias = f"{alias_name}_addalias"
                                    new_identifiers.append(f"{full_expression} AS {new_alias}")
                                else:
                                    # Default case if no alias is found
                                    new_alias = f"{identifier}_addalias"
                                    new_identifiers.append(f"{identifier} AS {new_alias}")
                        new_tokens.append(", ".join(new_identifiers))
                    elif in_select and isinstance(token, Identifier):
                        if not token.has_alias() and token.get_real_name() != '*':
                            alias_name =  f"{token}_addalias"
                            new_tokens.append(f"{token} AS {alias_name}")
                        else:
                            new_tokens.append(str(token))
                    else:
                        new_tokens.append(str(token))
                modified_query += " ".join(new_tokens)
            return modified_query
        except Exception as e:
            return query