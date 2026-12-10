"""End-to-end checks against the preview's real server-side engine.

Requires playwright, aiohttp and a Chromium executable. No external requests.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request
from playwright.sync_api import sync_playwright


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--chromium',required=True)
    parser.add_argument('--server-python',default=sys.executable)
    parser.add_argument('--output',default='/tmp/family-ui-checks')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='family-ui-') as tmp:
        server=subprocess.Popen([args.server_python,str(root/'tools/demo_server.py'),'--port','8127','--data',str(Path(tmp)/'data.json')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError(server.communicate()[1].decode())
                try:
                    if urllib.request.urlopen('http://127.0.0.1:8127',timeout=1).status==200:break
                except OSError:time.sleep(.1)
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=args.chromium,args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
                page=browser.new_page(viewport={'width':430,'height':932})
                errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto('http://127.0.0.1:8127')
                page.wait_for_selector('family-fitness-panel .profile-bar')
                panel=page.locator('family-fitness-panel')
                assert panel.locator('.task-card').count()==3
                page.screenshot(path=str(out/'mobile-home.png'),full_page=True)
                assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
                # A real completion, receipt and wallet update through the UI.
                card=panel.locator('.task-card').filter(has_text='Прогулянка')
                card.locator('[data-action=finish]').click()
                panel.locator('[data-action=finish-confirm]').click()
                page.wait_for_function("document.querySelector('family-fitness-panel').profile.coins===10")
                card=panel.locator('.task-card').filter(has_text='Мої активні')
                for _ in range(3):
                    card.locator('[data-action=count][data-delta="1"]').click()
                    page.wait_for_function("!document.querySelector('family-fitness-panel').busy")
                card.locator('[data-action=finish]').click();panel.locator('[data-action=finish-confirm]').click()
                page.wait_for_function("document.querySelector('family-fitness-panel').profile.coins===20")
                panel.locator('[data-action=tab][data-tab=shop]').click()
                assert panel.locator('.shop-item').count()==16
                panel.locator('[data-action=buy][data-item=flowers]').click()
                panel.locator('[data-action=buy-confirm]').click()
                page.wait_for_function("document.querySelector('family-fitness-panel').profile.inventory.includes('flowers')")
                panel.locator('[data-action=use][data-item=flowers]').click()
                panel.locator('[data-action=choose-slot][data-slot=decor]').click()
                panel.locator('[data-action=place-item]').click()
                page.wait_for_function("document.querySelector('family-fitness-panel').profile.layout.room.decor==='flowers'")
                page.reload();page.wait_for_selector('family-fitness-panel .profile-bar')
                assert page.evaluate("document.querySelector('family-fitness-panel').profile.layout.room.decor==='flowers'")
                panel.locator('[data-action=decorate]').click()
                panel.locator('select[name=finish-wall]').select_option('sage')
                page.wait_for_function("document.querySelector('family-fitness-panel').profile.finish.wall==='sage'")
                panel.locator('select[name=finish-floor]').select_option('honey')
                page.wait_for_function("document.querySelector('family-fitness-panel').profile.finish.floor==='honey'")
                panel.locator('select[name=finish-wall]').select_option('warm')
                page.wait_for_function("!document.querySelector('family-fitness-panel').busy")
                panel.locator('select[name=finish-floor]').select_option('oak')
                page.wait_for_function("!document.querySelector('family-fitness-panel').busy")
                panel.locator('[data-action=decorate]').click()
                # User-entered reasons must remain text, even in a task card.
                page.evaluate("""async()=>{
                 const p=document.querySelector('family-fitness-panel');
                 const task=p.data.tasks.find(t=>t.profile_id===p.profileId&&t.kind==='timer');
                 await p.act('skip',{task_id:task.id,reason:'<img src=x onerror="window.__unsafe=true">'});
                }""")
                assert panel.locator('.task-status img').count()==0
                assert page.evaluate('window.__unsafe') is None
                page.evaluate("""async()=>{
                 const p=document.querySelector('family-fitness-panel');
                 const task=p.data.tasks.find(t=>t.profile_id===p.profileId&&t.kind==='timer');
                 await p.act('reopen',{task_id:task.id});
                }""")
                # Decorate both scenes, including a compatible starter object.
                panel.locator('[data-action=scene][data-scene=island]').click()
                panel.locator('[data-action=decorate]').click()
                panel.locator('[data-action=slot][data-slot=tree2]').click()
                panel.locator('[data-action=preview-item][data-item=tree]').click()
                panel.locator('[data-action=place-item]').click()
                page.wait_for_function("document.querySelector('family-fitness-panel').profile.layout.island.tree2==='tree'")
                page.screenshot(path=str(out/'mobile-island.png'),full_page=True)
                # Forms survive background state refresh and submit to server.
                panel.locator('[data-action=admin]').click()
                panel.locator('[data-action=task-new]').click()
                panel.locator('form [name=name]').fill('Тест · мій тиждень')
                panel.locator('form [name=schedule]').select_option('weekly')
                page.wait_for_timeout(2800)
                assert panel.locator('form [name=name]').input_value()=='Тест · мій тиждень'
                panel.locator('form [type=submit]').click()
                page.wait_for_function("document.querySelector('family-fitness-panel').data.tasks.some(t=>t.name==='Тест · мій тиждень')")
                # Child claim stays pending until the parent approves.
                child=browser.new_page(viewport={'width':390,'height':844})
                child.on('pageerror',lambda error:errors.append(str(error)))
                child.goto('http://127.0.0.1:8127/?user=demo-child1')
                child.wait_for_selector('family-fitness-panel .profile-bar')
                cp=child.locator('family-fitness-panel')
                assert cp.locator('[data-action=admin]').count()==0
                cp.locator('.task-card').filter(has_text='Прогулянка').locator('[data-action=finish]').click()
                cp.locator('[data-action=finish-confirm]').click()
                child.wait_for_function("document.querySelector('family-fitness-panel').data.runs.some(r=>r.status==='pending')")
                assert child.evaluate("document.querySelector('family-fitness-panel').profile.coins") == 0
                page.wait_for_selector('family-fitness-panel [data-action=approval][data-cmd=approve]')
                panel.locator('[data-action=approval][data-cmd=approve]').click()
                child.wait_for_function("document.querySelector('family-fitness-panel').profile.coins===10")
                cp.locator('[data-action=tab][data-tab=family]').click()
                cp.locator('.person [data-action=visit]').first.click()
                if child.evaluate("!document.querySelector('family-fitness-panel').profile.own"):
                    assert cp.locator('[data-action=decorate]').count()==0
                    assert cp.locator('[data-action=manage]').count()==0
                child.close()
                # Responsive geometry on phone, Surface and desktop sizes.
                panel.locator('[data-action=tab][data-tab=home]').click()
                for width,height in [(360,800),(390,844),(430,932),(912,1368),(1366,900)]:
                    page.set_viewport_size({'width':width,'height':height})
                    assert not page.evaluate('document.documentElement.scrollWidth>innerWidth'),width
                page.set_viewport_size({'width':1366,'height':900})
                panel.locator('[data-action=scene][data-scene=room]').click()
                page.screenshot(path=str(out/'desktop-home.png'),full_page=True)
                assert not errors,errors
                print(json.dumps({'ui':'passed','console_errors':errors,'sizes':[360,390,430,912,1366],
                    'scenarios':['completion','count','purchase','room placement','island move','reload',
                                 'wall and floor finish','escaped user text','weekly task form','form preserved during refresh','child claim','parent approval','read-only visit']},ensure_ascii=False))
                browser.close()
        finally:
            server.terminate();server.communicate(timeout=10)


if __name__=='__main__':main()
