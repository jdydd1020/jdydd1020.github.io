"""Fail the build before replacing the last good output if source data or links drift."""
from html.parser import HTMLParser
import json
import re
from urllib.parse import urlsplit

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.ids = set()
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.add(attrs['id'])
        if tag == 'a':
            self.links.append(attrs['href'])

def verify(root, records, station_count, topics):
    index = json.loads((root/'library-index.json').read_text(encoding='utf-8'))
    if index['sources'] != list(records.values()):
        raise ValueError('搜索索引与来源底表不一致')
    pages = {}
    for path in root.rglob('index.html'):
        parser = Links()
        parser.feed(path.read_text(encoding='utf-8'))
        pages[path] = parser
    for path, parser in pages.items():
        for link in parser.links:
            u = urlsplit(link)
            if u.scheme == 'https' and u.netloc:
                continue
            if u.scheme or u.netloc or (u.path and not u.path.startswith('/')):
                raise ValueError(f'无效链接 {path}: {link}')
            dest = root/u.path.lstrip('/') if u.path else path
            if dest.is_dir():
                dest = dest/'index.html'
            if not dest.is_file():
                raise ValueError(f'缺少文件 {path}: {link}')
            if u.fragment and dest.suffix == '.pdf' and re.fullmatch(r'page=[1-9][0-9]*', u.fragment):
                continue
            if u.fragment and (dest not in pages or u.fragment not in pages[dest].ids):
                raise ValueError(f'无法定位 {path}: {link}')
    for key, row in records.items():
        if row['原始链接'] not in pages[root/'source'/key/'index.html'].links:
            raise ValueError(f'{key} 原文链接错位')
    for route in [f'learn/{i}' for i in range(1, station_count+1)]+['topics/'+t['slug'] for t in topics]:
        if root/route/'index.html' not in pages:
            raise ValueError(f'缺页 {route}')
