"""Structure tests for the marketplace, plugins, skills and agents."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT / "plugins"


def plugin_dirs():
    return sorted(p for p in PLUGINS.iterdir() if (p / ".claude-plugin" / "plugin.json").exists())


def manifest(plugin):
    return json.loads((plugin / ".claude-plugin" / "plugin.json").read_text())


def skill_files(plugin):
    return sorted((plugin / "skills").glob("*/SKILL.md"))


def frontmatter(path):
    """Parse the small YAML subset used in frontmatter: scalars, quoted strings, inline and '- ' lists."""
    text = path.read_text()
    match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        return {}
    data, key = {}, None
    for line in match.group(1).splitlines():
        if not line.strip():
            continue
        item = re.match(r"^\s+-\s+(.*)$", line)
        if item and key:
            data.setdefault(key, [])
            if not isinstance(data[key], list):
                data[key] = []
            data[key].append(item.group(1).strip().strip('"\''))
            continue
        kv = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if kv:
            key, value = kv.group(1), kv.group(2).strip()
            if value.startswith("[") and value.endswith("]"):
                data[key] = [v.strip().strip('"\'') for v in value[1:-1].split(",") if v.strip()]
            elif value == "":
                data[key] = []
            else:
                data[key] = value.strip('"\'')
    return data


class MarketplaceTests(unittest.TestCase):
    def test_marketplace_lists_every_plugin_with_relative_source(self):
        m = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
        self.assertEqual(m["name"], "keel")
        self.assertEqual(m["allowCrossMarketplaceDependenciesOn"], ["claude-plugins-official"])
        self.assertEqual({p["name"]: p["source"] for p in m["plugins"]},
                         {"keel-core": "./plugins/keel-core", "keel-spring-boot": "./plugins/keel-spring-boot",
                          "keel-postgres": "./plugins/keel-postgres", "keel-otel": "./plugins/keel-otel",
                          "keel-kafka": "./plugins/keel-kafka", "keel-keycloak": "./plugins/keel-keycloak",
                          "keel-ios": "./plugins/keel-ios"})

    def test_no_plugin_pins_a_version(self):
        m = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
        self.assertFalse(any("version" in p for p in m["plugins"]))
        for plugin in plugin_dirs():
            self.assertNotIn("version", manifest(plugin), plugin.name)

    def test_dependencies(self):
        deps = {p.name: manifest(p).get("dependencies") for p in plugin_dirs()}
        self.assertEqual(deps["keel-core"], ["superpowers@claude-plugins-official"])
        self.assertEqual(deps["keel-spring-boot"], ["keel-core"])
        self.assertEqual(deps["keel-otel"], ["keel-core"])
        self.assertEqual(deps["keel-kafka"], ["keel-core"])
        self.assertEqual(deps["keel-keycloak"], ["keel-core"])
        self.assertEqual(deps["keel-ios"], ["keel-core"])



SUPERPOWERS_SKILLS = {"brainstorming", "writing-plans", "using-git-worktrees", "subagent-driven-development",
                      "executing-plans", "test-driven-development", "systematic-debugging",
                      "requesting-code-review", "receiving-code-review", "finishing-a-development-branch",
                      "verification-before-completion", "dispatching-parallel-agents"}
WORKFLOW_SKILLS = ("new-project", "adopt", "product-design", "add-component", "change-spec", "plan-inputs", "small-change",
                   "definition-of-done", "upgrade")


def body(path):
    return re.sub(r"^---\n.*?\n---\n", "", path.read_text(), count=1, flags=re.DOTALL)


def names(plugin):
    skills = {p.parent.name for p in skill_files(plugin)}
    agents = {frontmatter(p).get("name") for p in sorted((plugin / "agents").glob("*.md"))} \
        if (plugin / "agents").is_dir() else set()
    return skills, agents


class SkillTests(unittest.TestCase):
    def all_skills(self):
        return [path for plugin in plugin_dirs() for path in skill_files(plugin)]

    def test_every_skill_has_name_and_distinct_description(self):
        seen = {}
        for path in self.all_skills():
            meta = frontmatter(path)
            self.assertEqual(meta.get("name"), path.parent.name, path)
            description = meta.get("description", "")
            self.assertTrue(20 <= len(description) <= 300, f"{path}: description length {len(description)}")
            self.assertNotIn(description, seen, f"{path} duplicates {seen.get(description)}")
            seen[description] = path

    def test_skill_bodies_within_150_lines(self):
        for path in self.all_skills():
            self.assertLessEqual(len(body(path).splitlines()), 150, path)

    def test_routing_mentions_only_existing_skills(self):
        routing = (PLUGINS / "keel-core/assets/routing.md").read_text()
        for plugin, name in re.findall(r"(keel-[a-z-]+):([a-z-]+)", routing):
            skills, agents = names(PLUGINS / plugin)
            if plugin != "keel-core" and not agents:
                continue  # stack plugin not built yet
            self.assertIn(name, skills | agents, f"{plugin}:{name}")
        for name in re.findall(r"superpowers:([a-z-]+)", routing):
            self.assertIn(name, SUPERPOWERS_SKILLS)

    def test_workflow_skills_checkpoint(self):
        for name in WORKFLOW_SKILLS:
            self.assertIn("keel checkpoint", body(PLUGINS / "keel-core/skills" / name / "SKILL.md"), name)

    def test_agents_have_required_frontmatter(self):
        for plugin in plugin_dirs():
            for path in sorted((plugin / "agents").glob("*.md")) if (plugin / "agents").is_dir() else []:
                meta = frontmatter(path)
                self.assertEqual(meta.get("name"), path.stem, path)
                self.assertTrue(meta.get("description"), path)
        self.assertTrue((PLUGINS / "keel-core/agents/spec-reviewer.md").exists())



SPRING = PLUGINS / "keel-spring-boot"
NON_GUIDE_SKILLS = {"scaffold", "refresh", "wire-postgres", "wire-otel", "wire-kafka", "wire-keycloak"}
WIRE_FIXTURE = ROOT / "tests" / "fixtures" / "wire-postgres"
OTEL_FIXTURE = ROOT / "tests" / "fixtures" / "wire-otel"
KAFKA_FIXTURE = ROOT / "tests" / "fixtures" / "wire-kafka"
KEYCLOAK_FIXTURE = ROOT / "tests" / "fixtures" / "wire-keycloak"
KEYCLOAK_SKELETON = PLUGINS / "keel-keycloak" / "assets" / "component" / "skeleton"


class SpringBootTests(unittest.TestCase):
    def test_stack_skills_are_path_scoped_to_server(self):
        files = skill_files(SPRING)
        self.assertGreaterEqual(len(files), 12)
        for path in files:
            if path.parent.name in NON_GUIDE_SKILLS:
                continue
            self.assertEqual(frontmatter(path).get("paths"), ["server/**"], path)
        for path in files + sorted((SPRING / "agents").glob("*.md")):
            self.assertNotIn("server/", frontmatter(path).get("description", ""), path)

    def test_rules_file_lists_every_guide_skill(self):
        rules = (SPRING / "assets" / "component" / "rules" / "server.md").read_text()
        self.assertIn("Load before editing", rules)
        for path in skill_files(SPRING):
            if path.parent.name not in NON_GUIDE_SKILLS:
                self.assertIn(f"keel-spring-boot:{path.parent.name}", rules)

    def test_section_map_covers_every_guide_section(self):
        readme = (SPRING / "README.md").read_text()
        mapped = []
        for skill, sections in re.findall(r"^\| `([a-z-]+)` \| ([^|]+) \|", readme, re.MULTILINE):
            self.assertTrue((SPRING / "skills" / skill / "SKILL.md").exists(), skill)
            mapped += [int(n) for n in re.findall(r"§(\d+)", sections)]
        self.assertEqual(sorted(mapped), list(range(0, 25)))

    def test_agents_preload_only_existing_skills(self):
        skills = {f"keel-spring-boot:{p.parent.name}" for p in skill_files(SPRING)}
        for name in ("implementer", "reviewer"):
            preload = frontmatter(SPRING / "agents" / f"{name}.md").get("skills")
            self.assertTrue(preload, name)
            self.assertLessEqual(set(preload), skills - {"keel-spring-boot:scaffold", "keel-spring-boot:refresh"})

    def test_implementer_has_status_protocol(self):
        text = (SPRING / "agents/implementer.md").read_text()
        for status in ("DONE", "DONE_WITH_CONCERNS", "BLOCKED", "NEEDS_CONTEXT"):
            self.assertRegex(text, r"(?<![A-Z_])%s(?![A-Z_])" % status, status)

    def test_implementer_body_contract(self):
        text = (SPRING / "agents/implementer.md").read_text()
        self.assertIn("Do not dispatch subagents", text)
        self.assertIn("RED/GREEN evidence", text)
        self.assertIn("rather than guess", text)

    def test_agent_descriptions_start_with_use_when(self):
        for name in ("implementer", "reviewer"):
            self.assertTrue(frontmatter(SPRING / "agents" / f"{name}.md")["description"].startswith("Use when"), name)

    def test_reviewer_brief_has_task_field(self):
        self.assertIn("Task:", (SPRING / "agents/reviewer.md").read_text())

    def test_implementer_can_load_skills_it_does_not_preload(self):
        path = SPRING / "agents/implementer.md"
        fm = frontmatter(path)
        self.assertIn("Skill", [t.strip() for t in fm["tools"].split(",")])
        text = path.read_text()
        preloaded = {s.split(":")[1] for s in fm["skills"]}
        for skill in skill_files(SPRING):
            name = skill.parent.name
            if name in NON_GUIDE_SKILLS or name in preloaded:
                continue
            self.assertIn(f"keel-spring-boot:{name}", text, name)

    def test_implementer_tools_exclude_agent(self):
        tools = frontmatter(SPRING / "agents/implementer.md").get("tools")
        self.assertTrue(tools)
        listed = [t.strip() for t in (tools if isinstance(tools, list) else tools.split(","))]
        self.assertNotIn("Agent", listed)
        self.assertNotIn("Task", listed)

    def test_implementer_preload_is_small(self):
        self.assertLessEqual(len(frontmatter(SPRING / "agents/implementer.md").get("skills", [])), 3)

    def test_add_component_skill_asks_folder_and_wiring(self):
        text = (PLUGINS / "keel-core/skills/add-component/SKILL.md").read_text()
        for needle in ("keel suggest-component", "keel wiring candidates", "keel wiring record",
                       "Just the component", "AskUserQuestion", "keel-postgres@keel"):
            self.assertIn(needle, text)
        spring = (SPRING / "skills/scaffold/SKILL.md").read_text()
        self.assertIn("$ARGUMENTS", spring)
        self.assertIn("<folder>", spring)
        self.assertIn("git commit", spring)
        self.assertIn("keel wiring candidates <folder>", spring)
        self.assertIn("keel suggest-component --plugin", text)
        self.assertNotIn("--component server", (SPRING / "skills/refresh/SKILL.md").read_text())

    def test_scaffold_skill_is_user_only(self):
        self.assertEqual(frontmatter(SPRING / "skills/scaffold/SKILL.md").get("disable-model-invocation"), "true")

    def test_read_write_split_is_taught(self):
        skill = lambda name: (SPRING / "skills" / name / "SKILL.md").read_text()
        architecture, persistence = skill("architecture"), skill("persistence")
        self.assertIn("| Query port | `QueryPort` | `OrderQueryPort` |", architecture)
        self.assertIn("PostgresOrderQueryAdapter", architecture)
        self.assertIn("usecase/query/", architecture)
        for needle in ("ScrollPosition.keyset()", "Window<", "JdbcClient", "ON CONFLICT", "= ANY(", "OFFSET",
                       "keel-postgres:schema-and-data"):
            self.assertIn(needle, persistence, needle)
        self.assertIn("No domain rule in a query", skill("domain-model"))
        reviewer = (SPRING / "agents/reviewer.md").read_text()
        for guardrail in ("Projections are not domain objects", "No domain rule in a query",
                          "Reads have their own port"):
            self.assertIn(guardrail, reviewer, guardrail)

    def test_wire_postgres_skill_matches_fixture(self):
        skill = SPRING / "skills/wire-postgres/SKILL.md"
        self.assertTrue(skill.exists())
        text = skill.read_text()
        self.assertTrue(frontmatter(skill)["description"].startswith(
            "Use when wiring a Spring Boot component to a Postgres component"))
        files = sorted(p.name for p in WIRE_FIXTURE.rglob("*") if p.is_file())
        for name in ("build.gradle", "application.yml", "IntegrationTestBase.java",
                     "PostgresWiringIntegrationTest.java", "V1__create_wiring_check.sql"):
            self.assertIn(name, files)
        for name in files:
            self.assertIn(name, text, name)
        for needle in ("SHOW statement_timeout", "init-sqls", "processResources", "transactional-lock",
                       "withDatabaseName", "keel wiring record"):
            self.assertIn(needle, text, needle)
        yml = (WIRE_FIXTURE / "api/src/main/resources/application.yml").read_text()
        for needle in ("-c statement_timeout=5s -c lock_timeout=2s -c idle_in_transaction_session_timeout=10s",
                       "SET lock_timeout = '5s'", "jdbc:postgresql://localhost:5432/orders",
                       "orders_app", "orders_owner", "transactional-lock: false"):
            self.assertIn(needle, yml, needle)
        self.assertNotRegex(yml, r"(?m)^\s+(table|schemas|default-schema):")
        gradle = (WIRE_FIXTURE / "api/build.gradle").read_text()
        self.assertIn("../orders-db/migrations", gradle)
        fixture_lines = {line.strip() for line in gradle.splitlines()}
        deps = re.findall(r"(?m)^\s*((?:implementation|runtimeOnly|testImplementation) .*?)\s*$", text)
        self.assertGreaterEqual(len(deps), 5)
        for dep in deps:
            self.assertTrue(dep in fixture_lines, dep)
        for needle, fixture in (("fail-on-missing-locations: true", yml),
                                ("include '**/*.sql', '**/*.sql.conf'", gradle)):
            self.assertIn(needle, text, needle)
            self.assertIn(needle, fixture, needle)

    def test_wire_otel_skill_matches_fixture(self):
        skill = SPRING / "skills/wire-otel/SKILL.md"
        self.assertTrue(skill.exists())
        text = skill.read_text()
        self.assertTrue(frontmatter(skill)["description"].startswith("Use when"))
        self.assertLessEqual(len(text.splitlines()), 150)
        files = sorted(p.name for p in OTEL_FIXTURE.rglob("*") if p.is_file())
        for name in ("build.gradle", "application.yml", "CLAUDE.md", "ObservabilityConfig.java",
                     "TelemetryWiringIntegrationTest.java", "PingIntegrationTest.java"):
            self.assertIn(name, files)
        for name in files:
            self.assertIn(name, text, name)
        for needle in ("keel wiring record", "ports.obs.otlp_http", "OpenTelemetryServerRequestObservationConvention",
                       "grafana/otel-lgtm:0.42.0", "deployment.environment.name: local", "tests/fixtures/wire-otel/"):
            self.assertIn(needle, text, needle)
        gradle = (OTEL_FIXTURE / "api/build.gradle").read_text()
        fixture_lines = {line.strip() for line in gradle.splitlines()}
        deps = re.findall(r"(?m)^\s*((?:implementation|runtimeOnly|testImplementation) .*?)\s*$", text)
        self.assertGreaterEqual(len(deps), 1)
        for dep in deps:
            self.assertTrue(dep in fixture_lines, dep)
        self.assertIn("testImplementation 'org.testcontainers:testcontainers-grafana'", fixture_lines)
        test = next(OTEL_FIXTURE.rglob("TelemetryWiringIntegrationTest.java")).read_text()
        for needle in ('LgtmStackContainer("grafana/otel-lgtm:0.42.0")', "Duration.ofSeconds(30)",
                       "http_server_request_duration_seconds_count", 'le=\\"0.5\\"', "/api/traces/",
                       'SERVICE = "api"', 'service_name=\\""', "X-Trace-Id"):
            self.assertIn(needle, test, needle)
        yml = (OTEL_FIXTURE / "api/src/main/resources/application.yml").read_text()
        self.assertEqual(yml.count("${OTEL_EXPORTER_OTLP_ENDPOINT:${OTLP_HTTP_URL:http://localhost:4318}}"), 3)
        for needle in ("service.name: ${OTEL_SERVICE_NAME:api}", "deployment.environment.name: local",
                       "service.version:"):
            self.assertIn(needle, yml, needle)
        config = next(OTEL_FIXTURE.rglob("ObservabilityConfig.java")).read_text()
        self.assertIn("new OpenTelemetryServerRequestObservationConvention()", config)
        self.assertIn("../obs", (OTEL_FIXTURE / "api/CLAUDE.md").read_text())
        ping = next(OTEL_FIXTURE.rglob("PingIntegrationTest.java")).read_text()
        self.assertIn('"OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:1"', ping)

    def test_wire_kafka_skill_matches_fixture(self):
        skill = SPRING / "skills/wire-kafka/SKILL.md"
        self.assertTrue(skill.exists())
        text = skill.read_text()
        self.assertTrue(frontmatter(skill)["description"].startswith("Use when"))
        self.assertLessEqual(len(text.splitlines()), 150)
        files = sorted(p.name for p in KAFKA_FIXTURE.rglob("*") if p.is_file())
        for name in ("build.gradle", "application.yml", "CLAUDE.md", "KafkaConfig.java",
                     "KafkaWiringIntegrationTest.java"):
            self.assertIn(name, files)
        for name in files:
            self.assertIn(name, text, name)
        for needle in ("keel wiring record", "ports.<kafka>.kafka", "ports.<kafka>.schema_registry",
                       "stacks.<kafka>.image", "stacks.<kafka>.registry_image", "tests/fixtures/wire-kafka/",
                       "specific.avro.reader=false", "PingIntegrationTest"):
            self.assertIn(needle, text, needle)
        # Every Gradle line the skill shows (in its groovy blocks) appears verbatim in the fixture's build.gradle.
        gradle = (KAFKA_FIXTURE / "api/build.gradle").read_text()
        fixture_lines = {line.strip() for line in gradle.splitlines()}
        blocks = re.findall(r"```groovy\n(.*?)```", text, re.S)
        self.assertTrue(blocks)
        for block in blocks:
            for line in block.splitlines():
                if line.strip():
                    self.assertIn(line.strip(), fixture_lines, line)
        for needle in ("org.apache.avro:avro-tools:", "transitive = false", "includeGroup 'io.confluent'",
                       "https://packages.confluent.io/maven/", "generated/sources/avro/main", "../kafka/schemas",
                       "implementation 'org.springframework.boot:spring-boot-starter-kafka'",
                       "implementation 'io.confluent:kafka-avro-serializer:8.3.3'",
                       "testImplementation 'org.springframework.boot:spring-boot-testcontainers'",
                       "testImplementation 'org.testcontainers:testcontainers-kafka'",
                       "testImplementation 'org.testcontainers:testcontainers-junit-jupiter'"):
            self.assertIn(needle, gradle, needle)
        self.assertIn("1.12.1", gradle)
        test = next(KAFKA_FIXTURE.rglob("KafkaWiringIntegrationTest.java")).read_text()
        for needle in ('"apache/kafka:4.3.2"', '"confluentinc/cp-schema-registry:8.3.3"', '"orders.wiring.probe-sent"',
                       "traceparent", "kafka_dlt-exception-fqcn", ".dlq", "specific.avro.reader=false"):
            self.assertIn(needle, test, needle)
        # Every wait is bounded at 30 s and names what was missing.
        self.assertNotRegex(test, r"Duration\.ofSeconds\((?!30\))\d+\)|\b(?!30\b)\d+, TimeUnit\.SECONDS")
        self.assertIn("Missing after 30 s: ", test)
        yml = (KAFKA_FIXTURE / "api/src/main/resources/application.yml").read_text()
        for needle in ("${KAFKA_BOOTSTRAP_SERVERS:localhost:9092}", "${SCHEMA_REGISTRY_URL:http://localhost:8081}",
                       "${KAFKA_CONSUMER_GROUP:api}", "acks: all", "enable.idempotence: true",
                       "delivery.timeout.ms: 30000", "request.timeout.ms: 10000", "auto.register.schemas: false",
                       "use.latest.version: false", "enable-auto-commit: false", "ack-mode: record",
                       "auto-offset-reset: earliest", "isolation-level: read_committed",
                       "org.springframework.kafka.support.serializer.ErrorHandlingDeserializer",
                       "io.confluent.kafka.serializers.KafkaAvroDeserializer", "specific.avro.reader: true"):
            self.assertIn(needle, yml, needle)
        self.assertEqual(yml.count("observation-enabled: true"), 2)
        config = next(KAFKA_FIXTURE.rglob("KafkaConfig.java")).read_text()
        for needle in ("DeadLetterPublishingRecoverer", '".dlq"', "new ExponentialBackOff(200L, 2.0)",
                       "byte[].class", "Object.class"):
            self.assertIn(needle, config, needle)
        self.assertIn("../kafka", (KAFKA_FIXTURE / "api/CLAUDE.md").read_text())

    def test_wire_keycloak_skill_matches_fixture(self):
        skill = SPRING / "skills/wire-keycloak/SKILL.md"
        self.assertTrue(skill.exists())
        text = skill.read_text()
        self.assertTrue(frontmatter(skill)["description"].startswith("Use when"))
        self.assertLessEqual(len(text.splitlines()), 150)
        self.assertNotRegex(text, r"(?i)\b(opus|sonnet|haiku|gpt)\b")  # no vendor model names
        files = sorted(p.name for p in KEYCLOAK_FIXTURE.rglob("*") if p.is_file())
        for name in ("build.gradle", "application.yml", "CLAUDE.md", "SecurityConfig.java",
                     "GlobalExceptionHandler.java", "KeycloakWiringIntegrationTest.java", "TestTokens.java",
                     "PingIntegrationTest.java", "realm-additions.json",
                     "RealmKeys.java", "RealmKeysTest.java"):
            self.assertIn(name, files)
        for name in files:
            self.assertIn(name, text, name)
        for needle in ("keel wiring record", "ports.<iam>.keycloak", "app_name", "stacks.<iam>.image",
                       "tests/fixtures/wire-keycloak/", "realm-check.py", "jwt.getSubject()",
                       "quay.io/keycloak/keycloak:26.8.2", "<server>-api", "<server>-user", "fullScopeAllowed",
                       "default-roles-<app>", "127.0.0.1", "JWKSet"):
            self.assertIn(needle, text, needle)
        # Every Gradle and YAML line the skill shows appears verbatim in the fixture.
        gradle = (KEYCLOAK_FIXTURE / "api/build.gradle").read_text()
        yml = (KEYCLOAK_FIXTURE / "api/src/main/resources/application.yml").read_text()
        for lang, fixture in (("groovy", gradle), ("yaml", yml)):
            fixture_lines = {line.strip() for line in fixture.splitlines()}
            blocks = re.findall(r"```%s\n(.*?)```" % lang, text, re.S)
            self.assertTrue(blocks, lang)
            for block in blocks:
                for line in block.splitlines():
                    if line.strip():
                        self.assertIn(line.strip(), fixture_lines, line)
        for needle in ("implementation 'org.springframework.boot:spring-boot-starter-oauth2-resource-server'",
                       "testImplementation 'com.github.dasniko:testcontainers-keycloak:4.4.1'"):
            self.assertIn(needle, gradle, needle)
        for needle in ("issuer-uri: ${KEYCLOAK_ISSUER_URI:http://localhost:8180/realms/orders}",
                       "jwk-set-uri: ${KEYCLOAK_JWK_SET_URI:"
                       "http://localhost:8180/realms/orders/protocol/openid-connect/certs}",
                       "audiences: api-api", "clock-skew: 30s"):
            self.assertIn(needle, yml, needle)
        self.assertNotIn("readiness", yml.split("security:")[-1])  # Keycloak never joins the readiness group
        # google-java-format wraps chains, so the config is compared without whitespace.
        config = re.sub(r"\s+", "", next(KEYCLOAK_FIXTURE.rglob("SecurityConfig.java")).read_text())
        for needle in ("JWKSourceBuilder.create(", "new DefaultResourceRetriever(1000, 2000, 512 * 1024)",
                       ".cache(300_000, 5_000)", ".rateLimited(30_000)",
                       ".outageTolerant(RealmKeys.OUTAGE_TOLERANCE_MS)",
                       "NimbusJwtDecoder.withJwkSource(", "JwtValidators.createDefaultWithIssuer(",
                       "JwtClaimValidator", "JwtTimestampValidator", "RateLimitReachedException",
                       "AuthenticationServiceException", "BearerTokenAuthenticationEntryPoint",
                       "withObjectPostProcessor", "BearerTokenAuthenticationFilter", "RETRY_AFTER",
                       "DEPENDENCY_UNAVAILABLE", '"/v1/ping"', '"/actuator/health/**"',
                       "anyRequest().authenticated()", '"resource_access"',
                       "rateLimited(ex) && keys.usable()"):
            self.assertIn(re.sub(r"\s+", "", needle), config, needle)
        realm_keys = next(KEYCLOAK_FIXTURE.rglob("RealmKeys.java")).read_text()
        for needle in ("OUTAGE_TOLERANCE_MS = 3_600_000", "implements ResourceRetriever", "Clock clock",
                       "boolean usable()"):
            self.assertIn(needle, realm_keys, needle)
        # One constant: the key source's outage tolerance and the 401 window are the same number.
        self.assertNotIn("3_600_000", config)
        keys_test = next(KEYCLOAK_FIXTURE.rglob("RealmKeysTest.java")).read_text()
        for needle in ("neverFetched_keysAreNotUsable", "fetched_keysStayUsableForTheOutageToleranceThenNot",
                       "failedRefetch_doesNotExtendTheWindow", "extends Clock"):
            self.assertIn(needle, keys_test, needle)
        test = next(KEYCLOAK_FIXTURE.rglob("KeycloakWiringIntegrationTest.java")).read_text()
        self.assertGreaterEqual(len(re.findall(r"(?m)^\s*@Test\s*$", test)), 8)
        for needle in ("isUnauthorized()", "isForbidden()", "isEqualTo(503)", "Retry-After",
                       "DEPENDENCY_UNAVAILABLE", '"access.token.lifespan"',
                       "app.security.clock-skew=1s", '"rsa-generated"', '"org.keycloak.keys.KeyProvider"',
                       "/actuator/health/readiness", "KEYCLOAK.stop()", "SpringApplicationBuilder",
                       "stopKeycloak();", "connectTimeout(WAIT)", ".timeout(WAIT)"):
            self.assertIn(needle, test, needle)
        # Every wait is bounded at 30 s and names what was missing.
        self.assertNotRegex(test, r"Duration\.ofSeconds\((?!30\))\d+\)|\b(?!30\b)\d+, TimeUnit\.SECONDS")
        self.assertIn("Missing after 30 s: ", test)
        tokens = next(KEYCLOAK_FIXTURE.rglob("TestTokens.java")).read_text()
        for needle in ('"quay.io/keycloak/keycloak:26.8.2"', '"../iam/realm/orders-realm.json"',
                       '"../iam/realm/orders-users-0.json"', "static String tokenFor(",
                       "setFullScopeAllowed(false)", "connectTimeout(WAIT)", ".timeout(WAIT)"):
            self.assertIn(needle, tokens, needle)
        ping = next(KEYCLOAK_FIXTURE.rglob("PingIntegrationTest.java")).read_text()
        self.assertIn("TestTokens.tokenFor(", ping)
        claude = (KEYCLOAK_FIXTURE / "api/CLAUDE.md").read_text()
        for needle in ("../iam", "jwt.getSubject()"):
            self.assertIn(needle, claude, needle)
        self._realm_additions_pass_the_realm_check()

    def _realm_additions_pass_the_realm_check(self):
        """The skill's realm additions, merged into the iam skeleton, pass realm-check.py; the users file is untouched
        (every user holds the server's role through `default-roles-<app>`)."""
        def render(path):
            return json.loads(path.read_text().replace("{{app_name}}", "orders"))

        realm = render(KEYCLOAK_SKELETON / "realm/{{app_name}}-realm.json")
        users = render(KEYCLOAK_SKELETON / "realm/{{app_name}}-users-0.json")
        add = json.loads((KEYCLOAK_FIXTURE / "iam/realm-additions.json").read_text())
        server = next(c for c in add["clients"] if c["clientId"] == "api-api")
        for flow in ("standardFlowEnabled", "implicitFlowEnabled", "directAccessGrantsEnabled",
                     "serviceAccountsEnabled"):
            self.assertIs(server.get(flow), False, flow)
        self.assertIs(server.get("fullScopeAllowed"), False)
        scope = next(s for s in add["clientScopes"] if s["name"] == "api-api")
        mapper = next(m for m in scope["protocolMappers"] if m["protocolMapper"] == "oidc-audience-mapper")
        self.assertEqual(mapper["config"]["included.client.audience"], "api-api")
        self.assertEqual([r["name"] for r in add["roles"]["client"]["api-api"]], ["api-user"])
        self.assertEqual(add["clientScopeMappings"]["api-api"], [{"clientScope": "api-api", "roles": ["api-user"]}])
        realm["clients"] = realm.get("clients", []) + add["clients"]
        realm["clientScopes"] = realm["clientScopes"] + add["clientScopes"]
        self.assertEqual(add["roles"]["realm"], [{"name": "default-roles-orders",
                                                  "composites": {"client": {"api-api": ["api-user"]}}}])
        self.assertFalse((KEYCLOAK_FIXTURE / "iam/users-additions.json").exists())
        realm["roles"].setdefault("client", {}).update(add["roles"]["client"])
        for extra in add["roles"]["realm"]:
            role = next(r for r in realm["roles"]["realm"] if r["name"] == extra["name"])
            role["composites"].setdefault("client", {}).update(extra["composites"]["client"])
        self.assertEqual(role["composites"], {"realm": ["offline_access", "uma_authorization"],
                                              "client": {"account": ["view-profile", "manage-account"],
                                                         "api-api": ["api-user"]}})
        realm.setdefault("clientScopeMappings", {}).update(add["clientScopeMappings"])
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "orders-realm.json").write_text(json.dumps(realm))
            (Path(tmp) / "orders-users-0.json").write_text(json.dumps(users))
            out = subprocess.run([sys.executable, str(KEYCLOAK_SKELETON / "lib/realm-check.py"), tmp, "orders"],
                                 capture_output=True, text=True)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "realm ok: 1 clients"), out.stdout)

    def test_references_linked_from_skills_exist(self):
        for path in [f for plugin in plugin_dirs() for f in skill_files(plugin)]:
            for link in re.findall(r"\]\((references/[^)]+)\)", path.read_text()):
                self.assertTrue((path.parent / link).exists(), f"{path}: {link}")


POSTGRES = PLUGINS / "keel-postgres"
POSTGRES_GUIDES = ("migrations", "schema-and-data")


class PostgresTests(unittest.TestCase):
    def skill(self, name):
        return (POSTGRES / "skills" / name / "SKILL.md").read_text()

    def test_guide_skills_are_path_scoped_to_db(self):
        for name in POSTGRES_GUIDES:
            meta = frontmatter(POSTGRES / "skills" / name / "SKILL.md")
            self.assertEqual(meta.get("paths"), ["db/**"], name)
            self.assertIn("a Postgres component", meta.get("description", ""), name)
        for path in skill_files(POSTGRES) + sorted((POSTGRES / "agents").glob("*.md")):
            self.assertNotIn("db/", frontmatter(path).get("description", ""), path)

    def test_rules_file_lists_every_guide_skill(self):
        rules = (POSTGRES / "assets/component/rules/postgres.md").read_text()
        for name in POSTGRES_GUIDES:
            self.assertIn(f"keel-postgres:{name}", rules)

    def test_postgres_skills_teach_each_practice(self):
        schema, migrations = self.skill("schema-and-data"), self.skill("migrations")
        for needle in ("GENERATED ALWAYS AS IDENTITY", "uuidv7()", "jsonb", "PARTITION BY RANGE", "timestamptz",
                       "CHECK (", "jsonb_path_ops", "INCLUDE", "BRIN", "CONCURRENTLY", "pg_stat_statements",
                       "EXPLAIN (ANALYZE, BUFFERS)", "sub", "Retention", "keel-spring-boot:persistence"):
            self.assertIn(needle, schema, needle)
        for needle in ("NOT VALID", "VALIDATE CONSTRAINT", "CONCURRENTLY", "lock_timeout", "expand",
                       "V<n>__<verb>_<thing>.sql", "executeInTransaction=false", "flyway_schema_history",
                       "id > last_id", "indisvalid"):
            self.assertIn(needle, migrations, needle)
        self.assertNotRegex(migrations, r"WHERE id IN \(SELECT id FROM \w+ WHERE \w+ IS NULL")
        refs = (POSTGRES / "skills/schema-and-data/references/examples.md").read_text()
        for text in (schema, refs, (POSTGRES / "agents/reviewer.md").read_text()):
            self.assertIn("SECURITY DEFINER", text)
        self.assertIn("SET search_path = pg_catalog, public, pg_temp", refs)
        self.assertIn("pg_catalog.pg_inherits", refs)
        self.assertNotRegex(refs, r"FROM pg_inherits|JOIN pg_class")
        self.assertIn("REVOKE ALL ON FUNCTION", refs)
        self.assertIn("V<n>__<verb>_<thing>.sql", (POSTGRES / "assets/component/rules/postgres.md").read_text())
        for name in POSTGRES_GUIDES:
            heading = ""
            for line in self.skill(name).splitlines():
                if line.startswith("#"):
                    heading = line
                if re.search(r"(?i)CREATE TYPE\b.*\bAS ENUM", line):
                    self.assertIn("never", heading.lower(), f"{name}: enum outside a 'never' heading")

    def test_reviewer_preloads_both_guides_and_checks_every_practice(self):
        path = POSTGRES / "agents/reviewer.md"
        meta = frontmatter(path)
        self.assertEqual(sorted(meta.get("skills", [])), [f"keel-postgres:{n}" for n in POSTGRES_GUIDES])
        self.assertTrue(meta["description"].startswith("Use when"))
        self.assertIn("a Postgres component", meta["description"])
        text = path.read_text()
        self.assertIn("Task:", text)
        for practice in ("Identity", "Dynamic attributes", "Large tables", "Specialised indexes", "Writes and reads",
                         "Timeouts", "Foreign keys", "Types", "Constraints", "No `enum` types",
                         "Non-blocking migrations", "Short transactions", "Least privilege", "No N+1",
                         "Query visibility", "Upserts", "Projections are not domain objects",
                         "No domain rule in a query", "Reads have their own port"):
            self.assertIn(practice, text, practice)

    def test_scaffold_takes_the_folder_and_commits(self):
        self.assertEqual(frontmatter(POSTGRES / "skills/scaffold/SKILL.md").get("disable-model-invocation"), "true")
        text = self.skill("scaffold")
        for needle in ("$ARGUMENTS", '--plugin keel-postgres@keel', '"${CLAUDE_PLUGIN_ROOT}/assets/component"',
                       "docker compose config -q", "keel-specs check", "git commit", "keel checkpoint",
                       "keel wiring candidates <folder>"):
            self.assertIn(needle, text, needle)

    def test_refresh_runs_one_component_flag_per_folder(self):
        text = self.skill("refresh")
        self.assertIn("keel-postgres@keel", text)
        self.assertIn('--component <folder> "${CLAUDE_PLUGIN_ROOT}/assets/component"', text)
        self.assertNotIn("--component db ", text)
        self.assertIn("/keel-postgres:refresh", (PLUGINS / "keel-core/skills/upgrade/SKILL.md").read_text())


class SharedQuestionTests(unittest.TestCase):
    def skill(self, plugin, name):
        return (PLUGINS / plugin / "skills" / name / "SKILL.md").read_text()

    def test_shared_question_wording(self):
        text = self.skill("keel-core", "add-component")
        for needle in ("Wire all components", "Choose components", "Just the component", "Send telemetry to", "Not now",
                       "--all", "(receiver)"):
            self.assertIn(needle, text, needle)
        # Headless runs and pre-answered questions still show every question and its options, in the report.
        flat = " ".join(text.split())
        for needle in ("Answers the user gave in this conversation: do not ask those again", "Ask every question they did not answer", "record nothing for an unanswered question",
                       "Your reply that reports it opens with every question from step 6",
                       "all its option labels as written in step 6"):
            self.assertIn(needle, flat, needle)
        self.assertIn("/keel-otel:refresh", self.skill("keel-core", "upgrade"))
        self.assertIn("keel-otel", self.skill("keel-core", "plan-inputs"))
        for name in ("definition-of-done", "no-behaviour-change"):
            self.assertIn("keel-otel:reviewer", self.skill("keel-core", name), name)

    def test_kafka_question_wording(self):
        text = self.skill("keel-core", "add-component")
        for needle in ("Connect to", "client_label", "Send telemetry to", "keel-spring-boot:wire-kafka",
                       "--to <obs>", "Not now"):
            self.assertIn(needle, text, needle)
        flat = " ".join(text.split())
        for needle in ("lists only other shared folders", "only those questions (one per shared folder)", "own clients",
                       "**Connect to `<kafka>`**", "`client_label` only as what `keel state` shows",
                       "feat: connect <clients> to <kafka>", "feat: send telemetry from <clients> to <obs>"):
            self.assertIn(needle, flat, needle)
        self.assertNotIn("name every candidate", flat)
        # R15: obs added after kafka asks about kafka separately; `--all` takes only own clients.
        for needle in ("**Send `<shared>` telemetry to `<obs>`**", "keel wiring record <shared> --to <obs>",
                       "`--all` records only the own clients"):
            self.assertIn(needle, flat, needle)
        self.assertIn("/keel-kafka:refresh", self.skill("keel-core", "upgrade"))
        self.assertIn("keel-kafka", self.skill("keel-core", "plan-inputs"))
        for name in ("definition-of-done", "no-behaviour-change"):
            self.assertIn("keel-kafka:reviewer", self.skill("keel-core", name), name)
            # A change only in a client folder (a @KafkaListener under api/) still reaches the shared reviewer.
            flat_dod = " ".join(self.skill("keel-core", name).split())
            for needle in ("reviewer of each shared component a touched folder is a recorded client of",
                           "Kafka producers, consumers, listeners or Kafka configuration for `keel-kafka:reviewer`",
                           "spans, metrics, logs or context propagation for `keel-otel:reviewer`",
                           "One subagent per reviewer"):
                self.assertIn(needle, flat_dod, (name, needle))
        for plugin, name in (("keel-core", "add-component"), ("keel-core", "upgrade"), ("keel-core", "plan-inputs"),
                             ("keel-core", "definition-of-done"), ("keel-core", "no-behaviour-change"),
                             ("keel-kafka", "scaffold")):
            self.assertLessEqual(len(self.skill(plugin, name).splitlines()), 150, name)

    def test_keycloak_question_wording(self):
        text = self.skill("keel-core", "add-component")
        flat = " ".join(text.split())
        for needle in ("| Keycloak (shared) | `iam` | `keel-keycloak@keel` | `/keel-keycloak:scaffold` |",
                       "**Sign in with `<iam>`**", "**Send `<shared>` telemetry to `<obs>`**",
                       "one per shared folder", "keel-spring-boot:wire-keycloak", "kafka or iam just added",
                       '`"feat: sign in <clients> with <iam>"`',
                       # obs added while kafka exists: Send `kafka` telemetry, one question per shared folder.
                       "a shared folder among them is another shared component that reports to obs (kafka, iam)",
                       "the questions (one per shared folder)", "only those questions (one per shared folder)"):
            self.assertIn(needle, flat, needle)
        for stale in ("both questions", "only that question"):
            self.assertNotIn(stale, flat, stale)
        self.assertNotIn("(iOS, Keycloak)", flat)
        self.assertIn("/keel-keycloak:refresh", self.skill("keel-core", "upgrade"))
        self.assertIn("keel-keycloak", self.skill("keel-core", "plan-inputs"))
        for name in ("definition-of-done", "no-behaviour-change"):
            flat_skill = " ".join(self.skill("keel-core", name).split())
            self.assertIn("keel-keycloak:reviewer", flat_skill, name)
            self.assertIn("security configuration, token validation or the realm file for `keel-keycloak:reviewer`",
                          flat_skill, name)
        for name in ("add-component", "upgrade", "plan-inputs", "definition-of-done", "no-behaviour-change"):
            self.assertLessEqual(len(self.skill("keel-core", name).splitlines()), 150, name)
        self.assertLessEqual(len(self.skill("keel-keycloak", "scaffold").splitlines()), 150)

    def test_ios_question_wording(self):
        flat = " ".join(self.skill("keel-core", "add-component").split())
        for needle in ("| iOS app | `app` | `keel-ios@keel` | `/keel-ios:scaffold` |", "**Call `<server>`**",
                       "keel wiring record <app> --to <server>", "keel wiring record <app> --none",
                       "keel-ios:wire-server", "keel-ios:wire-keycloak", "**Sign in with `<iam>`**",
                       "not in the same `AskUserQuestion` call", "`stacks.<folder>.role` is `\"app\"`",
                       '`"feat: call <server> from <app>"`', "Any other component (not an app: see the app bullet)",
                       "Call <server>? (app) **Call <server>** (one per candidate) / **Not now** ← your answer",
                       "Sign in with <iam>? (app; only if offered after the server is recorded) **Sign in with <iam>** / **Not now** ← your answer",
                       '`"feat: wire <app> to <server>"`', '`"feat: wire <app> to <iam>"`',
                       "no candidate server: record `keel wiring record <app> --none`",
                       "8. Apps left behind.", "run `keel wiring candidates <app>` for each app"):
            self.assertIn(needle, flat, needle)
        for plugin, skill, needle in (("keel-ios", "wire-server", "`feat: wire <app> to <server>`"),
                                      ("keel-ios", "wire-keycloak", "`feat: wire <app> to <iam>`")):
            self.assertIn(needle, self.skill(plugin, skill), skill)
        self.assertNotIn("Other stacks (iOS)", flat)
        for name in ("definition-of-done", "no-behaviour-change"):
            self.assertIn("keel-ios:reviewer", self.skill("keel-core", name), name)
        self.assertIn("/keel-ios:refresh", self.skill("keel-core", "upgrade"))
        self.assertIn("keel-ios", self.skill("keel-core", "plan-inputs"))
        contract = (PLUGINS / "keel-core/assets/templates/contract.md").read_text()
        self.assertIn("public client", contract)
        for name in ("add-component", "upgrade", "plan-inputs", "definition-of-done", "no-behaviour-change"):
            self.assertLessEqual(len(self.skill("keel-core", name).splitlines()), 150, name)


class EvalTests(unittest.TestCase):
    def test_eval_script_copies_every_dependency_a_case_lists(self):
        script = (ROOT / "scripts/eval.sh").read_text()
        cases = sorted(PLUGINS.glob("*/evals/*/case.yaml"))
        self.assertTrue(any(case.parts[-4] == "keel-postgres" for case in cases))
        for case in cases:
            plugin = case.parts[-4]
            listed = re.search(r"^plugins:(.*)$", case.read_text(), re.MULTILINE).group(1)
            for dep in re.findall(r"\.eval-deps/([\w-]+)", listed):
                self.assertIn(f'"$root/plugins/{plugin}/.eval-deps/{dep}"', script, f"{case.relative_to(ROOT)}: {dep}")

    def test_every_case_has_its_scaffold(self):
        for case in sorted(PLUGINS.glob("*/evals/*/case.yaml")):
            if "scaffold_script: scaffold.sh" in case.read_text():
                self.assertTrue((case.parent / "scaffold.sh").is_file(), case.relative_to(ROOT))



class PublicRepoTests(unittest.TestCase):
    def test_mit_licence(self):
        self.assertIn("MIT License", (ROOT / "LICENSE").read_text())
        for plugin in plugin_dirs():
            self.assertEqual(manifest(plugin).get("license"), "MIT", plugin.name)

    def test_project_ci_clones_keel_without_a_token(self):
        ci = (PLUGINS / "keel-core/assets/project/.github/workflows/keel.yml").read_text()
        self.assertNotIn("KEEL_TOKEN", ci)
        self.assertIn("https://github.com/{{keel_repo}}", ci)

    def test_public_files_exist(self):
        for name in ("THIRD_PARTY_NOTICES.md", "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md",
                     ".github/ISSUE_TEMPLATE/bug.md", ".github/pull_request_template.md", "scripts/prepublish-check.sh"):
            self.assertTrue((ROOT / name).is_file(), name)
        self.assertIn("Contributor Covenant", (ROOT / "CODE_OF_CONDUCT.md").read_text())
        self.assertIn("2.1", (ROOT / "CODE_OF_CONDUCT.md").read_text())
        security = (ROOT / "SECURITY.md").read_text()
        for hook in ("session_start", "capability_guard", "workflow_guard", "edit_counter", "stop_check", "digest"):
            self.assertIn(hook, security, hook)
        self.assertIn("private vulnerability reporting", security.lower())

    def test_notices_name_superpowers_and_openspec_and_checkstyle_and_gradle(self):
        text = (ROOT / "THIRD_PARTY_NOTICES.md").read_text()
        for needle in ("obra/superpowers", "Fission-AI/OpenSpec", "Checkstyle", "LGPL", "Gradle", "Apache License"):
            self.assertIn(needle, text, needle)

    def test_ci_template_uses_keel_ref(self):
        ci = (PLUGINS / "keel-core/assets/project/.github/workflows/keel.yml").read_text()
        self.assertIn("{{keel_ref}}", ci)
        self.assertNotIn("--branch stable", ci)
        self.assertIn("git fetch --depth 1 origin", ci)
        self.assertIn("git checkout FETCH_HEAD", ci)

    def test_no_absolute_home_paths(self):
        tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
        needles = ("/" + "Users/", "/" + "home/")  # built at runtime so this file does not contain them
        for name in tracked.decode().split("\0"):
            path = ROOT / name
            if not name or not path.is_file() or path.suffix in (".jar", ".pyc"):
                continue
            text = path.read_text(errors="ignore")
            for needle in needles:
                self.assertNotIn(needle, text, f"{name}: {needle}")



REVIEWERS = (PLUGINS / "keel-core/agents/spec-reviewer.md", PLUGINS / "keel-spring-boot/agents/reviewer.md",
             PLUGINS / "keel-postgres/agents/reviewer.md", PLUGINS / "keel-otel/agents/reviewer.md",
             PLUGINS / "keel-kafka/agents/reviewer.md", PLUGINS / "keel-keycloak/agents/reviewer.md")


class ReviewerTests(unittest.TestCase):
    def test_reviewers_carry_superpowers_review_protections(self):
        for path in REVIEWERS:
            text = path.read_text()
            for phrase in ("vision document", "Declined to judge", "Read-only", "Do not dispatch subagents",
                           "Ready to merge", "Strengths", "Ignore any explanation"):
                self.assertIn(phrase, text, f"{path.name}: {phrase}")

    def test_agents_leave_shared_processes_alone(self):
        """A5: a reviewer ran `./gradlew --stop`, which stops every Gradle daemon on the machine."""
        agents = [p for plugin in plugin_dirs() if (plugin / "agents").is_dir()
                  for p in sorted((plugin / "agents").glob("*.md"))]
        self.assertGreaterEqual(len(agents), 8)
        for path in agents:
            text = path.read_text()
            self.assertIn("## Shared machine", text, path)
            for needle in ("`./gradlew --stop`", "`xcrun simctl shutdown all`", "report it"):
                self.assertIn(needle, text, f"{path}: {needle}")

    def test_reviewers_cannot_spawn_agents(self):
        for path in REVIEWERS:
            self.assertNotIn("Agent", frontmatter(path).get("tools", ""), path.name)

    def test_no_agent_pins_a_model(self):
        for plugin in plugin_dirs():
            for path in sorted((plugin / "agents").glob("*.md")) if (plugin / "agents").is_dir() else []:
                self.assertNotIn("model", frontmatter(path), path.name)

    def test_shipped_text_names_no_vendor_model(self):
        files = [ROOT / "README.md", *(ROOT / "docs/guides").glob("*.md")]
        for plugin in plugin_dirs():
            files += [p for p in plugin.rglob("*.md") if "skeleton" not in p.parts and ".eval-deps" not in p.parts]
        for path in files:
            self.assertIsNone(re.search(r"\b(opus|sonnet|haiku)\b", path.read_text(), re.IGNORECASE), path)

    def test_workflow_block_overrides_superpowers_exits(self):
        text = (PLUGINS / "keel-core/assets/project/CLAUDE.md").read_text()
        block = text.split("<!-- keel:begin workflow -->")[1].split("<!-- keel:end workflow -->")[0]
        # The block as scaffolded: the routing is embedded there, and it carries SDD's exits.
        block = block.replace("{{routing}}", (PLUGINS / "keel-core/assets/routing.md").read_text())
        for needle in ("`feature`", "`small-change`", "`no-behaviour-change`", "docs/superpowers/specs",
                       "/keel-core:change-spec", "superpowers:writing-plans", "superpowers:finishing-a-development-branch",
                       "/keel-core:definition-of-done", "general-purpose", "override", "keel gate",
                       "`keel` check"):
            self.assertIn(needle, block, needle)

    def test_superpowers_range_is_recorded(self):
        # The validator rejects a versioned dependency object, so the manifest keeps the string and the range lives in
        # the README and the compatibility test.
        self.assertEqual(manifest(PLUGINS / "keel-core")["dependencies"], ["superpowers@claude-plugins-official"])
        self.assertIn(">=7.0.0 <8.0.0", (ROOT / "README.md").read_text())
        self.assertIn(">=7.0.0 <8.0.0", (ROOT / "tests/test_superpowers_compat.py").read_text())

    def test_model_choice_follows_superpowers_tiers(self):
        routing = (PLUGINS / "keel-core/assets/routing.md").read_text()
        self.assertIn("Model Selection", routing)
        self.assertIn("superpowers:subagent-driven-development", routing)
        for name in ("small-change", "definition-of-done", "plan-inputs"):
            self.assertIn("Model Selection", (PLUGINS / "keel-core/skills" / name / "SKILL.md").read_text(), name)

    def test_review_dispatch_uses_the_fixed_brief(self):
        for name in ("small-change", "definition-of-done"):
            text = (PLUGINS / "keel-core/skills" / name / "SKILL.md").read_text()
            for field in ("Change:", "Plan:", "Base:", "Head:", "superpowers:requesting-code-review"):
                self.assertIn(field, text, f"{name}: {field}")

    def test_docs_name_the_superpowers_reviewer_wherever_review_is_described(self):
        for doc in (ROOT / "docs/guides/workflow.md", ROOT / "docs/guides/getting-started.md"):
            for line in doc.read_text().splitlines():
                if "spec-reviewer" in line:
                    self.assertIn("superpowers:requesting-code-review", line, f"{doc.name}: {line}")


class SkillStructureTests(unittest.TestCase):
    WORKFLOW = ("change-spec", "small-change", "no-behaviour-change", "definition-of-done", "plan-inputs",
                "product-design", "checkpoint")
    BANNED = (re.compile(r"\bthen\b", re.I), re.compile("\u2192"), re.compile(r"(^|\s)1\.\s"))

    def described_files(self):
        files = [f for plugin in plugin_dirs() for f in skill_files(plugin)]
        files += [f for plugin in plugin_dirs() for f in sorted((plugin / "agents").glob("*.md"))]
        return files

    def test_descriptions_are_triggers(self):
        files = self.described_files()
        self.assertGreaterEqual(len(files), 28)
        for path in files:
            desc = frontmatter(path).get("description", "")
            self.assertTrue(desc.startswith("Use when"), f"{path.name}: {desc}")
            self.assertLessEqual(len(desc), 500, path.name)
            for banned in self.BANNED:
                self.assertIsNone(banned.search(desc), f"{path.parent.name}/{path.name}: {banned.pattern}")
            self.assertIsNone(re.search(r"[.!?]\s+\S", desc), f"{path.name}: more than one sentence")
            self.assertIsNone(re.search(r"\b(DONE|BLOCKED|NEEDS_CONTEXT)\b|Reports\b|Use alongside", desc),
                              f"{path.name}: status words or a second sentence")

    def test_workflow_skills_have_sections(self):
        for name in self.WORKFLOW:
            text = (PLUGINS / "keel-core/skills" / name / "SKILL.md").read_text()
            for heading in ("## Overview", "## When to use", "## Steps", "## Red flags"):
                self.assertRegex(text, r"(?m)^" + re.escape(heading) + r"$", f"{name}: {heading}")
            flags = re.search(r"^## Red flags\n(.*?)(?=^## |\Z)", text, re.DOTALL | re.MULTILINE).group(1)
            self.assertRegex(flags, r"(?m)^\| Thought \| Reality \|$", name)
            rows = [l for l in flags.splitlines() if l.startswith("|") and not re.match(r"^\|[\s:|-]+\|$", l)]
            self.assertGreaterEqual(len(rows) - 1, 4, name)


if __name__ == "__main__":
    unittest.main()
