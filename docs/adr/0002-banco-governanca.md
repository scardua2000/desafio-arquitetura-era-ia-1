# 0002. Usar PostgreSQL para chaves virtuais e orçamento do LiteLLM

- Status: aceita
- Data: 2026-12-31
- Nível: solução

## Contexto e decisão

A governança exige virtual keys provisionadas automaticamente, com orçamento e limites independentes. A [documentação oficial](https://docs.litellm.ai/docs/proxy/virtual_keys) exige PostgreSQL e `DATABASE_URL` para criação e persistência de virtual keys e gasto. Adotamos PostgreSQL como único serviço adicional ao gateway; o gateway provisiona as chaves pela API na inicialização, sem UI ou passo manual. A master key fica apenas no gateway; a app usa sua própria virtual key. O volume do banco preserva os gastos entre recriações.

## Consequências

A disponibilidade do banco passa a ser necessária para autenticar e impor orçamento. Chaves e senhas padrão são somente para demonstração local; em produção devem vir de gerenciador de segredos, com rotação, TLS, backup e isolamento. O bootstrap deve ser idempotente e jamais reiniciar gasto da chave da app; chaves de demonstração podem ser recriadas explicitamente para testes. Limites de gasto dependem de custo conhecido por token e de atualização de gasto, que pode ser assíncrona: para demonstração aguardar a atualização antes de verificar a recusa, não assumir que o controle garante teto exato para requisições concorrentes. Configurar preços reais dos quatro modelos simulados.
