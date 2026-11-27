import hashlib
import hmac
import time


def verify_mercadopago_signature(header, request_id, data_id, secret,
                                 tolerance_seconds=900):
    if not header or not secret or not data_id:
        return False
    parts = {
        key.strip(): value.strip()
        for key, _, value in (piece.partition("=") for piece in header.split(","))
        if key.strip()
    }
    ts, v1 = parts.get("ts"), parts.get("v1")
    if not ts or not v1:
        return False
    try:
        if abs(time.time() - int(ts)) > tolerance_seconds:
            return False
    except ValueError:
        return False
    manifest = f"id:{data_id};request-id:{request_id or ''};ts:{ts};"
    expected = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, v1)
