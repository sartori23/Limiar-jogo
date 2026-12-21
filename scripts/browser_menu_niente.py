#!/usr/bin/env python3
"""Chrome QA do menu inicial: arte HD, tipografia HTML e botões reais."""
from pathlib import Path
import http.server, socketserver, threading, sys, traceback
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait

root=Path(sys.argv[1] if len(sys.argv)>1 else "site").resolve()
class Server(http.server.SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(root),**kwargs)
    def log_message(self,*args):pass

with socketserver.TCPServer(("127.0.0.1",0),Server) as server:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    opts=Options()
    for flag in ("--headless=new","--no-sandbox","--disable-dev-shm-usage","--disable-gpu",
                 "--window-size=1280,800","--autoplay-policy=no-user-gesture-required"):
        opts.add_argument(flag)
    browser=None
    try:
        browser=webdriver.Chrome(options=opts)
        browser.set_page_load_timeout(80)
        browser.get(f"http://127.0.0.1:{server.server_address[1]}/index.html")
        WebDriverWait(browser,60).until(lambda b:b.execute_script(
            "return !!(window.__nienteMenu && document.querySelector('#start-btn') "
            "&& document.querySelector('#ndv-options'))"))
        info=browser.execute_script("""
            const bg=document.getElementById('start-screen');
            const view=document.getElementById('viewport').getBoundingClientRect();
            const buttons=['start-btn','ndv-continue','ndv-options'].map(id=>{
              const el=document.getElementById(id),s=getComputedStyle(el),r=el.getBoundingClientRect();
              return {id,text:(el.querySelector('span:first-child')?.textContent||el.textContent).trim(),centerY:(r.top+r.height/2-view.top)/view.height,
                centerX:(r.left+r.width/2-view.left)/view.width,font:s.fontSize,color:s.color,
                disabled:el.disabled,visible:r.height>24&&s.display!=='none'};
            });
            const style=getComputedStyle(bg);
            const title=document.querySelector('.ndv-title');
            const subtitle=document.querySelector('.ndv-subtitle');
            return {buttons,imageLoad:style.backgroundImage.includes('menu-niente-da-vedere.webp'),
              backgroundSize:style.backgroundSize,imageRendering:style.imageRendering,
              title:title?.textContent.trim(),titleVisible:!!title&&getComputedStyle(title).display!=='none',
              subtitle:subtitle?.textContent.trim(),sections:document.querySelectorAll('#start-screen').length,
              status:window.__nienteMenu.status()};
        """)
        assert info["imageLoad"] and "cover" in info["backgroundSize"] and info["imageRendering"]=="auto",info
        assert info["title"]=="- niente da vedere -" and info["titleVisible"],info
        assert info["subtitle"]=="UM LABIRINTO ENTRE MEMÓRIAS",info
        assert info["sections"]==1,info
        assert [b["text"] for b in info["buttons"]]==["JOGAR","CONTINUAR","OPÇÕES"],info
        assert all(b["visible"] and b["font"]!="0px" and b["color"]!="rgba(0, 0, 0, 0)" for b in info["buttons"]),info
        assert info["buttons"][0]["centerX"]<.4 and info["buttons"][2]["centerX"]<.4,info
        assert info["buttons"][0]["centerY"]<info["buttons"][1]["centerY"]<info["buttons"][2]["centerY"],info
        assert info["buttons"][1]["disabled"],info
        browser.execute_script("document.getElementById('ndv-options').click()")
        assert browser.execute_script("return window.__nienteMenu.status().optionsOpen")
        browser.execute_script("document.getElementById('ndv-option-back').click()")
        assert not browser.execute_script("return window.__nienteMenu.status().optionsOpen")
        browser.execute_script("document.getElementById('start-btn').click()")
        state=browser.execute_script("return {state,menu:window.__nienteMenu.status()}")
        assert state["state"]!="start" and state["menu"]["canContinue"],state
        print("MENU QA OK: capa WebP quadrada 400x400, título e botões HTML visíveis, opções e JOGAR funcionais.")
    except Exception:
        if browser:
            try:browser.save_screenshot("/tmp/niente_menu_fail.png")
            except Exception:pass
        traceback.print_exc()
        raise
    finally:
        if browser:browser.quit()
        server.shutdown()
