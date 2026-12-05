package com.example.orders;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.simple.JdbcClient;

/** The server reaches orders-db as the app role, after Flyway migrated it as the owner. */
@SpringBootTest(properties = "OTLP_HTTP_URL=http://localhost:1")
class PostgresWiringIntegrationTest extends IntegrationTestBase {

  @Autowired JdbcClient jdbc;

  private boolean tableExists(String name) {
    return jdbc.sql("SELECT to_regclass(:name) IS NOT NULL")
        .param("name", "public." + name)
        .query(Boolean.class)
        .single();
  }

  @Test
  void startup_migratesTheDatabase_historyAndFirstTableExist() {
    assertThat(tableExists("flyway_schema_history")).isTrue();
    assertThat(tableExists("wiring_check")).isTrue();
    assertThat(
            jdbc.sql("SELECT tableowner FROM pg_tables WHERE tablename = 'wiring_check'")
                .query(String.class)
                .single())
        .isEqualTo("orders_owner");
  }

  @Test
  void appConnection_showStatementTimeout_returnsTheRecordedTimeout() {
    assertThat(jdbc.sql("SHOW statement_timeout").query(String.class).single()).isEqualTo("5s");
    assertThat(jdbc.sql("SHOW lock_timeout").query(String.class).single()).isEqualTo("2s");
    assertThat(jdbc.sql("SHOW idle_in_transaction_session_timeout").query(String.class).single())
        .isEqualTo("10s");
  }

  @Test
  void appRole_createTable_isDenied() {
    assertThat(jdbc.sql("SELECT current_user").query(String.class).single())
        .isEqualTo("orders_app");
    assertThatThrownBy(() -> jdbc.sql("CREATE TABLE not_allowed (id bigint)").update())
        .rootCause()
        .hasMessageContaining("permission denied for schema public");
  }
}
