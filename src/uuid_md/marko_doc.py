"""marko_doc — a bullet-level markdown addressing/editing bridge built on marko.

Model: marko parses (markdown -> AST); the tool mutates the AST; marko's
MarkdownRenderer serializes back (AST -> markdown). Elements carry an internal
^[uuid] marker (prepended to the element's content, after block syntax) that the
addressing layer uses to locate parent/subject. The marker is internal: content
handed to/from callers is clean (marker stripped).

Verbs: insert, append, edit, delete (single-element), and append_tree (a whole
element tree in one atomic call, using request-local x-prefixed transient refs
-- HANDOFF section 13). apply_ops runs an ordered op sequence in one
load-mutate-save cycle -- the server-side batch path (2026-12-28: concurrent
same-block calls cache until the batch arrives, then apply in batch_index
order, atomically).

Fail-closed invariants (HANDOFF sections 12-13):
- writes are atomic (temp file + fsync + os.replace; a failed write never
  truncates the target);
- existing uuids never shift under in-place maintenance (uuid stability is a
  project invariant); only new elements mint;
- documents must be LF-only (position resolution assumes LF);
- duplicate markers are rejected (addressing requires uniqueness);
- mutation refuses files containing unsupported block types (code blocks,
  quotes, thematic breaks, HTML, link-ref defs -- HANDOFF 6.2), and the
  save path re-validates the shaped text so a write can never INTRODUCE
  an unsupported block (2026-12-28 issue-1 backstop; prevention: shape.py
  glues line-start <token>s so wrapping never forms HTML blocks);
- content is single-line and must not contain marker-shaped text;
- heading levels are ints in 1..6;
- mutations of one file are serialized in-process (per-file lock across
  load -> mutate -> save; 2026-12-28 issue 3), and _save refuses to write
  over a file that changed on disk since the operation read it (best-effort
  stale-write detection for out-of-process races).

Element types: "heading" (attr: level), "bullet", "paragraph".
Parent model (ruled 2026-12-23): "root", a bullet uuid (nesting), or a
heading uuid -- section placement over the derived range (the heading plus
sibling blocks up to the next same-or-higher-level heading). Paragraphs are
leaves. insert = first/immediate child; append = last child.
Sibling anchor (ruled 2026-12-23; AMENDED 2026-12-29): `sibling` = a uuid --
the parent scopes the placement, the sibling positions it in the vertical
spread: the new element goes directly after the sibling, JOINING the
sibling's list when the element is a bullet; a NON-BULLET element with a
ListItem sibling in a TOP-LEVEL list SPLITS that list at the sibling (the
block lands directly after the sibling item, following items move to a new
list below; nested-list and last-item siblings fall back to
after-the-top-level-block). Scope mismatch and re-merge adjacency are
refused. append_tree nodes take the same anchor as a `sibling` field
(xref or uuid).
"""
import io
import hashlib
import os
import re
import stat
import sys
import tempfile
import threading
from contextlib import contextmanager

import marko
from marko.block import BlockElement, List
from marko.md_renderer import MarkdownRenderer

# --- uuid minting: local uuid7 module ---
# (uuid7.py in this package is copied from Qatena's qatena/uuid7.py, stdlib-only;
#  swap for any UUIDv7 source if preferred — the format is the standard 8-4-4-4-12.)
from .uuid7 import new_uuid7
from .shape import collapse_inline_breaks, shape

# marker: ^[<uuid>]  (uuid = 32 hex + 4 hyphens = 36 chars)
_UUID36 = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
MARK_RE = re.compile(r"\^\[" + _UUID36 + r"\]\s*")
MARK_PLAIN_RE = re.compile(r"\^\[" + _UUID36 + r"\]")


def mint() -> str:
    return new_uuid7()


# --- per-file mutual exclusion (2026-12-28 issue report, issue 3) ---
# The editing style is read-modify-write-rename; without mutual exclusion,
# concurrent mutations of the SAME file race: the in-memory model applies
# every op while the disk writes interleave, and some writes are silently
# LOST (reproduced 2026-12-28: 3 concurrent appends, 1 persisted, 0 errors).
# Every mutating verb holds the file's lock across load -> mutate -> save.
# Scope: in-process (the MCP server dispatches sync tool calls on threads --
# the reported race). Out-of-process races are covered best-effort by the
# stale-write check in _save (mtime+size sampled at load, compared at save:
# a file changed underneath the operation fails loudly instead of being
# written over).
_FILE_LOCKS = {}
_FILE_LOCKS_GUARD = threading.Lock()


def _file_lock(path: str):
    """The re-entrant lock guarding all mutations of one file (keyed by
    real absolute path, so aliases of the same file share one lock)."""
    key = os.path.realpath(os.path.abspath(path))
    with _FILE_LOCKS_GUARD:
        lock = _FILE_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _FILE_LOCKS[key] = lock
        return lock


@contextmanager
def _dual_file_lock(path_a: str, path_b: str):
    """Both files' locks, acquired in a deterministic order (sorted real
    paths -- deadlock-proof regardless of call direction) and held for the
    WHOLE operation (user ruling 2026-12-29, FR2: locks BEFORE any read,
    held until after all hashing). Same path twice -> one lock (re-entrant).
    """
    keys = sorted({os.path.realpath(os.path.abspath(path_a)),
                   os.path.realpath(os.path.abspath(path_b))})
    acquired = []
    try:
        for k in keys:
            lock = _file_lock(k)
            lock.acquire()
            acquired.append(lock)
        yield
    finally:
        for lock in reversed(acquired):
            lock.release()


def _bchildren(el):
    return [c for c in (getattr(el, "children", []) or []) if isinstance(c, BlockElement)]


def _is_block(el):
    return isinstance(el, BlockElement)


def strip_marker(text: str) -> str:
    """Remove a leading ^[uuid] marker (and its trailing space) from content."""
    return MARK_RE.sub("", text, count=1)


def _norm_inline(s: str) -> str:
    """Collapse whitespace runs to single spaces and strip (semantic content)."""
    return re.sub(r"\s+", " ", s).strip()


# --- fail-closed validation helpers (HANDOFF section 13) ---

_UUID_SHAPE = re.compile(_UUID36)


class MalformedUuidError(ValueError):
    """A uuid address that is not even well-formed (wrong shape) -- distinct
    from a well-formed uuid that is merely absent. Carries a machine-readable
    ``code`` so a caller can branch on it as data, not prose. Subclasses
    ValueError, so every existing ``except ValueError`` path is unaffected."""
    code = "malformed_uuid"


def _require_uuid_shape(uuid, what: str = "uuid") -> None:
    """Fail closed on a malformed uuid BEFORE any lookup, so the two failure
    modes a caller must tell apart stay distinct:
      - malformed (MalformedUuidError, a ValueError): the address is not even
        a well-formed uuid, regardless of file contents;
      - absent (the KeyError the lookups raise): a well-formed uuid that no
        element in the file carries.
    Without this gate both collapse to 'not found', because a lookup just
    string-searches for ^[<uuid>] and a malformed string is simply absent."""
    if not isinstance(uuid, str) or not _UUID_SHAPE.fullmatch(uuid):
        raise MalformedUuidError(
            f"malformed {what}: {uuid!r} -- expected the 8-4-4-4-12 hex uuid "
            f"shape")


_UNSUPPORTED_BLOCKS = frozenset({
    "CodeBlock", "FencedCode", "Quote", "ThematicBreak", "HTMLBlock", "LinkRefDef",
})


def _check_content(content, what: str = "content") -> None:
    """The single-line content contract: content must be a single-line string
    and must not contain marker-shaped text (a second marker would corrupt
    addressing)."""
    if not isinstance(content, str):
        raise ValueError(f"{what} must be a string")
    if "\n" in content or "\r" in content:
        raise ValueError(f"{what} must be single-line (the tool's content contract)")
    if MARK_PLAIN_RE.search(content):
        raise ValueError(f"{what} must not contain marker-shaped ^[uuid] text")


def _check_marker_uniqueness(text: str) -> None:
    """Addressing requires uniqueness: any marker appearing more than once in
    the document is rejected before mutation, with the offenders named."""
    counts = {}
    for m in MARK_PLAIN_RE.finditer(text):
        counts[m.group(0)] = counts.get(m.group(0), 0) + 1
    dups = {k: v for k, v in counts.items() if v > 1}
    if dups:
        raise ValueError(
            f"duplicate uuid markers in document (ambiguous addressing): {dups}")


def _check_supported_blocks(doc) -> None:
    """Mutation refuses files containing block types outside the supported
    subset (HANDOFF 6.2): whole-document re-emission must not touch
    code blocks, quotes, thematic breaks, HTML, or link-ref defs."""
    def walk(el):
        for ch in _bchildren(el):
            t = ch.get_type()
            if t in _UNSUPPORTED_BLOCKS:
                raise ValueError(
                    f"unsupported markdown block in document: {t} at "
                    f"{ch.source_span} -- mutation refuses files outside the "
                    f"supported subset (HANDOFF 6.2)")
            walk(ch)
    walk(doc)


def _find_unsupported_blocks(doc):
    """Collect every unsupported block as (type, source_span) -- used by
    convert to name ALL offenders in one diagnostic (fail closed, no
    silent data loss)."""
    found = []

    def walk(el):
        for ch in _bchildren(el):
            t = ch.get_type()
            if t in _UNSUPPORTED_BLOCKS:
                found.append((t, ch.source_span))
            walk(ch)

    walk(doc)
    return found


def _read_lf(path: str, what: str = "file") -> str:
    """Read a file and normalize line terminators to LF (HANDOFF 6.1,
    superseded 2026-12-31: CRLF inputs are ACCEPTED, not refused). Position
    resolution assumes LF coordinates; normalization mirrors marko's
    _preprocess_text (\\r\\n and lone \\r -> \\n) so spans map directly.
    Emission stays LF -- a mutated CRLF file round-trips as LF (the shaped
    fixed point is LF); the normalization is an input accommodation, not a
    silent content change (no other byte is touched)."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"no such file: {path}")
    text = io.open(path, encoding="utf-8", newline="").read()
    return _normalize_lf(text)


def _normalize_lf(text: str) -> str:
    """Normalize line terminators to LF: \\r\\n -> \\n, then lone \\r -> \\n
    (marko's _preprocess_text order). Idempotent on LF-only text."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _check_parent_dir(path: str) -> None:
    """Create-if-missing is file-level only: the parent directory must
    already exist (no hidden mkdir -- user ruling 2026-12-29)."""
    d = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(d):
        raise ValueError(
            f"parent directory does not exist: {d} -- create is file-level "
            f"only; no hidden directory creation")


def _atomic_write(path: str, text: str) -> None:
    """Atomic write: temp file in the same directory, fsync, then
    os.replace. A failed or interrupted write never truncates the target
    (HANDOFF 13). Target permissions are preserved (mkstemp is 0600)."""
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".marko_doc_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(path):
            try:
                os.chmod(tmp, stat.S_IMODE(os.stat(path).st_mode))
            except OSError:
                pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def convert_markdown(source: str, target: str) -> dict:
    """Public entry: holds the target's lock so the must-not-exist check
    and the write cannot race (issue 3)."""
    with _file_lock(target):
        return _convert_markdown_impl(source, target)


def _convert_markdown_impl(source: str, target: str) -> dict:
    """Convert an arbitrary (plain) markdown file into uuid_md format:
    extract the supported elements (headings / bullets / paragraphs, with
    nesting), re-emit them through append_tree with fresh markers and shaped
    emission. The source is read-only; the target must not exist.

    Fail closed (ruled 2026-12-23): refuses existing targets, already-marked
    sources, non-LF sources, sources with unsupported block content (all
    offenders named -- never silently dropped), and sources with no
    supported elements. Returns a summary dict.
    """
    if os.path.exists(target):
        raise ValueError(f"refusing to overwrite existing file: {target}")
    text = _read_lf(source, "source")
    if MARK_PLAIN_RE.search(text):
        raise ValueError(
            "source already contains uuid markers -- it is already in "
            "uuid_md format; convert is for plain markdown")
    doc = marko.parse(text)
    unsupported = _find_unsupported_blocks(doc)
    if unsupported:
        kinds = sorted({t for t, _ in unsupported})
        raise ValueError(
            f"source contains unsupported markdown content: {kinds} "
            f"({len(unsupported)} block(s), first at {unsupported[0][1]}) -- "
            f"convert refuses lossy input (HANDOFF 6.2)")

    # extract elements in document order: (kind, attrs, clean content)
    els = []

    def item_content(item):
        para = next((c for c in _bchildren(item) if c.get_type() == "Paragraph"), None)
        if para is None:
            return ""
        s, e = para.source_span
        return _norm_inline(text[s:e])

    def walk_list(lst, depth):
        for it in _bchildren(lst):
            if it.get_type() != "ListItem":
                continue
            els.append(("bullet", {"depth": depth}, item_content(it)))
            for sub in _bchildren(it):
                if sub.get_type() == "List":
                    walk_list(sub, depth + 1)

    for ch in _bchildren(doc):
        t = ch.get_type()
        if t in ("Heading", "SetextHeading"):
            s, e = ch.source_span
            els.append(("heading", {"level": ch.level},
                        _norm_inline(re.sub(r"^#+\s*", "", text[s:e]))))
        elif t == "Paragraph":
            s, e = ch.source_span
            els.append(("paragraph", {}, _norm_inline(text[s:e])))
        elif t == "List":
            walk_list(ch, 0)

    if not els:
        raise ValueError("source contains no supported elements "
                         "(headings / bullets / paragraphs)")

    # build the tree for append_tree: auto refs; bullet depth -> parent ref
    nodes = []
    recent = {}  # depth -> ref of the most recent bullet at that depth
    counts = {"headings": 0, "paragraphs": 0, "bullets": 0}
    for i, (kind, attrs, content) in enumerate(els):
        ref = f"xE{i:05d}"
        node = {"ref": ref, "element": kind, "content": content}
        if kind == "heading":
            node["level"] = attrs["level"]
            node["parent"] = "root"
            recent = {}
            counts["headings"] += 1
        elif kind == "paragraph":
            node["parent"] = "root"
            recent = {}
            counts["paragraphs"] += 1
        else:
            depth = attrs["depth"]
            node["parent"] = (recent[depth - 1]
                              if depth > 0 and (depth - 1) in recent else "root")
            recent[depth] = ref
            for d in [d for d in recent if d > depth]:
                del recent[d]
            counts["bullets"] += 1
        nodes.append(node)

    tgt = MarkoDoc(target)
    minted = tgt.append_tree("root", nodes)
    return {"source": source, "target": target,
            "elements": len(els), "minted": len(minted), **counts}


def export_clean(path: str, target: str) -> dict:
    """Export a uuid_md file as clean markdown: strip every ^[uuid] marker
    (and its trailing space); layout preserved -- the source is already
    shaped, and prettification is other tools' job (ruled 2026-12-23).
    The marked file stays the source of truth; this is a one-way projection.
    The target must not exist. Returns a summary dict.
    """
    if os.path.exists(target):
        raise ValueError(f"refusing to overwrite existing file: {target}")
    text = _read_lf(path)
    _check_marker_uniqueness(text)
    clean, n = MARK_RE.subn("", text)
    _atomic_write(target, clean)
    return {"source": path, "target": target, "markers_stripped": n,
            "bytes": len(clean.encode("utf-8"))}


def _span_content(text: str, el) -> str:
    """Clean content of a block element (marker stripped, whitespace
    collapsed) -- the clone digest's unit."""
    t = el.get_type()
    if t in ("Heading", "SetextHeading"):
        s, e = el.source_span
        return _norm_inline(MARK_RE.sub("", re.sub(r"^#+\s*", "", text[s:e]), count=1))
    if t == "ListItem":
        para = next((c for c in _bchildren(el) if c.get_type() == "Paragraph"), None)
        if para is None or not para.source_span:
            return ""
        s, e = para.source_span
        return _norm_inline(MARK_RE.sub("", text[s:e], count=1))
    s, e = el.source_span
    return _norm_inline(MARK_RE.sub("", text[s:e], count=1))


def _extract_clone_elements(text: str, doc, owner, ancestors) -> list:
    """Extract the addressed element as a plain node tree (FR2): the bytes
    come from the SOURCE file spans -- never through caller reconstruction.

    Bullet: the element + its nested subtree (outliner convention).
    Heading: the element + its DERIVED SECTION RANGE (linear blocks up to
    the next same-or-higher-level heading; no heading-only mode -- user
    ruling 2026-12-29). Each node: {kind, content, level?, uuid, children}.
    """
    def uuid_of_span(raw: str):
        m = MARK_PLAIN_RE.search(raw)
        return m.group(0)[2:-1] if m else None

    def bullet_node(item):
        content = _span_content(text, item)
        s, e = next((c.source_span for c in _bchildren(item)
                     if c.get_type() == "Paragraph"), (None, None))
        uuid = uuid_of_span(text[s:e]) if s is not None else None
        children = []
        for sub in _bchildren(item):
            if sub.get_type() == "List":
                for it in _bchildren(sub):
                    if it.get_type() == "ListItem":
                        children.append(bullet_node(it))
        return {"kind": "bullet", "content": content, "uuid": uuid,
                "children": children}

    t = owner.get_type()
    if t == "ListItem":
        return [bullet_node(owner)]
    if t in ("Heading", "SetextHeading"):
        nodes = [{"kind": "heading", "content": _span_content(text, owner),
                  "level": owner.level, "uuid": uuid_of_span(text[owner.source_span[0]:owner.source_span[1]]),
                  "children": []}]
        kids = doc.children
        hidx = kids.index(owner)
        level = owner.level
        end = len(kids)
        for i in range(hidx + 1, len(kids)):
            c = kids[i]
            if (_is_block(c) and c.get_type() in ("Heading", "SetextHeading")
                    and c.level <= level):
                end = i
                break
        for c in kids[hidx + 1:end]:
            if not _is_block(c) or c.get_type() == "BlankLine":
                continue
            ct = c.get_type()
            if ct == "ListItem":
                nodes.append(bullet_node(c))
            elif ct == "List":
                # a merged list block: each item is a clone node in order
                for it in _bchildren(c):
                    if it.get_type() == "ListItem":
                        nodes.append(bullet_node(it))
            elif ct == "Paragraph":
                nodes.append({"kind": "paragraph",
                              "content": _span_content(text, c),
                              "uuid": uuid_of_span(text[c.source_span[0]:c.source_span[1]]),
                              "children": []})
            elif ct in ("Heading", "SetextHeading"):
                nodes.append({"kind": "heading", "content": _span_content(text, c),
                              "level": c.level,
                              "uuid": uuid_of_span(text[c.source_span[0]:c.source_span[1]]),
                              "children": []})
        return nodes
    raise ValueError(f"cannot clone element type: {t}")


def clone_element(source_path: str, uuid: str, dest_path: str,
                  dest_parent: str = "root", dest_sibling=None,
                  create: bool = False) -> dict:
    """Byte-faithful element copy (FR2, user ruling 2026-12-29): the content
    bytes are read from the SOURCE file's spans and written to the
    destination -- they never pass through caller reconstruction (the drift
    the report documented).

    Lock discipline (ruling): BOTH files' locks are acquired BEFORE any
    read (deterministic sorted order -- deadlock-proof) and held until
    AFTER all hashing.

    UUID policy: preserve the source uuid when it does not collide in the
    destination (markers are file-scoped; cross-file duplication keeps
    references resolvable); re-mint on collision. A same-file clone always
    re-mints (the uuid exists in the target by definition).

    Subtree: a bullet clones with its nested children; a heading clones its
    DERIVED SECTION RANGE (no heading-only mode -- user ruling 2026-12-29).

    Response: {"cloned": [uuids in order], "source_sha512", "dest_sha512",
    "content_length"} -- the two SHA512 digests cover the joined clean
    content (source side and destination read-back); equality verifies the
    copy without a second manual read.
    """
    with _dual_file_lock(source_path, dest_path):
        # ---- source read (under lock) ----
        src = MarkoDoc(source_path)
        stext, sdoc = src._load_mut()
        owner, ancestors = _find_with_ancestors(stext, sdoc, uuid)
        if owner is None:
            raise KeyError(f"uuid not found: {uuid}")
        elements = _extract_clone_elements(stext, sdoc, owner, ancestors)

        # ---- source digest (clean content, joined; under lock) ----
        def flatten(els):
            out = []
            for el in els:
                out.append(el["content"])
                out.extend(flatten(el.get("children", [])))
            return out
        src_contents = flatten(elements)
        joined_src = "\n".join(src_contents)
        source_sha = hashlib.sha512(joined_src.encode("utf-8")).hexdigest()

        # ---- destination (under lock; create-if-missing per FR3) ----
        created = False
        if create and not os.path.exists(dest_path):
            _check_parent_dir(dest_path)
            _atomic_write(dest_path, "")
            created = True
        elif not os.path.exists(dest_path):
            raise FileNotFoundError(f"no such file: {dest_path}")
        try:
            dst = MarkoDoc(dest_path)
            dtext, ddoc = dst._load_mut()
            # ---- build the node tree (uuid policy applied per node) ----
            nodes = []
            counter = [0]

            def build(el, parent_ref, first):
                counter[0] += 1
                ref = f"xCl{counter[0]:05d}"
                node = {"ref": ref, "element": el["kind"],
                        "content": el["content"]}
                if el["kind"] == "heading":
                    node["level"] = el["level"]
                u = el.get("uuid")
                if u and f"^[{u}]" not in dtext:
                    node["uuid"] = u  # preserve (no collision)
                node["parent"] = parent_ref
                if first and dest_sibling is not None:
                    node["sibling"] = dest_sibling
                nodes.append(node)
                for ch in el.get("children", []):
                    build(ch, ref, False)

            if elements[0]["kind"] == "heading":
                # section-range clone: flat siblings, each parented to the
                # destination scope; array order keeps them consecutive
                for i, el in enumerate(elements):
                    build(el, dest_parent, i == 0)
            else:
                build(elements[0], dest_parent, True)

            result = dst.append_tree(dest_parent, nodes)
        except BaseException:
            if created:
                try:
                    os.remove(dest_path)
                except OSError:
                    pass
            raise

        # ---- destination read-back + digest (under lock) ----
        dtext2 = io.open(dest_path, encoding="utf-8", newline="").read()
        ddoc2 = marko.parse(dtext2)
        dest_contents = []
        # nodes were assigned refs xCl00001.. in build order; result maps
        # ref -> uuid, so ordered_uuids preserves the clone order
        ordered_uuids = [result[f"xCl{i:05d}"] for i in range(1, counter[0] + 1)]
        for u in ordered_uuids:
            own, _ = _find_with_ancestors(dtext2, ddoc2, u)
            if own is None:
                raise ValueError(f"clone read-back: uuid {u} not found in destination")
            dest_contents.append(_span_content(dtext2, own))
        joined_dest = "\n".join(dest_contents)
        dest_sha = hashlib.sha512(joined_dest.encode("utf-8")).hexdigest()

        return {"cloned": ordered_uuids,
                "source_sha512": source_sha,
                "dest_sha512": dest_sha,
                "content_length": len(joined_src)}


def list_sections(path: str) -> str:
    """The md_list_sections rendering, as a shared function: one line per
    heading, indented by level -- "[level] uuid text" (clean content,
    markers stripped) -- plus an extent annotation per heading: the uuid of
    the next same-or-higher-level heading that terminates its derived range
    (the section-placement range, HANDOFF 16), and that range's bullet count.

    Shared by the md_list_sections tool and clone_skeleton's response, so the
    skeleton clone's output is literally the listing format rendered against
    the new file (user ruling 2026-12-29)."""
    text = _read_lf(path)
    doc = marko.parse(text)
    kids = _bchildren(doc)

    def heading_uuid(ch):
        s, e = ch.source_span
        m = MARK_PLAIN_RE.search(text[s:e])
        return m.group(0)[2:-1] if m else None

    def count_bullets(blocks):
        """Bullets in a block run, nested lists included (the same count
        md_list_bullets' section filter would show)."""
        n = 0

        def walk_list(lst):
            nonlocal n
            for it in lst.children:
                if not _is_block(it) or it.get_type() != "ListItem":
                    continue
                n += 1
                for sub in it.children:
                    if _is_block(sub) and sub.get_type() == "List":
                        walk_list(sub)

        for b in blocks:
            if _is_block(b) and b.get_type() == "List":
                walk_list(b)
        return n

    lines = []
    for i, ch in enumerate(kids):
        if ch.get_type() not in ("Heading", "SetextHeading"):
            continue
        # The derived range: this heading plus the blocks up to the next
        # same-or-higher-level heading (the placement code's rule, HANDOFF 16).
        end = len(kids)
        for j in range(i + 1, len(kids)):
            c = kids[j]
            if (c.get_type() in ("Heading", "SetextHeading")
                    and c.level <= ch.level):
                end = j
                break
        s, e = ch.source_span
        raw = text[s:e]
        uuid = heading_uuid(ch)
        content = _norm_inline(MARK_RE.sub("", re.sub(r"^#+\s*", "", raw), count=1))
        indent = "  " * max(0, ch.level - 1)
        next_uuid = heading_uuid(kids[end]) if end < len(kids) else None
        nb = count_bullets([c for c in kids[i + 1:end]
                            if c.get_type() != "BlankLine"])
        lines.append(
            f"{indent}[{ch.level}] {uuid or '(no marker)'} {content}"
            f" (extent: {next_uuid or '(end of document)'}, {nb} bullets)")
    if not lines:
        return "(no headings found)"
    return "\n".join(lines)


def clone_skeleton(source_path: str, dest_path: str,
                   remint: bool = False) -> str:
    """Heading-skeleton clone (user ruling 2026-12-29): the heading tree of
    a source file, cloned into a NEW destination file -- headings only
    (no bullets, no paragraphs), document order, levels and text preserved.

    - Destination MUST NOT exist: auto-fail (this verb creates; it never
      writes over -- unlike FR3's create-or-proceed key).
    - Parent directory must exist (no hidden mkdir; FR3 discipline).
    - Empty source is fine: the (empty) file is created and the response is
      the empty-listing marker.
    - UUID policy, stated per case: a source heading WITH a marker uuid is
      PRESERVED by default (remint=False; a fresh destination has no
      collision, FR2's policy uniform, migrations stay reference-valid)
      and REPLACED by a fresh uuid under remint=True. A MARKER-LESS source
      heading gets a FRESH uuid in BOTH modes -- there is no source uuid
      to preserve (new-file elements mint; the stability invariant covers
      existing uuids). Default = preserve-where-possible, mint-where-
      necessary; remint=True = mint everything.
    - Source guard posture: listing verbs' -- the skeleton only READS
      heading spans (never re-emits the source), so unsupported blocks in
      the source do not refuse it.
    - Lock discipline (FR2 ruling): both files' locks held from before any
      read until after the response build.
    - Rollback: a failed write removes the just-minted destination
      (all-or-nothing; FR3 discipline).

    Response: the md_list_sections format rendered against the NEW file
    (indent [level] uuid content) -- the uuids shown are the new file's
    addressing handles, chainable immediately.
    """
    with _dual_file_lock(source_path, dest_path):
        # ---- source read (listing posture: parse, no subset guard) ----
        if not os.path.exists(source_path):
            raise FileNotFoundError(f"no such file: {source_path}")
        stext = _read_lf(source_path, "source")
        sdoc = marko.parse(stext)
        headings = []
        for ch in _bchildren(sdoc):
            if ch.get_type() not in ("Heading", "SetextHeading"):
                continue
            s, e = ch.source_span
            raw = stext[s:e]
            m = MARK_PLAIN_RE.search(raw)
            content = _norm_inline(MARK_RE.sub("", re.sub(r"^#+\s*", "", raw),
                                             count=1))
            headings.append({"level": ch.level, "content": content,
                             "uuid": m.group(0)[2:-1] if m else None})

        # ---- destination: auto-fail if it exists ----
        if os.path.exists(dest_path):
            raise ValueError(
                f"destination exists: {dest_path} -- skeleton clone creates "
                f"a NEW file (auto-fail); pick another path")
        _check_parent_dir(dest_path)
        created = False
        try:
            _atomic_write(dest_path, "")
            created = True
            dst = MarkoDoc(dest_path)
            nodes = []
            for i, h in enumerate(headings):
                node = {"ref": f"xSk{i:05d}", "element": "heading",
                        "content": h["content"], "level": h["level"]}
                if h["uuid"] and not remint:
                    node["uuid"] = h["uuid"]  # preserve (fresh dest: no collision)
                nodes.append(node)
            if nodes:
                dst.append_tree("root", nodes)
        except BaseException:
            if created:
                try:
                    os.remove(dest_path)
                except OSError:
                    pass
            raise

        # ---- response: the listing format rendered against the new file ----
        return list_sections(dest_path)


class MarkoDoc:
    """A markdown document addressed and edited through marko."""

    def __init__(self, path: str):
        self.path = path
        self._load_stamp = None  # (mtime_ns, size) sampled at load; see _save
        self.last_created = False  # True iff the most recent create-mode call minted the file

    # ---- create-if-missing (user ruling 2026-12-29, FR3) ----
    def _create_if_missing(self) -> bool:
        """Create an empty file at the path if it does not exist. The empty
        file is the canonical minted state (zero bytes: parses clean, passes
        the supported-subset guard). Parent dir must exist (no hidden mkdir).
        Returns True iff THIS call minted the file."""
        if os.path.exists(self.path):
            return False
        _check_parent_dir(self.path)
        _atomic_write(self.path, "")
        self.last_created = True
        return True

    def _rollback_created(self) -> None:
        """Undo a create when the mutation that rode it failed: the file was
        minted by THIS call, so removing it loses no user data (all-or-
        nothing)."""
        try:
            os.remove(self.path)
        except OSError:
            pass
        self.last_created = False

    # ---- io (read-before-write: build full text, then write) ----
    def _load(self) -> str:
        if not os.path.exists(self.path):
            return ""
        text = io.open(self.path, encoding="utf-8", newline="").read()
        # CRLF accepted 2026-12-31 (supersedes the LF-only refusal): normalize
        # to LF so position resolution's coordinates map directly. Emission
        # stays LF -- a mutated CRLF file round-trips as LF.
        return _normalize_lf(text)

    def _save(self, text: str) -> None:
        """Atomic write through the shared helper (HANDOFF 13): a failed or
        interrupted write never truncates the target.

        Write-time validation (2026-12-28, issue report issue 1): the shaped
        text is re-parsed and checked against the supported subset BEFORE the
        write. Emission shaping (line wrapping) can introduce block-level
        structure the caller never wrote; if the text about to be persisted
        contains an unsupported block, the OFFENDING write is refused here --
        the document never enters the poisoned state where every later
        mutation is refused. Prevention lives in shape.py's glue rule; this
        is the fail-at-the-offender backstop."""
        doc = self._parse(text)
        try:
            _check_supported_blocks(doc)
        except ValueError:
            raise ValueError(
                "the write being saved would introduce an unsupported block "
                "into the document -- refused at the offending write (the "
                "document would otherwise be poisoned for all later "
                "mutations); rephrase the content and retry")
        if (self._load_stamp is not None
                and os.path.exists(self.path)
                and self._stamp() != self._load_stamp):
            raise ValueError(
                "file changed on disk since this operation read it "
                "(concurrent or external modification) -- refusing to write "
                "over it; re-read the file and retry")
        _atomic_write(self.path, text)

    def _parse(self, text: str):
        return marko.parse(text)

    def _render(self, doc) -> str:
        return MarkdownRenderer().render(doc)

    def _stamp(self):
        """The file's (mtime_ns, size) -- the stale-write sentinel."""
        st = os.stat(self.path)
        return (st.st_mtime_ns, st.st_size)

    def _load_mut(self):
        """Load + validate for a mutation path: LF-only, marker uniqueness,
        supported block subset. Returns (text, doc). Also samples the
        stale-write sentinel (issue 3): _save refuses to write over a file
        that changed on disk since this sample."""
        text = self._load()
        self._load_stamp = self._stamp() if os.path.exists(self.path) else None
        doc = self._parse(text)
        _check_marker_uniqueness(text)
        _check_supported_blocks(doc)
        return text, doc

    def _emit(self, doc) -> str:
        """The save path: collapse wrapped inline text to single lines,
        render, then apply the emission shaping pass (blank lines + wrap).
        Every verb writes through _emit, so the on-disk form is always the
        shaped one and re-emission is a fixed point, not a drift."""
        collapse_inline_breaks(doc)
        return shape(self._render(doc))

    # ---- addressing: find the element node that owns a uuid marker ----
    def find_by_uuid(self, uuid: str):
        text = self._load()
        doc = self._parse(text)
        return _find_owner(text, doc, uuid)

    # ---- node construction from a content fragment ----
    def _build_heading(self, uuid, content, level):
        frag = f"{'#' * level} ^[{uuid}] {content}\n"
        return self._parse(frag).children[0]

    def _build_paragraph(self, uuid, content):
        frag = f"^[{uuid}] {content}\n"
        return self._parse(frag).children[0]

    def _build_bullet_list(self, uuid, content):
        """Return (List_node, ListItem_node) for a fresh bullet."""
        frag = f"- ^[{uuid}] {content}\n"
        lst = self._parse(frag).children[0]
        item = lst.children[0]
        return lst, item

    # ---- the two core verbs ----
    def insert(self, parent, element, content, sibling=None, create=False,
               **attrs) -> str:
        return self._mutate(parent, element, content, position="first",
                            sibling=sibling, create=create, **attrs)

    def append(self, parent, element, content, sibling=None, create=False,
               **attrs) -> str:
        return self._mutate(parent, element, content, position="last",
                            sibling=sibling, create=create, **attrs)

    def edit(self, uuid: str, content: str, create=False, **attrs):
        """Public entry: holds the file lock across the whole mutation
        (issue 3: concurrent same-file ops serialize). create=True: mint an
        empty file at the path first if it is missing (FR3); on failure the
        just-minted file is rolled back."""
        with _file_lock(self.path):
            created = self._create_if_missing() if create else False
            try:
                return self._edit_impl(uuid, content, **attrs)
            except BaseException:
                if created:
                    self._rollback_created()
                raise

    def _edit_impl(self, uuid: str, content: str, preloaded=None, save=True, **attrs):
        """Replace an element's content, keeping its uuid marker.
        Bullet: replaces only the bullet's OWN text (nested sub-bullets survive).
        Heading: 'level' may be re-given (default keeps the original level).
        Returns the new clean content (unchanged uuid)."""
        _check_content(content, "edit content")
        if preloaded is None:
            preloaded = self._load_mut()
        text, doc = preloaded
        owner, ancestors = _find_with_ancestors(text, doc, uuid)
        if owner is None:
            raise KeyError(f"uuid not found: {uuid}")
        t = owner.get_type()
        if t == "ListItem":
            para = next((c for c in _bchildren(owner) if c.get_type() == "Paragraph"), None)
            if para is None:
                raise ValueError("bullet has no paragraph to edit")
            new_para = self._parse(f"^[{uuid}] {content}\n").children[0]
            owner.children[owner.children.index(para)] = new_para
        elif t in ("Heading", "SetextHeading"):
            level = attrs.get("level", getattr(owner, "level", 1))
            new = self._build_heading(uuid, content, level)
            parent = ancestors[-1]
            parent.children[parent.children.index(owner)] = new
        elif t == "Paragraph":
            new = self._build_paragraph(uuid, content)
            parent = ancestors[-1]
            parent.children[parent.children.index(owner)] = new
        else:
            raise ValueError(f"cannot edit element type: {t}")
        if save:
            self._save(self._emit(doc))
        return content

    def delete(self, uuid: str, create=False):
        """Public entry: holds the file lock across the whole mutation
        (issue 3: concurrent same-file ops serialize). create=True: mint an
        empty file at the path first if it is missing (FR3); on failure the
        just-minted file is rolled back."""
        with _file_lock(self.path):
            created = self._create_if_missing() if create else False
            try:
                return self._delete_impl(uuid)
            except BaseException:
                if created:
                    self._rollback_created()
                raise

    def _delete_impl(self, uuid: str, preloaded=None, save=True):
        """Delete an element by uuid. Deleting a bullet removes its whole
        subtree (nested sub-bullets go with it); if a List is left empty it is
        removed too. Returns the deleted element's clean content."""
        if preloaded is None:
            preloaded = self._load_mut()
        text, doc = preloaded
        owner, ancestors = _find_with_ancestors(text, doc, uuid)
        if owner is None:
            raise KeyError(f"uuid not found: {uuid}")
        t = owner.get_type()
        # capture clean content before removal
        if t == "ListItem":
            para = next((c for c in _bchildren(owner) if c.get_type() == "Paragraph"), None)
            content = ""
            if para is not None and para.source_span:
                s, e = para.source_span
                content = _norm_inline(MARK_RE.sub("", text[s:e], count=1))
        elif t in ("Heading", "SetextHeading"):
            s, e = owner.source_span
            content = _norm_inline(MARK_RE.sub("", re.sub(r"^#+\s*", "", text[s:e]), count=1))
        elif t == "Paragraph":
            s, e = owner.source_span
            content = _norm_inline(MARK_RE.sub("", text[s:e], count=1))
        else:
            raise ValueError(f"cannot delete element type: {t}")
        # remove from parent
        parent = ancestors[-1]
        del parent.children[parent.children.index(owner)]
        # cascade: if a List was left with no items, drop the empty List
        if t == "ListItem" and parent.get_type() == "List":
            if not any(_is_block(c) and c.get_type() == "ListItem" for c in parent.children):
                if len(ancestors) >= 2:
                    gparent = ancestors[-2]
                    del gparent.children[gparent.children.index(parent)]
        if save:
            self._save(self._emit(doc))
        return content

    def append_tree(self, parent, nodes, create=False) -> dict:
        """Public entry: holds the file lock across the whole mutation
        (issue 3: concurrent same-file ops serialize). create=True: mint an
        empty file at the path first if it is missing (FR3); on failure the
        just-minted file is rolled back."""
        with _file_lock(self.path):
            created = self._create_if_missing() if create else False
            try:
                return self._append_tree_impl(parent, nodes)
            except BaseException:
                if created:
                    self._rollback_created()
                raise

    def _append_tree_impl(self, parent, nodes, preloaded=None, save=True) -> dict:
        """Build a whole element tree in ONE parse/mutate/render/save cycle.

        parent: graft point -- "root", an existing bullet (ListItem) uuid, or
        an existing heading uuid (section placement, mirroring insert/append:
        nodes land at the END of the section; bullets join its trailing list).
        nodes: list of dicts, each:
            ref     -- REQUIRED, x-prefixed transient label (e.g. "xNew Tree");
                       request-local, never written to the document
            element -- "heading" (requires int level 1..6), "bullet", "paragraph"
            content -- single-line clean text, no marker-shaped text
            level   -- heading level (int 1..6)
            parent  -- optional: "root", an existing uuid (bullet = nesting,
                       heading = section placement), or an x-ref of another
                       node in this call (default: this verb's parent)
            sibling -- optional (HANDOFF 17): an x-ref of an EARLIER node in
                       this call, or an existing document uuid. The new
                       element is placed directly after the sibling, using the
                       join-or-new-block rule (bullet sibling + bullet element
                       joins that list; else a standalone block after the
                       sibling's top-level block). The node's parent scopes
                       the sibling; scope mismatch and re-merge adjacency are
                       refused.
        Returns {ref: minted uuid}. All-or-nothing: any validation failure
        (bad ref, duplicate ref, unknown ref, cycle, bad content/level/parent)
        writes nothing. Sibling document order follows the nodes array order;
        forward refs are allowed (placement attaches with the parent node).
        """
        if not isinstance(nodes, list) or not nodes:
            raise ValueError("nodes must be a non-empty list")
        if preloaded is None:
            preloaded = self._load_mut()
        text, doc = preloaded

        # graft point
        if parent == "root":
            pass
        else:
            if not isinstance(parent, str) or not parent:
                raise ValueError(
                    "tree parent must be 'root', an existing bullet uuid, or "
                    "an existing heading uuid (section placement)")
            graft = _find_owner(text, doc, parent)
            if graft is None:
                raise KeyError(f"tree parent uuid not found: {parent}")
            if graft.get_type() not in ("ListItem", "Heading", "SetextHeading"):
                raise ValueError(
                    "tree parent must be 'root', an existing bullet "
                    "(ListItem), or a heading (section); paragraphs are leaves")

        # pass 1: validate schemas, mint uuids, build nodes
        ref_map = {}   # ref -> (el, uuid, element, lst)
        order = []
        seen_refs = set()
        seen_uuids = set()
        for i, node in enumerate(nodes):
            if not isinstance(node, dict):
                raise ValueError(f"node {i}: must be an object")
            ref = node.get("ref")
            element = node.get("element")
            content = node.get("content")
            nparent = node.get("parent", parent)
            if not isinstance(ref, str) or not ref.startswith("x") or len(ref) < 2:
                raise ValueError(
                    f"node {i}: ref must be an x-prefixed label (e.g. 'xNew Tree'), got {ref!r}")
            if ref in seen_refs:
                raise ValueError(f"node {i}: duplicate ref {ref!r}")
            seen_refs.add(ref)
            if element not in ("heading", "bullet", "paragraph"):
                raise ValueError(f"node {i} ({ref}): unknown element type {element!r}")
            _check_content(content, f"node {i} ({ref}) content")
            # optional uuid-preservation field (FR2/md_clone): a caller-
            # supplied uuid is honored when it is well-formed, absent from
            # the base text (no duplicate-marker collision), and unused
            # within this call; otherwise the node mints.
            want_uuid = node.get("uuid")
            if want_uuid is not None:
                if not isinstance(want_uuid, str) or not _UUID_SHAPE.fullmatch(want_uuid):
                    raise ValueError(
                        f"node {i} ({ref}): uuid must be a UUID string "
                        f"(8-4-4-4-12 hex)")
                if want_uuid in seen_uuids:
                    raise ValueError(
                        f"node {i} ({ref}): duplicate uuid {want_uuid} within the call")
                if f"^[{want_uuid}]" in text:
                    raise ValueError(
                        f"node {i} ({ref}): uuid {want_uuid} already present "
                        f"in the document -- collision")
                seen_uuids.add(want_uuid)
            level = None
            if element == "heading":
                level = node.get("level")
                if not isinstance(level, int) or not 1 <= level <= 6:
                    raise ValueError(f"node {i} ({ref}): heading requires int level in 1..6")
            if not isinstance(nparent, str) or not nparent:
                raise ValueError(
                    f"node {i} ({ref}): parent must be 'root', a uuid, or an x-ref")
            if nparent == "root":
                pkind = ("root", None)
            elif nparent.startswith("x"):
                pkind = ("ref", nparent)
                if nparent == ref:
                    raise ValueError(f"node {i} ({ref}): self-parent")
            elif _UUID_SHAPE.fullmatch(nparent):
                pkind = ("uuid", nparent)
            else:
                raise ValueError(
                    f"node {i} ({ref}): parent {nparent!r} is not 'root', a uuid, or an x-ref")
            uuid = want_uuid if want_uuid is not None else mint()
            if element == "heading":
                el = self._build_heading(uuid, content, level)
            elif element == "paragraph":
                el = self._build_paragraph(uuid, content)
            else:
                lst, el = self._build_bullet_list(uuid, content)
            sspec = node.get("sibling")
            if sspec is not None and (not isinstance(sspec, str) or not sspec):
                raise ValueError(
                    f"node {i} ({ref}): sibling must be an x-ref or a uuid string")
            ref_map[ref] = (el, uuid, element, lst if element == "bullet" else None,
                            nparent, sspec)
            order.append(ref)

        # cycle check on the ref-parent graph
        for ref in order:
            pspec = ref_map[ref][4]
            if not pspec.startswith("x"):
                continue
            seen = set()
            cur = ref
            while True:
                if cur in seen:
                    raise ValueError(f"ref cycle involving {cur!r}")
                seen.add(cur)
                pk = ref_map[cur][4]
                if not pk.startswith("x"):
                    break
                if pk not in ref_map:
                    raise ValueError(f"node {cur!r}: parent ref {pk!r} not declared")
                cur = pk

        # Pre-resolve every uuid-addressed parent/sibling against the BASE
        # tree (bug #1 fix, 2026-12-29): fragment-built nodes carry
        # fragment-local source_spans; resolving uuid targets BY POSITION
        # after fragment nodes are placed (pass 2) can misresolve when a
        # marker position falls inside such a span. Resolving all of them
        # against the base tree BEFORE any placement closes that drift
        # window; placement then works from the resolved node objects.
        resolved_target = {}   # uuid -> node (parent, both placement paths)
        resolved_sibling = {}  # uuid -> node (sibling-anchored path)
        for ref in order:
            el, uuid, element, lst, pspec, sspec = ref_map[ref]
            if (sspec is not None and not sspec.startswith("x")
                    and sspec not in resolved_sibling):
                node = _find_owner(text, doc, sspec)
                if node is None:
                    raise KeyError(f"node {ref!r}: sibling uuid not found: {sspec}")
                resolved_sibling[sspec] = node
            if (pspec != "root" and not pspec.startswith("x")
                    and pspec not in resolved_target):
                node = _find_owner(text, doc, pspec)
                if node is None:
                    raise KeyError(f"parent uuid not found: {pspec}")
                resolved_target[pspec] = node

        # pass 2: place in array order (forward refs attach with the parent node)
        placed = set()  # refs placed so far -- sibling xrefs must be earlier
        for ref in order:
            el, uuid, element, lst, pspec, sspec = ref_map[ref]
            if sspec is not None:
                # ---- sibling-anchored placement (HANDOFF 17) ----
                if sspec.startswith("x"):
                    if sspec not in ref_map:
                        raise ValueError(
                            f"node {ref!r}: sibling ref {sspec!r} not declared")
                    if sspec not in placed:
                        raise ValueError(
                            f"node {ref!r}: sibling xref {sspec!r} must "
                            f"reference an earlier node in this call")
                    sib = ref_map[sspec][0]
                else:
                    sib = resolved_sibling[sspec]
                # resolve the parent scope node
                if pspec == "root":
                    ptype, parent_node = "root", doc
                elif pspec.startswith("x"):
                    if pspec not in ref_map:
                        raise ValueError(
                            f"node {ref!r}: parent ref {pspec!r} not declared")
                    parent_node = ref_map[pspec][0]
                    ptype = parent_node.get_type()
                else:
                    parent_node = resolved_target[pspec]
                    ptype = parent_node.get_type()
                if ptype == "ListItem" and element != "bullet":
                    raise ValueError(
                        f"node {ref!r}: headings/paragraphs cannot nest under "
                        f"a bullet -- with a bullet parent, sibling placement "
                        f"only joins bullet lists")
                if element == "bullet":
                    self._place_sibling(doc, ptype, parent_node, sib,
                                        element, None, lst, el)
                else:
                    self._place_sibling(doc, ptype, parent_node, sib,
                                        element, el, None, None)
                placed.add(ref)
                continue
            if pspec == "root":
                if element == "bullet":
                    self._place_bullet_root(doc, el, lst, "last")
                else:
                    self._place(doc, el, "last", is_bullet=False)
                placed.add(ref)
                continue
            if pspec.startswith("x"):
                if pspec not in ref_map:
                    raise ValueError(f"node {ref!r}: parent ref {pspec!r} not declared")
                target = ref_map[pspec][0]
            else:  # existing uuid
                target = resolved_target[pspec]
            ttype = target.get_type()
            if ttype == "ListItem":
                if element != "bullet":
                    raise ValueError(
                        f"node {ref!r}: only bullets can nest under a bullet; got {element}")
                self._place_bullet_under_item(target, el, lst, "last")
            elif ttype in ("Heading", "SetextHeading"):
                # Section placement (2026-12-28 issue 4): a heading parent
                # means placement over the derived section range, mirroring
                # _mutate's heading branch -- append semantics = end of
                # section (a bullet joins the section's trailing list;
                # anything else lands after the section's last block).
                if element == "bullet":
                    self._place_in_section(doc, target, None, "last",
                                           is_bullet=True, lst=lst, item=el)
                else:
                    self._place_in_section(doc, target, el, "last")
            else:
                raise ValueError(
                    f"parent {pspec!r} is not a bullet (ListItem) or a heading "
                    f"(section); got {ttype} -- paragraphs are leaves")
            placed.add(ref)

        if save:
            self._save(self._emit(doc))
        return {ref: ref_map[ref][1] for ref in order}

    def _mutate(self, parent, element, content, position, sibling=None,
                create=False, **attrs) -> str:
        """Public entry: holds the file lock across the whole mutation
        (issue 3: concurrent same-file ops serialize). create=True: mint an
        empty file at the path first if it is missing (FR3); on failure the
        just-minted file is rolled back."""
        with _file_lock(self.path):
            created = self._create_if_missing() if create else False
            try:
                return self._mutate_impl(parent, element, content, position,
                                         sibling=sibling, **attrs)
            except BaseException:
                if created:
                    self._rollback_created()
                raise

    def _mutate_impl(self, parent, element, content, position, sibling=None,
                     preloaded=None, save=True, **attrs) -> str:
        if element not in ("heading", "bullet", "paragraph"):
            raise ValueError(f"unknown element type: {element!r}")
        _check_content(content, "content")
        uuid = mint()
        if preloaded is None:
            preloaded = self._load_mut()
        text, doc = preloaded
        root = doc  # Document node; children are top-level blocks

        if parent != "root":
            node = _find_owner(text, doc, parent)
            if node is None:
                raise KeyError(f"parent uuid not found: {parent}")
            ptype = node.get_type()
        else:
            node = root
            ptype = "root"

        # Parent model (ruled 2026-12-23): root | bullet (nesting) | heading
        # (section -- a derived range). Paragraphs are leaves: rejected.
        if ptype not in ("root", "ListItem", "Heading", "SetextHeading"):
            raise ValueError(
                f"parent must be 'root', a bullet (ListItem), or a heading "
                f"(section); got {ptype} -- paragraphs are leaves")

        if sibling is not None:
            # ---- sibling-anchored placement (ruled 2026-12-23, HANDOFF 17) ----
            # parent scopes (nesting); sibling positions in the vertical
            # spread: join the sibling's type if it can (bullet after bullet
            # joins that list, directly after the sibling), else start a new
            # standalone block directly after the sibling's top-level block.
            # `position` (first/last) is superseded by the sibling anchor.
            if not isinstance(sibling, str) or not sibling:
                raise ValueError("sibling must be a uuid string")
            sib = _find_owner(text, doc, sibling)
            if sib is None:
                raise KeyError(f"sibling uuid not found: {sibling}")
            if ptype == "ListItem" and element != "bullet":
                raise ValueError(
                    "headings/paragraphs cannot nest under a bullet -- with a "
                    "bullet parent, sibling placement only joins bullet lists")
            if element == "heading":
                level = attrs.get("level")
                if not isinstance(level, int) or not 1 <= level <= 6:
                    raise ValueError("heading requires an int 'level' in 1..6")
                new = self._build_heading(uuid, content, level)
                lst = item = None
            elif element == "paragraph":
                new = self._build_paragraph(uuid, content)
                lst = item = None
            else:
                lst, item = self._build_bullet_list(uuid, content)
                new = None
            self._place_sibling(root, ptype, node, sib, element, new, lst, item)
        elif element == "heading":
            level = attrs.get("level")
            if not isinstance(level, int) or not 1 <= level <= 6:
                raise ValueError("heading requires an int 'level' in 1..6")
            new = self._build_heading(uuid, content, level)
            if ptype == "root":
                self._place(node, new, position, is_bullet=False)
            elif ptype == "ListItem":
                raise ValueError(
                    "headings/paragraphs cannot nest under a bullet -- use "
                    "'root' or a heading (section) parent")
            else:
                self._place_in_section(root, node, new, position)
        elif element == "paragraph":
            new = self._build_paragraph(uuid, content)
            if ptype == "root":
                self._place(node, new, position, is_bullet=False)
            elif ptype == "ListItem":
                raise ValueError(
                    "headings/paragraphs cannot nest under a bullet -- use "
                    "'root' or a heading (section) parent")
            else:
                self._place_in_section(root, node, new, position)
        else:  # bullet
            lst, item = self._build_bullet_list(uuid, content)
            if ptype == "root":
                self._place_bullet_root(root, item, lst, position)
            elif ptype == "ListItem":
                self._place_bullet_under_item(node, item, lst, position)
            else:
                self._place_in_section(root, node, None, position,
                                       is_bullet=True, lst=lst, item=item)

        if save:
            self._save(self._emit(doc))
        return uuid

    # ---- move (FR1, user ruling 2026-12-29): uuid-preserving relocate ----
    def move(self, uuid: str, to_parent, sibling=None, position="last") -> dict:
        """Public entry: holds the file lock across the whole mutation.
        Move requires an existing file (no create key -- a move's element
        must exist to be moved)."""
        with _file_lock(self.path):
            return self._move_impl(uuid, to_parent, sibling, position)

    def _move_impl(self, uuid: str, to_parent, sibling=None, position="last",
                   preloaded=None, save=True) -> dict:
        """Relocate an element, PRESERVING its marker uuid (FR1).

        Bullet: moves with its subtree (outliner convention). Heading: moves
        with its derived section range (the heading plus the blocks up to the
        next same-or-higher-level heading) -- a heading moved alone would
        silently re-parent its content into the preceding section.

        to_parent: "root", a bullet uuid (nesting), or a heading uuid
        (section). sibling: destination anchor (same rules as insert/append,
        including the list-split amendment). position: first/last, superseded
        by sibling. Cycle refusal: to_parent == the element or one of its
        descendants. Same scope + already at the target position: honest
        no-op (noop: true, nothing written).

        Returns {"uuid", "new_parent", "index", "noop"}: index is the moved
        element's 0-based position within its new container (list children
        for bullets; root children for top-level heading moves).
        """
        if preloaded is None:
            preloaded = self._load_mut()
        text, doc = preloaded
        root = doc
        owner, ancestors = _find_with_ancestors(text, doc, uuid)
        if owner is None:
            raise KeyError(f"uuid not found: {uuid}")
        t = owner.get_type()
        if t not in ("ListItem", "Heading", "SetextHeading"):
            raise ValueError(
                f"cannot move element type: {t} -- paragraphs are leaves")

        # ---- resolve the destination parent (base tree; single op, no
        # fragment nodes exist yet, so position resolution is coherent) ----
        if to_parent == "root":
            ptype, dest = "root", root
        else:
            if not isinstance(to_parent, str) or not to_parent:
                raise ValueError(
                    "to_parent must be 'root', a bullet uuid, or a heading uuid")
            dest = _find_owner(text, doc, to_parent)
            if dest is None:
                raise KeyError(f"to_parent uuid not found: {to_parent}")
            ptype = dest.get_type()
        if ptype not in ("root", "ListItem", "Heading", "SetextHeading"):
            raise ValueError(
                f"to_parent must be 'root', a bullet (ListItem), or a heading "
                f"(section); got {ptype} -- paragraphs are leaves")

        # ---- cycle refusals ----
        if dest is owner:
            raise ValueError(f"cannot move {uuid} under itself (cycle)")
        if ptype == "ListItem":
            def _contains(el, target):
                if el is target:
                    return True
                return any(_contains(c, target) for c in _bchildren(el))
            if _contains(owner, dest):
                raise ValueError(
                    f"cannot move {uuid} under its own descendant (cycle)")
        if ptype == "ListItem" and t in ("Heading", "SetextHeading"):
            raise ValueError(
                "headings cannot nest under a bullet -- to_parent must be "
                "'root' or a heading (section)")

        # ---- sibling anchor resolution ----
        sib = None
        if sibling is not None:
            if not isinstance(sibling, str) or not sibling:
                raise ValueError("sibling must be a uuid string")
            sib = _find_owner(text, doc, sibling)
            if sib is None:
                raise KeyError(f"sibling uuid not found: {sibling}")
            if sib is owner:
                raise ValueError("sibling cannot be the moved element itself")

        # ---- no-op detection: same scope + already at the target position ----
        noop = self._move_is_noop(root, owner, ancestors, t, ptype, dest,
                                  sib, position)
        if noop:
            if save:
                pass  # nothing written; no-op mints no write
            return self._move_readback(uuid, to_parent, ptype, dest, root,
                                      owner, ancestors, t, noop=True)

        # ---- execute the move ----
        if t == "ListItem":
            self._detach_bullet(root, owner, ancestors)
            self._attach_moved_bullet(root, ptype, dest, sib, owner,
                                      position)
        else:
            blocks = self._collect_section_blocks(root, owner)
            self._detach_blocks(root, blocks)
            self._attach_moved_heading(root, ptype, dest, sib, blocks,
                                       position)

        if save:
            self._save(self._emit(doc))
        return self._move_readback(uuid, to_parent, ptype, dest, root,
                                  owner, ancestors, t, noop=False)

    def _move_is_noop(self, root, owner, ancestors, t, ptype, dest, sib,
                      position) -> bool:
        """Honest no-op: the element is already where the call would put it.
        Conservative by design -- when in doubt, move (idempotent landing).
        Complete matrix (2026-12-30 report, issue 1): root / bullet /
        SECTION destinations, first and last positions, sibling-anchored."""
        content_kids = [c for c in root.children
                        if _is_block(c) and c.get_type() != "BlankLine"]
        if sib is None:
            if t != "ListItem":
                # heading move
                if ptype == "root":
                    if not content_kids:
                        return False
                    if position == "last":
                        return content_kids[-1] is owner
                    return content_kids[0] is owner
                return False
            cur_list = self._list_containing_item(root, owner)
            if cur_list is None:
                return False
            items = [c for c in cur_list.children if _is_block(c)]
            if not items:
                return False
            if ptype == "root":
                if not content_kids:
                    return False
                if position == "last":
                    return items[-1] is owner and content_kids[-1] is cur_list
                # first: mirrors _place_bullet_root -- join the trailing list
                # at 0 WHEN the trailing block is a List; otherwise the
                # attach inserts a new list at index 0 (a different place)
                # -- conservative: not a no-op
                if content_kids[-1].get_type() == "List":
                    trailing = content_kids[-1]
                    titems = [c for c in trailing.children if _is_block(c)]
                    return (cur_list is trailing and bool(titems)
                            and titems[0] is owner)
                return False
            if ptype == "ListItem":
                if len(ancestors) < 2 or ancestors[-2] is not dest:
                    return False
                if position == "last":
                    return items[-1] is owner
                nested = next((c for c in dest.children
                               if _is_block(c) and c.get_type() == "List"), None)
                return nested is not None and cur_list is nested \
                    and items[0] is owner
            if ptype in ("Heading", "SetextHeading"):
                # section destination (report issue 1: this branch was
                # missing -- section no-ops never fired)
                owner_block = self._root_block_of(root, owner)
                if owner_block is None:
                    return False
                hidx, end = self._section_bounds(root, dest)
                try:
                    obidx = root.children.index(owner_block)
                except ValueError:
                    return False
                if not (hidx < obidx < end):
                    return False
                content_idx = [i for i in range(hidx + 1, end)
                               if _is_block(root.children[i])
                               and root.children[i].get_type() != "BlankLine"]
                if not content_idx:
                    return False
                if position == "last":
                    return (owner_block is root.children[content_idx[-1]]
                            and items[-1] is owner)
                return (owner_block is root.children[content_idx[0]]
                        and items[0] is owner)
            return False
        # sibling given: no-op iff the sibling is the node directly before
        # the owner in the same list, and the owner already sits in the
        # destination scope
        if t != "ListItem":
            return False
        cur_list = self._list_containing_item(root, owner)
        sib_list = self._list_containing_item(root, sib)
        if cur_list is None or cur_list is not sib_list:
            return False
        cidx = next(i for i, c in enumerate(cur_list.children) if c is owner)
        sidx = next(i for i, c in enumerate(cur_list.children) if c is sib)
        if sidx != cidx - 1:
            return False
        if ptype == "root":
            return cur_list in content_kids
        if ptype == "ListItem" and len(ancestors) >= 2:
            return ancestors[-2] is dest
        if ptype in ("Heading", "SetextHeading"):
            owner_block = self._root_block_of(root, owner)
            if owner_block is None:
                return False
            hidx, end = self._section_bounds(root, dest)
            try:
                return hidx < root.children.index(owner_block) < end
            except ValueError:
                return False
        return False

    def _section_bounds(self, root, heading):
        """(hidx, end) of a heading's derived section range over root's
        children: the heading index, and the exclusive end (the next
        same-or-higher-level heading)."""
        kids = root.children
        hidx = kids.index(heading)
        level = heading.level
        end = len(kids)
        for i in range(hidx + 1, len(kids)):
            c = kids[i]
            if (_is_block(c) and c.get_type() in ("Heading", "SetextHeading")
                    and c.level <= level):
                end = i
                break
        return hidx, end

    def _move_readback(self, uuid, to_parent, ptype, dest, root, owner,
                       ancestors, t, noop) -> dict:
        """The move's readback: uuid + normalized new_parent + 0-based index
        within the new container."""
        if t == "ListItem":
            lst = self._list_containing_item(root, owner)
            index = (next(i for i, c in enumerate(lst.children) if c is owner)
                     if lst is not None else None)
        else:
            try:
                index = root.children.index(owner)
            except ValueError:
                index = None
        return {"uuid": uuid,
                "new_parent": "root" if ptype == "root" else to_parent,
                "index": index,
                "noop": noop}

    def _detach_bullet(self, root, owner, ancestors):
        """Remove a ListItem from its list; cascade an emptied list out."""
        parent_list = self._list_containing_item(root, owner)
        if parent_list is None:
            raise ValueError("could not locate the moved bullet's list")
        del parent_list.children[parent_list.children.index(owner)]
        if not any(_is_block(c) and c.get_type() == "ListItem"
                   for c in parent_list.children):
            # empty list: drop it from its parent
            if len(ancestors) >= 2:
                gparent = ancestors[-2]
                gparent.children.remove(parent_list)

    def _detach_blocks(self, root, blocks):
        for b in blocks:
            root.children.remove(b)

    def _collect_section_blocks(self, root, heading):
        """The heading plus its derived section range (content blocks;
        BlankLines stay behind -- shaping re-adds them)."""
        kids = root.children
        hidx = kids.index(heading)
        level = heading.level
        end = len(kids)
        for i in range(hidx + 1, len(kids)):
            c = kids[i]
            if (_is_block(c) and c.get_type() in ("Heading", "SetextHeading")
                    and c.level <= level):
                end = i
                break
        blocks = [heading]
        blocks += [c for c in kids[hidx + 1:end]
                   if _is_block(c) and c.get_type() != "BlankLine"]
        return blocks

    def _attach_moved_bullet(self, root, ptype, dest, sib, owner,
                             position="last"):
        """Place a moved (existing) ListItem at the destination, HONORING
        position (2026-12-30 report, issue 2: first was inert). Mirrors the
        established _place_bullet_* insert semantics -- move does not invent
        its own placement."""
        if sib is not None:
            self._place_sibling(root, ptype, dest, sib, "bullet",
                                None, None, owner)
            return
        if ptype == "root":
            # mirrors _place_bullet_root: join the trailing list (insert 0 /
            # append per position), else a new list among root's children
            kids = root.children
            last = None
            for c in kids:
                if _is_block(c) and c.get_type() != "BlankLine":
                    last = c
            new_list = None
            if last is None or last.get_type() != "List":
                new_list = List(List.ParseInfo("-", False, 1))
                new_list.children = [owner]
            if position == "first":
                if new_list is not None:
                    kids.insert(0, new_list)
                else:
                    last.children.insert(0, owner)
            else:
                if new_list is not None:
                    kids.append(new_list)
                else:
                    last.children.append(owner)
        elif ptype == "ListItem":
            # mirrors _place_bullet_under_item
            kids = dest.children
            nested = next((c for c in kids
                           if _is_block(c) and c.get_type() == "List"), None)
            if nested is not None:
                if position == "first":
                    nested.children.insert(0, owner)
                else:
                    nested.children.append(owner)
            else:
                new_list = List(List.ParseInfo("-", False, 1))
                new_list.children = [owner]
                if position == "first":
                    kids.insert(0, new_list)
                else:
                    kids.append(new_list)
        else:  # section
            self._attach_bullet_in_section(root, dest, owner, position)

    def _attach_bullet_in_section(self, root, heading, owner,
                                  position="last"):
        """Append/insert a moved bullet in a section, honoring position
        (mirrors _place_in_section): last = end of the section (join the
        trailing list); first = beginning (join the leading list at 0)."""
        kids = root.children
        hidx, end = self._section_bounds(root, heading)
        content_idx = [i for i in range(hidx + 1, end)
                       if _is_block(kids[i]) and kids[i].get_type() != "BlankLine"]

        def _wrap():
            nl = List(List.ParseInfo("-", False, 1))
            nl.children = [owner]
            return nl

        if position == "last":
            if content_idx:
                last = kids[content_idx[-1]]
                if last.get_type() == "List":
                    last.children.append(owner)
                    return
                kids.insert(content_idx[-1] + 1, _wrap())
            else:
                kids.insert(hidx + 1, _wrap())
        else:
            if content_idx:
                first = kids[content_idx[0]]
                if first.get_type() == "List":
                    first.children.insert(0, owner)
                    return
                kids.insert(content_idx[0], _wrap())
            else:
                kids.insert(hidx + 1, _wrap())

    def _attach_moved_heading(self, root, ptype, dest, sib, blocks,
                              position="last"):
        """Place a moved heading (+ its range blocks, in order) at the
        destination."""
        if sib is not None:
            self._place_sibling(root, ptype, dest, sib, "heading",
                                blocks[0], None, None)
            bidx = root.children.index(blocks[0])
            for i, b in enumerate(blocks[1:]):
                root.children.insert(bidx + 1 + i, b)
            return
        if ptype == "root":
            if position == "first":
                root.children[0:0] = blocks
            else:
                root.children.extend(blocks)
        elif ptype == "Heading":
            self._attach_heading_in_section(root, dest, blocks, position)
        else:  # ListItem -- refused earlier; belt-and-braces
            raise ValueError("headings cannot nest under a bullet")

    def _attach_heading_in_section(self, root, heading, blocks,
                                   position="last"):
        """Insert a moved heading (+ range) at a section's end (last) or
        beginning (first, right after the heading)."""
        kids = root.children
        hidx = kids.index(heading)
        level = heading.level
        end = len(kids)
        for i in range(hidx + 1, len(kids)):
            c = kids[i]
            if (_is_block(c) and c.get_type() in ("Heading", "SetextHeading")
                    and c.level <= level):
                end = i
                break
        content_idx = [i for i in range(hidx + 1, end)
                       if _is_block(kids[i]) and kids[i].get_type() != "BlankLine"]
        if position == "first":
            at = hidx + 1
        else:
            at = (content_idx[-1] + 1) if content_idx else (hidx + 1)
        for i, b in enumerate(blocks):
            kids.insert(at + i, b)

    # ---- batch path (2026-12-28): ordered ops in ONE load-mutate-save ----
    def apply_ops(self, ops) -> list:
        """Apply an ordered sequence of operations in ONE load-mutate-save
        cycle: the whole batch shares a single parse, a single emission, and
        a single atomic write, under the file lock.

        ops: list of (impl_method_name, kwargs) -- the _*_impl verbs with
        preloaded/save suppressed (this method owns both). Ops apply in list
        order; address resolution is by uuid against the batch's base text,
        so an op may address an element a previous op created or edited.

        All-or-nothing: any op raising aborts the whole batch -- nothing is
        written, and the failure names the failing op index. Returns the list
        of per-op results in order.
        """
        if not ops:
            raise ValueError("apply_ops requires a non-empty ops list")
        with _file_lock(self.path):
            preloaded = self._load_mut()
            doc = preloaded[1]
            results = []
            for i, (name, kwargs) in enumerate(ops):
                impl = getattr(self, name, None)
                if impl is None or not name.startswith("_"):
                    raise ValueError(f"batch op {i}: unknown impl {name!r}")
                try:
                    results.append(impl(preloaded=preloaded, save=False, **kwargs))
                except Exception as e:
                    raise ValueError(
                        f"batch op {i} ({name}) failed: {e} -- the whole "
                        f"batch is aborted, nothing was written") from e
                if i + 1 < len(ops):
                    # Re-sync the resolution base (bug #1, 2026-12-29): emit
                    # the mutated doc to canonical text and re-parse, so the
                    # next op resolves against a coherent (text, tree) pair.
                    # Without this, the fragment-built nodes of THIS op carry
                    # fragment-local source_spans while later ops resolve by
                    # position in the BASE text -- a marker position falling
                    # inside such a span misresolves to the wrong node (bogus
                    # scope refusals, or silent misplacement when no scope
                    # check runs). The re-sync is exactly what a non-batch
                    # call sees: the live tree including prior ops' effects.
                    text_now = self._emit(doc)
                    preloaded = (text_now, self._parse(text_now))
                    doc = preloaded[1]
            self._save(self._emit(doc))
            return results

    # ---- placement helpers ----
    def _place(self, node, new, position, is_bullet):
        """Place a non-bullet node (heading/paragraph) under/after `node`."""
        kids = node.children
        if position == "first":
            kids.insert(0, new)
        else:
            kids.append(new)
        # NOTE: for root-level heading/paragraph this appends to Document.children.
        # For a non-root, non-bullet parent this is not a supported nesting case
        # (headings/paragraphs are leaves); callers should use root or a bullet.

    def _place_bullet_root(self, root, item, lst, position):
        """Append/insert a bullet at document root, joining a trailing List."""
        kids = root.children
        # find last content child (ignore trailing BlankLine)
        last = None
        for c in kids:
            if _is_block(c) and c.get_type() != "BlankLine":
                last = c
        if last is not None and last.get_type() == "List":
            target = last.children  # join existing list
        else:
            target = None
        if target is not None:
            if position == "first":
                target.insert(0, item)
            else:
                target.append(item)
        else:
            # new list; place the whole List node among root's children
            if position == "first":
                # HANDOFF 17 known edge (fixed 2026-12-31): when the
                # document's FIRST content block is already a List, there is
                # no non-adjacent slot for a new List at the front -- two
                # adjacent same-marker lists re-merge into one on re-parse
                # (a blank line only makes it loose; verified: only a
                # different-kind block between them separates). The "first"
                # intent is still honored: the item joins the existing
                # leading list AT ITS HEAD (it becomes the document's first
                # list item), which is what a front-insert means when a
                # leading list already exists.
                first_content = next(
                    (c for c in kids
                     if _is_block(c) and c.get_type() != "BlankLine"),
                    None)
                if (first_content is not None
                        and first_content.get_type() == "List"):
                    first_content.children.insert(0, item)
                    return
                kids.insert(0, lst)
            else:
                kids.append(lst)
        # post-placement merge-adjacency guard (fail closed, the same rule
        # the sibling path uses): a freshly placed standalone List adjacent
        # to another List would re-merge on re-parse.
        idx = next((i for i, c in enumerate(kids) if c is lst), None)
        if idx is not None:
            self._check_merge_adjacency(root, idx)

    def _place_bullet_under_item(self, parent_item, item, lst, position):
        """Add a sub-bullet under a parent bullet (ListItem)."""
        kids = parent_item.children
        nested = next((c for c in kids if _is_block(c) and c.get_type() == "List"), None)
        if nested is not None:
            tgt = nested.children
            if position == "first":
                tgt.insert(0, item)
            else:
                tgt.append(item)
        else:
            if position == "first":
                kids.insert(0, lst)
            else:
                kids.append(lst)

    def _place_in_section(self, root, heading, new, position,
                          is_bullet=False, lst=None, item=None):
        """Section-aware placement (ruled 2026-12-23): a heading is a container
        of a DERIVED RANGE -- the heading plus the sibling blocks up to (not
        including) the next top-level heading of same-or-higher level; the same
        range logic md_list_bullets' section filter uses.

        append (position="last"): end of the section -- a bullet joins the
        section's trailing list; anything else is inserted after the section's
        last content block. insert (position="first"): beginning of the section
        -- a bullet joins the section's leading list at position 0; anything
        else goes before the section's first content block. An empty section
        takes the new block right after the heading either way.

        The heading stays a leaf in the AST -- this is placement over the
        linear document, not a change to marko's block model.
        """
        kids = root.children
        hidx = kids.index(heading)
        level = heading.level
        # section end: next top-level heading with level <= this heading's
        end = len(kids)
        for i in range(hidx + 1, len(kids)):
            c = kids[i]
            if (_is_block(c) and c.get_type() in ("Heading", "SetextHeading")
                    and c.level <= level):
                end = i
                break
        # content blocks within the range (BlankLines skipped)
        content_idx = [i for i in range(hidx + 1, end)
                       if _is_block(kids[i]) and kids[i].get_type() != "BlankLine"]

        to_place = lst if is_bullet else new

        if position == "last":
            if content_idx:
                last_i = content_idx[-1]
                last = kids[last_i]
                if is_bullet and last.get_type() == "List":
                    last.children.append(item)  # join the section's trailing list
                    return
                kids.insert(last_i + 1, to_place)
            else:
                kids.insert(hidx + 1, to_place)  # empty section: after heading
        else:  # first
            if content_idx:
                first_i = content_idx[0]
                first = kids[first_i]
                if is_bullet and first.get_type() == "List":
                    first.children.insert(0, item)  # join leading list at 0
                    return
                kids.insert(first_i, to_place)
            else:
                kids.insert(hidx + 1, to_place)  # empty section: after heading

    # ---- sibling-anchored placement (ruled 2026-12-23, HANDOFF 17) ----

    def _root_block_of(self, root, el):
        """The top-level block (child of root) containing `el`."""
        def contains(node, target):
            if node is target:
                return True
            return any(contains(c, target) for c in _bchildren(node))
        for c in root.children:
            if contains(c, el):
                return c
        return None

    def _list_containing_item(self, root, item):
        """The List node whose children include the ListItem `item`."""
        def walk(node):
            for ch in _bchildren(node):
                if ch.get_type() == "List" and any(c is item for c in ch.children):
                    return ch
                r = walk(ch)
                if r is not None:
                    return r
            return None
        return walk(root)

    def _check_sibling_scope(self, root, ptype, parent_node, sib):
        """The sibling must resolve within the parent's scope -- ruled:
        'refuse, doing otherwise means we don't know what's going on in the
        document'. root = anywhere; heading = inside the section range
        (the heading itself allowed -> position = section start); bullet =
        a strict descendant inside the bullet's subtree."""
        if ptype == "root":
            return
        kids = root.children
        if ptype in ("Heading", "SetextHeading"):
            hidx = kids.index(parent_node)
            level = parent_node.level
            end = len(kids)
            for i in range(hidx + 1, len(kids)):
                c = kids[i]
                if (_is_block(c) and c.get_type() in ("Heading", "SetextHeading")
                        and c.level <= level):
                    end = i
                    break
            sib_block = self._root_block_of(root, sib)
            if sib_block is None or not any(c is sib_block for c in kids[hidx:end]):
                raise ValueError(
                    "sibling is outside the parent section's range -- the "
                    "parent scopes the placement (HANDOFF 17)")
            return
        if ptype == "ListItem":
            if sib is parent_node:
                raise ValueError(
                    "sibling cannot be the parent bullet itself -- pick a "
                    "bullet inside the parent's subtree")
            found = [False]

            def walk(el):
                for ch in _bchildren(el):
                    if ch is sib:
                        found[0] = True
                        return
                    walk(ch)

            walk(parent_node)
            if not found[0]:
                raise ValueError(
                    "sibling is outside the parent bullet's subtree -- the "
                    "parent scopes the placement (HANDOFF 17)")
            return

    def _check_merge_adjacency(self, root, idx):
        """A freshly placed standalone bullet List adjacent (ignoring
        BlankLine) to another List would re-merge on re-parse -- markdown
        treats adjacent same-marker lists as ONE list (a blank line only
        makes it loose). Refuse: fail closed, write nothing."""
        kids = root.children
        if kids[idx].get_type() != "List":
            return
        msg = ("standalone bullet would re-merge into the adjacent list on "
               "re-parse (markdown: adjacent same-marker lists parse as one) "
               "-- place it elsewhere, or join the list explicitly (sibling = "
               "one of its items)")
        i = idx - 1
        while i >= 0 and kids[i].get_type() == "BlankLine":
            i -= 1
        if i >= 0 and kids[i].get_type() == "List":
            raise ValueError(msg)
        j = idx + 1
        while j < len(kids) and kids[j].get_type() == "BlankLine":
            j += 1
        if j < len(kids) and kids[j].get_type() == "List":
            raise ValueError(msg)

    def _place_sibling(self, root, ptype, parent_node, sib, element,
                       new, lst, item):
        """Place `element` anchored to `sib`: JOIN the sibling's type if it
        can -- a bullet sibling with a bullet element joins that list,
        directly after the sibling. A NON-BULLET element with a ListItem
        sibling in a TOP-LEVEL list SPLITS that list at the sibling (ruled
        2026-12-29, HANDOFF 17 amendment): the block lands directly after
        the sibling item, and the items following it move to a new list
        below. Fallbacks: the sibling's list is nested (inside a bullet --
        item-level is impossible, headings/paragraphs cannot nest under a
        bullet) or the sibling is the last item -- the block starts after
        the sibling's top-level block as before. Scope is checked first; a
        standalone bullet that would re-merge into an adjacent list is
        refused."""
        self._check_sibling_scope(root, ptype, parent_node, sib)
        kids = root.children
        if sib.get_type() == "ListItem" and element == "bullet":
            parent_list = self._list_containing_item(root, sib)
            if parent_list is None:
                raise ValueError("could not locate the sibling's list")
            idx = next(i for i, c in enumerate(parent_list.children) if c is sib)
            parent_list.children.insert(idx + 1, item)
            return
        if element != "bullet" and sib.get_type() == "ListItem":
            # item-level placement via list-split (HANDOFF 17 amendment)
            parent_list = self._list_containing_item(root, sib)
            if parent_list is not None and any(c is parent_list for c in kids):
                idx = next(i for i, c in enumerate(parent_list.children) if c is sib)
                tail = parent_list.children[idx + 1:]
                if tail:
                    bidx = next(i for i, c in enumerate(kids) if c is parent_list)
                    new_list = List(List.ParseInfo(
                        parent_list.bullet, parent_list.ordered, parent_list.start))
                    new_list.tight = parent_list.tight
                    new_list.children = list(tail)
                    del parent_list.children[idx + 1:]
                    kids.insert(bidx + 1, new)
                    kids.insert(bidx + 2, new_list)
                    return
                # last item: no split needed -- fall through to block-level
                # (after the list), identical outcome
        sib_block = self._root_block_of(root, sib)
        if sib_block is None or not any(c is sib_block for c in kids):
            raise ValueError("could not locate the sibling's top-level block")
        bidx = next(i for i, c in enumerate(kids) if c is sib_block)
        to_place = lst if element == "bullet" else new
        kids.insert(bidx + 1, to_place)
        if element == "bullet":
            self._check_merge_adjacency(root, bidx + 1)


def _find_with_ancestors(text: str, doc, uuid: str):
    """Return (element_node, ancestors) for the element whose OWN content begins
    with the ^[uuid] marker. `ancestors` is the list of ancestor nodes, root
    first, so ancestors[-1] is the direct parent. Excludes nested children (a
    parent bullet does not 'own' a marker that lives in its nested sub-bullet)."""
    _require_uuid_shape(uuid)
    mark = f"^[{uuid}]"
    n = text.count(mark)
    if n > 1:
        raise ValueError(
            f"uuid appears {n} times in the document -- ambiguous address: {uuid}")
    pos = text.find(mark)
    if pos < 0:
        return (None, None)
    found = [None]

    def own_span(el):
        t = el.get_type()
        if t in ("Heading", "SetextHeading"):
            return el.source_span
        if t == "ListItem":
            for ch in _bchildren(el):
                if ch.get_type() == "Paragraph":
                    return ch.source_span
            return None
        if t == "Paragraph":
            return el.source_span
        return None

    def walk(el, ancestors):
        if found[0] is not None:
            return
        if not _is_block(el):
            return
        sp = own_span(el)
        if sp and sp[0] <= pos < sp[1]:
            found[0] = (el, ancestors)
            return
        for ch in _bchildren(el):
            walk(ch, ancestors + [el])
            if found[0] is not None:
                return

    walk(doc, [])
    return found[0] if found[0] else (None, None)


def _find_owner(text: str, doc, uuid: str):
    return _find_with_ancestors(text, doc, uuid)[0]