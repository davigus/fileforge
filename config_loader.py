import json
from jsonschema import validate, ValidationError

class ConfigLoader:
    """Loads and validates the configuration JSON."""

    def __init__(self, config_path: str, schema_path: str = None):
        self.config_path = config_path
        self.schema_path = schema_path
        self.config = None
        self.schema = None

    def load(self):
        """Load and parse the config file."""
        with open(self.config_path) as f:
            self.config = json.load(f)
        if self.schema_path:
            with open(self.schema_path) as f:
                self.schema = json.load(f)

    def validate(self):
        """Validate the configuration against a JSON schema."""
        if self.config is None or self.schema is None:
            raise ValueError("Config and schema must be loaded before validation.")
        try:
            validate(instance=self.config, schema=self.schema)
            print("✅ JSON is valid.")
        except ValidationError as e:
            print("❌ JSON is invalid:")
            print(e.message)
            return False
        
        return True
