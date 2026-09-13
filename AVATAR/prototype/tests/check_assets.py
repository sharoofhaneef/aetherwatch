import json
from pathlib import Path
import re
import wave

root=Path(__file__).resolve().parents[1]
utterances=json.loads((root/'audio/utterances.json').read_text())
assert {u['id'] for u in utterances}=={'intro','capabilities','briefing'}
for u in utterances:
    with wave.open(str(root/u['audio'])) as wav:
        duration=wav.getnframes()/wav.getframerate()
        assert abs(duration-u['duration'])<.001
    previous=0
    assert u['timingSource']=='windows-zira-viseme-events'
    assert any(c['viseme']==0 for c in u['cues']), 'No silence cues'
    assert any(c['viseme']==21 for c in u['cues']), 'No closed-lip consonants'
    for c in u['cues']:
        assert previous<=c['start']<c['end']<=duration+.001
        assert isinstance(c['viseme'],int) and 0<=c['viseme']<=21
        previous=c['end']
for name in ['index.html','app.js','avatar.js','controller.js','speech-motion.js','presence-motion.js','style.css','face-stage.css','local.css']:
    source=(root/name).read_text(encoding='utf-8')
    assert not re.search(r'https?://',source), name
    for path in re.findall(r'''(?:src|href)=["']([^"']+)["']''',source):
        if path!='./': assert (root/path).exists(),path
for name in ['three.module.js','three.core.js','THREE-LICENSE.txt']:
    assert (root/'vendor'/name).stat().st_size>1000
print('PASS: voice files, cue bounds, entrypoint assets, local-only application references.')
