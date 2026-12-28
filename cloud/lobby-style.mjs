// Same menu geometry and bitmap roles as platform_app/lobby.css.
// No original game data is served. Optional art variables are set in this browser.
export const style=`
#thread{width:min(32rem,94vw);background:var(--panel);color:var(--ink);border:2px solid var(--brass);padding:18px}
#thread::backdrop{background:#020718cc}
#messages{height:min(38vh,24rem);overflow:auto;background:#060e20;padding:12px;margin:12px 0;overflow-wrap:anywhere}
#messages small{text-transform:none;letter-spacing:normal}
#messages span{display:block;white-space:pre-wrap;font:16px system-ui}
#compose{display:flex;gap:10px;align-items:center}
#compose label{flex:1;min-width:0}
:root{color-scheme:dark;--gold:#ffdc80;--ink:#fff2ce;--muted:#d0d9ec;--panel:#102852;--brass:#b08a52;--side:42vw}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;min-height:100vh;padding:clamp(18px,5vh,58px) 16px;color:var(--ink);background:radial-gradient(ellipse at 50% 25%,#152846,#050911 78%) fixed;font:16px/1.36 Georgia,serif;text-shadow:1px 1px 1px #000}
header,main{max-width:830px;margin:auto}
body:has(#dashboard[hidden]) :is(header,main){max-width:490px}
header,.top,.gameTitle,nav,.actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:space-between}
header{position:relative;z-index:2;background:#080b10ed;border:1px solid #a27b41;box-shadow:0 0 0 2px #100b06,inset 0 0 0 2px #38261a;padding:12px 18px;margin-bottom:12px}
.brand,h1,h2,h3{color:var(--gold);text-shadow:1px 2px #07080a;margin:0;font:bold small-caps 25px/1.12 Georgia,serif}
h1{font-size:34px}h2{font-size:24px;font-variant:normal}h3{font-size:21px;margin:6px 0 10px}
main{position:relative;background:var(--panel) var(--art-blue,linear-gradient(125deg,#1d427c,#0e295e 60%,#163b76));border:5px ridge #c69b51;outline:1px solid #30220d;padding:24px;box-shadow:0 0 0 2px #100c06,inset 0 0 0 3px #07122d,inset 0 0 0 4px #ad874e,inset 0 0 44px #0206159c,0 13px 42px #0009}
.framed main{border:14px solid;border-image:var(--art-frame) 14 / 14px stretch;padding:16px;box-shadow:0 0 0 2px #1e150b,0 4px 40px #000}
.illustrated body{background:#050c10}
.illustrated body:before{content:"";position:fixed;inset:0;z-index:-1;background:linear-gradient(0deg,#030709 0%,transparent 24%),linear-gradient(90deg,transparent 34%,#080d11 61%),var(--art-menu) left top / 75vw auto no-repeat}
.illustrated header{position:fixed;left:2.5vw;bottom:5vh;width:calc(var(--side) - 5vw);margin:0}
.illustrated main{max-width:none;margin:0 0 0 var(--side)}
.illustrated body:has(#dashboard[hidden]) main{margin:6vh auto 0 max(48vw,calc(70vw - 245px))}
#appearance{font:14px/1.4 system-ui;color:var(--muted)}
#appearance summary{cursor:pointer;font:bold 15px Georgia;color:var(--gold)}
#appearance[open]{flex:1 1 100%}
#appearance p{margin:8px 0}
#appearance button{margin:3px 6px 3px 0;font-size:14px}
#artStatus:not(:empty){padding-top:6px}
small{display:block;font:700 11px/1.45 system-ui;letter-spacing:1.4px;text-transform:uppercase;color:#ffdb88}
p,.help,#downloadState,#notice{color:var(--muted);font:14px/1.44 system-ui;margin:8px 0 14px}
.sign{padding:9px 12px 2px}
.sign h1{margin:3px 0 9px}
.sign p{margin:10px 0 20px}
label{display:block;font-weight:bold}
input,select,button,.play{border-radius:0;border:1px solid var(--brass);font:bold 16px Georgia;color:var(--ink);max-width:100%;min-height:40px;padding:8px 14px}
input,select{display:block;width:100%;background:#060e20;box-shadow:inset 2px 2px 5px #000;margin:6px 0 15px;font:16px system-ui}
button,.play{display:inline-flex;justify-content:center;align-items:center;cursor:pointer;color:var(--ink);text-shadow:1px 1px #090805;text-decoration:none;background:#372113 var(--art-leather,linear-gradient(#59391e,#301b0e));box-shadow:0 0 0 1px #0a0805,inset 1px 1px #ffffff42,inset -2px -2px #0009}
.primary,.play,#save{background:#c19754 var(--art-gold,linear-gradient(#ffe399,#daa74f 56%,#c09048)) center/100% 100%;color:#241205;text-shadow:0 1px #fff6}
button:hover,.play:hover{filter:brightness(1.2);border-color:#ffda78}
button:active,.play:active{box-shadow:inset 2px 2px #110c09;transform:translateY(1px)}
:focus-visible{outline:3px solid #ffe899;outline-offset:3px}
button:disabled{cursor:wait;opacity:.6}
.sign button{width:100%;min-height:44px;margin:5px 0}
#notice:empty{display:none}
#notice{position:sticky;top:6px;z-index:1;color:#ffdcaa;background:#451d12;border:1px solid #c19454;padding:10px 13px;overflow-wrap:anywhere}
.top{margin-bottom:14px}.gameTitle small{letter-spacing:.9px}
.actions{justify-content:start;background:#060f22ab;border:1px solid #776343;margin-bottom:14px;padding:8px 10px}
.actions button{font-size:14px;min-height:33px;padding:6px 10px}#exit{margin-left:auto}
article,#join,#installer{border:1px solid #977946;background:#0b1d3c var(--art-navy,linear-gradient(130deg,#102657,#081937));padding:16px;margin-bottom:14px;box-shadow:inset 0 0 0 2px #070e20,0 2px 4px #0007;overflow-wrap:anywhere}
article.active{border:2px solid #fed470;padding:15px;box-shadow:inset 0 0 0 2px #1b1208,inset 0 0 22px #d9932422,0 2px 6px #02060b}
article button,article .play{margin:4px 10px 2px 0}
#installer{margin:16px 0 0}#installer p{font-size:13px}#installer .help{margin:10px 0 0}
.grid,#slots,.seats{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,150px),1fr));gap:10px}
.seats{gap:5px;margin:12px 0;grid-template-columns:repeat(auto-fit,minmax(100px,1fr))}
.seat,#slots label{position:relative;background:#030a18a6;border:1px solid #4e5261;padding:6px 6px 6px 34px}
.seat small{text-transform:none;font-size:12px;letter-spacing:0;font-weight:500}
.seat:before{content:"";position:absolute;left:10px;top:10px;width:14px;height:24px;background:linear-gradient(90deg,#0004,transparent 40%,#fff3 65%,#0003),var(--color);clip-path:polygon(0 0,100% 0,100% 100%,50% 77%,0 100%);border-top:2px solid #ffc567}
[data-seat="0"]{--color:#d82922}[data-seat="1"]{--color:#265aff}[data-seat="2"]{--color:#c3996a}[data-seat="3"]{--color:#279749}
[data-seat="4"]{--color:#fd8524}[data-seat="5"]{--color:#b64bda}[data-seat="6"]{--color:#16b9b3}[data-seat="7"]{--color:#f09fc0}
#slots label{padding:9px;cursor:pointer}#summary{margin:15px 0}
input[type=checkbox]{width:18px;height:18px;min-height:0;vertical-align:middle;margin:0 8px 0 0;display:inline;accent-color:#e6ba5d}
progress{width:100%;accent-color:var(--gold)}li{margin:6px 0}
@media(max-width:1000px){
 .illustrated body:before{background:linear-gradient(0deg,#030709 5%,transparent 70%),var(--art-menu) left top/100% auto no-repeat}
 .illustrated header{position:relative;left:auto;bottom:auto;width:auto;margin:clamp(150px,48vw,450px) auto 10px}
 .illustrated main,.illustrated body:has(#dashboard[hidden]) main{margin:0 auto;max-width:830px}
 .illustrated body:has(#dashboard[hidden]) main{max-width:490px}
}
@media(max-width:600px){
 body{padding:18px 10px}header{padding:12px}.brand{font-size:22px}
 .framed main,main{padding:13px}.framed main{border-width:9px;border-image-width:9px}
 .sign{padding:4px}.actions,nav{gap:7px}h1{font-size:29px}
 article,#installer,#join,article.active{padding:12px}
 .actions{padding:8px}.actions button{padding:7px;font-size:13px}
}
`
