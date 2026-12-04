---
name: scaffold
description: Use when the user runs /keel-core:add-component to create the Spring Boot server/ component in a Keel project.
disable-model-invocation: true
---

# Scaffold the Spring Boot server

1. Confirm the project root has `.keel/project.json` and no `server/` folder.
2. Run:
   `keel add-component server --plugin keel-spring-boot@keel --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"`
3. Run the gate in the background and read the result: `(cd server && ./gradlew check)` → `BUILD SUCCESSFUL`
   (Java 25 required; the skeleton needs no Docker until a database component is added).
4. Run `keel-specs check` from the project root → OK.
5. Commit: `git add -A && git commit -m "feat: add server component"`.
6. `keel checkpoint --phase "product design" --step "server added" --next "<next component or first feature>" --note "Scaffolded server/ with keel-spring-boot; gate green."`
