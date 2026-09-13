import test from 'node:test';
import assert from 'node:assert/strict';
import {createPresenceMotion,blinkEnvelope} from '../presence-motion.js';
const advance=(motion,start,end,state,reduced=false)=>{let result;for(let time=start;time<=end;time+=1/60)result=motion.update(time,state,{x:0,y:0},reduced);return result;};

test('listening approaches the viewer and thinking looks aside',()=>{
 const motion=createPresenceMotion(()=>.5);
 const listen=advance(motion,0,1,'listening');assert.ok(listen.lean>.1);assert.ok(listen.brow>.018);
 const think=advance(motion,1,2,'thinking');assert.ok(think.gazeX<-.35);assert.ok(think.lean<.01);
});
test('returning to idle settles back rather than retaining an active pose',()=>{
 const motion=createPresenceMotion(()=>.5);advance(motion,0,1,'listening');
 const idle=advance(motion,1,3,'idle');assert.ok(idle.lean<.001);assert.ok(Math.abs(idle.pitch)<.002);
});
test('reduced motion removes head and gaze travel',()=>{
 const motion=createPresenceMotion(()=>.5),pose=advance(motion,0,2,'listening',true);
 for(const key of ['yaw','pitch','roll','lean','gazeX','gazeY'])assert.equal(pose[key],0);
});
test('blinks close faster than they reopen and finish at rest',()=>{
 assert.equal(blinkEnvelope(-.1),0);assert.equal(blinkEnvelope(.08),1);assert.equal(blinkEnvelope(.3),0);
 assert.ok(blinkEnvelope(.13)>blinkEnvelope(.03));
});
