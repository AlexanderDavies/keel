# Third-party notices

Keel is MIT licensed (see `LICENSE`). It builds on, adapts, or ships the following. Each entry says what is taken and
how.

## Superpowers (obra/superpowers) — MIT

- Source: https://github.com/obra/superpowers, Copyright (c) 2025 Jesse Vincent, MIT License.
- Keel depends on it (`keel-core` declares `superpowers@claude-plugins-official`) and is not a fork. Superpowers is
  installed separately; none of its files are redistributed here.
- Keel's workflow is designed around Superpowers' skills (brainstorming, writing-plans, subagent-driven-development, test-driven-development,
  requesting-code-review and others) and follows its conventions: skill structure, the implementer status protocol
  (DONE, DONE_WITH_CONCERNS, BLOCKED, NEEDS_CONTEXT), and model selection by tier.
- Adapted text: the reviewer agents (`plugins/keel-core/agents/spec-reviewer.md`,
  `plugins/keel-spring-boot/agents/reviewer.md`) carry the review protections and output headings of Superpowers'
  `requesting-code-review` reviewer prompt (for example the Strengths and "Ready to merge?" sections and the
  instruction to ignore the author's explanation), reworded and extended for Keel. Those short passages are adapted
  from the MIT-licensed original.

The Superpowers licence text:

> MIT License
>
> Copyright (c) 2025 Jesse Vincent
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
> documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
> rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
> persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
> Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
> WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
> COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
> OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## OpenSpec (Fission-AI/OpenSpec) — MIT

- Source: https://github.com/Fission-AI/OpenSpec, Copyright (c) 2025 FISSION AI INC, MIT License.
- Keel takes ideas, not code or text: the combined spec format uses OpenSpec's style of testable requirements
  (`### Requirement:` with SHALL, `#### Scenario:` with WHEN/THEN) and change deltas (ADDED, MODIFIED, REMOVED) applied
  to living capability specs on archive. Keel's `keel-specs` tool is its own implementation; the OpenSpec CLI, its
  `openspec/` folder layout and its commands are not used, and no OpenSpec files are included. See
  `docs/history/2026-11-02-combined-spec-format-design.md`.
- No OpenSpec text is copied, so no licence text is reproduced here. OpenSpec is credited as the origin of the format.

## Checkstyle — LGPL-2.1 (build tool not redistributed; one configuration file is)

- Source: https://checkstyle.org, https://github.com/checkstyle/checkstyle, GNU Lesser General Public License v2.1.
- The generated Spring Boot skeleton configures the Checkstyle Gradle plugin, which downloads Checkstyle from Maven
  Central when a generated project builds. Keel does not distribute Checkstyle itself and does not link to it.
- Redistributed: the skeleton includes `config/checkstyle/google_checks.xml`, the Google Java Style configuration file
  that ships with Checkstyle (LGPL-2.1), with its original header naming its authors (Max Vetrenko, Ruslan Diachenko,
  Roman Ivanov), and `config/checkstyle/checkstyle-suppressions.xml`, which is Keel's own. The configuration file is data
  read by Checkstyle, not linked code. It is byte-identical to `src/main/resources/google_checks.xml` in Checkstyle release 10.18.2, the version the skeleton's
  build pins. A generated project may replace it freely.
- Licence: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html

## Gradle — Apache-2.0 (wrapper files redistributed)

- Source: https://github.com/gradle/gradle, Copyright 2015 the original author or authors (as in the shipped script headers), Apache License 2.0.
- Redistributed unmodified in the skeleton under `plugins/keel-spring-boot/assets/component/skeleton/`:
  `gradle/wrapper/gradle-wrapper.jar`, `gradlew`, `gradlew.bat` (each script carries its own Apache-2.0 header and
  SPDX identifier) and `gradle/wrapper/gradle-wrapper.properties` (pins the Gradle distribution; the wrapper downloads
  Gradle itself from services.gradle.org, which Keel does not redistribute).
- Notice: Licensed under the Apache License, Version 2.0 (the "License"); you may not use these files except in
  compliance with the License. You may obtain a copy of the License at https://www.apache.org/licenses/LICENSE-2.0.
  Unless required by applicable law or agreed to in writing, software distributed under the License is distributed on an
  "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the License for the
  specific language governing permissions and limitations under the License.

## Other

The generated skeleton depends on Spring Boot, Java libraries and Gradle plugins that Gradle downloads at build time
under their own licences; none of them is redistributed in this repository.
