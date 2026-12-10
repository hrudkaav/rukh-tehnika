"""Authenticated commands for the family game."""
from __future__ import annotations
import logging
try:
    import probatio as vol
except ImportError:
    import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import callback
from .const import DOMAIN
from .engine import Actor, GameError

LOGGER = logging.getLogger(__name__)


def actor_for(connection):
    return Actor(connection.user.id, connection.user.is_admin)


def manager_for(hass):
    manager = hass.data.get(DOMAIN, {}).get("manager")
    if manager is None:
        raise GameError("Інтеграція не завантажена. Додайте її в налаштуваннях HA.")
    return manager


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/state"})
@callback
def ws_state(hass, connection, msg):
    try:
        connection.send_result(msg["id"], manager_for(hass).snapshot(actor_for(connection)))
    except GameError as err:
        connection.send_error(msg["id"], "game_error", str(err))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/action",
    vol.Required("command"): str, vol.Required("args"): dict, vol.Required("request_id"): str})
@websocket_api.async_response
async def ws_action(hass, connection, msg):
    try:
        manager = manager_for(hass)
        if msg["command"] == "profile_save" and msg["args"].get("user_id"):
            if not connection.user.is_admin:
                raise GameError("Прив’язки користувачів змінює адміністратор HA.")
            user = await hass.auth.async_get_user(msg["args"]["user_id"])
            if user is None or not user.is_active or user.system_generated:
                raise GameError("Користувача HA не знайдено або він неактивний.")
        result = await manager.execute(actor_for(connection), msg["command"], msg["args"], msg["request_id"])
        connection.send_result(msg["id"], {"result": result, "state": manager.snapshot(actor_for(connection))})
    except GameError as err:
        connection.send_error(msg["id"], "game_error", str(err))
    except Exception:
        LOGGER.exception("Could not persist family game operation")
        connection.send_error(msg["id"], "save_failed", "Не вдалося зберегти дію. Перевірте зв’язок і журнал HA.")


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(hass, connection, msg):
    try:
        manager = manager_for(hass)

        @callback
        def update():
            connection.send_event(msg["id"], manager.snapshot(actor_for(connection)))

        connection.subscriptions[msg["id"]] = manager.subscribe(update)
        connection.send_result(msg["id"])
        update()
    except GameError as err:
        connection.send_error(msg["id"], "game_error", str(err))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/users"})
@websocket_api.async_response
async def ws_users(hass, connection, msg):
    if not connection.user.is_admin:
        connection.send_error(msg["id"], "unauthorized", "Потрібні права адміністратора HA.")
        return
    users = await hass.auth.async_get_users()
    connection.send_result(msg["id"], [{"id": u.id, "name": u.name}
        for u in users if u.is_active and not u.system_generated])


def register(hass):
    for handler in (ws_state, ws_action, ws_subscribe, ws_users):
        websocket_api.async_register_command(hass, handler)
