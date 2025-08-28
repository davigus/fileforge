import time
import pandas as pd
import csv
import os
from pathlib import Path

class OutputWriter:
    """Handles writing final DataFrames to configured outputs."""

    def __init__(self, outputs, dataframes = None):
        self.outputs = outputs
        self.dataframes = dataframes

    def write(self, dataframes):
        """Write the given DataFrame to the defined outputs."""

        self.dataframes = dataframes

        for output in self.outputs:
            
            output_type = output.get('output_type', 'Output Not Specified')
            
            if output_type == "file":
                self.file_manager(output)
            elif output_type == "database":
                print("to do")
            else:
                print(f'output type {output_type} not matched')
        pass

    # ------ files -------    
    def file_manager(self, output):

        
        full_path = Path(output.get("output_file_path", ""))
        file_extension = output.get("output_file_extension", "")
        file_name = output.get("output_file_name", "")
        
        file_name = full_path / f"{file_name}{file_extension}"
        print(f"Output file: {file_name}")

        if os.path.exists(file_name):
            os.remove(file_name)
            print(f"Existing file {file_name} removed.")

        match file_extension:
            case ".csv":
                self.dataframes_to_csv(file_name)
            case _:
                print('file extension not matched')

    # ------ csv -------    
    def dataframes_to_csv(self, file_name = ''):
        """
        Export one or more DataFrames to CSV using retry logic.

        Parameters
        ----------
        dataframes : list[pandas.DataFrame], optional
        file_names : list[str | Path], optional
        """
        print("Export data to csv files...")
        if not self.dataframes:
            return

        file_names = [file_name] #f"{file_name}_logs", f"{file_name}_errors" --> quando li gestirò

        for dataframe, file_name in zip(self.dataframes, file_names):
            print(f"----> {file_name}")
            self.df_to_csv_retries(dataframe, file_name)

    def df_to_csv_retries(self, df, output_file_name, retries=5, delay=0.2):
        """
        Write a DataFrame to CSV with small retry logic for transient PermissionError.

        Parameters
        ----------
        df : pandas.DataFrame
        output_file_name : str | Path
        retries : int
        delay : float
        """
        for attempt in range(retries):
            try:
                df.to_csv(output_file_name, index=False, header=True, mode='a', quoting=csv.QUOTE_MINIMAL)
                return
            except PermissionError as e:
                if attempt < retries - 1:
                    time.sleep(delay)
                else:
                    raise e
 
    # ------ parquet -------    
    def dataframes_to_parquet(self, file_name = ''):
        """
        Export one or more DataFrames to parquet using retry logic.
        
        Parameters
        ----------
        dataframes : list[pandas.DataFrame], optional
        file_names : list[str | Path], optional
        """
        print("Export data to parquet files...")
        if not self.dataframes:
            return

        file_names = [file_name] #f"{file_name}_logs", f"{file_name}_errors" --> TODO 

        for dataframe, file_name in zip(self.dataframes, file_names):
            print(f"----> {file_name}")            
            dataframe.to_parquet(file_name, engine="pyarrow", index=False)