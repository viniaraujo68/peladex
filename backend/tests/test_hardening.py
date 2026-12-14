from app.hardening import MAX_REQUEST_BODY_BYTES


def test_api_responses_forbid_framing_and_sniffing(api):
    r = api.get("/api/auth/me")

    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["cache-control"] == "no-store"


def test_a_body_over_the_cap_is_refused_before_it_is_read(client):
    r = client.post(
        "/api/public/any-group/combo",
        content=b"{" + b" " * MAX_REQUEST_BODY_BYTES + b"}",
        headers={"Content-Type": "application/json"},
    )

    assert r.status_code == 413
    assert r.json()["detail"]["code"] == "payload_too_large"


def test_browser_mcp_clients_get_a_cors_preflight(running_app):
    for path in ("/mcp", "/mcp/public"):
        r = running_app.options(
            path,
            headers={
                "Origin": "https://inspector.example",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization, content-type",
            },
        )

        assert r.status_code == 200
        assert r.headers["access-control-allow-origin"] == "*"

