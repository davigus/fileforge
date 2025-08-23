class ProcessingStrategyManager:
    """
    Chooses the processing strategy based on the number and size of input files.
    """
    def choose_strategy(self, file_descriptors):
        """
        Selects a strategy: 'stream', 'threaded', or 'bulk'.
        - If total size > 1024 MB: 'stream'
        - If file count > 200: 'threaded'
        - Else: 'bulk'
        """
        total_files = len(file_descriptors)
        total_size_bytes = sum(descriptor.size for descriptor in file_descriptors)
        total_size_mb = total_size_bytes / (1024 * 1024)
        if total_size_mb > 1024:
            return "stream"
        elif total_files > 200:
            return "threaded"
        else:
            return "bulk"