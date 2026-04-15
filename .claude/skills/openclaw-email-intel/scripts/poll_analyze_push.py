#!/usr/bin/env python3
"""Scheduled pull/analyze/push pipeline for cloudflare_temp_email -> WeCom."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib import parse, request


CODE_PATTERN = re.compile(r"(?<!\d)(\d{4,8})(?!\d)")
URL_PATTERN = re.compile(r"https?://[^\s\])\">]+", re.IGNORECASE)


@dataclass
class MonitorConfig:
    worker_base_url: str
    admin_auth: str
    wecom_webhook: str
    state_file: str
    pull_limit: int = 100
    max_pages: int = 3
    target_domains: list[str] | None = None
    target_addresses: list[str] | None = None
    exclude_addresses: list[str] | None = None
    keywords: list[str] | None = None
    timezone_name: str = "UTC"


def load_config(path: str) -> MonitorConfig:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return MonitorConfig(
        worker_base_url=str(raw["worker_base_url"]).rstrip("/"),
        admin_auth=str(raw["admin_auth"]),
        wecom_webhook=str(raw["wecom_webhook"]),
        state_file=str(raw["state_file"]),
        pull_limit=int(raw.get("pull_limit", 100)),
        max_pages=int(raw.get("max_pages", 3)),
        target_domains=[d.lower() for d in raw.get("target_domains", [])],
        target_addresses=[a.lower() for a in raw.get("target_addresses", [])],
        exclude_addresses=[a.lower() for a in raw.get("exclude_addresses", [])],
        keywords=[k.lower() for k in raw.get("keywords", [])],
        timezone_name=str(raw.get("timezone", "UTC")),
    )


def _http_json(url: str, headers: dict[str, str], method: str = "GET", body: dict[str, Any] | None = None) -> Any:
    data: bytes | None = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    req = request.Request(url, method=method, headers=headers, data=data)
    with request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_admin_mails(cfg: MonitorConfig) -> list[dict[str, Any]]:
    all_rows: list[dict[str, Any]] = []
    for page in range(cfg.max_pages):
        offset = page * cfg.pull_limit
        query = parse.urlencode({"limit": cfg.pull_limit, "offset": offset})
        url = f"{cfg.worker_base_url}/admin/mails?{query}"
        data = _http_json(url, headers={"x-admin-auth": cfg.admin_auth})
        rows = data.get("results", [])
        if not rows:
            break
        all_rows.extend(rows)
        if len(rows) < cfg.pull_limit:
            break
    return all_rows


def load_state(path: str) -> set[str]:
    state_path = Path(path)
    if not state_path.exists():
        return set()
    raw = json.loads(state_path.read_text(encoding="utf-8"))
    ids = raw.get("sent_mail_ids", [])
    return {str(v) for v in ids}


def save_state(path: str, sent_ids: set[str]) -> None:
    state_path = Path(path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"sent_mail_ids": sorted(sent_ids), "updated_at": datetime.now(timezone.utc).isoformat()}
    state_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def address_allowed(address: str, cfg: MonitorConfig) -> bool:
    lowered = (address or "").lower()
    if cfg.exclude_addresses and lowered in cfg.exclude_addresses:
        return False
    if cfg.target_addresses and lowered in cfg.target_addresses:
        return True
    if cfg.target_domains:
        return any(lowered.endswith(f"@{domain}") for domain in cfg.target_domains)
    if cfg.target_addresses:
        return False
    return True


def _best_text(mail: dict[str, Any]) -> str:
    return str(mail.get("text") or mail.get("message") or mail.get("html") or "")


def analyze_mail(mail: dict[str, Any], cfg: MonitorConfig) -> dict[str, Any]:
    content = _best_text(mail)
    subject = str(mail.get("subject") or "")
    merged = f"{subject}\n{content}".lower()

    codes = CODE_PATTERN.findall(merged)
    links = URL_PATTERN.findall(content)
    keyword_hits = [kw for kw in (cfg.keywords or []) if kw in merged]

    return {
        "mail_id": str(mail.get("id")),
        "address": str(mail.get("address") or ""),
        "subject": subject.strip() or "(no-subject)",
        "from": str(mail.get("from") or "unknown"),
        "to": str(mail.get("to") or "unknown"),
        "created_at": str(mail.get("created_at") or ""),
        "code": codes[0] if codes else "",
        "top_link": links[0] if links else "",
        "keywords": keyword_hits,
    }


def to_wecom_markdown(items: list[dict[str, Any]]) -> str:
    lines = [
        "## 📬 Temp Email 监控告警",
        f"> 新邮件数量: **{len(items)}**",
        "",
    ]
    for idx, item in enumerate(items[:10], start=1):
        kws = ", ".join(item["keywords"]) if item["keywords"] else "-"
        code = item["code"] or "-"
        link = item["top_link"] or "-"
        lines.extend(
            [
                f"### {idx}. {item['subject']}",
                f"- 地址: `{item['address']}`",
                f"- 发件人: `{item['from']}`",
                f"- 关键词: `{kws}`",
                f"- 验证码: `{code}`",
                f"- 链接: {link}",
                "",
            ]
        )
    if len(items) > 10:
        lines.append(f"> 其余 {len(items) - 10} 封已省略，请在后台查看。")
    return "\n".join(lines)


def send_wecom(cfg: MonitorConfig, markdown_text: str) -> Any:
    payload = {"msgtype": "markdown", "markdown": {"content": markdown_text}}
    return _http_json(
        cfg.wecom_webhook,
        method="POST",
        headers={"Content-Type": "application/json"},
        body=payload,
    )


def run(cfg: MonitorConfig, dry_run: bool = False) -> int:
    sent_ids = load_state(cfg.state_file)
    rows = fetch_admin_mails(cfg)

    fresh = []
    next_sent = set(sent_ids)
    for row in rows:
        mail_id = str(row.get("id"))
        addr = str(row.get("address") or "")
        if mail_id in sent_ids:
            continue
        if not address_allowed(addr, cfg):
            continue
        analyzed = analyze_mail(row, cfg)
        if cfg.keywords and not analyzed["keywords"] and not analyzed["code"]:
            continue
        fresh.append(analyzed)
        next_sent.add(mail_id)

    print(f"Fetched={len(rows)} Fresh={len(fresh)}")
    if not fresh:
        return 0

    markdown_text = to_wecom_markdown(fresh)
    if dry_run:
        print("[DRY-RUN] WeCom markdown payload preview:\n")
        print(markdown_text)
        return 0

    resp = send_wecom(cfg, markdown_text)
    if int(resp.get("errcode", -1)) != 0:
        print(f"WeCom push failed: {resp}", file=sys.stderr)
        return 2

    save_state(cfg.state_file, next_sent)
    print("WeCom push success.")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Poll cloudflare_temp_email and push analyzed alerts to WeCom")
    parser.add_argument("--config", required=True, help="Path to JSON config file")
    parser.add_argument("--dry-run", action="store_true", help="Fetch and analyze but do not send")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    cfg = load_config(args.config)
    return run(cfg, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
