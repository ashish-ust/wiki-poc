"""Load sample spaces and pages into the local runtime: ``make seed``.

Creates the ENG and OPS spaces (skipped if they exist) with pages that use every Markdown
extension: panels, expand, status, toc, task lists, tables, code, Mermaid, a draw.io diagram
and wiki links. Needs an existing local user (``make user``); the first admin is used unless
``--user`` names someone else.
"""

from __future__ import annotations

import argparse

import _aws

from app.core.models import Principal

DIAGRAM = """<mxfile><diagram name="Request flow"><mxGraphModel><root>
<mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="b" value="Browser" style="rounded=1;" vertex="1" parent="1"><mxGeometry x="20" y="40" width="120" height="50" as="geometry"/></mxCell>
<mxCell id="a" value="FastAPI" style="rounded=1;" vertex="1" parent="1"><mxGeometry x="220" y="40" width="120" height="50" as="geometry"/></mxCell>
<mxCell id="q" value="Index queue" style="shape=cylinder3;" vertex="1" parent="1"><mxGeometry x="420" y="40" width="120" height="60" as="geometry"/></mxCell>
<mxCell id="e1" value="REST + MCP" edge="1" source="b" target="a" parent="1"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="e2" value="index jobs" edge="1" source="a" target="q" parent="1"><mxGeometry relative="1" as="geometry"/></mxCell>
</root></mxGraphModel></diagram></mxfile>"""

ARCHITECTURE = """# Architecture

::toc

## Overview

The wiki keeps Markdown as the source of truth. See [[Deploy runbook]] for operations.

::drawio[request-flow.drawio]{height=320}

## Index pipeline

```mermaid
sequenceDiagram
  participant API
  participant Queue
  participant Indexer
  API->>Queue: IndexJob(page, version)
  Queue->>Indexer: batch of 5
  Indexer->>Indexer: chunk, embed, upsert
```

:::note
Embeddings are rebuilt from Markdown at any time with `make reembed`.
:::
"""

RUNBOOK = """# Deploy runbook

Status: ::status[STABLE]{color=green}

:::warning
Never deploy to prod from a dirty working tree.
:::

## Steps

- [x] `make preflight ENV=dev`
- [ ] `make deploy ENV=dev`
- [ ] `make smoke ENV=dev`

| Step | Owner | Time |
|---|---|---|
| Data stack | you | 3 min |
| App stack | you | 6 min |

:::expand{title="Rollback"}
Redeploy the previous git tag with `make deploy ENV=dev`, or restore a page version from its
history.
:::
"""

ONBOARDING = """# Onboarding

:::tip
Ask the wiki anything with **Ask AI**; answers cite the pages they come from.
:::

1. Read [[Architecture]].
2. Create a personal access token for Claude Code (`make token`).
3. Configure MCP as shown in docs/MCP.md.
"""

INCIDENTS = """# Incident checklist

:::info
Page the on-call engineer first, then open an incident page here.
:::

## Triage

```bash
make logs ENV=prod FN=api
```

- Check the DLQ depth alarm.
- Check Bedrock throttles.
"""


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="seed.py")
    parser.add_argument("--user", default="", help="owner of the sample spaces (email)")
    args = parser.parse_args(argv)
    runtime = _aws.runtime_for("local")
    services, store = runtime.services, runtime.services.deps.store
    users = store.list_users()
    user = next((u for u in users if u.email == args.user.lower()), None) if args.user else None
    user = user or next((u for u in users if u.is_admin), None) or (users[0] if users else None)
    if user is None:
        _aws.fail('create a user first: make user EMAIL=you@example.com NAME="You" ADMIN=1')
    me = Principal(user_id=user.id, is_admin=user.is_admin, display_name=user.name)
    plan = {
        "ENG": ("Engineering", [("Architecture", ARCHITECTURE), ("Deploy runbook", RUNBOOK)]),
        "OPS": ("Operations", [("Onboarding", ONBOARDING), ("Incident checklist", INCIDENTS)]),
    }
    for key, (name, pages) in plan.items():
        if store.get_space_by_key(key):
            print(f"space {key} exists: skipped")
            continue
        services.spaces.create(me, key, name, f"Sample {name.lower()} space")
        for title, markdown in pages:
            result = services.pages.create(me, key, title, markdown, labels=["sample"])
            if title == "Architecture" and result.page:
                services.attachments.put_diagram(me, result.page.id, "request-flow.drawio", DIAGRAM)
        print(f"created space {key} with {len(pages)} pages")
    print("seeded; open http://localhost:5173")


if __name__ == "__main__":
    main()
