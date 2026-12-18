# Arquitetura — Native Ads Intelligence Miner

## Componentes

- **Muse Orchestrator:** delega tarefas, acompanha filas, revisa relatórios e define prioridades.
- **Scout:** descobre e atualiza mapa de páginas de publishers cadastrados.
- **Hunter:** identifica possíveis unidades de publicidade por DOM, metadados e visão.
- **Capture:** preserva imagem, texto, contexto e screenshots de evidência.
- **Landing Inspector:** registra redirecionamentos observáveis, URL final e captura de página, sem interagir com formulários/transações.
- **Intelligence:** classifica nicho, subnicho, ângulo, anunciante e oferta, mantendo confiança e proveniência.
- **Analyst:** calcula frequência, publishers, diversidade criativa e persistência; não infere gasto, conversão ou lucro.
- **Quality Control:** valida completude, deduplicação e integridade de evidências.

## Fluxo de dados

1. Publishers e páginas entram por cadastro ou importação.
2. Scheduler cria jobs respeitando prioridade, recência, limites por domínio e janelas de acesso.
3. Workers Playwright visitam páginas permitidas.
4. Detector registra unidades publicitárias com evidência técnica/visual.
5. Capturas são armazenadas em object storage; metadados vão ao PostgreSQL.
6. Classificação automática enriquece registros sem sobrescrever a fonte original.
7. Dashboard consulta a API para biblioteca, filtros, histórico e métricas.

## Entidades principais

- Publisher
- PublisherPage
- AdNetwork
- Advertiser
- Offer
- Ad
- Creative
- AdOccurrence
- LandingPage
- RedirectEvent
- ScreenshotAsset
- Keyword
- AgentJob
- AgentLog
- OpportunityScore

## Regras de modelagem

- Um anúncio pode ter várias ocorrências em publishers/páginas diferentes.
- Um anúncio pode ter várias versões de criativo ao longo do tempo.
- Uma oferta pode estar ligada a vários anúncios e anunciantes somente quando houver evidência dessa relação.
- Rede, anunciante ou oferta desconhecidos permanecem desconhecidos; não inferir como fato.
- Guardar URL original, URL final observada, timestamp, viewport e origem da detecção.

## Segurança e operação

- Segredos somente em environment/secrets manager; nunca no Git ou logs.
- Usar usuário PostgreSQL de aplicação com privilégio mínimo, não superuser.
- Não executar DDL destrutivo ou alterar tabelas existentes do banco fornecido sem inventário, backup e migração aprovada.
- Aplicar rate limit por domínio, backoff e limites de concorrência.
- Não contornar autenticação, CAPTCHA, paywall ou controles anti-bot.
- Não realizar cliques publicitários, envio de formulários, criação de contas ou operações financeiras.
- Respeitar políticas de publishers e requisitos legais aplicáveis.

## Fases do MVP

1. Fundação: API, dashboard, configuração, migrações e health checks.
2. Publishers: cadastro, CSV/XLSX, páginas e scheduler.
3. Captura: Playwright, detector, imagens e screenshots.
4. Inteligência: classificação, landing pages, deduplicação e score.
5. Operação: filas, métricas, alertas, logs e execução contínua.
