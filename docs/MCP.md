# MCP (FastMCP) no SuperCrew Lab

O laboratório usa MCP (Model Context Protocol) para integrar ferramentas externas de forma explícita e observável.

## Como está implementado

- Servidor MCP (FastMCP): `tools/mcp_server.py`
  - roda via **stdio**
  - expõe tools como web search / fetch url / google docs export
- Client MCP stdio: `tools/mcp_client.py`
  - executa o servidor MCP como subprocess
  - chama tools com payload JSON
- Wrapper para CrewAI Tools: `tools/crewai_tools.py`
  - adapta chamadas MCP para o formato de ferramenta que o agente consegue usar

## Por que stdio?

- simples de rodar localmente
- fácil de logar/depurar (sem infra de rede)
- bom para laboratório/observabilidade

## Adicionando uma nova ferramenta MCP

1) Declare a tool no servidor (`tools/mcp_server.py`) com FastMCP  
2) Chame via client (`tools/mcp_client.py`)  
3) Se quiser expor ao CrewAI, crie um wrapper em `tools/crewai_tools.py` e injete no agente apropriado

## Boas práticas no laboratório

- Retorne payloads estruturados (JSON) quando possível
- Sempre registre metadados relevantes (fonte/url, confiança, tempo)
- Prefira falhar rápido com erros claros quando uma integração externa estiver inválida (ex.: 401/403)
