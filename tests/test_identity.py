from __future__ import annotations

import base64
import json
import os
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from agent_kit import identity
from agent_kit.identity import IdentityError


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def integer_b64(value: int) -> str:
    size = (value.bit_length() + 7) // 8
    return b64(value.to_bytes(size, "big"))


def make_rsa_token(private_key, claims: dict, kid: str = "rsa-test"):
    header = {"alg": "RS256", "typ": "JWT", "kid": kid}
    head = b64(json.dumps(header, separators=(",", ":")).encode())
    payload = b64(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{head}.{payload}".encode("ascii")
    signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    numbers = private_key.public_key().public_numbers()
    jwks = {"keys": [{
        "kty": "RSA", "kid": kid, "use": "sig", "alg": "RS256",
        "n": integer_b64(numbers.n), "e": integer_b64(numbers.e),
    }]}
    return f"{head}.{payload}.{b64(signature)}", jwks


def make_ec_token(private_key, claims: dict, kid: str = "ec-test"):
    header = {"alg": "ES256", "typ": "JWT", "kid": kid}
    head = b64(json.dumps(header, separators=(",", ":")).encode())
    payload = b64(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{head}.{payload}".encode("ascii")
    der = private_key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    numbers = private_key.public_key().public_numbers()
    jwks = {"keys": [{
        "kty": "EC", "kid": kid, "use": "sig", "alg": "ES256", "crv": "P-256",
        "x": integer_b64(numbers.x), "y": integer_b64(numbers.y),
    }]}
    return f"{head}.{payload}.{b64(signature)}", jwks


class OIDCTokenVerificationTests(unittest.TestCase):
    def setUp(self):
        self.issuer = "https://identity.example.test"
        self.audience = "verisight-client"
        self.nonce = "nonce-for-this-login"
        now = int(time.time())
        self.claims = {
            "iss": self.issuer,
            "sub": "user-123",
            "aud": self.audience,
            "iat": now,
            "auth_time": now,
            "exp": now + 300,
            "nonce": self.nonce,
            "name": "Morgan Reviewer",
            "email": "reviewer@example.test",
            "groups": ["verisight-reviewers", "finance-read-only"],
        }

    def verify(self, token, jwks, claims=None, nonce=None, audience=None, issuer=None):
        return identity.verify_id_token(
            token,
            issuer=issuer or self.issuer,
            audience=audience or self.audience,
            nonce=nonce or self.nonce,
            jwks=jwks,
        )


    def test_required_acr_claim_must_match_allowlist(self):
        with patch.dict(os.environ, {"OIDC_REQUIRED_ACR": "urn:verisight:loa:2"}):
            claims = dict(self.claims, acr="urn:verisight:loa:2")
            token, jwks = make_rsa_token(
                rsa.generate_private_key(public_exponent=65537, key_size=2048), claims
            )
            self.verify(token, jwks)

            weak_claims = dict(self.claims, acr="urn:verisight:loa:1")
            weak_token, weak_jwks = make_rsa_token(
                rsa.generate_private_key(public_exponent=65537, key_size=2048), weak_claims
            )
            with self.assertRaisesRegex(IdentityError, "acr does not match"):
                self.verify(weak_token, weak_jwks)

    def test_required_amr_claim_must_include_an_allowed_method(self):
        with patch.dict(os.environ, {"OIDC_REQUIRED_AMR": "mfa,hwk"}):
            claims = dict(self.claims, amr=["pwd", "mfa"])
            token, jwks = make_rsa_token(
                rsa.generate_private_key(public_exponent=65537, key_size=2048), claims
            )
            self.verify(token, jwks)

            weak_claims = dict(self.claims, amr=["pwd"])
            weak_token, weak_jwks = make_rsa_token(
                rsa.generate_private_key(public_exponent=65537, key_size=2048), weak_claims
            )
            with self.assertRaisesRegex(IdentityError, "amr does not include"):
                self.verify(weak_token, weak_jwks)

    def test_required_assurance_claim_missing_fails_closed(self):
        with patch.dict(os.environ, {"OIDC_REQUIRED_AMR": "mfa"}):
            token, jwks = make_rsa_token(
                rsa.generate_private_key(public_exponent=65537, key_size=2048), self.claims
            )
            with self.assertRaisesRegex(IdentityError, "amr does not include"):
                self.verify(token, jwks)

    def test_authenticated_reviewer_requires_assurance_configuration(self):
        with patch.dict(os.environ, {"REVIEWER_AUTH_REQUIRED": "on"}, clear=False):
            os.environ.pop("OIDC_REQUIRED_ACR", None)
            os.environ.pop("OIDC_REQUIRED_AMR", None)
            with self.assertRaisesRegex(IdentityError, "configure OIDC_REQUIRED_ACR"):
                identity.validate_assurance_configuration()

    def test_empty_assurance_allowlist_value_is_rejected(self):
        with patch.dict(os.environ, {"OIDC_REQUIRED_AMR": "mfa,,otp"}):
            with self.assertRaisesRegex(IdentityError, "empty value"):
                identity.validate_assurance_configuration()

    def test_valid_rs256_token_verifies(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        token, jwks = make_rsa_token(key, self.claims)
        result = self.verify(token, jwks)
        self.assertEqual("user-123", result["sub"])
        self.assertEqual(self.issuer, result["iss"])

    def test_valid_es256_token_verifies(self):
        key = ec.generate_private_key(ec.SECP256R1())
        token, jwks = make_ec_token(key, self.claims)
        result = self.verify(token, jwks)
        self.assertEqual("user-123", result["sub"])

    def test_wrong_issuer_fails(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        token, jwks = make_rsa_token(key, self.claims)
        with self.assertRaisesRegex(IdentityError, "issuer"):
            self.verify(token, jwks, issuer="https://attacker.example")

    def test_wrong_audience_fails(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        token, jwks = make_rsa_token(key, self.claims)
        with self.assertRaisesRegex(IdentityError, "audience"):
            self.verify(token, jwks, audience="another-client")

    def test_wrong_nonce_fails(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        token, jwks = make_rsa_token(key, self.claims)
        with self.assertRaisesRegex(IdentityError, "nonce"):
            self.verify(token, jwks, nonce="different-login")

    def test_expired_token_fails(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        claims = dict(self.claims, iat=int(time.time()) - 1200, exp=int(time.time()) - 300)
        token, jwks = make_rsa_token(key, claims)
        with self.assertRaisesRegex(IdentityError, "expired"):
            self.verify(token, jwks)

    def test_missing_auth_time_fails(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        claims = dict(self.claims)
        claims.pop("auth_time")
        token, jwks = make_rsa_token(key, claims)
        with self.assertRaisesRegex(IdentityError, "auth_time"):
            self.verify(token, jwks)

    def test_old_token_fails(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        claims = dict(self.claims, iat=int(time.time()) - 7200, exp=int(time.time()) + 300)
        token, jwks = make_rsa_token(key, claims)
        with self.assertRaisesRegex(IdentityError, "maximum age"):
            self.verify(token, jwks)

    def test_invalid_signature_fails(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        token, jwks = make_rsa_token(key, self.claims)
        parts = token.split(".")
        token = ".".join(parts[:2] + [b64(b"incorrect-signature")])
        with self.assertRaisesRegex(IdentityError, "signature is invalid"):
            self.verify(token, jwks)

    def test_unknown_key_id_fails(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        token, jwks = make_rsa_token(key, self.claims)
        jwks["keys"][0]["kid"] = "other-key"
        with self.assertRaisesRegex(IdentityError, "key ID"):
            self.verify(token, jwks)

    def test_none_algorithm_is_rejected(self):
        header = b64(json.dumps({"alg": "none", "kid": "x"}).encode())
        payload = b64(json.dumps(self.claims).encode())
        with self.assertRaisesRegex(IdentityError, "algorithm"):
            self.verify(f"{header}.{payload}.", {"keys": []})

    def test_role_mapping_only_grants_allowlisted_roles(self):
        with patch.dict(os.environ, {
            "OIDC_ROLE_CLAIM": "groups",
            "OIDC_ROLE_MAPPING": "verisight-reviewers:reviewer,verisight-admins:case-admin",
        }):
            verified = identity.identity_from_claims(self.claims, self.issuer)
        self.assertEqual(frozenset({"reviewer"}), verified.roles)
        self.assertEqual("https://identity.example.test#user-123", verified.audit_id)

    def test_identity_role_mapping_requires_configuration(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OIDC_ROLE_MAPPING", None)
            with self.assertRaisesRegex(IdentityError, "OIDC_ROLE_MAPPING is required"):
                identity.identity_from_claims(self.claims, self.issuer)

    def test_unknown_verisight_role_is_rejected_from_mapping(self):
        with patch.dict(os.environ, {
            "OIDC_ROLE_MAPPING": "verisight-reviewers:superuser",
        }):
            with self.assertRaisesRegex(IdentityError, "invalid OIDC role mapping"):
                identity.identity_from_claims(self.claims, self.issuer)

    def test_loopback_callback_accepts_code_only_when_state_matches(self):
        from io import BytesIO
        from unittest.mock import Mock

        handler = object.__new__(identity._CallbackHandler)
        handler.expected_path = "/callback"
        handler.expected_state = "state-value"
        handler.path = "/callback?code=auth-code&state=state-value"
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        handler.wfile = BytesIO()
        type(handler).callback_result = None

        handler.do_GET()

        self.assertEqual({"code": "auth-code"}, type(handler).callback_result)
        handler.send_response.assert_called_once_with(200)
        self.assertIn(b"callback received", handler.wfile.getvalue())

    def test_loopback_callback_rejects_state_mismatch(self):
        from io import BytesIO
        from unittest.mock import Mock

        handler = object.__new__(identity._CallbackHandler)
        handler.expected_path = "/callback"
        handler.expected_state = "expected-state"
        handler.path = "/callback?code=auth-code&state=attacker-state"
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        handler.wfile = BytesIO()
        type(handler).callback_result = None

        handler.do_GET()

        self.assertEqual({"error": "state_mismatch"}, type(handler).callback_result)
        handler.send_response.assert_called_once_with(400)

    def test_oidc_network_redirect_cannot_downgrade_to_http(self):
        from urllib.request import Request

        handler = identity._HTTPSOnlyRedirectHandler()
        request = Request("https://identity.example.test/token")
        with self.assertRaisesRegex(IdentityError, "HTTPS URL"):
            handler.redirect_request(
                request, None, 302, "Found", {}, "http://attacker.example/token"
            )

    def test_redirect_must_be_loopback_http(self):
        with self.assertRaisesRegex(IdentityError, "localhost/127.0.0.1"):
            identity._loopback_redirect("https://public.example/callback")
        with self.assertRaisesRegex(IdentityError, "localhost/127.0.0.1"):
            identity._loopback_redirect("http://192.0.2.10:8765/callback")
        self.assertEqual(
            ("http://127.0.0.1:8765/callback", "/callback"),
            identity._loopback_redirect("http://127.0.0.1:8765/callback"),
        )

    def test_authentication_required_defaults_to_on(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("REVIEWER_AUTH_REQUIRED", None)
            self.assertTrue(identity.reviewer_auth_required())
            os.environ["REVIEWER_AUTH_REQUIRED"] = "off"
            self.assertFalse(identity.reviewer_auth_required())


if __name__ == "__main__":
    unittest.main()
