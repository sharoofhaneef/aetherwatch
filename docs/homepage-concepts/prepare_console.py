from pathlib import Path

base = Path(__file__).resolve().parent
workspace = base.parent.parent
fragment = base / 'operations-console.html'
source = fragment.read_text(encoding='utf-8')
geometry = (workspace / 'worldmonitor/web/static/coastlines.json').read_text(encoding='utf-8')
source = source.replace('__AW_COASTLINES__', geometry)
fragment.write_text(source, encoding='utf-8')
wrapper = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AETHERWATCH Operations Concept</title><style>body{margin:0;background:#080d10}#aw-os{height:100vh!important;max-height:none!important}</style>'
(base / 'operations-console-preview.html').write_text(wrapper + source + '</html>', encoding='utf-8')
print('Prepared local console and inline preview:', len(source), 'characters')
