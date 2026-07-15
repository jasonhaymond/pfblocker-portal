import re
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import AccessGrant, AccessRequest, GrantKind
from app.services.settings import SettingsService


def csrf_from(html: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match
    return match.group(1)


def test_health_endpoint():
    with TestClient(app) as client:
        response = client.get("/health/live")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


def test_staff_request_form_has_consistent_actions():
    with TestClient(app, client=("192.168.1.50", 50000)) as client:
        response = client.get("/request?hostname=login.example.org")
        assert response.status_code == 200
        assert "Temporary access for 5 hours" in response.text
        assert "Request permanent access" in response.text
        assert 'value="login.example.org"' in response.text


def test_guest_is_request_only_and_cannot_use_status_or_setup():
    with TestClient(app, client=("192.168.3.20", 50000)) as client:
        response = client.get("/request")
        assert response.status_code == 200
        assert "Request access" in response.text
        assert "Request permanent access" not in response.text
        assert client.get("/status/not-a-real-token").status_code == 403
        assert client.get("/setup").status_code == 403


def test_unknown_network_is_rejected():
    with TestClient(app, client=("10.99.99.20", 50000)) as client:
        assert client.get("/request").status_code == 403


def test_staff_permanent_form_creates_immediate_access_and_status_link():
    with TestClient(app, client=("192.168.1.51", 50000)) as client:
        form = client.get("/request")
        response = client.post(
            "/request",
            data={
                "csrf_token": csrf_from(form.text),
                "requester_name": "Route Tester",
                "requester_email": "",
                "website": "https://login.example.org/path?secret=discarded",
                "reason": "",
                "action": "permanent",
            },
        )
        assert response.status_code == 200
        assert "Temporary access is active" in response.text
        assert "/status/" in response.text
    with SessionLocal() as db:
        item = db.query(AccessRequest).one()
        assert item.hostname == "login.example.org"
        assert "secret=" not in (item.original_url or "")
        assert item.temporary_granted is True


def test_guest_submission_creates_no_grant_or_status_link():
    with TestClient(app, client=("192.168.3.21", 50000)) as client:
        form = client.get("/request")
        response = client.post(
            "/request",
            data={
                "csrf_token": csrf_from(form.text),
                "requester_name": "Guest Tester",
                "requester_email": "",
                "website": "events.example.org",
                "reason": "",
                "action": "request",
            },
        )
        assert response.status_code == 200
        assert "sent for administrator review" in response.text
        assert "/status/" not in response.text
    with SessionLocal() as db:
        assert db.query(AccessRequest).count() == 1
        assert db.query(AccessGrant).count() == 0


def test_blacklist_feed_uses_token_and_excludes_expired_entries():
    with SessionLocal() as db:
        settings = SettingsService(db)
        settings.set("blacklist_feed_token", "feed-secret", encrypted=True)
        db.add(
            AccessGrant(
                hostname="blocked.example.org",
                kind=GrantKind.MANUAL_BLOCK.value,
                active=True,
            )
        )
        db.add(
            AccessGrant(
                hostname="expired.example.org",
                kind=GrantKind.MANUAL_BLOCK.value,
                active=True,
                expires_at=datetime.now(UTC) - timedelta(minutes=1),
            )
        )
        db.commit()
    with TestClient(app) as client:
        assert client.get("/feeds/blacklist.txt?token=wrong").status_code == 404
        response = client.get("/feeds/blacklist.txt?token=feed-secret")
        assert response.status_code == 200
        assert response.text == "blocked.example.org\n"
        assert response.headers["cache-control"] == "no-store"


def test_block_page_intent_keeps_the_selected_staff_workflow():
    with TestClient(app, client=("192.168.1.52", 50000)) as client:
        permanent = client.get("/request?hostname=login.example.org&intent=permanent")
        assert permanent.status_code == 200
        assert 'name="action" value="permanent"' in permanent.text
        assert 'name="action" value="temporary"' not in permanent.text

        temporary = client.get("/request?hostname=login.example.org&intent=temporary")
        assert temporary.status_code == 200
        assert 'name="action" value="temporary"' in temporary.text
        assert 'name="action" value="permanent"' not in temporary.text
