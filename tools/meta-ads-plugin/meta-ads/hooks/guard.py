#!/usr/bin/env python3
"""PreToolUse guard of the Meta Ads Toolkit (runs before Bash, Read and Grep calls).

1. Only the ads-builder agent (or the main conversation, where the user gives confirmation) may run
   `metaads.py build` (without --validate), `activate` or `budget`.
2. Nobody reads the token file (~/.config/meta-ads/credentials.env) or prints META_ADS_TOKEN.
Never fails: any internal problem lets the call through (the CLI keeps its own safety checks).
"""
import json
import re
import shlex
import sys

VALUE_OPTS = {"--account", "--since", "--until", "--level", "--breakdowns", "--adset", "--campaign",
             "--daily", "--lifetime", "--set-account", "--from-file"}
GUARDED = {"activate", "budget"}


def subcommand(cmd: str):
    """Find `metaads.py <sub>` in a shell command; returns (sub, args) or (None, [])."""
    for part in re.split(r"&&|\|\||;|\|", cmd):
        try:
            toks = shlex.split(part)
        except ValueError:
            toks = part.split()
        for i, t in enumerate(toks):
            if t.endswith("metaads.py") or t.endswith("/metaads"):
                rest = toks[i + 1:]
                j = 0
                while j < len(rest) and rest[j].startswith("--"):
                    j += 2 if rest[j] in VALUE_OPTS else 1
                if j < len(rest):
                    return rest[j], rest[j + 1:]
    return None, []


def deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    sys.exit(0)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    tool = data.get("tool_name") or ""
    ti = data.get("tool_input") or {}
    agent = str(data.get("agent_type") or "")

    if tool in ("Read", "Grep"):
        target = str(ti.get("file_path") or ti.get("path") or "")
        if "meta-ads/credentials.env" in target.replace("\\", "/"):
            deny("Meta Ads Toolkit: the token file is private. Use `metaads.py whoami` or `doctor` to check "
                "the connection; the token itself is never shown.")
        return

    if tool != "Bash":
        return
    cmd = str(ti.get("command") or "")
    if "meta-ads/credentials.env" in cmd.replace("\\", "/") and not re.search(r"\bchmod\b", cmd):
        deny("Meta Ads Toolkit: the token file is private and is not read or printed. Use `metaads.py whoami`.")
    if re.search(r"(echo|printf|printenv|print)\b[^|;&]*\$?\{?META_ADS_TOKEN", cmd) or \
            (re.search(r"\benv\b\s*(\||$)", cmd) and "META_ADS" in cmd):
        deny("Meta Ads Toolkit: the access token is never printed.")
    if "metaads" not in cmd:
        return
    sub, args = subcommand(cmd)
    if not sub:
        return
    risky = sub in GUARDED or (sub == "build" and "--validate" not in args)
    if risky and agent and agent.split(":")[-1] != "ads-builder":
        deny(f"Meta Ads Toolkit: only the ads-builder agent runs `metaads.py {sub}`"
            + ("" if sub != "build" else " (build --validate is allowed)")
            + f". This agent is {agent}. Return your result to the main conversation instead.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        pass
