#!/usr/bin/env python3

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import poll_analyze_push as m


class FakeHTTPResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class PollAnalyzePushTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state_file = str(Path(self.tmp.name) / "state.json")
        self.cfg = m.MonitorConfig(
            worker_base_url="https://worker.example.com",
            admin_auth="admin-pass",
            wecom_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=abc",
            state_file=self.state_file,
            target_domains=["example.com"],
            keywords=["verify", "验证码"],
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_analyze_extracts_code_link_keyword(self):
        mail = {
            "id": 1,
            "address": "x@example.com",
            "subject": "Verify your account",
            "text": "Your code is 123456, click https://a.example.com/v",
            "from": "noreply@test.com",
        }
        analyzed = m.analyze_mail(mail, self.cfg)
        self.assertEqual(analyzed["code"], "123456")
        self.assertEqual(analyzed["top_link"], "https://a.example.com/v")
        self.assertIn("verify", analyzed["keywords"])

    def test_run_dry_run_filters_and_no_send(self):
        page = {
            "results": [
                {
                    "id": 10,
                    "address": "a@example.com",
                    "subject": "verify login",
                    "text": "code 9988",
                    "from": "service@x.com",
                },
                {
                    "id": 11,
                    "address": "b@ignored.com",
                    "subject": "verify login",
                    "text": "code 7766",
                },
            ]
        }

        def fake_urlopen(req, timeout=20):
            url = req.full_url
            if "/admin/mails" in url:
                return FakeHTTPResponse(page)
            raise AssertionError(f"unexpected url in dry-run test: {url}")

        with patch("poll_analyze_push.request.urlopen", side_effect=fake_urlopen):
            rc = m.run(self.cfg, dry_run=True)
            self.assertEqual(rc, 0)
            self.assertFalse(Path(self.state_file).exists())

    def test_run_send_and_persist_state(self):
        page = {
            "results": [
                {
                    "id": 20,
                    "address": "a@example.com",
                    "subject": "验证码",
                    "text": "验证码 445566",
                    "from": "service@x.com",
                }
            ]
        }

        def fake_urlopen(req, timeout=20):
            url = req.full_url
            if "/admin/mails" in url:
                return FakeHTTPResponse(page)
            if "qyapi.weixin.qq.com" in url:
                body = json.loads(req.data.decode("utf-8"))
                self.assertEqual(body["msgtype"], "markdown")
                self.assertIn("445566", body["markdown"]["content"])
                return FakeHTTPResponse({"errcode": 0, "errmsg": "ok"})
            raise AssertionError(f"unexpected url in send test: {url}")

        with patch("poll_analyze_push.request.urlopen", side_effect=fake_urlopen):
            rc = m.run(self.cfg, dry_run=False)
            self.assertEqual(rc, 0)

        saved = json.loads(Path(self.state_file).read_text(encoding="utf-8"))
        self.assertEqual(saved["sent_mail_ids"], ["20"])


if __name__ == "__main__":
    unittest.main()
