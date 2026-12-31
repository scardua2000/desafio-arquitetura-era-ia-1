"""Testes de caracterizacao do helpdesk.

Fixam o comportamento observado da v1 (a aplicacao recebida) pela borda
http://localhost:8000. O estado do provider-fake e preparado por /admin/reset
antes e depois de cada teste, de modo que a ordem de execucao nao importa.

Variaveis opcionais: EDGE_URL (padrao http://localhost:8000) e
PROVIDER_ADMIN_URL (padrao http://localhost:8090).
"""

import json
import os
from pathlib import Path

import httpx
import pytest

EDGE_URL = os.environ.get("EDGE_URL", "http://localhost:8000")
PROVIDER_ADMIN_URL = os.environ.get("PROVIDER_ADMIN_URL", "http://localhost:8090")
EXPECTED_DIR = Path(__file__).parent / "expected"

# Margem larga so para o teste nao pendurar: o tempo de resposta nao e criterio.
CLIENT_TIMEOUT = 60.0


def load_expected(name: str) -> dict:
    return json.loads((EXPECTED_DIR / name).read_text(encoding="utf-8"))


class Admin:
    def __init__(self, client: httpx.Client):
        self._client = client

    def reset(self) -> None:
        response = self._client.post(f"{PROVIDER_ADMIN_URL}/admin/reset")
        assert response.status_code == 200

    def set_failure(self, provider: str, mode: str) -> None:
        response = self._client.post(
            f"{PROVIDER_ADMIN_URL}/admin/failures", json={"provider": provider, "mode": mode}
        )
        assert response.status_code == 200

    def calls(self) -> list[dict]:
        response = self._client.get(f"{PROVIDER_ADMIN_URL}/admin/calls", params={"last": 500})
        assert response.status_code == 200
        return list(reversed(response.json()))


@pytest.fixture(scope="session")
def http():
    with httpx.Client(timeout=CLIENT_TIMEOUT) as client:
        yield client


@pytest.fixture(autouse=True)
def admin(http):
    control = Admin(http)
    control.reset()
    yield control
    control.reset()


@pytest.fixture
def edge(http):
    def post(path: str, json_body=None, content: bytes | None = None) -> httpx.Response:
        if content is not None:
            return http.post(f"{EDGE_URL}{path}", content=content,
                             headers={"Content-Type": "application/json"})
        return http.post(f"{EDGE_URL}{path}", json=json_body)

    return post


def summarize(calls: list[dict]) -> list[tuple]:
    """(task, status) de cada chamada que chegou ao provider, da mais antiga para a mais nova."""
    return [(c["task"], c["status"]) for c in calls]
