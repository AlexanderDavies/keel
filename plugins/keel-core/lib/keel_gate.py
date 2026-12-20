"""Lanes, evidence, user overrides and `keel gate` for Keel projects.

Gates recompute every fact from git and the checked-out tree. Only the lane and the reviewer verdicts (with the
reviewed SHA) are recorded, in .keel/evidence/<branch-slug>.json; only the user records overrides, with
`keel override <step> "<reason>"`, in .keel/overrides/<branch-slug>.md (and the daily log)."""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional, Set, Tuple

import keel_memory
import keel_scaffold
import keel_specs
from keel_specs import Issue

LANES: Dict[str, List[str]] = {
    "feature": ["brainstorm", "spec", "plan", "build", "review", "fix", "dod", "archive", "finish"],
    "small-change": ["lane", "spec", "test-first", "build", "gate", "commit", "review", "fix", "dod", "finish"],
    "no-behaviour-change": ["lane", "test-first", "build", "gate", "commit", "review", "fix", "finish"],
}
GATED: Dict[str, List[str]] = {
    "feature": ["spec", "plan", "coverage", "review", "archive", "post-review"],
    "small-change": ["spec", "coverage", "review", "post-review"],
    "no-behaviour-change": ["no-spec-change", "review", "post-review"],
}
REVIEWERS: Dict[str, List[str]] = {
    "feature": ["code", "spec", "stack"],
    "small-change": ["code", "spec", "stack"],
    "no-behaviour-change": ["code", "stack"],
}
VERDICTS = ("approve", "changes")
DEFAULT_BOTS = ("dependabot[bot]", "renovate[bot]")
EVIDENCE_DIR = Path(".keel") / "evidence"
OVERRIDES_DIR = Path(".keel") / "overrides"
POST_REVIEW_ALLOWED = ("docs/specs/", ".keel/memory/", ".keel/evidence/", ".keel/overrides/", "docs/plans/")
SPEC_PATHS = ("docs/specs/capabilities/", "docs/contracts/")
TREE_STEPS = {"spec", "plan", "coverage"}  # read the checked-out tree, so it must be at head
OLD_OVERRIDE_LINE = re.compile(r"^- (\S+) · (\S+) · (.*\S)\s*$")  # time · step · reason (no lane)
OVERRIDE_LINE = re.compile(r"^- (\S+) · (\S+) · (\S+) · (.*\S)\s*$")  # time · lane · step · reason
FULL_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")


class GateError(keel_scaffold.ScaffoldError):
    pass


# --------------------------------------------------------------------------- recorded facts


def _project_values_at(root: Path, ref: str) -> dict:
    """.keel/project.json as committed at ref (never the working tree, which the branch under test controls)."""
    shown = keel_scaffold.git(root, "show", f"{ref}:{_prefix(root)}{keel_scaffold.PROJECT_FILE.as_posix()}")
    try:
        values = json.loads(shown) if shown else {}
    except ValueError:
        return {}
    return values if isinstance(values, dict) else {}


def evidence_path(root: Path, branch: str) -> Path:
    return Path(root) / EVIDENCE_DIR / f"{keel_scaffold.branch_slug(branch)}.json"


def overrides_path(root: Path, branch: str) -> Path:
    return Path(root) / OVERRIDES_DIR / f"{keel_scaffold.branch_slug(branch)}.md"


def _load_evidence(root: Path, branch: str) -> Optional[dict]:
    """The branch's evidence, None when there is none; GateError when it is unreadable."""
    return _read_evidence(evidence_path(root, branch))


def _read_evidence(path: Path) -> Optional[dict]:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_bytes().decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError) as error:
        raise GateError(f"{path} is not valid JSON ({error}); fix it (a merge conflict?)") from None
    if not isinstance(data, dict) or not isinstance(data.get("reviews", {}), dict):
        raise GateError(f"{path} must be a JSON object with a 'reviews' object")
    return data


def _save_evidence(root: Path, branch: str, data: dict) -> Path:
    path = evidence_path(root, branch)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def _resolve_commit(root: Path, ref: str) -> Optional[str]:
    out = keel_scaffold.git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return out.strip() if out else None


LANE_RANK = {"no-behaviour-change": 0, "small-change": 1, "feature": 2}


def set_lane(root: Path, branch: str, lane: str, lower_ok: bool = False) -> Path:
    """Record the branch's lane. Raising is free; lowering (feature > small-change > no-behaviour-change) skips steps, so it
    needs lower_ok, which only the user's own `keel lane set` passes (the workflow guard denies Claude's)."""
    if lane not in LANES:
        raise GateError(f"unknown lane '{lane}'; use one of: {', '.join(LANES)}")
    if branch == default_branch(root):
        raise GateError(f"{branch} is the default branch: a lane belongs to a change's branch; "
                        f"create it first (fix/<name> or feature/<name>), then set the lane")
    data = _load_evidence(root, branch) or {}
    current = data.get("lane")
    if current in LANE_RANK and LANE_RANK[lane] < LANE_RANK[current] and not lower_ok:
        raise GateError(f"{branch} is recorded as '{current}'; only the user can move down to '{lane}': "
                        f"ask them to type ! keel lane set {lane}")
    data["lane"] = lane
    data.setdefault("reviews", {})
    return _save_evidence(root, branch, data)


def record_review(root: Path, branch: str, reviewer: str, verdict: str, sha: str) -> Path:
    data = _load_evidence(root, branch)
    if not data or data.get("lane") not in LANES:
        raise GateError(f"no lane recorded for {branch}; run keel lane set <lane> first")
    known = sorted({r for names in REVIEWERS.values() for r in names})
    if reviewer not in known:
        raise GateError(f"unknown reviewer '{reviewer}'; use one of: {', '.join(known)}")
    if verdict not in VERDICTS:
        raise GateError(f"verdict must be one of: {', '.join(VERDICTS)} (got '{verdict}')")
    commit = _resolve_commit(root, sha)
    if commit is None:
        raise GateError(f"'{sha}' is not a commit in this repository")
    record = {"verdict": verdict, "sha": commit, "tree": _tree_of(root, commit)}
    name = default_branch(root)
    tip = _resolve_commit(root, f"origin/{name}") or _resolve_commit(root, name)
    fork = (keel_scaffold.git(root, "merge-base", commit, tip) or "").strip() if tip else ""
    if fork:
        record["fork_tree"] = _tree_of(root, fork)
    data.setdefault("reviews", {})[reviewer] = record
    return _save_evidence(root, branch, data)


def _tree_of(root: Path, commit: str) -> str:
    return (keel_scaffold.git(root, "rev-parse", f"{commit}^{{tree}}") or "").strip()


def _valid_tree(root: Path, tree: object) -> bool:
    """A full tree id present in this repository (squash and rebase keep the reviewed tree, not the SHA)."""
    return (isinstance(tree, str) and bool(FULL_SHA.match(tree))
            and (keel_scaffold.git(root, "cat-file", "-t", tree) or "").strip() == "tree")


def record_override(root: Path, branch: str, step: str, reason: str, now: datetime) -> Path:
    data = _load_evidence(root, branch)
    lane = (data or {}).get("lane")
    if lane not in LANES:
        raise GateError(f"no lane recorded for {branch}; run keel lane set <lane> first")
    if step not in GATED[lane]:
        raise GateError(f"'{step}' is not a gated step of the {lane} lane; use one of: {', '.join(GATED[lane])}")
    reason = " ".join(reason.split())
    if not reason:
        raise GateError("an override needs a reason")
    line = f"- {now.isoformat(timespec='seconds')} · {lane} · {step} · {reason}"
    path = overrides_path(root, branch)
    path.parent.mkdir(parents=True, exist_ok=True)
    header = "" if path.exists() else f"# Overrides for {branch}\n\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"{header}{line}\n")
    keel_memory.append_log(root, f"override · {branch}", line, now)
    return path


def _overrides(root: Path, branch: str) -> Tuple[Dict[str, Dict[str, str]], Set[str]]:
    """(step -> {lane: reason} for every recorded override, the last line for a step and lane winning;
    steps named by old-format lines without a lane, which never count)."""
    return _read_overrides(overrides_path(root, branch))


def _read_overrides(path: Path) -> Tuple[Dict[str, Dict[str, str]], Set[str]]:
    try:
        text = path.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return {}, set()
    found: Dict[str, Dict[str, str]] = {}
    old: Set[str] = set()
    for line in text.splitlines():
        match = OVERRIDE_LINE.match(line)
        if match:
            found.setdefault(match.group(3), {})[match.group(2)] = match.group(4)
            continue
        legacy = OLD_OVERRIDE_LINE.match(line)
        if legacy:
            old.add(legacy.group(2))
    return found, old


# --------------------------------------------------------------------------- git facts


def _ref_exists(root: Path, ref: str) -> bool:
    return keel_scaffold.git(root, "rev-parse", "--verify", "--quiet", ref) is not None


def default_branch(root: Path) -> str:
    """origin/HEAD, then `default_branch` in .keel/project.json as committed on the candidate default ref
    (main, else master; local, else origin), then `main` if it exists. With neither main nor master, the
    `default_branch` that `keel new-project` recorded in the root commit (no branch can rewrite it), else `master`."""
    remote = keel_scaffold.git(root, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    if remote and remote.strip().startswith("origin/"):
        return remote.strip()[len("origin/"):]
    candidates = ("refs/heads/main", "refs/remotes/origin/main", "refs/heads/master", "refs/remotes/origin/master")
    candidate = next((ref for ref in candidates if _ref_exists(root, ref)), None)
    if candidate is not None:
        configured = _project_values_at(root, candidate).get("default_branch")
        if isinstance(configured, str) and configured.strip():
            return configured.strip()
    if candidate is None:
        for root_commit in (keel_scaffold.git(root, "rev-list", "--max-parents=0", "HEAD") or "").split():
            recorded = _project_values_at(root, root_commit).get("default_branch")
            if isinstance(recorded, str) and recorded.strip():
                return recorded.strip()
    return "main" if candidate in candidates[:2] else "master"


def _prefix(root: Path) -> str:
    return (keel_scaffold.git(root, "rev-parse", "--show-prefix") or "").strip()


def _project_relative(root: Path, raw: str) -> List[str]:
    """NUL-separated repository paths as project-relative paths; paths outside the project keep a `../` mark."""
    prefix = _prefix(root)
    paths = []
    for path in filter(None, (p.strip("\n") for p in raw.split("\0"))):
        paths.append(path[len(prefix):] if path.startswith(prefix) else "../" + path)
    return paths


def _paths(root: Path, *args: str) -> List[str]:
    out = keel_scaffold.git(root, *args)
    if out is None:
        raise GateError(f"git {' '.join(args)} failed")
    return _project_relative(root, out)


def _is_ancestor(root: Path, ancestor: str, head: str) -> bool:
    return keel_scaffold.git(root, "merge-base", "--is-ancestor", ancestor, head) is not None


def _added_changes(root: Path, base: str, head: str) -> List[str]:
    """Change folders added under docs/specs/changes/ by any commit in base..head (even if archived since)."""
    names: Set[str] = set()
    for path in _paths(root, "log", "--no-renames", "--diff-filter=A", "--name-only", "--format=", "-z",
                       f"{base}..{head}"):
        parts = PurePosixPath(path).parts
        if parts[:3] == ("docs", "specs", "changes") and len(parts) > 4 and parts[3] not in ("archive", "_templates"):
            names.add(parts[3])
    return sorted(names)


def _active_at(root: Path, head: str) -> List[str]:
    changes = f"{_prefix(root)}docs/specs/changes/"
    out = keel_scaffold.git(root, "ls-tree", "-d", "--name-only", "--full-tree", head, "--", changes) or ""
    return [n for n in (PurePosixPath(line).name for line in out.splitlines()) if n not in ("archive", "_templates")]


# --------------------------------------------------------------------------- steps


def _issue_text(issues: List[Issue]) -> List[str]:
    return [f"{i.path}: {i.message}" for i in issues if i.level == "error"]


def _need_changes(ctx: dict) -> List[str]:
    return [] if ctx["changes"] else [f"no change folder was added in {ctx['base'][:12]}..{ctx['head'][:12]}"]


def _step_spec(ctx: dict) -> List[str]:
    if ctx["lane"] == "feature":
        return _need_changes(ctx)
    return _issue_text(keel_specs.check(ctx["root"]))


def _step_plan(ctx: dict) -> List[str]:
    root = ctx["root"]
    problems = _need_changes(ctx)
    plans_dir = root / "docs" / "plans"
    plans = sorted(p for p in plans_dir.glob("*.md") if p.name != "README.md") if plans_dir.is_dir() else []
    for change in ctx["changes"]:
        named = [p for p in plans if keel_specs._plan_change_name(p) == change]
        if not named:
            problems.append(f"no plan in docs/plans names **Change:** {change}")
        for plan in named:
            problems += [f"{plan.relative_to(root)}: {m}" for m in _issue_text(keel_specs.pins(root, plan))]
    return problems


def _step_coverage(ctx: dict) -> List[str]:
    if ctx["lane"] == "small-change":
        return _issue_text(keel_specs.coverage(ctx["root"], None, since=ctx["base"]))
    problems = _need_changes(ctx)
    for change in ctx["changes"]:
        problems += _issue_text(keel_specs.coverage(ctx["root"], change))
    return problems


def _valid_sha(root: Path, sha: object) -> bool:
    """A full commit SHA that names itself: symbolic refs and short SHAs move or are ambiguous, so never count."""
    return isinstance(sha, str) and bool(FULL_SHA.match(sha)) and _resolve_commit(root, sha) == sha


def _reviewed_point(root: Path, record: dict, head: str) -> Optional[Tuple[str, Optional[str]]]:
    """What a review covers: (reviewed SHA, None) when the SHA is an ancestor of head; else, after a squash or
    rebase, (reviewed tree, tree of the default branch at review time or None) when a valid tree was recorded."""
    sha = record.get("sha")
    if _valid_sha(root, sha) and _is_ancestor(root, sha, head):
        return sha, None
    if isinstance(sha, str) and FULL_SHA.match(sha) and _valid_tree(root, record.get("tree")):
        fork = record.get("fork_tree")
        return record["tree"], (fork if _valid_tree(root, fork) else None)
    return None


def _step_review(ctx: dict) -> List[str]:
    problems = []
    for reviewer in REVIEWERS[ctx["lane"]]:
        record = ctx["reviews"].get(reviewer)
        if not isinstance(record, dict) or not record.get("sha"):
            problems.append(f"no {reviewer} review recorded")
        elif record.get("verdict") != "approve":
            problems.append(f"{reviewer} review verdict is '{record.get('verdict')}'; fix and re-review")
        elif _reviewed_point(ctx["root"], record, ctx["head"]) is not None:
            continue
        elif not FULL_SHA.match(str(record["sha"])) or (not _valid_sha(ctx["root"], record["sha"])
                                                         and not record.get("tree")):
            problems.append(f"{reviewer} review sha '{record['sha']}' is not a full commit SHA; record it again"
                            " with keel review record")
        else:
            problems.append(f"{reviewer} review is at {record['sha']}, which is not an ancestor of {ctx['head']}"
                            " and has no valid reviewed tree; re-review")
    return problems


def _step_archive(ctx: dict) -> List[str]:
    root, head = ctx["root"], ctx["head"]
    active = set(_active_at(root, head))
    problems = []
    for name in ctx["changes"]:
        if name in active:
            problems.append(f"change {name} is still active; archive it with keel-specs archive {name}")
        elif keel_scaffold.git(root, "cat-file", "-e",
                               f"{head}:{_prefix(root)}docs/specs/changes/archive/{name}") is None:
            problems.append(f"change {name} is neither active nor in docs/specs/changes/archive/; archive it,"
                            " do not delete it")
    return problems


def _blobs(root: Path, ref: str) -> Dict[str, Tuple[str, str, str]]:
    """repository path -> (mode, type, object id) for every entry in ref's tree, so a mode change or a file swapped
    for a symlink with the same text still differs."""
    out = keel_scaffold.git(root, "ls-tree", "-r", "-z", "--full-tree", ref)
    if out is None:
        raise GateError(f"git ls-tree {ref} failed")
    blobs = {}
    for entry in filter(None, out.split("\0")):
        meta, _, path = entry.partition("\t")
        mode, kind, oid = meta.split()
        blobs[path] = (mode, kind, oid)
    return blobs


NOTHING_REVIEWED = "no reviewed SHA on this branch to compare against"


def _step_post_review(ctx: dict) -> List[str]:
    """Paths changed since a reviewed SHA R must be allowed post-review paths, or arrive unchanged from the default
    branch D: untouched by the branch at R (same (mode, type, id) as at merge-base(R, D)) and identical at head and
    D. Tree content, not commit shape, decides, so merges cannot hide edits."""
    root, head = ctx["root"], ctx["head"]
    reviewed = []
    for reviewer in REVIEWERS[ctx["lane"]]:
        record = ctx["reviews"].get(reviewer)
        point = _reviewed_point(root, record, head) if isinstance(record, dict) else None
        if point is not None and point not in reviewed:
            reviewed.append(point)
    if not reviewed:
        return [NOTHING_REVIEWED]
    prefix = _prefix(root)
    at_head, at_default = _blobs(root, head), _blobs(root, ctx["default"])
    bad: Set[str] = set()
    for sha, fork_tree in reviewed:
        out = keel_scaffold.git(root, "diff", "--no-renames", "--name-only", "-z", sha, head)
        if out is None:
            raise GateError(f"git diff {sha} {head} failed")
        relative = {raw: raw[len(prefix):] if raw.startswith(prefix) else "../" + raw
                    for raw in filter(None, out.split("\0"))}
        suspect = {raw: rel for raw, rel in relative.items() if not rel.startswith(POST_REVIEW_ALLOWED)}
        if not suspect:
            continue
        # Excused only when the branch had not touched the path at review time and head now matches D for it:
        # it arrived unchanged from the default branch. Reverting or deleting reviewed work is never excused.
        # A reviewed tree (squash or rebase) has no commit to fork from: use the default branch's tree recorded at
        # review time, else the fork point of head and D.
        if fork_tree:
            fork = fork_tree
        else:
            fork = (keel_scaffold.git(root, "merge-base", sha if _valid_sha(root, sha) else head,
                                      ctx["default"]) or "").strip()
        at_review, at_fork = _blobs(root, sha), (_blobs(root, fork) if fork else None)
        for raw, rel in suspect.items():
            untouched = at_fork is not None and at_review.get(raw) == at_fork.get(raw)
            if not (untouched and at_head.get(raw) == at_default.get(raw)):
                bad.add(rel)
    if not bad:
        return []
    return [f"commits after the reviewed SHA change {', '.join(sorted(bad))}; only {', '.join(POST_REVIEW_ALLOWED)} "
            "or files unchanged from the default branch may change after review — re-review"]


def _step_no_spec_change(ctx: dict) -> List[str]:
    touched = _paths(ctx["root"], "diff", "--no-renames", "--name-only", "-z", ctx["base"], ctx["head"])
    bad = sorted(p for p in touched if p.startswith(SPEC_PATHS))
    return [f"the diff touches {', '.join(bad)}; behaviour changes need the small-change or feature lane"] if bad else []


STEPS = {"spec": _step_spec, "plan": _step_plan, "coverage": _step_coverage, "review": _step_review,
         "archive": _step_archive, "post-review": _step_post_review, "no-spec-change": _step_no_spec_change}


# Paths a fresh Keel scaffold (keel new-project) consists of: a first push holding only these has no code to gate.
SCAFFOLD_PREFIXES = (".keel/", "docs/", ".claude/", ".github/")
SCAFFOLD_FILES = ("README.md", "CLAUDE.md", "dev.sh", ".gitignore", ".gitattributes")


def _first_push(root: Path, head: str) -> List[Issue]:
    """No base commit (first push, or a force-push whose `before` is unknown): nothing can be compared, so pass only
    when head's tree is the bare Keel scaffold; any other path is code that no gate has seen."""
    head_sha = _resolve_commit(root, head)
    if head_sha is None:
        return [Issue("error", "gate", f"unknown commit '{head}'")]
    code = [p for p in _paths(root, "ls-tree", "-r", "-z", "--name-only", "--full-tree", head_sha)
            if not (p.startswith(SCAFFOLD_PREFIXES) or p in SCAFFOLD_FILES)]
    if not code:
        return []
    shown = ", ".join(sorted(code)[:5]) + (f" and {len(code) - 5} more" if len(code) > 5 else "")
    return [Issue("error", "gate", f"no base commit to compare against (a first push, or a force-push whose previous "
                                   f"tip is unknown) and the tree holds code outside the Keel scaffold: {shown}. "
                                   "Create the remote right after `keel new-project` and push the scaffold on its "
                                   "own, then land code through lane-gated branches. If the code is already on the "
                                   "default branch, ask the user to push it once themselves "
                                   "(`! git push -u origin <default-branch>`); CI skips a first push")]


def _range_evidence(root: Path, base: str, head: str) -> List[Path]:
    """Evidence files added or changed in base..head: on the default branch they name the branches being landed."""
    folder = EVIDENCE_DIR.as_posix() + "/"
    changed = _paths(root, "diff", "--no-renames", "--name-only", "--diff-filter=AMT", "-z", base, head)
    return [Path(root) / p for p in sorted(changed)
            if p.startswith(folder) and p.endswith(".json") and "/" not in p[len(folder):]]


def gate(root: Path, base: Optional[str], head: str, branch: str, author: Optional[str] = None,
         default_tip: Optional[str] = None) -> List[Issue]:
    """Check every gated step of the branch's lane over base..head, skipping steps the user overrode.

    `default_tip` is the default-branch commit D that post-review compares against (default: origin/<default>,
    then the local default branch, then base). When `branch` is the default branch (a push to it), the evidence
    is every `.keel/evidence/*.json` changed in base..head, never evidence named for the default branch itself.
    A base of None or "none" means there is no range: see `_first_push`."""
    root = Path(root)
    if base is None or base == "none":
        return _first_push(root, head)
    if base == "unknown":
        return [Issue("error", "gate", f"force-push to {default_branch(root)} cannot be checked; open a PR instead")]
    base_sha, head_sha = _resolve_commit(root, base), _resolve_commit(root, head)
    if base_sha is None or head_sha is None:
        return [Issue("error", "gate", f"unknown commit '{base if base_sha is None else head}'")]
    name = default_branch(root)
    if default_tip is not None:
        tip = _resolve_commit(root, default_tip)
        if tip is None:
            return [Issue("error", "gate", f"unknown commit '{default_tip}' (--default-tip)")]
    else:
        # the remote default tip first: an unpushed local commit on the default branch must not excuse anything
        tip = _resolve_commit(root, f"origin/{name}") or _resolve_commit(root, name) or base_sha
    ctx = {"root": root, "base": base_sha, "head": head_sha, "default": tip, "reviews": {}, "changes": []}
    if branch != name:
        return _gate_evidence(ctx, evidence_path(root, branch), overrides_path(root, branch), branch, author)
    files = _range_evidence(root, base_sha, head_sha)
    # No author exception here: commit authorship is self-asserted. A bot's PR is gated when the PR is checked;
    # CI skips the push of a merged PR (the refs step asks GitHub), so a push gated here needs evidence.
    if not files:
        return _gate_evidence(ctx, None, None, branch, None,
                              missing=f"no Keel evidence for {branch}: no .keel/evidence file changed in "
                                      f"{base_sha[:12]}..{head_sha[:12]}; land changes through a branch started "
                                      "with a lane skill")
    issues: List[Issue] = []
    for path in files:
        slug = path.stem
        found = _gate_evidence(dict(ctx), path, Path(root) / OVERRIDES_DIR / f"{slug}.md", slug, None)
        issues += found if len(files) == 1 else [Issue(i.level, i.path, f"{slug}: {i.message}") for i in found]
    return issues


def _gate_evidence(ctx: dict, evidence_file: Optional[Path], overrides_file: Optional[Path], label: str,
                   author: Optional[str], missing: Optional[str] = None) -> List[Issue]:
    root, base_sha, head_sha = ctx["root"], ctx["base"], ctx["head"]
    try:
        evidence = _read_evidence(evidence_file) if evidence_file is not None else None
    except GateError as error:
        return [Issue("error", "evidence", str(error))]
    if evidence is None:
        bots = _project_values_at(root, base_sha).get("gate_bots", list(DEFAULT_BOTS))
        if author and isinstance(bots, list) and author in bots:
            ctx["lane"] = "no-behaviour-change"
            return [Issue("error", "no-spec-change", m) for m in _step_no_spec_change(ctx)]
        return [Issue("error", "evidence", missing or f"no Keel evidence for {label}; start the change with a lane"
                                                     " skill")]
    lane = evidence.get("lane")
    if lane not in LANES:
        return [Issue("error", "evidence", f"unknown lane '{lane}' in {evidence_file}")]
    ctx["lane"], ctx["reviews"] = lane, evidence.get("reviews") or {}
    recorded, old_format = _read_overrides(overrides_file) if overrides_file is not None else ({}, set())
    overridden = {step: lanes[lane] for step, lanes in recorded.items() if lane in lanes}
    checks = [step for step in GATED[lane] if step not in overridden]
    if TREE_STEPS & set(checks) and _resolve_commit(root, "HEAD") != head_sha:
        return [Issue("error", "gate", f"check out {head_sha} first: spec, plan and coverage read the working tree")]
    if lane == "feature":
        ctx["changes"] = _added_changes(root, base_sha, head_sha)
    issues: List[Issue] = []
    for step in GATED[lane]:
        if step in old_format:
            issues.append(Issue("info", step, "override in old format ignored; re-record it"))
        for other in sorted(set(recorded.get(step, {})) - {lane}):
            issues.append(Issue("info", step, f"override recorded under the {other} lane is ignored in the"
                                              f" {lane} lane"))
        if step in overridden:
            issues.append(Issue("info", step, f"overridden by the user: {overridden[step]}"))
            continue
        found = STEPS[step](ctx)
        if step == "post-review" and found == [NOTHING_REVIEWED] and "review" in overridden:
            issues.append(Issue("info", step, "nothing to compare: review was overridden and nothing was reviewed"))
            continue
        issues += [Issue("error", step, message) for message in found]
    return issues


# --------------------------------------------------------------------------- CLI


def _branch(root: Path, given: Optional[str]) -> str:
    branch = given or keel_scaffold.current_branch(root)
    if not branch:
        raise GateError("detached HEAD: pass --branch <name>")
    return branch


def _common(cmd: argparse.ArgumentParser) -> None:
    cmd.add_argument("--branch", help="branch whose evidence to use (default: the current branch)")
    cmd.add_argument("--root", help="project root (default: the Keel project containing the current folder)")


def _register_lane(sub: "argparse._SubParsersAction") -> None:
    cmd = sub.add_parser("lane", help="record the branch's lane in .keel/evidence")
    action = cmd.add_subparsers(dest="lane_action", required=True)
    set_cmd = action.add_parser("set", help="set the lane: feature, small-change or no-behaviour-change")
    set_cmd.add_argument("lane", choices=list(LANES))
    _common(set_cmd)


def _run_lane(args: argparse.Namespace) -> int:
    root = keel_scaffold.resolve_root(args.root)
    # the CLI is what the user types after `!`; the workflow guard denies Claude's lowering
    path = set_lane(root, _branch(root, args.branch), args.lane, lower_ok=True)
    print(f"LANE {args.lane} · {path}")
    return 0


def _register_review(sub: "argparse._SubParsersAction") -> None:
    cmd = sub.add_parser("review", help="record a reviewer verdict at a commit in .keel/evidence")
    action = cmd.add_subparsers(dest="review_action", required=True)
    record = action.add_parser("record", help="record one reviewer's verdict")
    record.add_argument("--reviewer", required=True, help="code, spec or stack")
    record.add_argument("--verdict", required=True, choices=list(VERDICTS),
                        help="approve when the report's Ready to merge? is Yes; changes when it is No or With fixes")
    record.add_argument("--sha", required=True, help="the commit that was reviewed")
    _common(record)


def _run_review(args: argparse.Namespace) -> int:
    root = keel_scaffold.resolve_root(args.root)
    path = record_review(root, _branch(root, args.branch), args.reviewer, args.verdict, args.sha)
    print(f"REVIEW {args.reviewer} {args.verdict} · {path}")
    return 0


def _register_override(sub: "argparse._SubParsersAction") -> None:
    cmd = sub.add_parser("override", help="(user only) let one gated step pass, with a reason")
    cmd.add_argument("step", help="a gated step id of the branch's lane")
    cmd.add_argument("reason", help="why the step is skipped")
    _common(cmd)


def _run_override(args: argparse.Namespace) -> int:
    root = keel_scaffold.resolve_root(args.root)
    path = record_override(root, _branch(root, args.branch), args.step, args.reason, datetime.now())
    print(f"OVERRIDE {args.step} · {path}")
    return 0


def _register_gate(sub: "argparse._SubParsersAction") -> None:
    cmd = sub.add_parser("gate", help="check the branch's lane steps over base..head")
    cmd.add_argument("--base", help="default: merge-base of head and the default branch; 'none' when there is no"
                                    " previous commit (first push)")
    cmd.add_argument("--default-tip", help="default-branch commit that post-review compares against (default:"
                                           " origin/<default>, then <default>)")
    cmd.add_argument("--head", help="default: HEAD")
    cmd.add_argument("--author", help="PR author (bots in gate_bots need no evidence)")
    cmd.add_argument("--ci", action="store_true",
                     help="read the branch from GITHUB_HEAD_REF or GITHUB_REF_NAME and the author from GITHUB_ACTOR")
    _common(cmd)


def _default_base(root: Path, head: str) -> str:
    default = default_branch(root)
    for ref in (default, f"origin/{default}"):
        if _resolve_commit(root, ref):
            base = keel_scaffold.git(root, "merge-base", head, ref)
            if base:
                return base.strip()
    raise GateError(f"cannot find the merge-base of {head} and {default}; pass --base")


def _run_gate(args: argparse.Namespace) -> int:
    root = keel_scaffold.resolve_root(args.root)
    branch, author = args.branch, args.author
    if args.ci:
        branch = branch or os.environ.get("GITHUB_HEAD_REF") or os.environ.get("GITHUB_REF_NAME") or None
        author = author or os.environ.get("GITHUB_ACTOR") or None
    branch = _branch(root, branch)
    head = args.head or "HEAD"
    base = args.base or _default_base(root, head)
    return keel_specs._report(gate(root, base, head, branch, author, default_tip=args.default_tip))


keel_scaffold.extra_command("lane", _register_lane, _run_lane)
keel_scaffold.extra_command("review", _register_review, _run_review)
keel_scaffold.extra_command("override", _register_override, _run_override)
keel_scaffold.extra_command("gate", _register_gate, _run_gate)
