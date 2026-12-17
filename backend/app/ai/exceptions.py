class AIServiceError(Exception):
    pass


class AIConfigurationError(AIServiceError):
    pass


class InvalidAudioError(AIServiceError):
    pass


class AIProviderError(AIServiceError):
    pass


class AIProviderTimeoutError(AIProviderError):
    pass
