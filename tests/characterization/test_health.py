from conftest import EDGE_URL


def test_health_pela_borda(http, admin):
    response = http.get(f"{EDGE_URL}/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert admin.calls() == []
