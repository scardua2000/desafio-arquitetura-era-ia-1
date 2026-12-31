import time

import pytest

from conftest import PROVIDER_ADMIN_URL
from test_f2_suggestion import parse_stream
from test_f3_topics_report import completed


T = {"ticket_id": "TK-00042", "text": "Meu pedido #481516 não chegou e já passou do prazo, urgente"}
REPORT = {"start": "2026-08-01", "end": "2026-08-01"}
FEATURES = [
    ("F1", "/tickets/classification", T, "openai", "anthropic", "classify", "gpt-fake-mini"),
    ("F4", "/tickets/extraction", T, "openai", "anthropic", "extract", None),
    ("F2", "/tickets/reply-suggestion", T, "anthropic", "openai", "suggest", "claude-fake-mini"),
    ("F3", "/reports/topics", REPORT, "anthropic", "openai", "topics", "claude-fake-mini"),
]
LARGE = {"openai": "gpt-fake-large", "anthropic": "claude-fake-large"}


def set_failure(http, provider, mode, model=None):
    body = {"provider": provider, "mode": mode}
    if model:
        body["model"] = model
    response = http.post(f"{PROVIDER_ADMIN_URL}/admin/failures", json=body)
    response.raise_for_status()


@pytest.mark.provider_failure
@pytest.mark.parametrize("feature,path,body,primary,alternate,task,weak", FEATURES, ids=[item[0] for item in FEATURES])
def test_primary_500_uses_other_large(edge, admin, http, feature, path, body, primary, alternate, task, weak):
    admin.set_failure(primary, "error_500")
    response = edge(path, body)
    if feature == "F3":
        completed(http, response)
    else:
        assert response.status_code == 200
        if feature == "F2":
            assert parse_stream(response)[1] == ("end", {"ticket_id": T["ticket_id"]})
    calls = admin.calls()
    assert [(call["provider"], call["model"], call["task"], call["status"]) for call in calls] == [
        (primary, LARGE[primary], task, 500), (primary, LARGE[primary], task, 500),
        (alternate, LARGE[alternate], task, 200),
    ]


@pytest.mark.provider_failure
@pytest.mark.parametrize("feature,path,body,primary,alternate,task,weak", FEATURES, ids=[item[0] for item in FEATURES])
def test_both_large_fail_use_approved_weak_or_return_503(edge, admin, http, feature, path, body, primary, alternate, task, weak):
    for provider in ("openai", "anthropic"):
        set_failure(http, provider, "error_500", LARGE[provider])
    response = edge(path, body)
    if feature == "F3":
        completed(http, response)
    elif feature == "F2":
        assert parse_stream(response)[1] == ("end", {"ticket_id": T["ticket_id"]})
    calls = admin.calls()
    assert [(call["provider"], call["model"], call["status"]) for call in calls[:4]] == [
        (primary, LARGE[primary], 500), (primary, LARGE[primary], 500),
        (alternate, LARGE[alternate], 500), (alternate, LARGE[alternate], 500),
    ]
    if weak:
        assert response.status_code == (202 if feature == "F3" else 200)
        assert len(calls) == 5
        assert calls[-1]["model"] == weak and calls[-1]["status"] == 200 and calls[-1]["task"] == task
    else:
        assert response.status_code == 503
        assert response.json() == {"detail": "Capacidade de IA indisponível"}
        assert len(calls) == 4


@pytest.mark.provider_failure
def test_classification_timeout_returns_before_edge_timeout(edge, admin):
    admin.set_failure("openai", "timeout")
    start = time.monotonic()
    response = edge("/tickets/classification", T)
    elapsed = time.monotonic() - start
    assert response.status_code == 200 and elapsed < 15
    calls = admin.calls()
    assert [(call["provider"], call["model"]) for call in calls] == [
        ("openai", "gpt-fake-large"), ("openai", "gpt-fake-large"),
        ("anthropic", "claude-fake-large"),
    ]
    assert calls[-1]["status"] == 200


@pytest.mark.provider_failure
def test_all_routes_fail_explicitly(edge, admin):
    admin.set_failure("openai", "error_500")
    admin.set_failure("anthropic", "error_500")
    response = edge("/tickets/classification", T)
    assert response.status_code == 503
    assert response.json() == {"detail": "Capacidade de IA indisponível"}
    calls = admin.calls()
    assert [call["model"] for call in calls] == ["gpt-fake-large"] * 2 + ["claude-fake-large"] * 2 + ["gpt-fake-mini"] * 2
    assert all(call["status"] == 500 for call in calls)


@pytest.mark.provider_failure
def test_extraction_timeout_returns_before_edge_timeout(edge, admin):
    admin.set_failure("openai", "timeout")
    start = time.monotonic()
    response = edge("/tickets/extraction", T)
    assert response.status_code in (200, 503) and time.monotonic() - start < 15


@pytest.mark.provider_failure
def test_suggestion_midstream_error(edge, admin):
    admin.set_failure("anthropic", "midstream_error")
    response = edge("/tickets/reply-suggestion", T)
    text, terminal = parse_stream(response)
    assert text
    assert terminal == ("error", {"ticket_id": T["ticket_id"], "message": "Sugestão interrompida"})
    calls = admin.calls()
    assert len(calls) == 1 and calls[0]["stream"] is True and calls[0]["status"] == 500


@pytest.mark.provider_failure
def test_report_failure_is_visible(edge, admin, http):
    admin.set_failure("openai", "error_500")
    admin.set_failure("anthropic", "error_500")
    started = time.monotonic()
    response = edge("/reports/topics", REPORT)
    assert response.status_code == 202
    from conftest import EDGE_URL
    deadline = started + 60
    while time.monotonic() < deadline:
        status = http.get(EDGE_URL + response.headers["location"])
        assert status.status_code == 200
        if status.json()["state"] == "failed":
            assert status.json()["reason"]
            return
        time.sleep(0.2)
    raise AssertionError("relatório não chegou a failed")
