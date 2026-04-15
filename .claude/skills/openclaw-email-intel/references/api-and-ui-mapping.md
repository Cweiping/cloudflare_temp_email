# API and UI Mapping (cloudflare_temp_email)

## Relevant backend endpoints

- `GET /admin/mails?address=&limit=&offset=`
  - Header: `x-admin-auth`
  - Returns paginated mailbox rows (same list used by admin mailbox UI)
- `GET /admin/mails_unknow`
  - Optional, for unknown-address diagnostics

## Relevant frontend references

- `frontend/src/components/WebhookComponent.vue`
  - Includes WeChat Work (企业微信) preset URL and payload style
- `frontend/src/components/MailBox.vue`
  - Uses paginated fetch, supports subject/text keyword filtering in UI

## Recommended fields for alert generation

From each mail row, prioritize:

- `id`
- `address`
- `subject`
- `from`
- `to`
- `created_at`
- `text` / `message`
- `html` (fallback parsing)

## WeCom webhook payload shape

Use robot webhook API with markdown mode:

```json
{
  "msgtype": "markdown",
  "markdown": {
    "content": "..."
  }
}
```

This mirrors project UI presets while making alert formatting easier.
