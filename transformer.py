import pandas as pd
import re
import csv
import time
from datetime import datetime
from pathlib import Path
from openpyxl import load_workbook
import numpy as np
import os
import io

class FileTransformer:
    """Loads and transforms individual input files into DataFrames."""

    def __init__(self, schema, transformations):
        self.schema = schema
        self.transformations = transformations
        self.file_descriptor = None

    def load(self):
        """Apply schema normalization to a file."""

        file = self.file_descriptor.path

        path = Path(file)
        file_name = path.name               
        folder_path = str(path.parent)  
        df_file, bad_lines, cleaned_lines_count, file_check = self.read_files_with_bad_lines()

        if df_file.empty:
            return None, None, None

        df_file.rename(columns=self.schema, inplace=True)
        df_file = df_file.rename(columns=lambda x: x.strip())

        complete_schema_set = set(dict.fromkeys(self.schema.values()))
        extra, missing = self.check_difference_string_list(df_file.columns, complete_schema_set - {'file_name', 'file_path'})
        
        df_file['file_name'] = file_name
        df_file['file_path'] = folder_path
        df_file['modified_date'] = file.modified_date

        schema_cols = list(dict.fromkeys(self.schema.values()))
        df_file = df_file.reindex(columns=schema_cols)

        # log
        log_row = {
            'file_name': file_name,
            'file_path': folder_path,
            'modified_date': file.modified_date,
            'cleaned_lines_count': len(df_file),
            'df_lines_count': cleaned_lines_count,
            'extra_columns': "-".join(extra),
            'missing_columns': "-".join(missing),
            'file_check': file_check
        }

        # error rows
        error_rows = []
        if bad_lines:
            for bad in bad_lines:
                bad_line_num_columns = bad.split('$col_num$')[1]
                bad_line_content = bad.split('$col_num$')[0]
                error_rows.append({
                    'file_name': file_name,
                    'file_path': folder_path,
                    'file_num_columns': len(df_file.columns),
                    'row_num_columns': bad_line_num_columns,
                    'bad_line': bad_line_content
                })

        return df_file, log_row, error_rows

    def apply_transformations(self, df):
        """Apply transformations to a dataframe"""
        pass

    def read_files_with_bad_lines(self):
        """
        Load a CSV/XLSX as cleaned CSV string and then into a DataFrame.
        Collect badly-formed lines (wrong number of columns) into a list.

        Parameters
        ----------
        file_descriptor : str | Path

        Returns
        -------
        tuple[pandas.DataFrame, list[str], int, str]
            (df, bad_lines, cleaned_lines_count, file_check_message)
        """
        bad_lines = []

        def handle_bad_line(line):
            row = f'{",".join(line)}$col_num${len(line)}'
            bad_lines.append(row)
            return None
        
        full_file_name = self.file_descriptor.path
        df = pd.DataFrame()
        cleaned_file = ''
        cleaned_lines_count_var = 0
        file_check = ''
        csv_separator = self.file_descriptor.config.params.get('csv_separator', ",")
        quoting_csv = int(self.file_descriptor.config.params.get('quoting_csv', 3))

        if str(full_file_name).lower().endswith('csv'):
            cleaned_file, cleaned_lines_count_var, file_check = self.normalize_csv_file()
        
        elif str(full_file_name).lower().endswith('xlsx'):
            cleaned_file, cleaned_lines_count_var, file_check = self.normalize_xlsx_file()

        if file_check == '':
            df = pd.read_csv(io.StringIO(cleaned_file), 
                                    sep=csv_separator, 
                                    header=0,
                                    dtype=str,
                                    skip_blank_lines=True, 
                                    on_bad_lines=handle_bad_line,
                                    keep_default_na=False,
                                    na_values=[],
                                    na_filter=False,
                                    quoting=quoting_csv,
                                    engine="python",   
                                    )
            df = df.astype(str)
        
        return df, bad_lines, cleaned_lines_count_var, file_check

# ------ csv -------

    def normalize_csv_file(self, file_name: str) -> str:
        """
        Read a CSV file line-by-line and:
        - find the first relevant header row based on `first_row_search_str`
        - skip header/footer patterns if configured
        - build a cleaned CSV string protecting commas/quotes inside JSON/quoted blocks

        Parameters
        ----------
        file_name : str
            Path to the CSV file.

        Returns
        -------
        tuple[str, int, str]
            (cleaned_csv_text, cleaned_lines_count, file_check_message_if_any)
        """
        with open(file_name, "r", encoding="utf-8") as f:
            is_good_line = False 
            is_footer_line = False
            cleaned_string = ""  # Initialize cleaned_string to an empty string
            cleaned_lines_count_var = 0  # Initialize cleaned_lines_count_var to 0

            file_check = ""
            search_str = self.file_descriptor.config.params.get('first_row_search_str', [])
            first_row_to_skip_contain = self.file_descriptor.config.params.get('first_row_to_skip_contain', [])
            first_row_to_skip_start_with = self.file_descriptor.config.params.get('first_row_to_skip_start_with', [])
            inner_comma_rx_str = self.file_descriptor.config.params.get('inner_comma_rx', '')
            inner_comma_rx = re.compile(inner_comma_rx_str) if inner_comma_rx_str else None

            for i, line in enumerate(f):

                normalized_line = self.normalize_csv_line(line)  # Normalize the line to uppercase and remove whitespace

                # Remove all whitespace from the line
                if any(string in normalized_line for string in search_str) and not is_good_line and not is_footer_line:
                    cleaned_string += self.normalize_csv_line(line)  # Clean the line and add it to the cleaned_csv string
                    is_good_line = True

                elif (
                    (any(string in normalized_line for string in first_row_to_skip_contain) and first_row_to_skip_contain != "" and is_good_line) 
                   or (any(normalized_line.startswith(string) for string in first_row_to_skip_start_with) and first_row_to_skip_start_with != "" and is_good_line)
                ):
                    is_footer_line = True
                    is_good_line = False
                elif is_good_line and not is_footer_line:
                    if inner_comma_rx:
                        cleaned_line = self.clean_csv_string(line)
                    else:
                        cleaned_line = line.strip().replace('\r', '').replace('\n', '')
                    cleaned_string += "\r\n" + cleaned_line
                    cleaned_lines_count_var += 1

            if not is_good_line and not is_footer_line:
                file_check = (f"'{search_str}' not found in file {file_name}")
        return cleaned_string, cleaned_lines_count_var, file_check
 
    def process_all_blocks(self, s: str) -> str:
        """
        Replace commas inside quoted blocks matched by `block_rx` with a placeholder.
        Also collapses multiple spaces inside those blocks.

        Parameters
        ----------
        s : str
            Input CSV line as a raw string.

        Returns
        -------
        str
            Line where inner commas inside matched blocks are replaced with ' $comma$ '.
        """
        def _repl(m: re.Match) -> str:
            quotes, inner = m.group(1), m.group(2)
            inner = inner_comma_rx.sub(' $comma$ ', inner)
            inner = re.sub(r'\s{2,}', ' ', inner)   # compact redundant spaces
            return f'{quotes}{inner}{quotes}'
            
        inner_comma_rx_str = self.file_descriptor.config.params.get('inner_comma_rx', '')
        inner_comma_rx = re.compile(inner_comma_rx_str) if inner_comma_rx_str else None

        block_rx = self.file_descriptor.config.params.get('block_rx', '')

        return block_rx.sub(_repl, s)

    def process_json_block(self, s: str) -> str:
        """
        Replace commas and double quotes only inside JSON-like string blocks (`"{...}"`)
        to avoid splitting CSV fields incorrectly.

        Parameters
        ----------
        s : str
            Input line.

        Returns
        -------
        str
            Line where JSON-block commas are replaced with '$comma$' and quotes with '$quotes$'.
        """
        # Function to replace commas only inside `"{ ... }"`
        def replacer(match):
            content = match.group(0)
            return content.replace(',', '$comma$').replace('"', '$quotes$')  # also remove double quotes inside the JSON block

        pattern = r'"\{.*?\}"'
        return re.sub(pattern, replacer, s)

    def clean_csv_string(self, s: str) -> str:
        """
        Clean a CSV line:
        - strip outer quotes and trailing semicolons
        - protect inner commas/quotes inside JSON or quoted blocks
        - remove remaining double quotes

        Parameters
        ----------
        s : str

        Returns
        -------
        str
        """
        # 1) remove all trailing semicolons
        s = s.strip()
        s = re.sub(r';+$', '', s)
        if s.startswith('"') and s.endswith('"') and len(s) >= 2:
            s = s[1:-1]
        
        s = self.process_json_block(s)  # process the JSON block
        s = self.process_all_blocks(s)  # process all blocks of double quotes
        s = s.replace('"', '')  # remove all double quotes
        #s = process_first_block(s)  # process all blocks of double quotes
        return s

    def normalize_csv_line(self, s: str) -> str:
        """
        Normalize a CSV line for header/footer detection:
        - remove whitespace and punctuation
        - uppercase
        - remove dots, dashes, slashes (and ';' if separator differs)

        Parameters
        ----------
        s : str

        Returns
        -------
        str
        """
        csv_separator = self.file_descriptor.config.params.get('csv_separator', ",")

        s = re.sub(r"\s+", "", s)
        s = s.upper()
        s = s.replace("°","")
        s = s.replace("'","")
        s = s.replace("%","")
        s = s.replace('"','')
        s = s.replace('(','')
        s = s.replace(')','')
        s = s.replace('.','')
        s = s.replace('-','')
        s = s.replace('/','')
        if csv_separator != ';': 
            s = s.replace(';','') 

        return s

