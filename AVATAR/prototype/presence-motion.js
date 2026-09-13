const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));
const smooth=x=>{x=clamp(x);return x*x*(3-2*x);};
export function blinkEnvelope(elapsed){
 if(elapsed<0||elapsed>.24)return 0;
 if(elapsed<.075)return smooth(elapsed/.075);
 if(elapsed<.10)return 1;
 return 1-smooth((elapsed-.10)/.14);
}

export function createPresenceMotion(random=Math.random){
 let previousState='idle',stateStart=0,nextBlink=2.8,blinkAt=-10;
 let nextGlance=1.1,glanceX=0,glanceY=0,lastTime=0,settleAt=-10;
 const pose={gazeX:0,gazeY:0,yaw:0,pitch:0,roll:0,lean:0,brow:0,smile:0};
 return {
  update(time,state,pointer,reduced){
   const dt=clamp(time-lastTime,0,.1)||.016;lastTime=time;
   if(state!==previousState){if(state==='idle'&&previousState!=='idle'){settleAt=time;blinkAt=time+.06;}stateStart=time;previousState=state;}
   if(time>=nextBlink){blinkAt=time;nextBlink=time+2.7+random()*3.1;}
   if(time>=nextGlance){glanceX=(random()-.5)*.25;glanceY=(random()-.5)*.14;nextGlance=time+1.5+random()*2.2;}
   const listening=state==='listening',thinking=state==='thinking',speaking=state==='speaking';
   const thought=thinking?smooth((time-stateStart)/.18):0;
   const settling=Math.exp(-Math.max(0,time-settleAt)*3.5)*(time>=settleAt?1:0);
   const motion=reduced?0:1;
   const gazeX=motion*(thinking?-.42:clamp(pointer.x*.38+glanceX,-.52,.52));
   const gazeY=motion*(thinking?.17:clamp(-pointer.y*.27+glanceY,-.32,.32));
   const targets={
    gazeX,gazeY,
    yaw:motion*(thinking?-.065:pointer.x*.052+glanceX*.055),
    pitch:motion*(listening?-.04:thinking?-.025:speaking?Math.sin(time*2.1)*.009:settling*.026),
    roll:motion*(thinking?.025:listening?-.012:Math.sin(time*.45)*.004),
    lean:motion*(listening?.12:speaking?.025:0),
    brow:listening?.022:thought*.012,
    smile:listening?.09:speaking?.035:settling*.08,
   };
   for(const key of Object.keys(pose)){const speed=key.startsWith('gaze')?16:5;pose[key]+=(targets[key]-pose[key])*(1-Math.exp(-dt*speed));}
   return {...pose,blinkLeft:blinkEnvelope(time-blinkAt),blinkRight:blinkEnvelope(time-blinkAt-.014),lidRest:listening?-.035:thinking?.10:.035,pupil:listening?1.06:thinking?.95:1,settling};
  }
 };
}
