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
        schema_cleaned_df = schema_cleaned_df.map(self.replace_comma)
        schema_cleaned_df = schema_cleaned_df.map(self.replace_quotes)
    
        return schema_cleaned_df


    def replace_comma(self, val):
        """
        Replace inner placeholder '$comma$' with a literal comma.

        Parameters
        ----------
        val : Any

        Returns
        -------
        Any
        """
        return val.replace('$comma$', ',') if isinstance(val, str) and '$comma$' in val else val
    

    def replace_quotes(self, val):
        """
        Replace inner placeholder '$quotes$' back to a literal double quote.

        Parameters
        ----------
        val : Any

        Returns
        -------
        Any
        """
        return val.replace('$quotes$', '"') if isinstance(val, str) and '$quotes$' in val else val