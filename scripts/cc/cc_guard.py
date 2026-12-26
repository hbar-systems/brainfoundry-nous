#!/usr/bin/env python3
"""The permission shape of a reasoner turn, shared by the bridge and its jobs (2026-10-19).

Found 2026-10-18: a turn may start `cc-job run -- 'claude -p ...'`. That inner reasoner ran without the
bridge's permission hook (the bridge adds it per turn with --settings) and with whatever --permission-mode
its caller wrote, so a job could run looser than the owner's posture (auto while the posture is cards) and
without the ask rules that keep sudo on a card. Now every job command passes `check_job` before it starts:
each claude invocation gets the same settings a turn gets, and the loosening flags are refused.

Standard library only. Pure functions; the bridge supplies the posture, the settings and the agents check.
"""
from __future__ import annotations

import json
import os
import re
import shlex

POSTURES = ("cards", "auto", "judged")
ASK_ALWAYS = ["Bash(sudo *)", "Bash(sudo:*)"]
# IJAZ-READY-1 2026-12-22: the auto posture is offered to members as "Only before sends, spending and
# deletes", so a delete keeps its card there too. Kept apart from ASK_ALWAYS: agent settings files already
# written on brains are checked against ASK_ALWAYS and must not start failing.
ASK_DELETES = ["Bash(rm *)", "Bash(rm:*)", "Bash(rmdir *)", "Bash(shred *)", "Bash(unlink *)",
               "Bash(git clean *)", "Bash(find * -delete*)"]
DELETE_COMMAND = re.compile(r"(^|[\s;&|(`$])(rm|rmdir|shred|unlink)(\s|$)|\bgit\s+clean\b|\s-delete\b")
# Which Claude Code settings layers a turn or job merges (audit 2026-11-13, cc-bridge-claude-turn-trusts-hands-
# writable-settings-layers): the project and local layers (<cwd>/.claude/settings*.json) are files the hands can
# write, and an allow, a defaultMode or disableAllHooks there could take the card hook's place. Only the user
# layer is loaded unless the owner sets CC_SETTING_SOURCES (comma list of user, project, local; "off" = the
# CLI's default, all three). The .env rule that used to come from a project layer is carried here instead.
# JOBS-SURVIVE 2026-11-16: Edit rules cover every file-editing tool (Write included); a Write(...) rule is not
# matched by file permission checks and printed a warning into every job's output, so only the Edit rules remain.
DENY_ALWAYS = ["Edit(**/.env)", "Edit(**/.env.*)"]

# READ-GAP-1 2026-11-21 (GATE-1b row 5b): the bridge pre-allows Read, Grep and Glob, so a secret file was read
# with no card. These ask rules take precedence over the allow list in every posture (deny > ask > allow), and
# Read rules also cover Grep and Glob, so any of them on a secret-shaped path raises a card. CC_SECRET_READ_EXTRA
# (comma list of extra Read(...) patterns) adds to them; nothing removes them.
ASK_SECRETS = ["Read(**/.env)", "Read(**/.env.*)", "Read(~/.ssh/**)", "Read(~/.config/**)",
               "Read(~/.claude/.credentials.json)", "Read(**/*.pem)", "Read(**/*.key)",
               "Read(**/*secret*)", "Read(**/*credential*)", "Read(**/*token*)"]


def ask_secrets() -> list:
    extra = [x.strip() for x in os.environ.get("CC_SECRET_READ_EXTRA", "").split(",")
             if re.fullmatch(r"Read\([^()]+\)", x.strip())]
    return list(dict.fromkeys(ASK_SECRETS + extra))


def setting_sources() -> str:
    v = os.environ.get("CC_SETTING_SOURCES", "user").strip()
    if v.lower() == "off":
        return ""
    parts = [x.strip() for x in v.split(",") if x.strip() in ("user", "project", "local")]
    return ",".join(dict.fromkeys(parts)) or "user"


def setting_sources_args() -> list:
    v = setting_sources()
    return ["--setting-sources", v] if v else []


def hook_settings(posture: str, hook_python: str, hook_script, post_hook_script, ttl: int) -> str:
    """Claude Code settings JSON for a turn: the permission hook, with a timeout that outlives the
    permit; in the auto posture also the ask rules that keep sudo on a card."""
    s = {"hooks": {"PermissionRequest": [{"hooks": [
        {"type": "command", "command": f"{hook_python} {hook_script}", "timeout": ttl + 60}]}],
        # after every write the file is opened to the group, so the bridge (another user after the
        # split) can show it in the Files pane (2026-10-01)
        "PostToolUse": [{"matcher": "Write|Edit|MultiEdit|NotebookEdit", "hooks": [
        {"type": "command", "command": f"{hook_python} {post_hook_script}", "timeout": 10}]}]}}
    s["permissions"] = {"deny": list(DENY_ALWAYS), "ask": ask_secrets()}
    if posture == "auto":
        s["permissions"]["ask"] = list(ASK_ALWAYS) + list(ASK_DELETES) + s["permissions"]["ask"]
    return json.dumps(s)


# ------------------------------------------------------------ agents' settings ----
def agent_settings_path_ok(path: str, agents_dir) -> bool:
    """The path cc_agents writes for a run: <agents dir>/<id>/settings.json, nothing else."""
    if not path or ".." in path.split("/"):
        return False
    root = os.path.normpath(str(agents_dir))
    p = os.path.normpath(path)
    return os.path.dirname(os.path.dirname(p)) == root and os.path.basename(p) == "settings.json"


def agent_settings_ok(text: str) -> bool:
    """The content cc_agents.settings() produces: the card hook, the sudo ask rules, no way around either."""
    try:
        s = json.loads(text)
        hooks = s["hooks"]["PermissionRequest"]
        cmds = [h.get("command", "") for e in hooks for h in e.get("hooks", [])]
        perm = s.get("permissions") or {}
    except Exception:  # noqa: BLE001
        return False
    if not any(c.endswith("cc-permit-hook.py") for c in cmds):
        return False
    if not all(r in (perm.get("ask") or []) for r in ASK_ALWAYS):
        return False
    return "defaultMode" not in perm and not s.get("disableAllHooks")


# ------------------------------------------------------------ the shell line ----
_OPS = ("&&", "||", "|&", ";;", ";", "|", "&", "(", ")", "\n")
_RESERVED = {"{", "}", "!", "if", "then", "elif", "else", "while", "until", "do"}
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_REDIRECT = re.compile(r"^\d*(>>?|<<?|>&|<&|&>)")
# wrappers that run the next word as the command; the options among them that take a value
_WRAPPERS = {"env": {"-u", "--unset", "-C", "--chdir"}, "nohup": set(), "exec": {"-a"}, "nice": {"-n", "--adjustment"},
             "timeout": {"-s", "--signal", "-k", "--kill-after"}, "setsid": set(), "command": set(), "builtin": set(),
             "stdbuf": {"-i", "-o", "-e"}, "ionice": {"-c", "-n", "-p"}, "chrt": set(), "taskset": set(), "time": set()}
_SHELLS = {"sh", "bash", "dash", "zsh", "ksh"}
_NPX = {"npx", "bunx", "pnpx"}
MODES_ALWAYS = {"default", "plan", "dontAsk"}
MODES_AUTO = {"auto", "acceptEdits"}


class Refused(Exception):
    pass


def _match_close(s: str, i: int, open_c: str, close_c: str) -> int:
    """Index just past the bracket that closes the one opened before i, respecting quotes."""
    depth = 1
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2; continue
        if c == "'":
            j = s.find("'", i + 1)
            i = (j if j >= 0 else len(s) - 1) + 1; continue
        if c == '"':
            i = _dquote_end(s, i + 1); continue
        if c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise Refused("an unclosed bracket in the command")


def _dquote_end(s: str, i: int) -> int:
    """From inside a double-quoted string, the index just past its closing quote; substitutions inside
    are checked on the way."""
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2; continue
        if c == '"':
            return i + 1
        if s.startswith("$(", i) or c == "`":
            i = _substitution(s, i); continue
        i += 1
    raise Refused("an unclosed quote in the command")


def _substitution(s: str, i: int) -> int:
    """$(...) or `...` at i: the reasoner may not be started from inside one (it could not be given its
    settings there). Returns the index past it."""
    if s[i] == "`":
        j = s.find("`", i + 1)
        if j < 0:
            raise Refused("an unclosed backtick in the command")
        inner, end = s[i + 1:j], j + 1
    else:
        end = _match_close(s, i + 2, "(", ")")
        inner = s[i + 2:end - 1]
    if _calls(_tokens(inner)):
        raise Refused("claude inside $(...) or backticks; start it as a plain command")
    return end


def _tokens(s: str) -> list:
    """Words and operators with their spans: (kind, start, end, value). Quotes are removed from values."""
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c in " \t":
            i += 1; continue
        if c == "#" and (i == 0 or s[i - 1] in " \t\n;&|("):
            j = s.find("\n", i)
            i = n if j < 0 else j; continue
        op = next((o for o in _OPS if s.startswith(o, i)), None)
        if op:
            out.append(("op", i, i + len(op), op)); i += len(op); continue
        start, val = i, []
        while i < n and s[i] not in " \t\n;&|()":
            c = s[i]
            if c == "\\":
                val.append(s[i + 1:i + 2]); i += 2
            elif c == "'":
                j = s.find("'", i + 1)
                if j < 0:
                    raise Refused("an unclosed quote in the command")
                val.append(s[i + 1:j]); i = j + 1
            elif c == '"':
                j = _dquote_end(s, i + 1)
                val.append(re.sub(r'\\(["\\$`])', r"\1", s[i + 1:j - 1])); i = j
            elif s.startswith("${", i):
                j = _match_close(s, i + 2, "{", "}")
                val.append(s[i:j]); i = j
            elif s.startswith("$(", i) or c == "`" or (c in "<>" and s.startswith("(", i + 1)):
                k = i + 1 if c in "<>" else i
                j = _substitution(s, k)
                val.append(s[i:j]); i = j
            else:
                val.append(c); i += 1
        out.append(("word", start, i, "".join(val)))
    return out


def _calls(toks: list) -> list:
    """Every command-position word that starts the reasoner or a shell with a script:
    ("claude", index of the word, index past its last argument) or ("shell", index of the script word)."""
    found, i, n = [], 0, len(toks)
    while i < n:
        # one simple command, from i to the next operator
        j = i
        while j < n and toks[j][0] == "word":
            j += 1
        k = i
        while k < j:
            w = toks[k][3]
            if w in _RESERVED or _ASSIGN.match(w):
                k += 1; continue
            if _REDIRECT.match(w):
                k += 1 if re.search(r"[<>&]\S", w) else 2; continue
            base = os.path.basename(w)
            if base in _WRAPPERS:
                takes, k = _WRAPPERS[base], k + 1
                while k < j and (toks[k][3].startswith("-") or _ASSIGN.match(toks[k][3])):
                    k += 2 if toks[k][3] in takes else 1
                if base == "timeout" and k < j:
                    k += 1                                   # the duration
                continue
            if base in _NPX:
                k += 1
                while k < j and toks[k][3].startswith("-"):
                    k += 1
                if k < j and "claude-code" in toks[k][3]:
                    found.append(("claude", k, j))
                break
            if base == "claude":
                found.append(("claude", k, j))
            elif base in _SHELLS:
                for m in range(k + 1, j):
                    a = toks[m][3]
                    if not a.startswith("-") or a.startswith("--"):
                        break
                    if "c" in a[1:]:
                        if m + 1 < j:
                            found.append(("shell", m + 1))
                        break
            elif base in ("eval", "xargs") and any(os.path.basename(t[3]) == "claude" or re.search(r"(^|[\s;&|(/])claude(\s|$)", t[3])
                                                   for t in toks[k + 1:j]):
                raise Refused(f"claude through {base}; start it as a plain command")
            break
        i = j + 1
    return found


def _check_args(args: list, posture: str, agent_ok) -> tuple[bool, bool, bool]:
    """Refuse the flags that loosen a job's reasoner. Returns (an accepted agents' --settings is present,
    a --permission-mode is given, a --setting-sources is given)."""
    agent, mode, sources, k = False, False, False, 0
    while k < len(args):
        a = args[k]
        if a == "--":
            break
        name, sep, val = a.partition("=")
        if name in ("--dangerously-skip-permissions", "--allow-dangerously-skip-permissions"):
            raise Refused(f"{name} is never allowed in a job; the job's reasoner asks like any turn")
        if name == "--setting-sources":
            if not sep:
                val = args[k + 1] if k + 1 < len(args) else ""
                k += 1
            wanted = {x.strip() for x in val.split(",") if x.strip()}
            if not wanted <= set(setting_sources().split(",") if setting_sources() else ("user", "project", "local")):
                raise Refused(f"--setting-sources {val!r} loads layers the owner's turns do not")
            sources = True
            k += 1
            continue
        if name in ("--permission-mode", "--settings", "--allowedTools", "--allowed-tools"):
            if not sep:
                val = args[k + 1] if k + 1 < len(args) else ""
                k += 1
            if name == "--permission-mode":
                mode = True
                if val == "bypassPermissions":
                    raise Refused("--permission-mode bypassPermissions is never allowed in a job")
                if val in MODES_AUTO and posture != "auto":
                    raise Refused(f"--permission-mode {val} needs the auto posture; the posture is {posture}")
                if val not in MODES_ALWAYS | MODES_AUTO:
                    raise Refused(f"--permission-mode {val!r} is not one a job may use")
            elif name == "--settings":
                if not agent_ok(val):
                    raise Refused("a job's reasoner runs with the bridge's settings; drop --settings")
                agent = True
            elif posture != "auto":
                raise Refused(f"{name} would let the job skip its cards; it needs the auto posture, the posture is {posture}")
        k += 1
    return agent, mode, sources


# ------------------------------------------------------------ reach ----
# 2026-11-03 (security audit SEC-1, E9): a job that is not a claude invocation used to run as the hands with
# no card at all, so `cc-job run -- 'ssh ...'` reached a member box with nobody asked. Now every job command
# is read for verbs that reach past the box; those are refused, so they can only happen in a turn, where the
# permission hook asks the owner. Limits, on purpose and stated: a script file the job runs is not read
# (python3 x.py may still do anything its code does); this reads the command line only.
REACH_ALWAYS = {"sudo", "su", "doas", "pkexec", "systemctl", "crontab", "gh", "one",
                "push.sh", "push-helper", "push-helper.py", "create.sh"}
REMOTE = {"ssh", "scp", "sftp", "rsync"}
_SSH_VALUE_OPTS = {"-b", "-c", "-D", "-E", "-e", "-F", "-I", "-i", "-J", "-L", "-l", "-m", "-O", "-o", "-p",
                   "-Q", "-R", "-S", "-W", "-w", "-P"}
_WRITE_FLAGS = ("-d", "--data", "-F", "--form", "-T", "--upload-file", "--post-data", "--post-file", "--json",
                "--body-data", "--body-file", "--method")


def _host(arg: str) -> str:
    h = arg.split("@", 1)[1] if "@" in arg else arg
    return h.split(":", 1)[0].strip("[]").lower()


def _remote_hosts(base: str, args: list) -> list:
    """The hosts an ssh/scp/sftp/rsync line talks to."""
    if base in ("ssh", "sftp"):
        i = 0
        while i < len(args):
            a = args[i]
            if a in _SSH_VALUE_OPTS:
                i += 2; continue
            if a.startswith("-"):
                i += 1; continue
            return [_host(a)]
        return []
    out = []
    for a in args:
        if a.startswith("-") or "::" in a:
            if "::" in a and not a.startswith("-"):
                out.append(_host(a.split("::", 1)[0]))
            continue
        if a.startswith("rsync://"):
            out.append(_host(a[len("rsync://"):].split("/", 1)[0])); continue
        if ":" in a and not a.startswith("/") and not a.startswith("."):
            out.append(_host(a.split(":", 1)[0]))
    return out


def _curl_writes(base: str, args: list) -> bool:
    for i, a in enumerate(args):
        if a in ("-X", "--request"):
            m = args[i + 1].upper() if i + 1 < len(args) else ""
            if m not in ("GET", "HEAD"):
                return True
        if a.startswith("-X") and len(a) > 2 and a[2:].upper() not in ("GET", "HEAD"):
            return True
        if a.startswith("--request=") and a.split("=", 1)[1].upper() not in ("GET", "HEAD"):
            return True
        if any(a == f or a.startswith(f + "=") or (f.startswith("--") and a.startswith(f)) for f in _WRITE_FLAGS):
            return True                                  # --data-binary, --data-urlencode, --form-string ...
        # a short-flag cluster holding d, F or T sends a body, value attached or not: -d@file, -d'{..}', -sd x
        # (STUDY-4, 2026-11-05: the fullmatch let -d@file and -d<json> through)
        if base == "curl" and re.match(r"-[a-zA-Z]*[dFT]", a or "") and not (a or "").startswith("--"):
            return True
        # options read from a file can hold any method or body the line does not show
        if base == "curl" and (a in ("-K", "--config") or a.startswith("--config=") or re.match(r"-[a-zA-Z]*K", a or "")):
            return True
    return False


def _simple_commands(toks: list) -> list:
    """(base, args) for every simple command: the word after assignments, redirects and wrappers."""
    out, i, n = [], 0, len(toks)
    while i < n:
        j = i
        while j < n and toks[j][0] == "word":
            j += 1
        k = i
        while k < j:
            w = toks[k][3]
            if w in _RESERVED or _ASSIGN.match(w):
                k += 1; continue
            if _REDIRECT.match(w):
                k += 1 if re.search(r"[<>&]\S", w) else 2; continue
            base = os.path.basename(w)
            if base in _WRAPPERS:
                takes, k = _WRAPPERS[base], k + 1
                while k < j and (toks[k][3].startswith("-") or _ASSIGN.match(toks[k][3])):
                    k += 2 if toks[k][3] in takes else 1
                if base == "timeout" and k < j:
                    k += 1
                continue
            out.append((base, [t[3] for t in toks[k + 1:j]]))
            break
        i = j + 1
    return out


def _inner_scripts(value: str) -> list:
    """The command text inside every $(...) or `...` of one word."""
    out, i = [], 0
    while i < len(value):
        if value.startswith("$(", i):
            end = _match_close(value, i + 2, "(", ")")
            out.append(value[i + 2:end - 1]); i = end; continue
        if value[i] == "`":
            j = value.find("`", i + 1)
            if j < 0:
                break
            out.append(value[i + 1:j]); i = j + 1; continue
        i += 1
    return out


def check_reach(command: str, hosts=()) -> None:
    """Refused when the command, anywhere in it, reaches past the box (see REACH_ALWAYS and REMOTE)."""
    allowed = {h.strip().lower() for h in hosts if h and h.strip()}
    toks = _tokens(command)
    for t in toks:
        if t[0] == "word" and ("$(" in t[3] or "`" in t[3]):
            for inner in _inner_scripts(t[3]):
                check_reach(inner, hosts)
    for base, args in _simple_commands(toks):
        if base in REACH_ALWAYS:
            raise Refused(f"{base} in a job reaches past the box; run it in a turn, where the owner is asked")
        for a in args:                                   # bash .../push.sh, python3 .../push-helper.py
            if os.path.basename(a) in REACH_ALWAYS and os.path.basename(a) not in ("one", "gh"):
                raise Refused(f"{os.path.basename(a)} in a job reaches past the box; run it in a turn")
        if base == "git" and "push" in args:
            raise Refused("git push in a job; pushes go through the push helper in a turn")
        if base in ("curl", "wget") and _curl_writes(base, args):
            raise Refused(f"{base} writing to the network in a job; run it in a turn")
        if base in REMOTE:
            found = _remote_hosts(base, args)
            if not found and base in ("ssh", "sftp"):
                found = ["(no host found)"]                  # scp/rsync with no host are local copies
            for h in found:
                if h not in allowed:
                    raise Refused(f"{base} to {h} in a job; that host is not on the owner's list (CC_JOB_HOSTS)")
        if base in _SHELLS:
            for m, a in enumerate(args):
                if a.startswith("-") and not a.startswith("--") and "c" in a[1:] and m + 1 < len(args):
                    check_reach(args[m + 1], hosts)
                    break
        if base in ("eval", "xargs") and args:
            check_reach(" ".join(args), hosts)


def check_job(command: str, posture: str, settings: str | None, agent_ok=lambda path: False, hosts=None) -> str:
    """The command a job may run, or Refused with the reason. Every claude invocation (as the command
    word, after assignments and wrappers like env or nohup, or inside sh -c) gets `--settings <settings>`
    right after the word, unless it already names an agent's settings file that `agent_ok` accepts.
    `settings` None injects nothing (the box lane is off) but still refuses.
    `hosts` (2026-11-03): when given (the bridge passes CC_JOB_HOSTS), the command is first read for reach
    past the box (check_reach); None skips that check (callers that only want the claude handling)."""
    posture = posture if posture in POSTURES else "cards"
    if hosts is not None:
        check_reach(command, hosts)
    toks = _tokens(command)
    edits = []                                               # (start, end, replacement), applied from the back
    for call in _calls(toks):
        if call[0] == "shell":
            _, m = call
            inner = toks[m][3]
            new = check_job(inner, posture, settings, agent_ok)
            if new != inner:
                edits.append((toks[m][1], toks[m][2], shlex.quote(new)))
            continue
        _, w, end = call
        agent, mode, sources = _check_args([t[3] for t in toks[w + 1:end]], posture, agent_ok)
        if settings is not None and agent and not sources and setting_sources():
            edits.append((toks[w][2], toks[w][2], " --setting-sources " + shlex.quote(setting_sources())))
        if settings is not None and not agent:
            # The job's reasoner takes the turn's posture as well as its settings (2026-10-20): in auto the
            # turn runs with --permission-mode auto, so a job without a mode of its own gets the same. Before,
            # a job in the auto posture asked a card for every edit, and with no turn answering to show the
            # card the bridge refused it: two jobs of 2026-10-19 died that way overnight.
            add = " --settings " + shlex.quote(settings)
            if setting_sources() and not sources:
                add += " --setting-sources " + shlex.quote(setting_sources())
            if posture == "auto" and not mode:
                add += " --permission-mode auto"
            edits.append((toks[w][2], toks[w][2], add))
    for start, end, rep in sorted(edits, reverse=True):
        command = command[:start] + rep + command[end:]
    return command
