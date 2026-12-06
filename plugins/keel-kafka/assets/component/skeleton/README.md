# {{component}}

Local Kafka for {{AppName}}, scaffolded by Keel (`keel-kafka`): a single-node broker and Confluent Schema Registry,
with the project's topics in `topics.sh` and their value schemas in `schemas/`. Development only. See `CLAUDE.md` for
the rules and the skills that carry them.

| Task | Command |
|------|---------|
| Start with the rest of the app | `../dev.sh up` (from the repo root) |
| Kafka only | `docker compose up -d --wait` here |
| Check `topics.sh` and `schemas/` | `sh lib/topics-lib.sh check {{app_name}}` |
| Stop (keeps topics, messages and schemas) | `../dev.sh down` |

`../dev.sh up` returns once the broker and registry are healthy and `setup` has checked `topics.sh`, created the
topics and registered the schemas. It fails, printing why, when a declaration is wrong, a topic's partitions differ
from the broker's, or a schema is incompatible with the version the registry holds.

## Where things are

| What | Where |
|------|-------|
| Broker, for apps on this machine | `localhost:{{port_kafka}}` |
| Broker, for the telemetry Collector | `host.docker.internal:{{port_kafka_collector}}` (its own listener: Kafka hands clients the address they connect back to) |
| Schema Registry | <http://localhost:{{port_schema_registry}}> (`GET /subjects`) |
| Inside the compose project | broker `broker:29092`, registry `http://registry:8081` |

Every port is bound to 127.0.0.1 only. Data lives in the `kafka-data` volume, so topics, messages and registered
schemas survive `../dev.sh down`.

## Adding a topic and its schema

1. Write the value schema as `schemas/<event>.avsc` (see `schemas/README.md`).
2. Add one line to `topics.sh`:

   ```
   topic {{app_name}}.orders.order-placed --partitions 6 --retention 7d --key orderId --value order-placed.avsc
   ```

3. `sh lib/topics-lib.sh check {{app_name}}`, then `../dev.sh up`: the topic, its `.dlq` and the subject
   `{{app_name}}.orders.order-placed-value` appear.

Partitions are fixed once the topic exists: `setup` refuses a different count rather than move keys between
partitions. Retention and cleanup changes are applied on the next `../dev.sh up`.

## Resetting local data

Drops every topic, message and registered schema:

```
../dev.sh down
docker volume rm {{app_name}}-{{component}}_kafka-data
../dev.sh up
```

## Deleting a topic

Keel never deletes a topic: removing its line from `topics.sh` leaves it on the broker, and `setup` prints
`kept <topic>: not in topics.sh`. To delete one locally, with its data:

```
docker compose exec broker /opt/kafka/bin/kafka-topics.sh --bootstrap-server broker:29092 --delete --topic <topic>
```

Delete its `.dlq` the same way, and its subject with `curl -X DELETE http://localhost:{{port_schema_registry}}/subjects/<topic>-value`.

## Local only

The broker's listeners are plaintext with no authentication, and the registry image is under the
Confluent Community License: this stack is for local development only. Production needs a managed or properly run
cluster with TLS on every listener, SASL authentication, ACLs per service (each producer may write only its topics,
each consumer group read only its own), replication of at least 3, and topic auto-creation off; topics and schemas
are applied there by the project's own deploy pipeline.
