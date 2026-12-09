# Runbook

Intro with **bold**, *italic*, ~~gone~~, `code`, a [link](https://example.com) and [[Other Page]].

## Deploy

:::info
Run `make deploy ENV=dev`.

- check the change set
- confirm
:::

:::expand{title="Rollback steps"}
1. find the last good tag
2. redeploy it
:::

```python
print("hi")
```

```mermaid
graph TD
  A --> B
```

::drawio[architecture.drawio]{page=2 height=520}

::toc

Status: ::status[DONE]{color=green}

- [x] write docs
- [ ] ship

| Env | URL             |
| --- | --------------- |
| dev | dev.example.com |

> Quote

---
