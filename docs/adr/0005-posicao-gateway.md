# 0005. Interpor gateway entre capacidades de IA e providers

- Status: aceita
- Data: 2026-12-31
- Nível: corporativa

## Contexto

A v1 distribuía chaves, URLs físicas e SDKs pelas features. A troca de modelo exigia rebuild; falhas do provider derrubavam as capacidades dependentes. O requisito é centralizar acesso e permitir governança, sem misturar regras de negócio com detalhes de fornecedor.

## Opções

1. Manter SDKs diretos em cada feature: rejeitado pelo acoplamento e dispersão de credenciais.
2. Criar proxy próprio: rejeitado pelo custo de manter autenticação, cotas e traduções.
3. Interpor LiteLLM Proxy com contrato de capacidades na app: escolhido; ele fornece interface compatível OpenAI, tradução de providers e virtual keys com PostgreSQL.

## Decisão

As features dependem de portas; `helpdesk.gateway` é o único componente chamador do serviço e apenas `helpdesk.main` compõe seu adaptador. LiteLLM fica entre app e providers, detendo credenciais e roteamento físico em `gateway/config.yaml`. A app usa virtual key própria. Os modelos lógicos e a política de qualidade estão no ADR 0006 e 0003; o banco é justificado no ADR 0002.

## Consequências e evidência

Trocar configuração e reiniciar o gateway não exige rebuild da app; `python gateway/switch_model_demo.py` demonstra pelo `/admin/calls`. O gateway e o banco tornam-se dependências operacionais e não eliminam por si só riscos de timeout, autenticação, orçamento ou exposição de dados. O provider-fake é uma simulação; as chaves de desenvolvimento não são segredos de produção.
