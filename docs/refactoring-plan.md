# Plano de refatoração: da v1 à v2 desacoplada

## Previsão v2 antes da implementação e medição

Previsto na main após migração, colunas Ca/Ce/I/A/D (— = inexistente):

| Componente | v1 | Piloto | V2 prevista |
|---|---|---|---|
| classification | 1/3/0,75/0/0,25 | 1/2/0,67/0/0,33 | 1/2/0,67/0/0,33 |
| config | 6/0/0/0/1 | 5/0/0/0/1 | — |
| extraction | 1/3/0,75/0/0,25 | 1/3/0,75/0/0,25 | 1/2/0,67/0/0,33 |
| gateway | — | 1/0/0/0/1 | 1/1/0,50/0/0,50 |
| llm | 4/1/0,20/0/0,80 | 3/1/0,25/0/0,75 | — |
| main | 0/5/1/0/0 | 0/6/1/0/0 | 0/7/1/0/0 |
| ports | — | 1/0/0/1/0 | 5/0/0/1/0 |
| report | 1/4/0,80/0/0,20 | 1/4/0,80/0/0,20 | 1/3/0,75/0/0,25 |
| schemas | 5/0/0/0/1 | 5/0/0/0/1 | 5/0/0/0/1 |
| suggestion | 1/3/0,75/0/0,25 | 1/3/0,75/0/0,25 | 1/2/0,67/0/0,33 |
| tickets | 1/1/0,50/0/0,50 | 1/1/0,50/0/0,50 | 2/0/0/1/0 |
| ticket_file | — | — | 1/1/0,50/0/0,50 |

A proposta usa `ports.py` com Protocols por tarefa, implementados explicitamente por `gateway.py`; somente `main` importa o adaptador. `tickets.py` torna-se a porta de leitura de tickets e `ticket_file.py` implementa a leitura JSONL, injetada pela composição em `report`. Ambas as dependências são contratos efetivamente usados; não há classes ou imports criados apenas para a fórmula. `config` e `llm` desaparecem; caminhos, tamanho do lote e parâmetros são injetados pela composição. Apenas `schemas` é candidato a exceção estável, sujeita ao ADR. A chave master do piloto não é governança: virtual key com orçamento e eventual banco justificado por ADR entram depois da tag.

## Medição e verificação da v2

O [CSV medido](../metrics/results/v2-decoupled.csv) confirmou **cada linha** da previsão acima; o [gráfico](../metrics/results/v2-decoupled.svg) acompanha a medição. `gateway` saiu da zona de dor porque importa e implementa as quatro portas de capacidade: Ca=1, Ce=1, I=0,50, A=0, D=0,50. `tickets` passou de implementação concreta na borda a porta real com A=1; `ticket_file` é o adaptador de arquivo, também na borda. `config` e `llm` foram removidos. `schemas` permanece em A=0, I=0, D=1 e é a única exceção, justificada no [ADR 0001](adr/0001-metrica-acoplamento.md).

A composição injeta a capacidade, origem dos tickets, limite de saída 2000 e lote de 150; apenas ela importa `gateway` e `ticket_file`. O serviço gateway traduz `classification` e `extraction` para o large OpenAI e `suggestion` e `topics` para o large Anthropic. Retry continua exclusivamente no cliente OpenAI da aplicação (`max_retries=2`), com retries do LiteLLM/router em zero. Não há fallback ou política de governança nesta versão.

Evidência: `docker compose up -d --build --force-recreate --wait` recriou os quatro serviços saudáveis; health 200 e F1–F4 responderam 200 pela borda. Após reset, `/admin/calls` registrou exatamente: `openai/gpt-fake-large classify 200`, `openai/gpt-fake-large extract 200`, `anthropic/claude-fake-large suggest 200` e `anthropic/claude-fake-large topics 200`, todos `stream=false`. A suíte inalterada rodou com `python -m pytest tests/characterization -q -x`: **53 passed in 98.30s**, inclusive `provider_failure`. `python -m unittest discover -s metrics -p "test_*.py" -q`: 4 testes passaram.

Busca em `app/` por `gpt-fake|claude-fake|FAKE_OPENAI_KEY|FAKE_ANTHROPIC_KEY|sk-fake|sk-ant-fake` não retornou arquivos; o ambiente real do contêiner app não contém as chaves dos providers ou esses padrões, e sua definição Compose não tem `env_file`. O script da main mediu o checkout irmão da tag v1 e o CSV coincidiu byte a byte com `HEAD:metrics/results/v1-coupled.csv`; a tag v1 antecede a criação desse CSV na main. Testes de caracterização, provider-fake, edge e data não foram alterados.

Pós-v2: provisionar virtual key restrita com orçamento e limites; justificar PostgreSQL por ADR antes de adicioná-lo; definir preços não zero dos modelos customizados, testar gasto e bloqueio; implementar timeout, retry/backoff e fallback controlados e reavaliar os testes de falha para essa etapa posterior.

## Handoff e decisão

Recebi a v1 caracterizada, a tag `v1-coupled` e a métrica reproduzível (`metrics/results/v1-coupled.csv`). A decisão aprovada é introduzir o gateway **sem fallback** e manter a mesma suíte de 53 casos, inclusive falhas 500 em texto puro e três tentativas, até a tag `v2-decoupled`. Governança, fallback e resiliência são posteriores à tag; o piloto não é a v2 concluída.

## Critério de pronto

Medir a main com `python metrics/measure.py app/helpdesk <nome>` e a mesma régua da v1. Na main pronta, nenhum componente pode ter simultaneamente A < 0,5, I < 0,5 e D >= 0,5, salvo estáveis por natureza expressamente declarados e justificados neste documento. Componentes que chamam o gateway e features nunca são exceções. Comparar também dependências concretas, comportamento e complexidade: não criar abstrações ou imports artificiais para mover pontos. Os resultados intermediários, incluindo o piloto, podem não satisfazer o critério final.

## Desenho alvo antes do piloto

A porta de capacidade de IA reside em `helpdesk/ports.py`, definida por `typing.Protocol` e orientada a tarefas. As features recebem a capacidade por parâmetro; não importam a implementação do gateway nem instanciam clientes. Um único componente `helpdesk/gateway.py` contém o adaptador que chama o serviço remoto; somente a composição em `helpdesk/main.py` importa esse adaptador e injeta a capacidade. A comunicação usa capacidade lógica, não nome de modelo físico ou chave do provider na feature ou no adaptador. `gateway/` contém a configuração do serviço LiteLLM Proxy e o mapeamento para o provider.

A composição usa objetos por composição, não herança de implementação. A porta aumenta A onde expressa um contrato real; as features invertem dependência, eliminando imports do cliente concreto e de detalhes de providers. O adaptador deve deixar de ser um módulo isolado e concreto em zona de dor sem forçar arestas: avaliar coesão e composição reais durante as migrações, não registrar exceção para ele. Em particular, o critério da métrica pode exigir rever a localização e a granularidade do contrato/adaptador, sujeito à regra de um único componente chamador. `main` é a raiz concreta de composição, não uma feature.

| Componente-alvo | Estratégia e saída da zona de dor |
|---|---|
| `classification`, `extraction`, `suggestion`, `report` | Inverter dependência: receber a porta injetada, sem importar adaptador ou configuração física. Migrar F1 como piloto, depois F4, F2 e F3; medir cada fatia. Features nunca são exceção. |
| `llm` | Migrar chamadas ao gateway e remover os clientes diretos quando não houver consumidores. A análise de JSON deve ficar com quem precisa dela, ou em função coesa; não conservar uma fachada genérica estável e concreta apenas para satisfazer imports. |
| `config` | Não é estável por natureza: concentrava credenciais, nomes de modelo e parâmetros que mudam. Descentralizar configuração por responsabilidade e mover o roteamento físico e credenciais ao gateway; eliminar ou diminuir Ca e reavaliar o módulo após todas as migrações. Não declará-lo exceção. |
| `schemas` | Candidato a exceção estável por natureza: contratos HTTP compartilhados e concretos por intenção; não é legítimo herdar de Protocol só para alterar A. Confirmar ao final a coesão e o papel de cada contrato antes de registrar a exceção definitiva. |
| `tickets` | Separar a capacidade de obter tickets do detalhe de arquivo por composição e, se necessário, inverter a dependência por uma porta significativa. Reavaliar Ca, Ce e D; não criar abstração sem consumidor real. |
| Adaptador `gateway` | Chamador único do serviço; não pode ser exceção. Avaliar medições reais e reestruturar coesivamente se necessário, mantendo apenas a composição dependente dele. |

## Escolha do gateway e documentação oficial

LiteLLM Proxy é escolhido pelo alias lógico `model_name`, mapeado a `litellm_params.model` e `api_base` compatível OpenAI ([configuração](https://docs.litellm.ai/docs/proxy/configs)). A primeira fatia usa apenas uma capacidade lógica, sem fallback, e chave de autenticação do próprio proxy; neste estágio é a master key de desenvolvimento, **não uma virtual key nem governança pronta**. As outras features permanecem com SDKs, nomes físicos e chaves como na v1 até a migração.

Para a etapa posterior, a documentação oficial informa que virtual keys exigem PostgreSQL, `DATABASE_URL` e master key, e podem ser criadas programaticamente por `POST /key/generate`, sem UI nem passo manual ([virtual keys](https://docs.litellm.ai/docs/proxy/virtual_keys)). Uma futura inicialização automatizada idempotente deve criar/recuperar a chave e distribuí-la à aplicação sem expor a master key; deve tratar reinício, persistência, rotação e falhas. Banco como serviço adicional exige ADR justificando o requisito de chaves/orçamento antes de adicioná-lo. Esta etapa não adiciona banco.

O proxy documenta `max_budget`, `budget_duration`, `rpm_limit` e `tpm_limit` por chave, além de timeout e políticas de retry ([configurações](https://docs.litellm.ai/docs/proxy/config_settings)); fallback entre grupos de modelos pode ser configurado após os retries ([reliability](https://docs.litellm.ai/docs/proxy/reliability)). Modelo desconhecido precisa de `model_info.input_cost_per_token` e `output_cost_per_token` não zero, conforme preço real do provider; sem tabela ou preço configurado o custo pode ser zero e o orçamento não é prova de proteção ([preço customizado](https://docs.litellm.ai/docs/proxy/custom_pricing)). Validar gasto positivo e bloqueio real em teste de integração antes de declarar governança pronta. A disponibilidade desses recursos na documentação atual não comprova sua execução na versão fixada: testar tudo ao implementar.

## Plano de verificação

1. Antes: medir a tag v1 e preservar o CSV versionado. Registrar alterações de imports por componente e medir novamente após o piloto com o mesmo script.
2. Injetar em `classification` uma porta orientada à tarefa e implementá-la uma única vez no adaptador. Não modificar as outras três features nem os testes existentes.
3. Usar o mesmo large e conteúdo de prompt. Fixar retries em um único lugar, sem fallback, e provar três chamadas no provider em `error_500`, com 500 em texto puro.
4. Rodar os 53 testes sem filtros e provar uma chamada F1 em `/admin/calls`, com modelo e task. Buscar nome físico e chave de provider no caminho migrado; documentar o legado que continua existindo.
5. Registrar métricas, revisão do desenho e evidências reais do piloto antes de propor migração adicional.

## Resultado do piloto e julgamento

Execução com LiteLLM Proxy `ghcr.io/berriai/litellm:v1.98.0`, sem banco ou serviço adicional. `classification` recebe `ClassificationCapability` por parâmetro; somente `main` instancia `Gateway`. A capacidade lógica é `classification`; o mapeamento ao `gpt-fake-large` e a chave fake do provider ficam em `gateway/config.yaml` e no ambiente do serviço gateway. No piloto a chave do proxy é a master key local de desenvolvimento, não uma virtual key; não há fallback nem orçamento. O OpenAI SDK do adaptador faz dois retries com backoff; o router e LiteLLM têm `num_retries: 0`, evitando multiplicar tentativas. O proxy preserva as respostas de falha para a app continuar retornando 500 sem tratamento.

Comparação da [v1](../metrics/results/v1-coupled.csv) com o [piloto](../metrics/results/pilot-classification.csv), mesma régua, colunas Ca/Ce/I/A/D:

| Componente | v1 | Piloto | Julgamento |
|---|---|---|---|
| classification | 1/3/0,75/0/0,25 | 1/2/0,67/0/0,33 | Aceito pelo critério; deixou de importar `config` e `llm`, recebeu uma porta e preservou schemas. |
| config | 6/0/0/0/1 | 5/0/0/0/1 | Rejeitado para o alvo final; ainda necessário às outras três features e tickets. |
| llm | 4/1/0,20/0/0,80 | 3/1/0,25/0/0,75 | Rejeitado para o alvo final; ainda atende F2–F4. |
| schemas | 5/0/0/0/1 | 5/0/0/0/1 | Candidato a estável por natureza, sujeito à decisão final. |
| tickets | 1/1/0,50/0/0,50 | 1/1/0,50/0/0,50 | Na borda; não satisfaz I < 0,5. |
| ports | inexistente | 1/0/0/1/0 | Aceito: porta Protocol real consumida pela feature. |
| gateway | inexistente | 1/0/0/0/1 | **Rejeitado**: chamador concreto do gateway em zona de dor; não pode ser exceção. |
| main | 0/5/1/0/0 | 0/6/1/0/0 | Aceito; raiz de composição importa adaptador. |

A régua exclui dependências externas: o cliente OpenAI efetivamente usado pelo adaptador não conta para Ce. Os demais componentes mantiveram os valores da v1; consultar os CSVs para o conjunto inteiro.

### Revisão do plano pelo piloto

O plano pré-piloto previa `ports.py` e `gateway.py` separados. A medição rejeitou `gateway.py`: como só a composição pode importá-lo e sua dependência do SDK é externa, o adaptador termina em Ca=1, Ce=0, A=0, D=1. **Revisão:** não migrar as demais features antes de resolver esse chamador; o plano original não basta para o critério final. Avaliar introduzir em `ports.py` contratos reais para seleção de capacidade lógica e preparação de requisições, fazendo o adaptador consumi-los se isso reduzir de fato sua responsabilidade e permitir variação de configuração. Essa dependência faria Ce do adaptador passar de 0 a 1 sem violar a proibição de features importarem o chamador; deve existir por necessidade funcional, não somente pela fórmula. A implementação e a medição dessa alternativa ficam para a próxima etapa, não são uma promessa de resultado. Não juntar porta e adaptador no módulo importado pelas features: isso violaria a regra de isolamento. Até uma solução real ser implementada e medida, o piloto não satisfaz o critério de pronto; a métrica não sobrepõe a restrição arquitetural.

### Evidências da execução

- `docker compose up -d --build --wait` iniciou os quatro serviços saudáveis. `python -m pytest tests/characterization -q`: **53 passed in 96.40s**, inclusive os seis `provider_failure`; os testes não foram alterados.
- Em chamada F1 independente após reset, resposta 200 `{"ticket_id":"TK-00042","category":"delivery","priority":"high"}`; `/admin/calls` registrou uma chamada: `provider=openai`, `model=gpt-fake-large`, `task=classify`, `stream=false`, `status=200`, 19 tokens de entrada e 11 de saída. O log do gateway registrou `POST /v1/chat/completions` 200 para a mesma execução; o adaptador usa somente o endereço do gateway.
- A verificação de `gpt-fake-large|FAKE_OPENAI_KEY|OPENAI_API_KEY` em `classification.py`, `ports.py`, `gateway.py` e `main.py` não encontrou ocorrências. Isto **não** prova que o processo da aplicação já esteja livre das credenciais: `config.py` e `llm.py` ainda são carregados pelas três features legadas, e `env_file` ainda fornece ambas as chaves. A constante `CLASSIFICATION_MODEL` legada não é mais usada; nomes físicos e chaves continuam para F2–F4. Retirá-los só ao migrar os respectivos consumidores.
- Comando de medição: `python metrics/measure.py app/helpdesk pilot-classification`. O SVG e o CSV estão versionados; testes da métrica passaram 4/4.

### Handoff para a próxima etapa

Entregue ao agente: v1 caracterizada e medida, decisão de preservar 53 testes, contrato do piloto, proxy e evidências acima. Testes aprovaram o comportamento externo caracterizado; a métrica rejeitou o adaptador e os módulos legados indicados, portanto isso não é aceite da v2. Resolver a tensão entre chamador único, isolamento por porta e métrica sem arestas artificiais; depois migrar F4, F2 e F3, remover credenciais físicas da app e reexecutar os 53 testes e a métrica. Somente com o critério final satisfeito e exceções justificadas criar `v2-decoupled`; orçamento, virtual keys, fallback e demais medidas de resiliência são etapa posterior.
