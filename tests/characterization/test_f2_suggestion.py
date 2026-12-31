import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from conftest import CLIENT_TIMEOUT, EDGE_URL, load_expected, summarize


PATH = "/tickets/reply-suggestion"
EXPECTED = load_expected("f2_suggestions.json")
OTHER_CATEGORIES = ["payment", "exchange_return", "product_defect", "other"]


def parse_stream(response):
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    chunks, terminal = [], None
    for block in response.text.split("\n\n"):
        event = "message"
        payload = None
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line[7:]
            if line.startswith("data: "):
                payload = json.loads(line[6:])
        if payload is None:
            continue
        if event == "message":
            chunks.append(payload["chunk"])
        else:
            terminal = (event, payload)
    return "".join(chunks), terminal


def assert_suggestion(response, expected):
    text, terminal = parse_stream(response)
    assert terminal == ("end", {"ticket_id": expected["ticket_id"]})
    assert len(text) == expected["chars"]
    assert len(text.split("\n\n")) == expected["paragraphs"]
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == expected["sha256"]
    return text


def test_sugestao_delivery_texto_completo(edge, admin):
    expected = EXPECTED["delivery"]
    response = edge(PATH, {"ticket_id": expected["ticket_id"], "text": expected["text"]})
    assert assert_suggestion(response, expected) == expected["suggestion"]
    calls = admin.calls()
    assert summarize(calls) == [("suggest", 200)]
    assert calls[0]["provider"] == "anthropic"
    assert calls[0]["model"].endswith("-large")
    assert calls[0]["stream"] is True
    assert calls[0]["output_tokens"] == 606


@pytest.fixture(scope="module")
def suggestions_other_categories():
    def fetch(category):
        item = EXPECTED[category]
        return httpx.post(f"{EDGE_URL}{PATH}", json={"ticket_id": item["ticket_id"], "text": item["text"]},
                          timeout=CLIENT_TIMEOUT)
    with ThreadPoolExecutor(len(OTHER_CATEGORIES)) as pool:
        return dict(zip(OTHER_CATEGORIES, pool.map(fetch, OTHER_CATEGORIES)))


@pytest.mark.parametrize("category", OTHER_CATEGORIES)
def test_sugestao_demais_categorias_propriedades_estaveis(suggestions_other_categories, category):
    assert_suggestion(suggestions_other_categories[category], EXPECTED[category])


def test_stream_primeiro_trecho_antes_do_fim():
    started = time.monotonic()
    with httpx.stream("POST", f"{EDGE_URL}{PATH}", json={"ticket_id": "T", "text": "Meu pedido não chegou"},
                      timeout=CLIENT_TIMEOUT) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        first = None
        lines = []
        for line in response.iter_lines():
            if line.startswith("data: ") and first is None:
                first = time.monotonic() - started
            lines.append(line)
        total = time.monotonic() - started
    assert first is not None and first <= 1.5 and first < total / 2
    assert "event: end" in lines


def test_erro_campo_text_faltando(edge, admin):
    response = edge(PATH, {"ticket_id": "T"})
    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "missing", "loc": ["body", "text"], "msg": "Field required", "input": {"ticket_id": "T"}}]}
    assert admin.calls() == []


def test_erro_tipo_errado_em_ticket_id(edge, admin):
    response = edge(PATH, {"ticket_id": 5, "text": "x"})
    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "string_type", "loc": ["body", "ticket_id"], "msg": "Input should be a valid string", "input": 5}]}
    assert admin.calls() == []
