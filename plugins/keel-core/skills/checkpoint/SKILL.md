---
name: checkpoint
description: Use when asked to checkpoint, when a Keel hook asks for one, or before ending a session so a new session can resume.
---

# Checkpoint

## Overview

A checkpoint records workflow state so a new session can resume. Its rule: state and decisions only, written when
the work changes hands, not reconstructed afterwards.

## When to use

- The user asks for a checkpoint, a hook asks for one, or the session is about to end.
- Not as a commit on its own: the memory file travels with the next normal commit.

## Steps

Gather, from the conversation and the repo:
- **phase** — product design · feature · small change · ad hoc
- **change** and **branch**, if any
- **step** — what is in progress; **last** — what was just completed; **next** — the single next step and its skill
- **questions** — open questions for the user; **decisions** — decisions made or pending, with the reason
- **ledger** — `.superpowers/sdd/<plan>/progress.md` if a plan is executing

Then run:

`keel checkpoint --phase "<phase>" --change "<change>" --branch "<branch>" --step "<step>" --last "<last>" --next "<next>" --questions "<questions>" --decisions "<decisions>" --ledger "<ledger>" --note "<what happened, decisions and why, what's next>"`

Rules:
- Memory holds workflow state and decisions only — never secrets, tokens, PII, customer data or user content.
- Keep each field to one or two lines; the note can be a short paragraph.
- The snapshot is per branch: `.keel/memory/current/<branch-slug>.md` (`/` in the branch name becomes `--`; a detached HEAD uses `detached.md`). Other branches' and worktrees' snapshots are listed under "Other active work" on restore.
- Memory files are committed with the next normal commit; don't make a commit just for a checkpoint.

## Red flags

| Thought | Reality |
|---|---|
| I'll checkpoint at the end | A session can end without warning. Checkpoint at each step boundary. |
| I'll note the token so the next session can use it | Memory holds workflow state only, never secrets, tokens, PII or user content. |
| A checkpoint deserves its own commit | Memory is committed with the next normal commit; a commit just for it adds noise. |
| The next step is obvious, I'll leave it blank | Name the single next step and its skill; the next session starts cold. |
| Other branches' snapshots are mine to edit | The snapshot is per branch. Write only the current branch's file. |
