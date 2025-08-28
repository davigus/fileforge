
from config_loader import ConfigLoader
from input_scanner import InputScanner
from transformer import FileTransformer
from aggregator import DataAggregator
from writer import OutputWriter
from strategy import ProcessingStrategyManager
from pathlib import Path

class Orchestrator:
    """Coordinates the ETL pipeline execution."""

    def __init__(self, config_path: str, schema_path: str = None):
        self.config_path = config_path
        self.schema_path = schema_path
        self.config_loader = ConfigLoader(config_path, schema_path)
        self.config = None
        self.schema = None
        self.transformations = None
        self.filters = None
        self.outputs = None
        self.input_files = []
        self.strategy = None
        self.transformer = None
        self.aggregator = DataAggregator()
        self.output_writer = None
        self.is_valid_json = None

    def load_configuration(self):
        self.config_loader.load()
        self.config = self.config_loader.config
        self.schema = self.config_loader.config.get('schema', [])
        self.schema_mapping = {item["normalized_column_name"]: item["standard_column_name"]
            for item in self.schema if item.get("normalized_column_name") and item.get("standard_column_name")
            }
        self.transformations = self.config.get("transformations", [])
        self.filters = self.config.get("filter_groups", [])
        self.outputs = self.config.get("outputs", [])
        self.is_valid_json = self.config_loader.validate()

    def discover_input_files(self):
        scanner = InputScanner(self.config)
        self.input_files = scanner.scan()

    def select_processing_strategy(self):
        strategy_manager = ProcessingStrategyManager()
        self.strategy = strategy_manager.choose_strategy(self.input_files)
        print(f"Selected processing strategy: {self.strategy}")

    def process_all_files(self):
        self.transformer = FileTransformer(self.schema_mapping, self.transformations, self.filters)
        self.output_writer = OutputWriter(self.outputs)

        if self.strategy == "bulk":
            for file in self.input_files:
                file_name = (Path(file.path)).name
                print(f"--> Processing file: {file_name}")
                self.transformer.file_descriptor = file
                df, log_rows, error_rows = self.transformer.load()
                print(f"--> Rows in file: {file_name}: {len(df)}")
                self.aggregator.add(df)
            combined_df = self.aggregator.get_combined_df()
            self.transformer.apply_transformations(combined_df)
            final_df = self.transformer.apply_filters_and_merge_groups()
            self.output_writer.write([final_df])

        elif self.strategy == "stream":
            for file in self.input_files:
                file_name = (Path(file.path)).name
                print(f"--> Processing file: {file_name}")
                self.transformer.file_descriptor = file
                df, log_rows, error_rows = self.transformer.load(file)
                print(f"--> Rows in file: {file_name}: {len(df)}")
                self.aggregator.add(df)
                combined_df = self.aggregator.get_combined_df()
                self.transformer.apply_transformations(combined_df)
                final_df = self.transformer.apply_filters_and_merge_groups()
                self.output_writer.write([final_df])

        elif self.strategy == "threaded":
            from concurrent.futures import ThreadPoolExecutor
            def process(file):
                transformer = FileTransformer(self.schema_mapping, self.transformations)
                transformer.file_descriptor = file
                return transformer.load()

            with ThreadPoolExecutor(max_workers=8) as executor:
                results = list(executor.map(process, file))
                for df, log_rows, error_rows in results:
                    self.aggregator.add(df)
            combined_df = self.aggregator.get_combined_df()
            self.transformer.apply_transformations(combined_df)
            final_df = self.transformer.apply_filters_and_merge_groups()
            self.output_writer.write([final_df])

        else:
            raise ValueError("Unknown processing strategy")

    def run(self):
        self.load_configuration()

        if not self.is_valid_json:
            print("Config JSON is not valid, please check it")
            return False

        self.discover_input_files()
        self.select_processing_strategy()
        self.process_all_files()
