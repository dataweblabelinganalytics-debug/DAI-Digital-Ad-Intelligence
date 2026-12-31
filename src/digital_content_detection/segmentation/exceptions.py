class SegmentationError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class SegmentationConfigurationError(SegmentationError):
    pass


class IncompatibleTranscriptError(SegmentationError):
    pass


class SemanticModelError(SegmentationError):
    pass
