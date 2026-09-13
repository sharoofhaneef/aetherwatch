import {AvatarController} from './controller.js';
const $=id=>document.getElementById(id),audio=new Audio();audio.preload='auto';
const stateLabels={idle:'Ready',listening:'Listening · microphone preview',thinking:'Thinking · demo',speaking:'Speaking'};
let avatar=null,stream=null,context=null,analyser=null,source=null,micGeneration=0,held=false,frame=0;
const controller=new AvatarController({audio,onState(state){$('state').textContent=stateLabels[state];document.body.dataset.state=state;if(state==='idle')document.querySelectorAll('[data-prompt]').forEach(b=>b.classList.remove('active'));},onText(text){$('transcript').textContent='“'+text+'”';},onError(message){$('message').textContent=message;}});
const reduced=matchMedia('(prefers-reduced-motion: reduce)');$('motion').checked=reduced.matches;reduced.addEventListener('change',e=>$('motion').checked=e.matches);
try{const {createAvatar}=await import('./avatar.js');avatar=createAvatar($('avatar'));}catch(error){$('render-error').hidden=false;console.error('Avatar renderer:',error);}
$('reassemble').disabled=!avatar;
$('reassemble').addEventListener('click',()=>{avatar?.reassemble();});
let utterances=[];
try{const response=await fetch('./audio/utterances.json');if(!response.ok)throw Error(response.status);utterances=await response.json();}catch(error){$('message').textContent='Voice samples could not load. Serve the prototype through its local server.';document.querySelectorAll('[data-prompt]').forEach(b=>b.disabled=true);}
function endListening(){micGeneration++;held=false;$('listen').classList.remove('held');stream?.getTracks().forEach(t=>t.stop());stream=null;source?.disconnect();source=null;analyser=null;const oldContext=context;context=null;if(oldContext)oldContext.close().catch(()=>{});if(controller.state==='listening')controller.stop();}
function stop(){endListening();controller.stop();}
function play(id){const utterance=utterances.find(u=>u.id===id);if(!utterance)throw Error('Unknown sample');endListening();$('message').textContent='';controller.playUtterance(utterance);document.querySelectorAll('[data-prompt]').forEach(b=>b.classList.toggle('active',b.dataset.prompt===id));}
document.querySelectorAll('[data-prompt]').forEach(b=>b.addEventListener('click',()=>play(b.dataset.prompt)));
$('stop').addEventListener('click',stop);
async function startListening(){
 if(held)return;stop();held=true;const generation=++micGeneration;$('message').textContent='';$('listen').classList.add('held');
 try{
  if(!navigator.mediaDevices?.getUserMedia)throw Error('unsupported');
  const requested=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true},video:false});
  if(generation!==micGeneration||!held){requested.getTracks().forEach(t=>t.stop());return;}
  stream=requested;context=new AudioContext();await context.resume();
  if(generation!==micGeneration||!held)return;
  analyser=context.createAnalyser();analyser.fftSize=256;source=context.createMediaStreamSource(stream);source.connect(analyser);controller.setState('listening');
 }catch(error){if(generation!==micGeneration)return;endListening();$('message').textContent='Microphone unavailable or permission declined. The scripted samples still work.';}
}
$('listen').addEventListener('pointerdown',e=>{if(e.button!==0)return;e.preventDefault();$('listen').setPointerCapture(e.pointerId);startListening();});
for(const event of ['pointerup','pointercancel','lostpointercapture'])$('listen').addEventListener(event,endListening);
$('listen').addEventListener('keydown',e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();if(!e.repeat)startListening();}});
$('listen').addEventListener('keyup',e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();endListening();}});
$('listen').addEventListener('blur',endListening);window.addEventListener('blur',endListening);
const samples=new Uint8Array(256),bars=[...document.querySelectorAll('.wave b')];
function animate(ms){let level=0;if(analyser){analyser.getByteTimeDomainData(samples);level=Math.min(1,Math.sqrt(samples.reduce((sum,x)=>sum+((x-128)/128)**2,0)/samples.length)*5);}const mouth=controller.getMouth();avatar?.update(ms/1000,controller.state,mouth,level,$('motion').checked);bars.forEach((bar,i)=>bar.style.height=(3+(controller.state==='speaking'?mouth.open:level)*15*(.3+.7*Math.abs(Math.sin(i*2+ms/160))))+'px');frame=requestAnimationFrame(animate);}
frame=requestAnimationFrame(animate);
document.addEventListener('visibilitychange',()=>{if(document.hidden){stop();cancelAnimationFrame(frame);}else{cancelAnimationFrame(frame);frame=requestAnimationFrame(animate);}});
window.addEventListener('pagehide',()=>{stop();cancelAnimationFrame(frame);});
window.addEventListener('pageshow',e=>{if(e.persisted){cancelAnimationFrame(frame);frame=requestAnimationFrame(animate);}});
// Optional page-scoped agent controls use the same actions as the visible buttons.
const toolLifecycle=new AbortController();
if(document.modelContext?.registerTool){for(const tool of [
 {name:'play_sentinel_sample',description:'Start one of the three scripted Sentinel voice samples.',inputSchema:{type:'object',properties:{id:{type:'string',enum:['intro','capabilities','briefing']}},required:['id'],additionalProperties:false},execute(input){if(!input||Object.keys(input).length!==1||typeof input.id!=='string')throw Error('Provide a sample id');play(input.id);return {state:controller.state,id:input.id};}},
 {name:'stop_sentinel',description:'Stop the current voice sample and release the microphone.',inputSchema:{type:'object',properties:{},additionalProperties:false},execute(input){if(!input||Object.keys(input).length)throw Error('No arguments expected');stop();return {state:controller.state};}}
]){try{Promise.resolve(document.modelContext.registerTool({...tool,annotations:{readOnlyHint:false,untrustedContentHint:false}},{signal:toolLifecycle.signal})).catch(()=>{});}catch{}}}
window.addEventListener('pagehide',()=>toolLifecycle.abort());
