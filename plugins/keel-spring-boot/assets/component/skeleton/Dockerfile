# Build: ./gradlew clean bootJar ; then docker build -t {{component}}:$(git rev-parse --short=12 HEAD) .
# (keel-spring-boot:tooling-and-release §20.1). The plain jar is disabled, so build/libs holds only the boot jar,
# packed from the classes `./gradlew check` tested. The base image is pinned by version and digest; bump both together.

# Stage 1: split the boot jar into Boot's layers, least to most often changed.
FROM eclipse-temurin:25.0.5.1_2-jre@sha256:daac5882d913911e9e6a8636545b89fa774963a97a2f18f57825d288246ff15a AS layers
WORKDIR /build
COPY build/libs/*.jar application.jar
RUN java -Djarmode=tools -jar application.jar extract --layers --destination extracted

# Stage 2: the runtime image, as a non-root user. Each Boot layer is its own image layer, so a code change rebuilds
# only the last one.
FROM eclipse-temurin:25.0.5.1_2-jre@sha256:daac5882d913911e9e6a8636545b89fa774963a97a2f18f57825d288246ff15a
RUN useradd --system --uid 1001 --no-create-home app
WORKDIR /app
COPY --from=layers /build/extracted/dependencies/ ./
COPY --from=layers /build/extracted/spring-boot-loader/ ./
COPY --from=layers /build/extracted/snapshot-dependencies/ ./
COPY --from=layers /build/extracted/application/ ./
USER 1001
EXPOSE {{port_http}}
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=75", "-XX:+ExitOnOutOfMemoryError", "-jar", "/app/application.jar"]
