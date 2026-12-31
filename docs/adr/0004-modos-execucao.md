# 0004. Escolher execução por contrato de cada feature

- Status: aceita
- Data: 2026-12-31
- Nível: solução

## Contexto e opções

A árvore considera espera imediata, orçamento de latência e consumo parcial. Avaliamos JSON síncrono, SSE e job com polling. Um worker ou fila externo exigiria operação adicional; o requisito permite estado local volátil, então usamos executor em processo. Uma fila externa seria necessária para durabilidade, recuperação ou múltiplos processos.

## Decisão por feature

### F1: classificação síncrona

Há cliente aguardando confirmação; a saída é curta e cabe no orçamento de latência observado de cerca de 1,1 s. Não há benefício em entregar partes do pequeno JSON. Manter chamada síncrona; normal até 3 s e primário travado deve resultar em fallback ou erro explícito até 15 s pela borda.

### F2: sugestão por streaming

O atendente espera olhando a tela, mas o texto demora aproximadamente 16 s e é consumível progressivamente. Enviar SSE com dados por trecho, `end` com ticket_id, ou `error` após erro parcial. Encaminhar o stream real do gateway; após o primeiro trecho nunca repetir ou juntar outra resposta. Desabilitar o buffering por cabeçalho da resposta, sem tocar na borda. Em falhas prévias ao conteúdo tentar os fallbacks permitidos; após conteúdo, encerrar explicitamente com erro. A sugestão continua um rascunho sujeito à revisão humana.

### F3: relatório assíncrono

Ninguém aguarda resposta imediata e o mês inteiro demanda cerca de cinco minutos, excedendo os 30 s de inatividade da borda; o JSON final é consumido como resultado completo. O POST aceita o trabalho em memória e devolve 202, Location e Retry-After; polling devolve pending/running/failed ou 303 para o resultado. Um executor em processo é suficiente; nenhum serviço extra. Estado em memória não sobrevive a reinícios ou múltiplos processos. Falhas de processamento ficam visíveis, não presas em running.

### F4: extração síncrona

A automação aguarda um resultado completo e curto; não é consumível em partes. O normal observado cabe em cerca de 1,1 s. Manter JSON síncrono, sem mini por risco de número incorreto; timeout primário deve resultar em fallback ou erro explícito até 15 s.

## Consequências

A app mantém jobs na memória, em um único processo, perdendo-os no reinício; não há fila externa. SSE precisa de clientes capazes de consumir eventos e lidar com interrupção parcial. A borda permanece inalterada; não há garantia absoluta contra 504 em falhas ou saturação da infraestrutura.

## Conferência após implementação

O [CSV](../../metrics/results/main.csv) confirmou a previsão exceto `main`: Ca=0, Ce=7, I=1, A=0, D=0. A previsão Ce=8 deixou de considerar que `main` deixou de importar `report` diretamente quando passou a importar `jobs`; portanto, uma aresta foi substituída, não adicionada. A exceção permanece apenas `schemas`. O SSE usa comentários de keepalive em silêncio prolongado, além de `X-Accel-Buffering: no`; encerramento do cliente sinaliza interrupção ao produtor, mas uma chamada upstream bloqueada só é liberada pelo timeout, não há garantia de cancelamento no provider. Sem persistência, reinício perde jobs, e o executor e armazenamento são locais a um processo.

## Previsão da métrica antes da implementação

Um módulo `jobs.py` implementa armazenamento e execução de relatórios, importando `report`, `ports`, `schemas` e `tickets`, e é importado somente por `main`: Ca=1, Ce=4, I=0,80, A=0, D=0,20. `main` importa jobs além das dependências v2: Ca=0, Ce=8, I=1, A=0, D=0. `report` será importado só por jobs: Ca=1, Ce=3, I=0,75, A=0, D=0,25. `ports` Ca=6, Ce=0, I=0, A=1, D=0; `tickets` Ca=3, Ce=0, I=0, A=1, D=0; `schemas` Ca=6, Ce=0, I=0, A=0, D=1 (única exceção). Os demais componentes mantêm as contas da v2: `gateway` 1/1/0,50/0/0,50, `ticket_file` 1/1/0,50/0/0,50 e F1/F2/F4 1/2/0,67/0/0,33, na ordem Ca/Ce/I/A/D. Medir com o mesmo script e investigar divergência.
