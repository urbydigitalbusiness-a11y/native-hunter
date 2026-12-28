# Modelo de dados — Native Hunter

## Status e limites desta proposta

Este documento define o modelo lógico inicial do MVP. É documentação de arquitetura: **não cria tabelas, não executa DDL e não altera o PostgreSQL**. A primeira migration só deve ser preparada depois da revisão deste modelo e da conferência da configuração do Alembic.

Todas as tabelas da aplicação devem ficar no schema PostgreSQL `native_hunter`. Não criar nem alterar objetos em `public`.

## Princípios

1. Separar entidades de negócio, conteúdo observado e eventos de captura.
2. Preservar o dado bruto e sua proveniência; classificações automáticas são enriquecimentos, nunca substitutos da fonte.
3. Deduplicar criativos por fingerprint, mas manter cada aparição como uma ocorrência independente.
4. Guardar arquivos (screenshots, imagens e snapshots HTML) em object storage; PostgreSQL guarda URI, hash, tamanho e metadados.
5. Permitir dados desconhecidos: anunciante, rede e oferta podem permanecer nulos até haver evidência.
6. Usar UUID como PK, timestamps com timezone em UTC e FKs explícitas.
7. Não inferir gasto, conversões ou lucro a partir da frequência de aparição.

## Modelo proposto

### 1. publishers
Um domínio/editorial monitorado.

- id UUID PK
- name, domain (único), country_code (AR por padrão), category
- monitoring_status (active, paused, blocked), priority
- notes, metadata JSONB
- created_at, updated_at

### 2. publisher_pages
Páginas ou seções específicas visitadas dentro de um publisher.

- id UUID PK
- publisher_id FK -> publishers
- url, normalized_url, page_type, category
- status, crawl_frequency_minutes, priority
- last_visited_at, next_visit_at
- created_at, updated_at

Índice único recomendado para normalized_url. Uma página pertence a um publisher; publisher pode ter muitas páginas.

### 3. ad_networks
Catálogo de redes identificadas (Taboola, MGID, Outbrain etc.).

- id UUID PK
- name único, website, status
- created_at

A rede pode ser desconhecida; não obrigar associação quando não houver evidência.

### 4. advertisers
Marca/anunciante observado.

- id UUID PK
- name, website, country_code
- identification_confidence, identification_source
- created_at, updated_at

### 5. offers
Oferta/funil identificado, separado do anunciante.

- id UUID PK
- advertiser_id FK -> advertisers (nullable)
- name, vertical, subvertical, product_type
- country_code, funnel_type, angle, promise
- primary_domain, status
- classification_confidence, classification_source
- metadata JSONB, created_at, updated_at

Um anunciante pode ter várias ofertas. Uma oferta pode ainda não ter anunciante confirmado.

### 6. ad_creatives
Versão deduplicada do material publicitário (texto + imagem/formato).

- id UUID PK
- fingerprint SHA-256 único
- title, description, call_to_action
- image_asset_id FK -> assets (nullable)
- format, language, device_hint
- first_seen_at, last_seen_at
- raw_payload JSONB, created_at

Uma alteração relevante de título, descrição ou imagem gera outro creative/fingerprint, não sobrescreve o anterior.

### 7. ads
Identidade lógica/campanha observada, sem duplicar o conteúdo de cada versão.

- id UUID PK
- advertiser_id FK -> advertisers (nullable)
- offer_id FK -> offers (nullable)
- network_id FK -> ad_networks (nullable)
- external_id (nullable), status
- first_seen_at, last_seen_at
- metadata JSONB, created_at, updated_at

Um ad pode possuir várias versões em ad_creatives ao longo do tempo.

### 7A. ad_creative_assignments
Associação N:N entre identidade lógica do anúncio e versões de criativo.

- ad_id FK -> ads
- creative_id FK -> ad_creatives
- first_seen_at, last_seen_at, created_at
- unique (ad_id, creative_id)

Um mesmo criativo pode ser reutilizado por anúncios diferentes sem duplicar o conteúdo.

### 8. ad_observations
Cada aparição de um criativo em uma página de publisher. É a tabela central do histórico.

- id UUID PK
- ad_id FK -> ads
- creative_id FK -> ad_creatives
- publisher_id FK -> publishers
- publisher_page_id FK -> publisher_pages (nullable)
- network_id FK -> ad_networks (nullable)
- source_url, observed_at
- device_type, viewport_width, viewport_height
- placement_label, position_hint
- landing_page_id FK -> landing_pages (nullable)
- capture_run_id FK -> capture_runs (nullable)
- evidence_asset_id FK -> assets (nullable)
- detection_method, detection_confidence
- raw_metadata JSONB, created_at

Índices em observed_at, publisher_id, creative_id e ad_id. Não impor unicidade só por ad_id/publisher_id: a mesma peça pode aparecer mais de uma vez ou em posições diferentes. Deduplicação de repetição técnica dentro da mesma execução deve usar uma chave de evidência/fingerprint de ocorrência, definida na implementação.

### 9. landing_pages
Destino observado do anúncio, com URL original e URL final.

- id UUID PK
- offer_id FK -> offers (nullable)
- original_url, final_url, normalized_final_url
- domain, http_status, content_type
- first_captured_at, last_captured_at
- latest_content_hash, latest_text_asset_id FK -> assets (nullable)
- inspection_status, metadata JSONB
- created_at, updated_at

A landing page representa o destino; cada inspeção/captura histórica fica registrada em capture_runs/assets e redirect_events. Não sobrescrever o histórico com a última URL.

### 10. redirect_events
Cada salto observado ao resolver o destino.

- id UUID PK
- landing_page_id FK -> landing_pages
- capture_run_id FK -> capture_runs
- sequence_number, source_url, destination_url
- http_status, observed_at

Único recomendado: (capture_run_id, sequence_number).

### 11. assets
Metadados dos arquivos armazenados fora do PostgreSQL.

- id UUID PK
- asset_type (ad_image, screenshot, html_snapshot, extracted_text, other)
- storage_provider, storage_key, public_url (nullable)
- mime_type, file_size_bytes, sha256
- width, height (nullable)
- captured_at, created_at
- metadata JSONB

Guardar apenas referência e metadados no banco; não guardar binários grandes em BYTEA no MVP.

### 12. capture_jobs e capture_runs
Separar a solicitação agendada da execução efetiva.

**capture_jobs**
- id UUID PK
- publisher_page_id FK -> publisher_pages
- job_type, priority, status
- scheduled_at, attempts, max_attempts
- created_at, updated_at

**capture_runs**
- id UUID PK
- capture_job_id FK -> capture_jobs (nullable)
- publisher_page_id FK -> publisher_pages (nullable)
- landing_page_id FK -> landing_pages (nullable)
- status, started_at, finished_at
- worker_name, error_code, error_message
- pages_checked, ads_detected
- result_metadata JSONB, created_at

Redis será usado para fila/coordenação; PostgreSQL permanece como registro durável de jobs e resultados.

### 13. agent_logs (MVP operacional)
Registro estruturado de decisões e falhas dos workers/agentes, sem segredos.

- id UUID PK
- capture_run_id FK -> capture_runs (nullable)
- agent_name, level, event_type, message
- context JSONB, created_at

## Relações principais

- publishers 1:N publisher_pages
- publishers 1:N ad_observations
- publisher_pages 1:N ad_observations
- ads 1:N ad_observations
- ads N:1 advertisers / offers / ad_networks (associações opcionais)
- ads N:N ad_creatives por ad_creative_assignments
- ad_creatives 1:N ad_observations
- offers 1:N landing_pages
- landing_pages 1:N redirect_events
- capture_jobs 1:N capture_runs
- capture_runs 1:N ad_observations / redirect_events / agent_logs
- assets 1:N referências a evidências (criativo, screenshot, snapshot)

## Regras técnicas para a implementação

- Definir `MetaData(schema="native_hunter")` na Base SQLAlchemy, ou aplicar schema explícito de forma consistente em todas as tabelas e FKs. A preferência é schema na Base, para evitar objetos acidentais em `public`.
- Declarar FKs com schema consistente (ex.: `native_hunter.publishers.id`) e validar resolução de relações no metadata.
- Usar `Uuid(as_uuid=True)`/UUID PostgreSQL e defaults UUID no lado da aplicação.
- Usar `JSONB` para metadados variáveis, não para substituir colunas pesquisáveis.
- Criar índices para FKs, datas de observação, status e fingerprints. Revisar índices compostos conforme consultas reais.
- Definir CHECK constraints ou enums controlados para status/tipos, sem permitir valores arbitrários silenciosos.
- Preferir `ON DELETE RESTRICT` ou soft delete para entidades históricas; usar CASCADE apenas em relações de propriedade inequívoca. Evitar apagar publishers/anúncios com evidências históricas.
- Não usar `Numeric`/campos financeiros: o sistema não mede gasto nem receita nesta fase.
- Todas as datas devem ser timezone-aware; gravar em UTC.

## Escopo que fica para depois do MVP inicial

- Keywords e taxonomia de tags editável.
- OpportunityScore e métricas avançadas de persistência.
- Versionamento completo de HTML e diffs de conteúdo.
- Multi-tenant/organizações e permissões.
- Integrações de dados de performance (só se houver fonte confiável).

## Sequência segura de implementação

1. Aprovar este modelo lógico.
2. Conferir a árvore atual e a configuração do Alembic; criar `alembic.ini`, `env.py` e script template se estiverem ausentes.
3. Ajustar modelos SQLAlchemy e imports, garantindo que todo metadata use `native_hunter`.
4. Gerar uma migration inicial revisável e testar upgrade/downgrade em PostgreSQL descartável/local.
5. Revisar SQL gerado e confirmar que todas as operações apontam exclusivamente para `native_hunter`.
6. Fazer PR e revisar diff/testes.
7. Só depois, com backup e autorização explícita, aplicar migration no banco de produção.

**Nenhuma migration deve ser executada no banco de produção como parte desta etapa de desenho.**
