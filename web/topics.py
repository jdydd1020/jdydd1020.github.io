"""Read the public topic Markdown convention and validate all linked source IDs."""
from datetime import date
from pathlib import Path
import re

def load_topics(directory, sources):
    items = []
    for path in sorted(directory.glob('*.md')):
        if not re.fullmatch('[a-z][a-z0-9-]*', path.stem):
            raise ValueError(f'专题网址应为英文小写短名: {path.name}')
        lines = path.read_text(encoding='utf-8').splitlines()
        if not lines[0].startswith('# '):
            raise ValueError(f'{path.name}: 缺少标题')
        meta = {}
        for line in lines[1:]:
            if line.startswith('## '):
                break
            if line.strip():
                key, value = line.split('：', 1)
                meta[key] = value.strip()
        refs = meta['来源'].split()
        if not refs or set(refs) - set(sources):
            raise ValueError(f'{path.name}: 未登记的来源编号 {refs}')
        date.fromisoformat(meta['更新'])
        start = next(i for i,l in enumerate(lines) if l.startswith('## '))
        items.append(dict(title=lines[0][2:], slug=path.stem, summary=meta['导读'], date=meta['更新'], tags=meta['关键词'], refs=refs, body=lines[start:]))
    return items
