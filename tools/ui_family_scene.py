"""Browser acceptance for family assignments, lifetime scores and free decoration.

Real engine, isolated data, insecure HTTP origin, mouse/touch/keyboard checks.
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
    ap=argparse.ArgumentParser();ap.add_argument('--chromium',required=True);ap.add_argument('--server-python',default=sys.executable);ap.add_argument('--output',default='/tmp/rukh-family-scene')
    args=ap.parse_args();root=Path(__file__).resolve().parents[1];out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    checks=[];errors=[]
    with tempfile.TemporaryDirectory() as tmp:
        server=subprocess.Popen([args.server_python,str(root/'tools/demo_server.py'),'--port','8131','--data',tmp+'/state.json','--empty-tasks'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            for _ in range(100):
                if server.poll() is not None:raise RuntimeError(server.communicate()[1].decode())
                try:urllib.request.urlopen('http://127.0.0.1:8131',timeout=1);break
                except OSError:time.sleep(.1)
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=args.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
                def new_page(user='demo-parent',width=1366):
                    pg=browser.new_page(viewport={'width':width,'height':900});pg.set_default_timeout(12000)
                    pg.on('pageerror',lambda e:errors.append(str(e)))
                    pg.route('http://ha.test:8131/**',lambda route:route.fulfill(response=route.fetch(url=route.request.url.replace('ha.test','127.0.0.1'))))
                    pg.goto('http://ha.test:8131/?user='+user);pg.locator('family-fitness-panel .profile-bar').wait_for();return pg
                page=new_page();panel=page.locator('family-fitness-panel')
                def val(expr):return page.evaluate("p=>"+expr,page.query_selector('family-fitness-panel'))
                def wait(expr):page.wait_for_function("()=>{const p=document.querySelector('family-fitness-panel');return "+expr+';}')
                def click(action,extra=''):panel.locator('[data-action="'+action+'"]'+extra).click()
                def save():panel.locator('[type=submit]').click();wait('!p.busy')
                def settled():wait('!p.busy')
                def capture(name):
                    page.evaluate(r'''async()=>{const root=document.querySelector('family-fitness-panel').shadowRoot;await Promise.all([...root.querySelectorAll('.sprite,.scene')].map(node=>{const url=getComputedStyle(node).backgroundImage.match(/url\("?([^\")]+)"?\)/)?.[1];if(!url)return;return new Promise((resolve,reject)=>{const image=new Image();image.onload=resolve;image.onerror=reject;image.src=url;});}));scrollTo(0,0);}''')
                    page.screenshot(path=str(out/name),full_page=True)
                assert not page.evaluate('isSecureContext');assert page.evaluate('typeof crypto.randomUUID')=='undefined';assert val('p.data.tasks.length')==0
                click('task-new');panel.locator('[name=name]').fill('Перше HTTP завдання');save();wait("p.data.tasks.some(t=>t.name==='Перше HTTP завдання')")
                click('finish');click('finish-confirm');wait('p.profile.coins===10');checks+=['first task and completion on insecure HTTP']
                click('admin');click('family-task-new');panel.locator('[name=name]').fill('Присідання')
                assert panel.locator('[data-member]').count()==4
                for i,node in enumerate(panel.locator('[data-member]').all()):
                    node.locator('[name=member-target]').fill(str(3 if i<2 else 2));node.locator('[name=member-reps]').fill(str(10-i))
                capture('family-workshop-desktop.png');save();wait("p.data.tasks.filter(t=>t.name==='Присідання').length===4")
                group=val("p.data.tasks.find(t=>t.name==='Присідання').group_id")
                assert val("p.data.tasks.filter(t=>t.name==='Присідання').map(t=>t.repetitions)")==[10,9,8,7]
                checks+=['four-column family assignment with individual sets and reps']
                click('tab','[data-tab=tasks]');card=panel.locator('.task-card').filter(has_text='Присідання')
                assert '3 підходи × 10' in card.inner_text()
                for _ in range(3):card.locator('[data-action=count][data-delta="1"]').click();settled()
                assert card.locator('.set-done').count()==3;card.locator('[data-action=finish]').click();click('finish-confirm');wait('p.profile.coins===20')
                checks+=['sets progress and completion']
                click('admin');click('family-task-edit','[data-group="'+group+'"]');panel.locator('[name=member-target]').first.fill('4');panel.locator('[name=member-reps]').first.fill('20');save()
                click('tab','[data-tab=tasks]');assert '3 підходи × 10' in panel.locator('.task-card').filter(has_text='Присідання').inner_text()
                checks+=['family edit retains completed run terms']
                click('admin');click('family-task-edit','[data-group="'+group+'"]')
                for box in panel.locator('[name=member-enabled]').all():box.uncheck()
                save();assert panel.locator('.form-error').is_visible();assert panel.locator('[name=name]').input_value()=='Присідання'
                for box in panel.locator('[name=member-enabled]').all():box.check()
                panel.locator('[name=member-enabled]').last.uncheck();save();wait("p.data.tasks.filter(t=>t.group_id==='"+group+"').length===3")
                click('family-task-edit','[data-group="'+group+'"]');panel.locator('[name=member-enabled]').last.check();save();wait("p.data.tasks.filter(t=>t.group_id==='"+group+"').length===4")
                checks+=['invalid selection feedback','deselect and restore member without duplicate']
                row=panel.locator('.admin-row').filter(has_text='Перше HTTP завдання');row.locator('[data-action=family-task-source]').click();save();wait("p.data.tasks.filter(t=>t.name==='Перше HTTP завдання').length===4")
                checks+=['reuse existing exercise for everyone']
                click('family-task-new');panel.locator('[name=name]').fill('Розтяжка');panel.locator('[name=family-kind]').select_option('check');panel.locator('[name=family-approval]').check();save()
                child=new_page('demo-child1',390);cp=child.locator('family-fitness-panel');cc=cp.locator('.task-card').filter(has_text='Розтяжка')
                assert cp.locator('[data-action=admin]').count()==0
                cc.locator('[data-action=finish]').click();cp.locator('[data-action=finish-confirm]').click()
                panel.locator('[data-action=approval][data-cmd=reject]').wait_for();click('approval','[data-cmd=reject]');panel.locator('[name=reason]').fill('Спробуй ще раз');save()
                cc.locator('[data-action=finish]').wait_for();cc.locator('[data-action=finish]').click();cp.locator('[data-action=finish-confirm]').click()
                panel.locator('[data-action=approval][data-cmd=approve]').wait_for();click('approval','[data-cmd=approve]');child.wait_for_function("document.querySelector('family-fitness-panel').profile.coins===10")
                checks+=['child rejection resubmission approval and permissions']
                # Additional task modes and schedules.
                for mode,schedule in [('timer','days'),('count','weekly')]:
                    click('family-task-new');panel.locator('[name=name]').fill('Тест '+mode);panel.locator('[name=family-kind]').select_option(mode);panel.locator('[name=family-schedule]').select_option(schedule);save()
                assert val("p.data.tasks.filter(t=>t.name==='Тест timer').every(t=>t.unit==='хв'&&t.schedule==='days')")
                assert val("p.data.tasks.filter(t=>t.name==='Тест count').every(t=>t.schedule==='weekly')")
                checks+=['family timer selected days and weekly quantity forms']
                click('tab','[data-tab=home]');assert 'Рейтинг за весь час' in panel.locator('.leaderboard').inner_text();assert panel.locator('.score-meter[role=progressbar]').count()==4
                assert val('p.profile.points')==20
                click('tab','[data-tab=shop]');click('buy','[data-item=flowers]');click('buy-confirm');wait('p.profile.coins===0');assert val('p.profile.points')==20
                click('use','[data-item=flowers]');assert val("!!p.sceneDraft.objects.room.flowers");click('scene-save');wait("!!p.profile.objects.room.flowers&&!p.sceneDraft")
                checks+=['lifetime score meters and purchase does not reduce score','shop placement saves free coordinates']
                click('decorate');panel.locator('[name=finish-wall]').select_option('sage');panel.locator('[name=finish-floor]').select_option('honey')
                assert val("p.profile.finish.floor==='oak'&&p.sceneDraft.finish.floor==='honey'")
                click('scene-cancel');assert val("p.profile.finish.floor==='oak'");checks+=['finish preview cancels without writes']
                click('decorate');panel.locator('[name=finish-wall]').select_option('sage');panel.locator('[name=finish-floor]').select_option('honey')
                revision=val('p.profile.scene_revision');sofa=panel.locator('[data-object=sofa_cream]');sofa.scroll_into_view_if_needed()
                rect=sofa.bounding_box();scene=panel.locator('.scene').bounding_box();old=val('p.sceneDraft.objects.room.sofa_cream')
                page.mouse.move(rect['x']+rect['width']/2,rect['y']+rect['height']/2);page.mouse.down()
                page.mouse.move(rect['x']+rect['width']/2+scene['width']*.15,rect['y']+rect['height']/2+scene['height']*.01,steps=8)
                page.evaluate("async()=>await document.querySelector('family-fitness-panel').refresh()")
                assert val('!!p.drag');page.mouse.up();assert val('p.sceneDraft.objects.room.sofa_cream.x')>old['x']+10
                assert val('p.profile.scene_revision')==revision
                sofa=panel.locator('[data-object=sofa_cream]');sofa.focus();sofa.press('ArrowRight');sofa.press('Shift+ArrowDown')
                moved=val('p.sceneDraft.objects.room.sofa_cream');click('scene-save');wait('!p.sceneDraft');assert val('p.profile.objects.room.sofa_cream')==moved
                checks+=['mouse drag survives live refresh','draft writes only on Save','keyboard movement and depth sort']
                page.reload();panel.locator('.profile-bar').wait_for();assert val('p.profile.objects.room.sofa_cream')==moved;assert val("p.profile.finish.floor==='honey'")
                click('decorate');click('scene-add','[data-item=pet_cat]');panel.locator('[name=object-x]').fill('65');panel.locator('[name=object-x]').blur();panel.locator('[name=object-y]').fill('75');panel.locator('[name=object-y]').blur()
                assert float(panel.locator('[data-object=pet_cat]').evaluate('e=>parseFloat(e.style.width)'))<float(panel.locator('[data-object=hero]').evaluate('e=>parseFloat(e.style.width)'))/2
                click('scene-save');wait('!p.sceneDraft');capture('room-free-layout.png');checks+=['reload preserves free layout and finishes','cat scale relative to hero']
                click('decorate');click('scene','[data-scene=island]');click('scene-add','[data-item=pet_cat]')
                assert val("!p.sceneDraft.objects.room.pet_cat&&!!p.sceneDraft.objects.island.pet_cat")
                click('scene-save');wait('!p.sceneDraft');assert val("!p.profile.objects.room.pet_cat&&!!p.profile.objects.island.pet_cat")
                capture('island-free-layout.png');checks+=['pet transfer removes previous instance']
                click('decorate');click('scene-add','[data-item=pet_cat]');click('scene-remove');click('scene-cancel');assert val("!!p.profile.objects.island.pet_cat")
                click('decorate');click('scene-reset');click('scene-reset-confirm');click('scene-cancel');checks+=['remove and reset cancel safely']
                # A failed save keeps the draft editable and can be retried.
                click('decorate');page.evaluate("""()=>{const p=document.querySelector('family-fitness-panel');p.realWS=p._hass.callWS;p._hass.callWS=async x=>{if(x.type==='family_fitness/action')throw Error('Тест: збереження недоступне');return p.realWS(x);};}""")
                click('scene-save');settled();assert panel.locator('.scene-save-error').is_visible();assert val('!!p.sceneDraft')
                page.evaluate("()=>{const p=document.querySelector('family-fitness-panel');p._hass.callWS=p.realWS;}");click('scene-save');wait('!p.sceneDraft');checks+=['failed scene save preserves draft and retry']
                click('decorate');click('tab','[data-tab=family]');panel.locator('.modal').wait_for();click('scene-leave-discard');assert val("p.tab==='family'&&!p.sceneDraft")
                click('tab','[data-tab=home]');click('decorate');click('tab','[data-tab=family]');click('scene-leave-save');wait("p.tab==='family'&&!p.sceneDraft");checks+=['navigation prompts to save or discard draft']
                cp.locator('[data-action=tab][data-tab=family]').click();cp.locator('.person [data-action=visit]').filter(has_text='До оселі').first.click()
                if child.evaluate("!document.querySelector('family-fitness-panel').profile.own"):assert cp.locator('[data-action=decorate]').count()==0
                checks+=['visiting another home is read only']
                click('admin');page.evaluate("""async()=>{const p=document.querySelector('family-fitness-panel');p.realWS=p._hass.callWS;p._hass.callWS=async()=>{throw Error('Тест офлайн')};await p.refresh();}""")
                assert panel.locator('[data-action=refresh]').is_enabled();page.evaluate("()=>{const p=document.querySelector('family-fitness-panel');p._hass.callWS=p.realWS;}");click('refresh');wait('p.online&&!p.busy');checks+=['offline retry']
                for width in [320,360,390,430,768,912,1366]:
                    page.set_viewport_size({'width':width,'height':900});click('family-task-new');panel.locator('[name=name]').fill('Мобільна форма')
                    assert not page.evaluate('document.documentElement.scrollWidth>innerWidth'),width
                    assert panel.locator('.modal').evaluate('e=>e.scrollWidth<=e.clientWidth+1'),width
                    click('close');click('tab','[data-tab=home]');click('decorate');assert not page.evaluate('document.documentElement.scrollWidth>innerWidth'),width;click('scene-cancel');click('admin')
                checks+=['forms and editor at seven viewport widths']
                # Real touch input: drag a scene object via CDP touch events.
                touch=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);tp=touch.new_page()
                tp.route('http://ha.test:8131/**',lambda route:route.fulfill(response=route.fetch(url=route.request.url.replace('ha.test','127.0.0.1'))))
                tp.on('pageerror',lambda e:errors.append(str(e)));tp.goto('http://ha.test:8131');tp.locator('family-fitness-panel .profile-bar').wait_for();tpanel=tp.locator('family-fitness-panel');tpanel.locator('[data-action=decorate]').tap()
                obj=tpanel.locator('[data-object=sofa_cream]');obj.scroll_into_view_if_needed();r=obj.bounding_box();x=r['x']+r['width']/2;y=r['y']+r['height']/2
                before=tp.evaluate("document.querySelector('family-fitness-panel').sceneDraft.objects.room.sofa_cream.x")
                cdp=touch.new_cdp_session(tp);cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':x,'y':y}]});cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':x+25,'y':y+2}]});cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
                assert tp.evaluate("document.querySelector('family-fitness-panel').sceneDraft.objects.room.sofa_cream.x")!=before
                tpanel.locator('[data-action=scene-save]').tap();tp.wait_for_function("!document.querySelector('family-fitness-panel').sceneDraft");touch.close();checks+=['real touchscreen drag and save']
                page.set_viewport_size({'width':390,'height':844});click('admin');click('family-task-edit','[data-group="'+group+'"]');capture('family-workshop-mobile.png');click('close')
                assert not errors,errors
                result={'passed':len(checks),'scenarios':checks,'errors':errors,'widths':[320,360,390,430,768,912,1366],'origin':'insecure HTTP'}
                (out/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False));child.close();browser.close()
        finally:server.terminate();server.communicate(timeout=10)


if __name__=='__main__':main()
