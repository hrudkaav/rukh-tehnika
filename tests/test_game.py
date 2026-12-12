"""Behavioral regression tests for game economy, permissions and time boundaries."""
import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from uuid import uuid4
import pytest
from custom_components.family_fitness.engine import Actor, Engine, GameError
from custom_components.family_fitness.manager import GameManager

PARENT = Actor("parent", True)
CHILD = Actor("child")
OTHER = Actor("other")
MONDAY = datetime(2026, 12, 7, 10, tzinfo=timezone.utc)


class MemoryStore:
    def __init__(self):
        self.value = None
        self.fail = False
    async def async_save(self, value):
        await asyncio.sleep(0)
        if self.fail:
            raise OSError("disk full")
        self.value = json.loads(json.dumps(value))


class Family:
    def __init__(self):
        self.now = MONDAY
        self.store = MemoryStore()
        self.manager = GameManager(self.store, clock=lambda: self.now)
    async def do(self, command, args, actor=PARENT, key=None):
        return await self.manager.execute(actor, command, args, key or uuid4().hex)
    @property
    def engine(self):
        return self.manager.engine
    async def profile(self, name="Дитина", uid="child", role="member"):
        return (await self.do("profile_save", {"name": name, "user_id": uid, "role": role}))["id"]
    async def task(self, pid, **overrides):
        a = dict(profile_id=pid, name="Моє завдання", kind="check", target=1,
                 schedule="daily", reward=10, unit="разів")
        a.update(overrides)
        return (await self.do("task_save", a))["id"]


@pytest.fixture
def f():
    return Family()


@pytest.mark.asyncio
async def test_complete_credit_and_duplicate_click(f):
    pid=await f.profile();tid=await f.task(pid)
    first=await f.do("complete", {"task_id":tid}, CHILD, "same")
    assert first["reward"]==10
    assert await f.do("complete", {"task_id":tid}, CHILD, "same")==first
    with pytest.raises(GameError):
        await f.do("complete", {"task_id":tid}, CHILD)
    assert f.engine.totals(pid)==dict(coins=10,xp=10,points=10)


@pytest.mark.asyncio
async def test_concurrent_devices_only_credit_once(f):
    pid=await f.profile();tid=await f.task(pid)
    results=await asyncio.gather(*(f.do("complete", {"task_id":tid}, CHILD) for _ in range(12)),return_exceptions=True)
    assert sum(isinstance(r,dict) for r in results)==1
    assert f.engine.totals(pid)["coins"]==10


@pytest.mark.asyncio
async def test_failed_save_never_publishes_mutation(f):
    pid=await f.profile();tid=await f.task(pid)
    before=deepcopy(f.engine.state)
    f.store.fail=True
    with pytest.raises(OSError):
        await f.do("complete", {"task_id":tid}, CHILD)
    assert f.engine.state==before
    f.store.fail=False
    await f.do("complete", {"task_id":tid}, CHILD)
    assert f.engine.totals(pid)["coins"]==10


@pytest.mark.asyncio
async def test_member_cannot_modify_another_profile_or_admin_data(f):
    pid=await f.profile();other=await f.profile("Інша","other");tid=await f.task(other)
    for cmd,args in [("complete",dict(task_id=tid)),("buy",dict(profile_id=other,item_id="flowers")),
                     ("place",dict(profile_id=other,scene="room",slot="left",item_id="lamp")),
                     ("adjust",dict(profile_id=pid,amount=1,reason="test")),
                     ("profile_save",dict(id=pid,name="Чужий")),
                     ("task_save",dict(profile_id=pid,name="Зміна",kind="check"))]:
        with pytest.raises(GameError):await f.do(cmd,args,CHILD)


@pytest.mark.asyncio
async def test_nonadmin_parent_cannot_grant_parent_role(f):
    pid=await f.profile("Батько","dad","parent")
    with pytest.raises(GameError):
        await f.do("profile_save",dict(name="Підвищення",role="parent"),Actor("dad"))
    await f.do("profile_save",dict(id=pid,name="Нове ім’я"),Actor("dad"))
    assert f.engine.profile(pid)["role"]=="parent"


@pytest.mark.asyncio
async def test_duplicate_user_binding_rejected(f):
    await f.profile()
    with pytest.raises(GameError):await f.profile("Ще одна")


@pytest.mark.asyncio
async def test_snapshot_hides_bindings_and_private_task_data(f):
    pid=await f.profile();other=await f.profile("Інша","other")
    await f.task(pid);await f.task(other)
    snap=f.manager.snapshot(CHILD)
    assert len(snap["profiles"])==2
    assert all("user_id" not in p for p in snap["profiles"])
    assert {t["profile_id"] for t in snap["tasks"]}=={pid}
    assert f.manager.snapshot(Actor("kiosk"))["tasks"]==[]


@pytest.mark.asyncio
async def test_timer_survives_reload_and_pause(f):
    pid=await f.profile();tid=await f.task(pid,kind="timer",target=2)
    await f.do("start",dict(task_id=tid),CHILD)
    f.now+=timedelta(seconds=60)
    await f.do("pause",dict(task_id=tid),CHILD)
    f.now+=timedelta(hours=1)
    f.manager=GameManager(f.store,f.store.value,clock=lambda:f.now)
    await f.do("start",dict(task_id=tid),CHILD)
    with pytest.raises(GameError):await f.do("complete",dict(task_id=tid),CHILD)
    f.now+=timedelta(seconds=60)
    await f.do("complete",dict(task_id=tid),CHILD)
    assert f.engine.totals(pid)["xp"]==10


@pytest.mark.asyncio
async def test_only_one_active_timer(f):
    pid=await f.profile();a=await f.task(pid,kind="timer");b=await f.task(pid,kind="timer")
    await f.do("start",dict(task_id=a),CHILD)
    with pytest.raises(GameError):await f.do("start",dict(task_id=b),CHILD)
    await f.do("pause",dict(task_id=a),CHILD)
    await f.do("start",dict(task_id=b),CHILD)


@pytest.mark.asyncio
async def test_count_requires_target_and_rejects_nan(f):
    pid=await f.profile();tid=await f.task(pid,kind="count",target=3)
    await f.do("progress",dict(task_id=tid,delta=2),CHILD)
    with pytest.raises(GameError):await f.do("complete",dict(task_id=tid),CHILD)
    for bad in [float('nan'),float('inf'),True,"3"]:
        with pytest.raises(GameError):await f.do("progress",dict(task_id=tid,delta=bad),CHILD)
    await f.do("progress",dict(task_id=tid,delta=1),CHILD)
    await f.do("complete",dict(task_id=tid),CHILD)


@pytest.mark.asyncio
async def test_approval_and_rejection(f):
    pid=await f.profile();tid=await f.task(pid,approval=True)
    result=await f.do("complete",dict(task_id=tid),CHILD)
    assert result["pending"] and f.engine.totals(pid)["coins"]==0
    rid=f"{tid}@{f.engine.day(f.now)}"
    with pytest.raises(GameError):await f.do("approve",dict(run_id=rid),CHILD)
    await f.do("reject",dict(run_id=rid,reason="Спробуй ще"))
    await f.do("complete",dict(task_id=tid),CHILD)
    await f.do("approve",dict(run_id=rid))
    await f.do("approve",dict(run_id=rid))
    assert f.engine.totals(pid)["coins"]==10


@pytest.mark.asyncio
async def test_weekly_target_bonus_and_no_extra_completions(f):
    pid=await f.profile();tid=await f.task(pid,schedule="weekly",weekly_goal=2)
    await f.do("complete",dict(task_id=tid),CHILD)
    f.now+=timedelta(days=1)
    await f.do("complete",dict(task_id=tid),CHILD)
    assert f.engine.totals(pid)==dict(coins=40,xp=40,points=40)
    f.now+=timedelta(days=1)
    with pytest.raises(GameError):await f.do("complete",dict(task_id=tid),CHILD)


@pytest.mark.asyncio
async def test_revoke_weekly_bonus_and_allow_reearn(f):
    pid=await f.profile();tid=await f.task(pid,schedule="weekly",weekly_goal=1)
    await f.do("complete",dict(task_id=tid),CHILD)
    rid=f"{tid}@{f.engine.day(f.now)}"
    await f.do("revoke",dict(run_id=rid,reason="Помилка"))
    assert f.engine.totals(pid)==dict(coins=0,xp=0,points=0)
    await f.do("complete",dict(task_id=tid),CHILD)
    assert f.engine.totals(pid)==dict(coins=30,xp=30,points=30)


@pytest.mark.asyncio
async def test_daily_cap_and_coins_independent(f):
    pid=await f.profile()
    for _ in range(5):
        tid=await f.task(pid);await f.do("complete",dict(task_id=tid),CHILD)
    assert f.engine.totals(pid)==dict(coins=50,xp=50,points=30)


@pytest.mark.asyncio
async def test_buy_concurrent_and_inventory_placement(f):
    pid=await f.profile()
    await f.do("adjust",dict(profile_id=pid,amount=40,reason="Подарунок"))
    await asyncio.gather(*(f.do("buy",dict(profile_id=pid,item_id="flowers"),CHILD) for _ in range(5)))
    assert f.engine.totals(pid)==dict(coins=20,xp=0,points=0)
    await f.do("place",dict(profile_id=pid,scene="room",slot="decor",item_id="flowers"),CHILD)
    await f.do("place",dict(profile_id=pid,scene="room",slot="extra",item_id="flowers"),CHILD)
    assert f.engine.profile(pid)["layout"]["room"].get("decor") is None
    assert f.engine.profile(pid)["layout"]["room"]["extra"]=="flowers"
    await f.do("place",dict(profile_id=pid,scene="room",slot="extra",item_id=None),CHILD)
    assert "flowers" in f.engine.profile(pid)["inventory"]


@pytest.mark.asyncio
async def test_insufficient_balance_level_and_incompatible_slot(f):
    pid=await f.profile()
    with pytest.raises(GameError):await f.do("buy",dict(profile_id=pid,item_id="flowers"),CHILD)
    await f.do("adjust",dict(profile_id=pid,amount=1000,reason="Подарунок"))
    with pytest.raises(GameError):await f.do("buy",dict(profile_id=pid,item_id="gym"),CHILD)
    with pytest.raises(GameError):await f.do("place",dict(profile_id=pid,scene="room",slot="sofa",item_id="tree"),CHILD)
    with pytest.raises(GameError):await f.do("place",dict(profile_id=pid,scene="room",slot="wall",item_id="painting"),CHILD)


@pytest.mark.asyncio
async def test_correction_after_purchase_tracks_debt(f):
    pid=await f.profile();tid=await f.task(pid,reward=20)
    await f.do("complete",dict(task_id=tid),CHILD)
    await f.do("buy",dict(profile_id=pid,item_id="flowers"),CHILD)
    await f.do("revoke",dict(run_id=f"{tid}@{f.engine.day(f.now)}",reason="Помилка"))
    assert f.engine.totals(pid)==dict(coins=-20,xp=0,points=0)
    assert "flowers" in f.engine.profile(pid)["inventory"]


@pytest.mark.asyncio
async def test_late_approval_belongs_to_original_week(f):
    pid=await f.profile();tid=await f.task(pid,approval=True)
    await f.do("complete",dict(task_id=tid),CHILD)
    rid=f"{tid}@{f.engine.day(f.now)}"
    old_week=f.engine.week(f.now)
    f.now+=timedelta(days=7)
    await f.do("approve",dict(run_id=rid))
    assert f.engine.totals(pid,old_week)["points"]==10
    assert f.engine.totals(pid,f.engine.week(f.now))["points"]==0


@pytest.mark.asyncio
async def test_expired_timer_requires_parent(f):
    pid=await f.profile();tid=await f.task(pid,kind="timer",target=1)
    await f.do("start",dict(task_id=tid),CHILD)
    rid=f"{tid}@{f.engine.day(f.now)}"
    f.now+=timedelta(days=1)
    with pytest.raises(GameError):await f.do("complete",dict(run_id=rid),CHILD)
    await f.do("complete",dict(run_id=rid))
    assert f.engine.totals(pid)["coins"]==10


@pytest.mark.asyncio
async def test_day_boundaries_dst_and_schedule(f):
    pid=await f.profile();tid=await f.task(pid,schedule="days",days=[0])
    f.now=datetime(2026,12,6,22,1,tzinfo=timezone.utc) # Monday Kyiv
    await f.do("complete",dict(task_id=tid),CHILD)
    f.now+=timedelta(days=1)
    with pytest.raises(GameError):await f.do("complete",dict(task_id=tid),CHILD)
    engine=f.engine
    for at in [datetime(2026,3,29,0,30,tzinfo=timezone.utc),datetime(2026,3,29,2,30,tzinfo=timezone.utc),
               datetime(2026,10,25,0,30,tzinfo=timezone.utc),datetime(2026,10,25,2,30,tzinfo=timezone.utc)]:
        assert engine.day(at)==at.date().isoformat()


@pytest.mark.asyncio
async def test_skip_reopen_and_archiving_preserves_earnings(f):
    pid=await f.profile();tid=await f.task(pid)
    await f.do("skip",dict(task_id=tid,reason="Відпочинок"),CHILD)
    assert f.engine.totals(pid)["coins"]==0
    await f.do("reopen",dict(task_id=tid),CHILD)
    await f.do("complete",dict(task_id=tid),CHILD)
    await f.do("task_archive",dict(task_id=tid))
    assert f.engine.totals(pid)["coins"]==10


@pytest.mark.asyncio
async def test_task_edits_do_not_change_inflight_terms(f):
    pid=await f.profile();tid=await f.task(pid,kind="timer",target=2)
    await f.do("start",dict(task_id=tid),CHILD)
    await f.task(pid,id=tid,kind="timer",target=1,reward=999)
    f.now+=timedelta(minutes=1)
    with pytest.raises(GameError):await f.do("complete",dict(task_id=tid),CHILD)
    f.now+=timedelta(minutes=1)
    await f.do("complete",dict(task_id=tid),CHILD)
    assert f.engine.totals(pid)["coins"]==10


@pytest.mark.asyncio
async def test_weekly_terms_frozen_until_new_week(f):
    pid=await f.profile();tid=await f.task(pid,schedule="weekly",weekly_goal=2)
    await f.do("complete",dict(task_id=tid),CHILD)
    await f.task(pid,id=tid,schedule="weekly",weekly_goal=1,reward=999)
    f.now+=timedelta(days=1)
    await f.do("complete",dict(task_id=tid),CHILD)
    assert f.engine.totals(pid)["coins"]==40


@pytest.mark.asyncio
async def test_reload_backup_and_rename_preserve_scene(f):
    pid=await f.profile();tid=await f.task(pid,reward=20)
    await f.do("complete",dict(task_id=tid),CHILD)
    await f.do("buy",dict(profile_id=pid,item_id="flowers"),CHILD)
    await f.do("place",dict(profile_id=pid,scene="room",slot="decor",item_id="flowers"),CHILD)
    await f.do("profile_save",dict(id=pid,name="Нове ім’я"))
    restored=GameManager(MemoryStore(),json.loads(json.dumps(f.store.value)),clock=lambda:f.now)
    assert restored.snapshot(CHILD)==f.manager.snapshot(CHILD)


@pytest.mark.asyncio
async def test_rank_ties_and_new_week(f):
    a=await f.profile();b=await f.profile("Інша","other")
    t=await f.task(a);u=await f.task(b)
    await f.do("complete",dict(task_id=t),CHILD);await f.do("complete",dict(task_id=u),OTHER)
    assert [p["rank"] for p in f.manager.snapshot(CHILD)["profiles"]]==[1,1]
    f.now+=timedelta(days=7)
    assert all(p["points"]==10 and p["week_points"]==0 and p["xp"]==10 for p in f.manager.snapshot(CHILD)["profiles"])


@pytest.mark.asyncio
async def test_reused_request_id_with_different_payload_rejected(f):
    pid=await f.profile()
    await f.do("adjust",dict(profile_id=pid,amount=10,reason="Подарунок"),key="reuse")
    with pytest.raises(GameError):await f.do("adjust",dict(profile_id=pid,amount=20,reason="Подарунок"),key="reuse")


def test_unknown_schema_is_not_silently_reset():
    with pytest.raises(GameError):Engine({"schema":999})


@pytest.mark.asyncio
async def test_room_finish_is_persistent_and_requires_ownership(f):
    pid=await f.profile()
    await f.do("finish",dict(profile_id=pid,surface="wall",value="sage"),CHILD)
    assert f.store.value["profiles"][pid]["finish"]["wall"]=="sage"
    with pytest.raises(GameError):await f.do("finish",dict(profile_id=pid,surface="wall",value="sage"),OTHER)
    with pytest.raises(GameError):await f.do("finish",dict(profile_id=pid,surface="wall",value="url(evil)"),CHILD)


@pytest.mark.asyncio
async def test_disconnected_subscriber_does_not_turn_saved_action_into_failure(f):
    pid=await f.profile()
    def broken():raise RuntimeError("socket closed")
    f.manager.subscribe(broken)
    await f.do("adjust",dict(profile_id=pid,amount=10,reason="Подарунок"))
    assert f.engine.totals(pid)["coins"]==10
    assert not f.manager.listeners


@pytest.mark.asyncio
async def test_legacy_profile_adopts_free_cat_and_reload(f):
    pid=await f.profile()
    # Old profiles already on disk have the four original starter items.
    f.engine.state['profiles'][pid]['inventory'].remove('pet_cat')
    before=f.engine.totals(pid).copy()
    await f.do('buy',dict(profile_id=pid,item_id='pet_cat'),CHILD)
    await f.do('buy',dict(profile_id=pid,item_id='pet_cat'),CHILD)
    assert f.engine.totals(pid)==before
    reloaded=Engine(f.store.value)
    assert reloaded.state['profiles'][pid]['inventory'].count('pet_cat')==1


@pytest.mark.asyncio
async def test_pet_moves_between_scenes_without_duplicates(f):
    pid=await f.profile()
    for scene in ['room','island','room']:
        await f.do('place',dict(profile_id=pid,scene=scene,slot='pet',item_id='pet_cat'),CHILD)
        layout=f.engine.state['profiles'][pid]['layout']
        assert layout[scene]['pet']=='pet_cat'
        assert sum(v=='pet_cat' for slots in layout.values() for v in slots.values())==1
    await f.do('place',dict(profile_id=pid,scene='room',slot='pet',item_id=None),CHILD)
    assert 'pet_cat' in f.engine.state['profiles'][pid]['inventory']


@pytest.mark.asyncio
async def test_pet_purchase_cost_ownership_and_slot_validation(f):
    pid=await f.profile()
    with pytest.raises(GameError):
        await f.do('buy',dict(profile_id=pid,item_id='pet_dog'),CHILD)
    await f.do('adjust',dict(profile_id=pid,amount=30,reason='gift'))
    await f.do('buy',dict(profile_id=pid,item_id='pet_dog'),CHILD)
    assert f.engine.totals(pid)['coins']==0
    for scene,slot,item in [('room','sofa','pet_dog'),('island','pet','pet_fox')]:
        with pytest.raises(GameError):
            await f.do('place',dict(profile_id=pid,scene=scene,slot=slot,item_id=item),CHILD)
    with pytest.raises(GameError):
        await f.do('place',dict(profile_id=pid,scene='room',slot='pet',item_id='pet_dog'),OTHER)
    await f.do('place',dict(profile_id=pid,scene='room',slot='pet',item_id='pet_dog'),CHILD)


@pytest.mark.asyncio
async def test_pet_level_gate_and_failed_save_are_atomic(f):
    pid=await f.profile()
    await f.do('adjust',dict(profile_id=pid,amount=100,reason='gift'))
    with pytest.raises(GameError):
        await f.do('buy',dict(profile_id=pid,item_id='pet_fox'),CHILD)
    f.store.fail=True
    before=deepcopy(f.engine.state)
    with pytest.raises(OSError):
        await f.do('buy',dict(profile_id=pid,item_id='pet_rabbit'),CHILD)
    assert f.engine.state==before
    f.store.fail=False
    await f.do('buy',dict(profile_id=pid,item_id='pet_rabbit'),CHILD)
    assert f.engine.totals(pid)['coins']==80
