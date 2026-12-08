"""Render guided practice and dated journal issues from verified public material."""
from access import ACCESS, reader_links
from datetime import date
from html import escape as e
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))

def quiz(item, station=""):
    buttons = []
    for i, (label, feedback) in enumerate(zip(item["options"], item["feedback"])):
        correct = "yes" if i == item["correct"] else "no"
        buttons.append(f'<button type="button" data-correct="{correct}" data-feedback="{e(feedback)}">{e(label)}</button>')
    return (f'<section class="practice" data-quiz data-station="{station}"><h2>试着判断</h2><p>{e(item["question"])}</p>'
            + "".join(buttons) + '<p role="status"></p></section>')

def primary(item, records):
    code = item["source"]
    return f'<p>原文定位　<a href="/source/{code}/">{code} 来源卡</a> · {e(item["locator"])}</p><p>{reader_links(records[code])}</p>'

def station_body(item, station, records):
    return (f'<h2>先弄懂这件事</h2><p>{e(item["idea"])}</p><div class="focusbox"><h2>跟着做一次</h2><p>{e(item["example"])}</p></div>'
            + primary(item, records) + quiz(item, str(station))
            + f'<section id="recall"><h2>隔天回想</h2><p>{e(item["recall"])}</p><button type="button" class="button" data-recalled="{station}" hidden>我已回想</button><p role="status" data-recall-status></p></section>'
            + '<p>读到卡住的地方，可以把自己的解释和来源编号发给学习助手，请它指出哪一步需要再看。</p>')

def reading_cards(put, out, article, records):
    cards = {}
    guides = []
    for item in read("readings.json"):
        code = item["source"]
        if code in cards or code not in records:
            raise ValueError(f"讲读来源重复或未登记 {code}")
        required = ("title", "take", "method", "observation", "meaning", "limit", "locator", "question", "answer")
        if any(not isinstance(item.get(field), str) or not item[field].strip() for field in required):
            raise ValueError(f"讲读未写完整 {code}")
        row = records[code]
        if row["可读范围"] not in {"正文已读", "摘要已读"}:
            raise ValueError(f"讲读需要可核对的摘要或正文 {code}")
        route = f"/learn/papers/{code}/"
        body = f'<p class="intro">{e(item["take"])}</p>'
        for title, key in (("研究怎样比较", "method"), ("观察到了什么", "observation"),
                           ("怎样理解这个结果", "meaning"), ("结论适用于哪里", "limit")):
            body += f'<h2>{title}</h2><p>{e(item[key])}</p>'
        body += (f'<section class="practice"><h2>合上讲义想一想</h2><p>{e(item["question"])}</p>'
                 f'<details><summary>查看参考答案</summary><p>{e(item["answer"])}</p></details></section>'
                 f'<h2>文献出处</h2><p><cite>{e(row["原始题名"])}</cite></p>'
                 f'<p>{e(row["作者或机构"])} · {e(row["年份或版本"])} · {e(row["可读范围"])}</p>'
                 f'<p>{e(item["locator"])}</p><p><a href="/source/{code}/">{code} 来源记录</a> · '
                 f'{reader_links(row)}</p>'
                 '<p><a href="/learn/papers/">返回文献核心知识</a></p>')
        linked = {address for _, address in ACCESS.get(code, {}).get("links", [])}
        if item.get("companion") and item["companion"] not in linked:
            body += f'<p><a href="{e(item["companion"])}">作者机构公开报告（日文 PDF）</a></p>'
        put(out, route, article(item["title"], body, "learn", "文献核心知识"))
        cards[code] = f'<li><a href="{route}"><b>{e(item["title"])}</b><span>{e(item["take"])}</span></a></li>'
        guides.append(dict(title=item["title"], url=route, label="文献讲读", refs=[code],
                           text=" ".join([code, row["原始题名"], *(item[field] for field in required)])))
    return cards, guides

def practice_pages(put, out, article, records):
    cards, guides = [], []
    for case in read("cases.json"):
        route = "/decide/" + case["slug"] + "/"
        source = primary(case, records)
        checks = "".join(f'<label><input type="checkbox" data-next="{e(gap)}">{e(check)}</label>' for check, gap in zip(case["checks"],case["gaps"]))
        attrs = " ".join(f'data-{key}="{e(case[key])}"' for key in ["partial","ready","next","limit"])
        body = (f'<p class="intro">{e(case["idea"])}</p>' + source
                + f'<section class="practice" data-evidence {attrs}><h2>你手上有哪些证据？</h2><p>勾选已取得的记录，查看现在能判断什么，以及下一步优先查什么。</p>{checks}<div role="status"></div></section>'
                + quiz(case) + '<p>把证据缺口带给学习助手，可以继续追问还应怎样取样或复核。</p><p><a href="/decide/">选择其他问题</a> · <a href="/reference/">查阅证据速查卡</a></p>')
        put(out,route,article(case["problem"],body,"decide","决策参考"))
        cards.append(f'<li><a href="{route}"><b>{e(case["title"])}</b><span>{e(case["problem"])}</span></a></li>')
        guides.append(dict(title=case["problem"],url=route,label="决策参考",text=" ".join([case["problem"],case["title"],case["idea"],case["locator"]])))
    put(out,"decide",article("用证据判断下一步",'<p class="intro">选一个接近你手头工作的情境，逐项核对证据。你会得到一条可以解释的初步判断、一项下一步行动，以及所依据的原文。</p><ul class="stations topiclist">'+''.join(cards)+'</ul>',"decide","决策参考"))
    put(out,"reference",article("工程判断随手查",'<dl><dt>观察</dt><dd>写清材料、对象、位置以及实际测得什么。</dd><dt>可比条件</dt><dd>逐项对齐材料状态、工序、取样与测量方法。</dd><dt>依据</dt><dd>记下来源编号、原文章节、图表以及支持哪一句话。</dd><dt>下一步</dt><dd>写一个能排除其他解释的核查，再注明仍然未知的部分。</dd></dl><p><a href="/decide/">在三个案例上试用</a> · <a href="/learn/foundations/">返回基础课</a></p>',"decide","证据速查"))
    return guides

def journal_pages(put, out, article, records, cards):
    journals = {j["issn"]: j for j in read("journals.json")}
    issues = sorted((ROOT/"bulletins").glob("*.json"), reverse=True)
    archive, guides, seen = [], [], set()
    latest = ""
    for path in issues:
        issue = read(path)
        day = date.fromisoformat(issue["date"]).isoformat()
        if day != path.stem:
            raise ValueError("日报日期与文件名不一致")
        route = f"/journals/{day}/"
        body = f'<p class="intro">{e(issue["summary"])}</p><p>{e(issue["coverage"])}</p>'
        for paper in issue["papers"]:
            code, doi = paper["id"], paper["doi"].lower()
            if doi in seen or records[code]["原始链接"] != paper["url"]:
                raise ValueError(f"重复论文或来源卡不符 {code}")
            if code not in cards:
                raise ValueError(f"日报论文缺少站内中文讲读 {code}")
            seen.add(doi)
            body += (f'<h2>{e(paper["title"])}</h2><p class="source-meta">{e(journals[paper["journal"]]["title"])} · {e(paper["date"])}</p>'
                     f'<p><a href="/learn/papers/{code}/">读这篇论文的中文讲解</a></p><p>{e(paper["take"])}</p><p>适用范围　{e(paper["limit"])}</p><p><a href="/source/{code}/">{code} 来源卡</a> · {e(paper["locator"])}</p><p>{reader_links(records[code])}</p>')
        if not latest:
            (out/"daily-latest.json").write_text(json.dumps(issue, ensure_ascii=False), encoding="utf-8")
            latest = f'<div class="focusbox"><h2>{day} 知识简报</h2><p>{e(issue["summary"])}</p><a class="button" href="{route}">读本期简报</a></div>'
        archive.append(f'<li><a href="{route}">{day} · {len(issue["papers"])} 篇入库</a></li>')
        put(out, route, article(day+" 知识简报",body+'<p><a href="/journals/">返回期刊与日报</a></p>',"journals","期刊日报"))
    directory = "".join(f'<li><a href="{e(j["url"])}"><b>{e(j["title"])}</b><span>ISSN {e(j["issn"])} · {e(j["publisher"])}</span></a><p>{e(j["note"])}</p></li>' for j in journals.values())
    put(out,"journals",article("期刊与日报",latest+'<h2>关注的期刊</h2><ul class="stations topiclist">'+directory+'</ul><h2>往期简报</h2><ul>'+''.join(archive)+'</ul>',"journals","期刊与日报"))
    guides.append(dict(title="期刊与每日知识简报",url="/journals/",label="期刊",text="期刊 论文 日报 每日更新 "+" ".join(j["title"] for j in journals.values())))
    return guides

