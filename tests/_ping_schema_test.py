"""md_ping schema hardening test (user ruling 2026-12-30): the ping verb's
schema must carry additionalProperties: false -- the verb takes no
parameters, and the auto-generated empty-object schema should not leave
extra keys unconstrained."""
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


# registered tool's parameters field
t = srv.server._tool_manager._tools.get("md_ping")
check("md_ping registered", t is not None)
check("parameters carry additionalProperties: false",
      t is not None and t.parameters.get("additionalProperties") is False,
      str(t.parameters if t else None))
check("schema still the empty-object shape",
      t is not None and t.parameters.get("type") == "object"
      and t.parameters.get("properties") == {},
      str(t.parameters if t else None))

# and it reaches the wire: list_tools serializes info.parameters verbatim
tools = asyncio.run(srv.server.list_tools())
ping = next((x for x in tools if x.name == "md_ping"), None)
check("list_tools exposes md_ping", ping is not None)
check("wire schema carries additionalProperties: false",
      ping is not None and ping.input_schema.get("additionalProperties") is False,
      str(ping.input_schema if ping else None))

# md_append hardened by the 2026-12-30 follow-up ruling
app = next((x for x in tools if x.name == "md_append"), None)
check("list_tools exposes md_append", app is not None)
check("md_append wire schema carries additionalProperties: false",
      app is not None and app.input_schema.get("additionalProperties") is False,
      str(app.input_schema if app else None))

# other tools untouched (rulings named the ping and append verbs only)
hardened = {"md_ping", "md_append"}
others = {x.name: x.input_schema.get("additionalProperties")
          for x in tools if x.name not in hardened}
check("other tools not hardened by these rulings",
      all(v is None for v in others.values()), str(others))

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all ping-schema checks passed")