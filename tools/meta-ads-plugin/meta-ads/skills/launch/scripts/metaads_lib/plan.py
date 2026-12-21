"""A deliberately small campaign plan format + validation + paused build.

The plan is one JSON file the ads-strategist/ads-copywriter/ads-builder agents agree on. Keeping the schema
small means fewer ways for a subagent to build something broken or expensive by mistake.
"""
from __future__ import annotations

import json
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .core import Graph, Out, Stop, to_minor, EXIT_HUMAN

ALLOWED_OBJECTIVES = {"OUTCOME_LEADS", "OUTCOME_TRAFFIC", "OUTCOME_ENGAGEMENT", "OUTCOME_SALES",
                     "OUTCOME_AWARENESS"}
MAX_DAILY_BUDGET_DEFAULT = 50.0  # USD-equivalent safety ceiling; override explicitly with --max-daily

Check = Tuple[str, str, str]  # ("err" | "warn", section, message)


def load_plan(path: str) -> Dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise Stop(f"Plan file not found: {path}", EXIT_HUMAN)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise Stop(f"Plan file is not valid JSON: {e}", EXIT_HUMAN)


def validate(plan: Dict[str, Any], max_daily: float = MAX_DAILY_BUDGET_DEFAULT) -> List[Check]:
    checks: List[Check] = []

    def err(section: str, msg: str) -> None:
        checks.append(("err", section, msg))

    def warn(section: str, msg: str) -> None:
        checks.append(("warn", section, msg))

    name = plan.get("campaign_name")
    if not name or not isinstance(name, str):
        err("campaign", "campaign_name is required")

    objective = plan.get("objective")
    if objective not in ALLOWED_OBJECTIVES:
        err("campaign", f"objective must be one of {sorted(ALLOWED_OBJECTIVES)}")

    daily_budget = plan.get("daily_budget")
    if daily_budget is None:
        err("budget", "daily_budget (in your account's currency, major units) is required")
    else:
        try:
            db = float(daily_budget)
            if db <= 0:
                err("budget", "daily_budget must be positive")
            elif db > max_daily:
                err("budget", f"daily_budget {db} exceeds the safety ceiling of {max_daily} "
                              "(pass --max-daily to raise it deliberately)")
        except (TypeError, ValueError):
            err("budget", "daily_budget must be a number")

    page_id = plan.get("page_id")
    if not page_id:
        err("creative", "page_id is required (the Facebook Page to post as)")

    landing_page = plan.get("landing_page")
    if objective in ("OUTCOME_TRAFFIC", "OUTCOME_SALES", "OUTCOME_ENGAGEMENT") and not landing_page:
        warn("creative", "no landing_page set for a traffic/sales/engagement objective")
    if landing_page:
        parsed = urllib.parse.urlparse(str(landing_page))
        if parsed.scheme != "https":
            err("creative", "landing_page must be a full https:// URL")

    targeting = plan.get("targeting") or {}
    if not targeting.get("geo_locations"):
        err("audience", "targeting.geo_locations is required (at least a country)")
    age_min = targeting.get("age_min", 18)
    age_max = targeting.get("age_max", 65)
    if not (13 <= age_min <= age_max <= 65):
        err("audience", "targeting.age_min/age_max must satisfy 13 <= age_min <= age_max <= 65")

    special = plan.get("special_ad_categories") or []
    if "HOUSING" in special and (age_min != 18 or age_max != 65):
        err("compliance", "Housing special ad category requires the full 18-65 age range, no narrowing")

    ad = plan.get("ad") or {}
    if not ad.get("creative_id") and not ad.get("message") and not ad.get("headline"):
        err("creative", "ad.creative_id (to reuse an existing, already-approved creative) or "
                        "ad.message/ad.headline (to build a new link-style creative) is required")

    return checks


def build(g: Graph, account_id: str, plan: Dict[str, Any], out: Out) -> Dict[str, Any]:
    """Create campaign -> ad set -> ad, all PAUSED. Never activates anything."""
    special = plan.get("special_ad_categories") or []
    campaign = g.post(f"{account_id}/campaigns", {
        "name": plan["campaign_name"],
        "objective": plan["objective"],
        "status": "PAUSED",
        "special_ad_categories": json.dumps(special),
        "is_adset_budget_sharing_enabled": "false",  # we set budget at the ad-set level (ABO), not CBO
    })
    campaign_id = campaign["id"]
    out.line(f"Campaign created (paused): {campaign_id}")

    targeting = dict(plan.get("targeting") or {})
    targeting.setdefault("age_min", 18)
    targeting.setdefault("age_max", 65)

    optimization_goal = plan.get("optimization_goal") or {
        "OUTCOME_LEADS": "LEAD_GENERATION",
        "OUTCOME_TRAFFIC": "LINK_CLICKS",
        "OUTCOME_ENGAGEMENT": "POST_ENGAGEMENT",
        "OUTCOME_SALES": "OFFSITE_CONVERSIONS",
        "OUTCOME_AWARENESS": "REACH",
    }.get(plan["objective"], "LINK_CLICKS")

    adset_fields: Dict[str, Any] = {
        "name": plan.get("adset_name") or f"{plan['campaign_name']} - adset",
        "campaign_id": campaign_id,
        "daily_budget": to_minor(float(plan["daily_budget"])),
        "billing_event": "IMPRESSIONS",
        "optimization_goal": optimization_goal,
        "bid_strategy": plan.get("bid_strategy") or "LOWEST_COST_WITHOUT_CAP",
        "targeting": json.dumps(targeting),
        "status": "PAUSED",
    }
    promoted_object = plan.get("promoted_object")
    if promoted_object is None and optimization_goal == "LEAD_GENERATION" and plan.get("page_id"):
        promoted_object = {"page_id": plan["page_id"]}
    if promoted_object:
        adset_fields["promoted_object"] = json.dumps(promoted_object)
    if optimization_goal == "LEAD_GENERATION":
        adset_fields["destination_type"] = plan.get("destination_type") or "ON_AD"

    adset = g.post(f"{account_id}/adsets", adset_fields)
    adset_id = adset["id"]
    out.line(f"Ad set created (paused): {adset_id}")

    ad_block = plan.get("ad") or {}

    if ad_block.get("creative_id"):
        # Reuse an existing, already-approved creative (e.g. a proven video + lead form) instead of
        # inventing a new one from scratch — the small link-style builder below can't represent native
        # video/lead-form creatives, and duplicating a winning creative is usually the right call anyway.
        creative_id = ad_block["creative_id"]
        out.line(f"Reusing existing creative: {creative_id}")
    else:
        link_data: Dict[str, Any] = {
            "message": ad_block.get("message", ""),
        }
        if plan.get("landing_page"):
            link_data["link"] = plan["landing_page"]
        if ad_block.get("headline"):
            link_data["name"] = ad_block["headline"]
        if ad_block.get("call_to_action"):
            link_data["call_to_action"] = {"type": ad_block["call_to_action"]}

        creative = g.post(f"{account_id}/adcreatives", {
            "name": f"{plan['campaign_name']} - creative",
            "object_story_spec": json.dumps({"page_id": plan["page_id"], "link_data": link_data}),
        })
        creative_id = creative["id"]
        out.line(f"Creative created: {creative_id}")

    ad = g.post(f"{account_id}/ads", {
        "name": plan.get("ad_name") or f"{plan['campaign_name']} - ad",
        "adset_id": adset_id,
        "creative": json.dumps({"creative_id": creative_id}),
        "status": "PAUSED",
    })
    out.line(f"Ad created (paused): {ad['id']}")

    return {"campaign_id": campaign_id, "adset_id": adset_id, "creative_id": creative_id, "ad_id": ad["id"],
           "status": "PAUSED — nothing will spend until you run `activate --confirm`"}
