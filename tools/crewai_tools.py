import json
from typing import Any

from crewai.tools import tool

from tools.mcp_client import MCPStdioToolClient


_client = MCPStdioToolClient()


@tool("MCP Web Search")
def mcp_web_search(query: str, max_results: int = 5) -> str:
    """Busca na web via MCP (servidor FastMCP local) e retorna JSON serializado."""
    result = _client.call_tool("web_search", {"query": query, "max_results": max_results})
    return json.dumps(result.content, ensure_ascii=False)


@tool("MCP Fetch URL")
def mcp_fetch_url(url: str, max_chars: int = 12000) -> str:
    """Faz fetch de uma URL via MCP (servidor FastMCP local) e retorna texto limpo."""
    result = _client.call_tool("fetch_url", {"url": url, "max_chars": max_chars})
    if isinstance(result.content, dict) and "text" in result.content:
        return result.content["text"]
    if isinstance(result.content, str):
        return result.content
    return json.dumps(result.content, ensure_ascii=False)


def safe_json_loads(text: str) -> Any:
    try:
        return json.loads(text)
    except Exception:
        return None
