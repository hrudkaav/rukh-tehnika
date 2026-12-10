"""Local family fitness game for Home Assistant."""
from datetime import timedelta
from pathlib import Path
from uuid import uuid4
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from .const import DOMAIN, PANEL_URL, STATIC_URL, STORAGE_VERSION, TITLE, VERSION
from .engine import Actor, Engine
from .manager import GameManager
from .websocket import register


async def async_setup(hass, config):
    hass.data.setdefault(DOMAIN, {})
    register(hass)
    return True


async def async_setup_entry(hass, entry):
    data = hass.data.setdefault(DOMAIN, {})
    store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.data", private=True, atomic_writes=True)
    state = await store.async_load()
    manager = GameManager(store, state, hass.config.time_zone)
    if state is None:
        actor = Actor(entry.data.get("owner_id") or "setup", True)
        names = [entry.data.get("parent_name", "Дорослий 1")]
        names += [n.strip() for n in entry.data.get("members", "Дорослий 2, Дитина 1, Дитина 2").split(",") if n.strip()]
        draft = Engine(None, hass.config.time_zone)
        for i, name in enumerate(names):
            draft.apply(actor, "profile_save", {"name": name, "avatar": min(i, 3),
                "role": "parent" if i == 0 else "member",
                "user_id": entry.data.get("owner_id") if i == 0 else None}, uuid4().hex, manager.clock())
        await store.async_save(draft.state)
        manager.engine = draft
    if not data.get("static_registered"):
        await hass.http.async_register_static_paths([StaticPathConfig(
            STATIC_URL, str(Path(__file__).parent / "frontend"), False)])
        data["static_registered"] = True
    await panel_custom.async_register_panel(hass,
        webcomponent_name="family-fitness-panel", frontend_url_path=PANEL_URL,
        sidebar_title=TITLE, sidebar_icon="mdi:home-heart",
        module_url=f"{STATIC_URL}/family-fitness.js?v={VERSION}",
        require_admin=False, config={"version": VERSION})
    data["manager"] = manager
    @callback
    def tick(now):
        manager.notify()

    data["unsubscribe_tick"] = async_track_time_interval(hass, tick, timedelta(minutes=1))
    return True


async def async_unload_entry(hass, entry):
    data = hass.data[DOMAIN]
    if unsubscribe := data.pop("unsubscribe_tick", None):
        unsubscribe()
    manager = data.pop("manager", None)
    if manager:
        manager.listeners.clear()
    frontend.async_remove_panel(hass, PANEL_URL)
    return True
