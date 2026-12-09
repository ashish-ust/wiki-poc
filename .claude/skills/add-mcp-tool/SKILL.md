---
name: add-mcp-tool
description: Use when the user asks to add a new MCP tool or agent capability (/add-mcp-tool <name>). Scaffolds it end to end - service method, REST route, MCP tool, scope check, tests and docs/MCP.md - so REST, MCP and the UI share one implementation.
---

# Add an MCP tool

Agents use the same services as the UI (principle 6). A tool is never logic of its own.

## Steps

1. **Agree the contract** with the user: name (snake_case verb_noun), arguments with defaults, return shape, scope (`read` or `write`), and whether review mode applies (writes in spaces with `agent_edits_require_review` must become drafts).
2. **Service** in `app/core/<area>.py`:
   - A method taking `principal: Principal` first; check access with the `ServiceBase` helpers / `Acl.require(...)` and `Acl.require_scope(...)`. Authorization lives here, not in the route or tool.
   - Return a view model from `app/core/views.py` (add one if needed).
   - Raise domain errors from `app/core/errors.py`, never HTTP errors.
   - If the service is new, wire it in `app/core/services.py`.
3. **REST route** in the right file in `app/api/routers/` (`pages.py`, `spaces.py`, `files.py`, `ai.py`). Request bodies go in `app/api/schemas.py`. The function name becomes the OpenAPI operationId, so name it well. Keep it thin: parse, call the service, return.
4. **MCP tool** in `app/mcp/server.py` inside `build_mcp`:
   ```python
   @mcp.tool(annotations=READ)  # or WRITE
   async def my_tool(ctx: Context, arg: str, limit: int = 10) -> dict[str, Any]:
       """One-line description the agent sees. Mention limits and conflict behaviour."""
       pr = p(ctx)  # or p(ctx, Scope.WRITE)
       result = await _call(lambda: services().area.method(pr, arg, limit=limit))
       return result.model_dump(mode="json")
   ```
5. **Tests:**
   - Service behaviour and permissions in `tests/unit/test_services.py` (owner, non-member gets NotFound, read-only token cannot write, review mode).
   - Route + tool in `tests/integration/test_api.py`: REST happy path, MCP `tools/list` contains the tool, `tools/call` works and a read-only token is denied for write tools.
6. **Client:** `make gen-api` so `web/src/api/schema.d.ts` picks up the route.
7. **Docs:** add the tool to the table and details in docs/MCP.md and the route to docs/API.md.
8. `make lint` and `make test`.

## Report

Files changed, the new tool's signature and scope, tests added and their results.
