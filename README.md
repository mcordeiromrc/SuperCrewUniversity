# SuperCrewUniversity (SuperCrew Lab)

Laboratório técnico de **treinamento, inspeção e observabilidade** de sistemas multiagentes com **CrewAI + MCP (FastMCP) + OpenRouter**, com UI em **Flask + Jinja2 + Tailwind (CDN)**.

Este repositório **não é um produto final**. É um ambiente para você:
- executar pipelines multiagentes a partir de uma conversa (estilo ChatGPT/Claude)
- inspecionar cada etapa/agente (inputs, outputs, status, duração, logs)
- editar e versionar prompts (laboratório)
- comparar execuções e depurar falhas (inclui preflight de OpenRouter)
- exportar o documento final para **Google Docs via MCP**

## Visão geral

**Fluxo de execução (pipeline)**

```mermaid
flowchart LR
  U[Chat] -->|mensagem + links| EX[Execução]
  EX --> R[Researcher]
  R --> C[Curator]
  C --> I[Instructional Designer]
  I --> W[Writer]
  W --> E[Enhancer]
  E --> RV[Reviewer]
  RV --> F[Finalizer]
  F --> GD["Google Docs (via MCP)"]
```

## Features (o que já funciona)

- **Chat-first**: você escreve o pedido (tema e/ou links) e o sistema roda o pipeline completo
- **Atividade em tempo real**: cards por etapa + progresso (%) + status de conexão com OpenRouter (polling)
- **Config global + por agente**:
  - 1 modelo + 1 API key global para o sistema inteiro
  - overrides opcionais de **modelo e/ou API key por agente**
- **Logs estruturados e persistência** (SQLite):
  - `executions`, `stages`, `logs`, `prompts`, `chats`, `chat_messages`
- **Laboratório de prompts**:
  - edição e versionamento por agente
  - execução isolada (debug rápido)
- **MCP (FastMCP)**:
  - ferramentas de web search / fetch URL
  - export para Google Docs no final

## Stack

- Backend/UI: Flask + Jinja2
- Estilo: Tailwind CSS via CDN
- Interação: JavaScript (Fetch API + polling)
- Orquestração: CrewAI
- Ferramentas: MCP via FastMCP (stdio)
- LLM: OpenRouter (API Key configurada na UI)
- Persistência: SQLite (em `storage/app.db`)

## Estrutura do projeto

```
agents/        # definição/criação dos agentes (CrewAI)
tasks/         # definição do pipeline e stages
tools/         # MCP server/client + ferramentas CrewAI
services/      # execução, pipeline, LLM, markdown, prompts, jobs
routes/        # controllers Flask
templates/     # Jinja2
static/        # JS/CSS adicionais (mínimo)
models/        # sqlite + acesso a dados
storage/       # banco e artefatos locais (não versionado)
```

## Como rodar (Windows / PowerShell)

### 1) Ambiente

Pré-requisito: **Python 3.11+** recomendado.

```powershell
cd C:\Users\User\Documents\PYTHON\SuperCrewUniversity
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2) Variáveis de ambiente

Crie seu `.env` local a partir do exemplo:

```powershell
copy .env.example .env
```

- O `.env` **não** é versionado (proteção para não vazar chaves).
- A **OpenRouter API Key** é configurada na interface em **Config**.
- Variáveis do Google Docs só são necessárias se você for exportar para Google Docs.

### 3) Subir o servidor

```powershell
python app.py
```

Acesse:
- http://127.0.0.1:5000/

## Como usar (do jeito “ChatGPT/Claude”)

1) Abra **Config** e configure:
   - OpenRouter API Key (global) e modelo padrão
   - (opcional) overrides por agente (modelo e/ou API key)
2) Vá em **Chat** e envie sua instrução, por exemplo:
   - “Quero um material didático sobre X. Use também este link: https://…”
3) A UI mostra um card de **Atividade** com:
   - etapa atual, progresso e status OpenRouter
4) Clique no `exec: <id>` para abrir a tela de **inspeção completa** (logs + outputs por etapa)
5) O resultado final aparece em **Resultado** (e também pode gerar um Google Docs)

## Google Docs (MCP)

O sistema pode criar um Google Doc ao final do pipeline via MCP.

- Guia de setup: [docs/GOOGLE_DOCS.md](docs/GOOGLE_DOCS.md)

## MCP / FastMCP

Como o MCP está organizado e como adicionar novas ferramentas:

- [docs/MCP.md](docs/MCP.md)

## Arquitetura e endpoints

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

## Segurança (importante)

- **Nunca** commite `.env`, `.venv/` ou `storage/` (já está coberto pelo `.gitignore`)
- OpenRouter API key:
  - não é gravada no SQLite
  - fica em memória do servidor e no `localStorage` do browser (para facilitar reruns)
- Google OAuth:
  - `GOOGLE_CLIENT_SECRET` e `GOOGLE_REFRESH_TOKEN` são segredos
  - mantenha apenas no `.env` local

## Licença

Sem licença definida neste repositório (privado/experimental por padrão). Se você quiser publicar como open-source, adicione uma licença explícita.
