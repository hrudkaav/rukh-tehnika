"""Exercise the integration against an actual Home Assistant Core runtime."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
from uuid import uuid4
from unittest.mock import AsyncMock, patch

import aiohttp
from homeassistant import loader
from homeassistant.auth import auth_manager_from_config
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
from homeassistant.config_entries import ConfigEntries
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component


async def main():
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root))
    config_dir=Path(tempfile.mkdtemp(prefix="family-ha-test-"))
    (config_dir/'custom_components').symlink_to(root/'custom_components',target_is_directory=True)
    hass=HomeAssistant(str(config_dir))
    await hass.config.async_set_time_zone('Europe/Kyiv')
    hass.auth=await auth_manager_from_config(hass,[{"type":"homeassistant"}],[])
    hass.config_entries=ConfigEntries(hass,{})
    loader.async_setup(hass)
    parent=await hass.auth.async_create_user('Test Parent',group_ids=[GROUP_ID_ADMIN])
    child=await hass.auth.async_create_user('Test Child',group_ids=[GROUP_ID_USER])
    token=await hass.auth.async_create_refresh_token(parent,client_id='http://localhost/')
    access=hass.auth.async_create_access_token(token)
    child_token=await hass.auth.async_create_refresh_token(child,client_id='http://localhost/')
    child_access=hass.auth.async_create_access_token(child_token)
    cfg={'http':{'server_host':'127.0.0.1','server_port':8128}}
    try:
        # The test container cannot enumerate host network adapters. Only that
        # OS-specific discovery is substituted; HTTP, auth, WS, loader and Store
        # below are real HA components.
        with patch('homeassistant.components.http.async_get_source_ip', AsyncMock(return_value='127.0.0.1')):
            assert await async_setup_component(hass,'family_fitness',cfg)
        result=await hass.config_entries.flow.async_init('family_fitness',context={'source':'user','user_id':parent.id})
        assert result['type']=='form',result
        result=await hass.config_entries.flow.async_configure(result['flow_id'],{'parent_name':'Олександр','members':'Дорослий 2, Дитина 1, Дитина 2'})
        assert result['type']=='create_entry',result
        await hass.async_block_till_done()
        from custom_components.family_fitness.const import DOMAIN
        from custom_components.family_fitness.engine import Actor
        assert DOMAIN in hass.data and 'manager' in hass.data[DOMAIN],result
        await hass.async_start()
        async with aiohttp.ClientSession() as session:
            async def connect(access):
                ws=await session.ws_connect('http://127.0.0.1:8128/api/websocket')
                assert (await ws.receive_json())['type']=='auth_required'
                await ws.send_json({'type':'auth','access_token':access})
                assert (await ws.receive_json())['type']=='auth_ok'
                return ws
            ws=await connect(access)
            index=0
            async def call(payload):
                nonlocal index
                index+=1
                await ws.send_json({'id':index,**payload})
                while True:
                    message=await ws.receive_json()
                    if message.get('id')==index and message.get('type')=='result':
                        assert message['success'],message
                        return message['result']
            snap=await call({'type':'family_fitness/state'})
            assert len(snap['profiles'])==4 and any(p['own'] for p in snap['profiles'])
            own=next(p for p in snap['profiles'] if p['own'])
            other=next(p for p in snap['profiles'] if not p['own'])
            async def action(command,args):
                return await call({'type':'family_fitness/action','command':command,'args':args,'request_id':uuid4().hex})
            response=await action('task_save',dict(profile_id=own['id'],name='Тестове заняття',kind='check',reward=20))
            tid=response['result']['id']
            response=await action('complete',{'task_id':tid})
            assert next(p for p in response['state']['profiles'] if p['own'])['coins']==20
            await action('buy',{'profile_id':own['id'],'item_id':'flowers'})
            await action('place',{'profile_id':own['id'],'scene':'room','slot':'decor','item_id':'flowers'})
            await action('profile_save',dict(id=other['id'],name=other['name'],avatar=other['avatar'],user_id=child.id,role='member'))
            child_ws=await connect(child_access)
            await child_ws.send_json({'id':1,'type':'family_fitness/action','command':'adjust',
                'args':{'profile_id':own['id'],'amount':100,'reason':'forbidden'},'request_id':'forbidden'})
            denied=await child_ws.receive_json()
            assert not denied['success'],denied
            await child_ws.send_json({'id':2,'type':'family_fitness/users'})
            denied=await child_ws.receive_json()
            assert not denied['success'],denied
            await child_ws.close()
            await ws.send_json({'id':1000,'type':'family_fitness/subscribe'})
            ack=await ws.receive_json();event=await ws.receive_json()
            assert ack['success'] and event['type']=='event'
            assert hass.data[DOMAIN]['manager'].listeners
            await ws.close()
            await asyncio.sleep(.1)
            assert not hass.data[DOMAIN]['manager'].listeners
            async with session.get('http://127.0.0.1:8128/family_fitness_static/family-fitness.js') as response:
                assert response.status==200 and 'family-fitness-panel' in await response.text()
            # New family and free-scene commands over HA's authenticated websocket.
            ws=await connect(access)
            family=await call({'type':'family_fitness/action','command':'tasks_save_family',
                'args':{'name':'Family sets','kind':'count','schedule':'daily','unit':'підходів','reward':10,
                        'members':[{'profile_id':own['id'],'target':3,'repetitions':10},
                                   {'profile_id':other['id'],'target':2,'repetitions':6}]},'request_id':uuid4().hex})
            assert len(family['result']['task_ids'])==2
            current=next(p for p in family['state']['profiles'] if p['id']==own['id'])
            current['objects']['room']['flowers']={'x':72,'y':75}
            scene=await call({'type':'family_fitness/action','command':'scene_save',
                'args':{'profile_id':own['id'],'expected_revision':current['scene_revision'],
                        'objects':current['objects'],'heroes':current['heroes'],
                        'finish':{'wall':'sage','floor':'honey'}},'request_id':uuid4().hex})
            assert scene['result']['scene_revision']==current['scene_revision']+1
            await ws.close()
            for module in ['scene-editor.js','family-workshop.js']:
                async with session.get('http://127.0.0.1:8128/family_fitness_static/'+module) as response:
                    assert response.status==200 and 'export const' in await response.text()
            entry=result['result']
            assert await hass.config_entries.async_reload(entry.entry_id)
            snap=hass.data[DOMAIN]['manager'].snapshot(Actor(parent.id,True))
            own=next(p for p in snap['profiles'] if p['own'])
            assert own['coins']==0 and own['xp']==20 and own['layout']['room']['decor']=='flowers'
            assert own['objects']['room']['flowers']=={'x':72,'y':75} and own['finish']['floor']=='honey'
            assert len([t for t in snap['tasks'] if t.get('group_id')])==2
            print(json.dumps({'family_assignment':'passed','free_scene_persistence':'passed','runtime':'Home Assistant 2024.12.5','config_flow':'passed','authenticated_websocket':'passed',
                'permission_denial':'passed','subscription_cleanup':'passed','static_assets':'passed',
                'store_reload':'passed','profiles':len(snap['profiles'])},ensure_ascii=False))
    finally:
        await hass.async_stop()


if __name__=='__main__':
    asyncio.run(main())
