r"""uuid_md MCP server -- SKELETON (ping only).

Deliberately minimal: the surface design is recorded in HANDOFF section 9
(awaiting sign-off); this skeleton exists to be pingable so the exposure
steps in Goose can be validated before any real tools are implemented.

Run (stdio transport):  python mcp_server\server.py
Requires: mcp 2.x (FastMCP is renamed MCPServer in v2).
"""
from mcp.server.mcpserver import MCPServer

server = MCPServer("uuid_md")


@server.tool()
def md_ping() -> str:
    """Ping the uuid_md MCP server. Returns a pong with the version marker.

    Skeleton tool: no markdown operations yet -- this exists so a client
    (e.g. Goose) can verify connectivity end-to-end.
    """
    return "pong (uuid_md skeleton, mcp 2.x)"


if __name__ == "__main__":
    server.run()