---
name: launch
description: Plan, check and build a new Meta (Facebook/Instagram) ad campaign, paused, through the Marketing API. Use when the user wants to launch, create, or set up a new campaign.
---

# Launching a campaign

This is a four-step pipeline across subagents, each handing a file to the next in a work folder
(`./ads/<campaign-slug>/`):

1. **ads-strategist** writes `strategy.md` from the user's brief.
2. **ads-copywriter** writes `copy.md` from the strategy.
3. **ads-compliance** writes `compliance.md`, flagging anything likely to get the ad rejected.
4. **ads-builder** assembles a plan JSON (see `metaads_lib/plan.py`'s `validate()` for the schema: at least
   `campaign_name`, `objective`, `daily_budget`, `page_id`, `targeting.geo_locations`, `ad.message` or
   `ad.headline`), runs `metaads.py build <plan.json> --validate` to catch problems for free, shows the
   user a plain-language summary, and only then runs the real build.

The real build (`metaads.py build <plan.json>`, without `--validate`) creates the campaign, ad set,
creative and ad, **all in `PAUSED` status**. Nothing spends money at this point, no matter the budget
written in the plan — it's just not running yet.

Spending money happens in exactly two places, and both require the user's own explicit `--confirm` after
they've stated the amount in the conversation:

- `metaads.py activate --campaign <id> --confirm` — turns the paused campaign on.
- `metaads.py budget --adset <id> --daily <amount> --confirm` — changes a budget on a live ad set.

A `PreToolUse` hook (`hooks/guard.py`) enforces that only the ads-builder agent (or the main conversation)
can run `build` without `--validate`, `activate`, or `budget` — any other subagent trying to run them is
blocked, so a strategist or copywriter accidentally wandering into spend-affecting territory can't.

Safety ceiling: `metaads_lib/plan.py` rejects a plan whose `daily_budget` exceeds 50 (in the account's
currency) unless the caller explicitly raises `max_daily` — this catches a stray extra zero before it ever
reaches Meta.
