import os
from datetime import datetime

class InputFileDescriptor:
    """Holds metadata for an input file."""

    def __init__(self, path, config):
        self.path = path
        self.config = config
        self.size = round(os.path.getsize(path) / 1_048_576, 3)
        self.modified_date = datetime.fromtimestamp(os.path.getmtime(path))


class InputScanner:
    def __init__(self, config):
        self.config = config

    def scan(self):
        all_files = []
        for input_cfg in self.config['inputs']:
            folder_path = input_cfg['folder_path']
            extensions = input_cfg.get('extensions', [])
            include_subfolders = input_cfg.get('include_subfolders', False)
            file_filters = input_cfg.get('file_filters', [])
            subfolders_to_include = input_cfg.get('subfolders_to_include', [])
            include_root_folder = input_cfg.get('include_root_folder', False)

            # Determine which subfolders to scan
            subfolders = []
            if include_subfolders:
                for root, dirs, files in os.walk(folder_path):
                    # If subfolders_to_include is specified, filter dirs
                    if subfolders_to_include:
                        dirs[:] = [d for d in dirs if d in subfolders_to_include]
                    for file in files:
                        # Check extension
                        if extensions and not any(file.endswith(ext) for ext in extensions):
                            continue
                        # Apply file filters
                        if not self._apply_file_filters(file, file_filters):
                            continue
                        full_path = os.path.join(root, file)
                        all_files.append(full_path)
            else:
                # Only scan specified subfolders in subfolders_to_include and/or root folder
                if include_root_folder:
                    try:
                        for file in os.listdir(folder_path):
                            full_path = os.path.join(folder_path, file)
                            if os.path.isfile(full_path):
                                # Check extension
                                if extensions and not any(file.endswith(ext) for ext in extensions):
                                    continue
                                # Apply file filters
                                if not self._apply_file_filters(file, file_filters):
                                    continue
                                all_files.append(full_path)
                    except FileNotFoundError:
                        pass
                for subfolder in subfolders_to_include:
                    subfolder_path = os.path.join(folder_path, subfolder)
                    if os.path.isdir(subfolder_path):
                        try:
                            for file in os.listdir(subfolder_path):
                                full_path = os.path.join(subfolder_path, file)
                                if os.path.isfile(full_path):
                                    # Check extension
                                    if extensions and not any(file.endswith(ext) for ext in extensions):
                                        continue
                                    # Apply file filters
                                    if not self._apply_file_filters(file, file_filters):
                                        continue
                                    all_files.append(full_path)
                        except FileNotFoundError:
                            pass
        descriptors = [InputFileDescriptor(path, input_cfg) for path in all_files]
        return descriptors

    def _apply_file_filters(self, file_name, filters):
        for f in filters:
            field = f.get('field')
            filter_type = f.get('filter_type')
            value = f.get('value')
            if field != 'file_name':
                continue
            if filter_type == 'contains':
                if value not in file_name:
                    return False
            elif filter_type == 'not_contains':
                if value in file_name:
                    return False
        return True