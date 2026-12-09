"""Re-embed and re-index every page, e.g. after changing the embedder or its dimensions.

    python scripts/reembed.py --env local [--yes]

It exports every space to ``backups/`` first and asks before changing anything.

- local: clears the search index and rebuilds it inline (fastembed by default).
- dev/prod: enqueues a forced index job per page; the indexer Lambda re-embeds with Bedrock.
  If the dimensions change, the S3 Vectors index must be replaced first (data stack
  parameter ``EmbedDims``; see docs/RUNBOOK.md, "Changing the embedding model").
"""

from __future__ import annotations

import argparse
from pathlib import Path

import _aws
from export import export_all

from app.core.models import IndexJob


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="reembed.py")
    parser.add_argument("--env", choices=_aws.ENVS, default="local")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    runtime = _aws.runtime_for(args.env)
    store = runtime.services.deps.store
    pages = [p for s in store.list_spaces() for p in store.list_pages(s.id)]
    print(f"backing up {len(store.list_spaces())} spaces before re-embedding ...")
    export_all(runtime, Path("backups"), args.env)
    embedder = runtime.services.deps.embedder
    _aws.confirm(
        f"About to re-embed {len(pages)} pages on {args.env} with "
        f"{type(embedder).__name__} ({embedder.dims} dims).",
        env=args.env,
        yes=args.yes,
    )
    if args.env == "local":
        index = runtime.services.deps.index
        for n, page in enumerate(pages, 1):
            index.delete(page.id)
            runtime.services.indexing.handle(
                IndexJob(page_id=page.id, version=page.version, force=True)
            )
            print(f"  [{n}/{len(pages)}] {page.title}")
        print("done")
        return
    count = runtime.services.indexing.reindex_all(_aws.SYSTEM)
    print(f"enqueued {count} index jobs; watch progress with: make logs ENV={args.env} FN=indexer")


if __name__ == "__main__":
    main()
