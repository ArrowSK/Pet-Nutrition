"""HA can log a write failure without propagating it to async_save callers."""

from homeassistant.helpers.storage import Store as HAStore


class Store(HAStore):
    """Use atomic replacement and a distinct reader before accepting a write."""

    def __init__(self, hass, version, key):
        super().__init__(hass, version, key, atomic_writes=True, private=True)

    async def async_save(self, data):
        await super().async_save(data)
        stored = await HAStore(self.hass, self.version, self.key).async_load()
        if stored != data:
            raise OSError("Pet Nutrition checkpoint readback failed")
