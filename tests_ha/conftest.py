"""Isolated Home Assistant fixtures; never connect to external installations."""
import pytest

pytest_plugins = ("pytest_homeassistant_custom_component",)

@pytest.fixture(autouse=True)
def enable_custom_integrations(enable_custom_integrations):
    yield
