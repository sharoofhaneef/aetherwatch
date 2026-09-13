import {sampleSpeech as sampleCue,REST} from './speech-motion.js';
export {sampleCue};
export class AvatarController {
  constructor({audio,onState=()=>{},onText=()=>{},onError=()=>{},delay=650}) {
    Object.assign(this,{audio,onState,onText,onError,delay});this.state='idle';this.generation=0;this.utterance=null;this.timer=null;
  }
  setState(state){if(!['idle','listening','thinking','speaking'].includes(state))throw new Error('Unknown avatar state');this.state=state;this.onState(state);}
  stop(){this.generation++;clearTimeout(this.timer);this.audio.onended=null;this.audio.onerror=null;this.audio.pause();this.audio.currentTime=0;this.utterance=null;this.setState('idle');}
  playUtterance(utterance){
    this.stop();const generation=this.generation;this.utterance=utterance;this.onText(utterance.text);this.setState('thinking');
    this.audio.src=utterance.audio;
    this.audio.onended=()=>{if(generation===this.generation)this.stop();};
    this.audio.onerror=()=>{if(generation===this.generation){this.stop();this.onError('The voice clip could not load. Check the local audio files.');}};
    this.timer=setTimeout(async()=>{if(generation!==this.generation)return;try{await this.audio.play();if(generation===this.generation)this.setState('speaking');}catch(error){if(generation===this.generation){this.stop();this.onError('Audio could not start. Select a sample again to enable playback.');}}},this.delay);
  }
  getMouth(){return this.state==='speaking'&&!this.audio.paused?sampleCue(this.utterance?.cues||[],this.audio.currentTime):{...REST};}
}
