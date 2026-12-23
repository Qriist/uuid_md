r"""Client-side test harness: call one tool of the uuid_md server.

Usage: python mcp_server/_tool_test.py <tool_name> ["json-args"]
Exits nonzero on a tool error result.

Launch mode (env): default = the repo compatibility launcher
(mcp_server/server.py, works from a bare checkout); UUID_MD_LAUNCH=module =
`python -m uuid_md.mcp_server` (requires the package installed).
"""
import asyncio
import json
import os
import re
import sys

import mcp

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "server.py")


async def main(tool, args):
    if os.environ.get("UUID_MD_LAUNCH") == "module":
        cmd = [sys.executable, "-m", "uuid_md.mcp_server"]
    else:
        cmd = [sys.executable, SERVER]
    params = mcp.StdioServerParameters(command=cmd[0], args=cmd[1:])
    async with mcp.Client(params) as client:
        if tool == "md_ping" and not args:
            si = client.server_info
            print(f"server_info: name={si.name!r} version={si.version!r}")
            assert si.name == "uuid_md", "handshake name wrong"
            assert si.version, "handshake version empty (option 2 not wired)"
        res = await client.call_tool(tool, args)
        text = "".join(getattr(c, "text", "") for c in res.content)
        is_error = getattr(res, "isError", False)
        print(text)
        if tool == "md_ping" and not args:
            assert "uuid_md" in text and re.search(r"\d+\.\d+\.\d+", text), \
                f"ping lacks version (option 1 not wired): {text!r}"
        if is_error:
            print("\n[TOOL ERROR]")
            sys.exit(1)


if __name__ == "__main__":
    tool = sys.argv[1]
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    asyncio.run(main(tool, args))