#!/usr/bin/env python3
"""Build a touch-first PWA edition without modifying the desktop game."""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw
import json
import re
import shutil
import sys


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    site = Path(sys.argv[1] if len(sys.argv) > 1 else "site").resolve()
    desktop = site / "index.html"
    if not desktop.is_file():
        raise SystemExit("The public desktop index.html is missing")

    source = desktop.read_text(encoding="utf-8")
    assert source.count("</head>") == 1 and source.count("</body>") == 1
    assert 'id="mobileControls"' in source, "The original touch controls are missing"
    assert "function setState(next)" in source, "Could not find the game's state controller"

    mobile = site / "mobile"
    if mobile.exists():
        shutil.rmtree(mobile)
    mobile.mkdir(parents=True)

    html = source

    # Keep relative assets inside /mobile/ so the PWA can be cached independently.
    html = replace_once(html, '<meta charset="utf-8" />',
                        '<meta charset="utf-8" /><base href="./" />',
                        "Mobile base URL")
    html = replace_once(html,
                        '<meta name="viewport" content="width=device-width, initial-scale=1.0" />',
                        '<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />',
                        "Mobile viewport")
    html = replace_once(html, "<body>", '<body class="limiar-mobile-edition">',
                        "Mobile body class")

    # Replace the four-button pad with a draggable virtual analog stick.
    html = replace_once(
        html,
        '<div class="dpad"><button data-move="up" aria-label="Para cima">↑</button><button data-move="left" aria-label="Esquerda">←</button><button data-move="down" aria-label="Para baixo">↓</button><button data-move="right" aria-label="Direita">→</button></div>',
        '<div id="mobileStick" class="mobile-stick" role="application" aria-label="Direcional analógico virtual"><div class="mobile-stick-base"><div id="mobileStickKnob" class="mobile-stick-knob"></div></div></div>',
        "Virtual analog stick",
    )

    html = replace_once(
        html,
        '<button class="act" id="touchAction">E · Examinar</button>',
        '<div class="mobile-actions">'
        '<button class="act" id="touchAction" aria-label="Interagir ou continuar">E · EXAMINAR</button>'
        '<button class="run" id="touchRun" aria-label="Segurar para correr">CORRER</button>'
        '</div>',
        "Touch action/run controls",
    )

    utility_markup = (
        '<div id="mobileUtilityControls" class="mobile-utility hidden" aria-label="Controles de apoio">'
        '<button id="mobilePause" aria-label="Pausar">Ⅱ</button>'
        '<button id="mobileInventory" aria-label="Abrir inventário">▣</button>'
        '<button id="mobileMap" aria-label="Abrir mapa">⌖</button>'
        '<button id="mobileFullscreen" aria-label="Tela cheia">⛶</button>'
        '</div>'
        '<button id="mobileInstall" class="mobile-install hidden" aria-label="Instalar jogo no aparelho">＋ INSTALAR</button>'
    )
    overlay_anchor = re.compile(r'</div>\s*<div id="overlay" class="overlay">')
    replacement = '</div> ' + utility_markup + ' <div id="overlay" class="overlay">'
    html, overlay_count = overlay_anchor.subn(lambda _: replacement, html, count=1)
    if overlay_count != 1:
        raise SystemExit(f"Mobile utility controls: expected one overlay anchor, found {overlay_count}")

    # Show the contextual action while waking and during dialogue, not just gameplay.
    toggle_matches = list(re.finditer(r"\$\('mobileControls'\)\.classList\.toggle\('hidden',[^;]+;", html))
    if len(toggle_matches) != 1:
        raise SystemExit(f"Touch visibility state: expected one match, found {len(toggle_matches)}")
    match = toggle_matches[0]
    html = html[:match.start()] + "syncMobileControls(next);" + html[match.end():]

    capture = "b.setPointerCapture?.(e.pointerId);"
    if html.count(capture) != 1:
        raise SystemExit(f"Directional pointer handler: expected one pointer-capture call, found {html.count(capture)}")
    html = html.replace(capture, "try{b.setPointerCapture?.(e.pointerId);}catch(_){}", 1)
    down_guard = "b.addEventListener('pointerdown',e=>{e.preventDefault();"
    if html.count(down_guard) != 1:
        raise SystemExit(f"Directional pointer handler: expected one pointerdown handler, found {html.count(down_guard)}")
    html = html.replace(down_guard,
                        "b.addEventListener('pointerdown',e=>{if(state!=='play')return;e.preventDefault();", 1)

    html = replace_once(html, "$('touchAction').onclick=interact;",
                        "$('touchAction').onclick=()=>{if(state==='waking'){finishWaking();return;}if(state==='dialog'||state==='play')interact();};",
                        "Contextual touch action")

    mobile_script = r"""
// Mobile edition: virtual stick and action buttons feed the game's native heldKeys.
const mobileStick=$('mobileStick');
const mobileStickBase=mobileStick.querySelector('.mobile-stick-base');
const mobileStickKnob=$('mobileStickKnob');
let mobileStickPointer=null;
const MOBILE_STICK_KEYS=['arrowup','arrowdown','arrowleft','arrowright'];
function resetMobileStick(){
  mobileStickPointer=null;
  MOBILE_STICK_KEYS.forEach(key=>heldKeys.delete(key));
  mobileStickKnob.style.transform='translate(-50%,-50%)';
  mobileStick.classList.remove('active');
}
function updateMobileStick(event){
  const rect=mobileStickBase.getBoundingClientRect();
  const centerX=rect.left+rect.width/2, centerY=rect.top+rect.height/2;
  let dx=event.clientX-centerX, dy=event.clientY-centerY;
  const travel=rect.width*.29, distance=Math.hypot(dx,dy);
  if(distance>travel){const ratio=travel/distance;dx*=ratio;dy*=ratio;}
  mobileStickKnob.style.transform='translate(calc(-50% + '+dx+'px),calc(-50% + '+dy+'px))';
  MOBILE_STICK_KEYS.forEach(key=>heldKeys.delete(key));
  const deadZone=rect.width*.13;
  if(dy < -deadZone)heldKeys.add('arrowup');
  if(dy > deadZone)heldKeys.add('arrowdown');
  if(dx < -deadZone)heldKeys.add('arrowleft');
  if(dx > deadZone)heldKeys.add('arrowright');
}
function syncMobileControls(next){
  const touchMode=matchMedia('(pointer:coarse)').matches || navigator.maxTouchPoints>0 || window.innerWidth<900;
  const controls=$('mobileControls');
  const showDock=touchMode && ['play','waking','dialog'].includes(next);
  controls.classList.toggle('hidden',!showDock);
  controls.dataset.state=next;
  const tools=$('mobileUtilityControls');
  tools.classList.toggle('hidden',!(touchMode && next==='play'));
  const action=$('touchAction');
  action.textContent=next==='waking'?'ACORDAR':next==='dialog'?'CONTINUAR':'E · EXAMINAR';
  action.setAttribute('aria-label',next==='waking'?'Pular animação de despertar':next==='dialog'?'Avançar diálogo':'Interagir ou examinar');
  $('touchRun').classList.toggle('hidden',next!=='play');
  if(next!=='play')resetMobileStick();
}
mobileStick.addEventListener('pointerdown',event=>{
  if(state!=='play')return;
  event.preventDefault();
  try{mobileStick.setPointerCapture?.(event.pointerId);}catch(_){}
  mobileStickPointer=event.pointerId;
  mobileStick.classList.add('active');
  updateMobileStick(event);
});
mobileStick.addEventListener('pointermove',event=>{
  if(mobileStickPointer!==event.pointerId)return;
  event.preventDefault();
  updateMobileStick(event);
});
mobileStick.addEventListener('pointerup',event=>{
  if(mobileStickPointer===event.pointerId)resetMobileStick();
});
mobileStick.addEventListener('pointercancel',resetMobileStick);
mobileStick.addEventListener('lostpointercapture',resetMobileStick);

const mobileRunButton=$('touchRun');
const releaseMobileRun=()=>{heldKeys.delete('shift');mobileRunButton.classList.remove('pressed');};
mobileRunButton.addEventListener('pointerdown',e=>{
  if(state!=='play')return;
  e.preventDefault();
  try{mobileRunButton.setPointerCapture?.(e.pointerId);}catch(_){}
  heldKeys.add('shift');
  mobileRunButton.classList.add('pressed');
});
mobileRunButton.addEventListener('pointerup',releaseMobileRun);
mobileRunButton.addEventListener('pointercancel',releaseMobileRun);
mobileRunButton.addEventListener('lostpointercapture',releaseMobileRun);

$('mobilePause').addEventListener('click',()=>{if(state==='play')setState('pause');});
$('mobileInventory').addEventListener('click',inventory);
$('mobileMap').addEventListener('click',showMap);
$('mobileFullscreen').addEventListener('click',()=>{$('viewport').requestFullscreen?.().catch(()=>{});});

let mobileInstallPrompt=null;
const mobileInstallButton=$('mobileInstall');
window.addEventListener('beforeinstallprompt',event=>{
  event.preventDefault();
  mobileInstallPrompt=event;
  mobileInstallButton.classList.remove('hidden');
});
mobileInstallButton.addEventListener('click',async()=>{
  if(!mobileInstallPrompt)return;
  mobileInstallPrompt.prompt();
  try{await mobileInstallPrompt.userChoice;}catch(_){}
  mobileInstallPrompt=null;
  mobileInstallButton.classList.add('hidden');
});
window.addEventListener('appinstalled',()=>mobileInstallButton.classList.add('hidden'));

const rotateNotice=$('mobileRotateNotice');
$('mobileRotateDismiss').addEventListener('click',()=>rotateNotice.classList.add('hidden'));
window.addEventListener('orientationchange',()=>{
  if(matchMedia('(orientation:landscape)').matches)rotateNotice.classList.add('hidden');
});
"""
    init_markers = list(re.finditer(r'(?m)^([ \t]*)init\(\);(?=\s*</script>)', html))
    if len(init_markers) != 1:
        raise SystemExit(f"Mobile game controls script: expected one final init() call, found {len(init_markers)}")
    init_match = init_markers[0]
    html = html[:init_match.start()] + mobile_script + "\\n" + init_match.group(1) + "init();" + html[init_match.end():]

    mobile_css = r"""
<style id="limiar-mobile-edition-style">
:root{color-scheme:dark}
html,body{width:100%;height:100%;min-height:100%;margin:0;overflow:hidden;overscroll-behavior:none;background:#07070b}
body.limiar-mobile-edition{overflow:hidden;touch-action:pan-x pan-y}
body.limiar-mobile-edition .shell{width:100vw;height:100vh;height:100dvh;min-height:0;margin:0;display:flex;align-items:center;justify-content:center}
body.limiar-mobile-edition .game-wrap{position:relative;width:100vw;height:100vh;height:100dvh;margin:0;padding:0;border:0;box-shadow:none;background:#07070b;display:flex;align-items:center;justify-content:center;overflow:hidden}
body.limiar-mobile-edition .game-wrap:before,body.limiar-mobile-edition .game-wrap:after{content:none!important;display:none!important}
body.limiar-mobile-edition #viewport{width:min(100vw,calc(100dvh * 16 / 9));height:min(100dvh,calc(100vw * 9 / 16));aspect-ratio:16/9;margin:auto;flex:none;touch-action:manipulation}
body.limiar-mobile-edition canvas#game{touch-action:none}
body.limiar-mobile-edition .mobile-controls{display:flex!important;position:absolute;inset:0;z-index:8;align-items:flex-end;justify-content:space-between;gap:10px;padding:max(12px,env(safe-area-inset-top)) max(12px,env(safe-area-inset-right)) max(12px,env(safe-area-inset-bottom)) max(12px,env(safe-area-inset-left));pointer-events:none}
body.limiar-mobile-edition .mobile-controls.hidden{display:none!important}
body.limiar-mobile-edition .mobile-controls[data-state="dialog"] .mobile-stick,body.limiar-mobile-edition .mobile-controls[data-state="waking"] .mobile-stick{visibility:hidden}
body.limiar-mobile-edition .mobile-stick{width:clamp(96px,13vw,118px);height:clamp(96px,13vw,118px);display:grid;place-items:center;pointer-events:auto;touch-action:none;user-select:none;-webkit-user-select:none;-webkit-tap-highlight-color:transparent}
body.limiar-mobile-edition .mobile-stick-base{position:relative;width:100%;height:100%;border:1px solid rgba(204,157,151,.66);border-radius:50%;background:radial-gradient(circle,rgba(72,47,63,.68),rgba(17,14,21,.90) 72%);box-shadow:0 5px 20px rgba(0,0,0,.42),inset 0 0 0 7px rgba(205,166,153,.045),inset 0 1px rgba(255,239,225,.12)}
body.limiar-mobile-edition .mobile-stick-base:before{content:"";position:absolute;inset:18%;border:1px dashed rgba(207,165,156,.20);border-radius:50%;pointer-events:none}
body.limiar-mobile-edition .mobile-stick-knob{position:absolute;left:50%;top:50%;width:44%;height:44%;transform:translate(-50%,-50%);border:1px solid rgba(231,186,166,.85);border-radius:50%;background:linear-gradient(145deg,rgba(112,68,82,.97),rgba(34,25,37,.98));box-shadow:0 4px 14px rgba(0,0,0,.52),inset 0 1px rgba(255,239,225,.18);pointer-events:none;transition:background .08s}
body.limiar-mobile-edition .mobile-stick.active .mobile-stick-knob{background:linear-gradient(145deg,rgba(157,88,99,.99),rgba(59,31,46,.99));border-color:#f0c4aa}
body.limiar-mobile-edition .mobile-actions button{display:grid;place-items:center;min-width:0;min-height:0;padding:0;border:1px solid rgba(204,157,151,.72);border-radius:4px;background:linear-gradient(145deg,rgba(38,25,35,.94),rgba(13,12,18,.92));color:#f1dcd4;box-shadow:0 4px 18px rgba(0,0,0,.36),inset 0 1px rgba(255,239,225,.08);font:600 21px Georgia,serif;pointer-events:auto;touch-action:none;user-select:none;-webkit-user-select:none;-webkit-tap-highlight-color:transparent}
body.limiar-mobile-edition .mobile-actions button:active,body.limiar-mobile-edition .mobile-actions button.pressed{background:linear-gradient(145deg,rgba(106,48,63,.96),rgba(40,20,32,.96));border-color:#e0b49b;transform:translateY(1px)}
body.limiar-mobile-edition .mobile-actions{display:flex;flex-direction:column;align-items:stretch;gap:9px;min-width:clamp(92px,13vw,126px);pointer-events:none}
body.limiar-mobile-edition .mobile-actions button{min-height:clamp(44px,6vh,56px);padding:0 10px;font:600 10px 'DM Mono','Courier New',monospace;letter-spacing:.09em;white-space:nowrap}
body.limiar-mobile-edition .mobile-utility{position:absolute;z-index:9;top:max(54px,calc(env(safe-area-inset-top) + 42px));right:max(10px,env(safe-area-inset-right));display:flex;gap:6px;pointer-events:none}
body.limiar-mobile-edition .mobile-utility.hidden{display:none!important}
body.limiar-mobile-edition .mobile-utility button{width:42px;height:40px;display:grid;place-items:center;padding:0;border:1px solid rgba(185,139,137,.55);border-radius:3px;background:rgba(15,12,18,.82);color:#e8d2c7;font:18px Georgia,serif;box-shadow:0 4px 16px #0007;pointer-events:auto;touch-action:manipulation;-webkit-tap-highlight-color:transparent}
body.limiar-mobile-edition .mobile-utility button:active{background:#663344;border-color:#e0b49b}
body.limiar-mobile-edition .mobile-install{position:absolute;z-index:10;top:max(10px,env(safe-area-inset-top));left:max(10px,env(safe-area-inset-left));padding:9px 12px;border:1px solid rgba(205,164,145,.65);border-radius:3px;background:rgba(15,12,18,.9);color:#eedbd0;font:10px 'DM Mono','Courier New',monospace;letter-spacing:.1em;touch-action:manipulation}
body.limiar-mobile-edition .mobile-install.hidden{display:none!important}
body.limiar-mobile-edition #mobileRotateNotice{display:none}
#mobileRotateNotice{position:fixed;inset:0;z-index:10000;display:none;align-items:center;justify-content:center;padding:24px;background:rgba(5,5,9,.96);text-align:center}
#mobileRotateNotice .rotate-card{width:min(380px,100%);padding:26px 22px;border:1px solid rgba(190,135,137,.52);background:linear-gradient(155deg,#211720,#0d0b11);box-shadow:0 18px 65px #000b}
#mobileRotateNotice .rotate-symbol{font:48px Georgia,serif;color:#d4ad94}
#mobileRotateNotice h2{margin:12px 0;color:#f0e2da;font:500 17px Georgia,serif;letter-spacing:.12em}
#mobileRotateNotice p{color:#b9a9ad;font:12px/1.7 'DM Mono','Courier New',monospace}
#mobileRotateNotice button{margin-top:12px;padding:12px 18px;border:1px solid #986b70;background:#4c2637;color:#f7e9e1;font:11px 'DM Mono','Courier New',monospace;letter-spacing:.1em}
@media (orientation:portrait){body.limiar-mobile-edition #mobileRotateNotice:not(.hidden){display:flex}}
@media (max-height:430px){body.limiar-mobile-edition .mobile-utility button{width:38px;height:36px}body.limiar-mobile-edition .mobile-actions{gap:6px}body.limiar-mobile-edition .mobile-actions button{min-height:40px}}
@media (max-width:520px){body.limiar-mobile-edition .mobile-stick{width:92px;height:92px}body.limiar-mobile-edition .mobile-utility button{width:36px;height:36px;font-size:16px}}
@media(prefers-reduced-motion:reduce){body.limiar-mobile-edition .mobile-controls button{transition:none}}
</style>
"""
    mobile_markup = (
        '<div id="mobileRotateNotice" role="dialog" aria-label="Orientação recomendada">'
        '<section class="rotate-card"><div class="rotate-symbol">↻</div>'
        '<h2>UM CAMINHO MAIS AMPLO</h2>'
        '<p>Esta experiência foi pensada para a tela horizontal. Gire o aparelho para jogar com mais espaço.</p>'
        '<button id="mobileRotateDismiss" type="button">CONTINUAR ASSIM</button></section></div>'
    )
    html = replace_once(html, "</head>",
                        '<link rel="manifest" href="manifest.webmanifest">'
                        '<link rel="apple-touch-icon" href="icon-192.png">'
                        '<meta name="theme-color" content="#08080c">'
                        '<meta name="mobile-web-app-capable" content="yes">'
                        '<meta name="apple-mobile-web-app-capable" content="yes">'
                        '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">'
                        + mobile_css + "</head>",
                        "Mobile PWA metadata and style")
    html = replace_once(html, "</main>", mobile_markup + "</main>",
                        "Mobile orientation notice")
    html = replace_once(html, "</body>",
                        '<script>if("serviceWorker" in navigator){window.addEventListener("load",()=>navigator.serviceWorker.register("./sw.js",{scope:"./"}).catch(()=>{}));}</script>'
                        + "</body>",
                        "Mobile service worker registration")

    (mobile / "index.html").write_text(html, encoding="utf-8")

    # Copy the menu resources, sprites and runtime fallbacks into the mobile scope.
    for name in ("menu-niente.css", "menu-niente.js", "menu-niente-da-vedere.webp"):
        src = site / name
        if not src.is_file():
            raise SystemExit(f"Required public asset is missing: {src}")
        shutil.copy2(src, mobile / name)
    for image in site.glob("*.webp"):
        if image.is_file():
            shutil.copy2(image, mobile / image.name)

    repo_assets = Path(__file__).resolve().parents[1] / "assets"
    if repo_assets.is_dir():
        shutil.copytree(repo_assets, mobile / "assets", dirs_exist_ok=True)

    icon = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
<rect width="512" height="512" rx="72" fill="#09080e"/>
<path d="M90 422V90h332v332H90Z" fill="none" stroke="#633344" stroke-width="9"/>
<path d="M130 382V130h252v252H130Z" fill="none" stroke="#c9a78b" stroke-opacity=".68" stroke-width="4"/>
<path d="M176 342V170h34l92 119V170h34v172h-32l-94-122v122Z" fill="#e8d8ca"/>
<path d="M256 56v42m0 316v42M56 256h42m316 0h42" stroke="#a94c5b" stroke-width="10"/>
<circle cx="256" cy="256" r="18" fill="#a94c5b"/>
</svg>'''
    (mobile / "icon.svg").write_text(icon, encoding="utf-8")

    # Raster icons are included for Android launchers and installation prompts.
    app_icon = Image.new("RGB", (512, 512), "#09080e")
    draw = ImageDraw.Draw(app_icon)
    draw.rounded_rectangle((16, 16, 496, 496), radius=54, fill="#100c14", outline="#633344", width=10)
    draw.rectangle((64, 64, 448, 448), outline="#c9a78b", width=5)
    draw.rectangle((92, 92, 420, 420), outline="#633344", width=3)
    draw.line([(130, 382), (130, 166), (214, 166), (214, 130), (382, 130), (382, 382)],
              fill="#a94c5b", width=13, joint="curve")
    draw.polygon([(160, 356), (160, 156), (213, 156), (306, 277), (306, 156),
                  (356, 156), (356, 356), (304, 356), (210, 231), (210, 356)], fill="#e8d8ca")
    draw.ellipse((240, 54, 272, 86), fill="#a94c5b")
    draw.ellipse((240, 426, 272, 458), fill="#a94c5b")
    app_icon.save(mobile / "icon-512.png", format="PNG", optimize=True)
    app_icon.resize((192, 192), Image.Resampling.LANCZOS).save(mobile / "icon-192.png", format="PNG", optimize=True)

    manifest = {
        "id": "./",
        "name": "No Limiar do Finito — niente da vedere",
        "short_name": "niente da vedere",
        "description": "Explore Limiante, suas ruínas e memórias. Uma experiência narrativa de No Limiar do Finito.",
        "start_url": "./",
        "scope": "./",
        "display": "fullscreen",
        "orientation": "landscape",
        "background_color": "#08080c",
        "theme_color": "#08080c",
        "categories": ["games", "entertainment"],
        "icons": [
            {"src": "icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }
    (mobile / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    worker = r"""const CACHE_NAME='limiar-mobile-v1';
const CORE=['./','./manifest.webmanifest','./icon.svg','./icon-192.png','./icon-512.png','./menu-niente.css?v=cover20261221','./menu-niente.js','./menu-niente-da-vedere.webp'];
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE_NAME).then(cache=>cache.addAll(CORE)).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(key=>key.startsWith('limiar-mobile-')&&key!==CACHE_NAME).map(key=>caches.delete(key)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',event=>{
  const request=event.request;
  if(request.method!=='GET')return;
  const url=new URL(request.url);
  if(url.origin!==self.location.origin||!url.pathname.startsWith(new URL(self.registration.scope).pathname))return;
  event.respondWith(caches.match(request).then(cached=>{
    if(cached)return cached;
    return fetch(request).then(response=>{
      if(response&&response.ok){const copy=response.clone();caches.open(CACHE_NAME).then(cache=>cache.put(request,copy));}
      return response;
    });
  }));
});
"""
    (mobile / "sw.js").write_text(worker, encoding="utf-8")

    # Verify isolation: the desktop index is byte-for-byte unchanged.
    assert desktop.read_text(encoding="utf-8") == source
    assert html.count('id="mobileUtilityControls"') == 1
    assert html.count('id="mobileStick"') == 1
    assert html.count('id="mobileRotateNotice"') == 1
    assert "syncMobileControls(next);" in html
    assert "finishWaking();return;" in html
    assert (mobile / "manifest.webmanifest").is_file()
    assert (mobile / "sw.js").is_file()
    print(f"Mobile edition generated at {mobile}: {len(html.encode('utf-8')):,} HTML bytes")
    print("Desktop index.html unchanged; virtual stick, touch actions, PWA manifest and cache worker ready.")


if __name__ == "__main__":
    main()
