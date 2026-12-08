#!/usr/bin/env python3
"""Cloud Feishu digest sender for 铝研文库 (runs in GitHub Actions, 0 local resources)."""

from __future__ import annotations

import argparse
from datetime import date, datetime
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
import uuid
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")
PROJECT = Path(__file__).resolve().parent.parent
SITE = os.environ.get("SITE_URL", "https://jdydd1020.github.io").rstrip("/")
START = date(2026, 12, 2)
FEISHU_API = "https://open.feishu.cn/open-apis"


def compose(today: date) -> str:
    issue = None
    local_latest = PROJECT / "web" / "dist" / "daily-latest.json"
    if local_latest.is_file():
        try:
            cand = json.loads(local_latest.read_text(encoding="utf-8"))
            if cand.get("date") == today.isoformat():
                issue = cand
        except Exception:
            pass

    if issue is None:
        try:
            with urlopen(SITE + "/daily-latest.json", timeout=20) as resp:
                cand = json.load(resp)
            if cand.get("date") == today.isoformat():
                issue = cand
        except Exception:
            pass

    if issue:
        lines = [issue["summary"], issue["coverage"]]
        lines.extend(f"{p['id']} · {p['take']}" for p in (issue.get("papers") or []))
        lines.append(f"本期原文与证据位置　{SITE}/journals/{issue['date']}/")
    else:
        lines = [
            "截至发送时还未核实今日线上简报。",
            f"最近已发布简报　{SITE}/journals/",
        ]

    lessons = json.loads((PROJECT / "web" / "course.json").read_text(encoding="utf-8"))
    idx = max(0, (today - START).days) % len(lessons)
    lesson = lessons[idx]
    recall = lesson["recall"].removeprefix("明天")
    lines.extend(
        [
            f"今日基础题 · {lesson['title']}　{recall}",
            f"{SITE}/learn/{idx + 1}/",
            f"工程决策案例　{SITE}/decide/",
        ]
    )
    return f"铝研文库 · {today.isoformat()}\n\n" + "\n\n".join(lines)


def get_tenant_token(app_id: str, app_secret: str) -> str:
    req = Request(
        FEISHU_API + "/auth/v3/tenant_access_token/internal",
        data=json.dumps({"app_id": app_id, "app_secret": app_secret}).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urlopen(req, timeout=20) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    tok = res.get("tenant_access_token")
    if res.get("code") != 0 or not tok:
        raise RuntimeError(f"Feishu auth failed: code={res.get('code')} msg={res.get('msg')}")
    return tok


def send_text(today: date, message: str) -> str:
    app_id = os.environ["FEISHU_APP_ID"].strip()
    app_secret = os.environ["FEISHU_APP_SECRET"].strip()
    open_id = os.environ["FEISHU_OPEN_ID"].strip()

    token = get_tenant_token(app_id, app_secret)
    idem_key = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{SITE}/digest/{today.isoformat()}"))[:50]
    payload = {
        "receive_id": open_id,
        "msg_type": "text",
        "content": json.dumps({"text": message}, ensure_ascii=False),
        "uuid": idem_key,
    }
    req = Request(
        FEISHU_API + "/im/v1/messages?receive_id_type=open_id",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=utf-8",
        },
        method="POST",
    )
    with urlopen(req, timeout=25) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    if res.get("code") != 0:
        raise RuntimeError(f"Feishu send failed: code={res.get('code')} msg={res.get('msg')}")
    msg_id = (res.get("data") or {}).get("message_id", "")
    if not msg_id:
        raise RuntimeError("Feishu returned empty message_id")
    return msg_id


def main() -> int:
    parser = argparse.ArgumentParser(description="Send 铝研文库 noon Feishu digest from GitHub Actions.")
    parser.add_argument("--preview", action="store_true", help="Print composed message without sending.")
    args = parser.parse_args()

    today = datetime.now(TZ).date()
    receipt_dir = PROJECT / ".cloud_receipts"
    receipt_file = receipt_dir / f"{today.isoformat()}.json"

    if not args.preview and receipt_file.is_file():
        print(f"Already delivered for {today.isoformat()}, skipping.")
        return 0

    msg = compose(today)
    if args.preview:
        print(msg)
        return 0

    msg_id = send_text(today, msg)
    receipt_dir.mkdir(parents=True, exist_ok=True)
    receipt_file.write_text(
        json.dumps(
            {
                "date": today.isoformat(),
                "message_id": msg_id,
                "sent_at": datetime.now(TZ).isoformat(timespec="seconds"),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Delivered successfully: date={today.isoformat()} message_id={msg_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
