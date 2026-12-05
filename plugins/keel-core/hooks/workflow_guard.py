"""PreToolUse (Bash, Edit|Write|MultiEdit|NotebookEdit): the local backstop for Keel's workflow.

- Only the user lowers a recorded lane (`keel lane set <lower>`) or records overrides: Claude's `keel override` and its writes to .keel/overrides/ or .keel/evidence/
  are denied (Bash commands naming those paths are allowed only for read-only commands and `keel review record`).
- `git push` to the default branch, `git merge` while on the default branch, `gh pr create` and `gh pr merge` run
  `keel gate` and are denied when it fails or cannot finish. One that follows a ref-moving git command in the same command line is
  denied outright (the gate would judge the repository before the line runs); so is a push whose destination
  holds variables or comes from xargs.
- Everything else, anything unparseable and any other failure: allowed silently. CI runs the same gate as the second line.
"""
import fnmatch
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

from _common import emit, payload, run

PROTECTED = (".keel/overrides/", ".keel/evidence/")
PROTECTED_DIRS = ("overrides", "evidence")
SEPARATORS = {"&&", "||", ";", "|", "&", "|&", ";;", "(", ")", "{", "}", "!"}
REDIRECTS = {">", ">>", "<", "<<", "<<<", ">|", "&>", "&>>", ">&", "<&", "<>"}
OUTPUT_REDIRECTS = {">", ">>", ">|", "&>", "&>>", ">&", "<>"}
KEYWORDS = {"if", "then", "do", "else", "elif", "while", "until", "!", "{"}
# wrapper -> (options that take a value, positional arguments before the command)
WRAPPERS = {
    "command": (set(), 0), "exec": ({"-a"}, 0), "nohup": (set(), 0), "time": (set(), 0), "builtin": (set(), 0),
    "nice": ({"-n", "--adjustment"}, 0),
    "timeout": ({"-s", "--signal", "-k", "--kill-after"}, 1),
    "sudo": ({"-u", "--user", "-g", "--group", "-C", "--close-from", "-D", "--chdir", "-h", "--host", "-p",
              "--prompt", "-r", "--role", "-t", "--type", "-U", "--other-user", "-T", "--command-timeout",
              "-R", "--chroot"}, 0),
    "xargs": ({"-I", "-n", "--max-args", "-P", "--max-procs", "-L", "--max-lines", "-d", "--delimiter", "-E",
               "-s", "--max-chars", "-a", "--arg-file"}, 0),
    "env": ({"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}, 0),
}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
READ_ONLY = {"cat", "less", "more", "head", "tail", "grep", "egrep", "fgrep", "rg", "ls", "wc", "stat", "file", "jq",
             "du", "diff", "basename", "dirname", "realpath", "readlink"}
READ_ONLY_GIT = {"add", "commit", "diff", "log", "show", "status"}  # commit stores, never rewrites, files
TARGET_ONLY = {"echo", "printf"}  # write only through a redirection
FIND_ACTIONS = ("-exec", "-execdir", "-delete", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls")
PATH_START = ("./", "../", "/", "~", ".keel")
KEEL_COMMANDS = {"keel", "keel_scaffold.py"}
KEEL_MODULES = {"keel_scaffold", "keel_gate"}
MOVERS = {"checkout", "switch", "commit", "merge", "pull", "reset", "rebase", "cherry-pick", "am", "revert",
          "update-ref", "stash", "worktree", "branch", "symbolic-ref", "fetch"}
PULL_OPTS_WITH_VALUE = {"-s", "--strategy", "-X", "--strategy-option", "--depth", "--deepen", "--shallow-since",
                        "--shallow-exclude", "-j", "--jobs", "-o", "--server-option", "--upload-pack",
                        "--negotiation-tip", "--cleanup"}
REBASE_OPTS_WITH_VALUE = {"-s", "--strategy", "-X", "--strategy-option", "-x", "--exec", "-C", "--whitespace",
                          "--empty"}
REBASE_CONTROL = {"--continue", "--abort", "--skip", "--quit", "--edit-todo", "--show-current-patch"}
FETCH_THEN_MERGE = ("while on the default branch, {what}: fetch, then merge as a separate command so keel gate "
                    "sees it")
SWITCHERS = {"checkout", "switch", "worktree", "symbolic-ref"}
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env",
                       "--exec-path"}
PUSH_OPTS_WITH_VALUE = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
MERGE_OPTS_WITH_VALUE = {"-m", "-F", "-s", "-X", "--strategy", "--strategy-option", "--file", "--into-name"}
GH_GLOBAL_WITH_VALUE = {"-R", "--repo", "--hostname"}
GH_OPTS_WITH_VALUE = {"-B", "--base", "-H", "--head", "-R", "--repo", "-t", "--title", "-b", "--body", "-F",
                      "--body-file", "-a", "--assignee", "-l", "--label", "-m", "--milestone", "-p", "--project",
                      "-r", "--reviewer", "-T", "--template", "-A", "--author-email", "--match-head-commit",
                      "--subject"}
OVERRIDE_HELP = 'If the user accepts skipping a step, they record it themselves by typing: ! keel override <step> "<reason>"'
VARIABLE_DENIAL = ("This line names .keel/overrides or .keel/evidence and passes a `$…` variable to a write "
                   "command: run it as a separate command — keel can't tell where `$…` points.")
WRITE_DENIAL = (".keel/overrides and .keel/evidence are written only by keel commands: use keel lane set / keel "
                "review record for evidence; overrides are the user's keel override. " + OVERRIDE_HELP + ".")


class Unparsed(Exception):
    """The command could not be understood; the guard allows it (CI is the second line)."""


class Denied(Exception):
    """The command must not run as written."""


def deny(reason: str) -> None:
    emit({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                 "permissionDecisionReason": reason}})


# --------------------------------------------------------------------------- command parsing


def _prepare(command: str) -> str:
    """Newlines and backticks outside quotes separate commands, as `;` does; an opening backtick leaves a "`" word
    behind, so the command it is an argument of knows an argument is unresolved."""
    out, quote, escaped, inside = [], None, False, False
    for ch in command:
        if escaped:
            escaped = False
        elif ch == "\\" and quote != "'":
            escaped = True
        elif quote:
            quote = None if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch == "\n":
            ch = " ; "
        elif ch == "`":
            ch = " ; " if inside else " ` ; "
            inside = not inside
        out.append(ch)
    return "".join(out)


def segments(command: str, depth: int = 0) -> List[List[str]]:
    """Simple commands in a shell command line, split on control operators; `sh -c`, `eval` and command
    substitutions are parsed too. Raises Unparsed when shlex cannot tokenise it."""
    if depth > 4:
        return []
    lexer = shlex.shlex(_prepare(command), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError as error:
        raise Unparsed(str(error)) from None
    found: List[List[str]] = []
    current: List[str] = []
    comment = False
    for token in tokens:
        if token in SEPARATORS or (token and set(token) <= set("&|;()")):
            comment = False
            if current:
                found.append(current)
            current = []
            continue
        if comment:
            continue
        if token.startswith("#"):  # an unquoted word starting with # begins a comment
            comment = True
            continue
        for marker in ("$(", "`"):
            if marker in token and len(token) > len(marker):
                found += segments(token[token.index(marker) + len(marker):].rstrip(")`"), depth + 1)
        current.append(token)
    if current:
        found.append(current)
    expanded: List[List[str]] = []
    for words in found:
        expanded.append(words)
        words, _ = normalize(words)
        if words and os.path.basename(words[0]) in SHELLS:
            for i, word in enumerate(words[1:], 1):
                if word.startswith("-") and not word.startswith("--") and "c" in word[1:]:
                    rest = [w for w in words[i + 1:] if not w.startswith("-")]  # `-c -e "…"`, `-c -- "…"`
                    if rest:
                        expanded += segments(rest[0], depth + 1)
                    break
        elif words and words[0] == "eval":
            expanded += segments(" ".join(words[1:]), depth + 1)
    return expanded


def normalize(words: List[str]) -> Tuple[List[str], bool]:
    """(the command words without leading keywords, assignments, redirections and wrappers such as `env`,
    `timeout 30` or `sudo -u me`; whether xargs supplies more arguments)."""
    words = list(words)
    via_xargs = False
    while words:
        word = words[0]
        if word in KEYWORDS:
            words.pop(0)
        elif word.startswith("!") and len(word) > 1:
            words[0] = word[1:]
        elif "=" in word and not word.startswith("-") and word.split("=", 1)[0].replace("_", "a").isalnum():
            words.pop(0)
        elif word in REDIRECTS:
            words = words[2:]
        elif os.path.basename(word) in WRAPPERS:
            name = os.path.basename(word)
            with_value, positional = WRAPPERS[name]
            via_xargs = via_xargs or name == "xargs"
            words.pop(0)
            while words and (words[0].startswith("-") or (name == "env" and "=" in words[0])):
                flag = words.pop(0)
                if flag == "--":
                    break
                if flag in with_value and words:
                    words.pop(0)
            words = words[positional:]
        else:
            break
    return words, via_xargs


def redirections(words: List[str]) -> Tuple[List[str], List[str], bool]:
    """(words without redirections, redirection targets, whether output is redirected to a file)."""
    plain, targets, writes, i = [], [], False, 0
    while i < len(words):
        word = words[i]
        if word in REDIRECTS:
            target = words[i + 1] if i + 1 < len(words) else ""
            targets.append(target)
            if (word in OUTPUT_REDIRECTS and target != "/dev/null"
                    and not (word == ">&" and (target.isdigit() or target == "-"))):
                writes = True  # discarding output (> /dev/null, 2>/dev/null) writes no file
            i += 2
            continue
        if word.isdigit() and i + 1 < len(words) and words[i + 1] in REDIRECTS:
            i += 1
            continue
        plain.append(word)
        i += 1
    return plain, targets, writes


# --------------------------------------------------------------------------- overrides and evidence


def expand_braces(text: str, limit: int = 64) -> List[str]:
    """Bash brace expansion for the simple `{a,b}` forms (nested and repeated), at most `limit` results."""
    depth, start = 0, -1
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0:
                inner, options, level, last = text[start + 1:i], [], 0, 0
                for j, c in enumerate(inner):
                    level += {"{": 1, "}": -1}.get(c, 0)
                    if c == "," and level == 0:
                        options.append(inner[last:j])
                        last = j + 1
                if not options:
                    continue
                options.append(inner[last:])
                found: List[str] = []
                for option in options:
                    found += expand_braces(text[:start] + option + text[i + 1:], limit)
                    if len(found) >= limit:
                        break
                return found[:limit]
    return [text]


def names_protected(word: str, here: Path) -> bool:
    """Whether a word names .keel/overrides, .keel/evidence (or .keel itself): literally, through a glob, brace
    expansion or a variable, or relative to the directory the command runs in."""
    text = word.replace("\\", "/")
    if any(p.rstrip("/") in text for p in PROTECTED):
        return True
    for expanded in expand_braces(text):
        if any(p.rstrip("/") in expanded for p in PROTECTED):
            return True
        candidates = [expanded] + ([expanded.split("=", 1)[1]] if "=" in expanded else [])
        for candidate in candidates:
            parts = Path(os.path.normpath(str(here / home_expanded(candidate)))).parts
            for i, part in enumerate(parts):
                variable = "$" in part
                if not (part.startswith(".") or variable):
                    continue
                if variable:
                    part = "*"
                if not fnmatch.fnmatchcase(".keel", part):
                    continue
                if i == len(parts) - 1 and not variable:
                    return True
                if i + 1 < len(parts) and any(fnmatch.fnmatchcase(name, parts[i + 1]) for name in PROTECTED_DIRS):
                    return True
    return False


ABSOLUTE_PROTECTED = re.compile(r"(/[^\s'\"`;|&<>()]*?)/\.keel/(?:overrides|evidence)\b")


def home_expanded(path: str) -> str:
    """~, ~/…, $HOME/… and ${HOME}/… as the shell expands them; other words unchanged."""
    for prefix in ("$HOME", "${HOME}"):
        if path == prefix or path.startswith(prefix + "/"):
            path = "~" + path[len(prefix):]
    return os.path.expanduser(path) if path == "~" or path.startswith("~/") else path


def protected_in_project(word: str, here: Path) -> bool:
    """Whether a word names a protected path that lies inside a Keel project, wherever the command runs."""
    import keel_scaffold

    if not names_protected(word, here):
        return False
    text = word.replace("\\", "/")
    starts = [m.group(1) for m in ABSOLUTE_PROTECTED.finditer(text)]  # absolute paths inside scripts
    for expanded in expand_braces(text):
        for candidate in [expanded] + ([expanded.split("=", 1)[1]] if "=" in expanded else []):
            starts.append(os.path.normpath(str(here / home_expanded(candidate))))
    starts.append(str(here))
    return any(keel_scaffold.find_root(_existing(Path(start))) is not None for start in starts)


def keel_override(words: List[str]) -> bool:
    for i, word in enumerate(words):
        if os.path.basename(word) in KEEL_COMMANDS and "override" in words[i + 1:]:
            return True
        if word == "-m" and i + 1 < len(words) and words[i + 1] in KEEL_MODULES and "override" in words[i + 2:]:
            return True
    return False


def dynamic_keel(words: List[str]) -> bool:
    """`$K override …`, `"$k" lane set …`, `$(echo keel) override …`: the command word is only known at run time
    (a command substitution leaves `override` or `lane set` as the start of its own segment)."""
    if not words:
        return False
    keel_args = lambda rest: rest[:1] == ["override"] or rest[:2] == ["lane", "set"]
    return (any(c in words[0] for c in "$`") and keel_args(words[1:])) or keel_args(words)


def lane_lowering(words: List[str], here: Path, switched: bool = False) -> Optional[str]:
    """A denial when the words are `keel lane set <lane>` naming a lower lane than the branch has recorded."""
    import keel_gate
    import keel_scaffold

    for i, word in enumerate(words):
        if os.path.basename(word) not in KEEL_COMMANDS or words[i + 1:i + 3] != ["lane", "set"]:
            continue
        args, options = [], {}
        rest = words[i + 3:]
        j = 0
        while j < len(rest):
            if rest[j].startswith(("--branch=", "--root=")):
                key, _, value = rest[j].partition("=")
                options[key] = value
                j += 1
                continue
            if rest[j] in ("--branch", "--root") and j + 1 < len(rest):
                options[rest[j]] = rest[j + 1]
                j += 2
                continue
            if not rest[j].startswith("-"):
                args.append(rest[j])
            j += 1
        if not args or args[0] not in keel_gate.LANE_RANK:
            return None
        if switched and "--branch" not in options:
            return ("A branch was created or checked out earlier in this command line, so keel cannot tell which "
                    "branch's lane this sets: run `keel lane set` on its own.")
        root = keel_scaffold.find_root(_existing(Path(options.get("--root", here))))
        if root is None:
            return None
        branch = options.get("--branch") or (git_out(root, "rev-parse", "--abbrev-ref", "HEAD") or "").strip()
        try:
            current = (keel_gate._load_evidence(root, branch) or {}).get("lane")
        except Exception:
            return None
        if current in keel_gate.LANE_RANK and keel_gate.LANE_RANK[args[0]] < keel_gate.LANE_RANK[current]:
            return (f"{branch} is recorded as '{current}': only the user can move down to '{args[0]}'. Name the steps "
                    f"the lower lane drops and ask them to type: ! keel lane set {args[0]}")
    return None


def sed_in_place(args: List[str]) -> bool:
    """Whether sed edits files in place: -i/-I alone, clustered (-Ei, -EI) or with a suffix (-i.bak, -I.bak), or
    --in-place[=…]. The script attached to -e/-f (-es/a/i/) or given after them is a value, not flags."""
    skip = False
    for arg in args:
        if skip:
            skip = False
            continue
        if arg == "--":
            return False
        if arg.startswith("--"):
            if arg.startswith("--in-place"):
                return True
            skip = arg in ("--expression", "--file")
            continue
        if not arg.startswith("-") or arg == "-":
            continue
        for k, flag in enumerate(arg[1:], 1):
            if flag in "iI":
                return True
            if flag in "ef":
                skip = k == len(arg) - 1  # the value is the next word when nothing is attached
                break
    return False


def access(words: List[str], here: Path) -> str:
    """'read' for a command that only reads files, 'target' for one that writes only through a redirection
    (echo, printf), 'write' otherwise."""
    if not words:
        return "read"
    command = os.path.basename(words[0])
    if command in READ_ONLY:
        return "read"
    if command in TARGET_ONLY:
        return "target"
    if command == "find":
        return "write" if any(w.startswith(FIND_ACTIONS) for w in words[1:]) else "read"
    if command == "sed":
        if sed_in_place(words[1:]):
            return "write"
        # a protected path may appear only as a file operand, never inside a script (`w file`)
        named = [w for w in words[1:] if names_protected(w, here)]
        return "read" if all(w.startswith(PATH_START) for w in named) else "write"
    if command == "git":
        _, sub, args = split_git(words, Path("."))
        if sub not in READ_ONLY_GIT:
            return "write"
        if sub != "commit" and any(a in ("-o", "--output") or a.startswith("--output=") for a in args):
            return "write"
        return "read"
    if command == "gh":
        args = gh_command(words)
        return "read" if args[:1] == ["pr"] and args[1:2] and args[1] in ("create", "view", "list", "edit") \
            else "write"
    if command in KEEL_COMMANDS:
        rest = [w for w in words[1:] if not w.startswith("-")]
        return "read" if rest[:2] == ["review", "record"] else "write"
    return "write"


def write_denial(raw: List[str], here: Path, line_names_protected: bool) -> Optional[str]:
    words, via_xargs = normalize(raw)
    words, targets, writes = redirections(words)
    kind = access(words, here)
    if kind == "target" or (kind == "read" and not writes):
        return WRITE_DENIAL if any(names_protected(t, here) for t in targets) else None
    if any(names_protected(w, here) for w in words[1:] + targets) or (
            words and names_protected(words[0], here) and "/" in words[0]):
        return WRITE_DENIAL
    if kind == "write" and line_names_protected and via_xargs:
        return WRITE_DENIAL  # xargs may carry paths from a command naming the protected folders
    if kind == "write" and line_names_protected and any("$" in w for w in words[1:] + targets):
        return VARIABLE_DENIAL  # a loop variable may carry paths from a command naming the protected folders
    return None


def file_denial(data: dict) -> Optional[str]:
    import keel_scaffold

    tool_input = data.get("tool_input") or {}
    file_path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(file_path, str) or not file_path:
        return None
    target = Path(file_path)
    if not target.is_absolute():
        if not data.get("cwd"):
            return None
        target = Path(data["cwd"]) / target
    target = Path(os.path.normpath(str(target)))
    root = keel_scaffold.find_root(_existing(target.parent))
    if root is None:
        return None
    try:
        rel = target.relative_to(root.resolve()).as_posix()
    except ValueError:
        try:
            rel = target.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return None
    if not rel.startswith(PROTECTED):
        return None
    return (f"{rel} is written only by keel commands: use keel lane set / keel review record for evidence; "
            "overrides are the user's keel override. " + OVERRIDE_HELP + ".")


def _existing(path: Path) -> Path:
    while not path.exists() and path != path.parent:
        path = path.parent
    return path


# --------------------------------------------------------------------------- git and gh


def git_out(root: Path, *args: str) -> Optional[str]:
    import keel_scaffold

    out = keel_scaffold.git(root, *args)
    return out.strip() if out is not None else None


def split_git(words: List[str], here: Path) -> Tuple[Path, Optional[str], List[str]]:
    """(directory git runs in, subcommand, its arguments) after git's global options."""
    i = 1
    while i < len(words):
        word = words[i]
        if word == "-C" and i + 1 < len(words):
            here = (here / words[i + 1]) if not os.path.isabs(words[i + 1]) else Path(words[i + 1])
            i += 2
        elif word.startswith("--work-tree="):
            here = here / word.split("=", 1)[1]
            i += 1
        elif word == "--work-tree" and i + 1 < len(words):
            here = here / words[i + 1]
            i += 2
        elif word in GIT_OPTS_WITH_VALUE and i + 1 < len(words):
            i += 2
        elif word.startswith("-"):
            i += 1
        else:
            return here, word, words[i + 1:]
    return here, None, []


def positionals(args: List[str], with_value: set) -> Tuple[List[str], List[str]]:
    """(positional arguments, flags) of a subcommand."""
    found, flags, i = [], [], 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            found += args[i + 1:]
            break
        if arg in with_value:
            flags.append(arg)
            i += 2
            continue
        if arg.startswith("-") and len(arg) > 1:
            flags.append(arg.split("=", 1)[0])
            i += 1
            continue
        found.append(arg)
        i += 1
    return found, flags


def short_branch(ref: str) -> str:
    for prefix in ("refs/heads/",):
        if ref.startswith(prefix):
            return ref[len(prefix):]
    return ref


class Project:
    def __init__(self, root: Path):
        import keel_gate
        import keel_scaffold

        self.root = root
        self.default = keel_gate.default_branch(root)
        self.current = keel_scaffold.current_branch(root)

    def commit(self, ref: str) -> Optional[str]:
        return git_out(self.root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")

    def remote_tip(self) -> Optional[str]:
        return self.commit(f"refs/remotes/origin/{self.default}")


def push_targets(project: Project, args: List[str]) -> List[Tuple[str, str]]:
    """(source ref, branch whose evidence applies) for each part of a push that lands on the default branch."""
    words, flags = positionals(args, PUSH_OPTS_WITH_VALUE)
    if any(f in ("--delete", "-d") for f in flags):
        return []
    if any(f in ("--all", "--mirror", "--branches") for f in flags):
        return [(project.default, project.default)] if project.commit(f"refs/heads/{project.default}") else []
    refspecs = words if "--repo" in flags else words[1:]  # --repo names the remote, so no positional does
    unresolved = [w for w in refspecs if "$" in w or "`" in w]
    if unresolved:
        raise Denied(f"can't resolve the destination of git push ({' '.join(unresolved)}); push without variables"
                     " so keel gate can check it")
    if not refspecs:
        if any(f == "--tags" for f in flags) or not project.current:
            return []
        upstream = git_out(project.root, "config", f"branch.{project.current}.merge") or ""
        mode = git_out(project.root, "config", "push.default") or "simple"
        lands = project.current == project.default or (
            mode == "upstream" and short_branch(upstream) == project.default)
        return [("HEAD", project.current)] if lands else []
    found = []
    for spec in refspecs:
        spec = spec.lstrip("+")
        src, _, dst = spec.partition(":")
        if not _:
            dst = src
        if src in ("HEAD", "@") and not _:
            dst = project.current or ""
        if not src or not dst:
            continue
        if short_branch(dst) != project.default:
            continue
        if src in ("HEAD", "@"):
            branch = project.current or project.default
        else:
            branch = short_branch(src)
        found.append((src, branch))
    return found


def merge_targets(project: Project, args: List[str]) -> List[Tuple[str, str]]:
    if project.current != project.default:
        return []
    words, flags = positionals(args, MERGE_OPTS_WITH_VALUE)
    if any(f in ("--abort", "--continue", "--quit", "--skip") for f in flags):
        return []
    found = []
    for ref in words:
        if ref in ("-", "FETCH_HEAD", "MERGE_HEAD"):
            raise Unparsed(f"cannot tell which branch '{ref}' is")
        if project.commit(f"refs/heads/{ref}"):
            branch = ref
        elif ref.startswith("origin/") and project.commit(f"refs/remotes/{ref}"):
            branch = ref[len("origin/"):]
        else:
            branch = project.default  # a SHA or other ref: evidence comes from the merged range
        if branch == project.default and ref in (project.default, f"origin/{project.default}"):
            continue  # merging the default branch into itself (a pull) lands nothing new
        found.append((ref, branch))
    return found


def gh_command(words: List[str]) -> List[str]:
    """gh's arguments after its global flags (`--repo X`, `-R X`)."""
    args, i = words[1:], 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in GH_GLOBAL_WITH_VALUE else 1
    return args[i:]


def gh_targets(project: Project, args: List[str]) -> List[Tuple[str, str]]:
    if len(args) < 2 or args[0] != "pr" or args[1] not in ("create", "merge"):
        return []
    words, _ = positionals(args[2:], GH_OPTS_WITH_VALUE)
    if args[1] == "create":
        head = None
        for i, arg in enumerate(args[2:], 2):
            if arg in ("-H", "--head") and i + 1 < len(args):
                head = args[i + 1]
            elif arg.startswith("--head="):
                head = arg.split("=", 1)[1]
        branch = head.split(":", 1)[-1] if head else project.current
    else:
        branch = words[0] if words else project.current
        if branch and not project.commit(f"refs/heads/{branch}"):
            branch = pr_branch(project, branch)
    if not branch:
        raise Unparsed("no branch for the pull request")
    ref = branch if project.commit(f"refs/heads/{branch}") else f"origin/{branch}"
    return [(ref, branch)]


def pr_branch(project: Project, selector: str) -> str:
    """The head branch of PR <number|url>, asked of gh; Unparsed when gh cannot tell."""
    try:
        done = subprocess.run(["gh", "pr", "view", selector, "--json", "headRefName", "-q", ".headRefName"],
                              cwd=str(project.root), capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        raise Unparsed(f"cannot resolve pull request {selector}") from None
    name = done.stdout.decode("utf-8", "replace").strip()
    if done.returncode != 0 or not name:
        raise Unparsed(f"cannot resolve pull request {selector}")
    return name


# --------------------------------------------------------------------------- gate


def run_gate(project: Project, ref: str, branch: str) -> List[str]:
    """Error lines from keel gate for ref (on behalf of branch), in a temporary worktree when ref is not HEAD."""
    import keel_gate

    head = project.commit(ref)
    if head is None:
        raise Unparsed(f"unknown ref {ref}")
    remote = project.remote_tip()
    if branch == project.default and remote and git_out(project.root, "merge-base", "--is-ancestor", head,
                                                        remote) is not None:
        return []  # nothing new lands on the default branch
    if remote:
        base = git_out(project.root, "merge-base", head, remote)
    elif branch == project.default:
        base = "none"  # first push of the default branch
    else:
        local = project.commit(f"refs/heads/{project.default}")
        base = git_out(project.root, "merge-base", head, local) if local else "none"
    if not base:
        raise Unparsed("no merge-base with the default branch")
    if project.commit("HEAD") == head:
        issues = keel_gate.gate(project.root, base, head, branch)
    else:
        issues = gate_in_worktree(project, base, head, branch)
    return [f"{i.path}: {i.message}" for i in issues if i.level == "error"]


def gate_in_worktree(project: Project, base: str, head: str, branch: str):
    import keel_gate

    prefix = git_out(project.root, "rev-parse", "--show-prefix") or ""
    holder = Path(tempfile.mkdtemp(prefix="keel-gate-"))
    tree = holder / "tree"
    try:
        if git_out(project.root, "worktree", "add", "--detach", "--quiet", str(tree), head) is None:
            raise Unparsed("could not create a worktree to run the gate")
        return keel_gate.gate(tree / prefix, base, head, branch)
    finally:
        git_out(project.root, "worktree", "remove", "--force", str(tree))
        shutil.rmtree(str(holder), ignore_errors=True)
        git_out(project.root, "worktree", "prune")


def classify(words: List[str], here: Path) -> Optional[Tuple[Path, str, List[str]]]:
    """(directory, kind, arguments) for a command the gate may judge: git push, git merge, gh pr create/merge."""
    command = os.path.basename(words[0]) if words else ""
    if command == "git":
        here, sub, args = split_git(words, here)
        return (here, sub, args) if sub in ("push", "merge", "pull", "rebase") else None
    if command == "gh":
        args = gh_command(words)
        if len(args) >= 2 and args[0] == "pr" and args[1] in ("create", "merge"):
            return here, "gh", args
    return None


def pull_targets(project: Project, args: List[str]) -> List[Tuple[str, str]]:
    """Pulling the default branch from its upstream is allowed; pulling anything else into it is denied."""
    if project.current != project.default:
        return []
    words, _ = positionals(args, PULL_OPTS_WITH_VALUE)
    if not words:
        return []
    remote = git_out(project.root, "config", f"branch.{project.default}.remote") or "origin"
    refs = words[1:]
    if words[0] != remote:
        raise Denied(FETCH_THEN_MERGE.format(what=f"`git pull {' '.join(words)}` pulls from {words[0]}, not {remote}"))
    for ref in refs:  # HEAD there is the remote's HEAD: its default branch
        if ":" in ref or short_branch(ref.lstrip("+")) not in (project.default, "HEAD"):
            raise Denied(FETCH_THEN_MERGE.format(what=f"`git pull {' '.join(words)}` merges {ref}"))
    return []


def rebase_targets(project: Project, args: List[str]) -> List[Tuple[str, str]]:
    """Rebasing the default branch onto anything but its upstream would land unreviewed commits."""
    if project.current != project.default:
        return []
    refs, i = [], 0
    while i < len(args):
        arg = args[i]
        if arg in REBASE_CONTROL:
            return []
        if arg == "--onto" and i + 1 < len(args):
            refs.append(args[i + 1])
            i += 2
            continue
        if arg.startswith("--onto="):
            refs.append(arg.split("=", 1)[1])
        elif arg in REBASE_OPTS_WITH_VALUE:
            i += 2
            continue
        elif not arg.startswith("-"):
            positional = [a for a in args[i:] if not a.startswith("-")]
            if len(positional) > 1 and short_branch(positional[1]) != project.default:
                return []  # `git rebase <upstream> <branch>` rebases another branch
            refs.append(arg)
            break
        i += 1
    remote = git_out(project.root, "config", f"branch.{project.default}.remote") or "origin"
    d = project.default
    upstream = {f"{remote}/{d}", f"refs/remotes/{remote}/{d}", "@{u}", "@{upstream}", f"{d}@{{u}}",
                f"{d}@{{upstream}}", d, f"refs/heads/{d}"}
    for ref in refs:
        if ref not in upstream:
            raise Denied(FETCH_THEN_MERGE.format(what=f"`git rebase` onto {ref}"))
    return []


def targets_of(project: Project, kind: str, args: List[str]) -> List[Tuple[str, str]]:
    if kind == "pull":
        return pull_targets(project, args)
    if kind == "rebase":
        return rebase_targets(project, args)
    if kind == "push":
        return push_targets(project, args)
    if kind == "merge":
        return merge_targets(project, args)
    return gh_targets(project, args)


def project_at(here: Path) -> Optional[Project]:
    import keel_scaffold

    root = keel_scaffold.find_root(here)
    return Project(root) if root is not None else None


def gate_denial(words: List[str], here: Path, via_xargs: bool = False, moved: bool = False,
                switched: bool = False) -> Optional[str]:
    """A deny reason when the gate fails for this command; `moved`/`switched`: an earlier git command in the same
    line moves refs/HEAD or switches branch, so the repository the gate would read is not the one the command
    will see."""
    found = classify(words, here)
    if found is None:
        return None
    here, kind, args = found
    project = project_at(here)
    if project is None:
        return None
    shown = " ".join(words[:4]) + (" …" if len(words) > 4 else "")
    if via_xargs and kind in ("push", "merge"):
        return f"can't resolve the destination of `{shown}` fed by xargs; run it without xargs so keel gate can check it"
    if moved:
        lands = bool(targets_of(project, kind, args))
        if switched and not lands:
            project.current = project.default  # after a checkout or switch it may run on the default branch
            lands = bool(targets_of(project, kind, args))
        if lands:
            return (f"an earlier git command in this line moves the repository, so keel gate cannot check `{shown}` "
                    f"before it runs: run `{shown}` on its own so keel gate sees the result.")
        return None
    for ref, branch in targets_of(project, kind, args):
        problems = run_gate(project, ref, branch)
        if problems:
            steps = sorted({p.split(":", 1)[0] for p in problems})
            advice = ("\nThis branch has no lane, so there is no step to override: start the change with its lane "
                      "skill (it runs keel lane set <lane>) and complete that lane's steps."
                      if all(p.startswith("evidence: no Keel evidence") for p in problems) else
                      "\nFix them (run keel gate to re-check), or ask the user, naming the step. " + OVERRIDE_HELP + ".")
            return (f"keel gate failed for {branch} ({shown}): failing steps {', '.join(steps)}.\n- "
                    + "\n- ".join(problems) + advice)
    return None


# --------------------------------------------------------------------------- entry


def is_mover(words: List[str]) -> Tuple[bool, bool]:
    """(moves HEAD or refs, may switch the current branch) for a git command."""
    if not words or os.path.basename(words[0]) != "git":
        return False, False
    _, sub, args = split_git(words, Path("."))
    if sub not in MOVERS:
        return False, False
    if sub == "branch":
        flags = {a for a in args if a.startswith("-")}
        if not flags & {"-f", "--force", "-M", "-m", "--move", "-C", "-c", "--copy"}:
            return False, False
        return True, bool(flags & {"-M", "-m", "--move"})
    return True, sub in SWITCHERS


def bash_denial(data: dict) -> Optional[str]:
    command = (data.get("tool_input") or {}).get("command")
    if not isinstance(command, str) or not command.strip():
        return None
    try:
        simple = segments(command)
    except Unparsed:
        return None
    import keel_scaffold

    for raw in simple:  # a variable or substitution as the command word hides whether it is keel
        if dynamic_keel(redirections(normalize(raw)[0])[0]):
            return ("This command's name comes from a variable or command substitution, so keel cannot tell whether "
                    "it records an override or lowers a lane: run keel by name. Only the user records overrides or "
                    "lowers a lane. " + OVERRIDE_HELP + ".")
    for raw in simple:  # only the user records overrides, wherever the command runs
        if keel_override(redirections(normalize(raw)[0])[0]):
            return ("Claude cannot run keel override: only the user records overrides. Ask the user, naming the "
                    "step. " + OVERRIDE_HELP + ".")
    if data.get("cwd"):  # only the user lowers a recorded lane, wherever the command sits in the line
        here, switched = Path(data["cwd"]), False
        for raw in simple:
            words, _ = normalize(raw)
            words, _, _ = redirections(words)
            if not words:
                continue
            if words[0] == "cd":
                here = cd(here, words)
                continue
            lowering = lane_lowering(words, here, switched)
            if lowering:
                return lowering
            switched = switched or is_mover(words)[1]
    if data.get("cwd"):
        here = Path(data["cwd"])
        line_names_protected = any(names_protected(w, here) for raw in simple for w in raw)
        for raw in simple:  # writes to overrides and evidence, inside a Keel project
            words, _ = normalize(raw)
            if words and words[0] in ("cd", "pushd"):
                here = cd(here, words)
                continue
            if keel_scaffold.find_root(_existing(here)) is None and not any(
                    protected_in_project(w, here) for w in raw):
                continue
            reason = write_denial(raw, here, line_names_protected)
            if reason:
                return reason
    if not data.get("cwd"):
        return None
    here = Path(data["cwd"])
    moved = switched = False
    for raw in simple:
        words, via_xargs = normalize(raw)
        words, _, _ = redirections(words)
        if not words:
            continue
        if words[0] == "cd":
            here = cd(here, words)
            continue
        try:
            reason = gate_denial(words, here, via_xargs, moved, switched)
        except Unparsed:
            return None
        except Denied as error:
            return str(error)
        except GATE_ERRORS as error:  # the gate ran and could not finish: a gated command is denied, never allowed
            shown = " ".join(words[:4]) + (" …" if len(words) > 4 else "")
            return (f"keel gate could not check `{shown}`: {error}. Run keel gate to see the problem and fix it, "
                    "or ask the user.")
        if reason:
            return reason
        mover, switcher = is_mover(words)
        moved, switched = moved or mover, switched or switcher
    return None


def _gate_errors():
    try:
        import keel_scaffold
        return (keel_scaffold.ScaffoldError,)  # keel_gate.GateError and the scaffold errors it wraps
    except ImportError:
        return ()


GATE_ERRORS = _gate_errors()


def cd(here: Path, words: List[str]) -> Path:
    target = words[1] if len(words) > 1 else str(Path.home())
    return here if target == "-" else here / os.path.expanduser(target)


def main() -> None:
    data = payload()
    tool = data.get("tool_name")
    if tool == "Bash":
        reason = bash_denial(data)
    elif tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        reason = file_denial(data)
    else:
        reason = None
    if reason:
        deny(reason)


run(main)
