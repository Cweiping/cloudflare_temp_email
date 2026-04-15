---
name: openclaw-email-intel
description: Pull and analyze emails from cloudflare_temp_email on a schedule and push alerts to WeCom (企业微信). Use when Codex needs to build or operate an OpenClaw scheduled pipeline that fetches inbox messages via admin APIs, extracts verification codes/links/keywords, deduplicates alerts, and delivers concise notifications to enterprise chat robots.
---

# OpenClaw Email Intel Workflow

Use this skill to turn a running `cloudflare_temp_email` deployment into a scheduled monitoring pipeline in OpenClaw.

## 1) Confirm required inputs

Collect these values before implementation:

- Worker base URL (`https://your-worker.example.com`)
- Admin password (`x-admin-auth`)
- WeCom bot webhook URL (`https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...`)
- Target mailbox scope (address whitelist and/or domain suffix list)
- Poll interval and alert keywords

If any value is missing, stop and request it.

## 2) Use the bundled poller script

Use `scripts/poll_analyze_push.py` as the default implementation (do not rewrite from scratch unless required):

```bash
python3 .claude/skills/openclaw-email-intel/scripts/poll_analyze_push.py \
  --config /path/to/openclaw-email-intel.json
```

The script will:

1. Pull `/admin/mails` from the worker API with pagination
2. Filter by configured mailbox/domain scope
3. Extract indicators (verification code, URL, keyword hits)
4. Deduplicate using a local state file
5. Push markdown alerts to WeCom webhook

## 3) OpenClaw scheduled task pattern

In OpenClaw, configure a timed task that executes the command above.

- Start with 60-second or 120-second intervals.
- Store config outside source control.
- Persist `state_file` on durable storage (not temp filesystem).

See `references/openclaw-runbook.md` for concrete setup and troubleshooting.

## 4) Validate end-to-end before handoff

Run this sequence and confirm all pass:

```bash
python3 .claude/skills/openclaw-email-intel/scripts/test_poll_analyze_push.py
python3 .claude/skills/openclaw-email-intel/scripts/poll_analyze_push.py --config <cfg> --dry-run
python3 .claude/skills/openclaw-email-intel/scripts/poll_analyze_push.py --config <cfg>
```

Then verify:

- WeCom receives one alert per new message (no duplicates on immediate rerun)
- Keyword/code/link extraction is accurate enough for your mailbox patterns
- Scope filters exclude irrelevant addresses

## 5) Apply best practices

- Prefer `/admin/mails` pull for multi-domain centralized monitoring.
- Use short keyword list for high-signal alerts (e.g., `验证码`, `verify`, `reset`, `2fa`).
- Keep `pull_limit` conservative (50–200) and rely on frequent polling.
- Rotate admin credentials periodically.
- Keep alert body concise; deep analysis can be linked to a secondary system.

## References

- API and UI mapping: `references/api-and-ui-mapping.md`
- OpenClaw deployment playbook: `references/openclaw-runbook.md`
