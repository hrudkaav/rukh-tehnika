"""Regression audit on an insecure LAN-like origin with a genuinely empty task list.

Run with system Python (playwright, aiohttp):
  python tools/ui_audit.py --chromium /path/to/chromium --output /path/to/evidence
Uses the real server-side engine and clicks production panel controls.
"""
import argparse
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request
from playwright.sync_api import sync_playwright


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--chromium',required=True);ap.add_argument('--output',default='/tmp/rukh-audit')
    args=ap.parse_args();root=Path(__file__).resolve().parents[1];out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    checks=[]
    with tempfile.TemporaryDirectory() as tmp:
        server=subprocess.Popen([sys.executable,str(root/'tools/demo_server.py'),'--port','8129','--data',tmp+'/state.json','--empty-tasks'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            for _ in range(100):
                try:urllib.request.urlopen('http://127.0.0.1:8129',timeout=.5);break
                except OSError:time.sleep(.1)
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=args.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
                page=browser.new_page(viewport={'width':390,'height':844});errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.route('http://ha.test:8129/**',lambda route:route.fulfill(response=route.fetch(url=route.request.url.replace('ha.test','127.0.0.1'))))
                page.goto('http://ha.test:8129');panel=page.locator('family-fitness-panel');panel.locator('.profile-bar').wait_for()
                def state(expr):return page.evaluate("document.querySelector('family-fitness-panel')."+expr)
                def wait(expr):page.wait_for_function("()=>{const p=document.querySelector('family-fitness-panel');return "+re.sub(r"\b(data|profile|busy|online)\b",r"p.\1",expr)+";}")
                def click(action,extra=''):panel.locator(f'[data-action="{action}"]'+extra).click()
                def capture(name):
                    page.evaluate(r"""async()=>{const root=document.querySelector('family-fitness-panel').shadowRoot;await Promise.all([...root.querySelectorAll('.sprite,.scene')].map(node=>{const url=getComputedStyle(node).backgroundImage.match(/url\("?([^")]+)"?\)/)?.[1];if(!url)return;return new Promise((resolve,reject)=>{const image=new Image();image.onload=resolve;image.onerror=reject;image.src=url;});}));scrollTo(0,0);}""")
                    page.screenshot(path=str(out/name),full_page=True)
                def save():panel.locator('[type=submit]').click();wait('busy===false')
                def task(name,kind='check',schedule='daily',target='1'):
                    click('task-new');panel.locator('[name=name]').fill(name);panel.locator('[name=kind]').select_option(kind)
                    panel.locator('[name=schedule]').select_option(schedule)
                    if kind!='check':panel.locator('[name=target]').fill(target)
                    save();wait(f'data.tasks.some(t=>t.name==={json.dumps(name)})')
                assert not page.evaluate('isSecureContext');assert page.evaluate('typeof crypto.randomUUID')=='undefined'
                assert state('data.tasks.length')==0
                click('task-new');panel.locator('[name=name]').fill('Перше завдання')
                assert panel.locator('[name=target]').is_hidden();assert panel.locator('[name=weekly_goal]').is_hidden()
                # Error stays visible in the form; all entered values survive retry.
                page.evaluate("""()=>{const p=document.querySelector('family-fitness-panel');p.realWS=p._hass.callWS;p._hass.callWS=async x=>{if(x.type==='family_fitness/action')throw Error('Тест: запис недоступний');return p.realWS(x);};}""")
                save();assert panel.locator('.form-error').is_visible();assert panel.locator('[name=name]').input_value()=='Перше завдання';assert not state('busy')
                page.evaluate("()=>{const p=document.querySelector('family-fitness-panel');p._hass.callWS=p.realWS;}")
                save();wait("data.tasks.some(t=>t.name==='Перше завдання')");assert panel.locator('.overlay').is_hidden()
                checks+=['first task on insecure HTTP','failed save visible and retry preserves input','conditional task fields']
                card=panel.locator('.task-card').filter(has_text='Перше завдання');card.locator('[data-action=finish]').click();click('finish-confirm');wait('profile.coins===10')
                click('admin');task('Лічильник','count','days','2.5');task('Тижневий план','check','weekly');task('Короткий таймер','timer','daily','0.01')
                # Empty weekday selection is a server validation error, then recover.
                click('task-new');panel.locator('[name=name]').fill('Дні без вибору');panel.locator('[name=schedule]').select_option('days')
                for box in panel.locator('[name=days]').all():box.uncheck()
                save();assert 'дні' in panel.locator('.form-error').inner_text();panel.locator('[name=days]').first.check();save();wait("data.tasks.some(t=>t.name==='Дні без вибору')")
                checks+=['daily/selected days/weekly forms','weekday error and recovery']
                # Edit task and verify persistence on a full page reload.
                row=panel.locator('.admin-row').filter(has_text='Лічильник');row.locator('[data-action=task-edit]').click();panel.locator('[name=name]').fill('Лічильник 2.5');save();page.reload();panel.locator('.profile-bar').wait_for();assert state("data.tasks.some(t=>t.name==='Лічильник 2.5')")
                click('tab','[data-tab=tasks]');card=panel.locator('.task-card').filter(has_text='Лічильник 2.5');card.locator('[data-action=quantity]').click();panel.locator('[name=quantity]').fill('2.5');save();card.locator('[data-action=finish]').click();click('finish-confirm');wait('profile.coins===20')
                card=panel.locator('.task-card').filter(has_text='Короткий таймер');card.locator('[data-action=run]').click();wait('!busy');page.wait_for_timeout(800);card.locator('[data-action=run]').click();wait('!busy');card.locator('[data-action=finish]').click();click('finish-confirm');wait('profile.coins===30')
                checks+=['task edit and reload','fractional progress and completion','timer start pause complete']
                # Run terms remain frozen when parent changes the task mid-run.
                click('admin');task('Незмінні умови','count','daily','2');click('tab','[data-tab=tasks]');card=panel.locator('.task-card').filter(has_text='Незмінні умови');card.locator('[data-action=count][data-delta="1"]').click();wait('!busy')
                click('admin');panel.locator('.admin-row').filter(has_text='Незмінні умови').locator('[data-action=task-edit]').click();panel.locator('[name=target]').fill('50');panel.locator('[name=reward]').fill('99');save();click('tab','[data-tab=tasks]')
                card=panel.locator('.task-card').filter(has_text='Незмінні умови');card.locator('[data-action=quantity]').click();assert panel.locator('[name=quantity]').get_attribute('max')=='2';panel.locator('[name=quantity]').fill('2');save();card.locator('[data-action=finish]').click();assert '10 XP' in panel.locator('.modal').inner_text();click('finish-confirm');wait('profile.coins===40');checks+=['frozen run goal and reward in dialogs']
                click('admin');click('adjust');panel.locator('[name=amount]').fill('30');panel.locator('[name=reason]').fill('Тест крамниці');save();wait('profile.coins===70')
                click('tab','[data-tab=shop]');click('shop-filter');assert panel.locator('.shop-item').count()==6
                # Free starter animal can be placed indoors, moved outside, removed and placed again.
                click('use','[data-item=pet_cat]');click('choose-slot','[data-slot=pet]');click('place-item');wait("profile.layout.room.pet==='pet_cat'")
                click('scene','[data-scene=island]');click('slot','[data-slot=pet]');click('preview-item','[data-item=pet_cat]');click('place-item');wait("profile.layout.island.pet==='pet_cat'&&!profile.layout.room.pet")
                click('slot','[data-slot=pet]');click('remove-item');wait('!profile.layout.island.pet');assert state("profile.inventory.includes('pet_cat')")
                click('tab','[data-tab=shop]');click('shop-filter');click('buy','[data-item=pet_rabbit]');click('buy-confirm');wait('profile.coins===50');click('use','[data-item=pet_rabbit]');click('choose-slot','[data-slot=pet]');click('place-item');wait("profile.layout.island.pet==='pet_rabbit'")
                page.reload();panel.locator('.profile-bar').wait_for();assert state("profile.layout.island.pet==='pet_rabbit'")
                checks+=['six pets in shop','free cat placement','pet move between scenes without duplicate','pet removal keeps inventory','pet purchase and persistence']
                click('scene','[data-scene=island]');capture('pets-island.png')
                # Existing profiles can adopt cat at zero price as well (server tests cover old inventory).
                click('admin');click('profile-new');panel.locator('[name=name]').fill('Новий учасник');save();wait("data.profiles.some(p=>p.name==='Новий учасник')")
                panel.locator('.profile-list > div').filter(has_text='Новий учасник').locator('[data-action=profile-edit]').click();panel.locator('[name=name]').fill('Гість');save();wait("data.profiles.some(p=>p.name==='Гість')")
                # Reject a duplicate HA binding with an understandable inline message.
                panel.locator('.profile-list > div').filter(has_text='Гість').locator('[data-action=profile-edit]').click();panel.locator('[name=user_id]').select_option('demo-parent');save();assert panel.locator('.form-error').is_visible();click('close')
                checks+=['profile create edit','duplicate HA binding feedback']
                # Archive preserves earned money; correction compensates balances.
                panel.locator('.admin-row').filter(has_text='Незмінні умови').locator('[data-action=task-archive]').click();click('archive-confirm');wait('!busy')
                assert state('profile.coins')==50
                panel.locator('[data-action=revoke]').first.click();panel.locator('[name=reason]').fill('Виправлення');save();wait('profile.coins===40');checks+=['archive keeps rewards','revoke compensates wallet']
                # Repeating starter examples should not duplicate three tasks.
                click('examples');click('examples-confirm');wait("data.tasks.filter(t=>t.profile_id===p.profileId&&t.name.startsWith('Приклад ·')).length===3")
                click('examples');click('examples-confirm');wait('!busy');assert state("data.tasks.filter(t=>t.profile_id===document.querySelector('family-fitness-panel').profileId&&t.name.startsWith('Приклад ·')).length")==3
                checks+=['starter examples do not duplicate']
                click('tab','[data-tab=tasks]');card=panel.locator('.task-card').filter(has_text='Тижневий план');card.locator('[data-action=skip]').click();panel.locator('[name=reason]').fill('Відпочинок');save();card.locator('[data-action=run][data-cmd=reopen]').click();wait('!busy');assert card.locator('[data-action=finish]').is_visible();checks+=['skip and reopen through controls']
                click('admin')
                # A child receives rejection feedback, can resubmit and gets reward once.
                click('task-new');panel.locator('[name=name]').fill('Дитяче підтвердження')
                child_id=state("data.profiles.find(p=>p.user_id==='demo-child1').id")
                panel.locator('[name=profile_id]').select_option(child_id);panel.locator('[name=approval]').check();save();wait("data.tasks.some(t=>t.name==='Дитяче підтвердження')")
                child=browser.new_page();child.on('pageerror',lambda e:errors.append(str(e)))
                child.route('http://ha.test:8129/**',lambda route:route.fulfill(response=route.fetch(url=route.request.url.replace('ha.test','127.0.0.1'))))
                child.goto('http://ha.test:8129/?user=demo-child1');cp=child.locator('family-fitness-panel');cp.locator('.profile-bar').wait_for()
                cc=cp.locator('.task-card').filter(has_text='Дитяче підтвердження');cc.locator('[data-action=finish]').click();cp.locator('[data-action=finish-confirm]').click()
                panel.locator('[data-action=approval][data-cmd=reject]').wait_for();click('approval','[data-cmd=reject]');panel.locator('[name=reason]').fill('Спробуй ще раз');save()
                cc.locator('[data-action=finish]').wait_for();cc.locator('[data-action=finish]').click();cp.locator('[data-action=finish-confirm]').click()
                panel.locator('[data-action=approval][data-cmd=approve]').wait_for();click('approval','[data-cmd=approve]')
                child.wait_for_function("document.querySelector('family-fitness-panel').profile.coins===10")
                assert cp.locator('[data-action=admin]').count()==0;child.close();checks+=['child rejection resubmission and approval']
                # Explicitly fail state requests until user clicks retry.
                page.evaluate("""async()=>{const p=document.querySelector('family-fitness-panel');p.realWS=p._hass.callWS;p._hass.callWS=async()=>{throw Error('Тест: зв’язок втрачено')};await p.refresh();}""")
                assert panel.locator('[data-action=refresh]').is_enabled()
                page.evaluate("()=>{const p=document.querySelector('family-fitness-panel');p._hass.callWS=p.realWS;}");click('refresh');wait('online&&!busy');assert panel.locator('[data-action=task-new]').is_enabled();checks+=['offline retry and unlocked controls']
                # First-load failure has a usable retry too, without waiting for a subscription.
                page.evaluate("""async()=>{const p=document.querySelector('family-fitness-panel');await p._unsubscribe?.();p.data=null;p.online=false;p.loadError='Тест першого запуску';p.render();}""")
                assert panel.locator('[data-action=refresh]').is_enabled();click('refresh');panel.locator('.profile-bar').wait_for();checks+=['first-load retry']
                click('tab','[data-tab=home]');click('scene','[data-scene=room]');click('tab','[data-tab=shop]');click('shop-filter');click('use','[data-item=pet_cat]');click('choose-slot','[data-slot=pet]');click('place-item');wait("profile.layout.room.pet==='pet_cat'")
                click('decorate');capture('pets-room.png')
                for width in [320,360,390,430,768,912,1366]:
                    page.set_viewport_size({'width':width,'height':900});assert not page.evaluate('document.documentElement.scrollWidth>innerWidth'),width
                    click('tab','[data-tab=shop]');click('shop-filter');assert not page.evaluate('document.documentElement.scrollWidth>innerWidth'),width;click('tab','[data-tab=home]')
                checks+=['room and pets shop at seven viewport widths']
                assert not errors,errors
                result={'origin':'http://ha.test:8129','secure_context':False,'console_errors':errors,'checks':checks,'passed':len(checks)}
                (out/'audit-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False));browser.close()
        finally:server.terminate();server.communicate(timeout=10)


if __name__=='__main__':main()
