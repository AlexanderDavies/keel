## 21. Anti-pattern index

Details live in the referenced sections.

| Request | Instead | § |
|---------|---------|---|
| Lower layer imports a higher one / feature imports a feature | Respect the package graph | 1.1, 2.1 |
| Feature reaches `URLSession`/GRDB directly | Go through a repository | 1.4, 6.1 |
| Logic or formatting in a view | View model + display mapper | 5.1, 5.3 |
| `ObservableObject`/Combine for a new screen | `@Observable` | 5.2 |
| `@unchecked Sendable` to silence a warning | Fix isolation | 3.1 |
| Concurrent calls into a stateful SDK | One actor/lock | 3.3 |
| `.shared` singleton / `@Environment` as DI | Constructor injection | 4.1, 4.5 |
| `try!` in the composition root | Recoverable error state | 4.3 |
| A second persistent source of truth | One store | 6.5 |
| Retry a write without an idempotency key | Client id first | 7.4, 8.1 |
| Strict decoding of server responses | Tolerant decoding | 7.3 |
| Drop a write on a transient error | Outbox | 8.1 |
| Advance the cursor before persisting / hold on permanent failure | §8.3 rules | 8.3 |
| Native password login | Hosted PKCE login | 9.1 |
| Plan around an unverified SDK API | Spike first | 10.1 |
| Content in push payloads | Ids only | 11.3 |
| Fixed font sizes / unlabeled icon buttons | Dynamic Type, labels | 12.1 |
| Concatenated user-facing strings | String Catalog sentences | 12.2 |
| Ad-hoc colours or forked components | `<App>UI` tokens/components | 13 |
| `try?` swallowing errors | Typed errors, visible state | 14 |
| `print()` / logging content or tokens | Redacted `Logger`, ids only | 15.1 |
| Secrets in `UserDefaults` | Keychain | 16.1 |
| `Task.sleep` in tests / real network in tests | Await fakes | 18.7 |
