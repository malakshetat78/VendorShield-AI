"""Amazon Bedrock provider (Converse API). Off unless AI_PROVIDER=bedrock."""
from __future__ import annotations

import json
import logging

from pydantic import ValidationError

from app.ai.base import AIProvider, AIProviderError, AnalysisOutput, AnalysisRequest, ProviderResult
from app.ai.prompts import SYSTEM_PROMPT, TOOL_NAME, build_user_message, output_schema

log = logging.getLogger("vendorshield.bedrock")

_ERRORS = {
    "AccessDeniedException": ("ai_access_denied", False),
    "ResourceNotFoundException": ("ai_model_not_found", False),
    "ValidationException": ("ai_request_rejected", False),
    "ThrottlingException": ("ai_throttled", True),
    "ServiceQuotaExceededException": ("ai_throttled", True),
    "ModelTimeoutException": ("ai_timeout", True),
    "ModelNotReadyException": ("ai_unavailable", True),
    "ServiceUnavailableException": ("ai_unavailable", True),
    "InternalServerException": ("ai_unavailable", True),
    "ModelErrorException": ("ai_unavailable", True),
}


class BedrockProvider(AIProvider):
    name = "bedrock"
    is_simulated = False

    def __init__(self, model_id: str, region: str, *, max_tokens: int = 8000, connect_timeout: int = 10,
                 read_timeout: int = 120, max_attempts: int = 3, max_input_chars: int = 120_000, client=None) -> None:
        if client is None:
            import boto3
            from botocore.config import Config
            client = boto3.client("bedrock-runtime", region_name=region, config=Config(
                connect_timeout=connect_timeout, read_timeout=read_timeout,
                retries={"max_attempts": max_attempts, "mode": "standard"}))
        self.client, self._model_id = client, model_id
        self.max_tokens, self.max_input_chars = max_tokens, max_input_chars

    @property
    def model_id(self) -> str:
        return self._model_id

    def analyze(self, request: AnalysisRequest) -> ProviderResult:
        message, warnings = build_user_message(request, self.max_input_chars)
        response = self._converse(message, [c.key for c in request.controls])
        return ProviderResult(self._parse(response), self._model_id, warnings)

    def _converse(self, message: str, keys: list[str]) -> dict:
        from botocore.exceptions import (
            BotoCoreError, ClientError, ConnectTimeoutError, NoCredentialsError, ReadTimeoutError,
        )
        try:
            return self.client.converse(
                modelId=self._model_id,
                system=[{"text": SYSTEM_PROMPT}],
                messages=[{"role": "user", "content": [{"text": message}]}],
                inferenceConfig={"maxTokens": self.max_tokens},
                toolConfig={
                    "tools": [{"toolSpec": {"name": TOOL_NAME, "description": "Record the structured assessment.",
                                            "inputSchema": {"json": output_schema(keys)}}}],
                    "toolChoice": {"tool": {"name": TOOL_NAME}},
                })
        except ClientError as exc:
            aws_code = exc.response.get("Error", {}).get("Code", "")
            code, retry = _ERRORS.get(aws_code, ("ai_unavailable", True))
            log.error("Bedrock call failed: %s", aws_code)
            raise AIProviderError(code, aws_code, retry) from exc
        except (ReadTimeoutError, ConnectTimeoutError) as exc:
            raise AIProviderError("ai_timeout", type(exc).__name__, True) from exc
        except NoCredentialsError as exc:
            raise AIProviderError("ai_access_denied", "no AWS credentials") from exc
        except BotoCoreError as exc:
            raise AIProviderError("ai_unavailable", type(exc).__name__, True) from exc

    @staticmethod
    def _parse(response: dict) -> AnalysisOutput:
        stop = response.get("stopReason")
        if stop == "max_tokens":
            raise AIProviderError("ai_output_truncated", "raise BEDROCK_MAX_TOKENS")
        if stop in ("guardrail_intervened", "content_filtered"):
            raise AIProviderError("ai_blocked", stop)
        blocks = response.get("output", {}).get("message", {}).get("content", [])
        payload = next((b["toolUse"]["input"] for b in blocks if "toolUse" in b), None)
        if payload is None:  # some models answer in text even when a tool is forced
            text = "".join(b.get("text", "") for b in blocks)
            start, end = text.find("{"), text.rfind("}")
            try:
                payload = json.loads(text[start:end + 1]) if start >= 0 else None
            except json.JSONDecodeError:
                payload = None
        try:
            return AnalysisOutput.model_validate(payload)
        except ValidationError as exc:
            log.error("Bedrock returned an invalid structure (%d problems)", exc.error_count())
            raise AIProviderError("ai_invalid_response", "schema mismatch", True) from exc
