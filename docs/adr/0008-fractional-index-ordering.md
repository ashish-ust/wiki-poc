# 0008. Fractional index keys for page order

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Pages are ordered among their siblings and can be dragged anywhere. Integer positions require renumbering siblings on every move, which means many writes (and many DynamoDB items) per drag and conflicts between concurrent moves.

## Decision

Each page stores a `position` string. Moving a page computes a key strictly between its new neighbours (`app/core/ordering.py`: base-62 digits, keys never end in `"0"` so there is always room between two keys). Siblings are listed sorted by `position`.

## Consequences

- A move writes one item.
- Keys grow slowly in length with repeated inserts at the same spot; this is harmless at wiki scale.
- Two concurrent moves into the same gap can produce the same key; the order of such siblings is then unspecified until one of them is moved again.
