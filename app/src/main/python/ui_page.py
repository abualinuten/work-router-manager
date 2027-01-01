# -*- coding: utf-8 -*-
"""واجهة «مدير راوتر العمل»: زبائن شبكة الضيوف، أجهزة المحل، QR، والإعدادات."""

PAGE = r'''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>مدير راوتر العمل</title>
<style>
:root{--pri:#1f4e78;--pri2:#2f6aa3;--ok:#1e8e3e;--okb:#e6f4ea;--warn:#b26a00;--warnb:#fff4d6;--bad:#c62828;--badb:#fdecec;
 --bg:#f1f3f7;--card:#fff;--ink:#1d2433;--sub:#6b7486;--line:#e7eaf0;--r:16px}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{overflow-x:hidden;max-width:100%}.row>*{min-width:0}input.in{min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Tahoma,Arial;padding-bottom:84px}
button,input{font:inherit}button{cursor:pointer}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}

header{position:sticky;top:0;z-index:5;background:var(--pri);color:#fff;padding:12px 16px;display:flex;align-items:center;gap:10px}
header h1{font-size:18px;margin:0;flex:1;min-width:0}header .sm{display:block;font-size:12px;opacity:.8;font-weight:400;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ib{flex:none}
.ib{width:40px;height:40px;border-radius:12px;border:0;background:#ffffff22;color:#fff;font-size:18px;display:grid;place-items:center}
.ib svg{display:block;width:22px;height:22px;transform-origin:50% 50%}.ib.spin svg{animation:rot .9s linear infinite}@keyframes rot{to{transform:rotate(360deg)}}

main{padding:12px;max-width:640px;margin:0 auto}
.sec{font-size:13px;color:var(--sub);margin:16px 4px 8px;font-weight:600}
.card{overflow-wrap:anywhere;background:var(--card);border-radius:var(--r);padding:14px;box-shadow:0 1px 2px #0000000d,0 2px 10px #00000008;margin-bottom:10px}
.mac{direction:ltr;unicode-bidi:isolate;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12.5px;color:var(--sub)}
.chip{display:inline-flex;align-items:center;gap:4px;font-size:12px;padding:2px 9px;border-radius:20px;background:#eef1f5;color:#4a5568;white-space:nowrap}
.c-ok{background:var(--okb);color:var(--ok)}.c-warn{background:var(--warnb);color:var(--warn)}.c-bad{background:var(--badb);color:var(--bad)}
.btn{border:0;border-radius:10px;padding:7px 12px;font-weight:600;min-height:36px;font-size:14px}
.mini{border:0;border-radius:9px;padding:5px 10px;font-size:13px;font-weight:600;min-height:32px;background:#eef1f5;color:var(--ink)}
.mini.ok{background:var(--ok);color:#fff}.mini.bad{background:var(--badb);color:var(--bad)}
.b-pri{background:var(--pri);color:#fff}.b-ok{background:var(--ok);color:#fff}.b-bad{background:var(--badb);color:var(--bad)}.b-ghost{background:#eef1f5;color:var(--ink)}
.row{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.row>*{min-width:0}.row>.grow{flex:1 1 0;min-width:0}.row>button{flex-shrink:0}
input.in{min-width:0;width:100%;padding:9px 12px;border:1px solid #d6dbe4;border-radius:12px;background:#fff;font-size:16px}
input.in:focus{outline:2px solid var(--pri2);border-color:transparent}
.empty{text-align:center;color:var(--sub);padding:28px 10px}
</style></head><body>

<style>
/* الرئيسية */
.alert{display:flex;gap:10px;align-items:flex-start;padding:12px;border-radius:14px;margin-bottom:8px;background:var(--card);border-inline-start:4px solid var(--warn)}
.alert.bad{border-color:var(--bad)}.alert .t{font-weight:600}.alert .d{font-size:13px;color:var(--sub)}.alert .tx{flex:1;min-width:0;overflow-wrap:anywhere}.alert .d{white-space:pre-line}.alert.new{border-color:var(--ok);box-shadow:0 0 0 2px #1e8e3e33}.c-new{background:var(--ok);color:#fff;font-weight:700;margin-bottom:4px}.alert .acts{display:flex;flex-direction:column;gap:6px;flex:none}
.allok{display:flex;align-items:center;gap:10px;background:var(--okb);color:var(--ok);border-radius:14px;padding:14px;font-weight:600}
.rc{display:block;width:100%;text-align:start;border:0;background:var(--card)}
.rc .top{display:flex;align-items:center;gap:8px}.dot{width:10px;height:10px;border-radius:50%;background:var(--ok);flex:none}
.dot.w{background:var(--warn)}.dot.b{background:var(--bad)}.dot.g{background:#a0a8b5}
.rc h3{margin:0;font-size:16px;flex:1}.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;margin-top:12px}
.st{background:#f6f7fa;border-radius:12px;padding:8px 4px;text-align:center}.st b{display:block;font-size:19px}.st span{font-size:11.5px;color:var(--sub)}
.st.w b{color:var(--warn)}.st.b b{color:var(--bad)}
</style>

<style>
/* الأجهزة */
.seg{display:flex;background:#e4e8ef;border-radius:12px;padding:3px;gap:3px}
.seg button{flex:1;border:0;background:none;border-radius:10px;padding:8px 4px;font-weight:600;color:#4a5568;font-size:14px}
.seg button.on{background:#fff;color:var(--pri);box-shadow:0 1px 3px #0002}
.chips{display:flex;flex-wrap:wrap;gap:6px;padding:10px 2px 4px}
.chips button{flex:none;border:1px solid #d6dbe4;background:#fff;border-radius:20px;padding:6px 12px;font-size:13px;color:#4a5568}
.chips button.on{background:var(--pri);border-color:var(--pri);color:#fff}
.dev{display:flex;align-items:center;gap:8px;border-bottom:1px solid var(--line)}
.dev .main{display:flex;align-items:center;gap:12px;padding:11px 4px;flex:1;min-width:0;background:none;border:0;text-align:start;color:inherit}
.pz{width:40px;height:40px;border-radius:12px;border:1px solid #d6dbe4;background:#fff;font-size:15px;flex:none;color:#4a5568}
.pz.go{background:var(--ok);border-color:var(--ok);color:#fff}
.av.p{background:#e9ebef;color:#8a93a3}.opt{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px}
.dev:last-child{border-bottom:0}.logrow{display:flex;align-items:center;gap:12px;padding:11px 4px;border-bottom:1px solid var(--line)}
.av{width:38px;height:38px;border-radius:50%;display:grid;place-items:center;font-weight:700;flex:none;background:#e8eef6;color:var(--pri)}
.av.w{background:var(--warnb);color:var(--warn)}.av.g,.c-g{background:#efe7fb;color:#7b3fc4}.av.o{background:#e6eef0;color:#3d6b78}
textarea.in{min-height:120px;font-family:ui-monospace,monospace;font-size:12px;direction:ltr}
.mseg{display:flex;background:#e4e8ef;border-radius:10px;padding:3px;gap:3px;margin-top:10px}.mseg button{flex:1;border:0;background:none;border-radius:8px;padding:7px 4px;font-weight:600;color:#4a5568;font-size:13.5px}.mseg button.on{background:#fff;color:var(--pri);box-shadow:0 1px 3px #0002}.av.b{background:var(--badb);color:var(--bad)}
.dev .nl{display:flex;align-items:center;gap:2px 6px;flex-wrap:wrap}.dev .nm{font-weight:600;display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}.dev .nl .chip{flex:none;font-size:11px;padding:1px 7px}.dev .mac{white-space:nowrap;display:block;overflow:hidden;text-overflow:ellipsis;min-width:0;max-width:100%}.dev .mid{flex:1;min-width:0}
.on-dot{width:8px;height:8px;border-radius:50%;background:var(--ok);display:inline-block}
</style>

<style>
/* النافذة السفلية والتبويبات */
#ov{position:fixed;inset:0;background:#0006;z-index:20;display:none}
#sh{position:fixed;inset-inline:0;margin-inline:auto;max-width:640px;bottom:0;overflow-x:hidden;overflow-wrap:anywhere;z-index:21;background:#fff;border-radius:22px 22px 0 0;max-height:88vh;overflow:auto;padding:8px 16px 24px;transform:translateY(100%);transition:transform .25s}
#sh.open{transform:none}#sh .grab{width:40px;height:5px;border-radius:3px;background:#d6dbe4;margin:4px auto 10px}
#sh h2{font-size:18px;margin:0 0 4px;overflow-wrap:anywhere}
#sh{overflow-x:hidden}#sh .row>*{min-width:0}#sh input.in{min-width:0}
.dhd{display:flex;flex-wrap:wrap;align-items:center;gap:4px 6px}.dhd .mac{overflow-wrap:anywhere}
.fr{display:flex;gap:6px;margin-top:8px}.fr .in{flex:1 1 0;min-width:0;width:auto}.fr .btn{flex:none;padding:6px 10px}
.hint2{font-size:12.5px;color:var(--warn);margin-top:6px;line-height:1.5}
.mline{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:10px 12px;font-size:14px}
.acts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;margin-top:10px}
.acts .btn{font-size:13.5px;padding:6px 8px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.acts .full{grid-column:1/-1}
.plan{border:1px solid var(--line);border-radius:12px;padding:10px;margin-top:8px;display:block;overflow-wrap:anywhere}
.plan small{color:var(--sub)}
.srow{display:flex;align-items:center;gap:10px;padding:10px 2px;border-bottom:1px solid var(--line)}.srow>span{min-width:0;overflow-wrap:anywhere}
.mi{display:flex;align-items:center;gap:12px;width:100%;min-width:0;overflow-wrap:anywhere;border:0;background:none;padding:13px 4px;border-bottom:1px solid var(--line);font-size:15px;text-align:start;color:var(--ink)}.mi span{flex:1}.mi small{color:var(--ok)}
nav{position:fixed;bottom:0;inset-inline:0;z-index:10;background:#fff;border-top:1px solid var(--line);display:grid;grid-template-columns:1fr 1fr 74px 1fr 1fr;padding:6px 4px calc(6px + env(safe-area-inset-bottom))}
nav button{min-width:0;white-space:nowrap;overflow:hidden;border:0;background:none;color:#8a93a3;font-size:11.5px;display:flex;flex-direction:column;align-items:center;gap:2px;padding:4px 0}
nav button i{font-style:normal;font-size:20px;display:block;width:22px;height:22px}nav button i svg{width:22px;height:22px;display:block}nav button.on{color:var(--pri);font-weight:700}
nav .fab{width:58px;height:58px;border-radius:50%;background:var(--ok);color:#fff;font-size:28px;margin:-24px auto 0;box-shadow:0 6px 16px #1e8e3e55;justify-content:center}
#ptr{position:fixed;top:72px;left:50%;transform:translate(-50%,-40px);opacity:0;z-index:4;background:#fff;color:var(--pri);border-radius:20px;padding:6px 14px;font-size:13px;box-shadow:0 2px 8px #0002;transition:transform .15s,opacity .15s;pointer-events:none}
#dlg{position:fixed;inset:0;z-index:40;background:#0008;display:none;align-items:center;justify-content:center;padding:24px}
#dlg.open{display:flex}#dlg .box{background:#fff;border-radius:22px;width:100%;max-width:360px;padding:22px 18px 16px;text-align:center;box-shadow:0 18px 40px #0004;animation:pop .18s ease-out}
@keyframes pop{from{transform:scale(.92);opacity:0}}
#dlg .di{width:56px;height:56px;border-radius:50%;margin:0 auto 12px;display:grid;place-items:center;font-size:26px;font-weight:700;background:#e8eef6;color:var(--pri)}
#dlg .dng .di{background:var(--badb);color:var(--bad)}#dlg .inf .di{background:var(--okb);color:var(--ok)}
#dlg .dm{font-size:16px;line-height:1.65;white-space:pre-line;max-height:52vh;overflow:auto;overflow-wrap:anywhere}#dlg .dm.ml{text-align:start;font-size:14.5px}
#dlg .db{display:flex;gap:10px;margin-top:18px}#dlg .db .btn{flex:1;min-height:48px;font-size:15px}
.b-red{background:var(--bad);color:#fff}
#msg{position:fixed;bottom:92px;inset-inline:16px;background:#1d2433;color:#fff;padding:12px 14px;border-radius:12px;z-index:30;display:none;text-align:center;font-size:14px}
</style>

<style>
/* أيقونات، ملخص الشبكة، عرض الأشخاص */
svg.ic{width:22px;height:22px;fill:none;stroke:currentColor;stroke-linecap:round;stroke-linejoin:round}
nav button i{display:grid;place-items:center;width:54px;height:30px;border-radius:15px;transition:background .15s}
nav button.on i{background:var(--navon)}nav .fab svg.ic{width:28px;height:28px}
.dev .main{-webkit-touch-callout:none;-webkit-user-select:none;user-select:none;transition:transform .3s,background .3s}.dev .main.lpk{transform:scale(.97);background:var(--okb);transition:transform .5s,background .5s}
.hint{font-size:12px;color:var(--sub);margin:0 4px 6px}.lt{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:4px}
.qr{width:200px;max-width:70%;margin:12px auto 0;border-radius:12px;overflow:hidden;border:1px solid var(--line)}.qr svg{display:block;width:100%;height:auto}
.sf{display:flex;align-items:center;gap:10px;padding:6px 0}.sf .fi{font-size:24px}.sf b{word-break:break-word}
.sst{font-weight:700;font-size:15px;margin-top:10px}.sst.ok{color:var(--ok)}.sst.bad{color:var(--bad)}.sst .d{font-weight:400;font-size:12.5px;color:var(--sub);margin-top:3px}
.prog{height:8px;border-radius:4px;background:var(--line);overflow:hidden;margin-top:8px;display:none}.prog i{display:block;height:100%;width:0;background:var(--ok);transition:width .4s}
.sum{background:var(--pri);color:#fff;border-radius:var(--r);padding:14px;margin-top:4px}
.sum .sh{display:flex;justify-content:space-between;align-items:baseline;gap:8px;font-size:13px}.sum .sh b{font-size:15px}.sum .sh span{opacity:.85}
.sg{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;margin-top:10px}
.sg div{background:#ffffff1f;border-radius:12px;padding:8px 4px;text-align:center}.sg b{display:block;font-size:22px;line-height:1.3}.sg span{font-size:12px;opacity:.85}
.sg .x{background:#e5393566}
.dev .rs{display:block;font-size:12.5px;color:var(--sub)}
#sh{max-height:calc(88vh / var(--z,1))}
:root{--navon:#e3ecf6;--blb:#eef4fb;--gc:#7b3fc4}
/* الوضع الليلي */
:root.dark{--bg:#0f141b;--card:#1a212b;--ink:#e6e9ee;--sub:#9aa3b2;--line:#2a3340;--okb:#173523;--warnb:#3b2d10;--badb:#401b1b;--navon:#22324a;--blb:#1c2a3b;--gc:#c39bf5;color-scheme:dark}
.dark header,.dark .sum{background:#16263a}
.dark .rc,.dark .mi{color:var(--ink)}
.dark .chip:not(.c-ok):not(.c-warn):not(.c-bad):not(.c-g),.dark .mini:not(.ok):not(.bad),.dark .b-ghost{background:#26303c;color:#d3d9e2}
.dark input.in,.dark textarea.in{background:#141a22;border-color:#34404f;color:var(--ink)}
.dark .st{background:#222b36}
.dark .seg,.dark .mseg{background:#232c38}.dark .seg button,.dark .mseg button{color:#b8c0cc}.dark .seg button.on,.dark .mseg button.on{background:#33404f;color:#fff}
.dark .chips button{background:var(--card);border-color:#34404f;color:#c3cad5}.dark .chips button.on{background:#2f6aa3;border-color:#2f6aa3;color:#fff}
.dark .pz{background:var(--card);border-color:#34404f;color:#c3cad5}.dark .pz.go{background:var(--ok);border-color:var(--ok);color:#fff}
.dark .av{background:#22324a;color:#8fbcef}.dark .av.p{background:#2a313b;color:#8a93a3}.dark .av.g,.dark .c-g{background:#2e2245;color:#c39bf5}.dark .av.o{background:#1f3138;color:#8cc3d1}.dark .av.w{color:#f0b13c}.dark .av.b{color:#ff7b7b}
.dark .c-ok,.dark .allok,.dark .mi small{color:#6fdc8c}.dark .c-warn,.dark .st.w b{color:#f0b13c}.dark .c-bad,.dark .st.b b,.dark .b-bad,.dark .mini.bad{color:#ff7b7b}
.dark #sh,.dark nav,.dark #dlg .box{background:var(--card)}.dark nav{border-color:var(--line)}.dark #sh .grab{background:#3a4556}
.dark nav button.on,.dark #ptr,.dark #dlg .di{color:#8fbcef}.dark #ptr{background:#26303c}.dark #dlg .di{background:#22324a}
.dark #dlg .dng .di{background:var(--badb);color:#ff7b7b}.dark #dlg .inf .di{background:var(--okb);color:#6fdc8c}
.dev .ml{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.vd{font-size:11.5px;color:var(--sub);white-space:nowrap}
.nt{display:block;font-size:12px;color:var(--sub);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#msg .ub{background:none;border:0;color:#8fc1ff;font:inherit;font-weight:700;margin-inline-start:12px;padding:4px 6px}
.tool{display:flex;align-items:center;gap:12px;width:100%;padding:12px 4px;border:0;border-bottom:1px solid var(--line);background:none;font:inherit;color:inherit;text-align:start}
.tool:last-child{border-bottom:0}.tool .ti{width:36px;height:36px;border-radius:50%;display:grid;place-items:center;background:var(--blb);flex:none;font-size:17px}
.tool b{display:block;font-size:14.5px}.tool small{color:var(--sub);font-size:12.5px}.tool .ar{color:var(--sub);margin-inline-start:auto}
.gp{border-bottom:1px solid var(--line);padding:10px 2px}.gp:last-child{border-bottom:0}.gp .g2{font-size:12.5px;color:var(--sub);margin-top:2px}
.gp .opt{margin-top:8px}.nmr{border-bottom:1px solid var(--line);padding:10px 2px}.nmr:last-child{border-bottom:0}
.wk{display:flex;align-items:flex-end;gap:6px;height:120px;padding-top:4px}.wb{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;gap:4px;height:100%}
.wbar{width:70%;max-width:30px;border-radius:6px 6px 3px 3px}.wn{font-size:12px;font-weight:700;min-height:16px}.wd{font-size:11px;color:var(--sub)}
.wsum{font-size:14px;margin-bottom:8px}.wlg{font-size:12px;color:var(--sub);margin-top:8px}
</style>
<style>
:root{--pri:#1e7a4a;--pri2:#2e9a62}
.dark header{background:#143524}
nav{grid-template-columns:1fr 74px 1fr}
.gl{display:block;padding:10px 0;border-bottom:1px solid var(--line)}.gl:last-child{border-bottom:0}
.gl .t{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.gl .d{font-size:12.5px;color:var(--sub);margin-top:2px}.gl .b{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
</style>
<header><h1>مدير راوتر العمل<span class="sm" id="hs">…</span></h1>
 <button class="ib" id="rf" onclick="load()" aria-label="تحديث"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.34-5.66"/><path d="M20 4v5h-5"/></svg></button>
 <button class="ib" onclick="settings()" aria-label="الإعدادات"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/></svg></button></header>
<main id="view"><div class="empty">جارٍ التشغيل…</div></main>
<nav>
 <button id="t-guests" class="on" onclick="go('guests')"><i><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.8c1.9.7 3.1 2.4 3.5 5.2"/></svg></i>الزبائن</button>
 <button class="fab" onclick="shopQR()" aria-label="QR الضيوف" style="font-size:15px;font-weight:700">QR</button>
 <button id="t-set" onclick="settings()"><i><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/></svg></i>الإعدادات</button>
</nav>
<div id="ov" onclick="closeSh()"></div><div id="sh"></div><div id="msg"></div><div id="dlg"></div>
<script>
let TAB='guests',SHP=null,SHPT=0,SHOPON=false,BUSY=false,DLG=null;
const $=id=>document.getElementById(id);
const TK='__TOKEN__';
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function J(v){return esc(JSON.stringify(v))}
function toast(t){const m=$('msg');m.textContent=t;m.style.display='block';clearTimeout(toast.t);toast.t=setTimeout(()=>m.style.display='none',3200)}
async function api(body){const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-T':TK},body:JSON.stringify(body)});return r.json()}
function dlg(msg,o){o=o||{};return new Promise(res=>{const d=$('dlg'),t=String(msg??''),ic=o.danger?'!':(o.info?'✓':'؟');
 d.innerHTML=`<div class="box ${o.danger?'dng':(o.info?'inf':'')}" role="alertdialog" aria-modal="true"><div class="di">${ic}</div><div class="dm ${t.includes('\n')?'ml':''}">${esc(t)}</div>
  <div class="db">${o.info?'':`<button class="btn b-ghost" data-v="0">${esc(o.no||'إلغاء')}</button>`}<button class="btn ${o.danger&&!o.info?'b-red':'b-ok'}" data-v="1">${esc(o.ok||(o.info?'حسناً':'متابعة'))}</button></div></div>`;
 d.classList.add('open');DLG=v=>{d.classList.remove('open');d.innerHTML='';DLG=null;res(v)};
 d.onclick=e=>{const b=e.target.closest('button');if(b)DLG(b.dataset.v==="1");else if(e.target===d&&!(o.info&&o.danger))DLG(false)};
 d.querySelector('[data-v="1"]').focus()})}
function hm(u){const d=new Date(u*1000);return String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0')}
const VK={p:'📱',c:'💻',r:'🖨',n:'📡'};
function vTxt(v){const n=v.name;return v.kind==='p'?(n==='أبل'?'جهاز أبل (آيفون أو ماك)':'هاتف '+n):(v.kind==='c'?'حاسبة أو لابتوب ('+n+')':(v.kind==='r'?'طابعة '+n:(v.kind==='n'?'جهاز شبكة '+n:n)))}
function openSh(h){$('sh').innerHTML='<div class="grab"></div>'+h;$('ov').style.display='block';requestAnimationFrame(()=>$('sh').classList.add('open'))}
function closeSh(){$('sh').classList.remove('open');$('ov').style.display='none'}
const PREF={};
function pref(k,d){if(k in PREF)return PREF[k];try{return localStorage.getItem('rm_'+k)||d}catch(e){return d}}
function sysNight(){try{if(window.Android&&Android.isNight)return !!Android.isNight()}catch(e){}return matchMedia('(prefers-color-scheme: dark)').matches}
function applyLook(){const t=pref('theme','auto'),z={n:1,l:1.1,xl:1.22}[pref('size','l')]||1,d=document.documentElement;
 d.classList.toggle('dark',t==='dark'||(t==='auto'&&sysNight()));d.style.zoom=z;d.style.setProperty('--z',z)}
const segP=(k,d,o)=>`<div class="mseg">${o.map(([v,t])=>`<button class="${pref(k,d)===v?'on':''}" onclick="setPref('${k}','${v}')">${t}</button>`).join('')}</div>`;
function wifiQrSvg(m){const n=m.length;let p='';m.forEach((row,y)=>{for(let x=0;x<n;x++)if(row[x]==='1')p+='M'+x+' '+y+'h1v1h-1z'});
 return `<svg viewBox="-2 -2 ${n+4} ${n+4}" xmlns="http://www.w3.org/2000/svg" style="width:100%;max-width:260px;display:block;margin:8px auto;background:#fff" shape-rendering="crispEdges"><path d="${p}" fill="#000"/></svg>`}
function setPref(k,v){PREF[k]=v;try{localStorage.setItem('rm_'+k,v)}catch(e){}applyLook();settings()}
async function act(body,ask,o){o=o||{};if(BUSY){toast('انتظر، أمر سابق قيد التنفيذ…');return}
 if(ask&&!await dlg(ask,{ok:o.ok||'متابعة',danger:!!o.danger}))return;toast('جارٍ التنفيذ…');BUSY=true;
 try{const j=await api(body);BUSY=false;
  if(j.warn){if(await dlg(j.warn+'\n\nهل تريد المتابعة رغم ذلك؟',{ok:'متابعة رغم ذلك',danger:true}))return act(Object.assign({},body,{force:true}),null,o);toast('أُلغيت العملية');return}
  if(j.ok)toast(j.message);else{if(j.need_password){pwSheet();return}await dlg(j.error||'تعذّر التنفيذ',{info:true,danger:true})}
  if(o.after)o.after()}catch(e){BUSY=false;toast('فشل: '+e)}}
function go(t){TAB=t;render();scrollTo(0,0)}
function render(){$('view').innerHTML=!SHOPON?vWelcome():vShop()}
function vWelcome(){if(!SETUPASK&&!wifiNow().ssid){SETUPASK=true;askLoc()}return `<div class="card" style="margin-top:14px"><h3 style="margin:0 0 6px">أهلاً 👋</h3><div style="font-size:14px;color:var(--sub)">هذا التطبيق يدير <b>شبكة الضيوف</b> في راوتر المحل: الزبون يصوّر الـQR وياخذ نت فوراً، ويجيك إشعار تعطيه وقت أو ترفضه. ولا يطلع أحد إلا بضغطة منك.</div><div class="row"><button class="btn b-ok grow" onclick="shopSetup()">إعداد راوتر المحل</button></div></div>`}
async function load(){$('rf').classList.add('spin');$('hs').textContent='جارٍ التحديث…';
 for(let i=0;i<4;i++){try{const j=await api({action:'shop_info'});if(j.ok){const m=JSON.parse(j.message);SHOPON=m.configured;LAN=m.lan||'';break}}catch(e){await new Promise(z=>setTimeout(z,1500))}}
 if(SHOPON)await shopLoad();$('rf').classList.remove('spin');render()}
function wifiNow(){try{if(window.Android&&Android.wifiInfo)return JSON.parse(Android.wifiInfo())}catch(e){}return {ssid:'',gw:''}}
async function shopLoad(retry){try{const j=await api(retry===true?{action:'shop_state',retry:true}:{action:'shop_state'});SHP=j.ok?JSON.parse(j.message):{ok:false,err:j.error,need:j.need_password}}catch(e){SHP={ok:false,err:String(e)}}
 const d=new Date();$('hs').textContent=(SHP&&SHP.ok?'آخر تحديث ':'')+(SHP&&SHP.ok?String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0'):(SHP&&SHP.away?'خارج واي فاي المحل':''));
 if(!shOpen())render();clearTimeout(SHPT);SHPT=setTimeout(shopLoad,15000)}
function left(u){const s=Math.round(u-Date.now()/1000);if(s<=0)return null;const m=Math.ceil(s/60);return m>=60?Math.floor(m/60)+' س '+(m%60?m%60+' د':''):m+' دقيقة'}
function stateMsg(P){let h=`<div class="sec">🏪 ${esc(P.name||'راوتر المحل')}</div>`;
 if(P.loading||!SHP)return h+'<div class="empty">جارٍ قراءة راوتر المحل…</div>';
 if(P.away)return h+`<div class="card" style="font-size:14px">هاتفك ليس على واي فاي المحل «${esc(P.ssid)}» الآن${P.cur_ssid?' (متصل بـ«'+esc(P.cur_ssid)+'»)':''}.<br>اتصل بواي فاي المحل، والشاشة تتحدث وحدها.${P.cur_ssid?'':'<br><small style="color:var(--warn)">إذا كنت متصلاً بها، اسمح للتطبيق بإذن «الموقع»، لأن أندرويد لا يعطي اسم الشبكة بدونه.</small> <button class="mini ok" onclick="askLoc()">السماح</button>'}</div>`;
 if(!P.ok)return h+`<div class="card" style="color:var(--bad);white-space:pre-line;font-size:14px">${esc(P.err||'تعذّرت القراءة')}</div><div class="row">${P.need?'<button class="btn b-ok grow" onclick="pwSheet()">🔑 اكتب باسورد الراوتر</button>':''}<button class="btn b-ghost grow" onclick="SHP={loading:true};render();shopLoad(true)">🔄 أعد المحاولة</button></div>`;
 return null}
function vShop(){const P=SHP||{};const m=stateMsg(P);if(m)return m;let h=`<div class="sec">🏪 ${esc(P.name||'راوتر المحل')}</div>`;
 if(!P.guest_on)h+=`<div class="plan" style="background:var(--warnb)">⚠️ شبكة الضيوف مطفأة. شغّلها من صفحة الراوتر حتى يتصل الزبائن بها.</div>`;
 h+=`<div class="acts"><button class="btn b-ok" onclick="shopQR()">📱 QR الضيوف</button><button class="btn b-ghost" onclick="shopPC()">🖥 الحاسبة${P.pc?' ✔':''}</button><button class="btn b-ghost" onclick="shopPwd()">🔑 تبديل الباسورد</button><button class="btn b-bad" onclick="shopEndAll()">⛔ إطلاع الكل</button></div>`;
 const G=P.guests||[];h+=`<div class="sec">الزبائن المتصلون (${G.length})</div>`;
 if(!G.length)h+='<div class="allok">لا يوجد زبون متصل بشبكة الضيوف</div>';
 else h+='<div class="card" style="padding:4px 12px">'+G.map(g=>{const l=g.until?left(g.until):null,st=(P.mode==='white'&&!g.allowed)?'<span class="chip c-warn">ما عنده نت، ينتظرك</span>':!g.until?'<span class="chip c-new">بلا وقت بعد</span>':(l?'<span class="chip c-ok">باقي '+l+'</span>':'<span class="chip c-bad">خلص وقته</span>');
  const dv=g.vendor?(VK[g.vendor.kind]||'')+' '+vTxt(g.vendor):(g.host||'جهاز');
  const B=g.until?`<button class="mini" onclick="shopT('${g.mac}',30,1)">+نص ساعة</button><button class="mini" onclick="shopT('${g.mac}',60,1)">+ساعة</button>`:[30,60,120].map(m=>`<button class="mini ok" onclick="shopT('${g.mac}',${m})">${({30:'نص ساعة',60:'ساعة',120:'ساعتين'})[m]}</button>`).join('');
  return `<div class="gl"><div class="t"><b onclick="shopName('${g.mac}',${J(g.label)})" style="cursor:pointer">${esc(g.label)} ✏️</b>${g.back?'<span class="chip">رجع</span>':''}${st}</div>
   <div class="d">${esc(dv)} · دخل ${hm(g.since)}</div><div class="b">${B}<button class="mini bad" onclick="shopRm('${g.mac}',${J(g.label)})">إطلاع</button></div></div>`}).join('')+'</div>';
 if(P.mode==='white'&&P.wl_added)h+=`<div class="row"><button class="btn b-ghost grow" onclick="act({action:'shop_wl_clean'},'أشيل من القائمة البيضاء الزبائن اللي ضفتهم وهم مو متصلين الآن؟\nأجهزتك المسجّلة ما تنلمس.',{ok:'تنظيف',after:shopLoad})">🧹 تنظيف الزبائن القدامى (${P.wl_added})</button></div>`;
 const BL=P.blocked||[];if(BL.length)h+=`<div class="sec">المحجوبون (${BL.length})</div><div class="card" style="padding:4px 12px">`+BL.map(b=>`<div class="srow"><span style="flex:1">${esc(b.label)} <small class="mac">${esc(b.mac)}</small></span><button class="mini" onclick="shopUnb('${b.mac}',${J(b.label)})">رفع الحجب</button></div>`).join('')+'</div>';
 h+=`<div style="color:var(--sub);font-size:12px;margin:10px 4px">الشاشة تتحدث كل 15 ثانية. ${P.mode==='white'?'الراوتر على القائمة البيضاء: الزبون ياخذ نت لما تعطيه وقت. ':''}شبكة المحل الرئيسية لا تُلمس.</div>`;return h}
function shopT(mac,m,ext){act({action:'shop_time',mac,minutes:m,extend:!!ext},null,{after:shopLoad})}
function shopRm(mac,l){act({action:'shop_remove',mac},'إطلاع «'+l+'» وحجبه نهائياً؟\nينقطع عنه النت، ولا يتصل مرة ثانية إلا إذا رفعت حجبه.',{ok:'إطلاع',danger:true,after:shopLoad})}
function shopUnb(mac,l){act({action:'shop_unblock',mac},'رفع الحجب عن «'+l+'»؟ يقدر يتصل من جديد ويطلع لك إشعار.',{ok:'رفع الحجب',after:shopLoad})}
function shopEndAll(){const n=(SHP&&SHP.guests||[]).length;if(!n){toast('لا يوجد زبائن متصلون');return}act({action:'shop_end_all'},'إطلاع كل الزبائن ('+n+') وحجبهم نهائياً؟',{ok:'إطلاع الكل',danger:true,after:shopLoad})}
function shopName(mac,l){const n=prompt('اسم الزبون',l);if(n&&n.trim()&&n.trim()!==l)act({action:'shop_label',mac,label:n.trim()},null,{after:shopLoad})}
async function shopQR(){if(!SHOPON){shopSetup();return}openSh('<h2>📱 QR شبكة الضيوف</h2><div class="empty">جارٍ القراءة…</div>');try{const j=await api({action:'shop_guest'});if(!j.ok){openSh('<h2>QR الضيوف</h2><div class="empty">'+esc(j.error)+'</div>');return}const q=JSON.parse(j.message);
 openSh(`<h2>📱 QR شبكة الضيوف</h2><div class="plan" style="text-align:center"><b style="font-size:17px">${esc(q.ssid)}</b> <small>(${esc(q.bands.join(' و '))})</small>${wifiQrSvg(q.qr)}<small>يصوّره الزبون بالكاميرا ويتصل بدون كتابة باسورد</small></div>`)}catch(e){toast('فشل: '+e)}}
async function shopPwd(){const n=(SHP&&SHP.guests||[]).length;
 openSh(`<h2>🔑 تبديل باسورد الضيوف</h2><div class="plan" style="background:var(--warnb)">كل الزبائن المتصلين الآن (${n}) سينقطعون، ولا يرجعون إلا بالـQR الجديد.</div><div class="fr"><input class="in" id="sgp" dir="ltr" placeholder="الباسورد الجديد (8 أحرف على الأقل)"><button class="btn b-ghost" onclick="$('sgp').value=genPwd()">🎲</button></div>
 <div class="row"><button class="btn b-bad grow" onclick="shopPwdGo()">تبديل الباسورد</button></div>`)}
function genPwd(){const a='abcdefghjkmnpqrstuvwxyz23456789';let s='';const r=new Uint32Array(10);crypto.getRandomValues(r);r.forEach(x=>s+=a[x%a.length]);return s}
function shopPwdGo(){const p=($('sgp').value||'').trim();if(p.length<8){toast('8 أحرف على الأقل');return}const n=(SHP&&SHP.guests||[]).length;
 act({action:'shop_guest_password',password:p,confirmed:true},'تبديل باسورد شبكة الضيوف إلى «'+p+'»؟\n'+(n?'سينقطع '+n+' زبون متصل الآن.':'لا يوجد زبون متصل الآن.'),{ok:'تبديل',danger:true,after:()=>{closeSh();shopLoad()}})}
function shopPC(){openSh(`<h2>🖥 برنامج الحاسبة</h2><div style="color:var(--sub);font-size:13px">شغّل «شاشة QR المحل» على الحاسبة، واكتب هنا رمز الربط الظاهر عليها (مثل 50-48213). بعدها كل ما تبدّل باسورد الضيوف يوصل الـQR الجديد للحاسبة وحده.</div>
 <div class="fr"><input class="in" id="spc" dir="ltr" inputmode="numeric" placeholder="رمز الربط"><button class="btn b-ok" onclick="act({action:'shop_pc_pair',code:$('spc').value},null,{after:shopLoad})">ربط</button></div>
 ${SHP&&SHP.pc?`<div class="row"><button class="btn b-ghost grow" onclick="act({action:'shop_pc_push'})">📤 أرسل الـQR للحاسبة الآن</button></div>`:''}`)}
function askLoc(){try{if(window.Android&&Android.askLocation)Android.askLocation();else toast('(معاينة) يُطلب إذن الموقع')}catch(e){}setTimeout(()=>{SHOPON?shopLoad():render()},2500)}
let SETUPASK=false;
function shopSetup(){const w=wifiNow();
 if(!w.ssid&&!SETUPASK){SETUPASK=true;askLoc();setTimeout(()=>{if(shOpen())shopSetup()},2500)}
 const gw=w.gw||'';
 openSh(`<h2>🏪 إعداد راوتر المحل</h2><div style="color:var(--sub);font-size:13px">اتصل بواي فاي المحل الرئيسي، والتطبيق ياخذ اسم الشبكة وعنوان الراوتر ونوعه وحده. التطبيق يدير <b>شبكة الضيوف</b> فقط، ولا يلمس أجهزة شبكتك الرئيسية.</div>
 <div class="plan">${w.ssid?'📶 الواي فاي: <b>'+esc(w.ssid)+'</b>':'<span style="color:var(--warn)">لم أعرف اسم الواي فاي.</span> <button class="mini ok" onclick="askLoc();setTimeout(shopSetup,2500)">اسمح بإذن الموقع</button>'}
  <br>🌐 الراوتر: <b class="mac">${esc(gw||'غير معروف')}</b> <button class="mini" onclick="$('ssl').parentNode.style.display='flex'">تغيير</button></div>
 <div class="fr" style="display:${gw?'none':'flex'}"><input class="in" id="ssl" dir="ltr" value="${esc(gw)}" placeholder="عنوان الراوتر (مثل 192.168.0.1)"></div>
 <div style="font-size:13px;margin-top:10px">الشي الوحيد المطلوب، ومرة وحدة بس: تدخل لصفحة الراوتر بباسوردها، والتطبيق ياخذه منها وحده (ينحفظ على هاتفك فقط).</div>
 <div class="row"><button class="btn b-ok grow" onclick="routerLogin('setup')">🌐 ادخل من صفحة الراوتر</button></div>
 <details style="margin-top:8px"><summary style="color:var(--sub);font-size:13px">أو اكتب الباسورد هنا</summary>
 <div class="fr"><input class="in" id="ssp" type="password" placeholder="باسورد صفحة الراوتر"></div>
 <div class="row"><button class="btn b-ghost grow" onclick="shopSetupGo()">حفظ وتشغيل</button></div></details>`)}
let RLM='',LAN='';
function routerLogin(mode){RLM=mode;const gw=(mode==='setup'&&$('ssl')&&$('ssl').value)||LAN||wifiNow().gw||'';
 if(window.Android&&Android.routerLogin)Android.routerLogin(gw);else toast('(معاينة) تنفتح صفحة الراوتر')}
function onRouterLogin(p){if(!p){toast('ما صار دخول، ما تغيّر شي');return}
 if(RLM==='setup'&&$('ssp')){$('ssp').value=p;shopSetupGo();return}
 closeSh();act({action:'shop_password',password:p},null,{after:()=>{SHP={loading:true};render();shopLoad(true)}})}
async function shopSetupGo(){const b={action:'shop_setup',name:'راوتر المحل',lan:$('ssl').value,password:$('ssp').value};
 if(BUSY)return;BUSY=true;toast('جارٍ الإعداد…');try{let j=await api(b);if(j.warn&&await dlg(j.warn+'\n\nأحوّله للقائمة السوداء؟',{ok:'تحويل',danger:true}))j=await api(Object.assign(b,{force:true}));BUSY=false;
  if(j.warn)return;await dlg(j.ok?j.message:(j.error||'تعذّر'),{info:true,danger:!j.ok});if(j.ok){SHOPON=true;closeSh();try{window.Android&&Android.startShop&&Android.startShop()}catch(e){}SHP={loading:true};go('guests');shopLoad()}}catch(e){BUSY=false;toast('فشل: '+e)}}
function pwSheet(){openSh(`<h2>🔑 باسورد صفحة الراوتر</h2><div style="color:var(--sub);font-size:13px">تدخل لصفحة الراوتر نفسها، ولما ينجح الدخول التطبيق ياخذ الباسورد وحده ويجرّب مرة وحدة بس. ينحفظ على هاتفك فقط.</div>
 <div class="row"><button class="btn b-ok grow" onclick="routerLogin('pw')">🌐 ادخل من صفحة الراوتر</button></div>
 <details style="margin-top:8px"><summary style="color:var(--sub);font-size:13px">أو اكتب الباسورد هنا</summary><div class="fr"><input class="in" id="rpw" type="password" placeholder="الباسورد"></div>
 <div class="row"><button class="btn b-ghost grow" onclick="act({action:'shop_password',password:$('rpw').value},null,{after:()=>{closeSh();SHP={loading:true};render();shopLoad(true)}})">حفظ</button></div></details>`)}
function settings(){openSh(`<h2>الإعدادات</h2>`+(SHOPON?`<button class="mi" onclick="pwSheet()">🔑 <span>باسورد صفحة الراوتر</span></button><button class="mi" onclick="shopPC()">🖥 <span>ربط برنامج الحاسبة</span><small>${SHP&&SHP.pc?'مربوط':''}</small></button><button class="mi" onclick="forget()">🗑 <span>إزالة راوتر المحل من التطبيق</span></button>`:`<button class="mi" onclick="shopSetup()">🏪 <span>إعداد راوتر المحل</span></button>`)
 +`<div class="sec">المظهر</div>`+segP('theme','auto',[['auto','تلقائي'],['light','فاتح'],['dark','داكن']])
 +`<div class="sec">حجم الخط والأزرار</div>`+segP('size','l',[['n','عادي'],['l','كبير'],['xl','أكبر']])
 +`<div style="text-align:center;color:var(--sub);font-size:12px;margin-top:12px">مدير راوتر العمل · الإصدار __VERSION__</div>`)}
function forget(){act({action:'shop_forget'},'إزالة راوتر المحل من التطبيق؟\nالراوتر نفسه ما يتغير، بس تحتاج تعدّه من جديد.',{ok:'إزالة',danger:true,after:()=>{closeSh();SHOPON=false;SHP=null;render()}})}
function shOpen(){return $('sh').classList.contains('open')}
function onBack(){if(DLG){DLG(false);return true}if(shOpen()){closeSh();return true}return false}
function onAppResume(){applyLook();if(SHOPON)shopLoad()}
setInterval(()=>{if(!shOpen()&&SHOPON&&TAB==='guests')render()},30000);
(function(){let y0=null,pulling=false;const ind=document.createElement('div');ind.id='ptr';document.body.appendChild(ind);
 addEventListener('touchstart',e=>{y0=(scrollY<=0&&!shOpen())?e.touches[0].clientY:null},{passive:true});
 addEventListener('touchmove',e=>{if(y0==null)return;const d=e.touches[0].clientY-y0;pulling=d>70;ind.style.transform='translate(-50%,'+Math.max(-40,Math.min(d/2-40,30))+'px)';ind.textContent=pulling?'⟳ اترك للتحديث':'⟳ اسحب للتحديث';ind.style.opacity=Math.max(0,Math.min(d/70,1))},{passive:true});
 addEventListener('touchend',()=>{if(y0!=null&&pulling)load();y0=null;pulling=false;ind.style.transform='translate(-50%,-40px)';ind.style.opacity=0})})();
applyLook();load();
</script></body></html>'''
