---
name: setup
description: Connect a Meta Marketing API access token to the toolkit. Use when the user wants to connect, reconnect, or check their Meta Ads connection.
---

# Connecting a Meta account

1. The user creates a user or system-user access token in Meta's Business Settings with scopes:
   `ads_management`, `ads_read`, `business_management`, `pages_show_list`, `pages_read_engagement`,
   `pages_manage_ads`. Point them to Business Settings → Users → System Users → Generate New Token if they
   don't have one yet.
2. Ask them to copy the token to their clipboard, then run:

       python3 "${CLAUDE_PLUGIN_ROOT}/skills/launch/scripts/metaads.py" connect --from-clipboard

   This calls `me` on the Graph API to confirm it works, then saves it to
   `~/.config/meta-ads/credentials.env` with permissions 600. The token is never printed, logged, or
   included in any message back to the user — only the account name/ID it resolves to.
3. If they'd rather not use the clipboard, `connect --from-file <path>` reads it from a file instead.
4. Set a default ad account once, so later commands don't need `--account` every time:

       python3 "${CLAUDE_PLUGIN_ROOT}/skills/launch/scripts/metaads.py" connect --set-account act_XXXXXXXXXX

5. `doctor` checks scopes and reachability; `whoami` shows who's connected without touching the token
   value. Use these instead of ever reading or printing the credentials file — a hook blocks that anyway.
