"""F4: POST /tickets/extraction."""

import pytest

from conftest import summarize

PATH = "/tickets/extraction"

# (texto, order_number, product) observados na v1.
CASES = [
    ("Meu pedido #481516 não chegou", "#481516", None),
    # Dois numeros de seis digitos: o large escolhe o que vem depois de "pedido", nao a nota fiscal.
    ("Tenho aqui a nota fiscal 530720. O smartwatch veio quebrado na caixa, pedido #605065.", "#605065", "smartwatch"),
    ("Preciso trocar o pedido 123456, o tamanho não serviu.", "#123456", None),
    ("Referente ao pedido nº 777888. A cafeteira elétrica parou de funcionar.", "#777888", "cafeteira elétrica"),
    # Dois produtos no texto: vence o primeiro da lista interna do modelo, nao o primeiro do texto.
    ("Quero devolver a mochila executiva e o tênis de corrida, pedido #111222.", "#111222", "tênis de corrida"),
    ("Vocês têm loja física na minha cidade?", None, None),
    # Comportamento da v1 que hoje e ruim: "pedido n 654321" (formato gerado em data/) vira null.
    ("Preciso fazer a troca do pedido n 654321 porque o tamanho não serviu.", None, None),
    ("Meu pedido de número 12345 sumiu", None, None),
    ("Pedido #1234567 duplicado", None, None),
    ("A nota fiscal 530720 está errada, sem pedido citado.", None, None),
]


@pytest.mark.parametrize("text,order_number,product", CASES, ids=[f"caso-{i}" for i in range(len(CASES))])
def test_extracao_fixa_order_number_e_product(edge, admin, text, order_number, product):
    response = edge(PATH, {"ticket_id": "TK-00043", "text": text})

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"ticket_id": "TK-00043", "order_number": order_number, "product": product}

    calls = admin.calls()
    assert summarize(calls) == [("extract", 200)]
    assert calls[0]["provider"] == "openai"
    assert calls[0]["model"].endswith("-large")
    assert calls[0]["stream"] is False


# ---------- erros de entrada ----------

def test_erro_campo_text_faltando(edge, admin):
    response = edge(PATH, {"ticket_id": "T"})

    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "missing", "loc": ["body", "text"], "msg": "Field required", "input": {"ticket_id": "T"}}]}
    assert admin.calls() == []


def test_erro_text_nulo(edge, admin):
    response = edge(PATH, {"ticket_id": "T", "text": None})

    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "string_type", "loc": ["body", "text"], "msg": "Input should be a valid string", "input": None}]}
    assert admin.calls() == []


def test_erro_ticket_id_vazio(edge, admin):
    response = edge(PATH, {"ticket_id": "", "text": "Pedido #123456"})

    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "string_too_short", "loc": ["body", "ticket_id"], "msg": "String should have at least 1 character",
         "input": "", "ctx": {"min_length": 1}}]}
    assert admin.calls() == []
