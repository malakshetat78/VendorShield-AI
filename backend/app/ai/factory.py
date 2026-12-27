from functools import lru_cache

from app.ai.base import AIProvider
from app.core.config import get_settings


@lru_cache
def get_ai_provider() -> AIProvider:
    s = get_settings()
    if s.ai_provider == "bedrock":
        from app.ai.bedrock import BedrockProvider
        return BedrockProvider(
            s.bedrock_model_id, s.aws_region, max_tokens=s.bedrock_max_tokens,
            connect_timeout=s.bedrock_connect_timeout, read_timeout=s.bedrock_read_timeout,
            max_attempts=s.bedrock_max_attempts, max_input_chars=s.ai_max_input_chars)
    from app.ai.mock import MockProvider
    return MockProvider()
