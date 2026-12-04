---
name: new-project
description: Use when starting a brand-new product with Keel in the current empty folder.
---

# New Keel project

1. Confirm the folder is the intended project root and is empty apart from `.git` (run `git init` first if needed).
2. Ask for the app name (kebab-case, e.g. `orders`) and the base Java package (default `com.example.<name>`).
3. Run `keel new-project --name <name> --base-pkg <pkg>`. It refuses to overwrite existing files; if it does, show the
   list and ask the user how to proceed — never delete their files.
4. Commit: `git add -A && git commit -m "chore: new Keel project"`.
5. Tell the user: the project's `.claude/settings.json` loads Keel from GitHub automatically for anyone who opens it
   and trusts the folder; Keel is a public repository, so no credentials are needed.
6. `keel checkpoint --phase "product design" --step "project created" --next "/keel-core:product-design" --note "Created the project skeleton with keel new-project."`
7. Continue with `/keel-core:product-design`.
