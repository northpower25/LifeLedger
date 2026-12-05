"""Shared TOTP verification for identity authentication."""

import hmac
import time

import pyotp


def totp_step(secret: str, code: str, last_step: int | None, *, now: float | None = None) -> int | None:
    current_step = int((time.time() if now is None else now) // 30)
    totp = pyotp.TOTP(secret)
    for candidate in range(current_step - 1, current_step + 2):
        if (last_step is None or candidate > last_step) and hmac.compare_digest(
            totp.at(candidate * 30), code
        ):
            return candidate
    return None
