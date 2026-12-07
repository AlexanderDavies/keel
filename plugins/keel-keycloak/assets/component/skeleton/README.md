# {{component}}

Local Keycloak for {{AppName}}, scaffolded by Keel (`keel-keycloak`): one realm, `{{app_name}}`, kept as code in
`realm/`, with local test users. Development only. See `CLAUDE.md` for the rules and the skills that carry them.

| Task | Command |
|------|---------|
| Start with the rest of the app | `../dev.sh up` (from the repo root) |
| Check the realm files | `python3 lib/realm-check.py realm {{app_name}}` |
| Stop (keeps nothing) | `../dev.sh down` |

`../dev.sh up` copies `.env.example` to `.env` when `.env` is missing, then returns once Keycloak has imported the
realm and is ready, and `setup` has created the local-only `dev-cli` client. It fails, printing why, when a value
`docker-compose.yml` needs is missing from `.env` or Keycloak cannot start.

## Where things are

| What | Where |
|------|-------|
| Realm `{{app_name}}` (issuer) | `http://localhost:{{port_keycloak}}/realms/{{app_name}}` |
| Discovery document | <http://localhost:{{port_keycloak}}/realms/{{app_name}}/.well-known/openid-configuration> |
| Admin console (login in `.env`) | <http://localhost:{{port_keycloak}}/admin/> |
| Health and metrics | `http://localhost:{{port_keycloak_management}}/health/ready`, `/metrics` |
| Inside the compose project | `http://keycloak:8080` (tokens still name the issuer above) |

Every port is bound to 127.0.0.1 only.

## Getting a token

`dev-cli` is a local-only client that `setup` creates on every `../dev.sh up`; it is never in the realm file. Its
tokens carry every server's audience (each client scope named after a client in the realm), so the token works on
every server wired to this realm. As the test user from `realm/{{app_name}}-users-0.json`:

```
curl -s http://localhost:{{port_keycloak}}/realms/{{app_name}}/protocol/openid-connect/token \
  -d grant_type=password -d client_id=dev-cli -d username=dev-user -d password=dev-local-only
```

Send the `access_token` from the answer as `Authorization: Bearer <token>`. It lasts about 5 minutes.

## Changing the realm

Nothing survives a restart: Keycloak imports `realm/` on every start and keeps its data in memory. Users registered
and changes made in the admin console are gone after `../dev.sh down`.

- **Edit the file** (`realm/{{app_name}}-realm.json`, or test users in `realm/{{app_name}}-users-0.json`), run
  `python3 lib/realm-check.py realm {{app_name}}`, then `../dev.sh down` and `../dev.sh up` to load it (about 10 s).
- **Or change it in the admin console**, then write it back before stopping:

  ```
  bash lib/export-realm.sh $(docker compose ps -q keycloak)
  ```

  The export drops users (except clients' service-account users, which carry their role grants), Keycloak's
  built-in clients and `dev-cli`, turns client secrets back into `${NAME}`
  placeholders, and runs the realm check. Review the diff before committing it.

A client secret in the realm is a `${NAME}` placeholder. Its local value goes in `.env.example` (and `.env`), and
`docker-compose.yml` passes it as `NAME: ${NAME:?set it in .env (see .env.example)}`, so a missing value fails `up`
instead of becoming the literal text.

After a restart, run `../dev.sh up`, not `docker compose restart`: a restart reloads the realm but does not rerun
`setup`, so `dev-cli` is gone.

## Local only

This stack is HTTP on localhost with Keycloak's dev server, data in memory and a local-only admin login: for
development only. Production needs HTTPS, an explicit hostname, its own database, more than one node, an admin console
that is not reachable from the internet, and its own secret store for the values in `.env.example`. The realm file is
what every environment imports; after each Keycloak upgrade, export the realm again and commit the result, so the file
matches what the new version writes.
