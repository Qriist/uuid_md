r"""md_edit_file.py / md_append_file.py -- content-from-file wrappers over the
uuid_md shims' bridge_call infrastructure.

WHY THESE EXIST: the generated shims pass `content` as a raw shell argument
(sys.argv[1]). That is the exact quoting failure class the mcp-bridge
conventions exist to prevent -- a long bullet with quotes, special chars, or
newlines mangles in transit. These wrappers take the content from a FILE
instead, so the shell command carries only file paths (the conventions'
core rule: arguments travel as files on disk, never through shell quoting).

USAGE (edit):
    python shims\md_edit_file.py <path> <uuid> <content-file>
    python shims\md_append_file.py <path> <parent> <element> <content-file> [--level N] [--sibling UUID]

The content file is read as UTF-8 and passed verbatim (single-line contract
applies -- the tool rejects multi-line content). Everything else (registry
lookup, allowlist, schema validation, server spawn, wirelog evidence) happens
inside bridge_call / mcp-bridge, exactly as for the generated shims.

These are the EXCLUSIVE interaction surface for pointered (marker-bearing)
markdown files per the user ruling: all such edits go through these wrappers
(or the generated shims for short content), never raw file writes. The only
exception is active build work, where testing must not disrupt a working build.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bridge_call import call


def _read_content(path_str):
    p = Path(path_str)
    if not p.exists():
        print(f"error: content file not found: {path_str}", file=sys.stderr)
        sys.exit(1)
    return p.read_text(encoding="utf-8")


def _fail(is_error, result):
    if is_error:
        print(result, file=sys.stderr)
        sys.exit(1)
    print(result)


def main_edit():
    if len(sys.argv) < 4:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(1)
    path, uuid, content_file = sys.argv[1], sys.argv[2], sys.argv[3]
    content = _read_content(content_file)
    is_error, result = call("md_edit", {
        "path": path, "uuid": uuid, "content": content,
    })
    _fail(is_error, result)


def main_append():
    if len(sys.argv) < 5:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(1)
    path, parent, element, content_file = sys.argv[1:5]
    content = _read_content(content_file)
    args = {"path": path, "parent": parent, "element": element,
            "content": content}
    argv = sys.argv[5:]
    if "--level" in argv:
        args["level"] = int(argv[argv.index("--level") + 1])
    if "--sibling" in argv:
        args["sibling"] = str(argv[argv.index("--sibling") + 1])
    is_error, result = call("md_append", args)
    _fail(is_error, result)


if __name__ == "__main__":
    # dispatch on the script name so one file serves both verbs
    name = Path(__file__).stem
    if name == "md_append_file":
        main_append()
    else:
        main_edit()