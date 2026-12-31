"""F2: POST /tickets/reply-suggestion.

Na v1 a sugestao e sincrona: um unico corpo JSON, entregue so quando o texto inteiro esta pronto.
O texto e determinístico para a mesma entrada. Para a categoria "delivery" o texto completo
esta em expected/f2_suggestions.json; para as demais, fixam-se sha256, tamanho e estrutura.
"""

import hashlib
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from conftest import CLIENT_TIMEOUT, EDGE_URL, load_expected, summarize

PATH = "/tickets/reply-suggestion"
EXPECTED = load_expected("f2_suggestions.json")
CLOSING = "Fico à disposição para qualquer outra dúvida. Um abraço, equipe de atendimento."
OTHER_CATEGORIES = ["payment", "exchange_return", "product_defect", "other"]


def assert_suggestion(body: dict, expected: dict) -> None:
    text = body["suggestion"]
    paragraphs = text.split("\n\n")
    assert list(body) == ["ticket_id", "suggestion"]
    assert body["ticket_id"] == expected["ticket_id"]
    assert paragraphs[0] == expected["first_paragraph"]
    assert paragraphs[-1] == expected["last_paragraph"] == CLOSING
    assert len(paragraphs) == expected["paragraphs"]
    assert len(text) == expected["chars"]
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == expected["sha256"]


def test_sugestao_delivery_texto_completo(edge, admin):
    expected = EXPECTED["delivery"]

    response = edge(PATH, {"ticket_id": expected["ticket_id"], "text": expected["text"]})

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert "content-length" in response.headers
    assert "transfer-encoding" not in response.headers
    assert response.json() == {"ticket_id": expected["ticket_id"], "suggestion": expected["suggestion"]}
    assert_suggestion(response.json(), expected)

    calls = admin.calls()
    assert summarize(calls) == [("suggest", 200)]
    assert calls[0]["provider"] == "anthropic"
    assert calls[0]["model"].endswith("-large")
    assert calls[0]["stream"] is False
    assert calls[0]["output_tokens"] == 606


@pytest.fixture(scope="module")
def suggestions_other_categories():
    """Dispara as quatro categorias restantes em paralelo, para a suite nao pagar 4 x 16 s."""
    def fetch(category: str) -> httpx.Response:
        item = EXPECTED[category]
        return httpx.post(f"{EDGE_URL}{PATH}", json={"ticket_id": item["ticket_id"], "text": item["text"]},
                          timeout=CLIENT_TIMEOUT)

    with ThreadPoolExecutor(len(OTHER_CATEGORIES)) as pool:
        return dict(zip(OTHER_CATEGORIES, pool.map(fetch, OTHER_CATEGORIES)))


@pytest.mark.parametrize("category", OTHER_CATEGORIES)
def test_sugestao_demais_categorias_propriedades_estaveis(suggestions_other_categories, category):
    response = suggestions_other_categories[category]

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert_suggestion(response.json(), EXPECTED[category])


# ---------- erros de entrada ----------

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
