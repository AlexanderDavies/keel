# Contracts

Single source of truth for client ↔ server shapes: REST requests/responses, real-time frames, and Kafka
records. **The server is the authority.** App fakes and decode tests use the fixtures in `fixtures/`, so the
mocked client can't drift from the real server (the app doesn't run Testcontainers).

## Rules

- Every cross-boundary shape has a contract file here, **written during brainstorming alongside the change's
  deltas and approved with its design**. Plans pin the approved version and add fixtures and code.
- Bump `Version` on every change and add a Changelog row.
- A contract change updates the file, its fixtures, the server, and the app **in the same PR**.
- Within an API version, changes are **additive only** (root `CLAUDE.md` §8). Breaking changes need a new
  version and a supersession note.
- Cleartext fields carry only what routing/delivery needs; justify each one (root §7.3).
- Fixtures are real, valid examples — one success and one per meaningful error.

## Naming

`<feature>-<shape>.md` (e.g. `feature1-place-order.md`), fixtures in `fixtures/<feature>-<shape>-<case>.json`.
When a contract replaces another, the new file says "supersedes …" and the old one says "superseded by …".

New contracts start from keel-core's contract template (used by `/keel-core:change-spec`).

## Index

| Contract | Shape | Feature | Status |
|----------|-------|-------|--------|
| <!-- TEMPLATE --> | | | |
