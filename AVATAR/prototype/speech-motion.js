// Windows/SAPI viseme IDs. Weights are artist-tuned, timing comes from Zira.
// open, wide, round, jaw, lip press, cheek lift
const VISEMES = [
 [0,0,0,0,0,0],             // 0 silence
 [.52,.22,0,.48,0,.10],     // 1 ae / ah / ax
 [.82,.10,0,.80,0,.06],     // 2 aa
 [.62,0,.62,.58,0,0],       // 3 ao
 [.40,.58,0,.34,0,.20],     // 4 eh / ey
 [.32,.10,.25,.25,0,.06],   // 5 er
 [.24,.78,0,.19,0,.30],     // 6 iy / ih / y
 [.20,0,.95,.16,0,0],       // 7 uw / w
 [.46,0,.85,.40,0,0],       // 8 ow
 [.58,.08,.42,.53,0,.05],   // 9 aw
 [.50,.10,.48,.43,0,.06],   // 10 oy
 [.57,.48,0,.52,0,.15],     // 11 ay
 [.30,.18,0,.22,0,.05],     // 12 h
 [.27,.06,.48,.20,0,.03],   // 13 r
 [.27,.28,0,.22,0,.10],     // 14 l
 [.12,.58,0,.08,.10,.12],   // 15 s / z
 [.18,.05,.52,.13,.06,.05], // 16 sh / ch / jh / zh
 [.16,.24,0,.10,.18,.08],   // 17 th / dh
 [.08,.28,0,.04,.78,.09],   // 18 f / v
 [.18,.26,0,.14,.05,.07],   // 19 t / d / n
 [.29,.15,0,.26,0,.06],     // 20 k / g / ng
 [0,.07,.08,0,1,.04],       // 21 p / b / m
];
const LEGACY={A:1,E:6,O:8,M:21,F:18};
const KEYS=['open','wide','round','jaw','press','cheek'];
export const REST=Object.freeze(Object.fromEntries(KEYS.map(k=>[k,0])));
const smooth=x=>{x=Math.max(0,Math.min(1,x));return x*x*(3-2*x);};
const idFor=cue=>Number.isInteger(cue?.viseme)?cue.viseme:LEGACY[cue?.shape];
const weights=cue=>VISEMES[idFor(cue)]||VISEMES[0];

export function sampleSpeech(cues,time){
 const index=cues.findIndex(c=>time>=c.start&&time<c.end);
 if(index<0)return {...REST};
 const current=cues[index],id=idFor(current),target=weights(current);
 if(id===0||id===undefined)return {...REST};
 const previous=cues[index-1],next=cues[index+1];
 const touchingPrevious=previous&&Math.abs(previous.end-current.start)<.003;
 const from=touchingPrevious?weights(previous):VISEMES[0];
 const transition=Math.min(.04,(current.end-current.start)*.3);
 const mix=smooth((time-current.start)/transition);
 let values=target.map((v,i)=>from[i]+(v-from[i])*mix);
 // Closed consonants must actually close the lips, not inherit an open vowel.
 if(id===21){values[0]=0;values[3]=0;values[4]=1;}
 const nextIsRest=!next||next.start-current.end>.003||idFor(next)===0;
 if(nextIsRest){const fade=smooth((current.end-time)/Math.min(.035,(current.end-current.start)*.25));values=values.map(v=>v*fade);}
 return Object.fromEntries(KEYS.map((key,i)=>[key,values[i]]));
}
