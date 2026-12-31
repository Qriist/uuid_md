"""Schema-hardening test (user ruling 2026-12-30, broadened to all verbs):
EVERY registered verb's auto-generated schema must carry
additionalProperties: false, so an off-contract parameter is refused at the
schema level. (Supersedes _ping_schema_test.py, which covered only md_ping
and md_append.)"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import uuid_md.mcp_server as srv

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


registered = srv.server._tool_manager._tools
check("tool surface non-empty", len(registered) > 0, str(sorted(registered)))

# every registered tool's parameters field carries the constraint
for name, tool in registered.items():
    check(f"{name}: parameters carry additionalProperties: false",
          isinstance(tool.parameters, dict)
          and tool.parameters.get("additionalProperties") is False,
          str(tool.parameters))

# and it reaches the wire for every tool
tools = asyncio.run(srv.server.list_tools())
check("list_tools exposes exactly the registered tools",
      {t.name for t in tools} == set(registered),
      f"wire={sorted(t.name for t in tools)} reg={sorted(registered)}")
for t in tools:
    check(f"{t.name}: wire schema carries additionalProperties: false",
          t.input_schema.get("additionalProperties") is False,
          str(t.input_schema))

# sanity: the zero-param verbs keep the empty-object shape (constraint added,
# nothing else disturbed)
for z in ("md_ping", "uuid"):
    tt = registered.get(z)
    check(f"{z}: still empty-object shape",
          tt is not None and tt.parameters.get("type") == "object"
          and tt.parameters.get("properties") == {},
          str(tt.parameters if tt else None))

# md_append_tree's nodes array declares its item schema (HANDOFF 13 caveat,
# closed 2026-12-31): the shape that bit the Goose harness (object-valued
# fields inside array items dropped unless declared). Each node's fields are
# stated; an off-contract field inside a node is refused at the schema level.
tt = registered.get("md_append_tree")
items = (tt.parameters.get("properties", {}).get("nodes", {})
         .get("items", {})) if tt else {}
check("md_append_tree: nodes.items is a declared object schema",
      items.get("type") == "object", str(items))
check("md_append_tree: node schema requires ref/element/content",
      items.get("required") == ["ref", "element", "content"],
      str(items.get("required")))
check("md_append_tree: node schema refuses off-contract fields",
      items.get("additionalProperties") is False,
      str(items.get("additionalProperties")))
check("md_append_tree: node schema declares all seven fields",
      sorted(items.get("properties", {})) ==
      ["content", "element", "level", "parent", "ref", "sibling", "uuid"],
      str(sorted(items.get("properties", {}))))
check("md_append_tree: element is an enum of the three types",
      items.get("properties", {}).get("element", {}).get("enum") ==
      ["heading", "bullet", "paragraph"],
      str(items.get("properties", {}).get("element")))
# and it reaches the wire
wire_tree = next(t for t in tools if t.name == "md_append_tree")
wire_items = (wire_tree.input_schema.get("properties", {}).get("nodes", {})
              .get("items", {}))
check("md_append_tree: wire schema carries the declared node schema",
      wire_items.get("type") == "object"
      and wire_items.get("required") == ["ref", "element", "content"],
      str(wire_items))

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all schema-hardening checks passed")