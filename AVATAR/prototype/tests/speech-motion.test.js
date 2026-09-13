import test from 'node:test';
import assert from 'node:assert/strict';
import {sampleSpeech,REST} from '../speech-motion.js';
import {readFileSync} from 'node:fs';

test('adjacent vowels blend without a spurious mouth closure',()=>{
 const cues=[{start:0,end:.2,viseme:2},{start:.2,end:.4,viseme:6}];
 assert.ok(sampleSpeech(cues,.199).open>.7);
 assert.ok(sampleSpeech(cues,.201).open>.7);
 assert.ok(sampleSpeech(cues,.26).wide>.7);
});
test('closed-lip consonants close the jaw even after an open vowel',()=>{
 const cues=[{start:0,end:.2,viseme:2},{start:.2,end:.4,viseme:21}];
 const pose=sampleSpeech(cues,.201);
 assert.equal(pose.open,0);assert.equal(pose.jaw,0);assert.equal(pose.press,1);
});
test('explicit silence, gaps and audio ending return a neutral pose',()=>{
 const cues=[{start:0,end:.2,viseme:2},{start:.2,end:.4,viseme:0},{start:.6,end:.8,viseme:7}];
 for(const time of [-1,.2,.3,.5,.8,10])assert.deepEqual(sampleSpeech(cues,time),REST);
});
test('every generated recording samples bounded finite weights through its duration',()=>{
 const utterances=JSON.parse(readFileSync(new URL('../audio/utterances.json',import.meta.url)));
 for(const u of utterances){
  assert.equal(u.timingSource,'windows-zira-viseme-events');
  for(let t=0;t<u.duration+.1;t+=.007){
   for(const value of Object.values(sampleSpeech(u.cues,t)))assert.ok(Number.isFinite(value)&&value>=0&&value<=1);
  }
 }
});
