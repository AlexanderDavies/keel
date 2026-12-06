# Consumer lag

Alert `{{component}}-consumer-lag` in the telemetry component's `grafana/alerting/infra.yaml` (`obs/` by default;
generated when this component reports to it): a consumer group's lag on a topic (`kafka_consumer_group_lag_sum_ratio`,
summed over partitions) has stayed above the threshold for 10 minutes. Events are waiting longer than usual before
they are handled.

## What to do

1. Which group and topic: the alert's `group` and `topic` labels. The group is a server's folder unless it sets
   `KAFKA_CONSUMER_GROUP`.
2. Is the consumer running and consuming? Check the server's logs and traces in Grafana for errors and slow handlers,
   and whether the group still has members:

   ```
   docker compose exec broker /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server broker:29092 \
     --describe --group <group>
   ```

   `CURRENT-OFFSET` not moving with consumers present means a handler is stuck or retrying; no consumers means the
   server is down or cannot reach the broker.
3. Lag growing evenly across partitions while handlers are healthy: the consumer is too slow for the input rate.
   Raise its concurrency (at most the topic's partition count) or make the handler cheaper.
4. Lag on one partition only: a hot key or one stuck record. Its retries end on `<topic>.dlq`; see
   [dead-letters.md](dead-letters.md).

## Notes

<!-- Project-owned: thresholds per group, what caused it last time, and what fixed it. -->
