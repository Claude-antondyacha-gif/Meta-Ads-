"""Subcommands for metaads.py."""
from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from . import VERSION
from .core import (EXIT_CONFIRM, EXIT_ERROR, EXIT_HUMAN, Graph, GraphError, Out, Stop, audit, cred_path,
                   from_minor, get_token, graph_bases, load_config, load_state, looks_like_token, money,
                   register_secret, save_config, save_state, save_token, to_minor, token_source)

REQUIRED_SCOPES = ["ads_management", "ads_read", "business_management", "pages_show_list",
                   "pages_read_engagement", "pages_manage_ads"]
ACCOUNT_STATUS = {1: "active", 2: "disabled", 3: "unsettled (unpaid balance)", 7: "pending risk review",
                  8: "pending settlement", 9: "in grace period", 100: "pending closure", 101: "closed"}


def graph(out: Out) -> Graph:
    return Graph(get_token(), out=out)


def default_account(args_account: Optional[str]) -> str:
    acc = args_account or load_config().get("account_id")
    if not acc:
        raise Stop("No ad account given. Use --account act_… or save a default with "
                   "`metaads.py connect --set-account act_…`", EXIT_HUMAN)
    return acc if acc.startswith("act_") else "act_" + acc


# ── connect / whoami / doctor ────────────────────────────────────────────────────────────────────────────────────
def _clipboard() -> str:
    system = platform.system()
    cmds = {
        "Darwin": ["pbpaste"],
        "Windows": ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
    }.get(system)
    candidates = [cmds] if cmds else [["wl-paste", "-n"], ["xclip", "-selection", "clipboard", "-o"]]
    for cmd in candidates:
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            if res.returncode == 0:
                return res.stdout
        except (OSError, subprocess.SubprocessError):
            continue
    raise Stop("Could not read the clipboard on this system. Use: metaads.py connect --from-file <file>", EXIT_HUMAN)


def _extract_token(raw: str) -> str:
    raw = (raw or "").strip()
    for line in raw.splitlines():
        line = line.strip().strip('"').strip("'")
        if "=" in line and not line.startswith("EAA"):
            line = line.split("=", 1)[1].strip().strip('"').strip("'")
        if looks_like_token(line):
            return line
    if looks_like_token(raw):
        return raw
    raise Stop("That doesn't look like a Meta access token (expected something starting with EAA, pasted alone).",
               EXIT_HUMAN)


def cmd_connect(out: Out, from_clipboard: bool, from_file: Optional[str], set_account: Optional[str]) -> int:
    if set_account:
        cfg = load_config()
        cfg["account_id"] = set_account if set_account.startswith("act_") else "act_" + set_account
        save_config(cfg)
        out.line(f"Default ad account set to {cfg['account_id']}.")
        return 0
    if from_file:
        raw = open(from_file, "r", encoding="utf-8").read()
    elif from_clipboard:
        raw = _clipboard()
    else:
        raise Stop("Use --from-clipboard (paste the token into your clipboard first) or --from-file <path>.",
                   EXIT_HUMAN)
    token = _extract_token(raw)
    register_secret(token)
    g = Graph(token, out=out)
    me = g.get("me", fields="id,name")
    p = save_token(token)
    out.line(f"Connected as {me.get('name', '?')} ({me.get('id', '?')}).")
    out.line(f"Token saved to {p} (permissions 600). It is sent only to graph.facebook.com.")
    audit("connect", {"user_id": me.get("id")})
    return 0


def cmd_whoami(out: Out) -> int:
    src = token_source()
    if not src["token"]:
        out.line("Not connected. Run: metaads.py connect --from-clipboard")
        return EXIT_HUMAN
    g = Graph(src["token"], out=out)
    me = g.get("me", fields="id,name")
    out.line(f"Connected as {me.get('name', '?')} ({me.get('id', '?')}).")
    out.line(f"Token source: {src['source']}" + (f" (mode {src['file_mode']})" if src["file_mode"] else ""))
    cfg = load_config()
    if cfg.get("account_id"):
        out.line(f"Default ad account: {cfg['account_id']}")
    return 0


def cmd_doctor(out: Out) -> int:
    out.line(f"meta-ads-toolkit {VERSION}")
    src = token_source()
    if not src["token"]:
        out.line("✗ No token. Run: metaads.py connect --from-clipboard")
        return EXIT_HUMAN
    if src["file_mode"] and src["file_mode"] != "0o600":
        out.line(f"⚠ Credentials file permissions are {src['file_mode']}, expected 0o600. "
                "Run: chmod 600 " + str(cred_path()))
    try:
        g = Graph(src["token"], out=out)
        perms = g.get("me/permissions", fields="permission,status")
        granted = {p["permission"] for p in perms.get("data", []) if p.get("status") == "granted"}
        missing = [s for s in REQUIRED_SCOPES if s not in granted]
        if missing:
            out.line("⚠ Missing scopes: " + ", ".join(missing))
        else:
            out.line("✓ All required scopes granted.")
        accounts = list(g.paginate("me/adaccounts", fields="account_id,name,account_status"))
        out.line(f"✓ Graph API reachable. {len(accounts)} ad account(s) visible.")
    except GraphError as e:
        out.line(f"✗ {e}")
        return EXIT_ERROR
    return 0


def cmd_status(out: Out, hook: bool) -> int:
    """Used by the SessionStart hook: quiet unless there is something to say."""
    src = token_source()
    if not src["token"]:
        if hook:
            out.line("Meta Ads Toolkit: not connected yet. Say \"connect my meta ads account\" to start.")
        return 0
    if hook:
        cfg = load_config()
        acc = cfg.get("account_id", "(none set)")
        out.line(f"Meta Ads Toolkit: connected. Default account: {acc}.")
    return 0


# ── accounts / campaigns ─────────────────────────────────────────────────────────────────────────────────────────
def cmd_accounts(out: Out) -> int:
    g = graph(out)
    for a in g.paginate("me/adaccounts", fields="account_id,name,account_status,currency"):
        status = ACCOUNT_STATUS.get(a.get("account_status"), str(a.get("account_status")))
        out.line(f"act_{a['account_id']}  {a.get('name', '')}  [{status}, {a.get('currency', '')}]")
    return 0


def cmd_campaigns(out: Out, account: Optional[str], active_only: bool) -> int:
    acc = default_account(account)
    g = graph(out)
    kwargs: Dict[str, Any] = {"fields": "id,name,objective,effective_status,daily_budget,lifetime_budget"}
    if active_only:
        kwargs["filtering"] = json.dumps([{"field": "effective_status", "operator": "IN", "value": ["ACTIVE"]}])
    rows = list(g.paginate(f"{acc}/campaigns", limit=200, **kwargs))
    for c in rows:
        budget = ""
        if c.get("daily_budget"):
            budget = f"${from_minor(c['daily_budget']):.2f}/day"
        elif c.get("lifetime_budget"):
            budget = f"${from_minor(c['lifetime_budget']):.2f} lifetime"
        out.line(f"{c['id']}  {c['name']}  [{c.get('objective', '')}, {c.get('effective_status', '')}]  {budget}")
    out.line(f"\n{len(rows)} campaign(s).")
    return 0


# ── reporting (read-only; this is where most day-to-day value is) ──────────────────────────────────────────────
def _week_range(since: Optional[str], until: Optional[str]) -> tuple[str, str]:
    if since and until:
        return since, until
    today = date.today()
    end = today - timedelta(days=1)
    start = end - timedelta(days=6)
    return start.isoformat(), end.isoformat()


def _lead_count(actions: List[Dict[str, Any]]) -> int:
    for a in actions or []:
        if a.get("action_type") == "lead":
            return int(float(a["value"]))
    return 0


def cmd_report(out: Out, account: Optional[str], since: Optional[str], until: Optional[str], by_campaign: bool) -> int:
    acc = default_account(account)
    g = graph(out)
    s, u = _week_range(since, until)
    fields = "spend,impressions,reach,clicks,ctr,cpc,frequency,actions"
    data = g.get(f"{acc}/insights", fields=fields, time_range=json.dumps({"since": s, "until": u}))
    rows = data.get("data", [])
    if not rows:
        out.line(f"No activity on {acc} between {s} and {u}.")
        return 0
    r = rows[0]
    spend = float(r.get("spend", 0))
    leads = _lead_count(r.get("actions"))
    cpl = spend / leads if leads else None
    out.line(f"Weekly report — {acc}")
    out.line(f"{s} .. {u}")
    out.line("-" * 40)
    out.line(f"Spend:      ${money(spend)}")
    out.line(f"Reach:      {int(float(r.get('reach', 0))):,}")
    out.line(f"Frequency:  {float(r.get('frequency', 0)):.2f}")
    out.line(f"CTR:        {float(r.get('ctr', 0)):.2f}%")
    out.line(f"Clicks:     {int(float(r.get('clicks', 0))):,}")
    out.line(f"Leads:      {leads}")
    out.line(f"CPL:        ${money(cpl)}" if cpl else "CPL:        n/a")
    if by_campaign:
        out.line("\nBy campaign:")
        camp = g.get(f"{acc}/insights", fields="campaign_name,spend,actions", level="campaign",
                     time_range=json.dumps({"since": s, "until": u}), limit=200)
        camp_rows = []
        for c in camp.get("data", []):
            c_spend = float(c.get("spend", 0))
            c_leads = _lead_count(c.get("actions"))
            camp_rows.append((c.get("campaign_name", ""), c_spend, c_leads))
        camp_rows.sort(key=lambda x: -x[1])
        for name, c_spend, c_leads in camp_rows:
            c_cpl = f"${c_spend / c_leads:.2f}" if c_leads else "n/a"
            out.line(f"  {name[:50]:50s}  ${c_spend:8.2f}  leads={c_leads:<4d}  cpl={c_cpl}")
    return 0


def cmd_insights_raw(out: Out, account: Optional[str], since: Optional[str], until: Optional[str],
                     level: Optional[str], breakdowns: Optional[str]) -> int:
    """Escape hatch: raw insights fields/breakdowns, for whatever the weekly report doesn't cover."""
    acc = default_account(account)
    g = graph(out)
    s, u = _week_range(since, until)
    kwargs: Dict[str, Any] = {"fields": "spend,impressions,reach,clicks,ctr,cpm,cpc,frequency,actions",
                             "time_range": json.dumps({"since": s, "until": u})}
    if level:
        kwargs["level"] = level
    if breakdowns:
        kwargs["breakdowns"] = breakdowns
    data = g.get(f"{acc}/insights", **kwargs)
    out.json(data)
    return 0


# ── building / activating (paused by default; spend only after explicit confirmation) ──────────────────────────
def cmd_build(out: Out, plan_path: str, validate_only: bool) -> int:
    from . import plan as P
    plan = P.load_plan(plan_path)
    checks = P.validate(plan)
    for level, section, msg in checks:
        out.line(f"[{level.upper()}] {section}: {msg}")
    errors = [c for c in checks if c[0] == "err"]
    if errors:
        out.line(f"\n{len(errors)} error(s). Fix the plan before building.")
        return EXIT_HUMAN
    out.line("\nPlan is valid.")
    if validate_only:
        return 0
    acc = default_account(plan.get("account_id"))
    g = graph(out)
    out.line(f"\nBuilding on {acc} — every object is created PAUSED. Nothing will spend yet.")
    result = P.build(g, acc, plan, out)
    out.json(result)
    audit("build", {"account": acc, "campaign_id": result.get("campaign_id")})
    out.line("\nReview the paused campaign in Ads Manager, then run "
            "`metaads.py activate --campaign <id> --confirm` when you want it live.")
    return 0


def cmd_activate(out: Out, campaign_id: str, confirm: bool) -> int:
    if not confirm:
        raise Stop("This would start spending money. Re-run with --confirm to activate "
                   f"campaign {campaign_id}.", EXIT_CONFIRM)
    g = graph(out)
    g.post(campaign_id, {"status": "ACTIVE"})
    out.line(f"Campaign {campaign_id} is now ACTIVE.")
    audit("activate", {"campaign_id": campaign_id})
    return 0


def cmd_budget(out: Out, adset_id: str, daily: Optional[float], lifetime: Optional[float], confirm: bool) -> int:
    if daily is None and lifetime is None:
        raise Stop("Give --daily <amount> or --lifetime <amount>.", EXIT_HUMAN)
    amount = daily if daily is not None else lifetime
    kind = "daily" if daily is not None else "lifetime"
    if not confirm:
        raise Stop(f"This sets a {kind} budget of ${amount:.2f} on {adset_id}, which spends real money. "
                   "Re-run with --confirm to apply it.", EXIT_CONFIRM)
    g = graph(out)
    field = "daily_budget" if daily is not None else "lifetime_budget"
    g.post(adset_id, {field: to_minor(amount)})
    out.line(f"{adset_id}: {kind} budget set to ${amount:.2f}.")
    audit("budget", {"adset_id": adset_id, "kind": kind, "amount": amount})
    return 0
