---
name: wire-server
description: Use when an iOS app in a Keel project is recorded as calling a Spring Boot server and its Debug-Local configuration must point at that server.
---

# Wire the app to a Spring Boot server

`<app>` is the iOS app folder and `<server>` the Spring Boot folder it calls. `keel wiring record <app> --to
<server>` has already run (from `/keel-core:add-component`); this skill does not record. It is an ordinary reviewed
change on the current branch. A worked example (`app` calling `api` on port 8081, project `orders`) is in Keel's
`tests/fixtures/wire-server/`.

## 1. Read the facts

From `.keel/project.json`, never guess them:

| Fact | Where | Example |
|------|-------|---------|
| `<server>` | `calls.<app>` | `api` |
| `<port>` | `ports.<server>.http` | `8081` |

Stop with a clear message when either is missing:

- No `calls.<app>`: "`<app>` is not recorded as calling a server; run
  `keel wiring record <app> --to <server>` first."
- No `ports.<server>.http`: "`<server>` has no recorded HTTP port; it is not a Spring Boot server."

Do not fall back to `8080`, the unwired default.

## 2. Debug-Local

In `<app>/Config/Debug-Local.xcconfig` replace the `API_BASE_URL` line, keeping every other line:

```
API_BASE_URL = http:/$()/localhost:<port>
```

An xcconfig line ends at a double slash, so the URL is written `http:/$()/localhost:<port>` (`$()` is empty).
Staging and Release stay as they are: they point at deployed hosts, not at a local port. The config holds no
secret. Only Debug-Local allows plain HTTP, and only to localhost (the ATS exception in `Info.plist`).

## 3. Note it in the app's CLAUDE.md

In the `## Project notes` section of `<app>/CLAUDE.md` (project-owned, outside the `keel:` markers) add:

```
- Calls the Spring Boot server in `../<server>`: Debug-Local `API_BASE_URL` is `http://localhost:<port>` (the
  server's recorded port; `../dev.sh up` starts it). The API contracts live in `../docs/contracts/`; fixtures there
  are read in place by the app's tests, never copied.
```

The contracts and their fixtures stay in the project's `docs/contracts/`: the app's tests read them in place, so
the server and the app cannot drift apart on a copy.

## 4. Gate

Run `(cd <app> && ./scripts/coverage.sh)` in the background and read the result: its last line is the gate's
verdict. The change touches only configuration, so a failure means something else is wrong: do not edit the
thresholds. Then `keel-specs check` from the project root.

## 5. Commit

Commit and checkpoint as the caller says (from `/keel-core:add-component`: `feat: wire <app> to <server>`).

## Red flags

| Thought | Reality |
|---------|---------|
| "The server is on 8080, leave the default" | The port is recorded per server: read `ports.<server>.http` |
| "Write the URL as `http://localhost:...`" | xcconfig treats `//` as a comment: `http:/$()/localhost:<port>` |
| "Copy the contract fixtures into the app" | They are read in place from `../docs/contracts/` |
| "Point Staging at localhost too" | Only Debug-Local is local |
| "Record the wiring here" | `/keel-core:add-component` already did |
