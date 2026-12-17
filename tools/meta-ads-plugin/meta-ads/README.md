# Meta Ads Toolkit

A small, self-built Claude Code plugin for Meta (Facebook/Instagram) ad accounts: weekly reporting and
paused campaign building through the official Marketing API.

- Agents: `ads-strategist`, `ads-copywriter`, `ads-compliance`, `ads-builder`, `ads-analyst`.
- Skills: `setup` (connect a token), `launch` (build a paused campaign), `report` (weekly numbers).
- Safety: token stored locally at `~/.config/meta-ads/credentials.env` (mode 600), never printed; every
  request goes only to `graph.facebook.com`; campaigns are always created `PAUSED`; activating or changing
  a budget requires an explicit `--confirm` after you've stated the amount; a hook restricts who can run
  the spend-affecting subcommands.

See `DISCLAIMER.md` before connecting a real account.
