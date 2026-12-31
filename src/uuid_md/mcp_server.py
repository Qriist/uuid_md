r"""uuid_md MCP server -- the packaged server module (HANDOFF sections 9, 14).

Launch (production):  python -m uuid_md.mcp_server
Dev (repo checkout):  python mcp_server/server.py  (compatibility launcher)
Requires: mcp 2.x (FastMCP is renamed MCPServer in v2).

Design positions in force (HANDOFF section 9):
1. markers stay internal -- tools take/return clean content, uuids only;
2. stateless per-call path -- MarkoDoc(path) per call, no server state;
3. fail closed -- explicit errors, never a silent default;
4. multi-line content is REJECTED (resolved 2026-12-22 under build discretion);
5. no general batch verb (append_tree covers construction -- HANDOFF 13);
   SUPERSEDED in part 2026-12-28: ordered batch PARAMETERS (batch_key /
   batch_index / batch_total) on the mutating tools -- concurrent same-block
   calls cache until the batch arrives, then apply in index order in one
   atomic cycle (see the batch coordinator below);
6. Python + mcp 2.x MCPServer, stdio.

This module is part of the installed uuid_md package: it imports its sibling
modules normally (no sys.path manipulation -- that lives only in the
repository-local compatibility launcher, HANDOFF 14).
"""
import functools
import hashlib
import io
import json
import os
import re
import threading
import time
from typing import Optional

import marko
from marko.block import BlockElement
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent

from uuid_md.marko_doc import (MarkoDoc, MARK_RE, _find_with_ancestors,
                               _find_owner, convert_markdown, export_clean,
                               clone_element, clone_skeleton, list_sections,
                               _require_uuid_shape)
from uuid_md.uuid7 import new_uuid7

_UUID_RE = re.compile(r"\^\[([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\]")


def _server_version() -> str:
    """The version string for THIS server instance (ruled 2026-12-23: exposed
    both in md_ping and via the MCP handshake).

    Feed order: (1) checkout mode -- if a pyproject.toml sits at the repo root
    relative to this module, the code being run is the checkout, so read the
    checkout's version there; (2) installed mode -- read the installed
    distribution's metadata (pyproject stays the single source); (3) last
    resort -- '0.0.0+dev' (a display string only; nothing routes on it).
    """
    try:
        import tomllib
        pyproject = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "..", "..", "pyproject.toml")
        if os.path.exists(pyproject):
            with open(pyproject, "rb") as f:
                return str(tomllib.load(f)["project"]["version"])
    except Exception:
        pass
    try:
        from importlib.metadata import version, PackageNotFoundError
        return version("uuid-md")
    except PackageNotFoundError:
        return "0.0.0+dev"


SERVER_VERSION = _server_version()
server = MCPServer("uuid_md", version=SERVER_VERSION)


# ---------- shared helpers (fail closed) ----------

def _load_text(path: str) -> str:
    """Read the file at `path`, or raise. Relative paths resolve against the
    server process's cwd -- callers should pass absolute paths. CRLF inputs
    are normalized to LF (2026-12-31: accepted, not refused -- position
    resolution assumes LF coordinates; emission stays LF)."""
    if not isinstance(path, str) or not path:
        raise ValueError("path must be a non-empty string")
    if not os.path.exists(path):
        raise FileNotFoundError(f"no such file: {path}")
    text = io.open(path, encoding="utf-8", newline="").read()
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _content_of(text: str, span) -> str:
    """Clean content for a block span: strip the leading marker, collapse
    whitespace (wrapped sources put newlines in the span; callers always see
    clean single-line text -- markers stay internal)."""
    s, e = span
    raw = text[s:e]
    raw = re.sub(r"^#+\s*", "", raw)  # heading syntax, if any
    raw = MARK_RE.sub("", raw, count=1)
    return re.sub(r"\s+", " ", raw).strip()


def _uuid_of(content_raw: str):
    m = _UUID_RE.search(content_raw)
    return m.group(1) if m else None


def wrap_errors(fn):
    """Fail closed with clean, code-bearing error results: known error classes
    (FileNotFoundError / ValueError / KeyError) become an isError CallToolResult
    carrying a machine-readable code + message; anything else still crashes
    loudly (no silent fallback -- raise-never-default applied to the tool
    surface). Returning the result (rather than raising) is what lets the
    structured code reach the client: mcp passes a returned CallToolResult
    through verbatim, but flattens a raised exception to bare text."""
    @functools.wraps(fn)
    def wrapper(*a, **k):
        try:
            return fn(*a, **k)
        except (FileNotFoundError, ValueError, KeyError) as e:
            return _error_result(e)
    return wrapper


# Machine-readable error codes. A typed error's own ``code`` attribute wins;
# otherwise fall back by exception type. These reach the client as
# structuredContent.code -- data to branch on, not prose to parse.
_ERROR_CODES = (
    (FileNotFoundError, "file_not_found"),
    (KeyError, "not_found"),
    (ValueError, "invalid_input"),
)


def _error_code(e) -> str:
    code = getattr(e, "code", None)
    if isinstance(code, str) and code:
        return code
    for typ, fallback in _ERROR_CODES:
        if isinstance(e, typ):
            return fallback
    return "error"


def _error_message(e) -> str:
    """Clean message for the model to read: no exception class name, and
    KeyError's str() wraps its single argument in quotes, so take the raw
    argument."""
    if isinstance(e, KeyError) and e.args:
        return str(e.args[0])
    return str(e)


def _error_result(e) -> CallToolResult:
    """A deliberate, code-bearing tool error: isError with a clean message the
    model reads, plus a structuredContent code a client can branch on. Built and
    returned (not raised) so mcp passes the CallToolResult through verbatim --
    a raised exception would be flattened to text content with no structured
    field, and prefixed 'Error executing tool', the literal-error surface this
    replaces."""
    message = _error_message(e)
    return CallToolResult(
        content=[TextContent(type="text", text=message)],
        structured_content={"code": _error_code(e), "message": message},
        is_error=True,
    )


# ---------- tools ----------

@server.tool()
def md_ping() -> str:
    """Ping the uuid_md MCP server. Returns a pong with the server version
    and the registered tool surface (count + names).

    Connectivity check for the client; no markdown operations. The tool list
    lets a stale client detect surface divergence immediately (the
    2026-12-30 skeleton-invisibility incident: a tool registered server-side
    but absent from the client's rendered schema was undetectable without
    manual inspection). Read from the live tool manager at call time, so the
    answer reflects THIS process's registered surface.
    """
    names = sorted(server._tool_manager._tools)
    return (f"pong (uuid_md {SERVER_VERSION}, mcp 2.x, "
            f"{len(names)} tools: {', '.join(names)})")


@server.tool()
@wrap_errors
def uuid() -> str:
    """Mint a fresh UUIDv7: lowercase 8-4-4-4-12 hex with the version nibble
    7 -- the strict pattern batch_key requires. No params; nothing is written
    (pure mint). The result is self-checked against the batch-key pattern
    before being returned, so a value from this tool is always suitable as a
    batch_key (and as any other well-formed uuidv7 need)."""
    u = new_uuid7()
    if not _BATCH_KEY_RE.fullmatch(u):
        raise ValueError(f"minted uuid failed the strict pattern: {u!r}")
    return u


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

    The rendering is shared with md_clone_skeleton's response (marko_doc.
    list_sections), so the skeleton clone returns literally this format.
    """
    return list_sections(path)


@server.tool()
@wrap_errors
def md_list_bullets(path: str, section: Optional[str] = None) -> str:
    """List the bullets (list items) of a markdown file, in document order:
    depth-indented uuid + content preview (first ~80 chars, clean content).

    section: optional heading uuid (from md_list_sections) -- restrict to that
    heading's section (from the heading until the next same-or-higher-level
    heading). Without it, all bullets in the file.

    Use md_get for an element's full content.
    """
    text = _load_text(path)
    doc = marko.parse(text)

    target_level = None
    if section is not None:
        _require_uuid_shape(section, "section heading uuid")
        for ch in doc.children:
            if isinstance(ch, BlockElement) and ch.get_type() in ("Heading", "SetextHeading"):
                s, e = ch.source_span
                m = _UUID_RE.search(text[s:e])
                if m and m.group(1) == section:
                    target_level = ch.level
                    break
        if target_level is None:
            raise KeyError(f"section heading not found: {section}")

    bullets = []

    def collect_list(list_node, depth):
        for it in list_node.children:
            if not (isinstance(it, BlockElement) and it.get_type() == "ListItem"):
                continue
            bullets.append((depth, it))
            for sub in it.children:
                if isinstance(sub, BlockElement) and sub.get_type() == "List":
                    collect_list(sub, depth + 1)

    phase = "inside" if section is None else "before"
    for ch in doc.children:
        if not isinstance(ch, BlockElement):
            continue
        t = ch.get_type()
        if t in ("Heading", "SetextHeading"):
            if section is not None:
                if phase == "before":
                    s, e = ch.source_span
                    m = _UUID_RE.search(text[s:e])
                    if m and m.group(1) == section:
                        phase = "inside"
                else:  # inside -> terminate at next same-or-higher heading
                    if ch.level <= target_level:
                        phase = "done"
            if phase == "done":
                break
            continue
        if phase == "inside" and t == "List":
            collect_list(ch, 0)
        if phase == "done":
            break

    if not bullets:
        return "(no bullets found)"
    lines = []
    for depth, item in bullets:
        para = next((c for c in item.children
                     if isinstance(c, BlockElement) and c.get_type() == "Paragraph"), None)
        content = _content_of(text, para.source_span) if para else ""
        s, e = para.source_span if para else (0, 0)
        uuid = _uuid_of(text[s:e]) if para else None
        preview = content[:80] + ("..." if len(content) > 80 else "")
        lines.append(f"{'  ' * depth}[{uuid or '(no marker)'}] {preview}")
    return "\n".join(lines)


@server.tool()
@wrap_errors
def md_get(path: str, uuid: str) -> str:
    """Get one element by uuid: its type, position (level/depth), full clean
    content (marker stripped), and its ancestor chain (headings/bullets it
    sits under, each with uuid).

    The result carries an explicit `content_length` field (the clean content's
    character count) BEFORE the content line: the tool always returns the full
    content, and the field lets a client verify completeness independently --
    a display-side truncation of the result (harness head+tail preservation,
    context pressure) is then detectable as length/content mismatch instead of
    being mistaken for data loss (2026-12-28 issue report, issue 2).

    path: absolute path to the markdown file. uuid: the element's marker uuid
    (from md_list_sections / md_list_bullets / md_search).
    """
    text = _load_text(path)
    doc = marko.parse(text)
    owner, ancestors = _find_with_ancestors(text, doc, uuid)
    if owner is None:
        raise KeyError(f"uuid not found: {uuid}")

    t = owner.get_type()
    if t in ("Heading", "SetextHeading"):
        kind = f"heading (level {owner.level})"
        content = _content_of(text, owner.source_span)
    elif t == "ListItem":
        # ancestors include the wrapping List(s) + Document; a top-level
        # bullet's chain is [Document, List] -> depth = list-count - 1
        depth = sum(1 for a in ancestors if a.get_type() == "List") - 1
        para = next((c for c in owner.children
                     if isinstance(c, BlockElement) and c.get_type() == "Paragraph"), None)
        content = _content_of(text, para.source_span) if para else ""
        kind = f"bullet (depth {max(0, depth)})"
    elif t == "Paragraph":
        kind = "paragraph"
        content = _content_of(text, owner.source_span)
    else:
        raise ValueError(f"unsupported element type: {t}")

    lines = [f"type: {kind}", f"uuid: {uuid}",
             f"content_length: {len(content)}", f"content: {content}"]

    # Derived section ancestry: the heading chain the element sits under,
    # resolved over the document's linear structure (the same derived-range
    # model as section placement, HANDOFF 16) -- NOT the AST parent chain.
    # A top-level bullet's AST ancestors are just [Document, List], so an
    # AST-only reading prints "(none -- top level)" for the normal, correct
    # case and fires as a false alarm (GitHub issue uuid_md#1). The heading
    # chain makes a correct placement read as correct.
    def span_uuid(node):
        s, e = node.source_span
        return _uuid_of(text[s:e])

    def heading_label(h):
        return f"heading L{h.level}: {_content_of(text, h.source_span)[:60]}"

    section_chain = []
    # Bullet ancestry: find the OUTERMOST wrapping List (the first List in
    # the ancestor chain, walking root-down) -- that List is the top-level
    # block, so the headings before it are the element's section ancestry.
    # (A nested bullet's chain is [Document, List, ListItem, List]; the LAST
    # List is the innermost nest, not the top-level block.)
    node = owner
    container = owner
    chain = list(ancestors or [])
    top_block = None
    for a in chain:
        if a.get_type() == "List":
            top_block = a  # first List wins: the outermost / top-level one
            break
    if top_block is not None:
        kids = doc.children
        try:
            container = kids[kids.index(top_block)]
        except ValueError:
            container = top_block
    if container.get_type() in ("Heading", "SetextHeading"):
        # the element IS a heading: its section ancestry is the headings
        # BEFORE it at strictly lower levels (an H2 under an H1 reports the
        # H1; a top-level H1 reports none). Same false-alarm logic as bullets.
        kids = doc.children
        try:
            cidx = kids.index(container)
        except ValueError:
            cidx = None
        if cidx is not None:
            level_head = {}
            for k in kids[:cidx]:
                if (k.get_type() in ("Heading", "SetextHeading")
                        and k.level < container.level):
                    level_head[k.level] = k
            section_chain = [level_head[lv] for lv in sorted(level_head)]
        container = None  # a heading has no bullet ancestry of its own
    if container is not None:
        kids = doc.children
        try:
            cidx = kids.index(container)
        except ValueError:
            cidx = None
        if cidx is not None:
            # headings before the element, at each level (deepest last)
            level_head = {}
            for k in kids[:cidx]:
                if k.get_type() in ("Heading", "SetextHeading"):
                    level_head[k.level] = k
            section_chain = [level_head[lv] for lv in sorted(level_head)]

    anc_lines = []
    for a in chain:
        at = a.get_type()
        if at in ("Heading", "SetextHeading"):
            s, e = a.source_span
            label = heading_label(a)
        elif at == "ListItem":
            para = next((c for c in a.children
                         if isinstance(c, BlockElement) and c.get_type() == "Paragraph"), None)
            s, e = (para.source_span if para else a.source_span)
            label = f"bullet: {_content_of(text, (s, e))[:60]}"
        else:
            continue
        auuid = _uuid_of(text[s:e])
        anc_lines.append(f"  [{auuid or '(no marker)'}] {label}")

    if section_chain:
        lines.append("section:")
        for h in section_chain:
            lines.append(f"  [{span_uuid(h) or '(no marker)'}] {heading_label(h)}")
    elif not anc_lines:
        # genuinely no section ancestry AND no bullet ancestry: top-level,
        # outside any heading (or the document has no headings at all).
        lines.append("section: (none -- top level, outside any heading)")

    if anc_lines:
        lines.append("ancestors:")
        lines.extend(anc_lines)
    return "\n".join(lines)


@server.tool()
@wrap_errors
def md_search(path: str, query: str, max_results: int = 50) -> str:
    """Search a markdown file's elements (headings, paragraphs, bullets) for a
    substring (case-insensitive). Returns matching elements: type + uuid +
    content preview (first ~100 chars, clean).

    path: absolute path to the markdown file.
    query: the substring to find.
    max_results: cap on returned matches (default 50; a cap note is returned
    when matches were truncated).
    """
    if not isinstance(query, str) or not query:
        raise ValueError("query must be a non-empty string")
    text = _load_text(path)
    doc = marko.parse(text)
    q = query.lower()

    hits = []

    def record(kind, span, uuid=None):
        content = _content_of(text, span)
        if q in content.lower():
            preview = content[:100] + ("..." if len(content) > 100 else "")
            hits.append((kind, uuid, preview))

    def walk_list(list_node, depth):
        for it in list_node.children:
            if not (isinstance(it, BlockElement) and it.get_type() == "ListItem"):
                continue
            para = next((c for c in it.children
                         if isinstance(c, BlockElement) and c.get_type() == "Paragraph"), None)
            uuid = None
            if para:
                s, e = para.source_span
                m = _UUID_RE.search(text[s:e])
                uuid = m.group(1) if m else None
                record(f"bullet d{depth}", para.source_span, uuid)
            for sub in it.children:
                if isinstance(sub, BlockElement) and sub.get_type() == "List":
                    walk_list(sub, depth + 1)

    for ch in doc.children:
        if not isinstance(ch, BlockElement):
            continue
        t = ch.get_type()
        if t in ("Heading", "SetextHeading"):
            s, e = ch.source_span
            m = _UUID_RE.search(text[s:e])
            record(f"heading L{ch.level}", ch.source_span, m.group(1) if m else None)
        elif t == "Paragraph":
            s, e = ch.source_span
            m = _UUID_RE.search(text[s:e])
            record("paragraph", ch.source_span, m.group(1) if m else None)
        elif t == "List":
            walk_list(ch, 0)

    if not hits:
        return f"(no matches for {query!r})"
    truncated = len(hits) > max_results
    out = [f"[{k}] {u or '(no marker)'} {p}" for k, u, p in hits[:max_results]]
    if truncated:
        out.append(f"... truncated at {max_results} of {len(hits)} matches")
    return "\n".join(out)


# ---------- mutating side (thin wrappers over MarkoDoc) ----------

def _check_content(content) -> None:
    """Position #4 (resolved under build discretion 2026-12-22): the
    single-line content contract -- multi-line content is REJECTED with a
    clear error, never silently collapsed."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    if "\n" in content or "\r" in content:
        raise ValueError(
            "content must be single-line (the tool's content contract); "
            "multi-line content is rejected, not normalized")


def _require_file(path: str) -> None:
    """Mutating tools fail closed on a missing file -- no surprise creation."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"no such file: {path}")


def _file_sha512(path: str) -> str:
    """SHA512 of the file's bytes as written -- the post-write digest key
    (user ruling 2026-12-29, FR3)."""
    with open(path, "rb") as f:
        return hashlib.sha512(f.read()).hexdigest()


def _create_mode_gate(path: str, parent, create: bool, batch_key) -> None:
    """create-mode preconditions (FR3): not combined with batch params;
    a missing file admits only parent='root'; an existing file validates
    normally. Absent create keeps the fail-loud missing-file behavior."""
    if create and batch_key is not None:
        raise ValueError(
            "create is not combined with batch params -- the realistic "
            "creation case is a single first element; drop one")
    if not create:
        _require_file(path)
        _validate_parent(path, parent)
        return
    if not os.path.exists(path) and parent != "root":
        raise ValueError(
            "create mode: parent must be 'root' -- the file is new and can "
            "hold no other element yet")
    if os.path.exists(path):
        _validate_parent(path, parent)


def _validate_parent(path: str, parent) -> None:
    """Parent model (ruled 2026-12-23): 'root', a bullet (ListItem) uuid
    (nesting), or a heading uuid (section placement -- a derived range,
    HANDOFF 16). Paragraphs are leaves -- rejected."""
    if parent == "root":
        return
    if not isinstance(parent, str) or not parent:
        raise ValueError("parent must be 'root', a bullet uuid, or a heading uuid")
    text = io.open(path, encoding="utf-8", newline="").read()
    doc = marko.parse(text)
    node = _find_owner(text, doc, parent)
    if node is None:
        raise KeyError(f"parent uuid not found: {parent}")
    if node.get_type() not in ("ListItem", "Heading", "SetextHeading"):
        raise ValueError(
            f"parent must be 'root', a bullet (ListItem), or a heading "
            f"(section); got {node.get_type()} -- paragraphs are leaves")


# ---------- ordered batches (2026-12-28) ----------
# Same-block tool calls dispatch CONCURRENTLY, so issuance order is not
# preserved: N appends in one block can land on disk in any order (field
# observation: all persisted, order scrambled, zero caller-side signal).
# The batch parameters restore deterministic ordering: calls sharing a
# (path, batch_key) cache until the whole batch has arrived, then the
# completing call applies ALL of them in batch_index order in ONE atomic
# cycle (MarkoDoc.apply_ops -- single parse, single write, all-or-nothing).
#
# Semantics ruled 2026-12-28:
# - all three params or none; batch_key a STRICT UUIDv7 (Qatena pattern,
#   _BATCH_KEY_RE fullmatch); batch_total >= 1;
#   batch_index in 0..batch_total-1, unique within the batch;
# - a key already in flight on the same path with a different total, or
#   already complete/executing, is refused (fresh key per batch);
# - TIMEOUT governs ARRIVAL only (default 15s, env UUID_MD_BATCH_TIMEOUT):
#   an incomplete batch fails every waiter loudly, nothing is applied;
#   once the batch is complete, execution is waited out (one cycle);
# - any op failing inside the batch aborts the WHOLE batch (nothing
#   written); every caller receives the failure;
# - batching requires concurrent dispatch: a client that serializes the
#   calls will see the arrival timeout -- issue them in one block.

_BATCHES = {}  # (realpath, batch_key) -> _BatchState
_BATCH_GUARD = threading.Lock()
_BATCH_TIMEOUT_DEFAULT = 15.0

# Qatena's strict UUIDv7 pattern (ruled 2026-12-28): batch_key must be a
# full-match lowercase-hex UUIDv7 -- 8-4-4-4-12 with the version nibble 7.
# The key is an in-memory correlation label only (never written to the
# document), but the strict shape keeps batch keys uniform, sortable, and
# machine-minted rather than free-text.
_BATCH_KEY_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}")


class _BatchState:
    def __init__(self, total: int):
        self.total = total
        self.slots = [None] * total   # index -> (impl_name, kwargs)
        self.arrived = 0
        self.complete = False         # all slots filled
        self.finished = False         # executed (or aborted): results/error valid
        self.results = None           # list aligned to index
        self.error = None
        self.cond = threading.Condition()


def _batch_timeout() -> float:
    try:
        return float(os.environ.get("UUID_MD_BATCH_TIMEOUT", "")) or _BATCH_TIMEOUT_DEFAULT
    except ValueError:
        return _BATCH_TIMEOUT_DEFAULT


def _check_batch_params(batch_key, batch_index, batch_total) -> None:
    """All three batch params or none; ranges validated (fail closed)."""
    given = (batch_key is not None, batch_index is not None,
             batch_total is not None)
    if any(given) and not all(given):
        raise ValueError(
            "batch_key, batch_index, and batch_total must all be supplied "
            "together (or none of them)")
    if batch_key is None:
        return
    if not isinstance(batch_key, str) or not _BATCH_KEY_RE.fullmatch(batch_key):
        raise ValueError(
            "batch_key must be a strict UUIDv7 (Qatena pattern: lowercase "
            "8-4-4-4-12 hex, version nibble 7, e.g. "
            "01888888-0000-7000-8000-000000000001); free-text keys are "
            "rejected")
    if not isinstance(batch_total, int) or isinstance(batch_total, bool) or batch_total < 1:
        raise ValueError("batch_total must be an int >= 1")
    if (not isinstance(batch_index, int) or isinstance(batch_index, bool)
            or not 0 <= batch_index < batch_total):
        raise ValueError(f"batch_index must be an int in 0..{batch_total - 1}")


def _retire(key, state) -> None:
    with _BATCH_GUARD:
        if _BATCHES.get(key) is state:
            del _BATCHES[key]


def _run_batched(path, op_name, op_kwargs, batch_key, batch_index, batch_total):
    """The batched path of a mutating tool. Caches this call's op until the
    batch completes; the completing call executes the whole batch in index
    order via MarkoDoc.apply_ops; every waiter returns its own op's result
    or raises the batch's error."""
    key = (os.path.realpath(os.path.abspath(path)), batch_key)
    with _BATCH_GUARD:
        state = _BATCHES.get(key)
        if state is None:
            state = _BatchState(batch_total)
            _BATCHES[key] = state
    with state.cond:
        if state.total != batch_total:
            raise ValueError(
                f"batch_key {batch_key!r} is already in flight on this path "
                f"with batch_total {state.total}")
        if state.complete or state.finished:
            raise ValueError(
                f"batch_key {batch_key!r} is already complete or executing -- "
                f"use a fresh batch_key for a new batch")
        if state.slots[batch_index] is not None:
            raise ValueError(
                f"batch_index {batch_index} is already filled within "
                f"batch_key {batch_key!r}")
        state.slots[batch_index] = (op_name, op_kwargs)
        state.arrived += 1
        completer = state.arrived == state.total
        if completer:
            state.complete = True
        state.cond.notify_all()

    if completer:
        # execute immediately: one atomic ordered cycle for the whole batch
        try:
            doc = MarkoDoc(path)
            ordered = [state.slots[i] for i in range(state.total)]
            results = doc.apply_ops(ordered)
            with state.cond:
                state.results = results
                state.error = None
        except Exception as e:
            with state.cond:
                state.results = None
                state.error = e
        finally:
            with state.cond:
                state.finished = True
                state.cond.notify_all()
            _retire(key, state)
        with state.cond:
            if state.error is not None:
                raise state.error
            return state.results[batch_index]

    # waiter: the arrival timeout governs; once the batch is complete,
    # execution is waited out (a single bounded cycle).
    timeout = _batch_timeout()
    deadline = time.monotonic() + timeout
    with state.cond:
        while not state.finished:
            if state.complete:
                state.cond.wait(0.5)
                continue
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                if state.error is None:
                    state.error = ValueError(
                        f"batch {batch_key!r} incomplete: {state.arrived} "
                        f"of {state.total} calls arrived within "
                        f"{timeout:g}s -- the batch was NOT applied")
                state.finished = True
                state.cond.notify_all()
                break
            state.cond.wait(remaining)
        error = state.error
        results = state.results
    if error is not None:
        _retire(key, state)
        raise error
    return results[batch_index]


@server.tool()
@wrap_errors
def md_append(path: str, parent: str, element: str, content: str,
              level: Optional[int] = None, sibling: Optional[str] = None,
              batch_key: Optional[str] = None, batch_index: Optional[int] = None,
              batch_total: Optional[int] = None,
              create: bool = False) -> str:
    """Append a new element as the LAST child of `parent`; returns the minted uuid.

    path: absolute path to an existing markdown file.
    parent: "root", a bullet uuid (the element nests under it), or a heading
      uuid -- section placement (ruled 2026-12-23): the new element goes at
      the END of that heading's section (a bullet joins the section's
      trailing list). A section is the derived range: the heading plus the
      sibling blocks up to the next same-or-higher-level heading.
    element: "heading" (requires int level), "bullet", or "paragraph".
    content: single-line clean text; the ^[uuid] marker is added automatically.
    Consecutive top-level bullets join one list (list-join). Headings and
    paragraphs cannot nest under a bullet (use root or a section parent).
    sibling: optional uuid -- POSITION ANCHOR (ruled 2026-12-23, HANDOFF 17;
      AMENDED 2026-12-29): the parent scopes the placement, the sibling
      positions it in the vertical spread. The new element is placed
      DIRECTLY AFTER the sibling: a bullet sibling with a bullet element
      JOINS that list (next item after the sibling); a NON-BULLET element
      with a ListItem sibling in a TOP-LEVEL list SPLITS that list at the
      sibling -- the block lands directly after the sibling item, and the
      items following it move to a new list below (subsection authoring:
      "- A / - B / ### H / - C / - D" from sibling=B). Fallbacks: the
      sibling's list is nested (inside a bullet -- item-level is impossible,
      headings/paragraphs cannot nest under a bullet) or the sibling is the
      last item -- the block starts after the sibling's top-level block.
      The sibling must resolve within the parent's scope (root = anywhere;
      section heading = inside the section; bullet = inside the bullet's
      subtree) -- mismatch is refused. The insert/append position
      distinction is superseded by the anchor. A standalone bullet that
      would re-merge into an adjacent list is refused.
    batch_key / batch_index / batch_total: optional ORDERED-BATCH params
      (ruled 2026-12-28) -- all three or none. batch_key must be a STRICT
      UUIDv7 (Qatena pattern: lowercase 8-4-4-4-12 hex, version nibble 7;
      free-text rejected). Concurrent same-block calls
      sharing a batch_key cache until the whole batch (batch_total calls,
      each with a unique batch_index in 0..batch_total-1) has arrived, then
      apply in batch_index order in ONE atomic cycle: deterministic disk
      order, all-or-nothing. An incomplete batch fails loudly at the arrival
      timeout (default 15s, env UUID_MD_BATCH_TIMEOUT), applying nothing.
      Issue the calls in ONE block -- a serializing client will hit the
      timeout. Other mutating tools take the same params.
    create: bool = False -- CREATE-IF-MISSING key (user ruling 2026-12-29,
      FR3). Absent (default): the current fail-loud behavior -- a missing
      file is an error, never silently created. create=True + file missing:
      mint an empty file at the path (parent directory must already exist --
      no hidden mkdir), then apply the mutation; if the mutation fails, the
      just-minted file is rolled back (all-or-nothing). create=True + file
      exists: proceed with the mutation. NOT combined with batch params.
      Response shape in create mode is JSON with the markers baked in:
      {"created": bool, "uuid": str, "SHA512": str} -- `created` says which
      mode fired, `SHA512` is the file's post-write digest. With create
      absent, the response is the bare uuid (the markers are omitted).
    """
    _check_content(content)
    _create_mode_gate(path, parent, create, batch_key)
    _check_batch_params(batch_key, batch_index, batch_total)
    attrs = {} if level is None else {"level": level}
    if batch_key is not None:
        return _run_batched(
            path, "_mutate_impl",
            {"parent": parent, "element": element, "content": content,
             "position": "last", "sibling": sibling, **attrs},
            batch_key, batch_index, batch_total)
    doc = MarkoDoc(path)
    result = doc.append(parent, element, content, sibling=sibling,
                        create=create, **attrs)
    if create:
        return json.dumps({"created": doc.last_created, "uuid": result,
                           "SHA512": _file_sha512(path)})
    return result


@server.tool()
@wrap_errors
def md_insert(path: str, parent: str, element: str, content: str,
              level: Optional[int] = None, sibling: Optional[str] = None,
              batch_key: Optional[str] = None, batch_index: Optional[int] = None,
              batch_total: Optional[int] = None,
              create: bool = False) -> str:
    """Insert a new element as the FIRST / immediate child of `parent`; returns
    the minted uuid. Same contract as md_append (path/parent/element/content/
    level/sibling).

    parent semantics (ruled 2026-12-23): "root", a bullet uuid (nesting), or a
    heading uuid -- section placement: the new element goes at the BEGINNING of
    that heading's section (right after the heading; a bullet joins the
    section's leading list at position 0).

    sibling (ruled 2026-12-23, HANDOFF 17; AMENDED 2026-12-29): same anchor
    semantics as md_append -- when set, it SUPERSEDES the first/last
    position: the element is placed directly after the sibling (bullet
    sibling + bullet element joins that list; non-bullet element with a
    ListItem sibling in a top-level list SPLITS that list at the sibling --
    see md_append's sibling paragraph for the full rule and fallbacks).

    batch_key / batch_index / batch_total: same ordered-batch params as
    md_append (see its docstring for the full contract).
    create: same create-if-missing key as md_append (see its docstring);
      create-mode response: {"created": bool, "uuid": str, "SHA512": str}.
    """
    _check_content(content)
    _create_mode_gate(path, parent, create, batch_key)
    _check_batch_params(batch_key, batch_index, batch_total)
    attrs = {} if level is None else {"level": level}
    if batch_key is not None:
        return _run_batched(
            path, "_mutate_impl",
            {"parent": parent, "element": element, "content": content,
             "position": "first", "sibling": sibling, **attrs},
            batch_key, batch_index, batch_total)
    doc = MarkoDoc(path)
    result = doc.insert(parent, element, content, sibling=sibling,
                        create=create, **attrs)
    if create:
        return json.dumps({"created": doc.last_created, "uuid": result,
                           "SHA512": _file_sha512(path)})
    return result


@server.tool()
@wrap_errors
def md_edit(path: str, uuid: str, content: str, level: Optional[int] = None,
            batch_key: Optional[str] = None, batch_index: Optional[int] = None,
            batch_total: Optional[int] = None,
            create: bool = False) -> str:
    """Edit an element's content, keeping its uuid marker; returns the new
    clean content. A bullet edit replaces only the bullet's OWN text (nested
    sub-bullets survive). Headings may re-give `level` (default keeps it).

    batch_key / batch_index / batch_total: same ordered-batch params as
    md_append (see its docstring for the full contract).
    create: same create-if-missing key as md_append (see its docstring);
      create-mode response: {"created": bool, "content": str, "SHA512": str}.
      On a just-minted (empty) file the uuid cannot resolve: the mutation
      fails, the minted file is rolled back, and the error propagates --
      uniform coverage, honest fail-closed.
    """
    _check_content(content)
    _create_mode_gate(path, "root", create, batch_key)
    _check_batch_params(batch_key, batch_index, batch_total)
    attrs = {} if level is None else {"level": level}
    if batch_key is not None:
        return _run_batched(
            path, "_edit_impl",
            {"uuid": uuid, "content": content, **attrs},
            batch_key, batch_index, batch_total)
    doc = MarkoDoc(path)
    result = doc.edit(uuid, content, create=create, **attrs)
    if create:
        return json.dumps({"created": doc.last_created, "content": result,
                           "SHA512": _file_sha512(path)})
    return result


@server.tool()
@wrap_errors
def md_delete(path: str, uuid: str,
              batch_key: Optional[str] = None, batch_index: Optional[int] = None,
              batch_total: Optional[int] = None,
              create: bool = False) -> str:
    """Delete an element by uuid; returns the deleted element's clean content.
    A bullet delete removes its WHOLE SUBTREE (outliner convention); an emptied
    List is cleaned up. The scope is exactly the addressed element -- nothing
    wider is ever touched.

    batch_key / batch_index / batch_total: same ordered-batch params as
    md_append (see its docstring for the full contract).
    create: same create-if-missing key as md_append (see its docstring);
      create-mode response: {"created": bool, "content": str, "SHA512": str}.
      On a just-minted (empty) file the uuid cannot resolve: the mutation
      fails, the minted file is rolled back, and the error propagates.
    """
    _create_mode_gate(path, "root", create, batch_key)
    _check_batch_params(batch_key, batch_index, batch_total)
    if batch_key is not None:
        return _run_batched(
            path, "_delete_impl", {"uuid": uuid},
            batch_key, batch_index, batch_total)
    doc = MarkoDoc(path)
    result = doc.delete(uuid, create=create)
    if create:
        return json.dumps({"created": doc.last_created, "content": result,
                           "SHA512": _file_sha512(path)})
    return result


@server.tool()
@wrap_errors
def md_append_tree(path: str, nodes: list, parent: str = "root",
                   batch_key: Optional[str] = None,
                   batch_index: Optional[int] = None,
                   batch_total: Optional[int] = None,
                   create: bool = False) -> str:
    """Append a whole element tree in ONE atomic call, using transient x-refs.

    nodes: list of objects, each with:
      ref     -- REQUIRED, x-prefixed transient label (e.g. "xNew Tree");
                 request-local, never written to the document
      element -- "heading" (requires int level 1-6), "bullet", or "paragraph"
      content -- single-line clean text (no marker-shaped text)
      level   -- heading level (int 1-6, for headings)
      parent  -- optional: "root", an existing uuid (bullet = nesting,
                 heading = section placement: nodes land at the END of the
                 section, bullets join its trailing list), or an x-ref of
                 another node in this call (defaults to this tool's parent
                 param); forward refs allowed; sibling order follows the
                 array order
      sibling -- optional (HANDOFF 17; AMENDED 2026-12-29): an x-ref of an
                 EARLIER node in this call, or an existing document uuid. The
                 node is placed directly after the sibling: bullet sibling +
                 bullet element joins that list; non-bullet element with a
                 ListItem sibling in a top-level list SPLITS that list at the
                 sibling (see md_append's sibling paragraph for the full rule
                 and fallbacks). The node's parent scopes the sibling; scope
                 mismatch and re-merge adjacency are refused.
    parent: graft point -- "root", an existing bullet uuid, or an existing
    heading uuid (section placement).

    All-or-nothing: any validation failure (bad/duplicate/unknown ref, cycle,
    bad content or level or parent) writes nothing. Returns a JSON map of
    ref -> minted uuid for chaining follow-up calls.

    batch_key / batch_index / batch_total: same ordered-batch params as
    md_append (see its docstring for the full contract).
    create: same create-if-missing key as md_append (see its docstring);
      create-mode response: {"created": bool, "nodes": {ref: uuid},
      "SHA512": str}.
    """
    _create_mode_gate(path, parent, create, batch_key)
    _check_batch_params(batch_key, batch_index, batch_total)
    if batch_key is not None:
        result = _run_batched(
            path, "_append_tree_impl", {"parent": parent, "nodes": nodes},
            batch_key, batch_index, batch_total)
        return json.dumps(result, indent=2)
    doc = MarkoDoc(path)
    result = doc.append_tree(parent, nodes, create=create)
    if create:
        return json.dumps({"created": doc.last_created, "nodes": result,
                           "SHA512": _file_sha512(path)}, indent=2)
    return json.dumps(result, indent=2)


@server.tool()
@wrap_errors
def md_move(path: str, uuid: str, to_parent: str,
            sibling: Optional[str] = None, position: str = "last",
            batch_key: Optional[str] = None, batch_index: Optional[int] = None,
            batch_total: Optional[int] = None) -> str:
    """Move (relocate) an element, PRESERVING its marker uuid (FR1, ruled
    2026-12-29). The uuid-stability payoff: external references, log lines,
    and cross-file citations survive the move without rewrite -- no
    delete/re-add identity churn.

    path: absolute path to an existing markdown file (move requires an
      existing file -- there is no create key; the element must exist).
    uuid: the element to move.
    to_parent: destination -- "root", a bullet uuid (the element nests under
      it), or a heading uuid (section placement).
    sibling: optional destination anchor -- same rules as insert/append
      (bullet joins the sibling's list; a non-bullet with a ListItem sibling
      in a top-level list SPLITS that list at the sibling; scope must match
      the destination parent). Supersedes `position`.
    position: "first" or "last" (default "last") within the destination.

    Semantics:
    - bullet: moves WITH its nested subtree (outliner convention).
    - heading: moves with its DERIVED SECTION RANGE (the heading plus the
      blocks up to the next same-or-higher-level heading) -- a heading moved
      alone would silently re-parent its content into the preceding section.
    - cycle refusal: to_parent == the element or one of its descendants is
      refused.
    - same scope + already at the target position: honest no-op (nothing
      written; the response carries noop: true).
    - one file rewrite, all-or-nothing, under the file lock.

    Response (JSON): {"uuid": str, "new_parent": "root"|uuid, "index": int
    (0-based position within the new container), "noop": bool}.

    batch_key / batch_index / batch_total: same ordered-batch params as
    md_append (see its docstring for the full contract).
    """
    _require_file(path)
    _validate_parent(path, to_parent)
    if position not in ("first", "last"):
        raise ValueError("position must be 'first' or 'last'")
    _check_batch_params(batch_key, batch_index, batch_total)
    op_kwargs = {"uuid": uuid, "to_parent": to_parent, "sibling": sibling,
                 "position": position}
    if batch_key is not None:
        result = _run_batched(path, "_move_impl", op_kwargs,
                              batch_key, batch_index, batch_total)
        return json.dumps(result, indent=2)
    doc = MarkoDoc(path)
    result = doc.move(uuid, to_parent, sibling=sibling, position=position)
    return json.dumps(result, indent=2)


@server.tool()
@wrap_errors
def md_clone(source_path: str, uuid: str, dest_path: str,
             dest_parent: str = "root", dest_sibling: Optional[str] = None,
             create: bool = False) -> str:
    """Byte-faithful element copy (FR2, ruled 2026-12-29): the content bytes
    are read from the SOURCE file and written to the destination -- they
    never pass through caller reconstruction, so the transcription drift
    that agent re-emission carries cannot occur.

    source_path: the uuid_md file holding the element.
    uuid: the element to clone (bullet or heading).
    dest_path: destination file. create=False (default): the file must
      exist (fail loud). create=True: mint an empty file if missing
      (FR3 semantics: parent dir must exist; rollback on failure).
    dest_parent: "root", a bullet uuid, or a heading uuid (section) in the
      DESTINATION.
    dest_sibling: optional anchor in the destination -- same rules as
      insert/append (applies to the clone's top node; range/child nodes
      follow in order).

    Semantics:
    - bullet: clones WITH its nested subtree; heading: clones its DERIVED
      SECTION RANGE (no heading-only mode).
    - UUID policy: the source uuid is PRESERVED when it does not collide in
      the destination (markers are file-scoped; cross-file references stay
      resolvable); re-minted on collision. Same-file clones always re-mint.
    - Both files' locks are held from before any read until after all
      hashing (deterministic order -- deadlock-proof).
    - One destination write, all-or-nothing.

    Response (JSON): {"cloned": [uuids in clone order], "source_sha512",
    "dest_sha512", "content_length"} -- both digests cover the joined clean
    content (source side / destination read-back); equality verifies the
    copy without a second manual read.
    """
    _require_file(source_path)
    if not os.path.exists(dest_path):
        if not create:
            raise FileNotFoundError(f"no such file: {dest_path}")
    else:
        _validate_parent(dest_path, dest_parent)
    if create and not os.path.exists(dest_path) and dest_parent != "root":
        raise ValueError(
            "create mode: dest_parent must be 'root' -- the file is new")
    if dest_sibling is not None and not os.path.exists(dest_path):
        raise ValueError("dest_sibling requires an existing destination")
    result = clone_element(source_path, uuid, dest_path,
                           dest_parent=dest_parent, dest_sibling=dest_sibling,
                           create=create)
    return json.dumps(result, indent=2)


@server.tool()
@wrap_errors
def md_clone_skeleton(source_path: str, dest_path: str,
                      remint: bool = False) -> str:
    """Clone the HEADING SKELETON of a file into a NEW destination file
    (user ruling 2026-12-29): headings only -- no bullets, no paragraphs --
    document order, levels and text preserved.

    source_path: the file whose heading tree is cloned.
    dest_path: the NEW file. It MUST NOT exist -- auto-fail (this verb
      creates; it never writes over). The parent directory must already
      exist (no hidden mkdir).
    remint: bool = False -- UUID policy, stated per case:
      - Source heading HAS a marker uuid: default (remint=False) PRESERVES
        that exact uuid in the new file (a fresh destination has no
        collision; reference-bearing migrations stay valid across both
        files). remint=True does NOT preserve it -- a fresh uuid is minted
        instead.
      - Source heading has NO marker (marker-less): a FRESH uuid is minted
        -- in BOTH modes. There is no source uuid to preserve, so the
        marker-less case is identical whether or not remint is set. It is
        NEVER preserved (preservation is impossible: nothing exists to
        carry over).
      One-line summary: default = preserve-where-possible (marker present)
      and mint-where-necessary (marker absent); remint=True = mint
      everything.

    Empty source is fine: the (empty) file is created and the response is
    the empty-listing marker. On failure the just-minted destination is
    rolled back (all-or-nothing). Both files are locked from before any
    read until after the response build.

    Response: the md_list_sections format rendered against the NEW file
    (indent [level] uuid content) -- the uuids shown are the new file's
    addressing handles, chainable immediately (md_list_bullets section
    filter, md_get, md_edit all work on them).
    """
    return clone_skeleton(source_path, dest_path, remint=remint)


@server.tool()
@wrap_errors
def md_convert(source: str, target: str) -> str:
    """Convert an arbitrary (plain) markdown file INTO uuid_md format.

    Extracts the supported elements (headings / bullets / paragraphs, with
    nesting) and re-emits them with fresh markers and shaped emission, in one
    atomic call. The source is read-only.

    Fail closed (ruled 2026-12-23): refuses if target exists (no overwrites),
    if source already contains uuid markers (already our format), if source
    is not LF-only, if source contains unsupported block content (code
    blocks / quotes / tables / thematic breaks / HTML -- all offenders named,
    never silently dropped), or if source has no supported elements.

    source / target: file paths (absolute preferred). Returns a JSON summary.
    """
    result = convert_markdown(source, target)
    return json.dumps(result, indent=2)


@server.tool()
@wrap_errors
def md_export(path: str, target: str) -> str:
    """Export a uuid_md file OUT of the format: strip every ^[uuid] marker
    (and its trailing space) into clean plain markdown.

    Layout is preserved -- the source is already shaped; prettification is
    other tools' job (ruled 2026-12-23). The marked file stays the source of
    truth; this is a one-way projection. Refuses if target exists (no
    overwrites) or if the source is not LF-only / has duplicate markers.

    path: the uuid_md file. target: output path. Returns a JSON summary.
    """
    result = export_clean(path, target)
    return json.dumps(result, indent=2)


# ---------- schema hardening (user ruling 2026-12-30) ----------
# Ruling: EVERY verb's auto-generated schema carries additionalProperties:
# false, so an off-contract parameter is refused at the schema level (the
# Goose harness reshapes/strips it before emit) rather than being dropped
# at argument binding. Started as md_ping + md_append, broadened by the
# user to all verbs. The edit rides each registered Tool's `parameters`
# field: MCPServer.list_tools reads it verbatim (mcp 2.x exposes no
# schema-override knob on the decorator). This block runs at import time,
# after every @server.tool() has registered, so one pass covers all
# current and future verbs.
_tools = server._tool_manager._tools
if not _tools:
    raise RuntimeError(
        "schema hardening: no tools registered -- the tool surface "
        "changed; update or remove this block")
for _name, _tool in _tools.items():
    _tool.parameters = dict(_tool.parameters, additionalProperties=False)

# md_append_tree node schema (HANDOFF 13 caveat, closed 2026-12-31): the
# `nodes` array's items were an empty schema -- the shape that bit the Goose
# harness (object-valued fields inside array items dropped unless declared).
# Declared here so the verb is self-describing to ANY harness: each node's
# fields are stated, and an off-contract field inside a node is refused at
# the schema level like every other verb. Runtime validation in append_tree
# remains the semantic authority (x-ref ordering, cycles, scope); this is
# the structural declaration beside it.
_tree_tool = _tools.get("md_append_tree")
if _tree_tool is not None:
    _node_schema = {
        "type": "object",
        "properties": {
            "ref": {"type": "string",
                    "description": "x-prefixed transient label (e.g. "
                                   "'xSection'); required, request-local"},
            "element": {"type": "string",
                        "enum": ["heading", "bullet", "paragraph"]},
            "content": {"type": "string",
                        "description": "single-line clean text"},
            "level": {"type": "integer",
                      "description": "heading level 1-6 (headings only)"},
            "parent": {"type": "string",
                       "description": "root, an existing uuid, or an x-ref "
                                      "of an earlier node in this call"},
            "sibling": {"type": "string",
                        "description": "x-ref of an EARLIER node in this "
                                       "call, or an existing uuid"},
            "uuid": {"type": "string",
                     "description": "preserve an existing uuid (FR2 "
                                    "clone policy); validated, never "
                                    "duplicated in-call"},
        },
        "required": ["ref", "element", "content"],
        "additionalProperties": False,
    }
    _nodes_prop = dict(_tree_tool.parameters.get("properties", {}))
    _nodes_prop["nodes"] = {"type": "array", "items": _node_schema}
    _tree_tool.parameters = dict(_tree_tool.parameters,
                                 properties=_nodes_prop)


def main() -> None:
    """Entry point: run the stdio server. Supports both
    `python -m uuid_md.mcp_server` and the `uuid-md-mcp` console script."""
    server.run()


if __name__ == "__main__":
    main()