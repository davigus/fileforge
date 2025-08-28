
from orchestrator import Orchestrator
import os

def get_config_files(config_dir: str, extension: str = ".json"):
    """Return list of config file paths in the given directory."""
    return [
        os.path.join(config_dir, f)
        for f in os.listdir(config_dir)
        if f.endswith(extension) and not f.__contains__("schema")
    ]

def main():
    config_directory = "./configs"
    config_files = get_config_files(config_directory)

    schema_path = os.path.join(config_directory, "schema.json")

    if not config_files:
        print("No configuration files found.")
        return

    for config_path in config_files:
        print(f"Running pipeline for config: {config_path}")
        try:
            orchestrator = Orchestrator(config_path, schema_path)
            orchestrator.run()
        except Exception as e:
            print(f"Failed to process {config_path}: {e}")

if __name__ == "__main__":
    main()
