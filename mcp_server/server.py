r"""Development compatibility launcher for the packaged MCP server.

The MCP implementation lives in the package (src/uuid_md/mcp_server.py) so it
ships in the wheel; this repository-local launcher exists solely so the
checkout can run/test the server by file path without installing the package
(the src/ bootstrap below is repository-only -- it must NOT be copied into the
packaged module). Production launch: `python -m uuid_md.mcp_server`.
"""
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from uuid_md.mcp_server import main

if __name__ == "__main__":
    main()