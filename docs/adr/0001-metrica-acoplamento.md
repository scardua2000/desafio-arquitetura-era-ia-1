# 0001. Aceitar schemas como contrato estável na métrica

- Status: aceita
- Data: 2026-12-31
- Nível: software

## Contexto

A régua conta módulos internos, Ca, Ce, I, proporção de Protocol/ABC e D. O critério final proíbe A < 0,5, I < 0,5 e D >= 0,5, salvo componente estável por natureza declarado e justificado. A [v1](../../metrics/results/v1-coupled.csv), o [piloto](../../metrics/results/pilot-classification.csv) e a [v2](../../metrics/results/v2-decoupled.csv) foram calculados pelo mesmo script.

## Opções

1. Criar classes abstratas em schemas apenas para alterar a medida: rejeitado, pois os modelos são dados de entrada e saída concretos, não estratégias intercambiáveis.
2. Dividir os modelos ou acrescentar dependências para baixar Ca: rejeitado sem necessidade funcional e porque ocultaria o acoplamento dos contratos HTTP.
3. Manter schemas concreto como única exceção, enquanto representa contratos HTTP compartilhados: escolhido.

## Decisão

`helpdesk.schemas` tem Ca=5, Ce=0, I=0, A=0/7=0, D=1 na v2. É o único componente excetuado: define os modelos de entrada e saída públicos de quatro endpoints, compartilhados entre composição e features. Sua estabilidade decorre da necessidade de manter esses contratos compatíveis; mudanças legítimas continuam possíveis e exigem compatibilidade e testes. Ele não guarda credenciais, configuração ou política de provider.

`config` e `llm` foram eliminados. `gateway` depende explicitamente da porta que implementa; `tickets` é uma porta e `ticket_file` a implementa. Na v2 ambos os adaptadores têm I=0,50 e D=0,50, na borda, fora do critério estrito. Nenhuma feature ou chamador do gateway é exceção.

## Consequências e verificação

A exceção não equivale a garantia de qualidade. Reavaliá-la se schemas incorporar regras mutáveis ou outros papéis. Reproduzir: `git worktree add --detach ../helpdesk-v2 v2-decoupled`, depois `python metrics/measure.py ../helpdesk-v2/app/helpdesk v2-decoupled-check` e comparar com o CSV v2 versionado. Executar `python -m unittest discover -s metrics -p "test_*.py" -v`. A suíte de caracterização valida a compatibilidade funcional, não a qualidade da decomposição.
