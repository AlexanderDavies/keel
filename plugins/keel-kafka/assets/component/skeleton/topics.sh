# The project's Kafka topics: one `topic` line each, and comments. Keel never edits this file.
# lib/topics-lib.sh reads it to check names and schemas, create the topics and register their value schemas.
#
#   topic <app>.<domain>.<event> --partitions <n> --value <file.avsc>
#         [--retention <N>d|<N>h|-1] [--cleanup delete|compact] [--key <field>] [--no-dlq]
#
# Names are lower kebab-case, three parts, no `_`. The value schema is a file in schemas/. Retention defaults to 7d and
# cleanup to delete; compact needs --key. Each topic also gets <topic>.dlq (same partitions, 14d) unless --no-dlq;
# use --no-dlq only for a topic no wired consumer reads (its dead letters would have nowhere to go, and it would stall).
# Partitions can't be raised later without breaking per-key order, so size them up front. Removing a line never deletes
# the topic from the broker.
#
# topic {{app_name}}.orders.order-placed --partitions 6 --retention 7d --key orderId --value order-placed.avsc
