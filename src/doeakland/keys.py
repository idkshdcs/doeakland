from __future__ import annotations

import base64
import json
import os
import platform
import subprocess
import sys
import time
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SERVICE = "doeakland"
ACCOUNT = "monthly-entitlement"
PRODUCT = "doeakland"
HEARTBEAT_SECONDS = 300
PUBLIC_KEY_ENV = "DOEAKLAND_LICENSE_PUBLIC_KEY"


class EntitlementError(Exception):
    pass


def installation_id() -> str:
    """Return a stable OS installation identifier; never use a username or hostname."""
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
                value, _ = winreg.QueryValueEx(key, "MachineGuid")
            if isinstance(value, str) and value.strip():
                return value.strip().lower()
        except OSError:
            pass
    candidates = [Path("/etc/machine-id"), Path("/var/lib/dbus/machine-id")]
    for candidate in candidates:
        try:
            value = candidate.read_text(encoding="ascii").strip()
            if value:
                return value.lower()
        except OSError:
            continue
    if sys.platform == "darwin":
        try:
            result = subprocess.run(
                ["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
                capture_output=True, text=True, timeout=3, check=True,
            )
            import re
            match = re.search(r'"IOPlatformUUID"\s*=\s*"([^"]+)"', result.stdout)
            if match:
                return match.group(1).lower()
        except (OSError, subprocess.SubprocessError):
            pass
    raise EntitlementError("Cannot read a stable machine identifier on this OS; refusing an unbound fallback.")


def _decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _keyring():
    try:
        import keyring
    except ImportError as exc:
        raise EntitlementError("Install the keyring dependency to use the OS credential store.") from exc
    return keyring


def save_token(token: str) -> None:
    _keyring().set_password(SERVICE, ACCOUNT, token)


def load_token() -> str | None:
    return _keyring().get_password(SERVICE, ACCOUNT)


def remove_token() -> None:
    store = _keyring()
    try:
        store.delete_password(SERVICE, ACCOUNT)
    except store.errors.PasswordDeleteError:
        pass


def verify_token(token: str, expected_product: str = PRODUCT, now: int | None = None) -> dict[str, Any]:
    parts = token.strip().split(".")
    if len(parts) != 2:
        raise EntitlementError("Invalid entitlement format.")
    try:
        payload_bytes = _decode(parts[0])
        signature = _decode(parts[1])
        claims = json.loads(payload_bytes)
    except (ValueError, UnicodeError, json.JSONDecodeError) as exc:
        raise EntitlementError("Entitlement payload is malformed.") from exc
    if not isinstance(claims, dict):
        raise EntitlementError("Entitlement claims must be an object.")
    encoded_public_key = os.environ.get(PUBLIC_KEY_ENV, "")
    if not encoded_public_key:
        raise EntitlementError(f"Missing verifier configuration: set {PUBLIC_KEY_ENV} to the issuer's base64 Ed25519 public key.")
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        public_key = Ed25519PublicKey.from_public_bytes(base64.b64decode(encoded_public_key, validate=True))
        public_key.verify(signature, payload_bytes)
    except Exception as exc:
        raise EntitlementError("Entitlement signature is invalid or verifier configuration is incorrect.") from exc
    current = int(time.time()) if now is None else now
    if claims.get("product") != expected_product:
        raise EntitlementError(f"This key is scoped to {claims.get('product')!r}, not {expected_product!r}.")
    if type(claims.get("exp")) is not int or claims["exp"] <= current:
        raise EntitlementError("Entitlement has expired or has no valid expiry.")
    if type(claims.get("iat")) is not int or claims["iat"] > current + 60:
        raise EntitlementError("Entitlement issue time is invalid.")
    if claims.get("installation_id") != installation_id():
        raise EntitlementError("This key is bound to a different installation.")
    return claims


def verify_online(token: str) -> dict[str, Any]:
    base = os.environ.get("DOEAKLAND_LICENSE_ISSUER_URL", "").rstrip("/")
    if not base:
        raise EntitlementError("Online issuer is not configured; set DOEAKLAND_LICENSE_ISSUER_URL.")
    claims = verify_token(token)
    body = json.dumps({"token": token, "product": PRODUCT, "installation_id": installation_id()}).encode("utf-8")
    request = urllib.request.Request(
        base + "/api/keys/verify", data=body,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            result = json.loads(response.read(65536))
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise EntitlementError("Cannot reach the key issuer to validate IP binding and revocation.") from exc
    if result.get("valid") is not True or result.get("product") != PRODUCT:
        raise EntitlementError("Issuer rejected this Doeakland entitlement.")
    if result.get("expires_at") != claims.get("exp"):
        raise EntitlementError("Issuer expiry does not match the signed entitlement.")
    return claims


def _start_watchdog(token: str) -> None:
    stop = threading.Event()

    def monitor() -> None:
        while not stop.wait(HEARTBEAT_SECONDS):
            try:
                verify_online(token)
            except Exception as exc:
                print(f"[Doeakland License] Entitlement check failed; stopping protected process: {exc}", file=sys.stderr, flush=True)
                os._exit(78)

    threading.Thread(target=monitor, name="doeakland-entitlement-watchdog", daemon=True).start()


def require_entitlement() -> dict[str, Any]:
    token = load_token()
    if not token:
        raise EntitlementError("No Doeakland monthly key is installed. Run 'doeakland key install' first.")
    claims = verify_online(token)
    _start_watchdog(token)
    return claims
