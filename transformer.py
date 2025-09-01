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

    def __init__(self, schema, transformations, filter_group):
        self.schema = schema
        self.transformations = transformations
        self.filter_group = filter_group
        self.file_descriptor = None
        self.date_formats =  [    '%d/%m/%Y'
                            ,'%d-%m-%Y'
                            ,'%Y-%m-%d'
                            ,'%d-%m-%y'
                            ,'%Y%m%d'
                            ,'%m/%d/%Y'
                            ,'%Y-%m-%d %H:%M:%S'
                            ,'%Y/%m/%d %H:%M:%S'
                            ,'%d/%m/%Y %H:%M:%S'
                            ,'%d/%m/%Y %H:%M'
                            ,'%d/%m/%y'
                            ,'%Y/%m/%d'
                            ,'%m/%d/%y'
                            ,'%Y-%m-%d %H:%M'
                            ,'%d-%b-%Y'
                            ,'%b %d, %Y'
                            ,"%d-%b-%y"
                            ,'%Y-%m-%dT%H:%M:%S'
                            ,'%b %d, %Y %H:%M:%S'
                            ,'%Y/%m/%d %H:%M:%S %z'
                            ,'%m/%d/%Y %I:%M:%S %p'
                            ,'%m/%d/%Y %H:%M:%S'
                            ,'%Y-%m-%d %H:%M:%S.%f'
                            ,'%d-%m-%y %H:%M'
                            ,'%m-%d-%y %H:%M'
                        ]
        self.final_df = None
        self.filters = []
        self.duplicated_df_for_filtering = pd.DataFrame()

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
        df_file['modified_date'] = self.file_descriptor.modified_date

        schema_cols = list(dict.fromkeys(self.schema.values()))
        df_file = df_file.reindex(columns=schema_cols)

        # log
        log_row = {
            'file_name': file_name,
            'file_path': folder_path,
            'modified_date': self.file_descriptor.modified_date,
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
        """Apply transformations to a dataframe
        Parameters
        ----------
        df : Dataframe | Dataframe to transform
        """
        self.final_df = df

        print("----> Transforming...")

        for transformation in self.transformations:
            is_active = transformation.get('is_active', False)

            if not is_active:
                continue

            transformation_name = transformation.get('type', '')

            match transformation_name:
                case "parse_numbers":
                    self.parse_numbers(transformation)
                    print(f"----> Dataframe transformed, {len(self.final_df)} rows")
                case "parse_dates":
                    self.try_parse_date_column_groupwise(transformation)
                    print(f"----> Dataframe transformed, {len(self.final_df)} rows")
                case "replace_null_values":
                    self.replace_null_values_in_df(transformation)
                    print(f"----> Dataframe transformed, {len(self.final_df)} rows")
                case "remove_null_or_blank_rows":
                    self.remove_null_or_blank_rows(transformation)
                    print(f"----> Dataframe transformed, {len(self.final_df)} rows")
                case "remove_duplicates":
                    self.remove_duplicates(transformation)
                    print(f"----> Dataframe transformed, {len(self.final_df)} rows")
                case "remove_timezone_in_date_columns":
                    self.remove_timezone_from_date_columns(transformation)
                    print(f"----> Dataframe transformed, {len(self.final_df)} rows")
                case "split_column":
                    self.split_columns_orchestrator(transformation)
                    print(f"----> Dataframe transformed, {len(self.final_df)} rows")
                case "drop_columns":
                    self.drop_columns(transformation)
                    print(f"----> Dataframe transformed, {len(self.final_df)} rows")
                case "get_newest_value_order_by_column":
                    self.get_newest_value_order_by_column(transformation)
                    print(f"----> Dataframe transformed, {len(self.final_df)} rows")
                case _:
                    print("Tranformation not set")
        
        print(f"----> End of transformations, {len(self.final_df)} rows")

    def apply_filters_and_merge_groups(self):
        """
        Apply multiple sets of filters (groups) to `final_df`, then merge results (union).
        """
        print("----> Filtering...")

        if self.filter_group is None or len(self.filter_group) == 0:
            print("----> No filter groups defined, skipping filtering step.")
            return self.final_df
        
        dfs = []
        for group in self.filter_group:
            self.duplicated_df_for_filtering = self.final_df.copy()
            print(f"----> Applying filter: {group}")

            for f in group["filters"]:    
                self.add_filter(f["column"], f["filter_type"], f["value"])

            self.apply_filters(logic=group.get("logic", "and"))
            result = self.duplicated_df_for_filtering

            print(f"----> Filtered group produced {len(result)} rows")

            # keep only non-empty results
            if result is not None and not result.empty:
                dfs.append(result)

            # reset working copy for next group
            self.duplicated_df_for_filtering = pd.DataFrame()

        if dfs:
            # union of all matched groups
            self.final_df = pd.concat(dfs, ignore_index=True, sort=False)
            self.final_df = self.final_df.drop_duplicates(ignore_index=True)
        else:
            # no group matched -> return an empty DF with same columns
            self.final_df = self.final_df.iloc[0:0].copy()
            # print("Warning: no filter groups produced rows.")

        self.reset_filters()
        return self.final_df

    def read_files_with_bad_lines(self):
        """
        Load a CSV/XLSX as cleaned CSV string and then into a DataFrame.
        Collect badly-formed lines (wrong number of columns) into a list.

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
        csv_separator = self.file_descriptor.config.get('csv_separator', ",")
        quoting_csv = int(self.file_descriptor.config.get('quoting_csv', 3))

        if str(full_file_name).lower().endswith('csv'):
            cleaned_file, cleaned_lines_count_var, file_check = self.normalize_csv_file(full_file_name)
        
        elif str(full_file_name).lower().endswith('xlsx'):
            cleaned_file, cleaned_lines_count_var, file_check = self.normalize_xlsx_file(full_file_name)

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

    def check_difference_string_list(self, firstStringList, secondStringList):
        """
        Compare two collections (as sets) and return extras/missings relative to each other.

        Parameters
        ----------
        firstStringList : Iterable[str]
        secondStringList : Iterable[str]

        Returns
        -------
        tuple[list[str], list[str]]
            (extra_in_first, missing_in_first) with whitespace-trimmed items.
        """
        cleanedfirstStringList = [col.strip() for col in firstStringList if col is not None] 
        cleanedsecondStringList = [col.strip() for col in secondStringList]

        setfirstStringList = set(cleanedfirstStringList)
        setExtraColumns = set(cleanedsecondStringList)

        extraColumnsList = list(setfirstStringList - setExtraColumns)
        missingColumnsList = list(setExtraColumns - setfirstStringList)

        return extraColumnsList, missingColumnsList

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
            search_str = self.file_descriptor.config.get('first_row_search_str', [])
            first_row_to_skip_contain = self.file_descriptor.config.get('first_row_to_skip_contain', [])
            first_row_to_skip_start_with = self.file_descriptor.config.get('first_row_to_skip_start_with', [])
            inner_comma_rx_str = self.file_descriptor.config.get('inner_comma_rx', '')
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
            
        inner_comma_rx_str = self.file_descriptor.config.get('inner_comma_rx', '') # (?<=[^"\s])\s*,\s*(?=[^"\s"]?)
        inner_comma_rx = re.compile(inner_comma_rx_str) if inner_comma_rx_str else None

        block_rx = self.file_descriptor.config.get('block_rx', '') # params['block_rx'] = re.compile(r'("{1,})(.*?)(\1)', re.DOTALL)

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
        csv_separator = self.file_descriptor.config.get('csv_separator', ",")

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

# ------ xlsx -------

    def normalize_xlsx_file(self, file_name: str) -> str:
        """
        Read an XLSX file with openpyxl, pick the configured sheet (with normalized name matching),
        detect the first data header row, skip configured footer/extra headers, and
        emit a cleaned CSV-like string (with protected commas).

        Parameters
        ----------
        file_name : str

        Returns
        -------
        tuple[str, int, str]
            (cleaned_csv_text, cleaned_lines_count, file_check_message_if_any)
        """

        def normalize_sheet_name(name):
            return re.sub(r'[^A-Z0-9]', '', name.upper())
        
        sheet_name = normalize_sheet_name(self.file_descriptor.config.get('xlsx_sheet_name', ''))
        search_str = self.file_descriptor.config.get('first_row_search_str', [])
        
        wb = load_workbook(filename=file_name, read_only=True)
        normalized_sheets = {normalize_sheet_name(name): name for name in wb.sheetnames}

        if sheet_name == '':
            actual_sheet_name = wb.sheetnames[0]
        else:
            actual_sheet_name = normalized_sheets.get(normalize_sheet_name(sheet_name))
            if actual_sheet_name is None:
                raise ValueError(f"Sheet '{sheet_name}' not found")

        ws = wb[actual_sheet_name]
       
        is_good_line = False 
        is_footer_line = False
        csv_lines = []
        cleaned_string = ""  # Initialize cleaned_string to an empty string
        cleaned_lines_count_var = 0  # Initialize cleaned_lines_count_var to 0

        file_check = ""
        first_row_to_skip_contain = self.file_descriptor.config.get('first_row_to_skip_contain', [])
        first_row_to_skip_start_with = self.file_descriptor.config.get('first_row_to_skip_start_with', [])
        
        for row in ws.iter_rows(values_only=True):
            
            normalized_line = [self.normalize_xlsx_cell(cell) for cell in row]
            normalized_csv_line = ','.join(normalized_line)  # Clean the line and add it to the cleaned_csv string

            # Remove all whitespace from the line
            if any(string in normalized_line for string in search_str) and not is_good_line and not is_footer_line:
                csv_lines.append(normalized_csv_line)
                is_good_line = True

            elif (
                    (any(string in normalized_csv_line for string in first_row_to_skip_contain) and first_row_to_skip_contain != "" and is_good_line) 
                   or (any(normalized_csv_line.startswith(string) for string in first_row_to_skip_start_with) and first_row_to_skip_start_with != "" and is_good_line)
            ):
                is_footer_line = True
                is_good_line = False

            elif is_good_line and not is_footer_line:
                csv_line = ','.join([self.clean_xlsx_cell(cell) for cell in row])
                csv_lines.append(csv_line)
                cleaned_lines_count_var += 1

        if not is_good_line and not is_footer_line:
            file_check = (f"'{search_str}' not found in file {file_name}")

        cleaned_string = '\n'.join(csv_lines)

        return cleaned_string, cleaned_lines_count_var, file_check
    
    def normalize_xlsx_cell(self, cell):
        """
        Normalize XLSX cell for comparison/header detection (uppercase, strip punctuation/whitespace).

        Parameters
        ----------
        cell : Any

        Returns
        -------
        str
        """
        if cell is None:
            return ''
        val = str(cell).upper().strip()
        val = val.replace("°", "")
        val = val.replace("'", "")
        val = val.replace("%", "")
        val = val.replace('"', "")
        val = val.replace("(", "")
        val = val.replace(")", "")
        val = val.replace(";", "")
        val = val.replace(".", "")
        val = val.replace(",", "")
        val = val.replace(" ", "")
        val = val.replace('\r', "")
        val = val.replace('\n', "")
        val = val.replace('_', '')
        val = val.replace('-','')
        val = val.replace('/','')

        return val
    
    def clean_xlsx_cell(self, cell):
        """
        Clean XLSX cell for CSV emission:
        - strip
        - protect commas with '$comma$'
        - remove CR/LF

        Parameters
        ----------
        cell : Any

        Returns
        -------
        str
        """
        if cell is None:
            return ''
        
        val = (str(cell)).strip()
        val = val.replace(",", '$comma$')
        val = val.replace('\r', '')
        val = val.replace('\n', '')
        
        return val
 

# ------ transformations -------

    def try_parse_date_column_groupwise(self, transformation_rules):
        """
        For each date column, detect a single date format per group (grouped by `group_column`)
        that validates all non-null values. If found, parse using that format; otherwise
        fall back to `safe_date_parser`. Output is always formatted as '%Y-%m-%d %H:%M:%S'.

        Parameters
        ----------
        transformation_rules obj | transformation params (columns to cast, columns used for grouping: usually filename)
        """

        def detect_format(series: pd.Series) -> str | None:
            values = series.dropna().astype(str).str.strip()
            values = values[values != ""]
            for fmt in self.date_formats:
                try:
                    _ = values.apply(lambda x: datetime.strptime(x, fmt))
                    return fmt
                except Exception:
                    continue
            return None

        def parse_group(group: pd.DataFrame) -> pd.DataFrame:
            fmt = detect_format(group[date_column])
            if fmt:
                group[date_column] = pd.to_datetime(group[date_column], format=fmt, errors='coerce').dt.strftime('%Y-%m-%d %H:%M:%S')
            else:
                group[date_column] = group[date_column].apply(self.safe_date_parser)
            return group
        
        date_columns = transformation_rules.get('date_columns', [])
        group_column = transformation_rules.get('group_column', '')

        print("----> Parsing date columns groupwise...")
        for date_column in date_columns:
            self.final_df = self.final_df.copy()
            self.final_df = self.final_df.groupby(group_column, group_keys=False).apply(parse_group).reset_index(drop=True)

    def safe_date_parser(self, x):
        """
        Parse a value or a sequence of values trying multiple known date formats.

        Parameters
        ----------
        x : Any
            Single value or sequence (list/Series/ndarray).

        Returns
        -------
        str | list[str] | None
            ISO-like 'YYYY-mm-dd HH:MM:SS' if parseable, otherwise None. For sequences, a list.
        """
        if isinstance(x, (list, pd.Series, np.ndarray)):
            return [self.try_formats(str(val)) for val in x]
        else:
            return self.try_formats(x)

    def try_formats(self, val):
        """
        Try to parse a single string using the configured `date_formats`.

        Parameters
        ----------
        val : Any

        Returns
        -------
        str | None
            Formatted date 'YYYY-mm-dd HH:MM:SS' or None if not parseable / considered null-like.
        """
        val = str(val)
        date_formats = self.date_formats

        if (val is None or 
            val.strip() == "" or 
            val.strip().upper() in ["N/A", "NA","NULL"]):
            return None  # keep original value (can also return np.nan or "")
        
        for fmt in date_formats:  # add more as needed
            try:
                dt = datetime.strptime(val, fmt)
                return dt.strftime('%Y-%m-%d %H:%M:%S')
            except ValueError:
                continue

        return None  # If parsing fails, keep original

    def remove_timezone_from_date_columns(self, date_columns: list[str]):
        """
        Remove timezone information from string date columns by stripping
        any trailing '+...' or '-...' suffixes.

        Parameters
        ----------
        date_columns : list[str]
        """
        print("----> Remove timezone information from date columns...")
        tz_rx = re.compile(r'([+-]\d{2}:\d{2}|Z)$')
        for col in date_columns:
            if col in self.final_df.columns:          
                self.final_df[col] = self.final_df[col].apply(lambda x: tz_rx.sub('', x).strip() if isinstance(x, str) else x)

    def replace_null_values(self, val):
        """
        Normalize null-like values to Python None.

        Parameters
        ----------
        val : Any

        Returns
        -------
        Any
            None for NA-like strings/NaN/NaT, otherwise original value.
        """
        if pd.isna(val):
            return None
        elif isinstance(val, str) and val.strip().upper() in ["N/A", "NA", "NULL", "NaT", "nan", "NAN"]:
            return None
        return val
    
    def replace_null_values_in_df(self, transformation_rules):
        """
        Apply `replace_null_values` to the whole DataFrame or only selected columns.

        Parameters
        ----------
        transformation_rules obj | transformation params (columns to replace)
            If provided, only these columns are normalized.
        """
        print('----> Replace null values...')
        columns = transformation_rules.get('columns', [])
        if columns:
            for column in columns:
                if column in self.final_df.columns:
                    self.final_df[column] = self.final_df[column].apply(self.replace_null_values)
        else:
            self.final_df = self.final_df.applymap(self.replace_null_values) 

    def safe_number_parser(self, s: str) -> str:
        """
        Normalize a numeric string handling EU/US decimal and thousand separators.

        Parameters
        ----------
        s : str
            Number as text (may contain '.' and/or ',').

        Returns
        -------
        str
            A canonical numeric string using '.' as decimal separator and no thousands.
        """
        s = s.strip().replace(' ','')
        
        # Case: contains both '.' and ','
        if '.' in s and ',' in s:
            if s.rfind('.') > s.rfind(','):
                # dot is decimal, comma is thousand → US format
                normalized = s.replace(',', '')
            else:
                # comma is decimal, dot is thousand → EU format
                normalized = s.replace('.', '').replace(',', '.')
        elif ',' in s:
            # Could be EU format without thousands
            normalized = s.replace(',', '.')
        else:
            # Either plain integer or US decimal
            normalized = s
        
        return normalized

    def parse_numbers(self, transformation_rules):
        """
        Normalize numeric columns using `safe_number_parser`.

        Parameters
        ----------
        transformation_rules obj | transformation params (number_columns to parse)
            If provided, only these columns are normalized.
        """
        print("----> Parse numbers...")
        number_columns = transformation_rules.get('number_columns', [])
        for number_column in number_columns:
            self.final_df[number_column] = self.final_df[number_column].apply(self.safe_number_parser)

    def remove_null_or_blank_rows(self, transformation_rules):
        """
        Remove rows with all-null/all-blank values or (if columns specified) null/blank in those columns.

        Parameters
        ----------
        transformation_rules obj | transformation params (columns to check)
            If provided, only these columns are checked.
        """
        print("----> Removing null or blank rows...")
        columns = transformation_rules.get('columns', [])
        if not columns: 
            self.final_df = self.final_df[~((self.final_df.isnull() | self.final_df.eq('')).all(axis=1))]
        else: 
            for column in columns:
                self.final_df = self.final_df[self.final_df[column].notnull()]
                self.final_df = self.final_df[self.final_df[column] != '']
        
    def remove_duplicates(self, transformation_rules):
        """
        Drop duplicate rows globally or using a subset of columns.

        Parameters
        ----------
        transformation_rules obj | transformation params (columns to check)
            If provided, only these columns are checked.
        """
        print("----> Removing duplicates...")
        columns = transformation_rules.get('columns', [])
        if not columns:
            self.final_df.drop_duplicates(inplace=True)
        else:
            self.final_df.drop_duplicates(subset=columns, inplace=True)

    def split_columns_orchestrator(self, transformation_rules):
        """
        Choose the split type based on method param in transformation_rules
        Parameters
        ----------
        transformation_rules obj | transformation params (method, column to split, chars or pattern used to split)
        """
        method = transformation_rules.get('method', '')
        if method == 'pattern':
            self.split_columns_by_pattern(transformation_rules)
        elif method == 'character':
            self.split_columns_by_characters(transformation_rules)

    def split_columns_by_pattern(self, transformation_rules):
        """
        Split text columns using a regex capture pattern into two parts.
        The second part replaces the original column; the second helper column is dropped.

        Parameters
        ----------
        transformation rules obj | transformation params(
                                        columns : list[str]
                                        pattern : str
                                            Regex with two capturing groups.
                                        first_column : str
                                        second_column : str
                                        )
        """
        print("----> Splitting columns by pattern...")
        columns = transformation_rules.get('target_columns', [])
        first_column = transformation_rules.get('first_columns_name', 'col1')
        second_column = transformation_rules.get('second_columns_name', 'col2')
        pattern = transformation_rules.get('pattern', '')

        for col in columns:
            if col in self.final_df.columns:                 
                self.final_df[[f"_{first_column}", f"_{second_column}"]] = self.final_df[col].str.extract(pattern)
                self.final_df[col] = self.final_df[second_column].combine_first(self.final_df[col])

                if first_column in self.final_df.columns:
                    self.final_df[first_column] = self.final_df[f"_{first_column}"].combine_first(self.final_df[first_column])
                else:
                    self.final_df[first_column] = self.final_df[f"_{first_column}"]
                if second_column in self.final_df.columns:
                    self.final_df[second_column] = self.final_df[f"_{second_column}"].combine_first(self.final_df[second_column])
                else:
                    self.final_df[second_column] = self.final_df[f"_{second_column}"]

                self.final_df.drop(f"_{first_column}", axis=1, inplace=True)
                self.final_df.drop(f"_{second_column}", axis=1, inplace=True)
                
    def split_columns_by_characters(self, transformation_rules):
        """
        Split text columns on the first occurrence of `split_char` into two new columns,
        then drop the original column.

        Parameters
        ----------
        transformation rules obj | transformation params(
                        columns : list[str]
                        split_char : str
                        first_column : str
                        second_column : str
                        )
        """
        print("----> Splitting columns by characters...")
        columns = transformation_rules.get('target_columns', [])
        first_column = transformation_rules.get('first_columns_name', 'col1')
        second_column = transformation_rules.get('second_columns_name', 'col2')
        split_char = transformation_rules.get('split_char', '--')
        for col in columns:
            if col in self.final_df.columns:
                split_cols = self.final_df[col].str.split(split_char, n=1, expand=True)
                self.final_df[first_column] = split_cols[0]
                self.final_df[second_column] = split_cols[1] if 1 in split_cols.columns else None

    def drop_columns(self, transformation_rules):
        """
        Drop the provided list of columns if they exist in `final_df`.

        Parameters
        ----------
        transformation rules obj | transformation params(unnecessary columns to drop)
        """
        print("----> Dropping unnecessary columns...")
        columns = transformation_rules.get('columns', [])
        for col in columns:
            if col in self.final_df.columns:
                self.final_df.drop(columns=[col], inplace=True)

    def get_newest_value_order_by_column(self, transformation_rules):
        """
        For duplicated keys (`duplicated_columns`), keep the row with the newest `ordered_column`
        by sorting descending and dropping duplicates.

        Parameters
        ----------
        transformation rules obj | transformation params(
                            duplicated_columns : list[str]
                            ordered_column : str
                        )
        Returns
        -------
        pandas.DataFrame
            Deduplicated DataFrame without the ordering column.
        """
        print("----> Getting newest value by column...")
        ordered_column = transformation_rules.get('ordered_column', '')
        duplicated_columns = transformation_rules.get('duplicated_columns', [])

        self.final_df = self.final_df.sort_values(by=ordered_column, ascending=False)
        self.final_df = self.final_df.drop_duplicates(subset=duplicated_columns, keep='first')
        self.final_df = self.final_df.drop(columns=ordered_column)

# ------ filters -------

    def reset_filters(self):
        """Clear the internal list of pending filters."""
        self.filters = []

    def add_filter(self, column: str, filter_type: str, value):
        """
        Queue a filter condition to be applied via `apply_filters`.

        Parameters
        ----------
        column : str
        filter_type : str
            One of: contains, not_contains, startswith, not_startswith, endswith, not_endswith,
            equals, not_equals, isin, not_isin.
        value : Any
            A string or an iterable of strings (for isin/not_isin).
        """
        self.filters.append((column, filter_type, value))

    def apply_filters(self, logic: str = "or"):
        """
        Apply all queued filters to the internal `duplicated_df_for_filtering` DataFrame.

        Parameters
        ----------
        logic : str
            'or' to combine conditions with OR, 'and' to combine with AND.

        Notes
        -----
        - Columns are coerced to lowercase strings before comparison.
        - Resets the filter queue after application.
        """
        if not self.filters:
            return 

        conditions = []
        for column, filter_type, value in self.filters:
            series = self.duplicated_df_for_filtering[column].astype(str).str.lower()

            if filter_type == "contains":
                cond = series.str.contains(str(value).lower(), na=False)
            elif filter_type == "not_contains":
                cond = ~series.str.contains(str(value).lower(), na=False)
            elif filter_type == "startswith":
                cond = series.str.startswith(str(value).lower(), na=False)
            elif filter_type == "not_startswith":
                cond = ~series.str.startswith(str(value).lower(), na=False)
            elif filter_type == "endswith":
                cond = series.str.endswith(str(value).lower(), na=False)
            elif filter_type == "not_endswith":
                cond = ~series.str.endswith(str(value).lower(), na=False)
            elif filter_type == "equals":
                cond = series == str(value).lower()
            elif filter_type == "not_equals":
                cond = series != str(value).lower()
            elif filter_type == "isin":
                cond = series.isin([str(v).lower() for v in value])
            elif filter_type == "not_isin":
                cond = ~series.isin([str(v).lower() for v in value])
            else:
                raise ValueError(f"Unsupported filter type: {filter_type}")

            conditions.append(cond)

        if logic == "or":
            final_cond = conditions[0]
            for cond in conditions[1:]:
                final_cond |= cond
        elif logic == "and":
            final_cond = conditions[0]
            for cond in conditions[1:]:
                final_cond &= cond
        else:
            raise ValueError("logic must be 'or' or 'and'")

        self.duplicated_df_for_filtering = self.duplicated_df_for_filtering[final_cond].reset_index(drop=True)
        self.reset_filters()



