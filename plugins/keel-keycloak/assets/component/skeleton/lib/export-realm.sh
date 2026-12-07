#!/usr/bin/env bash
# keel:begin keycloak-export-realm
# Keel-owned: `keel upgrade` replaces this file.
#
#   bash lib/export-realm.sh <container>
#
# Exports the running realm through Keycloak's admin API (kcadm.sh, run inside <container> with the bootstrap admin
# from its environment), rewrites realm/<app>-realm.json through `realm-check.py --normalise` (no built-in clients,
# dev-cli, users other than clients' service accounts, or secrets), then runs the realm check. It never writes the users file.
# The export is the admin API's partial export, not `kc.sh export`: the dev server holds its database open.
#
# bash 3.2 compatible (macOS).

set -eu

if [ "$#" -ne 1 ]; then
  echo "usage: export-realm.sh <container>" >&2
  exit 2
fi
container=$1

cd "$(dirname "$0")/.."
realm_file=
for f in realm/*-realm.json; do
  [ -e "$f" ] || { echo "export-realm.sh: no realm/*-realm.json here; run it from the iam folder" >&2; exit 2; }
  [ -z "$realm_file" ] || { echo "export-realm.sh: more than one realm/*-realm.json" >&2; exit 2; }
  realm_file=$f
done
app=${realm_file#realm/}
app=${app%-realm.json}

remote=/tmp/keel-realm-export.json
raw=$(mktemp)
out=$(mktemp)
trap 'rm -f "$raw" "$out"; docker exec "$container" rm -f "$remote" /tmp/keel-kcadm.config >/dev/null 2>&1 || true' EXIT

docker exec "$container" bash -c '
  set -e
  kcadm=/opt/keycloak/bin/kcadm.sh
  "$kcadm" config credentials --config /tmp/keel-kcadm.config --server http://localhost:8080 --realm master \
    --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null
  "$kcadm" create "realms/$1/partial-export" --config /tmp/keel-kcadm.config \
    -q exportClients=true -q exportGroupsAndRoles=true -o > "$2"
' keel-export "$app" "$remote"
docker exec "$container" cat "$remote" > "$raw"

python3 lib/realm-check.py --normalise "$raw" > "$out"
cp "$out" "$realm_file"
python3 lib/realm-check.py realm "$app"
# keel:end keycloak-export-realm
