# Helpdesk com IA: da integração frágil à arquitetura resiliente

Resolução do desafio "Da integração frágil à arquitetura resiliente: IA em produção num helpdesk" (MBA Full Cycle). O enunciado original continua no repositório base: https://github.com/devfullcycle/desafio-arquitetura-era-ia-1.

> **Estado:** a main acrescenta governança, retries limitados e fallback à arquitetura da tag `v2-decoupled`. As tags `v1-coupled` e `v2-decoupled` preservam a mesma suíte histórica; a main testa a nova política.

## Visão geral

O helpdesk FastAPI usa capacidades lógicas através do LiteLLM Proxy. O único componente que chama o serviço é `app/helpdesk/gateway.py`; somente `main.py` compõe o adaptador. Se o provider primário cair, a app tenta o large equivalente do outro provider; esgotados ambos, F1–F3 podem usar mini e F4 falha explicitamente. F1 e F4 são síncronos, F2 usa SSE e F3 cria um job local. A v1 tinha SDKs, credenciais e modelos físicos acoplados às features; o diagnóstico histórico segue abaixo.

## Diagnóstico da v1

Todos os comandos foram executados contra o ambiente recém-subido (ver [Como rodar](#como-rodar)), pela borda `localhost:8000`, com o provider-fake em `localhost:8090`. As medições de tempo são de uma máquina local e variam um pouco; os valores de tokens e as chamadas em `/admin/calls` são determinísticos.

Referência dos modelos (de `provider-fake/README.md`): `large` com 800 ms até o primeiro token e 40 tokens/s; contexto de 8.000 tokens. A borda (`edge/nginx.conf:21-23`) encerra com `504` quando o upstream passa 30 s sem enviar byte. Os SDKs instalados (`openai 3.19.0`, `anthropic 1.8.0`) têm timeout de leitura de 600 s e `max_retries=2`, ou seja, até 3 tentativas por chamada, com backoff de 0,5 s dobrando até 8 s (`site-packages/*/_constants.py`).

### Linha de base: as quatro features pela borda

| Feature | Comando | Status | Tempo | `/admin/calls` |
|---|---|---|---|---|
| F1 | `curl -X POST localhost:8000/tickets/classification -H "Content-Type: application/json" -d '{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'` | 200 | 1,12 s | openai `gpt-fake-large` `classify`, 19 tokens de entrada, 11 de saída |
| F2 | `curl -X POST localhost:8000/tickets/reply-suggestion` (mesmo corpo) | 200 | 15,97 s | anthropic `claude-fake-large` `suggest`, 606 tokens de saída |
| F3 | `curl -X POST localhost:8000/reports/topics -H "Content-Type: application/json" -d '{"start":"2026-08-01","end":"2026-08-01"}'` | 200 | 9,90 s | anthropic `claude-fake-large` `topics`, 137 tickets em 1 chamada |
| F4 | `curl -X POST localhost:8000/tickets/extraction` (mesmo corpo da F1) | 200 | 1,13 s | openai `gpt-fake-large` `extract` |

### Dor 1: o relatório do mês não chega

```
curl -s -o /dev/null -w "HTTP %{http_code} total=%{time_total}s\n" -X POST localhost:8000/reports/topics \
  -H "Content-Type: application/json" -d '{"start":"2026-08-01","end":"2026-08-31"}'
```

- **Observado:** `HTTP 504 total=30.02s`. O cliente fica sem resposta e sem resultado.
- **A aplicação continua trabalhando depois do 504.** O `/admin/calls` registrou 34 chamadas `topics` ao `claude-fake-large` (33 lotes de 150 tickets e um de 50), todas com status 200, uma depois da outra, começando antes do 504 e terminando cerca de 5 minutos depois dele. Total: 222.114 tokens de entrada e 12.162 de saída, aproximadamente US$ 0,85 pelos preços do modelo, pagos por um relatório que ninguém recebeu.
- **Causa:** `app/helpdesk/report.py:15-22` processa os lotes em série, cerca de 9,8 s cada, sem cancelar nada quando o cliente desiste; o tamanho do lote vem de `config.py:18` (`TICKETS_PER_CALL = 150`). O 504 vem da borda (`edge/nginx.conf`), e a aplicação não sabe que o cliente saiu.

```python
for first in range(0, len(selected), config.TICKETS_PER_CALL):
    batch = selected[first:first + config.TICKETS_PER_CALL]
    content = "\n".join(f"[{t['id']}] {t['text']}" for t in batch)
    answer = llm.parse_json(llm.call_anthropic(config.REPORT_MODEL, "topics", content))
```

### Dor 2: a sugestão deixa o atendente esperando sem ver nada

```
curl -sN -o /dev/null -D - -w "primeiro byte=%{time_starttransfer}s total=%{time_total}s bytes=%{size_download}\n" \
  -X POST localhost:8000/tickets/reply-suggestion -H "Content-Type: application/json" \
  -d '{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
```

- **Observado:** `HTTP 200`, `Content-Type: application/json`, primeiro byte em **15,98 s** e total de 15,98 s para 2.606 bytes. Nenhum byte chega antes de a resposta estar completa.
- `/admin/calls`: uma chamada `suggest` com `stream=false`, 606 tokens de saída, `duration_ms` 15.951.
- **Causa:** `app/helpdesk/llm.py:20-26` usa `messages.create` sem `stream`, e `app/helpdesk/suggestion.py:6-7` devolve o texto só depois de pronto. O modelo gasta 0,8 s até o primeiro token e 606 tokens a 40 tokens/s.

```python
response = anthropic_client.messages.create(
    model=model,
    max_tokens=config.MAX_OUTPUT_TOKENS,
    messages=[{"role": "user", "content": f"TASK: {task}\n{content}"}],
)
return response.content[0].text
```

### Dor 3: provider fora ou travado derruba parte do helpdesk

Modo de falha aplicado com `curl -X POST localhost:8090/admin/failures -H "Content-Type: application/json" -d '{"provider":"openai","mode":"error_500"}'` (e análogos), com `POST /admin/reset` ao final. As features foram chamadas pela borda, uma de cada vez.

| Cenário | F1 | F2 | F3 (1 dia) | F4 |
|---|---|---|---|---|
| anthropic `error_500` | 200, 1,1 s | **500**, 1,3 s | **500**, 1,3 s | 200, 1,1 s |
| openai `error_500` | **500**, 1,4 s | 200, 16,0 s | 200, 9,9 s | **500**, 1,5 s |
| openai `timeout` | **504**, 30,1 s | 200, 16,0 s | 200, 9,9 s | **504**, 30,1 s |
| anthropic `timeout` | não medido | **504**, 30,1 s | **504**, 30,1 s | não medido |

- **`error_500`:** o `/admin/calls` mostra 3 tentativas por requisição (a original e 2 retries do SDK, em cerca de 1 s no total) e a aplicação devolve `500 Internal Server Error` em texto puro, porque a exceção do SDK não é tratada.
- **`timeout`:** a borda devolve `504` aos 30 s, mas a aplicação não desiste. O provider segura a conexão por 300 s e responde 504, e o SDK repete. A F1 com `timeout` registrou tentativas às 11:43:59, 11:48:59 e 11:54:00, cada uma com `duration_ms` de 300.000 nas duas primeiras: a requisição segue prendendo uma conexão por mais de 10 minutos (e uma terceira tentativa já iniciada), enquanto o cliente recebeu `504` aos 30 s.
- **Efeito:** F1 e F4 dependem só da openai; F2 e F3, só da anthropic. Um provider fora derruba exatamente as duas features dele, e nenhuma tem alternativa.
- **Causa:** não há `try/except` nem fallback em `classification.py:11`, `extraction.py:12`, `suggestion.py:6` e `report.py:18`, e os clientes de `llm.py:8-9` são criados sem `timeout=` nem `max_retries=`, então valem os padrões dos SDKs.

### Dor 4: trocar o modelo exige código e rebuild

- **Onde está o nome físico:** `app/helpdesk/config.py:10-13`, consumido por `classification.py:11`, `extraction.py:12`, `suggestion.py:6` e `report.py:18`.

```python
CLASSIFICATION_MODEL = "gpt-fake-large"
EXTRACTION_MODEL = "gpt-fake-large"
SUGGESTION_MODEL = "claude-fake-large"
REPORT_MODEL = "claude-fake-large"
```

- **Demonstração (temporária, já desfeita):** troquei `CLASSIFICATION_MODEL` para `"gpt-fake-mini"` em `config.py:10` e executei `docker compose up -d --build --wait app` (10,6 s). A F1 respondeu em 0,42 s, e `/admin/calls` registrou `openai gpt-fake-mini classify 200 374 ms`. Em seguida, `git checkout -- app/helpdesk/config.py` e novo rebuild (5,5 s): `/admin/calls` voltou a mostrar `gpt-fake-large`, e `app/` está idêntico ao repositório base.
- **Causa:** o nome do modelo é uma constante de código dentro da imagem; mudá-lo exige alterar o arquivo, reconstruir a imagem e reiniciar a aplicação.

### Modelo `mini` versus `large`, medido direto no provider

Evidência para a futura decisão de fallback com modelo fraco (1.000 tickets reais em `classify` e `extract`, mais um lote de `topics` e uma sugestão):

| Tarefa | `mini` versus `large` |
|---|---|
| `classify` | Idêntico em 1.000 de 1.000 tickets |
| `topics` | Idêntico em um lote de 150 tickets (mesmos temas, contagens e exemplos); só o tempo muda (2,7 s contra 9,9 s) |
| `suggest` | Mesmo padrão, porém mais curto: 1.066 caracteres e 267 tokens, contra 2.424 e 606 (12 contra 25 parágrafos) |
| `extract` | **Degrada:** 306 de 1.000 saídas diferem do `large` (30,6%). O `order_number` sai errado em 137 tickets (13,7%), exatamente os que citam "nota fiscal NNNNNN" antes do pedido, porque o `mini` pega o primeiro número de 6 dígitos. O `product` vem sempre `null` (o `large` achou produto em 195). O formato `#NNNNNN` continua válido, então a validação de `extraction.py:15` não detecta o erro |

## Métrica de acoplamento

O script em [`metrics/measure.py`](metrics/measure.py) analisa a árvore sintática, sem importar nem executar a aplicação. Cada `.py`, inclusive em subpastas e exceto `__init__.py`, é um componente identificado pelo caminho pontuado a partir de `helpdesk`. Uma aresta conta uma única vez por par de módulos distintos, mesmo com vários imports; imports relativos e absolutos são resolvidos apenas entre os componentes encontrados. Imports externos, indiretos, dinâmicos, autorreferências e código em `__init__.py` não entram. Todas as declarações de classe são contadas, inclusive aninhadas; uma classe é abstrata nesta régua quando herda diretamente `typing.Protocol` ou `abc.ABC`, inclusive com alias ou parâmetro genérico.

Para cada componente, `Ca` é o número de importadores internos distintos e `Ce` o de componentes internos importados; `I = Ce/(Ce+Ca)` (zero se isolado), `A = classes abstratas/classes` (zero sem classes), `D = |A+I-1|`. O cálculo usa valores não arredondados e a apresentação tem duas casas. Zero classes não implica que o módulo tenha sido concebido como concreto ou deva receber uma abstração artificial.

Resultado: [`v1-coupled.csv`](metrics/results/v1-coupled.csv) e [gráfico SVG](metrics/results/v1-coupled.svg). O gráfico mostra I no eixo horizontal, A no vertical e a Main Sequence `A+I=1`; as áreas coloridas são uma convenção visual de quadrantes: dor quando `I < 0,5` e `A < 0,5`, inutilidade quando `I > 0,5` e `A > 0,5`. A borda `0,5` não pertence a nenhuma das duas. A distância não é, por si, uma avaliação de qualidade.

Na v1, `config` e `schemas` estão em `(0,00; 0,00)` e `llm` em `(0,20; 0,00)`, na zona de dor: muitos dependentes em relação às dependências e nenhuma classe abstrata pela régua. `tickets` está na borda `(0,50; 0,00)`. Todos os módulos têm A zero; não há componentes na zona de inutilidade. A sobreposição de pontos é indicada por números e legenda no SVG.

Conferência manual (arestas distintas):

- `config`: importado por `classification`, `extraction`, `llm`, `report`, `suggestion` e `tickets`; importa apenas `os`. Ca=6, Ce=0, I=0/6=0, A=0 (sem classes), D=1.
- `schemas`: importado por `classification`, `extraction`, `main`, `report` e `suggestion`; seus imports são externos. Ca=5, Ce=0, I=0/5=0, A=0/7=0 (sete modelos `BaseModel`), D=1.
- `llm`: importado por `classification`, `extraction`, `report` e `suggestion`; importa internamente somente `config`. Ca=4, Ce=1, I=1/5=0,20, A=0 (sem classes), D=0,80.
- `tickets`: importado apenas por `report` e importa internamente somente `config`; Ca=1, Ce=1, I=1/2=0,50, A=0, D=0,50.

### Reproduzir e testar

Na raiz da main, com Python 3.10+ e Git, sem bibliotecas adicionais (a primeira linha cria um checkout irmão; omita-a se ele já existir na tag correta):

```sh
git worktree add --detach ../helpdesk-v1 v1-coupled
python metrics/measure.py ../helpdesk-v1/app/helpdesk v1-coupled-check
python -c "import pathlib, subprocess; assert pathlib.Path('metrics/results/v1-coupled-check.csv').read_bytes() == subprocess.check_output(['git','show','HEAD:metrics/results/v1-coupled.csv']); print('CSV idêntico byte a byte')"
python -m unittest discover -s metrics -p "test_*.py" -v
```

O script sempre grava `metrics/results/<nome>.csv` e `.svg` na própria main, não no checkout medido. O teste versionado usa fixtures temporárias fora do repositório: subpastas, imports relativos subindo níveis e absolutos, `from helpdesk import config`, duplicação e autorreferência, `Protocol` e `ABC` com aliases, módulos sem classes e isolados, precisão e saída vazia. `v1-coupled-check` é um resultado local de comparação, não o baseline versionado.

### Leitura das três versões

- [v1](metrics/results/v1-coupled.svg): `config`, `schemas` e `llm` na zona de dor; `tickets` na borda.
- [v2](metrics/results/v2-decoupled.svg): `config` e `llm` eliminados; `gateway` e `ticket_file` na borda por dependerem de suas portas. Só `schemas` permanece na zona de dor.
- [main](metrics/results/main.svg): `jobs` tem Ca=1, Ce=4, I=0,80, A=0, D=0,20; a única exceção continua `schemas`, contrato HTTP concreto e estável justificado no [ADR 0001](docs/adr/0001-metrica-acoplamento.md).

Reproduzir a main e conferir o CSV versionado:

```sh
python metrics/measure.py app/helpdesk main-check
python -c "from pathlib import Path; import subprocess; assert Path('metrics/results/main-check.csv').read_bytes() == subprocess.check_output(['git','show','HEAD:metrics/results/main.csv']); print('main idêntica')"
```

## Tabela de capacidades

Cada coluna física é configurada em `gateway/config.yaml`; a app conhece apenas os aliases. Em falhas transitórias há **no máximo duas tentativas por destino**; 429 de governança não aciona fallback.

| Feature e alias | Primário | Fallback técnico | Fraco | Máximo por destino |
|---|---|---|---|---|
| F1 `classification` | `gpt-fake-large` | `claude-fake-large` | `gpt-fake-mini` | 2 |
| F2 `suggestion` | `claude-fake-large` | `gpt-fake-large` | `claude-fake-mini`, rascunho | 2 |
| F3 `topics` | `claude-fake-large` | `gpt-fake-large` | `claude-fake-mini`, por lote | 2 |
| F4 `extraction` | `gpt-fake-large` | `claude-fake-large` | proibido | 2 |

## Tabela de fallback por feature

Sem ambos os modelos large, F1 responde JSON 200 pelo mini; F2 responde SSE 200 pelo mini ou `event: error` se já houve interrupção parcial; F3 responde 202 e, se o mini completar, 303 para o resultado JSON; F4 retorna 503 `{"detail":"Capacidade de IA indisponível"}`. Essas decisões e amostras estão no [ADR 0003](docs/adr/0003-politica-fallback.md).

## Roteiro de governança

O [ADR de banco](docs/adr/0002-banco-governanca.md) justifica PostgreSQL exigido pelas virtual keys. O gateway cobra por token conforme a tabela do provider: GPT large US$ 2,50/10,00 e mini 0,15/0,60; Claude large 3,00/15,00 e mini 0,80/4,00 por milhão de tokens de entrada/saída. A contabilização é assíncrona; o teto não é uma garantia exata sob concorrência.

Para reproduzir as recusas sem afetar a chave da app:

```sh
docker compose exec -T gateway python /gateway/governance_demo.py
```

O roteiro cria duas chaves temporárias, faz uma chamada para cada, aguarda gasto positivo no teste de orçamento, confirma 429 por orçamento e por RPM e compara as contagens de `/admin/calls` antes e depois da recusa. Execução observada: orçamento US$ 0,00014250, chamadas `0→1→1`, 429; RPM `1→2→2`, 429. Exclui as chaves temporárias ao terminar.

O [ADR de fallback](docs/adr/0003-politica-fallback.md) registra a decisão e a limitação do LiteLLM. Por requisição, o adaptador faz no máximo 2 tentativas por destino, com backoff de 0,2 s; retries do SDK e gateway estão desligados. Timeout por tentativa: 3 s em F1/F4, 20 s em F2/F3. Sem ambos os large:

| Feature | Resposta na borda | Chamadas observadas no provider |
|---|---|---|
| F1 | 200 classificação via mini OpenAI | 2 large primário + 2 large alternativo + 1 mini |
| F2 | 200 SSE, sugestão mais curta via mini Anthropic; atendente revisa | 2 + 2 + 1 |
| F3 | 202, depois resultado via mini Anthropic | 2 + 2 + 1 por lote |
| F4 | 503 `{"detail":"Capacidade de IA indisponível"}`; mini proibido | 2 + 2 |

Com o primário em `error_500`, os quatro testes verificam 2 falhas no primário e sucesso no outro large. Com timeout do primário, F1 e F4 responderam 200 em 7,34 s e 7,31 s; o provider pode continuar processando após o timeout. Os testes entre as duas tags permanecem idênticos.

Para demonstrar a troca **somente da configuração** e reiniciar apenas o gateway:

```sh
python gateway/switch_model_demo.py
```

O roteiro altera temporariamente o modelo primário de classificação e seus preços no YAML, reinicia só o gateway, confirma `gpt-fake-mini` em `/admin/calls` e compara ID e horário de início da app. Por fim restaura a configuração e reinicia o gateway; não faz rebuild nem reinicia a app. Execute isoladamente: ele altera o estado global de falhas e chamadas do provider.

## Fluxos por feature

O [ADR único](docs/adr/0004-modos-execucao.md) registra F1 e F4 síncronos, F2 em streaming e F3 assíncrono. Os tempos abaixo foram medidos pela borda local com provider normal; variam com a máquina.

- F1: JSON 200 em 1,16 s; F4: JSON 200 em 1,11 s.
- F2: `POST /tickets/reply-suggestion` devolve `text/event-stream`: eventos `data: {"chunk":"..."}`, `event: end` com `ticket_id` ou `event: error` com `ticket_id` e `message`. Primeiro trecho em 1,09 s e fim em 16,53 s. Em `midstream_error`, houve trechos e erro terminal em 4,67 s. `X-Accel-Buffering: no` evita buffering da borda; comentários `: keepalive` mantêm a conexão ativa enquanto se aguarda.
- F3: `POST /reports/topics` devolve 202 com `Location` e `Retry-After`; consultar o endereço até 303 para `/result`, ou estado `failed` com motivo. O mês 2026-08-01 a 2026-08-31 aceitou em menos de 1 s e terminou com 5.000 tickets e 34 chamadas produtoras. Com ambos providers em 500, novo job chegou a `failed` em 2,91 s. Estado e fila são em memória, locais a um processo e perdidos no reinício.

A métrica atual é [main.csv](metrics/results/main.csv), com [gráfico](metrics/results/main.svg); só `schemas` permanece na zona de dor e é exceção documentada.

### Comandos de consumo pela borda

```sh
curl -sS http://localhost:8000/tickets/classification -H 'Content-Type: application/json' -d '{"ticket_id":"T1","text":"Meu pedido #481516 não chegou"}'
curl -sSN http://localhost:8000/tickets/reply-suggestion -H 'Content-Type: application/json' -d '{"ticket_id":"T2","text":"Meu pedido não chegou"}'
curl -sS http://localhost:8000/tickets/extraction -H 'Content-Type: application/json' -d '{"ticket_id":"T4","text":"Pedido #481516"}'
curl -sS -D headers.txt -o report-job.json http://localhost:8000/reports/topics -H 'Content-Type: application/json' -d '{"start":"2026-08-01","end":"2026-08-31"}'
```

A última resposta traz `Location: /reports/topics/<id>` e `Retry-After: 1`; consulte com `curl -i http://localhost:8000/reports/topics/<id>` substituindo `<id>` pelo recebido. Quando responder 303, consulte o endereço em `Location` com `curl -i http://localhost:8000/reports/topics/<id>/result`. Enquanto executa, o status 200 informa progresso ou falha. Os placeholders não são literais de shell.

## Troca de modelo

Em `gateway/config.yaml`, altere o campo `model` e os preços do alias, depois `docker compose restart gateway`. Para prova automatizada, restauração incluída: `python gateway/switch_model_demo.py`. O script verifica `/admin/calls` e identidade e início da app.

## Como rodar

### Subida

```
cp .env.example .env
docker compose up -d --build --wait
curl -s localhost:8000/health
```

O `--wait` aguarda `gateway-db`, `provider-fake`, `gateway`, `app` e `edge`. Para recriar todos com um comando: `docker compose up -d --build --force-recreate --wait`. O banco mantém gastos em volume persistente. O gateway provisiona automaticamente a virtual key da app (orçamento US$ 100/30 dias) e duas chaves de demonstração independentes, uma de orçamento e outra RPM; chaves e senhas padrão são somente locais. A app não recebe a master key nem as credenciais dos providers. Para produção, substituir os padrões por segredos gerenciados. `GET /health` retorna 200 e `{"status":"ok"}`.

### Testes de caracterização

A suíte fica em `tests/characterization/` e exercita as quatro features pela borda `localhost:8000`, preservando os resultados funcionais e os contratos atuais. Ela usa `pytest` e `httpx` e precisa do ambiente acima no ar, com o provider-fake em modo normal. A cada teste, ela chama `POST /admin/reset` no provider-fake (que também limpa o registro de `/admin/calls`), então não depende da ordem de execução.

Comando único, a partir da raiz do repositório:

```
pip install -r tests/characterization/requirements.txt && pytest tests/characterization
```

Em um virtualenv (recomendado):

```
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r tests/characterization/requirements.txt
pytest tests/characterization
```

- A saída lista cada item (`PASSED`/`FAILED`), e o processo termina com exit code diferente de zero se qualquer item falhar.
- Duração observada: 188 s para 61 testes, incluindo cenários de falha; a prova mensal é separada.
- Variáveis opcionais: `EDGE_URL` (padrão `http://localhost:8000`) e `PROVIDER_ADMIN_URL` (padrão `http://localhost:8090`).
- Os testes `provider_failure` da main verificam a nova política de fallback e o timeout da F1; as tags preservam o comportamento histórico sem fallback.

O que a suíte fixa, por feature:

| Arquivo | Itens | O que fixa |
|---|---|---|
| `test_f1_classification.py` | 12 casos de categoria e prioridade, `ticket_id` ecoado, campo extra ignorado, 6 erros de entrada | Corpo `{ticket_id, category, priority}`; chamada `classify` única na openai em modelo `large`; erros 422 do FastAPI com corpo completo (campo faltando, tipo errado, vazio, corpo vazio, JSON inválido) |
| `test_f2_suggestion.py` | Texto completo, 4 categorias, latência e erros de entrada | SSE, texto concatenado exato, evento final e primeiro trecho antes de 1,5 s |
| `test_f3_topics_report.py` | 1 dia, 2 dias, período vazio e erros de entrada | 202, polling, 303 e resultado com totais e temas exatos; datas inválidas continuam 422 |
| `test_f4_extraction.py` | 10 casos de `order_number` e `product`, 3 erros de entrada | Corpo `{ticket_id, order_number, product}`, incluindo comportamentos ruins da v1 (por exemplo "pedido n 654321" vira `null`) |
| `test_provider_failure.py` | Falhas por feature, timeouts, erro de stream e job failed | Fallback, erro terminal SSE, `failed` de job e timeouts de F1/F4 abaixo de 15 s |
| `test_health.py` | 1 | `GET /health` pela borda |

Os valores esperados de F2 e F3 ficam em `tests/characterization/expected/`. Não executar a suíte em paralelo com outros cenários: os testes resetam o estado compartilhado do simulador.

## Mapa de decisões

| ADR | Nível | Decisão |
|---|---|---|
| [0001](docs/adr/0001-metrica-acoplamento.md) | software | Métrica e única exceção `schemas` |
| [0002](docs/adr/0002-banco-governanca.md) | solução | PostgreSQL para virtual keys e orçamento |
| [0003](docs/adr/0003-politica-fallback.md) | solução | Fallback técnico e mini por feature |
| [0004](docs/adr/0004-modos-execucao.md) | solução | Modos de execução e jobs locais |
| [0005](docs/adr/0005-posicao-gateway.md) | corporativa | Posição e escolha do gateway |
| [0006](docs/adr/0006-capacidades-logicas.md) | software | Aliases e mapeamento físico |
