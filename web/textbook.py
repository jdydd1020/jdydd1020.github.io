"""Publish the original aluminium workbook and its searchable lesson sections."""
from html import escape
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TITLE = "从铝带读懂材料科学"
ROUTE = "/learn/callister/"
PDF = "/callister-aluminium.pdf"
BOOK = "Materials Science and Engineering: An Introduction"
COMPANION = "https://resources.learning.wiley.com/isbn/9781119405498"
CONTENTS = "https://catalogimages.wiley.com/images/db/pdf/9781119405405.toc.pdf"


def answer(question, explanation):
    return (f'<div class="book-practice"><h3>自己试一题</h3><p>{escape(question)}</p>'
            f'<details><summary>查看解题思路</summary><p>{escape(explanation)}</p></details></div>')


def render():
    lessons = json.loads((ROOT / "callister.json").read_text())
    toc = []
    sections = []
    guides = []
    for number, lesson in enumerate(lessons, 1):
        slug, title = lesson["slug"], escape(lesson["title"])
        toc.append(f'<li><a href="#{slug}">{title}</a></li>')
        parts = [f'<section class="book-unit" id="{slug}">',
                 f'<p class="book-chapter">第 {number} 讲　｜　{escape(lesson["chapter"])}</p>',
                 f'<h2>{title}</h2><p class="book-lead">{escape(lesson["lead"])}</p>']
        for heading, paragraph in lesson["concepts"]:
            parts.append(f'<h3>{escape(heading)}</h3><p>{escape(paragraph)}</p>')
        if lesson["figure"]:
            name, caption = lesson["figure"]
            parts.append(f'<figure><img src="/{name}" alt="{escape(caption)}"><figcaption>{escape(caption)}</figcaption></figure>')
        parts.append(f'<div class="book-example"><h3>跟着算一次</h3><p>{escape(lesson["example"])}</p><p>{escape(lesson["solution"])}</p></div>')
        parts.append(answer(lesson["question"], lesson["answer"]))
        links = [f'<a href="{escape(url)}">{escape(label)}</a>' for label, url in lesson["refs"]]
        parts.append(f'<p class="book-download"><a href="{PDF}#page={number+1}">在本站打开本讲中文 PDF（第 {number+1} 页）</a></p>')
        parts.append('<p class="book-refs">核对出处　' + ' · '.join(links) + '</p></section>')
        sections.append(''.join(parts))
        guides.append(dict(title=lesson["title"], url=ROUTE+"#"+slug, label="经典教材",
                           text="Callister 材料科学与工程导论 "+json.dumps(lesson,ensure_ascii=False)))
    intro = (f'<p class="book-chapter">经典教材伴读　｜　Callister &amp; Rethwisch · 第 10 版</p>'
             '<p class="book-lead">同一牌号的铝带，冷轧后比原来更难拉长；送去退火又会软下来。'
             '换一种合金，适当加热却能让它更硬。这六讲帮你把三种现象分开，并学会用拉伸、组织和热处理记录验证自己的解释。</p>'
             '<p>教材由 William D. Callister, Jr. 和 David G. Rethwisch 编写，Wiley 出版。'
             f'课程对照 <cite>{BOOK}</cite> 第 10 版的章节与官方学生讲义，'
             '用铝板带重新组织讲解、图和算例。书上的章节可按每讲标注回查。所有标为假想或示意的数字仅供运算。</p>'
             f'<p class="book-refs"><a href="{CONTENTS}">出版社原书目录</a> · <a href="{COMPANION}">Wiley 学生课件目录</a> · '
             '<a href="/source/F04/">教材来源记录</a></p>'
             '<h2>选一讲开始</h2><ol class="book-toc">'+''.join(toc)+
             '<li><a href="#case">综合案例：同牌号、同厚度的两卷板</a></li></ol>'
             f'<p class="book-download"><a class="button" download="铝板带材料科学六讲.pdf" href="{PDF}">下载本站中文讲义 PDF</a></p>')
    final = ( '<section class="book-unit" id="case"><p class="book-chapter">综合练习　｜　加工历史与证据</p>'
              '<h2>同牌号、同厚度的两卷板，为什么一卷更难成形？</h2>'
              '<p class="book-lead">以下为虚构练习。两卷不可时效强化的铝合金带材均从 2.0 mm 轧至 1.2 mm。'
              '甲卷在 1.6 mm 处经一次充分再结晶退火，乙卷中途没有退火。两卷轧至终厚后都未再退火。来料成分、取样方向、尺寸及拉伸方法相同。</p>'
              '<h3>先做判断</h3><p>① 两卷的累计压下率和从最近一次退火态算起的压下率分别是多少？'
              '设两卷来料均已充分退火。② 哪一卷更可能有较高的屈服强度？③ 如果质量记录里只有终厚和成品硬度，你会要求补哪三项证据？</p>'
              '<details><summary>核对计算和证据</summary>'
              '<h3>厚度账和组织账都要算</h3><p>厚度从 2.0 到 1.2 mm，两卷累计压下率均为 40%。'
              '甲卷从最近一次退火态算起只由 1.6 到 1.2 mm，压下率为 25%；乙卷一直由 2.0 轧到 1.2 mm，仍为 40%。中间退火改变了进入后一段轧制时的组织。</p>'
              '<h3>把预测和实测分开</h3><p>在这些假设下，乙卷保留的冷作硬化通常更强，预期 Rp0.2 较高、延性较低。'
              '要验证这一判断，先核两卷的道次和实际热历程，再按相同方向与标距比较拉伸曲线，最后在约定的截面位置观察变形组织与再结晶晶粒。'
              '若要解释某种零件的实际开裂，还需核零件的变形方式及相应成形试验。</p>'
              '<h3>再换一个条件</h3><p>若材料换成可以时效强化的 6xxx 合金，即使冷加工量相同，固溶、淬火和自然或人工时效历史也可能改变性能。'
              '此时应补查从淬火到取样的时间和温度，再决定哪种机制足以解释测值。</p></details>'
              '<p class="book-refs">继续用真实材料练习　<a href="/learn/papers/J01/">AA6016 冷轧与退火后的晶粒取向</a></p></section>')
    guides.insert(0,dict(title=TITLE+" · Callister 教材六讲",url=ROUTE,label="经典教材",
                         text="经典教材 材料科学与工程导论 Callister Rethwisch 铝板带 六讲 "+TITLE))
    return '<div class="book">'+intro+''.join(sections)+final+'</div>', guides
