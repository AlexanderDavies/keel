## Project notes


- Signs in through the Keycloak realm in `../iam` with the public client `app-ios`: Authorization Code + PKCE (S256)
  on Keycloak's hosted page, in an ephemeral browser session, redirect `com.example.orders.app:/oauth2redirect`. The
  app has no password field and no secret. Tokens live only in the Keychain (`KeychainTokenStore`);
  `AuthorizedTransport` sends the bearer token, refreshes once on a 401 and retries once, and a second 401 signs out.
  Sign-out wipes the session and every Data package's user data (`wipeUserData()`) and revokes the refresh token.
  The user is the token's `sub`: the server reads it from the token, and the app never sends a user id.
- Debug-Local: `OIDC_ISSUER` is `http://localhost:8180/realms/orders`, `OIDC_CLIENT_ID` is `app-ios`. The sign-in UI
  test (`OrdersAppUITests/SignInTests`, as `dev-user`) runs with `KEEL_IOS_SIGNIN_TESTS=1 ./scripts/coverage.sh`
  after `../dev.sh up` and `./gradlew bootRun` in `../api`.
