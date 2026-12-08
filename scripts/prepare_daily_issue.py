#!/usr/bin/env python3
"""Programmatic morning journal check & static site build for 铝研文库.

Runs via launchd at 10:50 Asia/Shanghai (low memory, ~20MB peak, exits on completion):
1. Checks Crossref for the 3 Crossref-indexed journals + editorial TOC for journal #4.
2. Deduplicates by DOI (case-insensitive) & title against 公开来源索引.csv and web/bulletins/.
3. Keyword pre-filters civil aluminium / rolling / metallurgy candidates (0 tokens).
4. Calls DeepSeek (`deepseek-chat`) ONCE only if high-relevance candidates exist.
5. Updates 公开来源索引.csv (+ 公开来源总表.xlsx if openpyxl available),
   web/bulletins/YYYY-MM-DD.json, web/readings.json, and runs web/build.py.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import fcntl
import html
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")
PROJECT_DIR = pathlib.Path(__file__).resolve().parent.parent
WEB_DIR = PROJECT_DIR / "web"
BULLETINS_DIR = WEB_DIR / "bulletins"
JOURNALS_JSON = WEB_DIR / "journals.json"
READINGS_JSON = WEB_DIR / "readings.json"
CSV_PATH = PROJECT_DIR / "公开来源索引.csv"
XLSX_PATH = PROJECT_DIR / "公开来源总表.xlsx"
BUILD_PY = WEB_DIR / "build.py"

SECRETS_FILE = pathlib.Path(
    "/Users/jdydd/Documents/work/项目/数据统计程序/production-main/config/secrets.env"
)
_DEFAULT_LOG_DIR = (
    pathlib.Path("/tmp/al_library_logs")
    if os.environ.get("GITHUB_ACTIONS") == "true"
    else pathlib.Path("/Users/jdydd/Documents/gemini/定时任务归档/logs")
)
LOG_DIR = _DEFAULT_LOG_DIR
LOG_FILE = LOG_DIR / "al_library_morning_prepare.log"
LOCK_FILE = LOG_DIR / "al_library_morning_prepare.lock"
MAX_LOG_BYTES = 512 * 1024

CROSSREF_ISSNS = {"1004-0609", "1003-6326", "1073-5623"}
AL_KEYWORDS_RE = re.compile(
    r"(alumini?um|\bAA\s?[1-8]\d{3}\b|\bAl[\-–—](?:Mg|Si|Cu|Zn|Mn|Fe|Li|Sc|Zr|Er)|\b[1-8]\d{3}\s*alloy|铝合金|铝板|铝带|铝箔|热轧|冷轧|轧制|退火|再结晶|织构|板形|复脱|复合板|钎焊|铝加工)",
    re.IGNORECASE,
)


def log(msg: str) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    if LOG_FILE.exists() and LOG_FILE.stat().st_size > MAX_LOG_BYTES:
        tail = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()[-300:]
        LOG_FILE.write_text("\n".join(tail) + "\n", encoding="utf-8")
    ts = dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_deepseek_key() -> str:
    env_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if env_key:
        return env_key
    if not SECRETS_FILE.is_file():
        return ""
    for line in SECRETS_FILE.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        if k.strip() == "DEEPSEEK_API_KEY":
            return v.strip().strip("'\"")
    return ""


def http_get_json(url: str, timeout: int = 25) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "AluminiumEngineeringLibrary/1.0 (mailto:local-maintainer@example.com)"
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def http_get_text(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        for enc in ("utf-8", "gb18030", "gbk"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")


def load_existing_index() -> tuple[set[str], set[str], int]:
    dois: set[str] = set()
    titles: set[str] = set()
    max_j = 0
    if CSV_PATH.is_file():
        with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                rid = str(row.get("编号") or "").strip()
                m = re.match(r"^J(\d+)$", rid)
                if m:
                    max_j = max(max_j, int(m.group(1)))
                title = str(row.get("原始题名") or "").strip().lower()
                if title:
                    titles.add(title)
                link = str(row.get("原始链接") or "").strip().lower()
                dm = re.search(r"(10\.\d{4,9}/[^\s\"'<>]+)", link)
                if dm:
                    dois.add(urllib.parse.unquote(dm.group(1)).lower())
    for bf in sorted(BULLETINS_DIR.glob("202?-??-??.json")):
        try:
            b = json.loads(bf.read_text(encoding="utf-8"))
            for p in b.get("papers") or []:
                if p.get("doi"):
                    dois.add(str(p["doi"]).strip().lower())
                if p.get("title"):
                    titles.add(str(p["title"]).strip().lower())
                m = re.match(r"^J(\d+)$", str(p.get("id") or ""))
                if m:
                    max_j = max(max_j, int(m.group(1)))
        except Exception:
            pass
    return dois, titles, max_j


def fetch_crossref_journal(issn: str, since_date: str) -> tuple[list[dict[str, Any]], int, str]:
    """Query Crossref /journals/{issn}/works with serial backoff. Returns (items, unique_doi_count, status_note)."""
    items: list[dict[str, Any]] = []
    seen_dois: set[str] = set()
    cursor = "*"
    for page in range(3):
        url = (
            f"https://api.crossref.org/journals/{issn}/works"
            f"?filter=from-index-date:{since_date}&rows=100&sort=indexed&order=desc"
            f"&cursor={urllib.parse.quote(cursor)}"
        )
        try:
            data = http_get_json(url, timeout=25)
        except Exception as exc:
            return items, len(seen_dois), f"Crossref查询异常({type(exc).__name__})"
        msg = data.get("message") or {}
        batch = msg.get("items") or []
        if not batch:
            break
        for w in batch:
            doi = str(w.get("DOI") or "").strip().lower()
            if doi and doi in seen_dois:
                continue
            if doi:
                seen_dois.add(doi)
            title_list = w.get("title") or []
            title = html.unescape(title_list[0]).strip() if title_list else ""
            abstract = re.sub(r"<[^>]+>", " ", str(w.get("abstract") or "")).strip()
            authors = []
            for a in (w.get("author") or [])[:8]:
                nm = " ".join(filter(None, [a.get("given"), a.get("family")])).strip()
                if nm:
                    authors.append(nm)
            pub_parts = (
                (w.get("published-online") or {}).get("date-parts")
                or (w.get("published-print") or {}).get("date-parts")
                or (w.get("issued") or {}).get("date-parts")
                or [[]]
            )[0]
            pub_date = "-".join(f"{int(x):02d}" for x in pub_parts) if pub_parts else ""
            items.append(
                {
                    "journal": issn,
                    "doi": str(w.get("DOI") or "").strip(),
                    "title": title,
                    "authors": "、".join(authors),
                    "pub_date": pub_date,
                    "url": str(w.get("URL") or (f"https://doi.org/{w.get('DOI')}" if w.get("DOI") else "")),
                    "abstract": abstract[:1000],
                    "volume": str(w.get("volume") or ""),
                    "issue": str(w.get("issue") or ""),
                    "page": str(w.get("page") or ""),
                }
            )
        next_cursor = msg.get("next-cursor")
        if not next_cursor or len(batch) < 100:
            break
        cursor = next_cursor
        time.sleep(0.6)
    return items, len(seen_dois), "ok"


def fetch_fourth_journal_toc(url: str) -> tuple[list[dict[str, Any]], str]:
    try:
        page = http_get_text(url, timeout=20)
        m_issue = re.search(r"(\d{4}年\s*第\s*\d+\s*卷\s*第\s*\d+\s*期|第\s*\d+\s*卷\s*第\s*\d+\s*期)", page)
        issue_label = m_issue.group(1) if m_issue else "官网目录已访问"
        # Extract candidate article titles if present
        titles = re.findall(r'class="[^"]*title[^"]*"[^>]*>([^<]{8,120})<', page, re.IGNORECASE)
        items = [
            {
                "journal": "2096-2983",
                "doi": "",
                "title": html.unescape(t).strip(),
                "authors": "",
                "pub_date": "",
                "url": url,
                "abstract": "",
            }
            for t in titles[:20]
        ]
        return items, f"最新目录：{issue_label}（提取题录 {len(items)} 条）"
    except Exception as exc:
        return [], f"编辑部目录暂不可读（{type(exc).__name__}）"


def call_deepseek_curate(
    api_key: str,
    today_str: str,
    candidates: list[dict[str, Any]],
    coverage_raw: str,
    next_j_num: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    system_prompt = """你是「铝研文库」工程知识库编辑。你只输出严格的 JSON 对象。
任务：从候选论文中严格筛选适合入库的【民用铝加工、铝合金材料学、热轧/冷轧/退火/织构/复合/表面缺陷】论文（宁缺毋滥，每次最多选 2 篇；若均不合适或缺少可核摘要/数据，papers 返回空数组 []）。

严格要求：
1. 绝不编造任何未在候选元数据/摘要中出现的数字、图表编号或结论！仅核到摘要时，readable_scope 填 "摘要已核"，locator 填 "摘要"。
2. 区分新发表与历史补录，日期字段如实标注。
3. 为每篇入选论文同时给出 `paper`（用于 bulletin）、`reading`（独立可读中文讲读+自测题）、`csv_row`（用于公开来源索引 15 列）。

输出 JSON Schema:
{
  "summary": "一句客观中文总述（如：截至北京时间 11:00，……）",
  "papers": [
    {
      "id": "J05",
      "journal": "ISSN",
      "doi": "DOI",
      "date": "2026-12-08 在线首发 / 或历史补录说明",
      "title": "原始题名",
      "authors": "作者列表",
      "url": "原始链接",
      "locator": "摘要 或 具体章节",
      "take": "一句话核心结论（仅基于核实内容）",
      "limit": "适用范围与边界条件",
      "topic": "期刊论文",
      "process": "热轧；冷轧；退火",
      "product": "铝合金板材",
      "readable_scope": "摘要已核",
      "question_answered": "能回答的工程问题",
      "reading": {
        "source": "J05",
        "title": "中文讲读标题",
        "take": "一句话核心结论",
        "method": "比较了什么与试验方法",
        "observation": "核实到的观察与数据",
        "meaning": "通俗工程解释",
        "limit": "适用范围与边界",
        "locator": "摘要",
        "question": "一道自测题",
        "answer": "自测题参考答案"
      }
    }
  ]
}"""

    payload = {
        "today": today_str,
        "next_id": f"J{next_j_num:02d}",
        "coverage_raw": coverage_raw,
        "candidates": candidates[:15],
    }
    body = {
        "model": "deepseek-chat",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0,
        "max_tokens": 3000,
    }
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return json.loads(data["choices"][0]["message"]["content"]), (data.get("usage") or {})


def sync_csv_to_xlsx() -> None:
    try:
        import openpyxl  # type: ignore
    except ImportError:
        log("INFO: openpyxl not installed; skipping xlsx mirror (CSV updated).")
        return
    if not CSV_PATH.is_file():
        return
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "公开来源总表"
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.reader(f):
            ws.append(row)
    wb.save(XLSX_PATH)


def main() -> int:
    parser = argparse.ArgumentParser(description="Programmatic morning journal check & build for 铝研文库.")
    parser.add_argument("--dry-run", action="store_true", help="Check journals and print plan without writing or building.")
    parser.add_argument("--date", default="", help="Override date YYYY-MM-DD.")
    parser.add_argument("--force", action="store_true", help="Re-run even if today's bulletin already exists.")
    args = parser.parse_args()

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with LOCK_FILE.open("a", encoding="utf-8") as lock_fp:
        try:
            fcntl.flock(lock_fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("SKIP: another prepare_daily_issue instance is running.")
            return 0

        now = dt.datetime.now(TZ)
        today = dt.date.fromisoformat(args.date) if args.date else now.date()
        today_str = today.isoformat()
        bulletin_path = BULLETINS_DIR / f"{today_str}.json"
        latest_dist = WEB_DIR / "dist" / "daily-latest.json"

        if not args.force and not args.dry_run and bulletin_path.is_file() and latest_dist.is_file():
            try:
                if json.loads(latest_dist.read_text(encoding="utf-8")).get("date") == today_str:
                    log(f"OK: {today_str} bulletin & dist already built, nothing to do.")
                    return 0
            except Exception:
                pass

        since_date = (today - dt.timedelta(days=7)).isoformat()
        log(f"START date={today_str} since={since_date} dry_run={args.dry_run}")

        journals = json.loads(JOURNALS_JSON.read_text(encoding="utf-8"))
        existing_dois, existing_titles, max_j = load_existing_index()
        log(f"INDEX loaded: dois={len(existing_dois)}, titles={len(existing_titles)}, max_id=J{max_j:02d}")

        all_candidates: list[dict[str, Any]] = []
        cov_parts: list[str] = []

        for j in journals:
            issn = j["issn"]
            title = j["title"]
            if issn in CROSSREF_ISSNS:
                works, doi_cnt, status = fetch_crossref_journal(issn, since_date)
                matched = []
                for w in works:
                    d_low = w["doi"].lower()
                    t_low = w["title"].lower()
                    if (d_low and d_low in existing_dois) or (t_low and t_low in existing_titles):
                        continue
                    blob = f"{w['title']} {w['abstract']}"
                    if AL_KEYWORDS_RE.search(blob):
                        matched.append(w)
                all_candidates.extend(matched)
                if status == "ok":
                    cov_parts.append(f"《{title}》({issn})自 {since_date} 起 Crossref 索引变动 {doi_cnt} 篇，初筛铝加工候选 {len(matched)} 篇。")
                else:
                    cov_parts.append(f"《{title}》({issn}) {status}。")
            else:
                works4, note4 = fetch_fourth_journal_toc(j["url"])
                matched4 = [
                    w for w in works4
                    if w["title"].lower() not in existing_titles and AL_KEYWORDS_RE.search(w["title"])
                ]
                all_candidates.extend(matched4)
                cov_parts.append(f"《{title}》({issn}){note4}，初筛候选 {len(matched4)} 篇。")

        coverage_str = " ".join(cov_parts)
        log(f"COVERAGE: {coverage_str}")
        log(f"PREFILTERED candidates={len(all_candidates)}")

        # Prefer candidates that have an abstract so we never hallucinate from title-only records
        curatable = [c for c in all_candidates if c.get("abstract")]
        title_only_cnt = len(all_candidates) - len(curatable)
        if title_only_cnt > 0:
            coverage_str += f" 另有 {title_only_cnt} 篇仅见题录无公开摘要，暂列待核未入库。"

        selected_papers: list[dict[str, Any]] = []
        summary_str = f"截至北京时间 {now.strftime('%H:%M')}，四刊可核实的记录中，未发现新的、带可核摘要的民用铝加工论文，本期保留既有馆藏与讲读。"
        llm_usage: dict[str, Any] = {}

        if curatable:
            api_key = load_deepseek_key()
            if api_key:
                log(f"Calling deepseek-chat on {len(curatable)} abstract-bearing candidates...")
                res, llm_usage = call_deepseek_curate(api_key, today_str, curatable, coverage_str, max_j + 1)
                log(f"DeepSeek usage={llm_usage}")
                if res.get("summary"):
                    summary_str = str(res["summary"]).strip()
                selected_papers = (res.get("papers") or [])[:2]
            else:
                log("WARN: DEEPSEEK_API_KEY missing; falling back to 0-addition bulletin.")
        else:
            log("0 abstract-bearing candidates -> SKIPPED LLM (0 tokens).")

        log(f"PLAN: selected_papers={len(selected_papers)}, summary={summary_str}")
        if args.dry_run:
            log("[DRY-RUN] Skipping CSV/JSON writes and web/build.py.")
            return 0

        # Write new rows to CSV + readings.json
        bulletin_papers: list[dict[str, Any]] = []
        if selected_papers:
            readings = json.loads(READINGS_JSON.read_text(encoding="utf-8"))
            new_csv_rows: list[list[str]] = []
            cur_j = max_j
            for p in selected_papers:
                cur_j += 1
                pid = f"J{cur_j:02d}"
                bulletin_papers.append(
                    {
                        "id": pid,
                        "journal": str(p.get("journal") or ""),
                        "doi": str(p.get("doi") or ""),
                        "date": str(p.get("date") or today_str),
                        "title": str(p.get("title") or ""),
                        "authors": str(p.get("authors") or ""),
                        "url": str(p.get("url") or ""),
                        "locator": str(p.get("locator") or "摘要"),
                        "take": str(p.get("take") or ""),
                        "limit": str(p.get("limit") or ""),
                    }
                )
                new_csv_rows.append(
                    [
                        pid,
                        str(p.get("topic") or "期刊论文"),
                        str(p.get("process") or "轧制"),
                        str(p.get("product") or "铝合金板材"),
                        str(p.get("title") or ""),
                        str(p.get("authors") or ""),
                        str(p.get("date") or today_str),
                        "论文",
                        str(p.get("readable_scope") or "摘要已核"),
                        str(p.get("locator") or "摘要"),
                        str(p.get("question_answered") or ""),
                        str(p.get("limit") or ""),
                        str(p.get("url") or ""),
                        "不适用",
                        today_str,
                    ]
                )
                rd = p.get("reading")
                if isinstance(rd, dict):
                    rd["source"] = pid
                    readings.append(rd)

            with CSV_PATH.open("a", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, quoting=csv.QUOTE_ALL)
                w.writerows(new_csv_rows)
            sync_csv_to_xlsx()
            READINGS_JSON.write_text(json.dumps(readings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        bulletin_obj = {
            "date": today_str,
            "summary": summary_str,
            "coverage": coverage_str,
            "papers": bulletin_papers,
        }
        BULLETINS_DIR.mkdir(parents=True, exist_ok=True)
        bulletin_path.write_text(json.dumps(bulletin_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        log(f"WROTE {bulletin_path}")

        # Build static site
        proc = subprocess.run(
            [sys.executable, str(BUILD_PY)],
            cwd=str(PROJECT_DIR),
            text=True,
            capture_output=True,
            timeout=90,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"web/build.py failed: {proc.stderr or proc.stdout}")
        log(f"BUILD OK: {proc.stdout.strip()[:200]}")

        # Verify dist/daily-latest.json
        latest = json.loads(latest_dist.read_text(encoding="utf-8"))
        if latest.get("date") != today_str:
            raise RuntimeError(f"daily-latest.json date mismatch: {latest.get('date')} != {today_str}")
        log(f"VERIFIED dist/daily-latest.json date={today_str} papers={len(latest.get('papers') or [])}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
