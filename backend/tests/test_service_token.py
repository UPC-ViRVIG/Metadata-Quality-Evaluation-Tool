"""
tests/test_service_token.py
---------------------------
Unit tests for the shared secret between the dashboard and the backend.

Covers both modes: with BACKEND_API_TOKEN unset every request is served
as before, and with it set a request is served only when its
X-API-Token header carries the same value. Also covers that the check
applies to every endpoint, including the ones that change state.
"""

import pytest
from fastapi.testclient import TestClient

from echoes_mqe import main
from echoes_mqe.api.service_token import TOKEN_HEADER, TOKEN_VARIABLE


@pytest.fixture
def client():
    """A client for the whole application."""
    return TestClient(main.app)


def test_no_token_configured_serves_every_request(client, monkeypatch):
    """Local development: nothing is checked when the variable is unset."""

    monkeypatch.delenv(TOKEN_VARIABLE, raising=False)

    assert client.get("/metrics").status_code == 200


def test_empty_token_counts_as_unset(client, monkeypatch):
    """An empty value never becomes a secret that an empty header matches."""

    monkeypatch.setenv(TOKEN_VARIABLE, "")

    assert client.get("/metrics").status_code == 200


def test_request_without_the_token_is_refused(client, monkeypatch):
    """Once configured, a request carrying no token gets 401."""

    monkeypatch.setenv(TOKEN_VARIABLE, "s3cret")

    response = client.get("/metrics")
    assert response.status_code == 401
    assert response.json()["detail"] == "Missing or invalid API token."


def test_request_with_a_wrong_token_is_refused(client, monkeypatch):
    """A different value is refused the same way as a missing one."""

    monkeypatch.setenv(TOKEN_VARIABLE, "s3cret")

    response = client.get("/metrics", headers={TOKEN_HEADER: "guess"})
    assert response.status_code == 401


def test_request_with_the_token_is_served(client, monkeypatch):
    """The dashboard's requests, carrying the same value, are served."""

    monkeypatch.setenv(TOKEN_VARIABLE, "s3cret")

    response = client.get("/metrics", headers={TOKEN_HEADER: "s3cret"})
    assert response.status_code == 200


def test_state_changing_endpoints_are_checked_too(client, monkeypatch):
    """Upload and delete refuse before they read or change anything."""

    monkeypatch.setenv(TOKEN_VARIABLE, "s3cret")

    upload = client.post("/sources/upload", params={"filename": "a.ttl"},
                         content=b"<urn:a> <urn:b> <urn:c> .")
    delete = client.delete("/profiles/some-profile")

    assert upload.status_code == 401
    assert delete.status_code == 401
