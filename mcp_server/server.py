r"""uuid_md MCP server -- incremental build (surface: HANDOFF section 9).

Build order (read side first -- it carries the design risk): md_list_sections,
md_list_bullets, md_get, md_search, then the mutating verbs. One tool at a
time; the server is cycled (extension disable/enable) between builds.

Design positions in force (HANDOFF section 9):
1. markers stay internal -- tools take/return clean content, uuids only;
2. stateless per-call path -- MarkoDoc(path) per call, no server state;
3. fail closed -- explicit errors, never a silent default;
4. multi-line content is REJECTED (the judgment call, resolved 2026-12-22
   under build discretion);
5. no batch verb;
6. Python + mcp 2.x MCPServer, stdio.

Run (stdio transport):  python mcp_server/server.py
Requires: mcp 2.x (FastMCP is renamed MCPServer in v2).
"""
import functools
import io
import os
import re
import sys

# --- bootstrap: make the uuid_md package importable without env PYTHONPATH
# (same self-bootstrapping discipline as the repo's other entry scripts) ---
_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

import marko
from marko.block import BlockElement
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.tools.base import ToolError

from uuid_md.marko_doc import MarkoDoc, MARK_RE

server = MCPServer("uuid_md")

_UUID_RE = re.compile(r"\^\[([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\]")


# ---------- shared helpers (fail closed) ----------

def _load_text(path: str) -> str:
    """Read the file at `path`, or raise. Relative paths resolve against the
    server process's cwd -- callers should pass absolute paths."""
    if not isinstance(path, str) or not path:
        raise ValueError("path must be a non-empty string")
    if not os.path.exists(path):
        raise FileNotFoundError(f"no such file: {path}")
    return io.open(path, encoding="utf-8", newline="").read()


def _content_of(text: str, span) -> str:
    """Clean content for a block span: strip the leading marker, collapse
    whitespace (markers stay internal; callers see clean text)."""
    s, e = span
    raw = text[s:e]
    raw = re.sub(r"^#+\s*", "", raw)  # heading syntax, if any
    return MARK_RE.sub("", raw, count=1).strip()


def _uuid_of(content_raw: str):
    m = _UUID_RE.search(content_raw)
    return m.group(1) if m else None


def wrap_errors(fn):
    """Fail closed with a client-readable message: known error classes
    (FileNotFoundError / ValueError / KeyError) become a ToolError whose text
    reaches the client cleanly; anything else still crashes loudly (no silent
    fallback -- raise-never-default applied to the tool surface)."""
    @functools.wraps(fn)
    def wrapper(*a, **k):
        try:
            return fn(*a, **k)
        except (FileNotFoundError, ValueError, KeyError) as e:
            raise ToolError(f"{type(e).__name__}: {e}") from e
    return wrapper


# ---------- tools ----------

@server.tool()
def md_ping() -> str:
    """Ping the uuid_md MCP server. Returns a pong with the version marker.

    Connectivity check for the client (e.g. Goose); no markdown operations.
    """
    return "pong (uuid_md, mcp 2.x)"


@server.tool()
@wrap_errors
def md_list_sections(path: str) -> str:
    """List the heading tree of a markdown file.

    One line per heading, indented by level: [level] uuid text. The uuid is
    the addressing handle for the element (md_get / md_edit / md_delete take
    it; md_list_bullets accepts it as a section filter). Content is clean
    (markers stripped).

    path: absolute path to the markdown file (relative resolves against the
    server's cwd -- prefer absolute).
    """
    text = _load_text(path)
    doc = marko.parse(text)
    lines = []
    for ch in doc.children:
        if not isinstance(ch, BlockElement):
            continue
        if ch.get_type() not in ("Heading", "SetextHeading"):
            continue
        s, e = ch.source_span
        raw = text[s:e]
        uuid = _uuid_of(raw)
        content = _content_of(text, ch.source_span)
        indent = "  " * max(0, ch.level - 1)
        lines.append(f"{indent}[{ch.level}] {uuid or '(no marker)'} {content}")
    if not lines:
        return "(no headings found)"
    return "\n".join(lines)


if __name__ == "__main__":
    server.run()