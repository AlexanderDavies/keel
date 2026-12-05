package com.example.orders;

import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.MountableFile;

/**
 * One Postgres per test run, the image and database recorded for orders-db. Its initdb scripts
 * create the roles once, as in local development; the server connects as the app role and Flyway as
 * the owner.
 */
public abstract class IntegrationTestBase {

  static final PostgreSQLContainer POSTGRES =
      new PostgreSQLContainer("postgres:18.7")
          .withDatabaseName("orders")
          .withUsername("postgres")
          .withPassword("local-only-postgres")
          .withCopyFileToContainer(
              MountableFile.forHostPath("../orders-db/initdb"), "/docker-entrypoint-initdb.d");

  static {
    POSTGRES.start();
  }

  @DynamicPropertySource
  static void postgres(DynamicPropertyRegistry registry) {
    registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
    registry.add("spring.datasource.username", () -> "orders_app");
    registry.add("spring.datasource.password", () -> "local-only-app");
    registry.add("spring.flyway.user", () -> "orders_owner");
    registry.add("spring.flyway.password", () -> "local-only-owner");
  }
}
