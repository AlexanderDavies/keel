# Schemas

One Avro schema (`.avsc`) per topic value, named in that topic's `--value` in `../topics.sh`. This folder is the only
copy of each contract: servers generate their classes from it at build time, and nothing generated is committed.

- The subject is `<topic>-value`; message keys are strings and have no schema.
- One record per file, namespace `<java-safe app name>.events` (the app name as a Java package name: no `-`), the
  record named for the event in the past tense: `OrderPlaced`.
- Ids and status over personal data; mark any personal field in its `doc`. Keep messages small: a large payload is
  stored elsewhere and referenced by id.
- `lib/topics-lib.sh check` fails a file here that no topic uses.

```json
{
  "type": "record",
  "name": "OrderPlaced",
  "namespace": "example.events",
  "doc": "An order was placed.",
  "fields": [
    {"name": "orderId", "type": "string"},
    {"name": "placedAt", "type": {"type": "long", "logicalType": "timestamp-millis"}}
  ]
}
```

## Changing a schema

Every subject is `BACKWARD_TRANSITIVE`: a consumer on the new schema must read every message ever written with any
earlier version. `../dev.sh up` registers the working copy only when the local registry finds it compatible, and CI
checks it against all of the file's versions in git history.

| Change | Allowed |
|--------|---------|
| Add a field with a default | Yes |
| Remove a field that has a default | Yes |
| Add a field without a default | No |
| Rename a field, or change its type | No |
| Add a symbol to an enum | Only when the enum already has a `default`: old consumers read the new symbol as the `default` (the registry accepts the add either way) |
| Remove a symbol from an enum | Only with an enum `default`; otherwise the registry and CI reject it |

A breaking change is a new topic (or a versioned event name, such as `order-placed-v2`) with its own schema, plus a
migration: producers write both, consumers move over, then the old topic is retired.
