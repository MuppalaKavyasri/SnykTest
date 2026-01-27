import os
import RemoveComments
from GlobalVarHandle import GlobalVarHandleCls
import re
import shutil
import Config

def pgv_utility(folder_path):
    package_no = 0
    pk_records = 0
    modified_pkg_plsql = ''
    try:
        for root, dirs, files in os.walk(folder_path):
            os.walk(folder_path)
            pk_records += sum(1 for file in files if file.endswith('.sql') and not file.endswith('_dmapb.sql'))

        for root, dirs, files in os.walk(folder_path):
            dirs.clear()
            for file in files:
                if file.endswith(".sql") and not file.endswith('_dmapb.sql'):
                    package_no += 1
                    filename = os.path.splitext(file)[0]
                    file_path = os.path.join(root, file)
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            plsqlcode = f.read()
                    except Exception as e:
                        print(f"Error reading file {file_path}: {e}")
                        continue

                    try:
                        package_body_name = extract_package_name(plsqlcode)
                        if package_body_name is not None:
                            modified_plsql = str(GlobalVarHandleCls().process(run_id_, schema_name, package_body_name, plsqlcode, package_no, orc_db_=None, is_assessment_=True))
                            modified_pkg_plsql += f'\n--DMAP Converted Package - {package_body_name} Start \n' + modified_plsql + f'\n--DMAP_File_Name - {filename}' + '\n--DMAP Converted Package End\n'

                        if package_no == pk_records:
                            GlobalVarHandleCls().process_cross_ref_vars(run_id_)
                            GlobalVarHandleCls().process_var_gets_sets(modified_pkg_plsql, schema_name, run_id_,is_utility=True)
                            GlobalVarHandleCls().generate_sql_insert_file(schema_name, run_id_)
                            GlobalVarHandleCls().process_ora2pg(run_id_, schema_name, pgv_main_method=False)
                    except Exception as e:
                        print(f"Error processing PL/SQL for file {file_path}: {e}")
    except Exception as e:
        print(f"Error during the PGV Utility execution: {e}")

def extract_package_name(plsqlcode):
    try:
        authid_patterns = ['AUTHID DEFINER', 'AUTHID CURRENT_USER']
        for pattern in authid_patterns:
            plsqlcode = plsqlcode.replace(pattern, ' ')
        package_pattern = r'CREATE\s+OR\s+REPLACE\s+(?:EDITIONABLE|NONEDITIONABLE)?\s*PACKAGE\s+(?!BODY\s*)"?(\w+)"?\s+(IS|AS)'
        match = re.search(package_pattern, plsqlcode, re.IGNORECASE)
        if match:
            return match.group(1)
        else:
            return None

    except Exception as e:
        print(f"extract_package_name:An error occurred: {e}")
        return None

def extract_package_names(plsqlcode):
    try:
        # Replace 'AUTHID DEFINER' with a space
        authid_patterns = ['AUTHID DEFINER', 'AUTHID CURRENT_USER']
        for pattern in authid_patterns:
            plsqlcode = plsqlcode.replace(pattern, ' ')

        # Regex to capture only 'CREATE OR REPLACE PACKAGE' (without BODY)
        package_pattern = r'CREATE\s+OR\s+REPLACE\s+(?:EDITIONABLE|NONEDITIONABLE)?\s*PACKAGE\s+(?!BODY\s*)"?(\w+)"?\s+(IS|AS)'

        # Regex to capture only 'CREATE OR REPLACE PACKAGE BODY'
        body_pattern = r'CREATE\s+OR\s+REPLACE\s+(?:EDITIONABLE|NONEDITIONABLE)?\s*PACKAGE\s+BODY\s+"?(\w+)"?\s+(IS|AS)'

        # Search for PACKAGE (excluding BODY)
        package_match = re.search(package_pattern, plsqlcode, re.IGNORECASE)
        package_name = package_match.group(1) if package_match else None

        # Search for PACKAGE BODY
        body_match = re.search(body_pattern, plsqlcode, re.IGNORECASE)
        body_name = body_match.group(1) if body_match else None
    except Exception as e:
        # Catch all other exceptions
        print(f"extract_package_names:An error occurred: {e}")
        return None
    return package_name, body_name


def read_file_with_fallback(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()
    except UnicodeDecodeError:
        # Fallback to ISO-8859-1 encoding if UTF-8 fails
        with open(file_path, 'r', encoding='ISO-8859-1') as f:
            return f.read()


def count_packages_in_folder(folder_path):
    package_dict = {}  # Store packages and package bodies by their name

    # Create a new folder to store merged and spec files
    new_folder_path = os.path.join(folder_path, "Merged_Packages")
    if not os.path.exists(new_folder_path):
        os.makedirs(new_folder_path)

    # Walk through the directory
    for root, dirs, files in os.walk(folder_path):
        dirs.clear()
        for file in files:
            if file.endswith(".sql"):
                file_path = os.path.join(root, file)
                try:
                    # Read file with UTF-8 and fallback to ISO-8859-1 if needed
                    plsqlcode = read_file_with_fallback(file_path)

                    # Extract package_name and body_name
                    package_name, body_name = extract_package_names(plsqlcode)

                    if package_name and body_name:
                        # Both package and body are in the same file
                        full_load_file_path = os.path.join(new_folder_path, f'{package_name}_fp.sql')  # default full package '_full_package'
                        with open(full_load_file_path, 'w', encoding='utf-8') as f:
                            f.write(plsqlcode)  # Write the entire content as full load
                        print(
                            f'Both PACKAGE and BODY found in the same file for {package_name}, saved as {full_load_file_path}')
                    else:
                        # Store the contents of the package and package body separately
                        if package_name:
                            if package_name not in package_dict:
                                package_dict[package_name] = {'package': None, 'body': None, 'file': None}
                            package_dict[package_name]['package'] = plsqlcode
                            package_dict[package_name]['file'] = file_path

                        if body_name:
                            if body_name not in package_dict:
                                package_dict[body_name] = {'package': None, 'body': None, 'file': None}
                            package_dict[body_name]['body'] = plsqlcode
                            package_dict[body_name]['file'] = file_path

                except Exception as e:
                    print(f"Error reading file {file_path}: {e}")

    # Merge the package and package body files if they match
    for name, content in package_dict.items():
        try:
            if content['package'] and content['body']:
                full_package_content = content['package'] + "\n" + content['body']
                merged_file_path = os.path.join(new_folder_path, f'{name}_dfp.sql') # merging both spec and body '_dmap_full_package'
                with open(merged_file_path, 'w', encoding='utf-8') as f:
                    f.write(full_package_content)
                print(f'Merged package and body for {name} into {merged_file_path}')
            elif content['package'] and not content['body']:
                # If only the package exists, save it as a .spec file
                spec_file_path = os.path.join(new_folder_path, f'{name}_dmaps.sql') # only spec content '_spec'
                with open(spec_file_path, 'w', encoding='utf-8') as f:
                    f.write(content['package'])
                print(f'Saved package {name} as spec file: {spec_file_path}')
            elif not content['package'] and content['body']:
                # If only the package exists, save it as a .spec file
                body_file_path = os.path.join(new_folder_path, f'{name}_dmapb.sql')  # only body content '_dmap_body'
                with open(body_file_path, 'w', encoding='utf-8') as f:
                    f.write(content['body'])
                print(f'Saved package {name} as body file: {body_file_path}')
        except Exception as e:
            print(f"Error saving file: {e}")
    return new_folder_path

def move_output_files(run_id_):
    try:
        # Construct the directory paths from configuration
        dump_package_dir = str(Config.ConfigCls().get_token('ORA2PG', 'package.dump.dir.format')) + str(run_id_)
        full_package_path = os.path.join(Config.ConfigCls().get_token('ORA2PG', 'ora2pg.folder.path'), dump_package_dir)

        output_folder_path = os.path.join(full_package_path, 'output')

        # Create the 'output' folder if it doesn't exist
        if not os.path.exists(output_folder_path):
            os.mkdir(output_folder_path)

        # Walk only the current directory (no subdirectories)
        for root, dirs, files in os.walk(full_package_path):
            dirs.clear()
            for file in files:
                if file.startswith('Output_'):
                    try:
                        file_path = os.path.join(root, file)
                        output_file_path = os.path.join(output_folder_path, file)

                        # If the file already exists in the output folder, remove the old file
                        if os.path.exists(output_file_path):
                            os.remove(output_file_path)
                            print(f"Removed existing file: {output_file_path}")

                        shutil.move(file_path, output_folder_path)
                        print(f"Moved {file} to {output_folder_path}")

                    except (shutil.Error, OSError) as move_error:
                        print(f"Error moving file {file}: {move_error}")

    except Exception as e:
        print(f"An error occurred in the move_output_files function: {e}")





if __name__ == '__main__':
    run_id_ = '98669273912'
    schema_name = "PHKL"
    move_output_files(run_id_)

