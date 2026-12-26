"""OIDC Authorization Code + PKCE authentication for human reviewers.

The implementation uses only the Python standard library and cryptography.
Tokens remain in memory and are not written to disk or audit logs.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature


class IdentityError(PermissionError):
    """Authentication, token validation, or role-authorization failure."""


@dataclass(frozen=True)
class VerifiedIdentity:
    issuer: str
    subject: str
    display_name: str
    email: str | None
    roles: frozenset[str]

    @property
    def audit_id(self) -> str:
        return f"{self.issuer}#{self.subject}"


ALLOWED_ROLES = {
    "case-admin",
    "privacy-officer",
    "legal-counsel",
    "attorney",
    "reviewer",
}
HTTP_TIMEOUT_SECONDS = 15
LOGIN_TIMEOUT_SECONDS = 180
CLOCK_SKEW_SECONDS = 120
MAX_RESPONSE_BYTES = 1024 * 1024


def _b64url_decode(value: str) -> bytes:
    if not isinstance(value, str):
        raise IdentityError("OIDC token contains an invalid base64url value")
    try:
        padded = value + "=" * (-len(value) % 4)
        return base64.b64decode(padded.encode("ascii"), altchars=b"-_", validate=True)
    except (ValueError, TypeError) as error:
        raise IdentityError("OIDC token contains invalid base64url encoding") from error


def _json_object(data: bytes, label: str) -> dict:
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise IdentityError(f"OIDC {label} response is not valid JSON") from error
    if not isinstance(value, dict):
        raise IdentityError(f"OIDC {label} response must be a JSON object")
    return value


def _https_url(value: str, label: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.fragment
    ):
        raise IdentityError(f"{label} must be an HTTPS URL without embedded credentials")
    return value


class _HTTPSOnlyRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _https_url(newurl, "OIDC redirect target")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _secure_open(request: Request):
    return build_opener(_HTTPSOnlyRedirectHandler()).open(
        request, timeout=HTTP_TIMEOUT_SECONDS
    )


def _get_json(url: str, label: str) -> dict:
    _https_url(url, label)
    request = Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "VeriSight-OIDC/1.0"},
        method="GET",
    )
    try:
        with _secure_open(request) as response:
            if response.status != 200:
                raise IdentityError(f"OIDC {label} request returned HTTP {response.status}")
            data = response.read(MAX_RESPONSE_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise IdentityError(f"could not retrieve OIDC {label}: {type(error).__name__}") from error
    if len(data) > MAX_RESPONSE_BYTES:
        raise IdentityError(f"OIDC {label} response is too large")
    return _json_object(data, label)


def discover(issuer: str) -> dict:
    issuer = issuer.strip()
    _https_url(issuer, "OIDC_ISSUER_URL")
    metadata = _get_json(
        issuer.rstrip("/") + "/.well-known/openid-configuration",
        "discovery",
    )
    if metadata.get("issuer") != issuer:
        raise IdentityError("OIDC discovery issuer does not match OIDC_ISSUER_URL")
    required = ("authorization_endpoint", "token_endpoint", "jwks_uri")
    for field in required:
        value = metadata.get(field)
        if not isinstance(value, str) or not value:
            raise IdentityError(f"OIDC discovery metadata is missing {field}")
        _https_url(value, f"OIDC {field}")
    algorithms = metadata.get("id_token_signing_alg_values_supported")
    if isinstance(algorithms, list) and not any(a in ("RS256", "ES256") for a in algorithms):
        raise IdentityError("OIDC provider supports neither RS256 nor ES256 ID tokens")
    return metadata


def _verify_jwt_signature(
    signing_input: bytes,
    signature: bytes,
    header: dict,
    jwks: dict,
) -> None:
    algorithm = header.get("alg")
    if algorithm not in ("RS256", "ES256"):
        raise IdentityError("OIDC ID token algorithm must be RS256 or ES256")
    if header.get("crit"):
        raise IdentityError("OIDC ID token critical header extensions are not supported")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise IdentityError("OIDC ID token has no key ID")
    keys = jwks.get("keys")
    if not isinstance(keys, list):
        raise IdentityError("OIDC JWKS has no valid keys list")
    candidates = [key for key in keys if isinstance(key, dict) and key.get("kid") == kid]
    if len(candidates) != 1:
        raise IdentityError("OIDC ID token key ID is missing or ambiguous")
    jwk = candidates[0]

    try:
        if algorithm == "RS256":
            if (
                jwk.get("kty") != "RSA"
                or jwk.get("use") not in (None, "sig")
                or jwk.get("alg") not in (None, algorithm)
                or (jwk.get("key_ops") is not None and "verify" not in jwk["key_ops"])
            ):
                raise IdentityError("OIDC RSA signing key is invalid")
            modulus = int.from_bytes(_b64url_decode(jwk["n"]), "big")
            exponent = int.from_bytes(_b64url_decode(jwk["e"]), "big")
            if modulus.bit_length() < 2048:
                raise IdentityError("OIDC RSA signing key is smaller than 2048 bits")
            public_key = rsa.RSAPublicNumbers(exponent, modulus).public_key()
            public_key.verify(signature, signing_input, padding.PKCS1v15(), hashes.SHA256())
        else:
            if (
                jwk.get("kty") != "EC"
                or jwk.get("crv") != "P-256"
                or jwk.get("use") not in (None, "sig")
                or jwk.get("alg") not in (None, algorithm)
                or (jwk.get("key_ops") is not None and "verify" not in jwk["key_ops"])
            ):
                raise IdentityError("OIDC EC signing key is invalid")
            x = int.from_bytes(_b64url_decode(jwk["x"]), "big")
            y = int.from_bytes(_b64url_decode(jwk["y"]), "big")
            public_key = ec.EllipticCurvePublicNumbers(x, y, ec.SECP256R1()).public_key()
            if len(signature) != 64:
                raise IdentityError("OIDC ES256 signature has an invalid length")
            der_signature = encode_dss_signature(
                int.from_bytes(signature[:32], "big"),
                int.from_bytes(signature[32:], "big"),
            )
            public_key.verify(der_signature, signing_input, ec.ECDSA(hashes.SHA256()))
    except InvalidSignature as error:
        raise IdentityError("OIDC ID token signature is invalid") from error
    except (KeyError, ValueError, TypeError) as error:
        if isinstance(error, IdentityError):
            raise
        raise IdentityError("OIDC signing key is malformed") from error


def verify_id_token(
    token: str,
    *,
    issuer: str,
    audience: str,
    nonce: str,
    jwks: dict,
) -> dict:
    parts = token.split(".")
    if len(parts) != 3:
        raise IdentityError("OIDC ID token is not a compact JWT")
    header = _json_object(_b64url_decode(parts[0]), "ID token header")
    claims = _json_object(_b64url_decode(parts[1]), "ID token claims")
    _verify_jwt_signature(
        (parts[0] + "." + parts[1]).encode("ascii"),
        _b64url_decode(parts[2]),
        header,
        jwks,
    )

    if claims.get("iss") != issuer:
        raise IdentityError("OIDC ID token issuer does not match the trusted issuer")
    aud = claims.get("aud")
    if isinstance(aud, str):
        audiences = [aud]
    elif isinstance(aud, list) and all(isinstance(item, str) and item for item in aud):
        audiences = aud
    else:
        raise IdentityError("OIDC ID token audience claim is malformed")
    if audience not in audiences:
        raise IdentityError("OIDC ID token audience does not include this client")
    if len(audiences) > 1 and claims.get("azp") != audience:
        raise IdentityError("OIDC ID token authorized party is missing or incorrect")
    if claims.get("nonce") != nonce:
        raise IdentityError("OIDC ID token nonce does not match this login session")
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise IdentityError("OIDC ID token subject is missing")
    now = time.time()
    try:
        exp = float(claims["exp"])
        issued_at = float(claims["iat"])
        not_before = float(claims.get("nbf", 0))
    except (KeyError, TypeError, ValueError) as error:
        raise IdentityError("OIDC ID token timestamps are invalid") from error
    if exp <= now - CLOCK_SKEW_SECONDS:
        raise IdentityError("OIDC ID token has expired")
    if issued_at > now + CLOCK_SKEW_SECONDS or not_before > now + CLOCK_SKEW_SECONDS:
        raise IdentityError("OIDC ID token is not yet valid")
    if not_before and now + CLOCK_SKEW_SECONDS < not_before:
        raise IdentityError("OIDC ID token is not yet valid")
    if exp <= issued_at:
        raise IdentityError("OIDC ID token expiry precedes issue time")
    max_age = int(os.environ.get("OIDC_MAX_ID_TOKEN_AGE_SECONDS", "600"))
    if max_age < 60 or max_age > 86400:
        raise IdentityError("OIDC_MAX_ID_TOKEN_AGE_SECONDS must be between 60 and 86400")
    if now - issued_at > max_age + CLOCK_SKEW_SECONDS:
        raise IdentityError("OIDC ID token is older than the configured maximum age")
    auth_time = claims.get("auth_time")
    try:
        authenticated_at = float(auth_time)
    except (TypeError, ValueError) as error:
        raise IdentityError("OIDC ID token is missing a valid auth_time claim") from error
    if authenticated_at > now + CLOCK_SKEW_SECONDS:
        raise IdentityError("OIDC authentication time is in the future")
    if now - authenticated_at > max_age + CLOCK_SKEW_SECONDS:
        raise IdentityError("OIDC authentication is older than the configured maximum age")
    _verify_assurance_claims(claims)
    return claims



def _configured_claim_values(name: str) -> frozenset[str]:
    """Read a comma-separated allow-list for an IdP-signed assurance claim."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return frozenset()
    values = [part.strip() for part in raw.split(",")]
    if any(not value for value in values):
        raise IdentityError(f"{name} contains an empty value")
    if len(values) != len(set(values)):
        raise IdentityError(f"{name} contains duplicate values")
    return frozenset(values)


def validate_assurance_configuration() -> tuple[frozenset[str], frozenset[str]]:
    """Require an explicit signed assurance-claim policy for authenticated review."""
    required_acr = _configured_claim_values("OIDC_REQUIRED_ACR")
    required_amr = _configured_claim_values("OIDC_REQUIRED_AMR")
    if reviewer_auth_required() and not (required_acr or required_amr):
        raise IdentityError(
            "REVIEWER_AUTH_REQUIRED is on; configure OIDC_REQUIRED_ACR or "
            "OIDC_REQUIRED_AMR using values issued by the organization's IdP"
        )
    return required_acr, required_amr


def _verify_assurance_claims(claims: dict) -> None:
    """Fail closed when configured IdP-signed assurance claims are missing or weak."""
    required_acr = _configured_claim_values("OIDC_REQUIRED_ACR")
    required_amr = _configured_claim_values("OIDC_REQUIRED_AMR")

    if required_acr:
        actual_acr = claims.get("acr")
        if not isinstance(actual_acr, str) or actual_acr not in required_acr:
            raise IdentityError(
                "OIDC ID token acr does not match the configured assurance requirement"
            )

    if required_amr:
        actual_amr = claims.get("amr")
        if (
            not isinstance(actual_amr, list)
            or any(not isinstance(item, str) for item in actual_amr)
            or not (set(actual_amr) & required_amr)
        ):
            raise IdentityError(
                "OIDC ID token amr does not include a configured assurance method"
            )


def _role_mapping() -> dict[str, str]:
    raw = os.environ.get("OIDC_ROLE_MAPPING", "").strip()
    if not raw:
        raise IdentityError(
            "OIDC_ROLE_MAPPING is required; map identity-provider groups to VeriSight roles"
        )
    mapping: dict[str, str] = {}
    for entry in raw.split(","):
        if ":" not in entry:
            raise IdentityError("OIDC_ROLE_MAPPING entries must use external-group:verisight-role")
        group, role = (part.strip() for part in entry.split(":", 1))
        if not group or role not in ALLOWED_ROLES:
            raise IdentityError(f"invalid OIDC role mapping entry: {entry!r}")
        if group in mapping:
            raise IdentityError(f"duplicate OIDC external group in role mapping: {group!r}")
        mapping[group] = role
    if len(mapping) != len(set(mapping)):
        raise IdentityError("OIDC_ROLE_MAPPING contains duplicate external groups")
    return mapping


def identity_from_claims(claims: dict, issuer: str) -> VerifiedIdentity:
    role_claim = os.environ.get("OIDC_ROLE_CLAIM", "groups").strip() or "groups"
    raw_groups = claims.get(role_claim, [])
    if isinstance(raw_groups, str):
        groups = [raw_groups]
    elif isinstance(raw_groups, list) and all(isinstance(item, str) for item in raw_groups):
        groups = raw_groups
    else:
        raise IdentityError(f"OIDC role claim {role_claim!r} must be a string or list of strings")
    mapping = _role_mapping()
    roles = frozenset(mapping[group] for group in groups if group in mapping)
    name = claims.get("name") or claims.get("preferred_username") or claims.get("email") or claims.get("sub")
    email = claims.get("email")
    return VerifiedIdentity(
        issuer=issuer,
        subject=claims["sub"],
        display_name=str(name),
        email=email if isinstance(email, str) else None,
        roles=roles,
    )


class _CallbackHandler(BaseHTTPRequestHandler):
    expected_path = "/callback"
    expected_state = ""
    callback_result: dict | None = None

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        query = urllib.parse.parse_qs(parsed.query, strict_parsing=False)
        if parsed.path != self.expected_path:
            self.send_error(404)
            return
        state_values = query.get("state") or []
        state = state_values[0] if len(state_values) == 1 else ""
        if len(state_values) != 1 or not secrets.compare_digest(state, self.expected_state):
            type(self).callback_result = {"error": "state_mismatch"}
            body = b"Login failed. State mismatch. You may close this window."
            self.send_response(400)
        elif len(query.get("error") or []) > 1:
            type(self).callback_result = {"error": "authorization_denied"}
            body = b"Login was not completed. You may close this window."
            self.send_response(400)
        elif query.get("error"):
            type(self).callback_result = {"error": "authorization_denied"}
            body = b"Login was not completed. You may close this window."
            self.send_response(400)
        else:
            code_values = query.get("code") or []
            code = code_values[0] if len(code_values) == 1 else ""
            if not code:
                type(self).callback_result = {"error": "missing_code"}
                body = b"Login failed. Authorization code is missing."
                self.send_response(400)
            else:
                type(self).callback_result = {"code": code}
                body = b"VeriSight login callback received. You may close this window."
                self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        # Authorization codes and state values are URL query parameters; never log them.
        return


def _loopback_redirect(value: str) -> tuple[str, str]:
    parsed = urlsplit(value)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost"):
        raise IdentityError("OIDC_REDIRECT_URI must use HTTP on localhost/127.0.0.1 only")
    try:
        port = parsed.port
    except ValueError as error:
        raise IdentityError("OIDC_REDIRECT_URI contains an invalid local port") from error
    if port is None or not (1024 <= port <= 65535):
        raise IdentityError("OIDC_REDIRECT_URI must specify a local port from 1024 to 65535")
    if parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise IdentityError("OIDC_REDIRECT_URI must not contain credentials, query, or fragment")
    return value, parsed.path or "/"


def _post_form(url: str, fields: dict, client_id: str, client_secret: str | None) -> dict:
    _https_url(url, "OIDC token endpoint")
    body = urllib.parse.urlencode(fields).encode("utf-8")
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": "VeriSight-OIDC/1.0",
    }
    if client_secret:
        credentials = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode("ascii")
        headers["Authorization"] = f"Basic {credentials}"
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with _secure_open(request) as response:
            data = response.read(MAX_RESPONSE_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise IdentityError(f"OIDC token exchange failed: {type(error).__name__}") from error
    if len(data) > MAX_RESPONSE_BYTES:
        raise IdentityError("OIDC token response is too large")
    result = _json_object(data, "token")
    if result.get("error"):
        raise IdentityError("OIDC token exchange was rejected by the identity provider")
    return result


def reviewer_auth_required() -> bool:
    """Reviewer authentication is required unless explicitly disabled for local development."""
    return os.environ.get("REVIEWER_AUTH_REQUIRED", "on").strip().lower() not in ("off", "0", "false", "no")


def authenticate_interactive(required_roles: set[str] | None = None) -> VerifiedIdentity:
    """Run an OIDC Authorization Code + PKCE login and return verified roles."""
    issuer = os.environ.get("OIDC_ISSUER_URL", "").strip()
    client_id = os.environ.get("OIDC_CLIENT_ID", "").strip()
    redirect_uri = os.environ.get("OIDC_REDIRECT_URI", "http://127.0.0.1:8765/callback").strip()
    scope = os.environ.get("OIDC_SCOPE", "openid profile email").strip()
    validate_assurance_configuration()
    if not issuer or not client_id:
        raise IdentityError("OIDC_ISSUER_URL and OIDC_CLIENT_ID must be configured")
    if "openid" not in scope.split():
        raise IdentityError("OIDC_SCOPE must include openid")
    issuer = _https_url(issuer, "OIDC_ISSUER_URL")
    callback_uri, callback_path = _loopback_redirect(redirect_uri)
    metadata = discover(issuer)
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")

    handler = type(
        "VeriSightOIDCCallbackHandler",
        (_CallbackHandler,),
        {
            "expected_path": callback_path,
            "expected_state": state,
            "callback_result": None,
        },
    )
    try:
        server = HTTPServer(("127.0.0.1", urlsplit(callback_uri).port), handler)
    except OSError as error:
        raise IdentityError("could not bind the local OIDC callback port") from error
    server.timeout = 1.0

    parameters = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": callback_uri,
        "scope": scope,
        "state": state,
        "nonce": nonce,
        "max_age": str(int(os.environ.get("OIDC_MAX_ID_TOKEN_AGE_SECONDS", "600"))),
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    separator = "&" if "?" in metadata["authorization_endpoint"] else "?"
    authorization_url = metadata["authorization_endpoint"] + separator + urllib.parse.urlencode(parameters)
    print("Open this identity-provider URL to sign in:\n" + authorization_url)
    webbrowser.open(authorization_url)
    deadline = time.monotonic() + LOGIN_TIMEOUT_SECONDS
    try:
        while handler.callback_result is None and time.monotonic() < deadline:
            server.handle_request()
    finally:
        server.server_close()
    result = handler.callback_result
    if result is None:
        raise IdentityError("OIDC login timed out")
    if result.get("error"):
        raise IdentityError("OIDC login failed or was denied")
    token = _post_form(
        metadata["token_endpoint"],
        {
            "grant_type": "authorization_code",
            "code": result["code"],
            "redirect_uri": callback_uri,
            "client_id": client_id,
            "code_verifier": verifier,
        },
        client_id,
        os.environ.get("OIDC_CLIENT_SECRET"),
    )
    id_token = token.get("id_token")
    if not isinstance(id_token, str):
        raise IdentityError("OIDC token response has no ID token")
    jwks = _get_json(metadata["jwks_uri"], "JWKS")
    audience = os.environ.get("OIDC_AUDIENCE", client_id).strip() or client_id
    claims = verify_id_token(
        id_token,
        issuer=issuer,
        audience=audience,
        nonce=nonce,
        jwks=jwks,
    )
    identity = identity_from_claims(claims, issuer)
    if required_roles and not (identity.roles & required_roles):
        raise IdentityError(
            "authenticated account does not have a required VeriSight role: "
            + ", ".join(sorted(required_roles))
        )
    return identity
