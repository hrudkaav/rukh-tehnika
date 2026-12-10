"""One-time setup; family and tasks are managed in the game panel."""
try:
    import probatio as vol
except ImportError:
    import voluptuous as vol
from homeassistant import config_entries
from .const import DOMAIN, TITLE


class FamilyFitnessConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors = {}
        if user_input is not None:
            names = [user_input["parent_name"].strip()] + [n.strip() for n in user_input["members"].split(",") if n.strip()]
            if any(not name or len(name) > 40 for name in names) or len(names) > 20:
                errors["base"] = "invalid_names"
            else:
                return self.async_create_entry(title=TITLE, data={
                "parent_name": user_input["parent_name"].strip() or "Дорослий 1",
                "members": user_input["members"], "owner_id": self.context.get("user_id")})
        return self.async_show_form(step_id="user", errors=errors, data_schema=vol.Schema({
            vol.Required("parent_name", default="Олександр"): str,
            vol.Required("members", default="Дорослий 2, Дитина 1, Дитина 2"): str}))
