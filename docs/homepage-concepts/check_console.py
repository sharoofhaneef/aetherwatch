import json
import re
from pathlib import Path
from html.parser import HTMLParser

class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.external = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        for key in ('src', 'href'):
            if attrs.get(key, '').startswith(('http:', 'https:')):
                self.external.append(attrs[key])

source = Path(__file__).with_name('operations-console.html').read_text(encoding='utf-8')
doc = Document()
doc.feed(source)
assert len(doc.ids) == len(set(doc.ids)), 'Duplicate IDs'
assert not doc.external, 'External resources'
assert '__AW_COASTLINES__' not in source
assert '\\"' not in source and '\\n' not in source, 'Escaped markup'
for selector in re.findall(r"q\('(#aw-[\w-]+)'\)", source):
    assert selector[1:] in doc.ids, selector
geometry = json.loads(re.search(r'id="aw-geo">(.*?)</script>', source, re.S).group(1))
assert isinstance(geometry, list) and len(geometry) > 0
for line in geometry:
    for lon, lat in line:
        assert -180 <= lon <= 180 and -90 <= lat <= 90
assert len(source.encode()) < 1_000_000
print(f'PASS: {len(doc.ids)} unique IDs; all literal ID selectors resolve; {len(geometry)} geographic paths; no external resources; valid inline markup.')
