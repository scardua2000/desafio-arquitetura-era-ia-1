# Plano de refatoração: da v1 à v2 desacoplada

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
