"""Reader-facing access routes. Keep bibliographic links and evidence depth intact."""
from html import escape
import json
from pathlib import Path

ACCESS = json.loads(Path(__file__).with_name("access.json").read_text(encoding="utf-8"))

def source_label(row):
    depth = row['可读范围']
    if depth == '目录可读':
        return '出版社目录（全书需借阅）'
    if '登记' in depth:
        return '查看官方标准登记'
    if depth == '摘要已读':
        return '期刊摘要'
    if depth == '配套讲义已读':
        return '出版社学生资源目录'
    return '原始来源'

def reader_links(row):
    entry = ACCESS.get(row['编号'], {})
    links = list(entry.get('links', []))
    links.append((entry.get('canonical_label', source_label(row)), row['原始链接']))
    return ' · '.join(f'<a href="{escape(address, quote=True)}">{escape(title)}</a>' for title, address in links)

def source_access(row):
    entry = ACCESS.get(row['编号'], {})
    body = '<p class="resource-links">' + reader_links(row) + '</p>'
    if entry.get('note'):
        body += '<p class="source-meta">' + escape(entry['note']) + '</p>'
    return body
