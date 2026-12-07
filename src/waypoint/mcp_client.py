import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PARAMS = StdioServerParameters(
    command=sys.executable,
    args=["-m", "waypoint.mcp_server"],
)


async def _call(name, arguments):
    async with stdio_client(PARAMS) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, arguments)
    if result.isError:
        raise RuntimeError(f"MCP tool '{name}' failed: {result.content}")
    return json.loads(result.content[0].text)


async def _list():
    async with stdio_client(PARAMS) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
    return [t.name for t in tools.tools]


def call_tool(name, arguments):
    return asyncio.run(_call(name, arguments))


def list_tools():
    return asyncio.run(_list())
