#!/usr/bin/env python3
"""metaads.py — CLI for the Meta Ads Toolkit plugin.

Everything that can spend money (activate, budget) requires --confirm. `build` only ever creates
PAUSED objects. The token is never printed; see metaads_lib/core.py for the storage and transport rules.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from metaads_lib import commands as C  # noqa: E402
from metaads_lib.core import Out, Stop, scrub  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="metaads.py")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("connect", help="Save a Meta access token (never printed back).")
    c.add_argument("--from-clipboard", action="store_true")
    c.add_argument("--from-file")
    c.add_argument("--set-account")

    sub.add_parser("whoami", help="Show who the saved token belongs to.")
    sub.add_parser("doctor", help="Check token, scopes and API reachability.")

    s = sub.add_parser("status", help="Quiet status line (used by the SessionStart hook).")
    s.add_argument("--hook", action="store_true")

    sub.add_parser("accounts", help="List ad accounts visible to this token.")

    camp = sub.add_parser("campaigns", help="List campaigns on an account.")
    camp.add_argument("--account")
    camp.add_argument("--active-only", action="store_true")

    rep = sub.add_parser("report", help="Weekly performance report (spend/reach/CTR/leads/CPL).")
    rep.add_argument("--account")
    rep.add_argument("--since")
    rep.add_argument("--until")
    rep.add_argument("--by-campaign", action="store_true")

    raw = sub.add_parser("insights", help="Raw insights escape hatch (custom breakdowns/levels).")
    raw.add_argument("--account")
    raw.add_argument("--since")
    raw.add_argument("--until")
    raw.add_argument("--level")
    raw.add_argument("--breakdowns")

    b = sub.add_parser("build", help="Build a campaign from a plan JSON file. Always creates PAUSED objects.")
    b.add_argument("plan")
    b.add_argument("--validate", action="store_true", help="Only validate the plan, don't call the API.")

    a = sub.add_parser("activate", help="Turn a built (paused) campaign on. Spends money — requires --confirm.")
    a.add_argument("--campaign", required=True)
    a.add_argument("--confirm", action="store_true")

    bu = sub.add_parser("budget", help="Change an ad set's budget. Spends money — requires --confirm.")
    bu.add_argument("--adset", required=True)
    bu.add_argument("--daily", type=float)
    bu.add_argument("--lifetime", type=float)
    bu.add_argument("--confirm", action="store_true")

    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    out = Out()
    try:
        if args.cmd == "connect":
            return C.cmd_connect(out, args.from_clipboard, args.from_file, args.set_account)
        if args.cmd == "whoami":
            return C.cmd_whoami(out)
        if args.cmd == "doctor":
            return C.cmd_doctor(out)
        if args.cmd == "status":
            return C.cmd_status(out, args.hook)
        if args.cmd == "accounts":
            return C.cmd_accounts(out)
        if args.cmd == "campaigns":
            return C.cmd_campaigns(out, args.account, args.active_only)
        if args.cmd == "report":
            return C.cmd_report(out, args.account, args.since, args.until, args.by_campaign)
        if args.cmd == "insights":
            return C.cmd_insights_raw(out, args.account, args.since, args.until, args.level, args.breakdowns)
        if args.cmd == "build":
            return C.cmd_build(out, args.plan, args.validate)
        if args.cmd == "activate":
            return C.cmd_activate(out, args.campaign, args.confirm)
        if args.cmd == "budget":
            return C.cmd_budget(out, args.adset, args.daily, args.lifetime, args.confirm)
    except Stop as e:
        print(scrub(f"Error: {e}"), file=sys.stderr)
        return e.code
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
