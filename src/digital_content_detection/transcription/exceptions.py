class TranscriptionError(RuntimeError):
    def __init__(self, code: str, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class ConfigurationError(TranscriptionError):
    pass


class ProviderError(TranscriptionError):
    pass


class TimestampError(TranscriptionError):
    pass
