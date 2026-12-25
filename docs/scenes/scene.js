import * as T from '/node_modules/three/build/three.module.js';
const R=(seed=>()=>((seed=Math.imul(seed^seed>>>15,1|seed)+0x6D2B79F5|0,((seed^seed>>>14)>>>0)/4294967296)))(7);
const DARK=()=>window.DARK;
// albedo relative to the ground: 1 is the page itself
const TONE={clay:()=>DARK()?7:1.12,soft:()=>DARK()?5.4:1.02,ink:()=>DARK()?34:.05,red:()=>null,plate:()=>DARK()?1.25:1.01,hull:()=>DARK()?5.8:1.12};
const mats={};
const mat=(k)=>mats[k]??=(()=>{const c=new T.Color();if(k==='red')DARK()?c.setRGB(26,8.5,5.2):c.setRGB(.42,.075,.04);else c.setScalar(TONE[k]());return new T.MeshLambertMaterial({color:c,side:T.DoubleSide})})();
const box=(w,h,d)=>new T.BoxGeometry(w,h,d);
let G;
const put=(g,m,x,y,z,ry=0,rx=0,rz=0)=>{const o=new T.Mesh(g,mat(m));o.position.set(x,y,z);o.rotation.set(rx,ry,rz);o.castShadow=o.receiveShadow=true;G.add(o);return o};
// a corrugated container: L x H x W, lying along x
const cache={};
function boxGeo(L=6.06,H=2.55,W=2.4){return cache[L]??=(()=>{const s=new T.Shape();const n=Math.round(L/.34),p=L/n,d=.075;const a=[];a.push([-L/2,-W/2]);for(let i=0;i<n;i++){const x=-L/2+i*p;a.push([x+p*.12,-W/2],[x+p*.3,-W/2+d],[x+p*.62,-W/2+d],[x+p*.8,-W/2])}a.push([L/2,-W/2]);const nz=7,q=W/nz;for(let i=0;i<nz;i++){const z=-W/2+i*q;a.push([L/2,z+q*.12],[L/2-d,z+q*.3],[L/2-d,z+q*.62],[L/2,z+q*.8])}a.push([L/2,W/2]);for(let i=n-1;i>=0;i--){const x=-L/2+i*p;a.push([x+p*.8,W/2],[x+p*.62,W/2-d],[x+p*.3,W/2-d],[x+p*.12,W/2])}a.push([-L/2,W/2]);s.moveTo(...a[0]);a.slice(1).forEach(v=>s.lineTo(...v));const g=new T.ExtrudeGeometry(s,{depth:H-.22,bevelEnabled:false});g.rotateX(Math.PI/2);g.translate(0,(H-.22)/2,0);return g})()}
function can(x,y,z,tone='clay',L=6.06,ry=0){const o=new T.Group();const a=new T.Mesh(boxGeo(L),mat(tone));const cap=box(L+.02,.11,2.42);const t=new T.Mesh(cap,mat(tone)),b=new T.Mesh(cap,mat(tone));t.position.y=1.22;b.position.y=-1.22;o.add(a,t,b);o.traverse(m=>{m.castShadow=m.receiveShadow=true});o.position.set(x,y+1.28,z);o.rotation.y=ry;G.add(o);return o}
const pick=(ink=.05)=>{const r=R();return r<ink?'ink':r<.34?'soft':'clay'};
function outline(L,B,grow=0){const s=new T.Shape(),l=L/2+grow,b=B/2+grow,bow=B*1.05;s.moveTo(-l+1.2,-b);s.quadraticCurveTo(-l,-b,-l,-b+1.4);s.lineTo(-l,b-1.4);s.quadraticCurveTo(-l,b,-l+1.2,b);s.lineTo(l-bow,b);s.quadraticCurveTo(l-bow*.25,b*.86,l+1.5,0);s.quadraticCurveTo(l-bow*.25,-b*.86,l-bow,-b);s.closePath();return s}
const slab=(shape,h,m,y,x=0,z=0,ry=0)=>{const g=new T.ExtrudeGeometry(shape,{depth:h,bevelEnabled:false,curveSegments:40});g.rotateX(-Math.PI/2);return put(g,m,x,y,z,ry)};
function ship({x=0,z=0,ry=0,L=92,B=17.5,bays=11,ink=.05}={}){const keep=G,g=new T.Group();G=g;
 [[5.2,.0],[3.2,.16],[1.5,.32]].forEach(([w,y])=>slab(outline(L,B,w),.16,'plate',y));
 slab(outline(L-1.6,B-1.2),2.6,'hull',.3);slab(outline(L,B),3.2,'hull',2.6);
 const rim=outline(L,B);rim.holes.push(outline(L,B,-.42));slab(rim,.95,'hull',5.8);
 const step=7.15,x0=-L/2+17.5;
 for(let i=0;i<bays;i++){const bx=x0+i*step;if(bx>L/2-11)break;const near=(L/2-bx);const rows=near<16?4:near<23?5:6;const top=near<16?2:near<23?3:4+(R()<.5?1:0);
  put(box(.35,1.1,B-1.6),'clay',bx-step/2,6.3,0);
  for(let r=0;r<rows;r++){const t=Math.max(1,top-(R()<.28?1:0)-(R()<.08?1:0));for(let k=0;k<t;k++)can(bx,5.9+k*2.6,(r-(rows-1)/2)*2.5,pick(ink))}}
 // the house
 const hx=-L/2+9.4;put(box(5.4,15,B-3.4),'clay',hx,13.2,0);for(let k=0;k<5;k++)put(box(5.7,.22,B-3),'soft',hx,8.4+k*2.6,0);put(box(4.4,2.2,B+1.6),'clay',hx,21.6,0);put(box(4.5,.75,B+1.7),'ink',hx+.06,21.9,0);put(box(4.9,.35,B+2),'clay',hx,22.9,0);put(new T.CylinderGeometry(.16,.22,5,12),'clay',hx,25.5,0);put(box(.2,.2,4),'clay',hx,26.2,0);
 put(box(3.6,8.5,5),'clay',-L/2+4.2,10.3,0);put(box(3.7,1.5,5.1),'ink',-L/2+4.2,13.6,0);
 put(new T.CylinderGeometry(.14,.22,6,12),'clay',L/2-4.4,9.2,0);
 G=keep;g.position.set(x,0,z);g.rotation.y=ry;G.add(g);return g}
const bar=(x1,y1,z1,x2,y2,z2,w,m='clay')=>{const a=new T.Vector3(x1,y1,z1),b=new T.Vector3(x2,y2,z2),d=b.clone().sub(a);const o=new T.Mesh(box(w,d.length(),w),mat(m));o.position.copy(a.add(b).multiplyScalar(.5));o.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),d.normalize());o.castShadow=o.receiveShadow=true;G.add(o)};
// a ship-to-shore crane standing at z (sea side) .. z-15, boom over the water
function crane(x,z,q,{trolley=8,hang=14,load='ink'}={}){const w=8,legs=30,back=z-14;
 for(const sx of [-w,w]){bar(x+sx,q,z,x+sx*.86,q+legs,z,1.15);bar(x+sx,q,back,x+sx*.86,q+legs,back,1.15);bar(x+sx,q+9,z,x+sx,q+9,back,.9);bar(x+sx*.95,q+9,z,x+sx*.87,q+legs-3,back,.5);bar(x+sx*.86,q+legs,z,x+sx*.86,q+legs,back,1);put(box(3.4,1.5,1.7),'soft',x+sx,q+.7,z);put(box(3.4,1.5,1.7),'soft',x+sx,q+.7,back)}
 bar(x-w,q+9,z,x+w,q+9,z,.9);bar(x-w,q+9,back,x+w,q+9,back,.9);bar(x-w*.86,q+legs,z,x+w*.86,q+legs,z,1);bar(x-w*.86,q+legs,back,x+w*.86,q+legs,back,1);
 for(const sx of [-2.1,2.1]){bar(x+sx,q+legs+1.3,back-13,x+sx,q+legs+1.3,z+27,1);bar(x+sx*.7,q+legs+13,z-2,x+sx,q+legs+1.6,z+23,.3);bar(x+sx*.7,q+legs+13,z-2,x+sx,q+legs+1.6,z+12,.3);bar(x+sx*.7,q+legs+13,z-2,x+sx,q+legs+1.6,back-11,.3);bar(x+sx*2.6,q+legs,z,x+sx*.7,q+legs+13,z-2,.75);bar(x+sx*2.6,q+legs,back,x+sx*.7,q+legs+13,z-2,.4)}
 for(let k=0;k<9;k++)bar(x-2.1,q+legs+1.3,back-12+k*6.4,x+2.1,q+legs+1.3,back-12+k*6.4,.4);bar(x-1.5,q+legs+13,z-2,x+1.5,q+legs+13,z-2,.6);
 put(box(7,4,7.5),'clay',x,q+legs+4,back-6);
 const tz=z+trolley,ty=q+legs+.6;put(box(5.4,1,3.2),'soft',x,ty,tz);put(box(2,2.2,2),'ink',x+3.6,ty-1.6,tz);
 for(const sx of [-1.9,1.9])for(const sz of [-.8,.8])bar(x+sx,ty,tz+sz,x+sx,hang+3.3,tz+sz,.11,'ink');put(box(6,.5,2.3),'soft',x,hang+3,tz);can(x,hang,tz,load)}
function yard(x0,z0,q,nx,nz,ink=.04,h=3){for(let i=0;i<nx;i++)for(let j=0;j<nz;j++){const t=1+Math.floor(R()*h+.35);for(let k=0;k<Math.min(t,h);k++)can(x0+i*6.7,q+k*2.6,z0+j*2.62,pick(ink))}}
const SC={
 port(){const q=3.2,z=-15;const s=new T.Shape();s.moveTo(-150,0);s.lineTo(150,0);s.lineTo(150,110);s.lineTo(-150,110);
  [[3.6,0],[1.8,.16]].forEach(([w,y])=>put(box(300,.16,100),'plate',0,y+.08,z-50+w));put(box(300,q,100),'plate',0,q/2,z-50);put(box(300,.5,.8),'soft',0,q+.2,z-.6);
  for(const dz of [-3.2,-17.2])put(box(300,.1,.3),'soft',0,q+.05,z+dz+.0);
  for(let i=-15;i<16;i++)put(new T.CylinderGeometry(.34,.44,.9,12),'ink',i*9.5,q+.45,z-1.5);
  crane(-6,z-3.2,q,{trolley:14,hang:29,load:'ink'});crane(34,z-3.2,q,{trolley:-8,hang:11,load:'clay'});
  yard(-122,z-40,q,6,5,.05,3);yard(-74,z-40,q,7,5,.05,4);yard(-20,z-40,q,6,5,.05,4);yard(28,z-40,q,7,5,.05,4);yard(82,z-40,q,7,5,.05,3);
  ship({x:4,z:0,L:96,bays:11});
  const k=G;const t=new T.Group();G=t;[[1.6,0]].forEach(([w,y])=>slab(outline(13,5,w),.14,'plate',y));slab(outline(13,5),1.7,'hull',.1);put(box(4,2,3),'clay',-.6,2.8,0);put(box(4.1,.6,3.1),'ink',-.6,3.2,0);put(new T.CylinderGeometry(.5,.5,2,16),'ink',-3.6,3,0);G=k;t.position.set(-66,0,13);t.rotation.y=.35;G.add(t);
  return {dir:[-.36,.5,1],at:[2,20,-8],w:178}},
 stack(){for(let i=0;i<5;i++)for(let j=0;j<4;j++)for(let k=0;k<5;k++){if(j===3&&i===2&&k===2)continue;if(k===4&&(i+j)%3===0)continue;can(i*6.35-12.7,k*2.6,j*2.55-5,R()<.25?'soft':'clay')}
  can(2*6.35-12.7,2*2.6,3*2.55-5+5.1,'red');[[1.6,0]].forEach(([w,y])=>put(box(33+w*2,.14,11+w*2),'plate',0,y,-1.2));
  return {dir:[.75,.62,1],at:[1,5.6,0],w:40}},
 away(){const wk=(x,z,l,w,ry)=>{const s=new T.Shape();s.moveTo(0,0);s.quadraticCurveTo(-l*.5,w,-l,w*.2);s.quadraticCurveTo(-l*.5,w*.35,0,0);slab(s,.2,'plate',0,x,z,ry)};
  for(let i=0;i<6;i++){wk(30-i*17,9+i*1.6,70-i*3,5,-.17-i*.012);const m=new T.Group(),k=G;G=m;wk(30-i*17,9+i*1.6,70-i*3,5,-.17-i*.012);G=k;m.scale.z=-1;G.add(m)}
  ship({L:104,bays:12,ink:.07});return {dir:[-.34,1.5,.9],at:[-26,4,0],w:215}},
};
window.draw=async(name,W,H,N)=>{const s=new T.Scene();G=new T.Group();s.add(G);const v=SC[name]();
 const g=new T.Mesh(new T.PlaneGeometry(2000,2000),new T.MeshLambertMaterial({color:new T.Color().setScalar(1)}));g.rotation.x=-Math.PI/2;g.receiveShadow=true;s.add(g);
 const r=new T.WebGLRenderer({antialias:false});r.setSize(64,64,false);r.shadowMap.enabled=true;r.shadowMap.type=T.PCFShadowMap;r.toneMapping=T.NoToneMapping;
 const h=v.w*H/W;const cam=new T.OrthographicCamera(-v.w/2,v.w/2,h/2,-h/2,1,900);const at=new T.Vector3(...v.at);cam.position.copy(new T.Vector3(...v.dir).normalize().multiplyScalar(400).add(at));cam.lookAt(at);
 const li=new T.DirectionalLight(0xffffff,1);li.castShadow=true;li.shadow.mapSize.set(window.MAP||2048,window.MAP||2048);const e=v.w*.62;Object.assign(li.shadow.camera,{left:-e,right:e,top:e,bottom:-e,near:1,far:900});li.shadow.bias=-.0006;li.shadow.normalBias=.06;s.add(li,li.target);s.add(new T.AmbientLight(0xffffff,.42));li.target.position.copy(at);
 const f={type:T.FloatType,minFilter:T.NearestFilter,magFilter:T.NearestFilter};const one=new T.WebGLRenderTarget(W,H,f),sum=new T.WebGLRenderTarget(W,H,{...f,depthBuffer:false});
 const q=new T.Mesh(new T.PlaneGeometry(2,2),new T.MeshBasicMaterial({map:one.texture,blending:T.CustomBlending,blendSrc:T.OneFactor,blendDst:T.OneFactor,blendEquation:T.AddEquation,depthTest:false,transparent:true}));const qs=new T.Scene();qs.add(q);const qc=new T.OrthographicCamera(-1,1,1,-1,0,1);r.autoClear=false;r.setRenderTarget(sum);r.setClearColor(0,0);r.clear();
 let ref=0;const sun=new T.Vector3(-.5,1,.62).normalize();
 for(let i=0;i<N;i++){const isSun=i%5<2;let d;if(isSun){d=sun.clone().add(new T.Vector3((R()-.5)*.26,(R()-.5)*.26,(R()-.5)*.26)).normalize()}else{const a=R()*6.2832,u=Math.sqrt((i*.618034)%1),c=Math.sqrt(1-u*u);d=new T.Vector3(Math.cos(a)*u,Math.max(.12,c),Math.sin(a)*u).normalize()}
  li.position.copy(at).addScaledVector(d,400);li.intensity=(isSun?1.15:.95/Math.max(.35,d.y));ref+=li.intensity*Math.max(0,d.y)/Math.PI+.42/Math.PI;
  cam.setViewOffset(W,H,(R()-.5),(R()-.5),W,H);r.setRenderTarget(one);r.setClearColor(0,1);r.clear();r.render(s,cam);r.setRenderTarget(sum);r.render(qs,qc);if(i%16===15)await new Promise(x=>setTimeout(x))}
 const px=new Float32Array(W*H*4);r.readRenderTargetPixels(sum,0,0,W,H,px);const c=document.createElement('canvas');c.width=W;c.height=H;const x=c.getContext('2d'),im=x.createImageData(W,H);
 const bg=DARK()?[24,23,21]:[240,238,233];const lin=v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4,srgb=v=>255*(v<=.0031308?v*12.92:1.055*Math.min(1,v)**(1/2.4)-.055);const B=bg.map(lin),warm=[.97,1,1.05];
 for(let y=0;y<H;y++)for(let i=0;i<W;i++){const a=((H-1-y)*W+i)*4,o=(y*W+i)*4;for(let k=0;k<3;k++){let l=px[a+k]/ref;l=l<1?Math.pow(l,warm[k]*1.18):l;let val=B[k]*l;if(!DARK()&&val>.93)val=.93+(val-.93)*.35;im.data[o+k]=srgb(val)+(((i*7+y*13)%16)/16-.5)*.9}im.data[o+3]=255}
 x.putImageData(im,0,0);return c.toDataURL('image/png')};
window.ready=true;
