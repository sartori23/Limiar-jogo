#!/usr/bin/env python3
"""End-to-end Chrome checks for the isolated mobile edition."""
from __future__ import annotations

from pathlib import Path
import http.server
import socketserver
import threading
import traceback
import sys
import time

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait

root = Path(sys.argv[1] if len(sys.argv) > 1 else "site").resolve()


class Server(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(root), **kwargs)

    def log_message(self, *args):
        pass


with socketserver.TCPServer(("127.0.0.1", 0), Server) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    options = Options()
    for flag in ("--headless=new", "--no-sandbox", "--disable-dev-shm-usage",
                 "--disable-gpu", "--autoplay-policy=no-user-gesture-required"):
        options.add_argument(flag)
    browser = None
    try:
        browser = webdriver.Chrome(options=options)
        browser.set_page_load_timeout(90)
        browser.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {
            "width": 844, "height": 390, "deviceScaleFactor": 2, "mobile": True
        })
        browser.execute_cdp_cmd("Emulation.setTouchEmulationEnabled", {
            "enabled": True, "maxTouchPoints": 5
        })
        base = f"http://127.0.0.1:{server.server_address[1]}"
        browser.get(base + "/mobile/")
        wait = WebDriverWait(browser, 60)
        wait.until(lambda b: b.execute_script(
            "return !!(window.__nienteMenu && document.getElementById('mobileUtilityControls') "
            "&& document.getElementById('mobileInstall') && document.querySelector('#start-btn'))"))

        initial = browser.execute_script("""
          const v=document.getElementById('viewport').getBoundingClientRect();
          const s=getComputedStyle(document.getElementById('start-screen'));
          return {viewport:{x:v.x,y:v.y,w:v.width,h:v.height},screen:[innerWidth,innerHeight],
            menuBg:s.backgroundImage,manifest:document.querySelector('link[rel=manifest]')?.href,
            controls:document.getElementById('mobileControls').className,
            bodyClass:document.body.className};
        """)
        assert "menu-niente-da-vedere.webp" in initial["menuBg"], initial
        assert initial["viewport"]["w"] <= initial["screen"][0] + 1, initial
        assert initial["viewport"]["h"] <= initial["screen"][1] + 1, initial
        assert initial["manifest"].endswith("/mobile/manifest.webmanifest"), initial
        assert "limiar-mobile-edition" in initial["bodyClass"], initial

        manifest = browser.execute_async_script("""
          const done=arguments[0];
          fetch('/mobile/manifest.webmanifest').then(r=>r.json()).then(done).catch(()=>done(null));
        """)
        assert manifest and manifest.get("orientation") == "landscape", manifest
        assert manifest.get("start_url") == "./" and manifest.get("scope") == "./", manifest
        assert {icon["sizes"] for icon in manifest.get("icons", [])} >= {"192x192", "512x512"}, manifest
        sw_ready = browser.execute_async_script("""
          const done=arguments[0];
          if(!('serviceWorker' in navigator)){done(false);return;}
          navigator.serviceWorker.ready.then(reg=>done(!!reg.active)).catch(()=>done(false));
        """)
        assert sw_ready, "The mobile service worker did not activate"

        # Start the real game and use the contextual button through wake-up and dialogue.
        browser.execute_script("document.getElementById('start-btn').click()")
        wait.until(lambda b: b.execute_script("return eval('state')==='waking'"))
        wake = browser.execute_script("""
          const dock=document.getElementById('mobileControls');
          const action=document.getElementById('touchAction');
          return {dockVisible:!dock.classList.contains('hidden'),action:action.textContent.trim()};
        """)
        assert wake["dockVisible"] and wake["action"] == "ACORDAR", wake
        browser.execute_script("document.getElementById('touchAction').click()")
        wait.until(lambda b: b.execute_script("return eval('state')==='dialog'"))
        assert browser.execute_script("return document.getElementById('touchAction').textContent.trim()") == "CONTINUAR"

        for _ in range(6):
            browser.execute_script("document.getElementById('touchAction').click()")
            time.sleep(0.03)
        wait.until(lambda b: b.execute_script("return eval('state')==='play'"))
        assert browser.execute_script("return !document.getElementById('mobileUtilityControls').classList.contains('hidden')")

        # The virtual analog stick maps drag direction into the original heldKeys set.
        browser.execute_script("""
          const stick=document.getElementById('mobileStick');
          const r=stick.getBoundingClientRect(),cx=r.left+r.width/2,cy=r.top+r.height/2;
          stick.dispatchEvent(new PointerEvent('pointerdown',{pointerId:1,clientX:cx,clientY:cy,bubbles:true,cancelable:true}));
          stick.dispatchEvent(new PointerEvent('pointermove',{pointerId:1,clientX:cx+r.width*.30,clientY:cy,bubbles:true,cancelable:true}));
        """)
        assert browser.execute_script("return eval('heldKeys').has('arrowright')")
        browser.execute_script("""
          const stick=document.getElementById('mobileStick');
          const r=stick.getBoundingClientRect(),cx=r.left+r.width/2,cy=r.top+r.height/2;
          stick.dispatchEvent(new PointerEvent('pointermove',{pointerId:1,clientX:cx-r.width*.30,clientY:cy-r.height*.30,bubbles:true,cancelable:true}));
        """)
        assert browser.execute_script("return eval('heldKeys').has('arrowleft') && eval('heldKeys').has('arrowup')")
        browser.execute_script("document.getElementById('mobileStick').dispatchEvent(new PointerEvent('pointerup',{pointerId:1,bubbles:true,cancelable:true}));")
        assert browser.execute_script("return !eval('heldKeys').has('arrowleft') && !eval('heldKeys').has('arrowup') && !eval('heldKeys').has('arrowright')")
        # Sprint is held while the right-side action button is pressed.
        browser.execute_script("""
          document.getElementById('touchRun').dispatchEvent(
            new PointerEvent('pointerdown',{pointerId:2,bubbles:true,cancelable:true}));
        """)
        assert browser.execute_script("return eval('heldKeys').has('shift')")
        browser.execute_script("document.getElementById('touchRun').dispatchEvent(new PointerEvent('pointerup',{pointerId:2,bubbles:true}));")
        assert not browser.execute_script("return eval('heldKeys').has('shift')")

        # The utility controls call the existing inventory, map and pause functions.
        browser.execute_script("document.getElementById('mobileInventory').click()")
        assert browser.execute_script("return eval('state')==='inventory'")
        browser.execute_script("document.getElementById('inventory-close').click()")
        assert browser.execute_script("return eval('state')==='play'")
        browser.execute_script("document.getElementById('mobileMap').click()")
        assert browser.execute_script("return eval('state')==='map'")
        browser.execute_script("document.getElementById('map-close').click()")
        browser.execute_script("document.getElementById('mobilePause').click()")
        assert browser.execute_script("return eval('state')==='pause'")
        browser.execute_script("document.getElementById('resume-btn').click()")
        assert browser.execute_script("return eval('state')==='play'")

        # Portrait devices are usable but receive a clear landscape recommendation.
        browser.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {
            "width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True
        })
        browser.execute_script("window.dispatchEvent(new Event('resize'))")
        rotate = browser.execute_script("return getComputedStyle(document.getElementById('mobileRotateNotice')).display")
        assert rotate != "none", {"rotateNotice": rotate}
        browser.execute_script("document.getElementById('mobileRotateDismiss').click()")
        assert browser.execute_script("return document.getElementById('mobileRotateNotice').classList.contains('hidden')")

        # Confirm the desktop entry point is still the original, untouched publication.
        browser.get(base + "/index.html")
        WebDriverWait(browser, 60).until(lambda b: b.execute_script("return !!document.getElementById('start-btn')"))
        desktop = browser.execute_script(
            "return !document.getElementById('mobileUtilityControls') "
            "&& !document.body.classList.contains('limiar-mobile-edition')")
        assert desktop, "The desktop page unexpectedly received mobile-only markup"
        print("MOBILE QA OK: menu, wake-up, dialogues, d-pad, sprint, inventory, map, pause, portrait notice and desktop isolation.")
    except Exception:
        if browser:
            try:
                browser.save_screenshot("/tmp/limiar_mobile_fail.png")
            except Exception:
                pass
        traceback.print_exc()
        raise
    finally:
        if browser:
            browser.quit()
        server.shutdown()
