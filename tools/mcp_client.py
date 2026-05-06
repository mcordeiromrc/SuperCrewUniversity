import asyncio
import json
import sys
from dataclasses import dataclass
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


@dataclass(frozen=True)
class MCPToolResult:
    tool: str
    content: Any


class MCPStdioToolClient:
    def __init__(self):
        self._server_params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "tools.mcp_server"],
            env=None,
        )

    async def _call_tool_async(self, tool_name: str, arguments: dict[str, Any]) -> MCPToolResult:
        async with stdio_client(self._server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments=arguments)
                payload = self._extract_payload(result)
                return MCPToolResult(tool=tool_name, content=payload)

    def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> MCPToolResult:
        return asyncio.run(self._call_tool_async(tool_name, arguments))

    def _extract_payload(self, result: Any) -> Any:
        if hasattr(result, "content") and result.content:
            parts = []
            for part in result.content:
                if getattr(part, "type", None) == "text":
                    parts.append(getattr(part, "text", ""))
            if parts:
                joined = "\n".join(parts).strip()
                try:
                    return json.loads(joined)
                except Exception:
                    return joined
        return getattr(result, "content", None) or str(result)
