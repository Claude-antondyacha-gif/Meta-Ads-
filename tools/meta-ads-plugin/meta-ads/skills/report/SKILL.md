---
name: report
description: Pull a weekly or custom-period performance report for a Meta ad account (spend, reach, CTR, leads, CPL, per-campaign breakdown). Use for "how's the account doing", weekly reports, or performance checks.
---

# Reporting

Read-only; never risky. Run:

    python3 "${CLAUDE_PLUGIN_ROOT}/skills/launch/scripts/metaads.py" report --account act_XXXXXXXXXX \
        --since 2026-12-07 --until 2026-12-13 --by-campaign

Omit `--since`/`--until` for the trailing 7 full days. Add `--by-campaign` for a campaign-level breakdown
sorted by spend. For a comparison against the prior period, run it twice with adjacent date ranges and
compare the two outputs yourself — the tool reports one period at a time by design, so nothing gets
silently averaged.

For anything the built-in report doesn't cover (a specific breakdown, e.g. by country or placement, or ad-
or adset-level detail), use the escape hatch:

    python3 "${CLAUDE_PLUGIN_ROOT}/skills/launch/scripts/metaads.py" insights --account act_XXXXXXXXXX \
        --level campaign --breakdowns country --since 2026-12-07 --until 2026-12-13

Both commands are read-only Graph API calls — they never touch budgets or activation status.
