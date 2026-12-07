# Lockouts

Alert `{{component}}-lockouts` in the telemetry component's `grafana/alerting/infra.yaml` (`obs/` by default;
generated when this component reports to it): brute-force protection locked at least one account in the `{{app_name}}`
realm, counted by `keycloak_user_events_total{event=~"user_disabled_by_.*_lockout"}` over 5 minutes. Someone failed
to sign in to that account too many times in a row.

## What to do

All commands run from this folder.

1. How many accounts: one is usually a user who forgot a password; many at once is an attack on the realm. Check
   [failed-logins.md](failed-logins.md) for the failures that led here.
2. Which accounts: the login events (`LOGIN_ERROR` with `user_temporarily_disabled`) in the admin console under Events,
   or with `kcadm.sh get events` as in the failed-logins runbook.
3. A genuine user: a temporary lockout ends by itself after the realm's wait time. To unlock sooner, after confirming
   who they are, unlock them on their page in the admin console (it shows the temporary lockout), or:

   ```
   docker compose exec keycloak bash -c '/opt/keycloak/bin/kcadm.sh config credentials --config /tmp/kcadm.config \
     --server http://localhost:8080 --realm master --user "$KC_BOOTSTRAP_ADMIN_USERNAME" \
     --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null && /opt/keycloak/bin/kcadm.sh delete \
     --config /tmp/kcadm.config attack-detection/brute-force/users/<user id> -r {{app_name}}'
   ```

4. An attack: leave the lockouts in place, block the source addresses upstream, and consider a stricter password
   policy or requiring OTP for the targeted accounts.

## Notes

<!-- Project-owned: the realm's lockout settings, what caused it last time, and what fixed it. -->
