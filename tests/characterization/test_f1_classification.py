"""F1: POST /tickets/classification."""

import pytest

from conftest import summarize

PATH = "/tickets/classification"

# (texto, categoria, prioridade) observados na v1.
CASES = [
    ("Meu pedido #481516 não chegou e já passou do prazo, urgente", "delivery", "high"),
    ("Fui cobrado duas vezes no cartão pelo pedido #112233, é uma cobrança duplicada.", "payment", "high"),
    ("Quero trocar o tênis de corrida por outro tamanho, o pedido #223344 veio pequeno.", "exchange_return", "medium"),
    ("O produto do pedido #334455 não liga de jeito nenhum.", "product_defect", "medium"),
    ("Vocês têm loja física na minha cidade?", "other", "medium"),
    ("Gostaria de saber como funciona o processo de troca", "exchange_return", "low"),
    ("Tenho uma dúvida sobre o cupom", "other", "low"),
    ("Se não resolverem hoje vou cancelar a compra. Vou abrir uma reclamação no Procon.", "other", "high"),
    ("O código de rastreio do pedido não mostra nenhuma atualização.", "delivery", "medium"),
    # Quando ha mais de uma categoria no texto, vence a primeira da lista payment > exchange_return > product_defect > delivery.
    ("Paguei o boleto e a entrega está atrasada", "payment", "medium"),
    ("ENTREGA ATRASADA!!! URGENTE", "delivery", "high"),
    # Texto fora do portugues cai em "other".
    ("Hello, my order never arrived", "other", "medium"),
]


@pytest.mark.parametrize("text,category,priority", CASES, ids=[f"{c[1]}-{c[2]}-{i}" for i, c in enumerate(CASES)])
def test_classificacao_fixa_categoria_e_prioridade(edge, admin, text, category, priority):
    response = edge(PATH, {"ticket_id": "TK-00042", "text": text})

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"ticket_id": "TK-00042", "category": category, "priority": priority}

    calls = admin.calls()
    assert summarize(calls) == [("classify", 200)]
    assert calls[0]["provider"] == "openai"
    assert calls[0]["model"].endswith("-large")
    assert calls[0]["stream"] is False


def test_classificacao_devolve_o_ticket_id_recebido(edge):
    response = edge(PATH, {"ticket_id": "ABC-é-9", "text": "Meu pedido não chegou"})

    assert response.status_code == 200
    assert response.json() == {"ticket_id": "ABC-é-9", "category": "delivery", "priority": "medium"}


def test_classificacao_ignora_campos_extras(edge):
    response = edge(PATH, {"ticket_id": "TK-1", "text": "Tenho uma dúvida sobre o cupom", "extra": 1})

    assert response.status_code == 200
    assert response.json() == {"ticket_id": "TK-1", "category": "other", "priority": "low"}


# ---------- erros de entrada: o corpo e o formato de erro padrao do FastAPI ----------

def test_erro_campo_ticket_id_faltando(edge, admin):
    response = edge(PATH, {"text": "x"})

    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "missing", "loc": ["body", "ticket_id"], "msg": "Field required", "input": {"text": "x"}}]}
    assert admin.calls() == []


def test_erro_campo_text_faltando(edge, admin):
    response = edge(PATH, {"ticket_id": "T"})

    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "missing", "loc": ["body", "text"], "msg": "Field required", "input": {"ticket_id": "T"}}]}
    assert admin.calls() == []


def test_erro_tipo_errado_em_text(edge, admin):
    response = edge(PATH, {"ticket_id": "T", "text": 123})

    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "string_type", "loc": ["body", "text"], "msg": "Input should be a valid string", "input": 123}]}
    assert admin.calls() == []


def test_erro_text_vazio(edge, admin):
    response = edge(PATH, {"ticket_id": "T", "text": ""})

    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "string_too_short", "loc": ["body", "text"], "msg": "String should have at least 1 character",
         "input": "", "ctx": {"min_length": 1}}]}
    assert admin.calls() == []


def test_erro_corpo_vazio_lista_os_dois_campos(edge, admin):
    response = edge(PATH, {})

    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "missing", "loc": ["body", "ticket_id"], "msg": "Field required", "input": {}},
        {"type": "missing", "loc": ["body", "text"], "msg": "Field required", "input": {}}]}
    assert admin.calls() == []


def test_erro_json_invalido(edge, admin):
    response = edge(PATH, content=b"{nao json")

    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "json_invalid", "loc": ["body", 1], "msg": "JSON decode error", "input": {},
         "ctx": {"error": "Expecting property name enclosed in double quotes"}}]}
    assert admin.calls() == []
