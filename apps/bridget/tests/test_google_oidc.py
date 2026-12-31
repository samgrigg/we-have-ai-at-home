import base64
import hashlib
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from authlib.integrations.httpx_client._compat import httpx2
from fastapi.testclient import TestClient
from joserfc import jwt
from joserfc.jwk import RSAKey


@pytest.mark.parametrize(
    "calendar,invalid",
    [
        (calendar, invalid)
        for calendar in [False, True, "shared", "personal_shared", "registry"]
        for invalid in [
            None,
            "nonce",
            "audience",
            "issuer",
            "expired",
            "signature",
            "state",
            "subject",
            "scope",
        ]
    ]
    + [
        ("registry", invalid)
        for invalid in ["calendar_access", "registry_changed", "registry_changed_during_fetch"]
    ],
)
def test_real_oidc_validation_with_controlled_google_endpoints(app, invalid, calendar):
    if invalid in {"subject", "scope"} and not calendar:
        pytest.skip("Calendar-specific permission and account binding checks")
    if calendar == "registry":
        from household.calendar_registry import apply_registry
        from household.db import Database
        from test_calendar_registry import config

        registry_config = config()
        registry_db = Database(app.state.settings.database_url)
        apply_registry(registry_db, registry_config, app.state.settings.family_emails)
    key = RSAKey.generate_key(parameters={"kid": "test-key"})
    authorization = {}
    exchanged = []

    def endpoint(request):
        url = str(request.url)
        if url.endswith("/.well-known/openid-configuration"):
            return httpx2.Response(
                200,
                json={
                    "issuer": "https://accounts.google.com",
                    "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
                    "token_endpoint": "https://oauth2.googleapis.com/token",
                    "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs",
                    "id_token_signing_alg_values_supported": ["RS256"],
                },
            )
        if url.endswith("/certs"):
            return httpx2.Response(200, json={"keys": [key.as_dict()]})
        if calendar == "registry" and url.startswith(
            "https://www.googleapis.com/calendar/v3/calendars/"
        ):
            from urllib.parse import unquote

            calendar_id = unquote(url.split("/calendars/", 1)[1].split("/events", 1)[0])
            assert calendar_id in {c.google_calendar_id for c in registry_config.calendars}
            if invalid == "calendar_access":
                return httpx2.Response(403, json={"error": "unreadable calendar"})
            if invalid == "registry_changed_during_fetch":
                registry_config.calendars[0].description = "Changed during provider read"
                apply_registry(registry_db, registry_config, app.state.settings.family_emails)
            return httpx2.Response(200, json={"timeZone": "America/Denver", "items": []})
        if url.startswith("https://www.googleapis.com/calendar/v3/calendars/primary/events?"):
            assert request.method == "GET"
            return httpx2.Response(200, json={"timeZone": "America/Denver", "items": []})
        if url.startswith(
            "https://www.googleapis.com/calendar/v3/calendars/family%40group.calendar.google.com/events?"
        ):
            return httpx2.Response(200, json={"timeZone": "UTC", "summary": "Family", "items": []})
        if url.startswith(
            "https://www.googleapis.com/calendar/v3/calendars/personal%40group.calendar.google.com/events?"
        ):
            return httpx2.Response(
                200, json={"timeZone": "America/Denver", "summary": "Sam", "items": []}
            )
        assert url == "https://oauth2.googleapis.com/token"
        params = parse_qs(request.content.decode())
        exchanged.append(params)
        verifier = params["code_verifier"][0]
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
        )
        assert challenge == authorization["code_challenge"][0]
        now = int(time.time())
        claims = {
            "iss": "https://accounts.google.com",
            "aud": "test-client",
            "sub": "google-0",
            "iat": now,
            "exp": now + 600,
            "nonce": authorization["nonce"][0],
            "email": "member0@example.com",
            "email_verified": True,
            "name": "Member 0",
        }
        if invalid == "subject":
            claims["sub"] = "different-google-account"
        if invalid == "nonce":
            claims["nonce"] = "wrong"
        if invalid == "audience":
            claims["aud"] = "another-client"
        if invalid == "issuer":
            claims["iss"] = "https://attacker.example"
        if invalid == "expired":
            claims["exp"] = now - 1000
        signing_key = (
            RSAKey.generate_key(parameters={"kid": "test-key"}) if invalid == "signature" else key
        )
        token = jwt.encode({"alg": "RS256", "kid": "test-key"}, claims, signing_key)
        return httpx2.Response(
            200,
            json={
                "access_token": "fixture-access-token",
                "token_type": "Bearer",
                "expires_in": 600,
                "id_token": token,
                "scope": "openid email profile"
                if invalid == "scope"
                else "openid email profile https://www.googleapis.com/auth/calendar.events.readonly",
            },
        )

    provider = app.state.calendar_google if calendar else app.state.oauth.google
    provider.client_kwargs["transport"] = httpx2.MockTransport(endpoint)
    with TestClient(app, base_url="http://localhost:8001") as c:
        if calendar:
            from household.auth import COOKIE

            user = app.state.auth.enroll(
                {"sub": "google-0", "email": "member0@example.com", "email_verified": True}
            )
            session = app.state.auth.new_session(user["id"])
            c.cookies.set(COOKIE, session)
            c.headers.update(
                {"Origin": "http://localhost:8001", "X-CSRF-Token": app.state.auth.csrf(session)}
            )
            login = (
                c.post(
                    "/api/calendar/connect",
                    json={
                        "family_calendar_id": "family@group.calendar.google.com",
                        **(
                            {"personal_calendar_id": "personal@group.calendar.google.com"}
                            if calendar == "personal_shared"
                            else {}
                        ),
                    },
                )
                if calendar in {"shared", "personal_shared"}
                else c.post("/api/calendar/connect")
            )
            assert login.status_code == 200
            location = login.json()["url"]
        else:
            login = c.get("/auth/login", follow_redirects=False)
            assert login.status_code == 302
            location = login.headers["location"]
        authorization.update(parse_qs(urlsplit(location).query))
        assert authorization["code_challenge_method"] == ["S256"]
        expected_scopes = {"openid", "email", "profile"}
        if calendar:
            expected_scopes.add("https://www.googleapis.com/auth/calendar.events.readonly")
        assert set(authorization["scope"][0].split()) == expected_scopes
        state = "wrong-state" if invalid == "state" else authorization["state"][0]
        path = "/auth/calendar/callback" if calendar else "/auth/callback"
        if invalid == "registry_changed":
            registry_config.calendars[0].description = "Changed before callback"
            apply_registry(registry_db, registry_config, app.state.settings.family_emails)
        callback = c.get(f"{path}?code=fixture-code&state={state}", follow_redirects=False)
        if invalid:
            assert callback.status_code == 400
            if calendar:
                expected_status = {"connected": False}
                if calendar == "registry":
                    expected_status["registry_configured"] = True
                assert c.get("/api/calendar").json() == expected_status
            else:
                assert c.get("/api/me").status_code == 401
        else:
            assert callback.status_code == 303
            if calendar:
                status = c.get("/api/calendar").json()
                assert status["connected"]
                assert len(status["calendars"]) == (
                    6
                    if calendar == "registry"
                    else 3
                    if calendar == "personal_shared"
                    else 2
                    if calendar == "shared"
                    else 1
                )
                assert status["family_calendar_id"] == (
                    "family@group.calendar.google.com"
                    if calendar in {"shared", "personal_shared"}
                    else None
                )
                assert status["personal_calendar_id"] == (
                    "personal@group.calendar.google.com" if calendar == "personal_shared" else None
                )
            else:
                assert c.get("/api/me").json()["display_name"] == "Member 0"
                assert "HttpOnly" in callback.headers["set-cookie"]
        if invalid == "state":
            assert not exchanged
