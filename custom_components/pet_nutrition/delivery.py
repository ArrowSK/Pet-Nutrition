"""Explicit opt-in local drawer and HA notify entity transports."""

import asyncio
from homeassistant.components import persistent_notification


def channels(hass, entry):
    if entry.options.get("notifications") is not True:
        return {}

    async def local(payload):
        key = f"pet_nutrition_{entry.entry_id}_{payload['key']}"
        if payload["recovery"]:
            persistent_notification.async_dismiss(hass, key)
        else:
            persistent_notification.async_create(
                hass,
                payload["message"],
                title=f"{entry.title} · {payload['severity']}",
                notification_id=key,
            )
        return True

    result = {"local": local}
    target = entry.options.get("notify_entity")
    if target and target.startswith("notify.") and target != "notify.all":

        async def remote(payload):
            if (
                not hass.services.has_service("notify", "send_message")
                or hass.states.get(target) is None
            ):
                return False
            async with asyncio.timeout(10):
                await hass.services.async_call(
                    "notify",
                    "send_message",
                    {
                        "entity_id": target,
                        "message": f"{entry.title} · {payload['message']}",
                    },
                    blocking=True,
                )
            return True

        result["notify"] = remote
    return result
