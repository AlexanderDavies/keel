### 18.11 BDD — Karate for living documentation

| Layer | Tool | Mocks | When |
|-------|------|-------|------|
| Unit | JUnit 5 + AssertJ | none | Inside §18.2 green |
| TDD loop | `@SpringBootTest` + Testcontainers | WireMock containers | Before production code |
| BDD use case | Karate | Karate mock servers | After the TDD cycle |
| BDD journey | Karate | Karate mock servers | Per significant flow |

- **Explicit fixtures**, one folder per case, no builders or randomness:
  `testcase-301/{301-data.sql, 301-payload.json, 301-response.json, 301-state.json, 301-expected-event.json}`.
- **Use-case feature:**

```gherkin
@placeOrder
Feature: Place an order
Scenario Outline: <testCase> — <scenarioDesc>
    Given def payload = karate.read(payloadFilename)
    And path "v1/orders"
    When method post
    Then status <expectedStatus>
    And match response == karate.read(expectedResponse)
    And asserter.huntForTestCase(testCase, karate.readAsString(expectedStateJson))

Examples:
| testCase | scenarioDesc       | payloadFilename  | expectedStatus | expectedResponse  | expectedStateJson |
| 301      | place an order     | 301-payload.json | 201            | 301-response.json | 301-state.json    |
| 302      | duplicate order id | 302-payload.json | 409            | 302-response.json | 302-state.json    |
```

- **Journeys:** one scenario, many steps, each asserting response and cumulative state.
- **Utilities (build once):** `StateAsserter`, `KafkaVerifier`, `LogCapture`, `Resetter` (failure injection).
- **Mocks:** Karate mock-server features here; WireMock containers in the TDD loop. Don't mix.
- **Chaos:** ToxiProxy in front of DB/broker; `@chaos` scenarios for `DISABLE`, `LATENCY`, `TIMEOUT`,
  `BANDWIDTH`, `PACKET_LOSS`; `applyWithRecovery(action, ms)` proves retry-then-success.
- **Speed:** each suite under about a minute.
