# OpenClaw Runbook

## 1. Prepare config file

Create `openclaw-email-intel.json`:

```json
{
  "worker_base_url": "https://temp-email-api.example.com",
  "admin_auth": "YOUR_ADMIN_PASSWORD",
  "wecom_webhook": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=YOUR_KEY",
  "state_file": "/var/lib/openclaw/email-intel-state.json",
  "pull_limit": 100,
  "max_pages": 3,
  "target_domains": ["example.com", "mail.example.com"],
  "target_addresses": [],
  "exclude_addresses": [],
  "keywords": ["验证码", "verify", "2fa", "reset", "登录"],
  "timezone": "Asia/Shanghai"
}
```

## 2. Add scheduled task in OpenClaw

Command:

```bash
python3 /path/to/repo/.claude/skills/openclaw-email-intel/scripts/poll_analyze_push.py --config /etc/openclaw/openclaw-email-intel.json
```

Recommended interval: every 60–120 seconds.

## 3. Dry-run before enabling production push

```bash
python3 /path/to/repo/.claude/skills/openclaw-email-intel/scripts/poll_analyze_push.py --config /etc/openclaw/openclaw-email-intel.json --dry-run
```

Confirm that fetched rows and extraction results match expectations.

## 4. Production verification checklist

- First run sends expected alerts.
- Second run without new emails sends no duplicates.
- New email arrival triggers exactly one WeCom message.
- Non-target domains are ignored.

## 5. Troubleshooting

- `401` from `/admin/mails`: check `admin_auth` and worker auth settings.
- Empty pull results: verify `target_domains/target_addresses` filters.
- WeCom push error: validate robot key and IP allowlist policy.
- Duplicate alerts: ensure `state_file` path is writable and persistent.
