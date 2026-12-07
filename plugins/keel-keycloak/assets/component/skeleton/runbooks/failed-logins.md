# Failed logins

Alert `{{component}}-failed-logins` in the telemetry component's `grafana/alerting/infra.yaml` (`obs/` by default;
generated when this component reports to it): failed logins to the `{{app_name}}` realm, counted by
`keycloak_user_events_total{event="login",error!=""}` over 5 minutes, rose above the threshold. Someone is guessing
passwords, a client is sending stale credentials, or users cannot sign in.

## What to do

All commands run from this folder.

1. Which errors: the series' `error` label. `invalid_user_credentials` is a wrong password for a real user,
   `user_not_found` an unknown username (guessing or a typo), `user_temporarily_disabled` attempts on a locked
   account (see [lockouts.md](lockouts.md)).
2. Who and from where: the realm's login events (kept for a short time, since they hold usernames and IP addresses),
   in the admin console under Events, or:

   ```
   docker compose exec keycloak bash -c '/opt/keycloak/bin/kcadm.sh config credentials --config /tmp/kcadm.config \
     --server http://localhost:8080 --realm master --user "$KC_BOOTSTRAP_ADMIN_USERNAME" \
     --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null && /opt/keycloak/bin/kcadm.sh get events \
     --config /tmp/kcadm.config -r {{app_name}} -q type=LOGIN_ERROR -q max=50'
   ```

3. Many usernames from few addresses: password guessing. Brute-force protection locks each account it hits; block
   the addresses upstream. One username, many failures: that user, or a client of theirs, has a stale password.
4. Failures across many users at once, after a release or a realm change: a broken login flow or client. Compare the
   realm file with the last version that worked.

Do not copy usernames or addresses out of the events into tickets or chat; refer to the event time instead.

## Notes

<!-- Project-owned: the threshold that suits this product, what caused it last time, and what fixed it. -->
