"""Sign pipeline results so a saved report can only be branded if the server produced it."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any, Dict

from backend.security import _token_secret

SIGNATURE_FIELD = "report_signature"


def _canonical(value: Any) -> Any:
    """Browsers rewrite 4.0 as 4 when they re-encode JSON, so compare numbers by value."""
    if isinstance(value, dict):
        return {str(key): _canonical(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _digest(result: Dict[str, Any]) -> str:
    content = {key: value for key, value in result.items() if key != SIGNATURE_FIELD}
    encoded = json.dumps(_canonical(content), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hmac.new(
        _token_secret().encode("utf-8"), b"report:v1:" + encoded.encode("ascii"), hashlib.sha256
    ).hexdigest()


def sign_result(result: Dict[str, Any]) -> Dict[str, Any]:
    result[SIGNATURE_FIELD] = _digest(result)
    return result


def is_authentic(result: Dict[str, Any]) -> bool:
    signature = result.get(SIGNATURE_FIELD)
    if not isinstance(signature, str):
        return False
    try:
        expected = _digest(result)
    except (TypeError, ValueError, RecursionError):
        return False
    return hmac.compare_digest(expected.encode("ascii"), signature.encode("utf-8"))
