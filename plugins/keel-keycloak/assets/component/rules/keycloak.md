---
paths: ["{{component}}/**"]
---

<!-- keel:begin keycloak-rules -->
# Keycloak rules digest

- The realm is `{{component}}/realm/{{app_name}}-realm.json`, project-owned and the only copy; Keycloak imports it on every start and keeps nothing. A console change is lost on restart unless exported back with `bash lib/export-realm.sh <container>`.
- One realm per product, named `{{app_name}}`; never `master` for app users. The admin console and its login are local only.
- Test users live only in `realm/{{app_name}}-users-0.json`, with passwords marked local-only; never in the realm file, whose only users are clients' service accounts (`serviceAccountClientId`, no password or email).
- No literal client secrets: a `secret` is a `${NAME}` placeholder, with its local value in `.env.example` and a `${NAME:?}` line in `docker-compose.yml`.
- Apps on the user's device use Authorization Code with PKCE (`S256`); no implicit or password grant on any client; exact redirect URIs and web origins, never `*`. Every client with a flow has `fullScopeAllowed: false`.
- Access tokens about 5 minutes (at most 900 s); refresh tokens single-use (`revokeRefreshToken`); session idle and maximum set; RS256.
- Lock accounts on brute-force attempts (`bruteForceProtected`); password policy by length; email verification; OTP and WebAuthn available.
- `lib/realm-check.py` and `lib/export-realm.sh` are Keel's and `keel upgrade` replaces them; run `python3 lib/realm-check.py realm {{app_name}}` after editing `realm/`.

Load before editing (Skill tool, `keel-keycloak:<skill>`):

- Realm, users: `keel-keycloak:realm`
- Clients, tokens: `keel-keycloak:tokens-and-clients`

Full rules: the keel-keycloak skills (listed in {{component}}/CLAUDE.md).
<!-- keel:end keycloak-rules -->
