"""Cloudflare Turnstile server-side verification.

Siteverify error codes are split into three groups so that a site-side fault is never reported to the visitor as
"you look like a robot" (https://developers.cloudflare.com/turnstile/get-started/server-side-validation/):

- secret problems (``missing-input-secret``, ``invalid-input-secret``): the API's TURNSTILE_SECRET_KEY is wrong or
  does not belong to the site key's widget. Logged at ERROR, answered with 503 ``turnstile_misconfigured``.
- ``timeout-or-duplicate``: the token was already used or is older than 300 s. 403 ``turnstile_expired``.
- anything else (``invalid-input-response``, ``bad-request``, ``internal-error``…): 403 ``turnstile_failed``.

Only error codes are logged: never the secret, never the token.
"""

from __future__ import annotations

import logging

import httpx

from ..config import Settings
from ..errors import AppError

logger = logging.getLogger(__name__)

_SECRET_ERRORS = frozenset({"missing-input-secret", "invalid-input-secret"})
_EXPIRED_ERRORS = frozenset({"timeout-or-duplicate"})


class TurnstileFailed(AppError):
    status_code = 403
    code = "turnstile_failed"
    message = "Cloudflare không xác nhận được lượt xác minh này. Hãy bấm “Xác minh lại”."


class TurnstileExpired(TurnstileFailed):
    code = "turnstile_expired"
    message = "Mã xác minh đã hết hạn hoặc đã được dùng. Hãy bấm “Xác minh lại”."


class TurnstileUnavailable(AppError):
    status_code = 503
    code = "turnstile_unavailable"
    message = "Máy chủ chưa liên lạc được với Cloudflare để kiểm tra mã xác minh. Hãy thử lại sau ít phút."


class TurnstileMisconfigured(AppError):
    status_code = 503
    code = "turnstile_misconfigured"
    message = ("Bước xác minh đang bị lỗi cấu hình phía hệ thống, không phải do bạn. "
               "Hãy thử lại sau; nếu vẫn lỗi, hãy báo cho người quản lý trang.")


def _error_codes(result: object) -> list[str]:
    codes = result.get("error-codes") if isinstance(result, dict) else None
    return [str(code) for code in codes] if isinstance(codes, list) else []


async def verify_turnstile(settings: Settings, token: str | None, remote_ip: str | None,
                           client: httpx.AsyncClient) -> None:
    secret = settings.turnstile_secret_key
    if secret is None:
        # Only reachable outside production (enforced in Settings).
        return
    if not token or len(token) > 2048:
        logger.info("turnstile_rejected", extra={"error_codes": ["missing-or-oversized-token"]})
        raise TurnstileFailed()
    data = {"secret": secret.get_secret_value(), "response": token}
    if remote_ip:
        data["remoteip"] = remote_ip
    try:
        response = await client.post(settings.turnstile_verify_url, data=data, timeout=10.0)
        result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("turnstile_unavailable", extra={"error_type": type(exc).__name__})
        raise TurnstileUnavailable() from exc
    if not isinstance(result, dict):
        logger.warning("turnstile_unavailable", extra={"error_type": "unexpected_body",
                                                       "status": response.status_code})
        raise TurnstileUnavailable()
    if result.get("success") is True:
        return
    codes = _error_codes(result)
    if _SECRET_ERRORS.intersection(codes):
        # Site-side: the secret is missing upstream or does not match the widget. Fix TURNSTILE_SECRET_KEY.
        logger.error("turnstile_misconfigured", extra={"error_codes": codes})
        raise TurnstileMisconfigured()
    logger.info("turnstile_rejected", extra={"error_codes": codes})
    if _EXPIRED_ERRORS.intersection(codes):
        raise TurnstileExpired()
    raise TurnstileFailed()
