"""Local preview using the REAL game engine; independent test data, no HA access.

Run: python tools/demo_server.py --port 8127 --data /path/to/demo-data.json
Requires aiohttp. Binds to loopback only. Never use this preview as authentication.
"""
import argparse
import importlib
import json
from pathlib import Path
import sys
import types
from uuid import uuid4

from aiohttp import web

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components" / "family_fitness"
namespace = types.ModuleType("fitness_preview")
namespace.__path__ = [str(PKG)]
sys.modules[namespace.__name__] = namespace
engine_mod = importlib.import_module("fitness_preview.engine")
manager_mod = importlib.import_module("fitness_preview.manager")
Actor, GameError = engine_mod.Actor, engine_mod.GameError

USERS = [{"id":"demo-parent","name":"Олександр · демо"},
         {"id":"demo-adult","name":"Дорослий 2 · демо"},
         {"id":"demo-child1","name":"Дитина 1 · демо"},
         {"id":"demo-child2","name":"Дитина 2 · демо"}]


class JsonStore:
    def __init__(self, path):
        self.path = Path(path)
    async def async_save(self, state):
        # Test fixture only. Production uses HA's atomic Store in an executor.
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        temp.replace(self.path)


async def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8127)
    parser.add_argument("--data",default="/tmp/family-fitness-preview.json")
    parser.add_argument("--empty-tasks",action="store_true")
    args=parser.parse_args()
    store=JsonStore(args.data)
    state=json.loads(store.path.read_text()) if store.path.exists() else None
    manager=manager_mod.GameManager(store,state)
    if state is None:
        parent=Actor("demo-parent",True)
        for index,user in enumerate(USERS):
            pid=(await manager.execute(parent,"profile_save",dict(name=user["name"].replace(" · демо",""),
                user_id=user["id"],role="parent" if index<2 else "member",avatar=index),uuid4().hex))["id"]
            if args.empty_tasks:continue
            for name,kind,target,unit in [("Ранкова розминка","timer",5,"хв"),
                                           ("Прогулянка на свіжому повітрі","check",1,"раз"),
                                           ("Мої активні підходи","count",3,"підходи")]:
                await manager.execute(parent,"task_save",dict(profile_id=pid,name=name,kind=kind,
                    target=target,unit=unit,approval=index>1,schedule="daily",reward=10),uuid4().hex)

    async def index(request):
        html='''<!doctype html><html lang="uk"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>Рух - ТЕХНіКА — локальний перегляд</title>
<style>body{margin:0;background:#20132f}.demo{font:12px system-ui;color:#fbe2ae;background:#32213d;padding:9px 16px;display:flex;justify-content:space-between;gap:10px;align-items:center}.demo select{background:#241831;color:#fff;border:1px solid #9a7ba6;border-radius:8px;padding:6px;max-width:48vw}</style>
<div class="demo"><span>ДЕМО · окремі тестові дані</span><select id="user" aria-label="Користувач демо"></select></div><family-fitness-panel></family-fitness-panel>
<script type="module">import '/family_fitness_static/family-fitness.js?v=__VERSION__';
const users=await fetch('/users').then(r=>r.json());const select=document.querySelector('#user');const initial=new URL(location).searchParams.get('user')||'demo-parent';
select.innerHTML=users.map(u=>`<option value="${u.id}" ${u.id===initial?'selected':''}>${u.name}</option>`).join('');
select.onchange=()=>location.href='/?user='+select.value;
const user=select.value;
const callWS=async payload=>{const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-Demo-User':user},body:JSON.stringify(payload)});const data=await r.json();if(!r.ok)throw new Error(data.message);return data;};
document.querySelector('family-fitness-panel').hass={user:{id:user},callWS,connection:{subscribeMessage:async callback=>{callback(await callWS({type:'family_fitness/state'}));const timer=setInterval(async()=>{try{callback(await callWS({type:'family_fitness/state'}));}catch{}},2500);return ()=>clearInterval(timer);}}};
</script></html>'''
        return web.Response(text=html.replace("__VERSION__",importlib.import_module("fitness_preview.const").VERSION),content_type="text/html")

    async def api(request):
        uid=request.headers.get("X-Demo-User","demo-parent")
        if uid not in {u["id"] for u in USERS}:
            raise web.HTTPForbidden()
        actor=Actor(uid,uid=="demo-parent")
        payload=await request.json()
        try:
            if payload["type"]=="family_fitness/users":
                if not actor.is_admin:raise GameError("Потрібен адміністратор.")
                return web.json_response(USERS)
            if payload["type"]=="family_fitness/action":
                result=await manager.execute(actor,payload["command"],payload["args"],payload["request_id"])
                return web.json_response({"result":result,"state":manager.snapshot(actor)})
            return web.json_response(manager.snapshot(actor))
        except GameError as err:
            return web.json_response({"message":str(err)},status=400)

    app=web.Application()
    app.router.add_get('/',index)
    app.router.add_get('/users',lambda request:web.json_response(USERS))
    app.router.add_post('/api',api)
    app.router.add_static('/family_fitness_static/',str(PKG/'frontend'))
    runner=web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner,"127.0.0.1",args.port).start()
    print(f"Preview: http://127.0.0.1:{args.port}",flush=True)
    import asyncio
    await asyncio.Event().wait()


if __name__=='__main__':
    import asyncio
    asyncio.run(main())
