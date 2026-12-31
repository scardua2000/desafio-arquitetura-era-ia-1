# 0003. Aplicar fallback técnico e degradação por feature

- Status: aceita
- Data: 2026-12-31
- Nível: solução

## Contexto

A v2 dependia de um único provider por capacidade e falhava sem alternativa. O provider-fake documenta que os large de ambos os providers são equivalentes. O diagnóstico da v1 mediu classificação mini idêntica em 1.000 tickets, relatório mini idêntico e mais rápido em um lote de 150, sugestão mini com 1.066 caracteres e 267 tokens contra 2.424 e 606 no large, e extração mini com `order_number` errado em 137/1.000 tickets (13,7%), ainda satisfazendo a validação de formato. O relatório mini foi medido em um lote, não em 1.000 tickets; não presumir evidência maior.

## Opções

1. Falhar após o provider primário: rejeitado para capacidades que podem usar um large equivalente.
2. Usar mini indistintamente: rejeitado pelo risco de erro silencioso na extração.
3. Large alternativo e mini apenas por capacidade aprovada: escolhido.

## Decisão

Cada capacidade tenta o large primário, depois o large equivalente do outro provider. Após esgotar ambos, F1, F2 e F3 podem usar mini; F4 responde 503 JSON `{"detail":"Capacidade de IA indisponível"}` e nunca chama mini, porque alimenta automação sem revisão humana. F1 usa mini pela igualdade na amostra; F2 aceita uma sugestão mais curta, lida e editada pelo atendente, como degradação melhor do que nenhuma; F3 aceita mini pela equivalência e velocidade observadas no lote. Amostras não garantem qualidade geral e devem ser monitoradas.

O LiteLLM v1.98.0 permite fallbacks genéricos por grupo, mas não conhece o impacto semântico da extração nem garante por si só que cada feature aceite o modelo fraco. A política de último recurso fica, portanto, no adaptador da aplicação com nomes lógicos; a seleção de providers, modelos físicos, chaves e preços continua no proxy. Para evitar multiplicação, retries do SDK, LiteLLM e router estão em zero; somente o adaptador repete uma vez (duas tentativas no máximo por destino) com backoff de 0,2 s. Só erros transitórios 5xx e de conexão/timeout acionam fallback; falhas de autenticação, orçamento e rate limit do gateway não acionam outro modelo para contornar governança.

Timeout por tentativa é explícito: 3 s para classificação e extração, 20 s para sugestão e tópicos; a saída normal da sugestão pode levar cerca de 16 s. Chamadas bloqueadas no provider após timeout podem continuar processando até seu limite, mesmo após a app abandonar a espera; `/admin/reset` não cancela essas chamadas. O limite de 15 s para o timeout primário da F1 é testado, não se promete deadline global menor que 30 s para relatórios de múltiplos lotes nem quando todos os destinos lentos travam. Relatórios são assíncronos conforme ADR 0004; deadline global e cancelamento garantido no provider permanecem limitações de produção.

## Política por feature

### F1 — classificação
A amostra de 1.000 tickets foi idêntica entre mini e large; mini é aceito após os dois large.

### F2 — sugestão
O mini gerou texto mais curto, 1.066 contra 2.424 caracteres; é aceito como rascunho para leitura e edição, não como equivalência plena.

### F3 — relatório
Em um lote de 150 tickets o mini foi idêntico e mais rápido; é aceito após os large, sem extrapolar a amostra a todos os dados.

### F4 — extração
O mini errou o número de pedido em 13,7% dos 1.000 casos, inclusive com formato válido; é proibido para automação sem revisão.

## Consequências

Há dependência de dois provedores e custo por tentativa; após saída SSE parcial não se mistura outra resposta. A decisão depende das amostras e deve ser revista com dados reais. Chamadas interrompidas podem continuar no provider e o controle de gasto é assíncrono.

## Tabela com ambos os large em error_500

| Feature | Último recurso | Resposta |
|---|---|---|
| F1 classificação | mini OpenAI | 200, classificação JSON |
| F2 sugestão | mini Anthropic | 200 SSE, trechos e evento final; atendente revisa |
| F3 tópicos | mini Anthropic | 202, polling e 303 para relatório JSON |
| F4 extração | proibido | 503, `{"detail":"Capacidade de IA indisponível"}` |

Os modos e corpos públicos foram alterados pelo ADR 0004; a política não marca a degradação no payload, portanto o fluxo operacional deve tratar sugestões como rascunho para revisão. O máximo, por chamada a uma capacidade, é 2 tentativas no primário + 2 no técnico + 2 no mini quando permitido; relatório pode fazer múltiplas chamadas por lote. `/admin/calls` deve demonstrar o número real e a ordem, incluindo entradas com duração pendente em timeout.
