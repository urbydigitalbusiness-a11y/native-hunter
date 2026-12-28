# Native Ads Intelligence Miner

Plataforma de inteligência competitiva para descoberta e análise de anúncios nativos, com foco inicial em publishers da Argentina e ofertas do nicho financeiro.

## Objetivos do MVP

- Cadastrar publishers manualmente e por importação CSV/XLSX.
- Mapear páginas e seções autorizadas dos publishers.
- Detectar blocos de publicidade nativa e registrar evidências.
- Capturar criativos, títulos, descrições, URLs de origem e metadados da rede quando identificáveis.
- Inspecionar páginas de destino sem preencher formulários, criar contas ou realizar transações.
- Armazenar ocorrências para medir recorrência sem duplicar anúncios.
- Disponibilizar biblioteca visual e painel operacional.

## Arquitetura inicial

- **Frontend:** Next.js + TypeScript + Tailwind CSS.
- **API:** Python + FastAPI.
- **Coleta:** Playwright, em workers controlados.
- **Fila e agendamento:** Redis.
- **Banco:** PostgreSQL existente, com migrações versionadas.
- **Evidências:** armazenamento de objetos compatível com S3.
- **Orquestração inteligente:** Muse, coordenando agentes e tarefas através da API/fila.

## Princípios de implementação

1. Não armazenar segredos no Git.
2. Usar variáveis de ambiente e secrets do ambiente de execução.
3. Não realizar cliques publicitários para gerar tráfego.
4. Não contornar CAPTCHAs, autenticação ou medidas de proteção.
5. Respeitar termos, limites de acesso e políticas dos publishers.
6. Separar anúncio, criativo, oferta, anunciante e ocorrência.
7. Preservar URL, horário, origem e evidência de cada captura.
8. Rotular dados não verificados e não inventar métricas de desempenho.

## Desenvolvimento local

1. Copie `.env.example` para `.env`.
2. Preencha os segredos localmente; nunca os commite.
3. Suba os serviços de desenvolvimento com Docker Compose.
4. Aplique as migrações do backend.
5. Execute API, frontend e workers conforme os READMEs de cada componente.

## Dashboard read API

The dashboard read endpoints are:
- `GET /dashboard/summary`: live counts for observations, distinct ads, creatives, offers, publishers, landing pages, and ad networks. An empty database returns zeroes.
- `GET /dashboard/library`: paginated ad observations joined with creative, publisher, network, advertiser, offer, image asset, and landing-page evidence.

Library filters: `search`, `country_code`, `network_id`, `device_type`, `domain`, `observed_from`, `observed_to`, `limit`, and `offset`. Results are ordered newest-first and return `items`, `total`, `limit`, and `offset`. These endpoints read stored observations only; they do not trigger capture jobs or infer missing performance metrics.

## Estado

Este repositório inicia a fundação do produto. Nenhuma conexão real ao PostgreSQL ou execução de coleta em produção deve ser considerada ativa até que os secrets sejam configurados e os testes de integração passem.

Consulte `docs/architecture.md` para decisões técnicas e etapas do MVP.

## Muse agents

See `docs/muse-agent-runtime.md` for the seven persistent Muse chats, central coordination queue, contracts, safety limits, runbook, and local E2E validation.
