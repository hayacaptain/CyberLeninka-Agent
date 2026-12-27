(async function(){
if(matchMedia('(prefers-reduced-motion: reduce)').matches) return;
const article=document.querySelector('article.recommendation');
const splash=document.documentElement.classList.contains('starting');
const url=article?.querySelector('h3 a')?.href;
if(!splash && (!url || sessionStorage.getItem('shown27')===url)) return;
const c=document.createElement('canvas'),g=c.getContext('2d'),pi=Math.PI,ta=2*pi;
if(!g?.roundRect) return;
const frames=[];
c.width=640;c.height=840;
let index=0,ink,muted,blue,paper,dark,bg,t,seed=234
const rnd=()=>((seed=seed*16807%2147483647)/2147483647),stars=Array.from({length:220},()=>[rnd()*640,rnd()*840,rnd(),rnd()*ta])
function ease(a,b){let v=Math.min(1,Math.max(0,(t-a)/(b-a)));return v*v*(3-2*v)}
function box(x,y,w,h,r,col,stroke=false){g.beginPath();g.roundRect(x,y,w,h,r);if(stroke){g.strokeStyle=col;g.stroke()}else{g.fillStyle=col;g.fill()}}
function line(x,y,a,b,col){g.beginPath();g.moveTo(x,y);g.lineTo(a,b);g.strokeStyle=col;g.stroke()}
function text(v,x,y,s,col,ital=false,align='center'){g.fillStyle=col;g.font=(ital?'italic ':'')+s+'px "Times New Roman",serif';g.textAlign=align;g.fillText(v,x,y)}
function wash(x,y,r,col){let f=g.createRadialGradient(x,y,0,x,y,r);f.addColorStop(0,col);f.addColorStop(1,col.slice(0,7)+'00');box(x-r,y-r,2*r,2*r,0,f)}
function star(x,y,r,col,n=5){g.beginPath();for(let i=0;i<2*n;i++){let a=pi*i/n-pi/2,v=r*(i%2?.37:1);g.lineTo(x+Math.cos(a)*v,y+Math.sin(a)*v)}g.closePath();g.fillStyle=col;g.fill()}
function mark(x,y,s,col){
g.save();g.translate(x,y);g.scale(s,s)
for(let d of [-1,1]){g.save();g.scale(d,1)
for(let i=2;i>=0;i--){g.beginPath();g.moveTo(0,15+i*6);g.quadraticCurveTo(13,-6+i*10,41+i*4,-5+i*7);g.lineTo(48+i*4,2+i*7);g.quadraticCurveTo(24,2+i*7,0,20+i*6);g.fillStyle=i===2?'#899af9':col;g.fill()}g.restore()}
g.beginPath();g.moveTo(-2,13);g.bezierCurveTo(1,-19,30,-12,32,-35);g.quadraticCurveTo(31,-19,20,-11);g.quadraticCurveTo(6,-2,-2,13);g.fillStyle=col;g.fill()
g.shadowBlur=14;g.shadowColor='#609fff';star(33,-35,12,col,4);star(8,-27,4,col,4);star(-5,-16,3,col,4);g.restore()}
function ring(x,y,r,col){g.beginPath();g.arc(x,y,r,0,ta);g.strokeStyle=col;g.stroke()}
function back(){
let f=g.createLinearGradient(-90,-165,120,165);f.addColorStop(0,'#2c3b75');f.addColorStop(.58,'#17254e');f.addColorStop(1,'#24366a')
box(-111,-173,222,346,13,f)
let silver='#b5c5ee'
box(-103,-165,206,330,9,silver,true)
function shape(path,color,stroke=silver){let p=new Path2D(path);g.fillStyle=color;g.fill(p);g.strokeStyle=stroke;g.stroke(p)}
g.save();g.lineWidth=1.2
shape('M-76 86 V-24 Q-76 -96 0 -135 Q76 -96 76 -24 V86 Z','#2a407b')
for(let d of [1,-1]){
g.save();g.scale(d,1)
shape('M0 -135 Q76 -96 76 -24 L34 -56 Z','#5165a0')
shape('M34 -56 L76 -24 V86 L34 53 Z','#384f92')
shape('M0 -135 L34 -56 L0 -28 Z','#7388be')
shape('M0 -28 L34 -56 V53 L0 74 Z','#26366a')
line(0,-28,76,15,'#99ace0')
star(84,-140,5,silver,4)
g.restore()}
ring(0,-28,24,'#c7d6fc')
star(0,-28,34,'#f4f3ff',4)
for(let d of [1,-1]){
g.save();g.scale(d,1)
shape('M0 76 Q32 51 84 70 L84 95 Q43 83 0 106 Z','#374888')
shape('M0 92 Q38 72 80 82 L77 59 Q24 49 0 83 Z','#869bd7')
shape('M0 87 Q26 63 72 70 L66 42 Q21 39 0 79 Z','#cedaff','#eef1ff')
shape('M0 84 Q17 51 55 48 L40 24 Q9 34 0 79 Z',d>0?'#99acdf':'#f1f2ff','#f0f3ff')
g.restore()}
shape('M0 83 Q6 45 32 19 L16 4 Q-4 30 0 83 Z','#f5f4ff','#e1e9ff')
line(-38,133,-9,133,silver);line(9,133,38,133,silver);star(0,133,5,silver,4)
g.restore()}
function deck(){
g.save();g.translate(320-148*ease(6.6,7.8),440+30*ease(6.6,7.8));g.globalAlpha*=1-ease(6.98,7.95)
for(let j=6;j>=0;j--){g.save();g.rotate((j-3)*(.032+.054*ease(5.5,6.3)));g.translate((j-3)*4,j*2);g.shadowColor='#040d3440';g.shadowBlur=10;box(-112,-174,224,348,13,'#abb8e4');g.shadowBlur=0;back();g.restore()}
g.restore()}
function panel(d){
dark=d;bg=d?'#08122a':'#f5f6ff';ink=d?'#eff4ff':'#192747';muted=d?'#b9c9ed':'#4a5986';blue=d?'#b2c2ff':'#374fae';paper=d?'#142447':'#ffffff'
const w=c.width,h=c.height,cover=Math.max(w/640,h/840)
g.save();box(0,0,w,h,0,bg)
let startup=1-ease(4.35,5.25)
if(t<4.2){
g.save();g.globalAlpha=(1-ease(.75,4.2))*.93
g.drawImage(frames[Math.min(83,Math.floor(t*24))],(w-cover*640)/2,(h-cover*840)/2,640*cover,840*cover)
g.globalCompositeOperation='color';box(0,0,w,h,0,d?'#224fc8':'#657ce8');g.restore()
box(0,0,w,h,0,d?'#03174498':'#dce4ff4a')}
wash(.88*w,.31*h,.37*h,d?'#15469973':'#8fa6ff4b');wash(.05*w,.87*h,.39*h,d?'#37378873':'#c4b8ff70')
for(let [x,y,r,a] of stars){g.save();g.globalAlpha=(.4+.22*Math.sin(t*1.6+a))*ease(.35,2.1);star(x*w/640,y*h/840-8*Math.sin(a+t*.35),r>.965?4:1.55*r,d?'#c5deff':'#6d87e5',4);g.restore()}
const scale=Math.min(w/560,h/720)
g.translate(w/2,h/2);g.scale(scale,scale);g.translate(-320,-420)
if(startup>0){
g.save();g.globalAlpha=startup*ease(.85,2.35);wash(320,400,320,d?'#061533ed':'#fffffffa')
mark(320,350+21*(1-ease(1,2.55)),1.28+.18*ease(1,2.55),d?'#edf7ff':'#344ba3')
g.globalAlpha=startup*ease(1.52,2.65);text('КиберЛенинка Агент',320,461,43,ink)
g.globalAlpha=startup*ease(2.15,3.35);text('Через тернии к звёздам',320,509,24,muted,true)
g.restore()}
g.restore()}
function deal(){
g.clearRect(0,0,640,840);g.save();
g.save();g.globalAlpha*=ease(5,5.62);g.translate(0,74*(1-ease(5,5.62)));deck()
let slide=ease(6,7.07),fall=ease(6.96,8.35),turn=ease(7.05,8.23),k=ease(8.15,8.98)
let x=320+133*slide-133*fall,y=440-32*slide+19*fall+7*Math.sin(pi*fall)
if(turn>.4){g.save();g.globalAlpha*=Math.sin(pi*ease(7.45,9.3));for(let i=0;i<34;i++){let a=i*2.399,r=(125+170*ease(7.45,9.3))*(.8+stars[i][2]*.38);star(320+r*Math.cos(a),430+r*Math.sin(a)*.8,2+stars[i][2]*5,blue,4)}g.restore()}
g.translate(x,y);g.rotate(-.16+.42*slide-.26*fall);let z=Math.cos(pi*turn),s=1+.045*Math.sin(pi*fall);g.scale(Math.max(.003,Math.abs(z))*s,s)
g.transform(1,.17*Math.sin(pi*turn),0,1,0,0)
g.shadowBlur=27;g.shadowColor='#020d3940';g.shadowOffsetY=10;box(-110-158*k,-172+11*k,220+316*k,344-22*k,12,paper);g.shadowBlur=0;g.shadowColor='transparent'

if(z>=0)back();else star(0,0,35,blue)
g.restore();g.restore()}
const overlay=document.createElement('button');
overlay.type='button';
overlay.className=splash?'cinema opening':'cinema dealing';
overlay.setAttribute('aria-label','Пропустить анимацию');
overlay.append(c);
const label=document.createElement('span');
label.textContent='Пропустить';
overlay.append(label);
if(splash){
 const pages=await (await fetch('/pages.json')).json();
 await Promise.all(pages.map(async (src,n)=>{
   const bytes=Uint8Array.from(atob(src.split(',')[1]),x=>x.charCodeAt(0));
   const u=URL.createObjectURL(new Blob([bytes],{type:'image/jpeg'}));
   const img=new Image(); img.src=u;
   try {await img.decode();frames[n]=img} finally{URL.revokeObjectURL(u)}
 }));
 if(!document.documentElement.classList.contains('starting'))return;
 sessionStorage.setItem('intro27','1');
}else{
 sessionStorage.setItem('shown27',url);
 article.classList.add('waiting-card');
 article.scrollIntoView({block:'center'});
}
document.body.append(overlay);
let finished=false;
function end(){
 document.documentElement.classList.remove("starting");finished=true;overlay.remove();article?.classList.remove('waiting-card');
 document.removeEventListener('keydown',skip);
}
function skip(e){if(e.key==='Escape'||e.key==='Tab')end()}
document.addEventListener('keydown',skip);
overlay.onclick=end;
setTimeout(end,5500);
const start=performance.now();
function tick(now){
 if(finished)return;
 const d=document.documentElement.dataset.theme==='dark';
 t=Math.max(0,now-start)/1000*(splash?1.14:1.55)+(splash?0:5);
 if(t>=(splash?5.25:8.95)){end();return}
 if(splash){
  if(c.width!==innerWidth||c.height!==innerHeight){c.width=innerWidth;c.height=innerHeight}
  panel(d);document.documentElement.classList.remove("starting")
 }
 else{paper=d?'#142447':'#fff';blue=d?'#b2c2ff':'#374fae';deal()}
 requestAnimationFrame(tick)
}
requestAnimationFrame(tick)
})().catch(console.warn).finally(()=>{if(!document.querySelector(".opening"))document.documentElement.classList.remove("starting")})
