r"""Client-side test harness: call one tool of the uuid_md server.

Usage: python mcp_server/_tool_test.py <tool_name> ["json-args"]
Exits nonzero on a tool error result.
"""
import asyncio
import json
import os
import sys

import mcp

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.py")


async def main(tool, args):
    params = mcp.StdioServerParameters(command=sys.executable, args=[SERVER])
    async with mcp.Client(params) as client:
        res = await client.call_tool(tool, args)
        text = "".join(getattr(c, "text", "") for c in res.content)
        is_error = getattr(res, "isError", False)
        print(text)
        if is_error:
            print("\n[TOOL ERROR]")
            sys.exit(1)


if __name__ == "__main__":
    tool = sys.argv[1]
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    asyncio.run(main(tool, args))