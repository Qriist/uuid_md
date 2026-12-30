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

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all schema-hardening checks passed")