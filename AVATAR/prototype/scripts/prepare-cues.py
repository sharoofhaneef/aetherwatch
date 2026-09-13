"""Normalize actual Zira viseme offsets against their generated WAV files."""
import json
from pathlib import Path
import wave

ROOT = Path(__file__).resolve().parents[1]

def main():
    manifest = json.loads((ROOT / 'audio/manifest.json').read_text(encoding='utf-8-sig'))
    for item in manifest:
        with wave.open(str(ROOT / item['audio'])) as wav:
            assert wav.getsampwidth() == 2 and wav.getnchannels() == 1
            duration = wav.getnframes()/wav.getframerate()
        assert item.get('timingSource') == 'windows-zira-viseme-events'
        events = sorted(item.pop('visemes'), key=lambda event: event['start'])
        assert events, 'No speech timing events'
        assert abs(events[-1]['start']+events[-1]['duration']-duration)<.02, 'Speech event clock does not match WAV duration'
        groups=[]
        for event in events:
            assert 0 <= event['viseme'] <= 21
            if groups and abs(groups[-1][0]['start']-event['start'])<.00001:
                groups[-1].append(event)
            else:
                groups.append([event])
        cues=[]
        for index,group in enumerate(groups):
            start=max(0,group[0]['start'])
            end=groups[index+1][0]['start'] if index+1<len(groups) else duration
            total=sum(event['duration'] for event in group)
            assert total>0
            # Composite sounds can share an offset. Preserve both shapes in
            # their reported duration proportions instead of dropping one.
            cursor=start
            for event in group:
                next_cursor=cursor+(end-start)*event['duration']/total
                if next_cursor>cursor:
                    cues.append({'start':round(cursor,5),'end':round(next_cursor,5),'viseme':event['viseme']})
                cursor=next_cursor
        assert len(cues)>50, 'Unexpectedly sparse speech timing'
        item['duration']=round(duration,5)
        item['cues']=cues
    (ROOT/'audio/utterances.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    print('Prepared',len(manifest),'utterances with',sum(len(s['cues']) for s in manifest),'mouth cues.')

if __name__=='__main__': main()
