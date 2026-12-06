"""keel-kafka's topics-lib.sh: check, list, apply, register and history-check against stub tools, under each shell."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins" / "keel-core" / "lib"))

import keel_scaffold as sc  # noqa: E402

SKELETON = ROOT / "plugins" / "keel-kafka" / "assets" / "component" / "skeleton"
LIB = SKELETON / "lib" / "topics-lib.sh"
REGISTRY = "http://registry:8081"

# Each test runs under every available shell: bash (3.2 on macOS), dash for strict POSIX, and BusyBox sh as in the
# broker image.
SHELLS = [["/bin/bash"]]
if shutil.which("dash"):
    SHELLS.append([shutil.which("dash")])
if shutil.which("busybox"):
    SHELLS.append([shutil.which("busybox"), "sh"])

# One stub for kafka-topics.sh, kafka-configs.sh, wget and curl: logs its arguments as a JSON line to $STUB_LOG and
# answers from $STUB_CONF: {"topics": {name: partitions}, "responses": [[method, url substring, status, body], ...]}.
STUB = r'''
import json, os, sys

tool, args = os.path.basename(sys.argv[0]), sys.argv[1:]
conf = json.load(open(os.environ["STUB_CONF"]))
entry = {"tool": tool, "args": args}


def value(flag):
    return args[args.index(flag) + 1] if flag in args else None


def answer(method, url):
    for want_method, part, status, body in conf.get("responses", []):
        if want_method == method and part in url:
            return status, body
    return 200, '{"id": 1}'


def schema_of(body):
    """The schema a registry request carries, parsed: proves the body is valid JSON holding a valid JSON schema."""
    return json.loads(json.loads(body)["schema"])


if tool == "kafka-topics.sh":
    topics = conf.get("topics", {})
    if "--list" in args:
        print("\n".join(topics))
    elif "--describe" in args:
        name = value("--topic")
        print("Topic: %s\tTopicId: abc\tPartitionCount: %d\tReplicationFactor: 1\tConfigs: " % (name, topics[name]))
        for partition in range(topics[name]):
            print("\tTopic: %s\tPartition: %d\tLeader: 1\tReplicas: 1\tIsr: 1" % (name, partition))
elif tool == "wget":
    url, body = args[-1], value("--post-data")
    entry["url"], entry["method"] = url, "POST" if body is not None else "GET"
    if body is not None:
        entry["schema"] = schema_of(body)
    status, reply = answer(entry["method"], url)
    entry["status"] = status
    if status >= 400:
        sys.stderr.write("wget: server returned error: HTTP/1.1 %d Error\n" % status)
        code = 8
    else:
        out = value("-O")
        if out in (None, "-"):
            sys.stdout.write(reply)
        else:
            open(out, "w").write(reply)
        code = 0
elif tool == "curl":
    url = [a for a in args if a.startswith("http")][-1]
    body = value("--data") or value("-d") or value("--data-binary")
    method = value("-X") or ("POST" if body is not None else "GET")
    entry["url"], entry["method"] = url, method
    if body is not None and "/config/" in url:
        entry["config"] = json.loads(body)["compatibility"]
    elif body is not None:
        entry["schema"] = schema_of(body)
    status, reply = answer(method, url)
    entry["status"] = status
    out = value("-o")
    if out:
        open(out, "w").write(reply)
    else:
        sys.stdout.write(reply)
    if value("-w"):
        sys.stdout.write(value("-w").replace("%{http_code}", str(status)))
with open(os.environ["STUB_LOG"], "a") as log:
    log.write(json.dumps(entry) + "\n")
sys.exit(code if tool == "wget" else 0)
'''

GOOD_TOPICS = """\
# Topics for shop.
topic shop.orders.order-placed --partitions 6 --retention 7d --key orderId --value order-placed.avsc
topic shop.customers.customer-state --partitions 3 --retention -1 --cleanup compact --key customerId --value customer-state.avsc --no-dlq
"""

SCHEMA = '{"type": "record", "name": "%s", "namespace": "shop.events", "fields": [{"name": "id", "type": "string"}]}\n'

# Quotes, a backslash and a \t escape inside a string, plus tab indentation between tokens.
TRICKY_SCHEMA = r'''{
	"type": "record", "name": "OrderPlaced", "namespace": "shop.events",
	"doc": "a \"quoted\" word, a back\\slash and a\ttab",
	"fields": [{"name": "orderId", "type": "string"}]
}
'''


class TopicsLib(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.stubs = self.tmp / "bin"
        self.stubs.mkdir()
        for tool in ("kafka-topics.sh", "kafka-configs.sh", "wget", "curl"):
            path = self.stubs / tool
            path.write_text("#!%s\n%s" % (sys.executable, STUB))
            path.chmod(0o755)
        self.conf = self.tmp / "conf.json"
        self.log = self.tmp / "log.jsonl"
        self.stub_conf({})

    def component(self, topics, schemas, root=None):
        """A kafka component folder holding topics.sh, schemas/<name> for each schema and Keel's lib."""
        comp = (root or self.tmp) / "kafka"
        (comp / "lib").mkdir(parents=True)
        (comp / "schemas").mkdir()
        shutil.copy(LIB, comp / "lib" / "topics-lib.sh")
        (comp / "topics.sh").write_text(topics)
        for name, text in schemas.items():
            (comp / "schemas" / name).write_text(text)
        return comp

    def good_component(self):
        return self.component(GOOD_TOPICS, {"order-placed.avsc": SCHEMA % "OrderPlaced",
                                            "customer-state.avsc": SCHEMA % "CustomerState"})

    def stub_conf(self, conf):
        self.conf.write_text(json.dumps(conf))

    def calls(self, tool=None):
        if not self.log.exists():
            return []
        entries = [json.loads(line) for line in self.log.read_text().splitlines()]
        return [e for e in entries if tool is None or e["tool"] == tool]

    def run_lib(self, shell, comp, *args):
        self.log.unlink() if self.log.exists() else None
        env = dict(os.environ, PATH="%s:%s" % (self.stubs, os.environ["PATH"]),
                   STUB_CONF=str(self.conf), STUB_LOG=str(self.log))
        return subprocess.run(shell + ["lib/topics-lib.sh"] + list(args), cwd=comp, env=env,
                              capture_output=True, text=True)

    @unittest.skipUnless(shutil.which("busybox"), "busybox not on PATH: the BusyBox sh variant of each test is not run")
    def test_busybox_variant_runs(self):
        self.assertIn([shutil.which("busybox"), "sh"], SHELLS)

    # ------------------------------------------------------------------ files

    def test_skeleton_files(self):
        lib = LIB.read_text()
        lines = lib.splitlines()
        self.assertEqual(lines[0], "#!/bin/sh")
        self.assertEqual(lines[1], "# keel:begin kafka-topics-lib")
        self.assertEqual(lines[-1], "# keel:end kafka-topics-lib")
        self.assertNotIn("{{", lib)
        self.assertEqual(sc.render(lib, {}), lib)
        self.assertEqual(list(sc.blocks(lib)), ["kafka-topics-lib"])
        # keel upgrade replaces the whole body and keeps the shebang.
        edited = lib.replace("DLQ_RETENTION_MS=1209600000", "DLQ_RETENTION_MS=1")
        self.assertEqual(sc.refresh_blocks(edited, lib), (lib, []))
        topics = (SKELETON / "topics.sh").read_text()
        self.assertIn("# topic {{app_name}}.orders.order-placed --partitions 6 --retention 7d --key orderId "
                      "--value order-placed.avsc\n", topics)
        self.assertEqual([l for l in topics.splitlines() if l.strip() and not l.startswith("#")], [])

    def test_skeleton_topics_file_has_no_topics(self):
        comp = self.component((SKELETON / "topics.sh").read_text().replace("{{app_name}}", "shop"), {})
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                result = self.run_lib(shell, comp, "check", "shop")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.run_lib(shell, comp, "list").stdout, "")

    # ------------------------------------------------------------------ check

    def test_check_accepts_good_file(self):
        comp = self.good_component()
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                result = self.run_lib(shell, comp, "check", "shop")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stderr, "")

    def test_check_reports_each_problem(self):
        comp = self.component(textwrap.dedent("""\
            topic shop.orders.order_placed --partitions 3 --value a.avsc
            topic other.orders.order-placed --partitions 3 --value b.avsc
            topic shop.orders.order-shipped --partitions 3 --value missing.avsc
            topic shop.orders.order-paid --partitions 3 --value c.avsc
            topic shop.orders.order-paid --partitions 3 --value c.avsc
            topic shop.customers.customer-state --partitions 3 --cleanup compact --value d.avsc
            topic shop.orders.order-cancelled --value e.avsc
            topic shop.orders.order-returned --partitions 2
            topic shop.orders.order-held --partitions 2 --retention 7w --value f.avsc
            """), {n: SCHEMA % "X" for n in ("a.avsc", "b.avsc", "c.avsc", "d.avsc", "e.avsc", "f.avsc",
                                             "unused.avsc")})
        expected = [
            "topic shop.orders.order_placed: name must be shop.<domain>.<event>",
            "topic other.orders.order-placed: name must be shop.<domain>.<event>",
            "topic shop.orders.order-shipped: schemas/missing.avsc not found",
            "schemas/unused.avsc is not used by any topic",
            "topic shop.orders.order-paid is declared more than once",
            "topic shop.customers.customer-state: --cleanup compact needs --key",
            "topic shop.orders.order-cancelled: --partitions is missing",
            "topic shop.orders.order-returned: --value is missing",
            "topic shop.orders.order-held: --retention must be <N>d, <N>h or -1",
        ]
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                result = self.run_lib(shell, comp, "check", "shop")
                self.assertEqual(result.returncode, 1)
                for problem in expected:
                    self.assertIn(problem, result.stderr)
                self.assertNotIn("a.avsc is not used", result.stderr)
                self.assertNotIn("e.avsc is not used", result.stderr)

    def test_modes_other_than_check_refuse_malformed_declarations(self):
        comp = self.component("topic shop.orders.order-placed --value a.avsc\n", {"a.avsc": SCHEMA % "A"})
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                for args in (["list"], ["apply", "broker:29092"], ["register", REGISTRY]):
                    result = self.run_lib(shell, comp, *args)
                    self.assertEqual(result.returncode, 1, args)
                    self.assertIn("--partitions is missing", result.stderr)
                    self.assertEqual(self.calls(), [])

    def test_usage(self):
        comp = self.good_component()
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                for args in ([], ["nonsense"], ["check"], ["apply"], ["history-check", REGISTRY]):
                    result = self.run_lib(shell, comp, *args)
                    self.assertEqual(result.returncode, 2, args)
                    self.assertIn("usage:", result.stderr)

    # ------------------------------------------------------------------ list

    def test_list_includes_dlq_and_no_dlq(self):
        comp = self.component(GOOD_TOPICS + "topic shop.audit.entry-written --partitions 1 --retention 12h "
                                             "--value entry-written.avsc\n",
                              {"order-placed.avsc": "", "customer-state.avsc": "", "entry-written.avsc": ""})
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                result = self.run_lib(shell, comp, "list")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, textwrap.dedent("""\
                    shop.orders.order-placed 6 604800000 delete order-placed.avsc
                    shop.orders.order-placed.dlq 6 1209600000 delete -
                    shop.customers.customer-state 3 -1 compact customer-state.avsc
                    shop.audit.entry-written 1 43200000 delete entry-written.avsc
                    shop.audit.entry-written.dlq 1 1209600000 delete -
                    """))

    def test_runs_from_any_directory(self):
        comp = self.good_component()
        env = dict(os.environ, PATH="%s:%s" % (self.stubs, os.environ["PATH"]))
        result = subprocess.run(["/bin/bash", str(comp / "lib" / "topics-lib.sh"), "list"], cwd=self.tmp, env=env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("shop.orders.order-placed 6", result.stdout)

    # ------------------------------------------------------------------ apply

    def test_apply_never_deletes(self):
        comp = self.good_component()
        self.stub_conf({"topics": {"__consumer_offsets": 50, "_schemas": 1, "shop.orders.order-placed": 6,
                                   "shop.old.thing-happened": 3}})
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                result = self.run_lib(shell, comp, "apply", "broker:29092")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("kept shop.old.thing-happened: not in topics.sh", result.stdout)
                self.assertNotIn("kept _", result.stdout)
                self.assertNotIn("kept shop.orders", result.stdout)
                topics_calls = [c["args"] for c in self.calls("kafka-topics.sh")]
                self.assertFalse(any("--delete" in args for args in topics_calls))
                created = [args[args.index("--topic") + 1] for args in topics_calls if "--create" in args]
                self.assertEqual(created, ["shop.orders.order-placed.dlq", "shop.customers.customer-state"])
                for args in topics_calls:
                    if "--create" in args:
                        self.assertIn("--if-not-exists", args)
                        self.assertEqual(args[args.index("--bootstrap-server") + 1], "broker:29092")
                self.assertIn(["--bootstrap-server", "broker:29092", "--create", "--if-not-exists", "--topic",
                               "shop.orders.order-placed.dlq", "--partitions", "6"], topics_calls)
                altered = {args[args.index("--entity-name") + 1]: args[args.index("--add-config") + 1]
                           for args in (c["args"] for c in self.calls("kafka-configs.sh"))}
                self.assertEqual(altered, {
                    "shop.orders.order-placed": "retention.ms=604800000,cleanup.policy=delete",
                    "shop.orders.order-placed.dlq": "retention.ms=1209600000,cleanup.policy=delete",
                    "shop.customers.customer-state": "retention.ms=-1,cleanup.policy=compact",
                })
                for c in self.calls("kafka-configs.sh"):
                    self.assertIn("--alter", c["args"])
                    self.assertEqual(c["args"][c["args"].index("--entity-type") + 1], "topics")

    def test_apply_refuses_partition_increase(self):
        comp = self.good_component()
        self.stub_conf({"topics": {"shop.orders.order-placed": 3, "shop.orders.order-placed.dlq": 3,
                                   "shop.customers.customer-state": 3}})
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                result = self.run_lib(shell, comp, "apply", "broker:29092")
                self.assertEqual(result.returncode, 1)
                self.assertIn("refused: shop.orders.order-placed has 3 partitions on the broker and 6 in topics.sh",
                              result.stderr)
                self.assertIn("refused: shop.orders.order-placed.dlq has 3", result.stderr)
                self.assertIn("ordering", result.stderr)
                self.assertNotIn("customer-state", result.stderr)
                for c in self.calls("kafka-topics.sh"):
                    self.assertNotIn("--alter", c["args"])
                    self.assertNotIn("--create", c["args"])

    def test_apply_finds_tools_or_says_so(self):
        comp = self.good_component()
        for tool in ("kafka-topics.sh", "kafka-configs.sh"):
            (self.stubs / tool).unlink()
        if Path("/opt/kafka/bin/kafka-topics.sh").exists():
            self.skipTest("/opt/kafka/bin holds real Kafka tools")
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                result = self.run_lib(shell, comp, "apply", "broker:29092")
                self.assertEqual(result.returncode, 1)
                self.assertIn("kafka-topics.sh not found on PATH or in /opt/kafka/bin", result.stderr)

    # ------------------------------------------------------------------ register

    def test_register_escapes_and_reports(self):
        comp = self.component("topic shop.orders.order-placed --partitions 6 --key orderId --value order-placed.avsc\n",
                              {"order-placed.avsc": TRICKY_SCHEMA})
        expected_schema = json.loads(TRICKY_SCHEMA)
        compat = "/compatibility/subjects/shop.orders.order-placed-value/versions?verbose=true"
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                # Incompatible: the subject and the registry's messages, nothing registered.
                self.stub_conf({"responses": [["POST", "/compatibility/", 200,
                                               '{"is_compatible":false,"messages":["{errorType:\'READER_FIELD_MISSING'
                                               '_DEFAULT_VALUE\', description:\'The field \\"x\\" has no default\'}",'
                                               '"{oldSchemaVersion: 1}"]}']]})
                result = self.run_lib(shell, comp, "register", REGISTRY)
                self.assertEqual(result.returncode, 1)
                self.assertIn("schema order-placed.avsc for shop.orders.order-placed-value is incompatible:", result.stderr)
                self.assertIn("READER_FIELD_MISSING_DEFAULT_VALUE", result.stderr)
                self.assertIn('The field "x" has no default', result.stderr)
                self.assertIn("{oldSchemaVersion: 1}", result.stderr)
                calls = self.calls("wget")
                self.assertEqual([c["url"] for c in calls], [REGISTRY + compat])
                self.assertEqual(calls[0]["schema"], expected_schema)
                self.assertIn("Content-Type: application/vnd.schemaregistry.v1+json", calls[0]["args"])

                # The compatibility call fails (a new subject): the schema is still registered.
                self.stub_conf({"responses": [["POST", "/compatibility/", 404, '{"error_code":40401}']]})
                result = self.run_lib(shell, comp, "register", REGISTRY)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                calls = self.calls("wget")
                self.assertEqual([c["url"] for c in calls],
                                 [REGISTRY + compat, REGISTRY + "/subjects/shop.orders.order-placed-value/versions"])
                self.assertEqual(calls[1]["schema"], expected_schema)

                # Compatible, then registration fails: the subject and wget's error.
                self.stub_conf({"responses": [["POST", "/compatibility/", 200, '{"is_compatible":true,"messages":[]}'],
                                              ["POST", "/subjects/", 422, '{"error_code":42201}']]})
                result = self.run_lib(shell, comp, "register", REGISTRY)
                self.assertEqual(result.returncode, 1)
                self.assertIn("could not register shop.orders.order-placed-value", result.stderr)
                self.assertIn("server returned error: HTTP/1.1 422", result.stderr)

    # ------------------------------------------------------------------ history-check

    def git(self, repo, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
                       + list(args), cwd=repo, check=True, capture_output=True)

    def schema_version(self, n):
        fields = [{"name": "f%d" % i, "type": "string", "default": ""} for i in range(n)]
        return json.dumps({"type": "record", "name": "OrderPlaced", "fields": fields}, indent=2) + "\n"

    def test_history_check_order_and_modes(self):
        repo = self.tmp / "repo"
        repo.mkdir()
        self.git(repo, "init", "-q")
        comp = self.component("topic shop.orders.order-placed --partitions 6 --value order-placed.avsc\n"
                              "topic shop.orders.order-shipped --partitions 6 --value order-shipped.avsc\n",
                              {}, root=repo)
        schema = comp / "schemas" / "order-placed.avsc"
        for n in (1, 2, 3):
            schema.write_text(self.schema_version(n))
            self.git(repo, "add", "-A")
            self.git(repo, "commit", "-q", "-m", "v%d" % n)
        self.git(repo, "tag", "base")
        schema.write_text(self.schema_version(4))
        (comp / "schemas" / "order-shipped.avsc").write_text(SCHEMA % "OrderShipped")  # new: no history

        subject = REGISTRY + "/%s/shop.orders.order-placed-value"
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                self.stub_conf({"responses": [["POST", "/compatibility/", 200, '{"is_compatible":true,"messages":[]}']]})
                result = self.run_lib(shell, comp, "history-check", REGISTRY, "base")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                calls = self.calls("curl")
                self.assertEqual([(c["method"], c["url"]) for c in calls], [
                    ("PUT", subject % "config"),
                    ("POST", subject % "subjects" + "/versions"),
                    ("POST", subject % "subjects" + "/versions"),
                    ("POST", subject % "subjects" + "/versions"),
                    ("PUT", subject % "config"),
                    ("POST", REGISTRY + "/compatibility/subjects/shop.orders.order-placed-value/versions?verbose=true"),
                ])
                self.assertEqual([c.get("config") for c in calls if c["method"] == "PUT"], ["NONE", "BACKWARD_TRANSITIVE"])
                self.assertEqual([len(c["schema"]["fields"]) for c in calls if c["method"] == "POST"], [1, 2, 3, 4])
                self.assertNotIn("order-shipped-value", "".join(c["url"] for c in calls))

                self.stub_conf({"responses": [["POST", "/compatibility/", 200,
                                               '{"is_compatible":false,"messages":["field f3 removed"]}']]})
                result = self.run_lib(shell, comp, "history-check", REGISTRY, "base")
                self.assertEqual(result.returncode, 1)
                self.assertIn("shop.orders.order-placed-value", result.stderr)
                self.assertIn("field f3 removed", result.stderr)
                self.assertNotIn("order-shipped-value", result.stderr)


    def history_repo(self, topics):
        repo = self.tmp / "repo"
        repo.mkdir()
        self.git(repo, "init", "-q")
        return repo, self.component(topics, {}, root=repo)

    def commit(self, repo, message):
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", message)

    def loaded_and_checked(self, calls):
        """Field counts of the schemas loaded into the registry, then of the one checked."""
        loads = [len(c["schema"]["fields"]) for c in calls if c["method"] == "POST" and "/compatibility/" not in c["url"]]
        checks = [len(c["schema"]["fields"]) for c in calls if "/compatibility/" in c["url"]]
        return loads, checks

    def test_history_check_follows_a_rename_before_base(self):
        repo, comp = self.history_repo("topic shop.orders.order-placed --partitions 6 --value b.avsc\n")
        (comp / "schemas" / "a.avsc").write_text(self.schema_version(1))
        self.commit(repo, "v1")
        (comp / "schemas" / "a.avsc").write_text(self.schema_version(2))
        self.commit(repo, "v2")
        self.git(repo, "mv", "kafka/schemas/a.avsc", "kafka/schemas/b.avsc")
        self.commit(repo, "rename")
        (comp / "schemas" / "b.avsc").write_text(self.schema_version(3))
        self.commit(repo, "v3")
        self.git(repo, "tag", "base")
        (comp / "schemas" / "b.avsc").write_text(self.schema_version(4))
        self.stub_conf({"responses": [["POST", "/compatibility/", 200, '{"is_compatible":true,"messages":[]}']]})
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                result = self.run_lib(shell, comp, "history-check", REGISTRY, "base")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                # v2 is registered twice (before and after the rename): the registry keeps one version for both.
                self.assertEqual(self.loaded_and_checked(self.calls("curl")), ([1, 2, 2, 3], [4]))

    def test_history_check_follows_a_value_moved_to_a_new_file(self):
        repo, comp = self.history_repo("topic shop.orders.order-placed --partitions 6 --key orderId --value a.avsc\n")
        for n in (1, 2):
            (comp / "schemas" / "a.avsc").write_text(self.schema_version(n))
            self.commit(repo, "v%d" % n)
        self.git(repo, "tag", "base")
        (comp / "topics.sh").write_text("topic shop.orders.order-placed --partitions 6 --value b.avsc\n")
        (comp / "schemas" / "a.avsc").unlink()
        (comp / "schemas" / "b.avsc").write_text(self.schema_version(3))
        self.stub_conf({"responses": [["POST", "/compatibility/", 200, '{"is_compatible":true,"messages":[]}']]})
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                result = self.run_lib(shell, comp, "history-check", REGISTRY, "base")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("checking it against the history of schemas/a.avsc", result.stdout)
                calls = self.calls("curl")
                self.assertEqual(self.loaded_and_checked(calls), ([1, 2], [3]))
                self.assertTrue(all("shop.orders.order-placed-value" in c["url"] for c in calls))

    def test_history_check_fails_closed(self):
        repo, comp = self.history_repo("topic shop.orders.order-placed --partitions 6 --value a.avsc\n")
        (comp / "schemas" / "a.avsc").write_text(self.schema_version(1))
        self.commit(repo, "v1")
        self.git(repo, "tag", "base")
        cases = [
            # A registry error while loading history fails, naming the subject; nothing is checked.
            ([["POST", "/compatibility/", 200, '{"is_compatible":true}'], ["POST", "/subjects/", 500, "boom"]], 1),
            # Versions loaded but the check finds none: fail.
            ([["POST", "/compatibility/", 404, '{"error_code":40401}']], 1),
            # Every historic version invalid (422, skipped): nothing to check, pass.
            ([["POST", "/compatibility/", 404, '{"error_code":40401}'], ["POST", "/subjects/", 422, "invalid"]], 0),
        ]
        for shell in SHELLS:
            for responses, code in cases:
                with self.subTest(shell=shell[0], responses=responses):
                    self.stub_conf({"responses": responses})
                    result = self.run_lib(shell, comp, "history-check", REGISTRY, "base")
                    self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                    if code:
                        self.assertIn("shop.orders.order-placed-value", result.stderr)
                    if responses[-1][2] == 500:
                        self.assertIn("status 500", result.stderr)
                        self.assertEqual(self.loaded_and_checked(self.calls("curl"))[1], [])


if __name__ == "__main__":
    unittest.main()
