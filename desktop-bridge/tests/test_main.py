from agentdeck_bridge.__main__ import _env_enabled


def test_env_enabled_defaults_to_true(monkeypatch) -> None:
    monkeypatch.delenv("AGENTDECK_USB_ENABLED", raising=False)

    assert _env_enabled("AGENTDECK_USB_ENABLED") is True


def test_env_enabled_accepts_disabled_values(monkeypatch) -> None:
    monkeypatch.setenv("AGENTDECK_USB_ENABLED", "off")

    assert _env_enabled("AGENTDECK_USB_ENABLED") is False
