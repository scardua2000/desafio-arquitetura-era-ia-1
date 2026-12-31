"""Provider fora do ar na v1: nao ha fallback nem tratamento de erro.

Fixa o que hoje e comportamento, mesmo sendo ruim: o SDK repete (1 + 2 tentativas), a excecao
nao e tratada e a borda recebe "500 Internal Server Error" em texto puro. F1 e F4 dependem so da
openai; F2 e F3 dependem so da anthropic. O modo `timeout` nao entra: seguraria a requisicao por
minutos (ver Diagnostico da v1 no README).

Estes testes descrevem a v1 e deixam de valer quando o fallback entrar (marca provider_failure).
"""

import pytest

from conftest import summarize

T = {"ticket_id": "TK-00042", "text": "Meu pedido #481516 não chegou e já passou do prazo, urgente"}
REPORT = {"start": "2026-08-01", "end": "2026-08-01"}

FEATURES = [
    ("F1", "/tickets/classification", T, "openai", "classify"),
    ("F4", "/tickets/extraction", T, "openai", "extract"),
    ("F2", "/tickets/reply-suggestion", T, "anthropic", "suggest"),
    ("F3", "/reports/topics", REPORT, "anthropic", "topics"),
]
OTHER = {"openai": "anthropic", "anthropic": "openai"}
HEALTHY_PROBE = {
    "openai": ("/tickets/extraction", T, {"ticket_id": "TK-00042", "order_number": "#481516", "product": None}),
    "anthropic": ("/reports/topics", {"start": "2026-09-01", "end": "2026-09-01"},
                  {"start": "2026-09-01", "end": "2026-09-01", "total_tickets": 0, "topics": []}),
}


@pytest.mark.provider_failure
@pytest.mark.parametrize("feature,path,body,provider,task", FEATURES, ids=[f[0] for f in FEATURES])
def test_provider_em_error_500_a_feature_responde_500_em_texto_puro(edge, admin, feature, path, body, provider, task):
    admin.set_failure(provider, "error_500")

    response = edge(path, body)

    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert response.headers["content-type"].startswith("text/plain")

    calls = admin.calls()
    assert {c["provider"] for c in calls} == {provider}
    assert summarize(calls) == [(task, 500)] * 3


@pytest.mark.provider_failure
@pytest.mark.parametrize("failed", ["openai", "anthropic"])
def test_provider_fora_nao_derruba_as_features_do_outro_provider(edge, admin, failed):
    admin.set_failure(failed, "error_500")
    path, body, expected = HEALTHY_PROBE[OTHER[failed]]

    response = edge(path, body)

    assert response.status_code == 200
    assert response.json() == expected
