import pandas as pd

class DataAggregator:
    """Collects and combines multiple DataFrames."""

    def __init__(self):
        self.dataframes = []

    def add(self, df):
        self.dataframes.append(df)

    def get_combined_df(self):
        """Return a concatenated DataFrame."""
        schema_cleaned_df = pd.concat(self.dataframes, ignore_index=True)
        schema_cleaned_df = schema_cleaned_df.astype(str)
        schema_cleaned_df = schema_cleaned_df.applymap(self.replace_comma)
        schema_cleaned_df = schema_cleaned_df.applymap(self.replace_quotes)
    
        return schema_cleaned_df
