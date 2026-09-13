import * as T from './vendor/three.module.js';
import {createPresenceMotion} from './presence-motion.js';

export function createAvatar(canvas) {
 const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true});
 renderer.setPixelRatio(Math.min(devicePixelRatio,1.75));renderer.setClearColor(0x080e16,0);renderer.outputColorSpace=T.SRGBColorSpace;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.25;
 const scene=new T.Scene(),camera=new T.PerspectiveCamera(34,1,.1,50);camera.position.set(0,0,4.8);camera.lookAt(0,0,0);
 scene.add(new T.HemisphereLight(0xb6d9f4,0x102030,2.4));
 for(const [color,intensity,x,y,z] of [[0xb9e1ff,48,-3,3,5],[0x718eff,20,3,.5,3],[0x42dfff,55,1,2,-2]]){const l=new T.PointLight(color,intensity);l.position.set(x,y,z);scene.add(l);}
 const root=new T.Group();scene.add(root);
 const head=new T.Group();root.add(head);
 const skin=new T.MeshPhysicalMaterial({color:0x739db5,metalness:.16,roughness:.62,clearcoat:.1,emissive:0x12304a,emissiveIntensity:.23});
 const dark=new T.MeshStandardMaterial({color:0x020b17,roughness:.33,metalness:.4});
 const glow=new T.MeshBasicMaterial({color:0x75dfff});
 const softGlow=new T.MeshBasicMaterial({color:0x287fb0,transparent:true,opacity:.6});
 const lipMat=new T.MeshStandardMaterial({color:0x42627e,metalness:.22,roughness:.52,side:T.DoubleSide});
 const hairMat=new T.MeshStandardMaterial({color:0x102a40,metalness:.4,roughness:.44});
 function mesh(geo,mat,parent,x=0,y=0,z=0,sx=1,sy=1,sz=1){const m=new T.Mesh(geo,mat);m.position.set(x,y,z);m.scale.set(sx,sy,sz);parent.add(m);return m;}
 const sphere=new T.SphereGeometry(1,48,32);
 const faceGeo=new T.SphereGeometry(1,128,112),p=faceGeo.attributes.position;
 const gauss=(x,y,cx,cy,wx,wy)=>Math.exp(-(((x-cx)/wx)**2+((y-cy)/wy)**2));
 for(let i=0;i<p.count;i++){
  let x=p.getX(i),y=p.getY(i),z=p.getZ(i);const front=Math.max(0,z)**6;
  x*=.77*(1-.25*Math.max(0,-y));y*=1.16;z*=.69;
  z+=front*(.19*gauss(x,y,0,.08,.10,.34)+.27*gauss(x,y,0,-.17,.12,.11)+.075*gauss(x,y,0,-.24,.17,.06)+.08*gauss(x,y,0,-.80,.23,.14)+.055*gauss(x,y,0,-.47,.24,.15)+.065*gauss(x,y,-.40,-.08,.17,.19)+.065*gauss(x,y,.40,-.08,.17,.19)-.055*gauss(x,y,-.30,.2,.19,.13)-.055*gauss(x,y,.30,.2,.19,.13));
  if(y<-.55)y=-.55+(y+.55)*.76;
  p.setXYZ(i,x,y,z);
 }faceGeo.computeVertexNormals();
 const assembly={value:0},jawMotion={value:0},cheekMotion={value:0};let assemblyStart=null;
 const deformationGLSL=`
 uniform float jawMotion;uniform float cheekMotion;
 vec3 deformFace(vec3 q){
  float front=smoothstep(.08,.5,q.z);
  float jaw=(1.-smoothstep(-.91,-.36,q.y))*front;
  q.y-=jaw*jawMotion*.115;
  q.z+=jaw*jawMotion*.022;
  float cheek=exp(-pow((abs(q.x)-.36)/.19,2.)-pow((q.y+.19)/.25,2.))*front;
  q.y+=cheek*cheekMotion*.023;
  q.z+=cheek*cheekMotion*.01;
  return q;
 }
 `;
 const maskGLSL=`
 float maskHash(vec2 q){return fract(sin(dot(q,vec2(127.1,311.7)))*43758.5453);}
 float maskCore(vec3 q){
  float eyes=exp(-pow((abs(q.x)-.29)/.21,2.)-pow((q.y-.20)/.17,2.));
  float nose=exp(-pow(q.x/.17,2.)-pow((q.y+.06)/.37,2.));
  float mouth=exp(-pow(q.x/.23,2.)-pow((q.y+.47)/.15,2.));
  return clamp(max(eyes,max(nose,mouth)),0.,1.);
 }
 float maskCoverage(vec3 q){
  float edge=max(smoothstep(.43,.73,abs(q.x)),max(smoothstep(.49,1.06,q.y),1.-smoothstep(-1.08,-.64,q.y)));
  return mix(.28,1.,smoothstep(.03,.58,maskCore(q)))*(1.-edge*.97);
 }
 void maskCut(vec3 q,float amount){
  if(q.z<.09)discard;
  float cell=maskHash(floor(q.xy*95.));
  if(cell>maskCoverage(q))discard;
  float tile=maskHash(floor(q.xy*12.));
  float threshold=.23+tile*.43+(1.-maskCore(q))*.14;
  if(amount<threshold)discard;
 }
 `;
 const faceSkin=skin.clone();
 faceSkin.transparent=true;faceSkin.depthWrite=false;
 faceSkin.onBeforeCompile=shader=>{
  shader.uniforms.assembly=assembly;
  shader.uniforms.jawMotion=jawMotion;shader.uniforms.cheekMotion=cheekMotion;
  shader.vertexShader='varying vec3 maskPosition;\n'+deformationGLSL+shader.vertexShader;
  shader.vertexShader=shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nmaskPosition=position;transformed=deformFace(transformed);');
  shader.fragmentShader='varying vec3 maskPosition;uniform float assembly;\n'+maskGLSL+shader.fragmentShader;
  shader.fragmentShader=shader.fragmentShader.replace('#include <clipping_planes_fragment>','#include <clipping_planes_fragment>\nmaskCut(maskPosition,assembly);');
  shader.fragmentShader=shader.fragmentShader.replace('#include <alphamap_fragment>','#include <alphamap_fragment>\ndiffuseColor.a*=mix(.14,.94,pow(maskCore(maskPosition),.66))*smoothstep(.25,.85,assembly);');
 };
 const faceMesh=mesh(faceGeo,faceSkin,head);
 // View-dependent edge light and fine interference replace the opaque wire grid.
 const hologram=new T.ShaderMaterial({transparent:true,depthWrite:false,blending:T.AdditiveBlending,uniforms:{time:{value:0},assembly,jawMotion,cheekMotion},vertexShader:`${deformationGLSL}varying vec3 n;varying vec3 v;varying vec3 p;void main(){vec4 mv=modelViewMatrix*vec4(deformFace(position),1.);n=normalize(normalMatrix*normal);v=normalize(-mv.xyz);p=position;gl_Position=projectionMatrix*mv;}`,fragmentShader:`uniform float time;uniform float assembly;varying vec3 n;varying vec3 v;varying vec3 p;${maskGLSL}void main(){maskCut(p,assembly);float rim=pow(1.-abs(dot(normalize(n),normalize(v))),2.8);float scan=pow(.5+.5*sin(p.y*380.),18.);float band=exp(-pow((p.y-mod(time*.10,3.)+1.4)*12.,2.));gl_FragColor=vec4(.2,.68,1.,(rim*.33+scan*.035+band*.015)*smoothstep(.2,.85,assembly));}`});
 const faceLight=mesh(faceGeo,hologram,head,0,0,.001,1.003,1.003,1.003);
 const eyes=[];
 function curve(points,material,parent,radius=.013){const path=new T.CatmullRomCurve3(points.map(p=>new T.Vector3(...p)));return mesh(new T.TubeGeometry(path,36,radius,7,false),material,parent);}
 function makeEyelid(eye){
  const vertices=[],indices=[],lashPositions=[];
  for(let i=0;i<=28;i++){const x=-.178+i/28*.356,t=x/.178;vertices.push(x,.09,.025,x,.063*(1-t*t),.025);lashPositions.push(x,.063*(1-t*t),.027);}
  for(let i=0;i<28;i++){const k=i*2;indices.push(k,k+1,k+2,k+1,k+3,k+2);}
  const geometry=new T.BufferGeometry();geometry.setAttribute('position',new T.Float32BufferAttribute(vertices,3));geometry.setIndex(indices);geometry.computeVertexNormals();
  const material=skin.clone();material.side=T.DoubleSide;
  const lid=mesh(geometry,material,eye);
  lid.visible=false;
  const lashGeo=new T.BufferGeometry().setAttribute('position',new T.Float32BufferAttribute(lashPositions,3));
  eye.add(new T.Line(lashGeo,new T.LineBasicMaterial({color:0x193b50,transparent:true,opacity:.72})));
  return {lid,update(closure){lid.visible=closure>.72;const p=geometry.attributes.position,l=lashGeo.attributes.position;for(let i=0;i<=28;i++){const t=(i/28-.5)*2,arch=.063*(1-t*t);const y=arch*(1-closure)-.040*(1-t*t)*closure;p.setY(i*2+1,y);l.setY(i,y);}p.needsUpdate=true;l.needsUpdate=true;}};
 }
 for(const side of [-1,1]){
  const x=side*.295;
  const eye=new T.Group();eye.position.set(x,.2,.657);head.add(eye);
  const almond=new T.Shape();almond.moveTo(-.178,0);almond.bezierCurveTo(-.092,.094,.074,.094,.178,.008);almond.bezierCurveTo(.078,-.069,-.073,-.068,-.178,0);
  const scleraMaterial=new T.MeshPhysicalMaterial({color:0xc3ecf2,metalness:.04,roughness:.25,clearcoat:.65,clearcoatRoughness:.08,emissive:0x3f8da4,emissiveIntensity:.12,side:T.DoubleSide});
  mesh(sphere,scleraMaterial,eye,0,0,-.047,.184,.078,.022);
  const iris=new T.Group();eye.add(iris);
  mesh(new T.CircleGeometry(.061,48),new T.MeshBasicMaterial({color:0x168fc1}),iris,0,.005,.004);
  mesh(new T.TorusGeometry(.059,.003,8,48),glow,iris,0,.005,.006);
  mesh(new T.TorusGeometry(.043,.002,8,48),new T.MeshBasicMaterial({color:0x75e9ff}),iris,0,.005,.008);
  for(let i=0;i<32;i++){const a=i*Math.PI/16;curve([[Math.cos(a)*.018,Math.sin(a)*.018+.005,.009],[Math.cos(a+.04)*.054,Math.sin(a+.04)*.054+.005,.009]],i%4===0?glow:softGlow,iris,.0008);}
  const pupil=mesh(new T.CircleGeometry(.022,32),dark,iris,0,.005,.010);
  const cornea=mesh(sphere,new T.MeshPhysicalMaterial({color:0x86f1ff,transparent:true,opacity:.16,roughness:.06,metalness:.05,clearcoat:1,clearcoatRoughness:.02,depthWrite:false}),iris,0,.005,.014,.073,.068,.018);
  mesh(sphere,glow,iris,-.021,.026,.026,.009,.008,.003);
  const eyelid=makeEyelid(eye);
  curve([[-.178,0,.032],[-.097,.065,.034],[.012,.074,.035],[.112,.049,.033],[.178,.008,.032]],dark,eye,.006);
  curve([[-.178,0,.031],[-.092,-.040,.032],[.012,-.047,.033],[.104,-.029,.032],[.178,.008,.031]],new T.MeshBasicMaterial({color:0x4bb4ce,transparent:true,opacity:.85}),eye,.004);
  curve([[x-.15,.279,.615],[x-.06,.303,.642],[x+.06,.30,.624],[x+.15,.272,.584]],skin,head,.006);
  const brow=curve([[x-side*.16,.355,.615],[x,.39,.624],[x+side*.17,.347,.517]],new T.MeshBasicMaterial({color:0x183950,transparent:true,opacity:.85}),head,.010);
  eyes.push({eye,iris,eyelid,brow,pupil,side});
  curve([[side*.60,.02,.435],[side*.54,-.19,.475],[side*.44,-.29,.524],[side*.40,-.48,.501]],softGlow,head,.004);
  mesh(sphere,glow,head,side*.40,-.48,.507,.011,.011,.006);
  // Fine temple traces, kept away from the expressive eye surfaces.
  curve([[side*.54,.60,.365],[side*.63,.40,.345],[side*.68,.28,.302]],softGlow,head,.003);
 }
 mesh(sphere,lipMat,head,-.067,-.24,.887,.024,.01,.008);mesh(sphere,lipMat,head,.067,-.24,.887,.024,.01,.008);
 const mouth=new T.Group();mouth.position.set(0,-.47,.685);head.add(mouth);
 const inside=mesh(sphere,dark,mouth,0,-.003,-.004,.185,.006,.016);
 function lipGeometry(top){
  const p=[],idx=[];
  for(let i=0;i<=40;i++){
   const x=-.19+i/40*.38,t=x/.19,full=Math.max(0,1-t*t);
   const inner=top ? .005*full : -.006*full;
   const outer=top ? .032*full+.021*Math.exp(-Math.pow((Math.abs(t)-.3)/.19,2)) : -.052*full;
   for(let j=0;j<=6;j++){const f=j/6;p.push(x,T.MathUtils.lerp(inner,outer,f),.004+Math.sin(f*Math.PI)*.018*full);}
  }
  for(let i=0;i<40;i++)for(let j=0;j<6;j++){const k=i*7+j;idx.push(k,k+7,k+1,k+1,k+7,k+8);}
  const geo=new T.BufferGeometry();geo.setAttribute('position',new T.Float32BufferAttribute(p,3));geo.setIndex(idx);geo.computeVertexNormals();return geo;
 }
 const upper=mesh(lipGeometry(true),lipMat,mouth),lower=mesh(lipGeometry(false),lipMat,mouth);
 const teeth=mesh(sphere,new T.MeshStandardMaterial({color:0x9bb6c3,roughness:.5}),mouth,0,-.009,.006,.125,.011,.009);teeth.visible=false;
 mesh(new T.TorusGeometry(.031,.003,8,40),softGlow,head,0,.63,.589);mesh(sphere,glow,head,0,.63,.596,.012,.016,.006);
 curve([[0,.83,.495],[0,.71,.55]],softGlow,head,.003);
 const features=head.children.filter(child=>child!==faceMesh&&child!==faceLight);
 const featureMaterials=new Map();for(const feature of features)feature.traverse(o=>{if(o.material){const original=o.material;let entry=featureMaterials.get(original);if(!entry){const material=original.clone();material.transparent=true;entry={material,opacity:original.opacity};featureMaterials.set(original,entry);}o.material=entry.material;}});
 const halo=new T.Group();halo.position.set(0,0,-.85);root.add(halo);
 const auraMaterial=new T.ShaderMaterial({transparent:true,depthWrite:false,blending:T.AdditiveBlending,uniforms:{strength:{value:1}},vertexShader:`varying vec2 p;void main(){p=uv*2.-1.;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,fragmentShader:`uniform float strength;varying vec2 p;void main(){float d=length(p);float a=exp(-d*d*4.)*.07+exp(-pow((d-.65)*18.,2.))*.026;gl_FragColor=vec4(.08,.38,.8,a*strength);}`});
 mesh(new T.PlaneGeometry(5.2,5.2),auraMaterial,halo,0,0,-.05);
 for(const [r,opacity] of [[1.32,.16],[1.40,.06]])mesh(new T.TorusGeometry(r,.003,6,160),new T.MeshBasicMaterial({color:0x4fbaff,transparent:true,opacity}),halo);
 for(let i=0;i<64;i++){const a=i*Math.PI/32,r=1.43;const tick=mesh(new T.BoxGeometry(i%8===0?.026:.009,.003,.003),softGlow,halo,Math.cos(a)*r,Math.sin(a)*r,0);tick.rotation.z=a;}
 const arcs=new T.Group();halo.add(arcs);for(let i=0;i<4;i++){const arc=mesh(new T.TorusGeometry(1.38,.004,6,48,.25),softGlow,arcs);arc.rotation.z=i*Math.PI/2;}
 const points=[];let seed=39;const random=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296;};for(let i=0;i<190;i++)points.push((random()-.5)*5.3,(random()-.5)*5,(random()-.5)*2-1.5);
 const stars=new T.Points(new T.BufferGeometry().setAttribute('position',new T.Float32BufferAttribute(points,3)),new T.PointsMaterial({color:0x72b7e0,size:.011,transparent:true,opacity:.35}));scene.add(stars);
 // A persistent point surface converges from scattered light during assembly.
 const targets=[],origins=[];
 for(let i=0;i<p.count;i+=3){if(p.getZ(i)<.12)continue;targets.push(p.getX(i)*1.006,p.getY(i)*1.006,p.getZ(i)*1.006+.009);const a=random()*Math.PI*2,r=1.6+random()*1.7;origins.push(Math.cos(a)*r,Math.sin(a)*r,(random()-.35)*5);}
 const particleGeo=new T.BufferGeometry();particleGeo.setAttribute('position',new T.Float32BufferAttribute(targets,3));particleGeo.setAttribute('origin',new T.Float32BufferAttribute(origins,3));
 const particleMat=new T.ShaderMaterial({transparent:true,depthWrite:false,blending:T.AdditiveBlending,uniforms:{assembly,jawMotion,cheekMotion,pixelRatio:{value:renderer.getPixelRatio()}},vertexShader:`
 ${deformationGLSL}
 uniform float assembly;uniform float pixelRatio;attribute vec3 origin;varying float strength;varying float hue;
 void main(){
  float seed=fract(sin(dot(floor(position.xy*17.),vec2(12.9898,78.233)))*43758.5453);
  float t=smoothstep(seed*.30,.70+seed*.29,assembly);
  vec3 target=deformFace(position);
  vec3 q=mix(origin,target,t);
  q+=vec3(-origin.y,origin.x,sin(seed*6.28)*1.2)*sin(t*3.14159)*(1.-t)*.32;
  vec4 mv=modelViewMatrix*vec4(q,1.);gl_Position=projectionMatrix*mv;
  gl_PointSize=clamp((6.+(1.-t)*3.)*pixelRatio/-mv.z,1.,5.);
  float edge=max(smoothstep(.27,.66,abs(position.x)),max(smoothstep(.32,1.,position.y),1.-smoothstep(-1.,-.55,position.y)));
  strength=mix(.85,.07+edge*.62,t);hue=seed;
 }`,fragmentShader:`varying float strength;varying float hue;void main(){float d=length(gl_PointCoord-.5);if(d>.5)discard;gl_FragColor=vec4(mix(vec3(.18,.55,1.),vec3(.55,.92,1.),hue),pow(1.-d*2.,1.4)*strength);}`});
 const particles=new T.Points(particleGeo,particleMat);head.add(particles);
 const behavior=createPresenceMotion(random);
 let targetX=0,targetY=0,last=0;
 const pointer=e=>{const b=canvas.getBoundingClientRect();targetX=((e.clientX-b.left)/b.width-.5)*2;targetY=((e.clientY-b.top)/b.height-.5)*2;};const leave=()=>{targetX=0;targetY=0;};canvas.addEventListener('pointermove',pointer);canvas.addEventListener('pointerleave',leave);
 const resize=()=>{const {width,height}=canvas.getBoundingClientRect();if(!width||!height)return;renderer.setSize(width,height,false);camera.aspect=width/height;camera.position.z=camera.aspect<.85?6.0:4.8;camera.updateProjectionMatrix();};const observer=new ResizeObserver(resize);observer.observe(canvas);resize();
 function update(time,state,cue,level,reduced){
  const dt=Math.min(.1,time-last||.016);last=time;const blend=1-Math.exp(-dt*14);
  if(assemblyStart===null)assemblyStart=time;
  assembly.value=reduced?1:T.MathUtils.clamp((time-assemblyStart)/3.1,0,1);
  const featureFade=T.MathUtils.smoothstep(assembly.value,.38,.83);
  for(const feature of features)feature.visible=featureFade>.002;
  for(const {material,opacity} of featureMaterials.values())material.opacity=opacity*featureFade;
  const talking=state==='speaking',listening=state==='listening',thinking=state==='thinking';
  const pose=behavior.update(time,state,{x:targetX,y:targetY},reduced);
  head.rotation.set(pose.pitch,pose.yaw,pose.roll);head.position.z=pose.lean;
  root.position.y=reduced?0:Math.sin(time*1.1)*.007;
  for(const {iris,eyelid,brow,pupil,side}of eyes){
   const blink=side<0?pose.blinkLeft:pose.blinkRight;
   eyelid.update(T.MathUtils.clamp(blink+pose.lidRest*(1-blink),0,1));
   iris.position.x=pose.gazeX*.046;iris.position.y=pose.gazeY*.035;
   pupil.scale.x=pupil.scale.y=T.MathUtils.lerp(pupil.scale.x,pose.pupil,blend*.3);
   brow.position.y=pose.brow*(side<0?1:.82);brow.rotation.z=thinking?side*.008:0;
  }
  const jaw=cue.jaw??cue.open,press=cue.press??0;
  jawMotion.value=talking?T.MathUtils.lerp(jawMotion.value,jaw,blend):0;
  cheekMotion.value=T.MathUtils.lerp(cheekMotion.value,(cue.cheek??0)+pose.smile,blend*.55);
  const open=cue.open*.17,lipBlend=talking?blend:1;
  inside.scale.y=T.MathUtils.lerp(inside.scale.y,.004+open*.52,lipBlend);inside.position.y=-open*.47;
  lower.position.y=T.MathUtils.lerp(lower.position.y,-open+press*.012,lipBlend);
  lower.position.z=T.MathUtils.lerp(lower.position.z,cue.round*.027-press*.012,lipBlend);
  mouth.scale.x=T.MathUtils.lerp(mouth.scale.x,1+cue.wide*.19-cue.round*.29,lipBlend);
  upper.position.y=T.MathUtils.lerp(upper.position.y,cue.round*.012-press*.004,lipBlend);
  upper.position.z=T.MathUtils.lerp(upper.position.z,cue.round*.021,lipBlend);
  teeth.visible=talking&&cue.open>.10&&press<.5;
  teeth.scale.x=.11+cue.wide*.025;teeth.position.y=-.009;
  halo.rotation.z=reduced?0:Math.sin(time*.13)*.06;softGlow.opacity=listening?.45+level*.5:thinking?.45+(reduced?0:Math.sin(time*3)*.18):.5;
  hologram.uniforms.time.value=reduced?0:time;arcs.rotation.z=reduced?0:time*.025;
  auraMaterial.uniforms.strength.value=T.MathUtils.lerp(auraMaterial.uniforms.strength.value,listening?1.25+level*.6:talking?1.1+cue.open*.15:1,blend*.25);
  stars.rotation.y=reduced?0:Math.sin(time*.06)*.05;renderer.render(scene,camera);
 }
 return {update,reassemble(){assemblyStart=null;assembly.value=0;},dispose(){observer.disconnect();canvas.removeEventListener('pointermove',pointer);canvas.removeEventListener('pointerleave',leave);const geometries=new Set(),materials=new Set();scene.traverse(o=>{if(o.geometry)geometries.add(o.geometry);for(const m of o.material?(Array.isArray(o.material)?o.material:[o.material]):[])materials.add(m);});geometries.forEach(g=>g.dispose());materials.forEach(m=>m.dispose());renderer.dispose();}};
}
