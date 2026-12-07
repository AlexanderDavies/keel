#!/usr/bin/env python3
# keel:begin keycloak-realm-check
# Keel-owned: `keel upgrade` replaces this file. Python standard library only.
#
#   python3 lib/realm-check.py <realm dir> <app_name>
#       Check every *-realm.json and *-users-*.json in <realm dir>. One line per problem,
#       "<file>: <client, user or realm>: <rule>"; exit 1 if any, else "realm ok: <n> clients" and exit 0.
#   python3 lib/realm-check.py --normalise <realm file>
#       Print the realm file as the project keeps it: without Keycloak's built-in clients, dev-cli, users and
#       anything that refers to them, and with each client secret turned into ${<CLIENT_ID_UPPER_SNAKE>_SECRET}.
#       export-realm.sh uses it.

import glob
import json
import os
import re
import sys

BUILT_IN_CLIENTS = ("account", "account-console", "admin-cli", "broker", "realm-management",
                    "security-admin-console")
DEV_CLIENT = "dev-cli"
REQUIRED_SCOPES = ("basic", "roles")
MAX_ACCESS_TOKEN_SECONDS = 900
PLACEHOLDER = re.compile(r"^\$\{[A-Za-z_][A-Za-z0-9_]*\}$")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def has_flow(client):
    if client.get("bearerOnly"):
        return False
    return bool(client.get("implicitFlowEnabled") or client.get("directAccessGrantsEnabled")
                or client.get("serviceAccountsEnabled") or client.get("standardFlowEnabled", True))


def client_problems(client):
    """Rules for one client, as (rule) strings."""
    found = []
    name = client.get("clientId", "(no clientId)")
    if name in BUILT_IN_CLIENTS:
        found.append("built-in client: remove it, Keycloak creates it")
    if name == DEV_CLIENT:
        found.append("dev-cli: remove it, setup creates it")
    if any("*" in u for u in client.get("redirectUris") or []):
        found.append("redirect URI contains *")
    if any("*" in o for o in client.get("webOrigins") or []):
        found.append("web origin contains *")
    if client.get("implicitFlowEnabled"):
        found.append("implicitFlowEnabled")
    if client.get("directAccessGrantsEnabled"):
        found.append("directAccessGrantsEnabled")
    if (client.get("publicClient") and client.get("standardFlowEnabled", True) and not client.get("bearerOnly")
            and (client.get("attributes") or {}).get("pkce.code.challenge.method") != "S256"):
        found.append("public client without PKCE S256")
    if "secret" in client and not PLACEHOLDER.match(str(client["secret"])):
        found.append("secret is not a ${...} placeholder")
    if has_flow(client) and client.get("fullScopeAllowed", True) is not False:
        found.append("fullScopeAllowed is not false")
    return found


def check_realm_file(path, app):
    realm = load(path)
    who = realm.get("realm", "(unnamed)")
    found = []  # (subject, rule)
    if who == "master":
        found.append((who, "realm is master"))
    elif who != app:
        found.append((who, "realm name is not %s" % app))
    if realm.get("sslRequired") == "none":
        found.append((who, "sslRequired is none"))
    if realm.get("bruteForceProtected") is not True:
        found.append((who, "bruteForceProtected is not true"))
    if realm.get("revokeRefreshToken") is not True:
        found.append((who, "revokeRefreshToken is not true"))
    if realm.get("accessTokenLifespan", 300) > MAX_ACCESS_TOKEN_SECONDS:
        found.append((who, "accessTokenLifespan above %d" % MAX_ACCESS_TOKEN_SECONDS))
    if "users" in realm:
        found.append((who, "users in the realm file"))
    if "clientScopes" in realm:
        have = [s.get("name") for s in realm["clientScopes"]]
        for needed in REQUIRED_SCOPES:
            if needed not in have:
                found.append((who, "clientScopes lacks %s" % needed))
    clients = realm.get("clients") or []
    for client in clients:
        for rule in client_problems(client):
            found.append((client.get("clientId", "(no clientId)"), rule))
    return found, len(clients)


def check_users_file(path):
    found = []
    for user in load(path).get("users") or []:
        for cred in user.get("credentials") or []:
            if "value" in cred and "local-only" not in str(cred["value"]):
                found.append((user.get("username", "(no username)"), "password is not marked local-only"))
    return found


def check(realm_dir, app):
    lines, clients = [], 0
    realm_files = sorted(glob.glob(os.path.join(realm_dir, "*-realm.json")))
    if not realm_files:
        print("%s: no *-realm.json found" % realm_dir)
        return 1
    for path in realm_files:
        found, n = check_realm_file(path, app)
        clients += n
        lines += ["%s: %s: %s" % (os.path.basename(path), who, rule) for who, rule in found]
    for path in sorted(glob.glob(os.path.join(realm_dir, "*-users-*.json"))):
        lines += ["%s: %s: %s" % (os.path.basename(path), who, rule) for who, rule in check_users_file(path)]
    if lines:
        print("\n".join(lines))
        return 1
    print("realm ok: %d clients" % clients)
    return 0


def secret_placeholder(client_id):
    return "${%s_SECRET}" % re.sub(r"[^A-Za-z0-9]+", "_", client_id).strip("_").upper()


def normalise(realm):
    dropped = set(BUILT_IN_CLIENTS) | {DEV_CLIENT}
    realm = dict(realm)
    for key in ("users", "federatedUsers"):
        realm.pop(key, None)
    kept = []
    for client in realm.get("clients") or []:
        if client.get("clientId") in dropped:
            continue
        client = dict(client)
        if "secret" in client:
            client["secret"] = secret_placeholder(client["clientId"])
        kept.append(client)
    realm["clients"] = kept
    if isinstance(realm.get("roles"), dict) and isinstance(realm["roles"].get("client"), dict):
        roles = dict(realm["roles"])
        roles["client"] = {k: v for k, v in roles["client"].items() if k not in dropped}
        realm["roles"] = roles
    if isinstance(realm.get("clientScopeMappings"), dict):
        realm["clientScopeMappings"] = {k: v for k, v in realm["clientScopeMappings"].items() if k not in dropped}
    return realm


def main(argv):
    if len(argv) == 3 and argv[1] == "--normalise":
        print(json.dumps(normalise(load(argv[2])), indent=2))
        return 0
    if len(argv) == 3 and not argv[1].startswith("-"):
        return check(argv[1], argv[2])
    sys.stderr.write("usage: realm-check.py <realm dir> <app_name> | --normalise <realm file>\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
# keel:end keycloak-realm-check
