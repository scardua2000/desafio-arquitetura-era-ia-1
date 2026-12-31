# 0006. Mapear capacidades lógicas para modelos físicos

- Status: aceita
- Data: 2026-12-31
- Nível: software

## Contexto

As features precisam de tarefas estáveis apesar de fornecedores, preços e modelos mudarem. F1 e F4 usam large OpenAI na v1; F2 e F3 usam large Anthropic. Seus contratos e validações devem permanecer independentes dos nomes físicos.

## Opções

1. Expor nomes físicos às features: rejeitado, obriga alteração e rebuild por modelo.
2. Um único alias indistinto para todas as tarefas: rejeitado, impede políticas e qualidade por feature.
3. Aliases por capacidade com alternativas explícitas: escolhido.

## Decisão

| Capacidade | Primário | Alternativo técnico | Fraco |
|---|---|---|---|
| classification | `openai/gpt-fake-large` | `anthropic/claude-fake-large` | `openai/gpt-fake-mini` |
| extraction | `openai/gpt-fake-large` | `anthropic/claude-fake-large` | proibido |
| suggestion | `anthropic/claude-fake-large` | `openai/gpt-fake-large` | `anthropic/claude-fake-mini` |
| topics | `anthropic/claude-fake-large` | `openai/gpt-fake-large` | `anthropic/claude-fake-mini` |

Os aliases com sufixos `-alternate` e `-weak` são resolvidos no `gateway/config.yaml`; a app chama somente nomes lógicos, sob as regras do ADR 0003. Os preços de cada mapeamento devem mudar junto com o modelo; o script de troca cobre ambos.

## Consequências e evidência

Maior independência operacional, mas a troca exige testar compatibilidade de capacidade, preço e qualidade. `gateway/switch_model_demo.py` prova uma troca pelo provider sem reiniciar app; os testes de falha conferem cada destino em `/admin/calls`. A igualdade dos modelos large é propriedade documentada do simulador, não uma hipótese segura sobre modelos reais.
