"""Checks S3, Bedrock and the IAM limits with the application's own code:  python -m scripts.check_aws"""
from __future__ import annotations

import sys
import uuid

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.ai.base import AIProviderError, AnalysisRequest, ControlInput, DocumentInput, QuestionInput
from app.ai.factory import get_ai_provider
from app.core.config import get_settings
from app.storage.base import StorageError
from app.storage.factory import get_storage

ok = True


def show(good: bool, name: str, note: str) -> None:
    global ok
    ok = ok and good
    print(f"[{'OK' if good else 'FAILED'}] {name}: {note}")


s = get_settings()
key = f"healthcheck/{uuid.uuid4().hex}.pdf"
try:
    store = get_storage()
    store.save(key, b"%PDF-test", "application/pdf")
    good = store.read(key) == b"%PDF-test"
    store.delete(key)
    show(good and store.name == "s3", "S3", f"wrote, read and deleted a test file in {s.s3_bucket}")
except StorageError as exc:
    show(False, "S3", str(exc))

try:
    text = "Multi-factor authentication is enforced for every workforce account."
    result = get_ai_provider().analyze(AnalysisRequest("Test vendor", "Software", "internal", (ControlInput(
        "mfa", "Multi-Factor Authentication", "Second factor at sign-in", "", "",
        (QuestionInput("q1", "Is MFA enforced?", "yes"),)),), (DocumentInput("d1", "policy.pdf", "security_policy", (text,)),)))
    c = result.output.controls[0]
    show(not get_ai_provider().is_simulated, "Bedrock", f"{result.model_id} answered: {c.control_key} = {c.status.value}")
except AIProviderError as exc:
    show(False, "Bedrock", f"{exc.code} ({exc})")
except IndexError:
    show(False, "Bedrock", "the model returned no controls")

try:
    boto3.client("s3", region_name=s.aws_region).list_buckets()
    show(False, "IAM limit", "this server can list every bucket in the account, so its role is too wide")
except ClientError as exc:
    code = exc.response["Error"]["Code"]
    show(code == "AccessDenied", "IAM limit", f"listing all buckets in the account returned {code}, as it should" if code == "AccessDenied" else code)
except BotoCoreError as exc:
    show(False, "IAM limit", type(exc).__name__)

sys.exit(0 if ok else 1)
