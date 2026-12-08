"""Build the public site from the maintained project documents (Python 3)."""
import csv
from topics import load_topics
from access import ACCESS, source_access
import study
import textbook
from html import escape
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent if (ROOT.parent/"公开来源索引.csv").is_file() else ROOT/"public-inputs"
DOCS = {
    "map": "铝轧延行业资料地图.md",
    "learn": "材料学入门阅读路线.md",
    "sag": "抗下垂_学习讲义.md",
    "gaps": "待补资料清单.md",
    "experiment": "抗下垂_Agent知识条目.md",
}
ROUTES = {filename: "/" + key + "/" for key, filename in DOCS.items()}
ROUTES[DOCS["learn"]] = "/learn/foundations/"
ROUTES.update({"公开来源总表.xlsx": "/#library", "公开来源索引.csv": "/sources.csv"})
ICONS = {
 "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
 "book": '<path d="M3 4q5-2 9 2 4-4 9-2v15q-5-2-9 2-4-4-9-2zM12 6v15"/>',
 "map": '<path d="m2 5 7-3 6 3 7-3v16l-7 3-6-3-7 3zM9 2v16m6-13v16"/>',
 "layers": '<path d="m2 8 10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5"/>',
 "arrow": '<path d="M5 12h14m-6-6 6 6-6 6"/>',
}
def icon(key):
    return f'<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{ICONS[key]}</svg>'

def url(path):
    if path in ROUTES:
        return escape(ROUTES[path], quote=True)
    if urlsplit(path).scheme != "https":
        raise ValueError(f"Unmapped document link {path}")
    return escape(path, quote=True)

def ref(match):
    code = match.group(0)
    if code not in records:
        return code
    return f'<a href="/source/{code}/">{code}</a>'

def plain(text):
    return re.sub(r'(?<![A-Za-z0-9])[A-Z][0-9]{2,}(?![0-9])', ref, escape(text))

def inline(text):
    parts, start = [], 0
    for m in re.finditer(r'\[([^\]]+)\]\(([^)]+)\)|\*\*([^*]+)\*\*', text):
        parts.append(plain(text[start:m.start()]))
        if m[1]:
            target = m[2]
            if m[1] in ACCESS and target == records[m[1]]['原始链接']:
                target = ACCESS[m[1]].get('reading_url') or ACCESS[m[1]]['links'][0][1]
                href = escape(target, quote=True)
            else:
                href = url(target)
            parts.append(f'<a href="{href}">{escape(m[1])}</a>')
        else:
            parts.append('<strong>' + plain(m[3]) + '</strong>')
        start = m.end()
    return ''.join(parts) + plain(text[start:])

def cells(line):
    return [c.strip() for c in line.strip().strip('|').split('|')]

def content(lines):
    blocks = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if line.startswith('|'):
            labels = cells(line)
            assert set(''.join(cells(lines[i]))) <= {'-', ':'}
            i += 1
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                parts = cells(lines[i])
                assert len(parts) == len(labels)
                rows.append('<tr>' + ''.join(f'<td data-label="{escape(label)}">{inline(value)}</td>' for label, value in zip(labels, parts)) + '</tr>')
                i += 1
            blocks.append('<table><thead><tr>' + ''.join('<th scope="col">' + escape(l) + '</th>' for l in labels) + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table>')
        elif line.startswith('## '):
            blocks.append('<h2>' + inline(line[3:]) + '</h2>')
        elif line:
            blocks.append('<p>' + inline(line) + '</p>')
    return '\n'.join(blocks)

def layout(title, body, section="library", script=""):
    nav_links = [("library", "/", "资料检索"), ("learn", "/learn/", "学习目录"), ("map", "/map/", "行业地图"), ("topics", "/topics/", "专业专题"), ("decide", "/decide/", "决策参考"), ("journals", "/journals/", "期刊日报")]
    nav = ''.join(f'<a href="{href}"' + (' aria-current="page"' if k == section else '') + f'>{name}</a>' for k, href, name in nav_links)
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#0b1933"><title>{escape(title)} · 铝研文库</title><link rel="stylesheet" href="/style.css"><link rel="stylesheet" href="/study.css"><script defer src="/study.js"></script>{script}</head><body><a class="skip" href="#main">跳至正文</a><header><div class="wrap bar"><a class="brand" href="/"><span class="element" aria-hidden="true"><small>13</small>Al</span>铝研文库</a><nav aria-label="主导航">{nav}</nav></div></header><main id="main">{body}</main><footer><div class="wrap">铝研文库 <span>铝加工工程知识库</span></div></footer></body></html>'''

def put(directory, route, data):
    p = directory / route.strip('/') / 'index.html'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data, encoding='utf-8')

def article(title, body, section, crumb):
    return layout(title, f'<div class="wrap reading"><div class="crumb"><a href="/">资料检索</a> / {escape(crumb)}</div><article><h1>{escape(title)}</h1>{body}</article></div>', section)

def source_page(row, cards):
    fields = ['能回答的问题','已核位置','使用边界','关联工序','关联产品','作者或机构','年份或版本','来源类型','可读范围','标准状态','核验日期']
    dl = ''.join(f'<dt>{k}</dt><dd>{escape(row[k])}</dd>' for k in fields)
    body = f'<p class="source-meta">{escape(row["编号"])}　{escape(row["主题"])}　{escape(row["可读范围"])}</p>{source_access(row)}<dl>{dl}</dl>'
    if row['编号'] == 'F04':
        body = '<p><a href="/learn/callister/">阅读铝板带材料科学六讲</a></p>' + body
    if row['编号'] in cards:
        body = f'<p><a href="/learn/papers/{row["编号"]}/">阅读这篇文献的中文讲解</a></p>' + body
    if row['编号'] == 'C02':
        body += '<p><a href="/learn/3/">在本站读第三站：偏析与均匀化</a></p>'
    if row['编号'] == 'P01':
        body += '<a href="/sag/">阅读抗下垂专题讲义</a>'
    return article(row['原始题名'], body, 'library', '来源详情')

def lessons(out, lines, cards):
    rows = [cells(l) for l in lines if l.startswith('|')][2:]
    intros = lines[1:next(i for i,l in enumerate(lines) if l.startswith('|'))]
    tail = lines[max(i for i,l in enumerate(lines) if l.startswith('|')) + 1:]
    items = []
    units = study.read("course.json")
    if len(units) != len(rows):
        raise ValueError("每个学习站需要一节课程")
    for i, (label, question, reading, practice) in enumerate(rows, 1):
        name = label.split(maxsplit=1)[1]
        unit = units[i-1]
        if unit["title"] != name:
            raise ValueError("课程标题与路线顺序不符")
        items.append(f'<li><a data-station-link="{i}" href="/learn/{i}/"><b>{escape(name)}</b><span>{escape(question)}</span></a></li>')
        nxt = f'<a class="button" href="/learn/{i+1}/">下一站</a>' if i < len(rows) else '<a class="button" href="/learn/foundations/#review">回顾与自测</a>'
        prev = f'<a href="/learn/{i-1}/">上一站</a>' if i > 1 else '<a href="/learn/foundations/">全部学习站</a>'
        body = f'<p class="source-meta">第 {i} 站 / 共 {len(rows)} 站</p><h2>先想一个问题</h2><p>{inline(question)}</p>{study.station_body(unit, i, records)}<h2>延伸阅读</h2><p>{inline(reading)}</p><h2>读完练一练</h2><p>{inline(practice)}</p><div class="pager">{prev}{nxt}</div>'
        put(out, f'learn/{i}', article(name, body, 'learn', '材料学入门'))
    start = '<div class="focusbox"><h2>今天先学一站</h2><p>从晶粒怎样变形开始，一步步学到板带如何轧薄、退火，以及怎样验证成品表现。每站约 5 分钟。先看例题，再独立答题，隔天合上讲义回想。</p><div class="study-actions"><a class="button" data-resume href="/learn/1/">开始第 1 站</a><span data-progress></span></div><div class="study-actions" data-due></div></div>'
    review = '<section id="review"><h2>回顾与自测</h2>' + content(tail) + '</section>'
    body = start + content(intros) + '<ol class="stations">' + ''.join(items) + '</ol>' + review
    put(out, 'learn/foundations', article('材料学六站基础课', body, 'learn', '材料学入门'))
    papers = ('<p class="intro">选一个问题，先读研究发现，再看作者怎么测、这个结果能用到哪里。</p>'
              '<ul class="stations topiclist">' + ''.join(cards.values()) + '</ul>')
    put(out, 'learn/papers', article('文献核心知识', papers, 'learn', '文献讲读'))
    return review

# Homepage and learning directory share the same public course and reference links.
LEARNING_SECTIONS = [
    ('/learn/foundations/', '材料学六站基础课', '从晶体与位错学起，每站读一道例题、做一次练习。'),
    ('/learn/callister/', '经典教材六讲', '跟着《从铝带读懂材料科学》读图、做题，也可下载整本讲义。'),
    ('/learn/papers/', '文献核心知识', '按问题选论文，读懂实验做法、研究发现和适用条件。'),
    ('/topics/', '专业专题', '按板形、表面检测、缺陷改善或抗下垂选择专题。'),
    ('/decide/', '证据判断案例', '用手头的记录判断一个案例，看看还需要补什么证据。'),
    ('/journals/', '期刊与每日简报', '读最新一期知识简报，翻阅往期记录或进入期刊。'),
]
REFERENCE_LINKS = [
    ('/map/', '行业地图'), ('/reference/', '证据速查卡'), ('/experiment/', '抗下垂试验知识条目'), ('/gaps/', '待补资料清单')
]

def learning_directory():
    cards = []
    for route, title, description in LEARNING_SECTIONS:
        # Keep the public /learn/#papers bookmark at its corresponding entry.
        anchor = ' id="papers"' if route == '/learn/papers/' else ''
        cards.append(f'<li{anchor}><a href="{route}"><strong>{title}</strong><span>{description}</span></a></li>')
    references = ''.join(f'<li><a href="{route}">{title}</a></li>' for route, title in REFERENCE_LINKS)
    return ('<ul class="learning-grid">' + ''.join(cards) + '</ul>'
            '<div class="learning-tools"><h3>查阅工具</h3><ul>' + references + '</ul></div>')

def home(count, directory):
    return layout('铝加工工程知识库',f'''<div class="wrap"><section class="hero"><div class="hero-img" role="img" aria-label="银色轧制铝卷示意图"></div><div class="hero-copy"><h1>铝加工工程知识库</h1><p>从合金组织到轧制工艺，按问题查资料，沿出处读原文。</p><form class="search" role="search" action="/#library">{icon("search")}<input id="query" name="q" type="search" aria-label="搜索资料" placeholder="搜索工艺、产品或问题"><button>搜索</button></form><div class="quick"><span>试试</span>{''.join(f'<a href="/?q={t}#library">{t}</a>' for t in ['抗下垂','热轧','再结晶'])}</div></div></section><section class="learning-directory" aria-labelledby="learning-title"><h2 id="learning-title">学习板块</h2>{directory}</section><section id="library"><div class="libhead"><h2>资料检索</h2><span>{count} 项公开来源</span></div><div class="catalog"><aside><h3>{icon("layers")} 筛选资料</h3><div id="filters"></div><button id="clear" class="clear">清除筛选</button></aside><section aria-label="结果"><p role="status" id="count">正在读取资料…</p><div id="results"></div><noscript>请启用 JavaScript 使用搜索，或打开<a href="/map/">行业地图</a>查阅资料。</noscript></section></div></section></div>''', script='<script defer src="/library.js"></script>')

def topic_pages(out, topics):
    cards = []
    guides = []
    for t in topics:
        route = '/topics/' + t['slug'] + '/'
        refs = ''.join('<li><a href="/source/' + k + '/">' + k + ' · ' + escape(records[k]['原始题名']) + '</a>（' + escape(records[k]['可读范围']) + '）</li>' for k in t['refs'])
        body = '<p class="source-meta">复核日期　' + escape(t['date']) + '</p><p class="intro">' + escape(t['summary']) + '</p>' + content(t['body']) + '<h2>核对出处</h2><ul>' + refs + '</ul><a href="/topics/">查看全部专题</a>'
        put(out, route, article(t['title'],body,'topics','专业专题'))
        cards.append('<li><a href="' + route + '"><b>' + escape(t['title']) + '</b><span>' + escape(t['summary']) + '</span></a></li>')
        guides.append(dict(title=t['title'],url=route,label='专业专题',text=' '.join([t['title'],t['summary'],t['tags'],*t['body']]),refs=t['refs']))
    cards.append('<li><a href="/sag/"><b>钎焊薄板抗下垂</b><span>从悬臂试验读懂同一应变下的组织和下垂差异。</span></a></li>')
    put(out,'topics',article('专业专题','<ul class="stations topiclist">'+''.join(cards)+'</ul>','topics','专业专题'))
    return guides

def build():
    with TemporaryDirectory(dir=ROOT) as temp:
        out = Path(temp)
        for item in (ROOT/'assets').iterdir():
            shutil.copyfile(item, out/item.name)
        docs = {k:(PROJECT/v).read_text(encoding='utf-8').splitlines() for k,v in DOCS.items()}
        for k, lines in docs.items():
            if k != 'learn':
                put(out, k, article(lines[0][2:], content(lines[1:]), 'map' if k in ['map','gaps'] else 'learn', {'map':'行业地图','gaps':'待补资料','sag':'抗下垂专题','experiment':'试验知识条目'}[k]))
        cards, reading_guides = study.reading_cards(put, out, article, records)
        review = lessons(out, docs['learn'], cards)
        directory = learning_directory()
        put(out, 'learn', article('学习目录', directory + review, 'learn', '学习目录'))
        for row in records.values():
            put(out, 'source/'+row['编号'], source_page(row, cards))
        topics = load_topics(PROJECT/'公开专题', records)
        topical_guides = topic_pages(out, topics)
        put(out, '', home(len(records), directory))
        guides = [{'title':lines[0][2:],'url':ROUTES[DOCS[k]],'text':DOCS[k]+' '+' '.join(lines), 'label':{'map':'行业地图','sag':'专题讲义','learn':'学习路线'}[k]} for k,lines in docs.items() if k in ('map','sag','learn')]
        book, book_guides = textbook.render()
        put(out, textbook.ROUTE, article(textbook.TITLE, book, 'learn', '经典教材'))
        guides.append(dict(title='文献核心知识', url='/learn/papers/', label='文献讲读', text='文献核心知识 文献讲读 论文目录'))
        guides.extend(book_guides)
        guides.extend(reading_guides)
        guides.extend(topical_guides)
        guides.extend(study.practice_pages(put, out, article, records))
        guides.extend(study.journal_pages(put, out, article, records, cards))
        guides.extend(dict(title=u['title'],url=f'/learn/{i}/',label='基础课',text=' '.join([u['title'],u['idea'],u['question']])) for i,u in enumerate(study.read('course.json'),1))
        (out/'library-index.json').write_text(json.dumps({'sources':list(records.values()),'guides':guides},ensure_ascii=False),encoding='utf-8')
        shutil.copyfile(PROJECT/'公开来源索引.csv', out/'sources.csv')
        dest = ROOT/'dist'
        from verify import verify
        n = len(study.read("course.json"))
        verify(out, records, n, topics)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(out,dest)
    if PROJECT != ROOT/'public-inputs':
        # Keep the cloud source checkout rebuildable from precisely the public inputs.
        snapshot = ROOT/'public-inputs'
        snapshot.mkdir(exist_ok=True)
        for name in [*DOCS.values(), '公开来源索引.csv']:
            shutil.copyfile(PROJECT/name, snapshot/name)
        topic_dir = snapshot/'公开专题'
        if topic_dir.exists():
            shutil.rmtree(topic_dir)
        topic_dir.mkdir()
        for topic in topics:
            name = topic['slug']+'.md'
            shutil.copyfile(PROJECT/'公开专题'/name, topic_dir/name)
    print(f'{len(records)} sources / {n} learning stations / {len(topics)} professional topics')

if __name__ == '__main__':
    with (PROJECT/'公开来源索引.csv').open(encoding='utf-8-sig',newline='') as f:
        rows = list(csv.DictReader(f))
    records = {r['编号']:r for r in rows}
    if not rows or len(records)!=len(rows) or not all(re.fullmatch('[A-Z][0-9]{2,}',k) for k in records):
        raise ValueError('Missing or duplicate source IDs')
    build()
