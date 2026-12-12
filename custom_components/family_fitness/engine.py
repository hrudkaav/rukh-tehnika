"""Deterministic game rules; no Home Assistant or browser dependency."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import json
import math
from uuid import uuid4
from zoneinfo import ZoneInfo

from .catalog import CATALOG, SLOTS, STARTER_ITEMS, starter_layout
from .const import VERSION
from .scene import ZONES, HEROES, WIDTHS, polygon, nearest, default_objects, migrate_profile


class GameError(ValueError):
    """A safe, user-facing rule error."""


@dataclass(frozen=True)
class Actor:
    user_id: str
    is_admin: bool = False


def initial_state():
    return {"schema": 1, "revision": 0, "profiles": {}, "tasks": {}, "runs": {},
            "ledger": [], "receipts": {}, "daily_cap": 30}


def text(value, limit=120):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise GameError("Заповніть текстове поле коректно.")
    return value.strip()


def number(value, low=0, high=1_000_000, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise GameError("Потрібне коректне число.")
    if not low <= value <= high or (integer and value != int(value)):
        raise GameError("Число поза допустимими межами.")
    return int(value) if integer else value


class Engine:
    def __init__(self, state=None, timezone="Europe/Kyiv"):
        self.state = deepcopy(state) if state is not None else initial_state()
        if self.state.get("schema") != 1:
            raise GameError("Невідома версія даних. Збережені дані не змінено.")
        self.zone = ZoneInfo(timezone)
        for profile in self.state["profiles"].values():
            migrate_profile(profile)

    def local(self, now):
        return now.astimezone(self.zone)

    def day(self, now):
        return self.local(now).date().isoformat()

    def week(self, now):
        day = self.local(now).date()
        return (day - timedelta(days=day.weekday())).isoformat()

    def parent(self, actor):
        return actor.is_admin or any(p["user_id"] == actor.user_id and p["role"] == "parent"
                                     and p["active"] for p in self.state["profiles"].values())

    def require_parent(self, actor):
        if not self.parent(actor):
            raise GameError("Ця дія доступна батькам.")

    def profile(self, profile_id):
        p = self.state["profiles"].get(profile_id)
        if not p or not p["active"]:
            raise GameError("Профіль не знайдено.")
        return p

    def access(self, actor, profile_id):
        p = self.profile(profile_id)
        if p["user_id"] != actor.user_id and not self.parent(actor):
            raise GameError("Можна змінювати лише власний профіль.")
        return p

    def totals(self, profile_id, week=None):
        entries = [e for e in self.state["ledger"] if e["profile_id"] == profile_id]
        return {"coins": sum(e["coins"] for e in entries),
                "xp": sum(e["xp"] for e in entries),
                "points": sum(e["points"] for e in entries if week is None or e["week"] == week)}

    def elapsed(self, run, now):
        elapsed = run.get("elapsed", 0)
        if run.get("started"):
            elapsed += max(0, (now - datetime.fromisoformat(run["started"])).total_seconds())
        return min(elapsed, run["terms"]["target"] * 60)

    def weekly_runs(self, task_id, week):
        return [r for r in self.state["runs"].values()
                if r["task_id"] == task_id and r["week"] == week]

    def terms(self, task, now):
        if task["schedule"] == "weekly":
            existing = self.weekly_runs(task["id"], self.week(now))
            if existing:
                return deepcopy(existing[0]["terms"])
        return deepcopy(task)

    def due(self, task, now):
        if not task["active"] or not self.state["profiles"].get(task["profile_id"], {}).get("active"):
            return False
        return task["schedule"] != "days" or self.local(now).weekday() in task["days"]

    def _run(self, actor, args, now):
        if args.get("run_id"):
            run = self.state["runs"].get(args["run_id"])
            if not run:
                raise GameError("Виконання не знайдено.")
            self.access(actor, run["profile_id"])
            if run["date"] != self.day(now) and not self.parent(actor):
                raise GameError("Завдання іншого дня може змінити хтось із батьків.")
            return run
        task = self.state["tasks"].get(args.get("task_id"))
        if not task or not self.due(task, now):
            raise GameError("Завдання не заплановане на сьогодні.")
        self.access(actor, task["profile_id"])
        rid = f"{task['id']}@{self.day(now)}"
        if rid not in self.state["runs"]:
            terms = self.terms(task, now)
            if terms["schedule"] == "weekly":
                count = sum(r["status"] in ("approved", "pending")
                            for r in self.weekly_runs(task["id"], self.week(now)))
                if count >= terms["weekly_goal"]:
                    raise GameError("Тижнева ціль уже виконана або очікує підтвердження.")
            self.state["runs"][rid] = {"id": rid, "task_id": task["id"],
                "profile_id": task["profile_id"], "date": self.day(now), "week": self.week(now),
                "terms": terms, "status": "ready", "progress": 0, "elapsed": 0,
                "started": None, "reason": ""}
        return self.state["runs"][rid]

    def log(self, actor, now, profile_id, kind, label, coins=0, xp=0, points=0,
            date=None, week=None, ref=None):
        entry = {"id": uuid4().hex, "actor": actor.user_id, "at": now.isoformat(),
                 "profile_id": profile_id, "kind": kind, "label": label,
                 "coins": coins, "xp": xp, "points": points,
                 "date": date or self.day(now), "week": week or self.week(now), "ref": ref}
        self.state["ledger"].append(entry)
        return entry

    def bonus(self, actor, now, run):
        t = run["terms"]
        if t["schedule"] != "weekly":
            return
        ref = f"bonus:{run['task_id']}:{run['week']}"
        existing = [e for e in self.state["ledger"] if e["ref"] == ref]
        earned = sum(e["coins"] for e in existing)
        approved = sum(r["status"] == "approved" for r in self.weekly_runs(run["task_id"], run["week"]))
        if approved >= t["weekly_goal"] and earned == 0:
            self.log(actor, now, run["profile_id"], "bonus", f"Тижнева ціль: {t['name']}",
                     20, 20, 20, run["date"], run["week"], ref)
        elif approved < t["weekly_goal"] and earned:
            self.log(actor, now, run["profile_id"], "correction", "Скасування тижневого бонусу",
                     -earned, -sum(e["xp"] for e in existing), -sum(e["points"] for e in existing),
                     run["date"], run["week"], ref)

    def grant(self, actor, now, run):
        if run["status"] == "approved":
            return {"already": True}
        t = run["terms"]
        earned = sum(e["points"] for e in self.state["ledger"] if
                     e["profile_id"] == run["profile_id"] and e["date"] == run["date"]
                     and e["kind"] in ("award", "revoke"))
        points = max(0, min(t["reward"], self.state["daily_cap"] - earned))
        run.update(status="approved", started=None, actor=actor.user_id)
        self.log(actor, now, run["profile_id"], "award", t["name"], t["reward"], t["reward"],
                 points, run["date"], run["week"], run["id"])
        self.bonus(actor, now, run)
        return {"reward": t["reward"], "points": points}

    def apply(self, actor, command, args, request_id, now):
        """Apply only to a transaction-local engine. Caller persists before publishing."""
        text(request_id, 100)
        fingerprint = hashlib.sha256(json.dumps([command, args], sort_keys=True).encode()).hexdigest()
        key = actor.user_id + ":" + request_id
        receipt = self.state["receipts"].get(key)
        if receipt:
            if receipt["fingerprint"] != fingerprint:
                raise GameError("Повторний ідентифікатор має інший вміст.")
            return deepcopy(receipt["result"])
        result = self._apply(actor, command, args, now)
        self.state["revision"] += 1
        self.state["receipts"][key] = {"fingerprint": fingerprint, "result": result}
        while len(self.state["receipts"]) > 2000:
            del self.state["receipts"][next(iter(self.state["receipts"]))]
        return result

    def _apply(self, actor, command, a, now):
        if command == "profile_save":
            self.require_parent(actor)
            old = self.state["profiles"].get(a.get("id"))
            pid = old["id"] if old else uuid4().hex
            uid = a.get("user_id", old["user_id"] if old else None) or None
            role = a.get("role", old["role"] if old else "member")
            if role not in ("parent", "member"):
                raise GameError("Невідома роль.")
            if (uid != (old["user_id"] if old else None) or role != (old["role"] if old else "member")) and not actor.is_admin:
                raise GameError("Прив’язки та ролі змінює адміністратор HA.")
            if uid and (not isinstance(uid, str) or len(uid) > 100):
                raise GameError("Некоректна прив’язка користувача.")
            if uid and any(p["user_id"] == uid and p["id"] != pid and p["active"]
                           for p in self.state["profiles"].values()):
                raise GameError("Цей користувач уже має профіль.")
            p = deepcopy(old) if old else {"id": pid, "inventory": STARTER_ITEMS.copy(),
                "layout": starter_layout(), "finish": {"wall": "warm", "floor": "oak"}, "active": True}
            p.update(name=text(a.get("name"), 40), avatar=number(a.get("avatar", 0), 0, 3, True),
                     user_id=uid, role=role)
            migrate_profile(p)
            self.state["profiles"][pid] = p
            self.log(actor, now, pid, "profile", "Оновлення профілю")
            return {"id": pid}

        if command == "task_save":
            self.require_parent(actor)
            pid = a.get("profile_id")
            self.profile(pid)
            old = self.state["tasks"].get(a.get("id"))
            if old and old.get("group_id") and a.get("kind") != old["kind"]:
                raise GameError("Для іншого типу спільної вправи створіть нове завдання.")
            if old and old["profile_id"] != pid:
                raise GameError("Для іншого учасника створіть окреме завдання.")
            kind, schedule = a.get("kind"), a.get("schedule", "daily")
            if kind not in ("check", "timer", "count") or schedule not in ("daily", "days", "weekly"):
                raise GameError("Невідомий тип завдання або розкладу.")
            days = a.get("days", [0, 1, 2, 3, 4, 5, 6])
            if schedule != "days" and days == []:
                days = list(range(7))
            if not isinstance(days, list) or not days or any(type(d) is not int or d not in range(7) for d in days):
                raise GameError("Виберіть коректні дні тижня.")
            tid = old["id"] if old else uuid4().hex
            t = {"id": tid, "profile_id": pid, "name": text(a.get("name"), 80),
                 "description": str(a.get("description", ""))[:500], "kind": kind,
                 "target": number(a.get("target", 1), 0.01, 10000),
                 "unit": text(a.get("unit") or ("хв" if kind == "timer" else "разів"), 20),
                 "schedule": schedule, "days": sorted(set(days)),
                 "weekly_goal": number(a.get("weekly_goal", 3), 1, 7, True),
                 "reward": number(a.get("reward", 10), 0, 1000, True),
                 "approval": bool(a.get("approval", False)), "active": bool(a.get("active", True))}
            if kind == "check":
                t["target"] = 1
            t["repetitions"] = number(a.get("repetitions", old.get("repetitions", 0) if old else 0), 0, 1000, True)
            if t["repetitions"] and (kind != "count" or t["target"] != int(t["target"])):
                raise GameError("Для підходів потрібна ціла кількість підходів.")
            if old and old.get("group_id"):
                t["group_id"] = old["group_id"]
            self.state["tasks"][tid] = t
            self.log(actor, now, pid, "task", f"Завдання: {t['name']}")
            return {"id": tid}

        if command == "tasks_save_family":
            self.require_parent(actor)
            rows=a.get("members")
            if not isinstance(rows,list) or not 1 <= len(rows) <= 20:
                raise GameError("Виберіть від 1 до 20 учасників.")
            ids=[row.get("profile_id") for row in rows if isinstance(row,dict)]
            if len(ids)!=len(rows) or len(set(ids))!=len(ids):
                raise GameError("Учасники не повинні повторюватися.")
            group=a.get("group_id")
            existing=[t for t in self.state["tasks"].values() if group and t.get("group_id")==group]
            if group and not existing:
                raise GameError("Спільну вправу не знайдено. Оновіть сторінку.")
            if existing and any(t['kind'] != a.get('kind') for t in existing):
                raise GameError("Для іншого способу виконання створіть нову спільну вправу.")
            group=group or uuid4().hex
            base=self.state['tasks'].get(a.get('source_task_id'))
            if a.get('source_task_id') and (not base or not base['active'] or base.get('group_id')):
                raise GameError("Вихідне завдання недоступне для об’єднання.")
            if base and base['profile_id'] not in ids:
                raise GameError("Залиште автора вихідного завдання серед учасників.")
            common={key:a.get(key) for key in ['name','description','kind','schedule','days','weekly_goal','reward','approval'] if key in a}
            result=[]
            for row in rows:
                pid=row['profile_id'];self.profile(pid)
                old=next((t for t in existing if t['profile_id']==pid),None)
                if base and base['profile_id']==pid:old=base
                args={**common,'profile_id':pid,'target':row.get('target',1),
                      'unit':a.get('unit','разів'),'repetitions':row.get('repetitions',0)}
                if old:args['id']=old['id']
                tid=self._apply(actor,'task_save',args,now)['id']
                self.state['tasks'][tid]['group_id']=group
                result.append(tid)
            for old in existing:
                if old['profile_id'] not in ids:old['active']=False
            return {'group_id':group,'task_ids':result}

        if command == "task_archive":
            self.require_parent(actor)
            task = self.state["tasks"].get(a.get("task_id"))
            if not task:
                raise GameError("Завдання не знайдено.")
            task["active"] = False
            self.log(actor, now, task["profile_id"], "task", f"Архів: {task['name']}")
            return {}

        if command in ("start", "pause", "progress", "complete", "approve", "reject", "revoke", "skip", "reopen"):
            if command in ("approve", "reject", "revoke"):
                self.require_parent(actor)
            r = self._run(actor, a, now)
            t = r["terms"]
            if command == "approve":
                if r["status"] == "approved":
                    return {"already": True}
                if r["status"] != "pending":
                    raise GameError("Виконання не очікує підтвердження.")
                return self.grant(actor, now, r)
            if command == "revoke":
                if r["status"] != "approved":
                    raise GameError("Це виконання не зараховане.")
                reason = text(a.get("reason"), 250)
                awards = [e for e in self.state["ledger"] if e["ref"] == r["id"]]
                self.log(actor, now, r["profile_id"], "revoke", reason,
                         -sum(e["coins"] for e in awards), -sum(e["xp"] for e in awards),
                         -sum(e["points"] for e in awards), r["date"], r["week"], r["id"])
                r.update(status="rejected", reason=reason, started=None, elapsed=0, progress=0)
                self.bonus(actor, now, r)
                return {}
            if command == "reject":
                if r["status"] != "pending":
                    raise GameError("Виконання не очікує підтвердження.")
                r.update(status="rejected", reason=text(a.get("reason"), 250), started=None, elapsed=0, progress=0)
                self.log(actor, now, r["profile_id"], "reject", r["reason"], ref=r["id"])
                return {}
            if command == "reopen":
                if r["status"] not in ("skipped", "rejected"):
                    raise GameError("Відновити можна пропущене або відхилене завдання.")
                r.update(status="ready", reason="", started=None)
                return {}
            if r["status"] in ("approved", "pending", "skipped"):
                raise GameError("Це виконання вже завершене або очікує підтвердження.")
            if command == "skip":
                r.update(status="skipped", reason=text(a.get("reason"), 250), started=None)
                self.log(actor, now, r["profile_id"], "skip", r["reason"], ref=r["id"])
                return {}
            if command == "start":
                if t["kind"] != "timer":
                    raise GameError("Це завдання не має таймера.")
                if any(x.get("started") and x["id"] != r["id"] and x["profile_id"] == r["profile_id"]
                       for x in self.state["runs"].values()):
                    raise GameError("Спочатку призупиніть інший активний таймер.")
                if not r["started"]:
                    r["started"] = now.isoformat()
                r["status"] = "active"
            elif command == "pause":
                r["elapsed"] = self.elapsed(r, now)
                r["started"] = None
            elif command == "progress":
                if t["kind"] != "count":
                    raise GameError("Для цього завдання кількість не вводиться.")
                delta=number(a.get("delta"), -10000, 10000)
                if t.get("repetitions") and delta != int(delta):
                    raise GameError("Підходи позначаються цілими числами.")
                r["progress"] = max(0, min(t["target"], r["progress"] + delta))
                r["status"] = "active"
            elif command == "complete":
                # Historical sessions must be explicitly handled by a parent.
                if t["kind"] == "timer" and self.elapsed(r, now) < t["target"] * 60:
                    raise GameError("Ще не минув запланований час.")
                if t["kind"] == "count" and r["progress"] < t["target"]:
                    raise GameError("Спочатку досягніть цільової кількості.")
                if t["schedule"] == "weekly":
                    occupied = sum(x["status"] in ("approved", "pending") and x["id"] != r["id"]
                                   for x in self.weekly_runs(r["task_id"], r["week"]))
                    if occupied >= t["weekly_goal"]:
                        raise GameError("Тижнева ціль уже заповнена.")
                r["elapsed"] = self.elapsed(r, now)
                r["started"] = None
                if t["approval"]:
                    r["status"] = "pending"
                    self.log(actor, now, r["profile_id"], "claim", t["name"], ref=r["id"])
                    return {"pending": True}
                return self.grant(actor, now, r)
            return {"run_id": r["id"]}

        if command == "buy":
            p = self.access(actor, a.get("profile_id"))
            item = CATALOG.get(a.get("item_id"))
            if not item:
                raise GameError("Предмет не знайдено.")
            if item["id"] in p["inventory"]:
                return {"already": True}
            totals = self.totals(p["id"])
            if 1 + max(0, totals["xp"]) // 100 < item["level"]:
                raise GameError("Цей предмет відкриється на вищому рівні.")
            if totals["coins"] < item["price"]:
                raise GameError("Поки що недостатньо монет.")
            p["inventory"].append(item["id"])
            self.log(actor, now, p["id"], "purchase", item["name"], coins=-item["price"], ref=item["id"])
            return {"item_id": item["id"]}

        if command == "place":
            p = self.access(actor, a.get("profile_id"))
            scene, slot_id, item_id = a.get("scene"), a.get("slot"), a.get("item_id")
            slot = SLOTS.get(scene, {}).get(slot_id)
            if not slot:
                raise GameError("Місце не знайдено.")
            replaced = p["layout"][scene].get(slot_id)
            if item_id:
                item = CATALOG.get(item_id)
                if not item or item_id not in p["inventory"] or item["scene"] not in (scene, "both") or item["kind"] not in slot["kinds"]:
                    raise GameError("Цей предмет не можна поставити сюди.")
                for scene_layout in p["layout"].values():
                    for key in list(scene_layout):
                        if scene_layout[key] == item_id:
                            del scene_layout[key]
                p["layout"][scene][slot_id] = item_id
            else:
                p["layout"][scene].pop(slot_id, None)
            if replaced:p['objects'][scene].pop(replaced,None)
            if item_id:
                for placed in p['objects'].values():placed.pop(item_id,None)
                p['objects'][scene][item_id]=nearest({'x':slot['x'],'y':slot['y']},polygon(scene,item_id))
            p['scene_revision']+=1
            self.log(actor, now, p["id"], "decorate", "Зміна облаштування")
            return {}

        if command == "scene_save":
            p=self.access(actor,a.get('profile_id'))
            if a.get('expected_revision') != p['scene_revision']:
                raise GameError("Оселю змінено на іншому пристрої. Скасуйте чернетку й відкрийте прикрашання знову.")
            objects=a.get('objects');heroes=a.get('heroes');finish=a.get('finish')
            if not isinstance(objects,dict) or set(objects)!={'room','island'} or not isinstance(heroes,dict) or set(heroes)!={'room','island'}:
                raise GameError("Некоректні дані оселі.")
            cleaned={'room':{},'island':{}};seen=set();clean_heroes={}
            def point(value,scene,item_id):
                if not isinstance(value,dict) or set(value)!={'x','y'}:
                    raise GameError("Некоректне розташування.")
                pos={'x':number(value.get('x'),0,100),'y':number(value.get('y'),0,100)}
                projected=nearest(pos,polygon(scene,item_id))
                if abs(projected['x']-pos['x'])+abs(projected['y']-pos['y'])>.01:
                    raise GameError("Розмістіть предмет у межах підлоги, саду або стіни.")
                return pos
            for scene in cleaned:
                if not isinstance(objects[scene],dict) or len(objects[scene])>len(CATALOG):
                    raise GameError("Некоректна колекція предметів.")
                for item_id,pos in objects[scene].items():
                    item=CATALOG.get(item_id)
                    if not item or item_id not in p['inventory'] or item['scene'] not in (scene,'both') or item_id in seen:
                        raise GameError("Предмет не придбано, повторено або він належить іншій сцені.")
                    seen.add(item_id);cleaned[scene][item_id]=point(pos,scene,item_id)
                clean_heroes[scene]=point(heroes[scene],scene,'hero')
            if not isinstance(finish,dict) or set(finish)!={'wall','floor'} or finish['wall'] not in ('warm','lavender','sage') or finish['floor'] not in ('oak','honey','dark'):
                raise GameError("Невідоме оздоблення.")
            p.update(objects=cleaned,heroes=clean_heroes,finish=deepcopy(finish),scene_revision=p['scene_revision']+1)
            self.log(actor,now,p['id'],'decorate','Збереження вільного розташування')
            return {'scene_revision':p['scene_revision']}

        if command == "finish":
            p = self.access(actor, a.get("profile_id"))
            surface, value = a.get("surface"), a.get("value")
            choices = {"wall": ("warm", "lavender", "sage"), "floor": ("oak", "honey", "dark")}
            if surface not in choices or value not in choices[surface]:
                raise GameError("Невідомий варіант оздоблення.")
            p.setdefault("finish", {"wall": "warm", "floor": "oak"})[surface] = value
            p["scene_revision"]+=1
            self.log(actor, now, p["id"], "decorate", "Зміна оздоблення кімнати")
            return {}

        if command == "adjust":
            self.require_parent(actor)
            p = self.profile(a.get("profile_id"))
            amount = number(a.get("amount"), -10000, 10000, True)
            self.log(actor, now, p["id"], "adjust", text(a.get("reason"), 250), coins=amount)
            return {}
        raise GameError("Невідома дія.")

    def snapshot(self, actor, now):
        week, day = self.week(now), self.day(now)
        parental = self.parent(actor)
        profiles = []
        for p in self.state["profiles"].values():
            if not p["active"]:
                continue
            totals = self.totals(p["id"])
            entry = deepcopy(p)
            if not actor.is_admin:
                entry.pop("user_id")
            entry.update(totals, week_points=self.totals(p["id"],week)["points"], level=1 + max(0, totals["xp"]) // 100,
                         own=p["user_id"] == actor.user_id)
            scheduled = [t for t in self.state["tasks"].values() if t["profile_id"] == p["id"]
                         and self.due(t, now) and t["schedule"] != "weekly"]
            finished = sum(self.state["runs"].get(f"{t['id']}@{day}", {}).get("status") == "approved"
                           for t in scheduled)
            excused = sum(self.state["runs"].get(f"{t['id']}@{day}", {}).get("status") == "skipped"
                          for t in scheduled)
            entry["plan"] = {"done": finished, "total": len(scheduled), "skipped": excused}
            profiles.append(entry)
        profiles.sort(key=lambda p: (-p["points"], p["name"]))
        prior, rank = None, 0
        for i, p in enumerate(profiles):
            if p["points"] != prior:
                rank = i + 1
            p["rank"] = rank
            prior = p["points"]
        own = {p["id"] for p in profiles if p["own"]}
        tasks, runs = [], []
        for t in self.state["tasks"].values():
            if not parental and t["profile_id"] not in own:
                continue
            if not t["active"]:
                continue
            entry = deepcopy(t)
            entry["due"] = self.due(t, now)
            entry["run_id"] = f"{t['id']}@{day}"
            wruns = self.weekly_runs(t["id"], week)
            entry["weekly_done"] = sum(r["status"] == "approved" for r in wruns)
            entry["weekly_pending"] = sum(r["status"] == "pending" for r in wruns)
            entry["weekly_goal"] = self.terms(t, now)["weekly_goal"]
            tasks.append(entry)
        for run in self.state["runs"].values():
            if parental or run["profile_id"] in own:
                r = deepcopy(run)
                r["elapsed_now"] = self.elapsed(run, now)
                runs.append(r)
        return {"version": VERSION, "revision": self.state["revision"], "now": now.isoformat(),
                "day": day, "week": week, "timezone": str(self.zone), "parent": parental,
                "admin": actor.is_admin, "profiles": profiles, "tasks": tasks, "runs": runs,
                "ledger": [deepcopy(e) for e in self.state["ledger"][-250:]
                           if parental or e["profile_id"] in own],
                "catalog": list(CATALOG.values()), "slots": SLOTS,
                "scene_zones": ZONES, "scene_widths": WIDTHS, "hero_defaults": HEROES, "daily_cap": self.state["daily_cap"]}
