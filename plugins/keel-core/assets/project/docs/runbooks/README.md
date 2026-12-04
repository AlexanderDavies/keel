# Runbooks

One file per alert: `docs/runbooks/<alert-name>.md`. Every alert links to its runbook (server guide §15.6).

## Template

```markdown
# <Alert name>

- **Severity:** page | ticket
- **Signal:** <metric / query and threshold>
- **User impact:** <what users experience>

## Confirm
<Dashboard, query, or trace search that shows it's real.>

## Mitigate
<Ordered steps: e.g. check dependency status, open/close breaker, scale, roll back.>

## Follow up
<What to record, who to tell, which spec/plan gets the fix.>
```
