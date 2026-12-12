"""Transactions, migration and permissions for the family workshop and free scenes."""
from copy import deepcopy
from datetime import timedelta
import math
import pytest
from test_game import Family, PARENT, CHILD, OTHER, MONDAY
from custom_components.family_fitness.engine import Engine, GameError


def family_args(ids, **extra):
    return dict(name='Присідання',kind='count',unit='підходів',schedule='daily',reward=10,
                members=[dict(profile_id=pid,target=3,repetitions=10-i) for i,pid in enumerate(ids)],**extra)


def scene_args(f,pid):
    p=f.engine.state['profiles'][pid]
    return dict(profile_id=pid,expected_revision=p['scene_revision'],objects=deepcopy(p['objects']),heroes=deepcopy(p['heroes']),finish=deepcopy(p['finish']))


@pytest.mark.asyncio
async def test_family_assignment_is_one_transaction_and_idempotent():
    f=Family();ids=[await f.profile(str(i),str(i)) for i in range(4)]
    before=f.engine.state['revision'];args=family_args(ids)
    result=await f.do('tasks_save_family',args,key='family')
    assert f.engine.state['revision']==before+1
    assert len(result['task_ids'])==4
    assert [f.engine.state['tasks'][tid]['repetitions'] for tid in result['task_ids']]==[10,9,8,7]
    assert await f.do('tasks_save_family',args,key='family')==result
    assert len(f.engine.state['tasks'])==4


@pytest.mark.asyncio
async def test_family_invalid_member_or_goal_saves_nothing():
    f=Family();a=await f.profile();b=await f.profile('Other','other')
    for args in [family_args([a,b]),family_args([a,'missing']),family_args([a,a])]:
        args['members'][-1]['target']=0
        before=deepcopy(f.engine.state)
        with pytest.raises(GameError):await f.do('tasks_save_family',args)
        assert f.engine.state==before


@pytest.mark.asyncio
async def test_family_edit_keeps_ids_and_frozen_run_terms():
    f=Family();a=await f.profile();b=await f.profile('Other','other')
    result=await f.do('tasks_save_family',family_args([a,b]));tid=result['task_ids'][0]
    await f.do('progress',dict(task_id=tid,delta=1),CHILD)
    args=family_args([a,b],group_id=result['group_id']);args['members'][0].update(target=4,repetitions=20)
    second=await f.do('tasks_save_family',args)
    assert result['task_ids']==second['task_ids']
    run=f.engine.state['runs'][tid+'@'+f.engine.day(f.now)]
    assert run['terms']['repetitions']==10 and run['terms']['target']==3 and run['progress']==1
    assert f.engine.state['tasks'][tid]['target']==4
    # Deselecting a member archives future assignment and retains history.
    await f.do('tasks_save_family',family_args([b],group_id=result['group_id']))
    assert not f.engine.state['tasks'][tid]['active'] and run['id'] in f.engine.state['runs']
    restored=await f.do('tasks_save_family',family_args([a,b],group_id=result['group_id']))
    assert restored['task_ids']==result['task_ids']


@pytest.mark.asyncio
async def test_family_source_reuses_existing_task_and_permissions():
    f=Family();a=await f.profile();b=await f.profile('Other','other');tid=await f.task(a)
    args=family_args([a,b],source_task_id=tid)
    with pytest.raises(GameError):await f.do('tasks_save_family',args,CHILD)
    out=await f.do('tasks_save_family',args)
    assert out['task_ids'][0]==tid and len(f.engine.state['tasks'])==2


@pytest.mark.asyncio
async def test_family_store_failure_is_atomic():
    f=Family();a=await f.profile();b=await f.profile('Other','other');before=deepcopy(f.engine.state);f.store.fail=True
    with pytest.raises(OSError):await f.do('tasks_save_family',family_args([a,b]))
    assert f.engine.state==before


@pytest.mark.asyncio
async def test_lifetime_ranking_survives_week_change_and_purchases():
    f=Family();a=await f.profile();b=await f.profile('Other','other');tid=await f.task(a,reward=20)
    await f.do('complete',dict(task_id=tid),CHILD);await f.do('buy',dict(profile_id=a,item_id='flowers'),CHILD)
    f.now+=timedelta(days=7)
    profiles=f.manager.snapshot(CHILD)['profiles'];p=next(p for p in profiles if p['id']==a)
    assert p['points']==20 and p['week_points']==0 and p['coins']==0 and p['rank']==1
    await f.do('revoke',dict(run_id=tid+'@2026-12-07',reason='correction'))
    assert all(p['points']==0 and p['rank']==1 for p in f.manager.snapshot(CHILD)['profiles'])


@pytest.mark.asyncio
async def test_legacy_layout_migration_is_additive_and_repeatable():
    f=Family();pid=await f.profile();tid=await f.task(pid);await f.do('complete',dict(task_id=tid),CHILD)
    state=deepcopy(f.engine.state);p=state['profiles'][pid]
    for key in ['objects','heroes','scene_revision']:p.pop(key)
    before=deepcopy(state);migrated=Engine(state);again=Engine(migrated.state)
    assert migrated.state==again.state and state==before
    assert migrated.state['ledger']==before['ledger'] and migrated.state['runs']==before['runs']
    assert migrated.state['profiles'][pid]['layout']==p['layout']
    assert set(migrated.state['profiles'][pid]['objects']['room'])==set(p['layout']['room'].values())


@pytest.mark.asyncio
async def test_scene_free_placement_reload_and_cross_scene_pet_move():
    f=Family();pid=await f.profile();args=scene_args(f,pid)
    args['objects']['room']['sofa_cream']={'x':52.3,'y':74.6}
    args['objects']['room']['pet_cat']={'x':64,'y':75}
    await f.do('scene_save',args,CHILD)
    args=scene_args(f,pid);args['objects']['room'].pop('pet_cat');args['objects']['island']['pet_cat']={'x':61,'y':72}
    await f.do('scene_save',args,CHILD)
    p=Engine(f.store.value).state['profiles'][pid]
    assert p['objects']['room']['sofa_cream']=={'x':52.3,'y':74.6}
    assert p['objects']['island']['pet_cat']=={'x':61,'y':72} and 'pet_cat' not in p['objects']['room']
    assert 'pet_cat' in p['inventory']


@pytest.mark.asyncio
@pytest.mark.parametrize('case',['unowned','duplicate','wrong_scene','outside','nan','wall_on_floor','child_other','conflict'])
async def test_scene_rejects_invalid_or_unauthorized_drafts(case):
    f=Family();pid=await f.profile();args=scene_args(f,pid);actor=CHILD
    if case=='unowned':args['objects']['room']['flowers']={'x':60,'y':74}
    elif case=='duplicate':
        args['objects']['room']['pet_cat']={'x':60,'y':74};args['objects']['island']['pet_cat']={'x':60,'y':74}
    elif case=='wrong_scene':args['objects']['room']['tree']={'x':60,'y':74}
    elif case=='outside':args['heroes']['room']={'x':0,'y':0}
    elif case=='nan':args['heroes']['room']={'x':math.nan,'y':74}
    elif case=='wall_on_floor':
        await f.do('adjust',dict(profile_id=pid,amount=40,reason='gift'));await f.do('buy',dict(profile_id=pid,item_id='painting'),CHILD)
        args['objects']['room']['painting']={'x':60,'y':74}
    elif case=='child_other':actor=OTHER
    elif case=='conflict':args['expected_revision']+=1
    before=deepcopy(f.engine.state)
    with pytest.raises(GameError):await f.do('scene_save',args,actor)
    assert f.engine.state==before


@pytest.mark.asyncio
async def test_scene_failed_store_and_stale_device_do_not_overwrite():
    f=Family();pid=await f.profile();args=scene_args(f,pid);before=deepcopy(f.engine.state);f.store.fail=True
    with pytest.raises(OSError):await f.do('scene_save',args,CHILD)
    assert f.engine.state==before
    f.store.fail=False
    await f.do('scene_save',args,CHILD)
    before=deepcopy(f.engine.state)
    with pytest.raises(GameError):await f.do('scene_save',args,CHILD)
    assert f.engine.state==before


@pytest.mark.asyncio
async def test_legacy_place_does_not_reset_other_free_positions():
    f=Family();pid=await f.profile();args=scene_args(f,pid);args['objects']['room']['sofa_cream']={'x':52,'y':75}
    await f.do('scene_save',args,CHILD)
    await f.do('place',dict(profile_id=pid,scene='island',slot='tree2',item_id='tree'),CHILD)
    assert f.engine.state['profiles'][pid]['objects']['room']['sofa_cream']=={'x':52,'y':75}


@pytest.mark.asyncio
async def test_sets_are_discrete_and_personal_edits_preserve_group():
    f=Family();pid=await f.profile();result=await f.do('tasks_save_family',family_args([pid]));tid=result['task_ids'][0]
    with pytest.raises(GameError):await f.do('progress',dict(task_id=tid,delta=.5),CHILD)
    original=deepcopy(f.engine.state['tasks'][tid]);original['target']=4
    await f.do('task_save',original)
    assert f.engine.state['tasks'][tid]['group_id']==result['group_id']
    assert f.engine.state['tasks'][tid]['repetitions']==10


@pytest.mark.asyncio
async def test_wall_placement_is_valid_on_wall_and_wallet_changes_do_not_conflict():
    f=Family();pid=await f.profile();args=scene_args(f,pid)
    await f.do('adjust',dict(profile_id=pid,amount=40,reason='gift'))
    await f.do('buy',dict(profile_id=pid,item_id='painting'),CHILD)
    args['objects']['room']['painting']={'x':65,'y':48}
    await f.do('scene_save',args,CHILD)
    assert f.engine.state['profiles'][pid]['objects']['room']['painting']=={'x':65,'y':48}
