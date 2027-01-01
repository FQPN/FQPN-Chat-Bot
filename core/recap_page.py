"""1.22.4: the stream recap's page for OBS (/overlay/recap; core/recap.py has the settings and the numbers). One of four looks, always
drawn 1920 x 1080 and scaled to the Browser Source. The characters are the Arena's (core/arena_look.py, core/arena_3d.py)."""
from . import arena_look as _look

PAGE = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Stream recap · FQPN's Chat Bot</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;700;800;900&family=Tajawal:wght@400;500;700;800;900&display=swap">
<style>
*{box-sizing:border-box;min-width:0}html,body{margin:0;height:100%;overflow:hidden;background:transparent}
/* ---- the recap itself: always 1920 x 1080, like the OBS scene ---- */
#st{position:absolute;top:0;left:0;width:1920px;height:1080px;transform-origin:0 0;overflow:hidden;background:#0b0b0c;color:#fff;line-height:1.1;font-family:Outfit,Tajawal,sans-serif}
#st[dir=rtl]{font-family:Tajawal,Outfit,sans-serif}
:where(#st) *{margin:0}
#bg,#ly,#cv,#fr{position:absolute;inset:0;width:100%;height:100%}
#st h2{font-weight:900;letter-spacing:-.035em;line-height:1;white-space:nowrap}#st[dir=rtl] h2{letter-spacing:0;line-height:1.16}
#st .n{font-family:Outfit,sans-serif;font-weight:800;letter-spacing:-.03em;font-variant-numeric:tabular-nums;line-height:1;display:block}
.cut{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pn{position:absolute;text-align:center;transform:translateX(-50%)}
.pn b{display:block;line-height:1.3}
.tk{position:absolute;display:flex;align-items:center;overflow:hidden}.tk strong{flex:none;z-index:1;align-self:stretch;display:flex;align-items:center}
.mq{display:flex;flex:none;width:max-content;animation:mq 40s linear infinite}.mq span{flex:none;padding-inline-end:60px;white-space:nowrap}
@keyframes mq{to{transform:translateX(-50%)}}[dir=rtl] .mq{animation-name:mr}@keyframes mr{to{transform:translateX(50%)}}
.in{animation:up .6s cubic-bezier(.2,.9,.25,1) both;animation-delay:calc(var(--d)*1s)}@keyframes up{from{opacity:0;transform:translateY(36px)}to{opacity:1;transform:none}}
.ris{animation:ris .55s cubic-bezier(.2,1.15,.3,1) both;animation-delay:calc(var(--d)*1s)}@keyframes ris{from{transform:translate(-50%,130%)}to{transform:translate(-50%,0)}}
.fade{animation:fd .9s ease both;animation-delay:calc(var(--d)*1s)}@keyframes fd{from{opacity:0}}

/* 1. app: the dashboard's own ground, panels and hairlines */
.app .glow{position:absolute;width:1500px;height:1500px;inset-inline-start:-330px;top:-420px;border-radius:50%;background:radial-gradient(circle,color-mix(in srgb,var(--ac) 40%,transparent),transparent 66%);animation:dr 14s ease-in-out infinite alternate}
@keyframes dr{to{transform:translate(90px,60px)}}
.app .pl{position:absolute;background:#0f0f10;border:2px solid #222224;border-radius:26px;overflow:hidden}
.app .hd{position:absolute;inset-inline:64px;top:52px;display:flex;align-items:center;justify-content:space-between;gap:40px}
.app .hd h2{font-weight:800}.app .lv{flex:none;font-size:32px;color:#b2b2ba;display:flex;align-items:center;gap:16px}.app .lv::before{content:"";width:16px;height:16px;border-radius:50%;background:var(--al)}
.app .sg{inset-inline-start:64px;top:200px;width:1080px;height:666px;background:#0f0f10}
.app .disc{position:absolute;left:50%;top:52px;width:600px;height:600px;margin-left:-300px;border-radius:50%;background:linear-gradient(160deg,var(--ac),var(--dp))}
.app .ring{position:absolute;left:50%;top:-18px;width:740px;height:740px;margin-left:-370px;border-radius:50%;border:2px solid #2a2a2d}.app .ring.b{top:-98px;width:900px;height:900px;margin-left:-450px;border-color:#1d1d20}
.app .bk{position:absolute;background:#18181a;border:2px solid #2b2b2e;border-bottom:0;border-radius:16px 16px 0 0;padding:15px 12px 0;text-align:center}
.app .bk b{display:block;font-size:34px;font-weight:700;line-height:1.3}.app .bk span{font-size:25px;color:#b2b2ba}.app .bk.w{background:#f3f3f5;border-color:#f3f3f5;color:#101012;padding-top:20px}.app .bk.w b{font-size:44px;font-weight:800}.app .bk.w span{font-size:30px;color:var(--aw);font-weight:700}
.app .rt{position:absolute;inset-inline-end:64px;top:200px;width:684px;height:666px;display:flex;flex-direction:column;gap:28px}
.app .rt .pl{position:relative;flex:1 1 0}
.app .ng{display:grid;grid-template-columns:1fr 1fr;flex:0 0 auto!important}.app .ng div{padding:24px 32px 20px;border-top:2px solid #222224;margin-top:-2px}.app .ng div:nth-child(even){border-inline-start:2px solid #222224}.app .ng div:last-child:nth-child(odd){grid-column:1/-1}
.app .ng .n{font-size:84px;font-weight:700}.app .ng span{font-size:27px;color:#9a9aa2}
.app .ng.solo{flex:1 1 0!important;grid-template-columns:1fr}.app .ng.solo div{display:flex;flex-direction:column;justify-content:center;border-inline-start:0!important}.app .ng.solo .n{font-size:118px}.app .ng.four{grid-template-columns:1fr 1fr}.app .ng.four .n{font-size:100px}.app .ng.four div:nth-child(even){border-inline-start:2px solid #222224!important}.app .ng.solo span{font-size:32px}.app .al{display:flex;flex-direction:column}.app .al div{flex:1;display:grid;grid-template-columns:1fr auto;align-content:center;align-items:center;gap:0 20px;padding:0 32px;border-top:2px solid #222224;margin-top:-2px}
.app .al span{font-size:23px;color:#9a9aa2;line-height:1.25}.app .al b{font-size:33px;font-weight:700;grid-row:2;line-height:1.2}.app .al i{font-style:normal;grid-row:1/3;grid-column:2;font-size:29px;font-weight:700;color:var(--al)}
.app .tk{inset-inline:64px;bottom:56px;height:128px;font-size:34px;font-weight:500}.app .tk strong{background:#0f0f10;padding-inline:36px 32px;font-weight:700}.app .tk .mq{color:#b2b2ba}
.app.nof .sg,.app.nof .rt{height:816px}.app.nof .disc{top:120px}.app.nof .ring{top:50px}.app.nof .ring.b{top:-30px}

/* 2. poster */
#st.pst,.scn .pst{background:var(--ac)}.pst .ttl,.pst .col.a,.scn .pst .top{color:var(--on)}
.pst .ray{position:absolute;left:50%;top:640px;width:2600px;height:2600px;margin:-1300px 0 0 -1300px;background:repeating-conic-gradient(var(--dk) 0 9deg,transparent 9deg 18deg);-webkit-mask:radial-gradient(circle,#000 20%,transparent 62%);mask:radial-gradient(circle,#000 20%,transparent 62%);animation:sp 120s linear infinite}@keyframes sp{to{transform:rotate(360deg)}}
.pst .dot{position:absolute;inset:0;background:radial-gradient(circle,#0b0b0c 32%,transparent 36%) 0 0/20px 20px;-webkit-mask:linear-gradient(200deg,transparent 52%,rgba(0,0,0,.55));mask:linear-gradient(200deg,transparent 52%,rgba(0,0,0,.55))}
.pst .ttl{position:absolute;left:0;right:0;top:22px;height:420px;display:grid;place-items:center}
.pst .flr{position:absolute;inset-inline:0;bottom:0;height:206px;background:#0b0b0c}
.pst .pn b{font-size:38px;font-weight:800}.pst .pn span{font-size:27px;color:#c9c9cf}.pst .pn.w b{font-size:48px}.pst .pn.w span{color:var(--al);font-weight:700;font-size:30px}
.pst .col{position:absolute;top:462px;height:400px;display:flex;flex-direction:column;justify-content:center;gap:16px}.pst .col.a{inset-inline-start:64px;width:480px}.pst .col.b{inset-inline-end:64px;width:440px;gap:14px}
.pst .col.a div{display:flex;align-items:baseline;gap:18px}.pst .col.a .n{font-size:88px;font-weight:900}.pst .col.a span{font-size:30px;font-weight:700}.pst .c3 .n{font-size:104px!important}.pst .c2 div,.pst .c1 div{display:block!important}.pst .c2 .n{font-size:132px!important}.pst .c1 .n{font-size:176px!important}.pst .c2 span{font-size:38px!important}.pst .c1 span{font-size:48px!important}
.pst .col.b div{background:#0b0b0c;padding:10px 22px 9px;display:grid;grid-template-columns:1fr auto;gap:0 14px;align-items:center}.pst .col.b span{font-size:22px;color:#c9c9cf;line-height:1.25}.pst .col.b b{font-size:33px;font-weight:800;grid-row:2;line-height:1.25}.pst .col.b i{font-style:normal;font-weight:700;font-size:25px;grid-row:1/3;grid-column:2;max-width:170px;text-align:end}
.pst .tk{inset-inline:0;bottom:0;height:78px;background:#fff;color:#0b0b0c;font-size:31px;font-weight:500}.pst .tk strong{background:#fff;padding-inline:64px 28px;font-weight:800}
.pst .lv{position:absolute;inset-inline-start:64px;bottom:106px;font-size:30px;font-weight:700}
.pst.nof .lv{bottom:64px}

/* 3. stage */
.stg{background:#08080a}
.stg .wal{position:absolute;inset:0 0 250px;background:linear-gradient(#08080a,color-mix(in srgb,var(--ac) 42%,#08080a))}
.stg .wal::after{content:"";position:absolute;inset:0;background:repeating-linear-gradient(90deg,rgba(0,0,0,.34) 0 3px,transparent 3px 120px)}
.stg .fl{position:absolute;inset:auto 0 0;height:250px;background:linear-gradient(color-mix(in srgb,var(--ac) 34%,#0c0c0f),#08080a 72%)}
.stg .bm{position:absolute;top:-40px;width:560px;height:920px;margin-left:-280px;clip-path:polygon(44% 0,56% 0,100% 100%,0 100%);background:linear-gradient(rgba(255,255,255,.5),rgba(255,255,255,.05) 82%,transparent);transform-origin:50% 0;animation:sw 7s ease-in-out infinite alternate}
.stg .bm.s{background:linear-gradient(color-mix(in srgb,var(--al) 70%,transparent),color-mix(in srgb,var(--al) 9%,transparent) 82%,transparent)}
@keyframes sw{from{transform:rotate(calc(var(--r) - 5deg))}to{transform:rotate(calc(var(--r) + 5deg))}}
.stg .rig{position:absolute;inset:0 0 auto;height:30px;background:repeating-linear-gradient(60deg,#2b2b30 0 5px,transparent 5px 34px),repeating-linear-gradient(-60deg,#2b2b30 0 5px,#111114 5px 34px);border-bottom:5px solid #2b2b30}
.stg .ttl{position:absolute;left:0;right:0;top:54px;text-align:center}.stg .ttl p{font-size:34px;font-weight:500;margin-top:10px;color:#e6e6ea}
.stg .scr{position:absolute;top:250px;width:520px;height:560px;background:#0b0b0d;border:5px solid #2f2f35;border-radius:10px;padding:16px 36px;display:flex;flex-direction:column;box-shadow:0 0 90px color-mix(in srgb,var(--ac) 55%,transparent)}
.stg .scr.l{left:56px;transform:perspective(1500px) rotateY(20deg);transform-origin:0 50%}.stg .scr.r{right:56px;transform:perspective(1500px) rotateY(-20deg);transform-origin:100% 50%}
.stg .scr::after{content:"";position:absolute;inset:0;background:repeating-linear-gradient(transparent 0 4px,rgba(0,0,0,.28) 4px 6px)}
.stg .scr>div{flex:1;display:flex;flex-direction:column;justify-content:center;border-top:2px solid #2a2a2f}.stg .scr>div:first-child{border:0}
.stg .scr .n{font-size:84px;color:#fff}.stg .scr span{font-size:29px;color:#c9c9cf}.stg .scr b{font-size:40px;font-weight:800;line-height:1.2}.stg .scr i{font-style:normal;font-size:30px;font-weight:700;color:var(--al)}
.stg .rs{position:absolute;text-align:center}.stg .rs::before{content:"";position:absolute;inset:-34px 0 auto;height:36px;background:#3a3a41;clip-path:polygon(9% 0,91% 0,100% 100%,0 100%)}
.stg .rs div{height:100%;background:linear-gradient(#212126,#131316);border-top:5px solid var(--al);padding-top:4px}.stg .rs b{display:block;font-size:34px;font-weight:700;line-height:1.3;padding:0 10px}.stg .rs span{font-size:26px;color:#c9c9cf}
.stg .rs.w::before{background:color-mix(in srgb,var(--ac) 55%,#fff)}.stg .rs.w div{background:linear-gradient(var(--ac) 30%,color-mix(in srgb,var(--ac) 72%,#0b0b0c));border-color:#fff;padding-top:10px;color:var(--on)}.stg .rs.w b{font-size:44px;font-weight:800}.stg .rs.w span{font-size:30px;color:inherit;font-weight:700}
.stg .tk{inset-inline:0;bottom:0;height:86px;background:#000;border-top:4px solid #2f2f35;font-size:33px;font-weight:700;color:var(--al)}.stg .tk strong{background:#000;color:#fff;padding-inline:64px 30px}

/* 4. scenes */
.scn .bgc{position:absolute;inset:0}.scn .ac{background:var(--ac);color:var(--on)}.scn .bk{background:#0b0b0c;color:#fff}.scn .wt{background:#fff;color:#0b0b0c}
.scn .big{position:absolute;inset-inline:90px;top:50%;transform:translateY(-54%)}.scn .big p{font-size:84px;font-weight:700;margin-top:6px}.scn .wt .n{color:var(--aw)}
.scn .aw{position:absolute;inset-inline-start:90px;top:50%;width:1080px;transform:translateY(-54%)}.scn .aw p{font-size:60px;font-weight:500}.scn .aw h2{margin:14px 0 26px;padding:6px 0}.scn .aw i{font-style:normal;font-weight:800;display:inline-block;font-size:62px;background:#fff;color:#0b0b0c;padding:16px 34px 12px;line-height:1.15}.scn .ac .aw i{background:#0b0b0c;color:#fff}
.scn .half{position:absolute;inset-block:0;inset-inline-end:0;width:720px;background:var(--hf);clip-path:polygon(200px 0,100% 0,100% 100%,0 100%)}[dir=rtl] .scn .half,.scn[dir=rtl] .half{clip-path:polygon(0 0,520px 0,100% 100%,0 100%)}
.scn .top{position:absolute;inset-inline:0;top:56px;text-align:center}
.scn .flr{position:absolute;inset:auto 0 0;height:250px;background:#0b0b0c}
.scn .pn b{font-size:48px;font-weight:800;color:#fff}.scn .pn span{font-size:34px;color:#c9c9cf}.scn .pn.w b{font-size:64px}.scn .pn.w span{color:var(--al);font-weight:700}
.scn .tk{inset-inline:0;bottom:0;height:80px;background:#fff;color:#0b0b0c;font-size:32px;font-weight:500}.scn .tk strong{background:#fff;padding-inline:64px 28px;font-weight:800}
.scn .wipe{position:absolute;inset:-10% -60%;background:linear-gradient(100deg,transparent 0,transparent 1%,var(--al) 1%,var(--al) 16%,#0b0b0c 16%,#0b0b0c 84%,#fff 84%,#fff 99%,transparent 99%);transform:translateX(130%);animation:wp .8s cubic-bezier(.6,0,.35,1) both}@keyframes wp{from{transform:translateX(130%)}to{transform:translateX(-130%)}}[dir=rtl] .scn .wipe,.scn[dir=rtl] .wipe{animation-direction:reverse}
#st[hidden]{display:none}.pst .col.b i{white-space:nowrap}
</style></head><body><div id="st" hidden><div id="bg"></div><canvas id="cv"></canvas><div id="fr"></div></div>
<script>/*NLOOK*/</script>
<script>{
const $=i=>document.getElementById(i),st=$('st'),bg=$('bg'),fr=$('fr'),cv=$('cv'),g=cv.getContext('2d'),Q=new URLSearchParams(location.search),EDIT=!!Q.get('edit'),
PFX=location.pathname.replace(/\/overlay\/recap$/,''),calm=EDIT&&matchMedia('(prefers-reduced-motion:reduce)').matches;   /* (OBS always moves, whatever Windows is set to) */
const esc=s=>String(s).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
let C=null,R=null,lang='en',VER='',SIG='',t0=0,api=null,D=[],hit={},CF=[],acts=[],scenes=null,si=-1,tOff=0,S=1,asked=false,shown=!(window.obsstudio&&document.hidden),played=0;
const F={en:'New followers',ar:'المتابعين الجدد'},H={en:'GG, chat!',ar:'شكرًا يا شات'},CLS={app:'app',poster:'pst',stage:'stg',scenes:'scn'},PC=['#ffb02e','#4db8ff','#7be37b'];
const sty=()=>CLS[C.style],fol=()=>C.followers&&R.fol.length>0;
/* ---- colour: whatever is picked stays readable ---- */
const rgb=h=>[1,3,5].map(i=>parseInt(h.substr(i,2),16)),hx=a=>'#'+a.map(v=>Math.round(v).toString(16).padStart(2,'0')).join(''),mix=(a,b,k)=>{const x=rgb(a),y=rgb(b);return hx(x.map((v,i)=>v+(y[i]-v)*k))},
lum=h=>{const a=rgb(h).map(v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4});return a[0]*.2126+a[1]*.7152+a[2]*.0722},con=(a,b)=>{const x=lum(a),y=lum(b);return(Math.max(x,y)+.05)/(Math.min(x,y)+.05)};
const vivid=h=>{let[R,G,B]=rgb(h).map(v=>v/255),M=Math.max(R,G,B),m=Math.min(R,G,B),d=M-m,L=(M+m)/2,H=!d?0:M==R?((G-B)/d+6)%6:M==G?(B-R)/d+2:(R-G)/d+4,s=!d?0:d/(1-Math.abs(2*L-1));if(s>.25)s=Math.max(s,.95);let o=h;for(let i=0;i<60;i++){const c=(1-Math.abs(2*L-1))*s,x=c*(1-Math.abs(H%2-1)),k=L-c/2,a=[[c,x,0],[x,c,0],[0,c,x],[0,x,c],[x,0,c],[c,0,x]][Math.floor(H)%6];o=hx(a.map(v=>Math.max(0,Math.min(255,(v+k)*255))));if(con(o,'#131316')>=5.6)break;L+=.012}return o};
function paint(){let f=C.color,l=C.color,i=0;let w=f;while(con(w,'#ffffff')<5&&i++<60)w=mix(w,'#000000',.05);const lt=con(f,'#ffffff')<2.6;if(!lt)f=w;st.style.setProperty('--on',lt?'#0b0b0c':'#ffffff');st.style.setProperty('--aw',w);i=0;l=vivid(l);if(lum(f)<.02)f=mix(f,'#ffffff',.12);st.style.setProperty('--ac',f);st.style.setProperty('--al',l);st.style.setProperty('--dp',mix(f,'#0b0b0c',.55));st.style.setProperty('--dk',mix(f,'#000000',lt?.1:.2));C.f=f;C.l=l}
/* ---- pieces ---- */
const rtl=()=>lang=='ar',X=x=>rtl()?1920-x:x,title=()=>esc(C.title||H[lang]),num=(k,d)=>`<b class="n" data-k="${k.k}" data-n="${k.v}" data-d="${d}">${k.v.toLocaleString('en')}</b>`,who=n=>`<bdi>${esc(n)}</bdi>`;
const tick=d=>{if(!fol())return '';let a=R.fol;return `<div class="tk in pl" style="--d:${d}"><strong>${F[lang]}</strong><div class="mq">${[...a,...a].map(f=>`<span>${who(f)}</span>`).join('')}</div></div>`};
/* a few names fit: they stand still, once */
const still=()=>bg.querySelectorAll('.tk').forEach(e=>{const m=e.querySelector('.mq'),n=m.children.length/2,w=m.scrollWidth/2;if(w<1920-e.querySelector('strong').offsetWidth+(n>8?0:-120)){while(m.children.length>n)m.lastChild.remove();m.style.animation='none'}else m.style.animationDuration=Math.max(18,w/62)+'s'});
const fitT=(el,w,max)=>{if(!el)return;el.style.fontSize=max+'px';const s=el.scrollWidth,r=document.createRange();r.selectNodeContents(el);const k=r.getBoundingClientRect().width/(S*1);if(k>w)el.style.fontSize=Math.floor(max*w/k)+'px'};
/* where the characters stand: three, or only the winner (R.pod is best first; the winner stands in the middle) */
const cast=pos=>[[1,0],[0,1],[2,2]].filter(([p])=>R.pod[p]&&(C.three||!p)).map(([p,i])=>{const z=R.pod[p],P={...z,...pos[i],c:z.c||PC[p],x:X(pos[i].x),i};if(!p)P.w=1;return P});
const L={
app(){const H=fol()?866:1016;acts=cast([{x:274,y:H-118,h:300,at:1.2},{x:604,y:H-196,h:fol()?372:470,at:1.9},{x:934,y:H-118,h:300,at:.8}]);const ps=x=>x-64;
 bg.innerHTML=`<div class="glow"></div><div class="hd in" style="--d:.05"><h2></h2>${R.live?`<div class="lv">${esc(R.live)}</div>`:''}</div><div class="pl sg in" style="--d:.15"><div class="ring b"></div><div class="ring"></div><div class="disc"></div>${acts.map(p=>{const w=p.w?364:300,h=H-p.y+6,x=rtl()?1080-(1920-p.x-64):p.x-64;return`<div class="bk ris ${p.w?'w':''}" style="--d:${p.at-.5};left:${x}px;width:${w}px;height:${h}px;bottom:-2px;transform:translate(-50%,0)"><b class="cut">${who(p.n)}</b><span>${esc(p.u)}</span></div>`}).join('')}</div>
 <div class="rt"><div class="pl ng in ${R.awards.length?'':R.nums.length>3?'solo four':'solo'}" style="--d:.3">${R.nums.map((k,i)=>`<div>${num(k,.5+i*.12)}<span>${esc(k.t)}</span></div>`).join('')}</div>${R.awards.length?`<div class="pl al in" style="--d:.5">${R.awards.map((k,i)=>`<div class="in" style="--d:${2.3+i*.15}"><span>${esc(k.t)}</span><b class="cut">${who(k.n)}</b><i>${esc(k.u)}</i></div>`).join('')}</div>`:''}</div>${tick(.7)}`;
 bg.querySelector('h2').innerHTML=title();fitT(bg.querySelector('h2'),1280,116)},
pst(){const Y=fol()?882:920;acts=cast([{x:680,y:Y,h:300,at:1.2},{x:960,y:Y+8,h:408,at:1.8},{x:1240,y:Y,h:300,at:.85}]);
 bg.innerHTML=`<div class="ray"></div><div class="dot"></div><div class="ttl in" style="--d:.05"><h2>${title()}</h2></div><div class="flr" style="height:${1080-Y+8}px"></div>
 <div class="col a c${R.nums.length}">${R.nums.map((k,i)=>`<div class="in" style="--d:${.4+i*.12}">${num(k,.5+i*.12)}<span>${esc(k.t)}</span></div>`).join('')}</div><div class="col b">${R.awards.map((k,i)=>`<div class="in" style="--d:${2.2+i*.15}"><span>${esc(k.t)}</span><b class="cut">${who(k.n)}</b><i>${esc(k.u)}</i></div>`).join('')}</div>
 ${acts.map(p=>`<div class="pn ${p.w?'w':''}" style="left:${p.x}px;top:${Y+20}px;width:${p.w?320:270}px"><div class="in" style="--d:${p.at}"><b class="cut">${who(p.n)}</b><span>${esc(p.u)}</span></div></div>`).join('')}<div class="lv in" style="--d:.6">${esc(R.live)}</div>${tick(.5)}`;fitT(bg.querySelector('h2'),1780,420)},
stg(){const Y=fol()?994:1080;acts=cast([{x:690,y:822,h:275,at:1.3},{x:960,y:772,h:348,at:2},{x:1230,y:822,h:275,at:.9}]);
 bg.innerHTML=`<div class="wal"></div><div class="fl"></div>${[[300,-14,1],[690,7,1],[960,0,0],[1230,-7,1],[1620,14,1]].map(([x,r,s],i)=>`<div class="bm ${s?'s':''}" style="left:${x}px;--r:${r}deg;animation-delay:${-i*2.3}s"></div>`).join('')}<div class="rig"></div><div class="ttl in" style="--d:.1"><h2>${title()}</h2><p>${esc(R.live)}</p></div>
 <div class="fade" style="--d:.4"><div class="scr ${rtl()?'r':'l'}">${R.nums.slice(0,R.awards.length?4:Math.ceil(R.nums.length/2)).map((k,i)=>`<div>${num(k,.7+i*.12)}<span>${esc(k.t)}</span></div>`).join('')}</div></div>${!R.awards.length&&R.nums.length>1?`<div class="fade" style="--d:.7"><div class="scr ${rtl()?'l':'r'}">${R.nums.slice(Math.ceil(R.nums.length/2)).map((k,i)=>`<div>${num(k,.9+i*.12)}<span>${esc(k.t)}</span></div>`).join('')}</div></div>`:''}${R.awards.length?`<div class="fade" style="--d:.7"><div class="scr ${rtl()?'l':'r'}">${R.awards.map((k,i)=>`<div><span>${esc(k.t)}</span><b class="cut">${who(k.n)}</b><i>${esc(k.u)}</i></div>`).join('')}</div></div>`:''}
 ${acts.map(p=>`<div class="rs ris ${p.w?'w':''}" style="--d:${p.at-.55};left:${p.x}px;top:${p.y+18}px;width:${p.w?300:250}px;height:${p.w?146:96}px;transform:translate(-50%,0)"><div><b class="cut">${who(p.n)}</b><span>${esc(p.u)}</span></div></div>`).join('')}${tick(.6)}`;fitT(bg.querySelector('h2'),1100,132)},
scn(){scenes=[{d:2.8,c:'ac',f(){return`<div class="big"><h2 class="in fit" data-w="1740" data-m="430" style="--d:.45">${title()}</h2><p class="in" style="--d:.7">${esc(R.live)}</p></div>`}},
 ...R.nums.map((k,i)=>({d:2.1,c:['bk','wt','ac','bk'][i],f(){return`<div class="big"><div class="in" style="--d:.3"><b class="n fit" data-n="${k.v}" data-k="${k.k}" data-d=".35" data-w="1740" data-m="560">${k.v.toLocaleString('en')}</b></div><p class="in" style="--d:.5">${esc(k.t)}</p></div>`}})),
 ...R.awards.map((k,i)=>({d:3,c:i%2?'bk':'ac',who:k,f(){return`<div class="half" style="--hf:${i%2?'var(--ac)':'#0b0b0c'}"></div><div class="aw"><p class="in" style="--d:.4">${esc(k.t)}</p><h2 class="in fit" data-w="980" data-m="210" style="--d:.5">${who(k.n)}</h2><i class="in" style="--d:.75">${esc(k.u)}</i></div>`}})),
 ...R.pod.length?[{d:9,c:'ac',pod:1,f(){const Y=fol()?856:900;return`<div class="ray" style="top:600px"></div><div class="top in" style="--d:.3"><h2 class="fit" data-w="1700" data-m="170">${esc(R.podt)}</h2></div><div class="flr" style="height:${1080-Y}px"></div>${cast(pd()).map(p=>`<div class="pn ${p.w?'w':''}" style="left:${p.x}px;top:${Y+20}px;width:${p.w?440:380}px"><div class="in" style="--d:${p.at}"><b class="cut">${who(p.n)}</b><span>${esc(p.u)}</span></div></div>`).join('')}${tick(.5)}`}}]:[]];si=-1}};
const pd=()=>{const Y=fol()?856:900;return[{x:500,y:Y+8,h:430,at:1.1},{x:960,y:Y+14,h:545,at:1.7},{x:1420,y:Y+8,h:430,at:.7}]};
function scene(i,start){si=i;const s=scenes[i];s.t0=start;hit={};D=[];bg.innerHTML=`<div class="bgc ${s.c}${s.pod?' pst':''}">${s.f()}</div>`;if(s.pod)bg.firstChild.style.background='var(--ac)';bg.querySelectorAll('.fit').forEach(e=>fitT(e,+e.dataset.w,+e.dataset.m));fr.innerHTML='<div class="wipe"></div>';
 acts=s.pod?cast(pd()):s.who?[{n:s.who.n,c:s.who.c||(i%2?'#ffb02e':'#4db8ff'),l:s.who.l,x:X(1530),y:1010,h:690,at:.75,i:1,solo:1}]:[];if(s.pod){confetti(1.7);still()}}
/* ---- running it ---- */
const seg=(x,a,b)=>Math.max(0,Math.min(1,(x-a)/(b-a))),eo=x=>1-(1-x)**3;
function confetti(at){CF=[];if(!C.confetti||calm)return;const cs=['#ffffff',C.l,'#ffc53a',C.f];for(let i=0;i<110;i++)CF.push({x:Math.random()*1920,y:-40-Math.random()*700,v:430+Math.random()*330,s:10+Math.random()*13,a:Math.random()*7,w:1.5+Math.random()*4,c:cs[i%4],at,o:20+Math.random()*50})}
function draw(){if(!C||!R)return;const on=C.on||EDIT;st.hidden=!on;if(!on){acts=[];scenes=null;bg.innerHTML='';return}
 fit();paint();st.dir=rtl()?'rtl':'ltr';st.lang=lang;scenes=null;fr.innerHTML='';st.className=sty()+(fol()?'':' nof');hit={};D=[];CF=[];si=-1;L[sty()]();if(!scenes)confetti(2);still();
 if(api)for(const p of [...R.pod,...R.awards])try{api.top(C.kind,p.l%NLC.K[C.kind].looks.length)}catch(e){}played=performance.now();t0=played;tOff=0}
function fit(){const w=innerWidth||1920,h=innerHeight||1080;S=Math.min(w/1920,h/1080);st.style.transform=`translate(${(w-1920*S)/2}px,${(h-1080*S)/2}px) scale(${S})`;const r=Math.min(1,Math.max(.4,Math.min(2,devicePixelRatio||1)*S));if(cv.r!==r){cv.width=1920*r;cv.height=1080*r;cv.r=r}}
function dust(x,y,n,s){for(let i=0;i<n;i++){const d=i%2?1:-1;D.push({x:x+d*Math.random()*60,y,vx:d*(80+Math.random()*340)*s,vy:-Math.random()*150*s,r:(10+Math.random()*22)*s,t:0,l:.4+Math.random()*.45})}}
const oc=document.createElement('canvas'),og=oc.getContext('2d');
let last=0;function frame(now){requestAnimationFrame(frame);if(!C||!R||st.hidden||!shown||document.hidden&&!window.obsstudio)return;step(now)}
function step(now){const dt=Math.min(.05,Math.max(0,(now-last)/1000));last=now;let t=(now-t0)/1000+tOff;const r=cv.r||1;
 if(scenes){const all=scenes.reduce((a,s)=>a+s.d,0),T0=t%all;let a=0,i=0;while(T0>=a+scenes[i].d){a+=scenes[i].d;i++}if(i!=si){if(i<si){L.scn();i=Math.min(i,scenes.length-1)}scene(i)};t=T0-a}
 if(calm)t=60;
 bg.querySelectorAll('[data-n]').forEach(b=>{const d=+b.dataset.d,v=Math.round(b.dataset.n*eo(seg(t,d,d+(scenes?1:1.5)))).toLocaleString('en');if(b.textContent!==v)b.textContent=v});
 g.setTransform(1,0,0,1,0,0);g.clearRect(0,0,cv.width,cv.height);const W=acts.find(p=>p.w||p.solo),sh=calm||!W?0:14*Math.max(0,1-(t-W.at)/.4)*(t>W.at);
 [...acts].sort((a,b)=>(a.w||0)-(b.w||0)).forEach(p=>{const look=p.l%NLC.K[C.kind].looks.length,top=api?api.top(C.kind,look):125,k=p.h/Math.max(112,top),big=p.w||p.solo,u=t-p.at;if(u<-.42)return;
  const P={t,sd:p.i*2.1,w:0,look,col:p.c,yaw:big?.42:.62,champ:p.w?1:0,arm:0};let h=0;
  if(u<0){h=Math.max(0,-u*u*900-u*760);P.sp={v:big?'super':'cannon',h:h/k,k:null}}
  else if(u<.75){P.sp={v:big?'super':'cannon',h:0,k:Math.min(1,u/.6)};if(!hit[p.i]){hit[p.i]=1;if(u<.3)dust(p.x,p.y,big?18:9,big?1.5:1)}}
  else{const c=(t+p.i*1.7)%6.4;P.d=big?Math.min(1,seg(u,1.1,1.5)):Math.min(seg(c,.2,.5),1-seg(c,2.6,2.9));P.dm=big?(Math.floor(t/5)%2):0;P.dk=t;P.nw=P.d>.05?1:0}
  const x=p.x+(Math.random()-.5)*sh,y=p.y-h+(Math.random()-.5)*sh,fl=p.solo?!rtl():p.w?rtl():(p.i==2)!=rtl();
  if(h<4){g.setTransform(r,0,0,r,x*r,y*r);g.scale(k,k);g.fillStyle='rgba(8,0,2,.4)';g.beginPath();g.ellipse(0,0,34,4.5,0,0,7);g.fill()}
  const put=(c,a,b)=>{c.setTransform(r,0,0,r,a*r,b*r);if(fl)c.scale(-1,1);c.scale(k,k);if(api)try{api.shot(c,C.kind,P,k*r)}catch(e){api=null}if(!api)NLC.draw(c,C.kind,{t,sd:p.l,look,col:p.c,champ:P.champ,w:0,ph:0,d:P.d||0},false)};
  put(g,x,y)});
 /* the floor of the stage gives the picture back, faintly */
 if(sty()=='stg'&&!calm){const y0=918,n=Math.round(150*r);oc.width=cv.width;oc.height=n;og.setTransform(1,0,0,-1,0,n);og.drawImage(cv,0,Math.round((y0-430)*r),cv.width,Math.round(360*r),0,0,cv.width,n);og.setTransform(1,0,0,1,0,0);og.globalCompositeOperation='destination-in';const q=og.createLinearGradient(0,0,0,n);q.addColorStop(0,'rgba(0,0,0,.3)');q.addColorStop(1,'rgba(0,0,0,0)');og.fillStyle=q;og.fillRect(0,0,oc.width,n);og.globalCompositeOperation='source-over';g.setTransform(1,0,0,1,0,0);g.globalCompositeOperation='destination-over';g.drawImage(oc,0,Math.round(y0*r));g.globalCompositeOperation='source-over'}
 D.forEach(d=>{d.t+=dt;d.x+=d.vx*dt;d.y+=d.vy*dt;d.vx*=.05**dt;const q=d.t/d.l;if(q>=1)return;g.setTransform(r,0,0,r,d.x*r,d.y*r);const R=d.r*(q<.2?q*5:1-(q-.2)/.8);g.fillStyle='#120c1a';g.beginPath();g.arc(0,0,R+3,0,7);g.fill();g.fillStyle='#fff';g.beginPath();g.arc(0,0,R,0,7);g.fill()});D=D.filter(d=>d.t<d.l);
 CF.forEach(c=>{const u=t-c.at;if(u<0)return;const y=c.y+c.v*u;if(y>1100||y<-40)return;const s=Math.cos(u*c.w+c.a);g.setTransform(r,0,0,r,(c.x+Math.sin(u*1.3+c.a)*c.o)*r,y*r);g.rotate(c.a+u*.9);g.fillStyle=s<0?mix(c.c,'#000000',.3):c.c;g.fillRect(-c.s/2,-c.s*.8*Math.abs(s)/1,c.s,c.s*1.6*Math.abs(s))})}
/* ---- the app: what to show, about every two seconds ---- */
function napping(){if(window.parent===window)return false;try{return document.hidden||!!(parent.asleep&&parent.asleep())}catch(e){return false}}
/* the 3D models; without a graphics card the same characters are drawn flat */
function three(then){if(asked)return then();asked=true;const s=document.createElement('script');s.onload=()=>{try{window.NL3D_SIZE=1100;api=window.NL3D(NLC.K);api.lost=()=>{api=null}}catch(e){api=null}then()};s.onerror=then;window.NL3D_SIZE=1100;s.src=PFX+'/overlay/arena3d.js?v='+VER;document.head.appendChild(s)}
let busy=null;
async function load(again){if(busy){await busy;if(!again)return}let done;busy=new Promise(r=>done=r);
 try{const r=await fetch(PFX+'/overlay/recap/data'+(EDIT?'?edit=1'+(Q.get('real')?'&real=1':''):''),{cache:'no-store'});if(r.ok){const d=await r.json();if(VER&&d.v!==VER){location.reload();return}VER=d.v;lang=d.lang=='ar'?'ar':'en';R=d.data;
  const sig=JSON.stringify([d.cfg,lang,d.play]);if(again||sig!==SIG)C=d.cfg;      /* (paint() keeps the worked-out colours on C: only a redraw may replace it) */
  if(again||sig!==SIG){SIG=sig;if(C.on||EDIT)three(draw);else draw()}
  else if(!scenes)R.nums.forEach(k=>{const e=bg.querySelector(`[data-k="${k.k}"]`);if(e)e.dataset.n=k.v})}}catch(e){}finally{busy=null;done()}}
async function loop(){if(!napping())await load();setTimeout(loop,EDIT?900:shown?2000:4000)}
/* OBS says when the ending scene goes on air: the recap starts then, with the numbers of that moment */
function air(on){const was=shown;shown=on;if(on&&(!was||performance.now()-played>1500))load(true)}
addEventListener('obsSourceActiveChanged',e=>air(!!(e.detail&&e.detail.active)));addEventListener('obsSourceVisibleChanged',e=>{const v=!!(e.detail&&e.detail.visible);if(v!==shown)air(v)});
addEventListener('message',e=>{if(e.origin===location.origin&&e.data&&e.data.fqpn=='recap')load(!!e.data.play)});
addEventListener('resize',fit);if(document.fonts)document.fonts.ready.then(()=>{if(C&&performance.now()-played<1200)draw()});
loop();requestAnimationFrame(frame);window.recap={get api(){return !!api},get acts(){return acts}};
}</script></body></html>""".replace("/*NLOOK*/", _look.JS)

import hashlib as _h
VERSION = _h.sha1(PAGE.encode("utf-8")).hexdigest()[:10]      # changes with the app: an open page (OBS) reloads itself
