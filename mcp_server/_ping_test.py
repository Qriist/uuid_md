r"""Client-side smoke test for the skeleton server: connect over stdio,
list tools, call md_ping, print the result.

Usage: python mcp_server/_ping_test.py
"""
import asyncio
import os
import sys

import mcp

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.py")


async def main():
    params = mcp.StdioServerParameters(command=sys.executable, args=[SERVER])
    async with mcp.Client(params) as client:
        tools = await client.list_tools()
        names = [t.name for t in tools.tools]
        print("tools listed:", names)
        res = await client.call_tool("md_ping", {})
        assert "md_ping" in names, "md_ping not listed"
        text = "".join(getattr(c, "text", "") for c in res.content)
        print("ping text:", repr(text))
        assert "pong" in text, "no pong in response"
        print("PING TEST PASSED")


if __name__ == "__main__":
    asyncio.run(main())