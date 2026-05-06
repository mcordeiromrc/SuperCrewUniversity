# Arquitetura (SuperCrew Lab)

Este documento descreve como o laboratório está organizado para **execução, inspeção e debug** de um pipeline multiagente.

## Camadas

- **Interface (Templates)**
  - `templates/` (Jinja2) + Tailwind CDN
  - Chat com polling e cards de atividade por etapa
- **Rotas (Controllers)**
  - `routes/` (Flask Blueprints)
- **Serviços**
  - `services/` (pipeline, execução, prompts, jobs, markdown)
- **Agentes**
  - `agents/` (fábrica/definições CrewAI)
- **Tasks**
  - `tasks/` (stages do pipeline e encadeamento)
- **Ferramentas**
  - `tools/` (MCP FastMCP server/client + wrappers para CrewAI Tools)
- **Persistência**
  - `models/database.py` (SQLite + logs estruturados)

## Pipeline (stages)

Ordem sequencial:

1. `research` — Researcher
2. `curate` — Curator
3. `structure` — Instructional Designer
4. `write` — Writer
5. `enhance` — Enhancer
6. `review` — Reviewer
7. `finalize` — Finalizer

Cada stage tem:
- `input_text`, `output_text`
- `status` (pending/running/completed/failed)
- `model_used`
- `duration_ms`
- `meta_json` (ex.: fontes, confiança, google docs url etc.)

## Modelo de dados (SQLite)

Tabela | Uso
---|---
`executions` | execução do pipeline com status, tema/link, modelo padrão e config
`stages` | status e artefatos por etapa
`logs` | logs estruturados (por execução e opcionalmente por etapa/agente)
`prompts` | versionamento de prompts por agente
`chats` | lista de conversas
`chat_messages` | histórico de mensagens (vinculadas a um chat e opcionalmente a uma execução)

Notas:
- O banco fica em `storage/app.db` (por padrão).
- `storage/` e `*.db` não são versionados.

## Principais rotas

### Chat

- `GET /chat` → redireciona para o chat atual
- `GET /chat/<chat_id>` → UI do chat
- `GET /chat/api/messages?chat_id=...&since_id=...` → mensagens incrementais
- `POST /chat/api/send` → envia uma mensagem e cria uma execução (pipeline completo)
- `POST /chat/api/chats` → cria novo chat
- `DELETE /chat/api/chats/<chat_id>` → apaga chat e mensagens

### Config

- `GET /settings` → UI de configuração
- `POST /settings/api` → salva modelo e chaves (em memória do servidor; opcionalmente no localStorage do browser)

### Execuções

- `GET /executions` → lista
- `GET /executions/<execution_id>` → inspeção por etapa
- `GET /executions/<execution_id>/result` → resultado final renderizado
- `GET /executions/api/<execution_id>/status` → status + stages
- `GET /executions/api/<execution_id>/logs?since_id=...` → logs incrementais

## Onde olhar quando der problema

- Falha OpenRouter (key inválida / rede):
  - aparece no card de atividade do chat e em `logs` com `openrouter_preflight_failed`
- Falha Google Docs:
  - aparece na etapa `finalize` em `meta_json` e em `logs` como `google_docs_export_failed`
- Saídas “estranhas” do LLM:
  - abra `Execução` e compare `input_text` / `output_text` por etapa
  - ajuste o prompt do agente em `Laboratório` e salve uma nova versão
