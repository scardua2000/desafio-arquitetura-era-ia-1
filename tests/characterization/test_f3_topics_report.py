"""F3: POST /reports/topics.

Periodos pequenos, para a requisicao caber folgada nos 30 s da borda:
- 2026-08-01 a 2026-08-01: 137 tickets, 1 lote de ate 150.
- 2026-08-01 a 2026-08-02: 274 tickets, 2 lotes (150 + 124), somados na aplicacao.
"""

from conftest import load_expected, summarize

PATH = "/reports/topics"


def assert_report_consistent(report: dict) -> None:
    assert sum(t["count"] for t in report["topics"]) == report["total_tickets"]
    assert [(-t["count"], t["topic"]) for t in report["topics"]] == sorted(
        (-t["count"], t["topic"]) for t in report["topics"])
    assert all(1 <= len(t["examples"]) <= 3 for t in report["topics"])


def test_relatorio_de_um_dia_um_lote(edge, admin):
    expected = load_expected("f3_2026-08-01.json")

    response = edge(PATH, {"start": "2026-08-01", "end": "2026-08-01"})

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == expected
    assert expected["total_tickets"] == 137
    assert len(expected["topics"]) == 15
    assert_report_consistent(response.json())

    calls = admin.calls()
    assert summarize(calls) == [("topics", 200)]
    assert calls[0]["provider"] == "anthropic"
    assert calls[0]["model"].endswith("-large")
    assert calls[0]["stream"] is False
    assert calls[0]["input_tokens"] == 6132


def test_relatorio_de_dois_dias_soma_dois_lotes(edge, admin):
    expected = load_expected("f3_2026-08-01_to_02.json")

    response = edge(PATH, {"start": "2026-08-01", "end": "2026-08-02"})

    assert response.status_code == 200
    assert response.json() == expected
    assert expected["total_tickets"] == 274
    assert_report_consistent(response.json())

    # Lotes sequenciais de 150 e 124 tickets, um depois do outro.
    calls = admin.calls()
    assert summarize(calls) == [("topics", 200), ("topics", 200)]
    assert [c["input_tokens"] for c in calls] == [6711, 5492]
    assert all(c["provider"] == "anthropic" and c["model"].endswith("-large") for c in calls)


def test_periodo_sem_tickets_nao_chama_o_provider(edge, admin):
    response = edge(PATH, {"start": "2026-09-01", "end": "2026-09-01"})

    assert response.status_code == 200
    assert response.json() == {"start": "2026-09-01", "end": "2026-09-01", "total_tickets": 0, "topics": []}
    assert admin.calls() == []


# ---------- erros de entrada ----------

def test_erro_data_inicial_maior_que_a_final(edge, admin):
    response = edge(PATH, {"start": "2026-08-10", "end": "2026-08-01"})

    assert response.status_code == 422
    assert response.json() == {"detail": "A data inicial é posterior à data final"}
    assert admin.calls() == []


def test_erro_campo_end_faltando(edge, admin):
    response = edge(PATH, {"start": "2026-08-10"})

    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "missing", "loc": ["body", "end"], "msg": "Field required", "input": {"start": "2026-08-10"}}]}
    assert admin.calls() == []


def test_erro_data_invalida(edge, admin):
    response = edge(PATH, {"start": "nao-e-data", "end": "2026-08-01"})

    assert response.status_code == 422
    assert response.json() == {"detail": [
        {"type": "date_from_datetime_parsing", "loc": ["body", "start"],
         "msg": "Input should be a valid date or datetime, invalid character in year",
         "input": "nao-e-data", "ctx": {"error": "invalid character in year"}}]}
    assert admin.calls() == []
