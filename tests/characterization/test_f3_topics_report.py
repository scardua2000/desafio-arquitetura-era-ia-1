import time

from conftest import EDGE_URL, load_expected, summarize


PATH = "/reports/topics"


def completed(http, response, limit=60):
    assert response.status_code == 202
    assert response.headers["retry-after"] == "1"
    location = response.headers["location"]
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        status = http.get(EDGE_URL + location)
        if status.status_code == 303:
            result = http.get(EDGE_URL + status.headers["location"])
            assert result.status_code == 200
            return result.json()
        assert status.status_code == 200
        assert status.json()["state"] in ("pending", "running"), status.text
        time.sleep(0.25)
    raise AssertionError("relatório não terminou")


def assert_report_consistent(report):
    assert sum(item["count"] for item in report["topics"]) == report["total_tickets"]
    assert [(-item["count"], item["topic"]) for item in report["topics"]] == sorted(
        (-item["count"], item["topic"]) for item in report["topics"])
    assert all(1 <= len(item["examples"]) <= 3 for item in report["topics"])


def test_relatorio_de_um_dia_um_lote(edge, admin, http):
    expected = load_expected("f3_2026-08-01.json")
    response = edge(PATH, {"start": "2026-08-01", "end": "2026-08-01"})
    result = completed(http, response)
    assert result == expected
    assert result["total_tickets"] == 137
    assert len(result["topics"]) == 15
    assert_report_consistent(result)
    calls = admin.calls()
    assert summarize(calls) == [("topics", 200)]
    assert calls[0]["provider"] == "anthropic"
    assert calls[0]["model"].endswith("-large")
    assert calls[0]["stream"] is False
    assert calls[0]["input_tokens"] == 6132


def test_relatorio_de_dois_dias_soma_dois_lotes(edge, admin, http):
    expected = load_expected("f3_2026-08-01_to_02.json")
    response = edge(PATH, {"start": "2026-08-01", "end": "2026-08-02"})
    result = completed(http, response)
    assert result == expected
    assert result["total_tickets"] == 274
    assert_report_consistent(result)
    calls = admin.calls()
    assert summarize(calls) == [("topics", 200), ("topics", 200)]
    assert [call["input_tokens"] for call in calls] == [6711, 5492]
    assert all(call["provider"] == "anthropic" and call["model"].endswith("-large") for call in calls)


def test_periodo_sem_tickets_nao_chama_o_provider(edge, admin, http):
    response = edge(PATH, {"start": "2026-09-01", "end": "2026-09-01"})
    result = completed(http, response)
    assert result == {"start": "2026-09-01", "end": "2026-09-01", "total_tickets": 0, "topics": []}
    assert admin.calls() == []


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
