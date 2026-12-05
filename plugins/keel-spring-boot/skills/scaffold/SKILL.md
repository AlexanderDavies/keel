---
name: scaffold
description: Use when the user runs /keel-core:add-component to create the Spring Boot component in a Keel project.
disable-model-invocation: true
---

# Scaffold the Spring Boot server

`$ARGUMENTS` is the component's folder. When it is empty, run
`keel suggest-component --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"` and use what it prints (`server` unless
that is taken). Call it `<folder>` below.

1. Confirm the project root has `.keel/project.json` and no `<folder>` file or folder.
2. Run:
   `keel add-component "<folder>" --plugin keel-spring-boot@keel --assets "${CLAUDE_PLUGIN_ROOT}/assets/component"`
3. Run the gate in the background and read the result: `(cd "<folder>" && ./gradlew check)` → `BUILD SUCCESSFUL`
   (Java 25 required; the skeleton needs no Docker until a database component is wired).
4. Run `keel-specs check` from the project root → OK.
5. Commit: `git add -A && git commit -m "feat: add <folder> component"`.
6. `keel checkpoint --phase "product design" --step "<folder> added" --next "<next component or first feature>" --note "Scaffolded <folder>/ with keel-spring-boot; gate green."`
7. Run alone (not from `/keel-core:add-component`): if `keel wiring candidates <folder>` lists partners, offer the
   wiring question as in `/keel-core:add-component`; otherwise stop.
