"""Config flow and options flow for Good Tools Kit."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_ALLOW_LAN_TOOLS,
    CONF_ALLOW_NETWORK_TOOLS,
    CONF_ALLOW_TEMPLATE_EVAL,
    CONF_DEFAULT_THEME,
    CONF_NOTIFY_SERVICE,
    DEFAULT_THEMES,
    DOMAIN,
    INTEGRATION_NAME,
)
from .notify_targets import list_notify_targets


def _notify_selector(options: list[dict[str, str]]) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=options,
            mode=SelectSelectorMode.DROPDOWN,
            custom_value=False,
            sort=False,
        )
    )


def _validate_notify(
    hass: HomeAssistant, user_input: dict[str, Any], current: str = ""
) -> tuple[str, bool]:
    """Return (value, ok). Empty means "no notify target"."""
    notify_svc = str(user_input.get(CONF_NOTIFY_SERVICE, "") or "").strip()
    if not notify_svc:
        return "", True
    allowed = {opt["value"] for opt in list_notify_targets(hass, current)}
    return notify_svc, notify_svc in allowed


def _build_schema(
    hass: HomeAssistant, defaults: dict[str, Any], saved_notify: str = ""
) -> vol.Schema:
    notify_default = str(defaults.get(CONF_NOTIFY_SERVICE, "") or "").strip()
    notify_options = list_notify_targets(hass, saved_notify or notify_default)
    return vol.Schema(
        {
            vol.Optional(
                CONF_ALLOW_NETWORK_TOOLS,
                default=bool(defaults.get(CONF_ALLOW_NETWORK_TOOLS, True)),
            ): BooleanSelector(),
            vol.Optional(
                CONF_ALLOW_LAN_TOOLS,
                default=bool(defaults.get(CONF_ALLOW_LAN_TOOLS, False)),
            ): BooleanSelector(),
            vol.Optional(
                CONF_ALLOW_TEMPLATE_EVAL,
                default=bool(defaults.get(CONF_ALLOW_TEMPLATE_EVAL, False)),
            ): BooleanSelector(),
            # suggested_value (not default) so the field can be cleared to
            # turn memo notifications off.
            vol.Optional(
                CONF_NOTIFY_SERVICE,
                description={"suggested_value": notify_default or None},
            ): _notify_selector(notify_options),
            vol.Optional(
                CONF_DEFAULT_THEME,
                default=str(defaults.get(CONF_DEFAULT_THEME, "system") or "system"),
            ): SelectSelector(
                SelectSelectorConfig(
                    options=list(DEFAULT_THEMES),
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
        }
    )


class GoodToolsKitConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle config flow for Good Tools Kit."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            notify_svc, ok = _validate_notify(self.hass, user_input)
            if not ok:
                errors[CONF_NOTIFY_SERVICE] = "invalid_notify_service"
            else:
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                data = {
                    CONF_ALLOW_NETWORK_TOOLS: bool(user_input.get(CONF_ALLOW_NETWORK_TOOLS, True)),
                    CONF_ALLOW_LAN_TOOLS: bool(user_input.get(CONF_ALLOW_LAN_TOOLS, False)),
                    CONF_ALLOW_TEMPLATE_EVAL: bool(user_input.get(CONF_ALLOW_TEMPLATE_EVAL, False)),
                    CONF_NOTIFY_SERVICE: notify_svc,
                    CONF_DEFAULT_THEME: str(user_input.get(CONF_DEFAULT_THEME, "system") or "system"),
                }
                return self.async_create_entry(title=INTEGRATION_NAME, data=data)

        return self.async_show_form(
            step_id="user",
            data_schema=_build_schema(self.hass, user_input or {}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return GoodToolsKitOptionsFlow()


class GoodToolsKitOptionsFlow(OptionsFlow):
    """Handle options flow for Good Tools Kit."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        saved_notify = str(current.get(CONF_NOTIFY_SERVICE, "") or "").strip()
        if user_input is not None:
            notify_svc, ok = _validate_notify(self.hass, user_input, saved_notify)
            if not ok:
                errors[CONF_NOTIFY_SERVICE] = "invalid_notify_service"
            else:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_ALLOW_NETWORK_TOOLS: bool(
                            user_input.get(CONF_ALLOW_NETWORK_TOOLS, True)
                        ),
                        CONF_ALLOW_LAN_TOOLS: bool(user_input.get(CONF_ALLOW_LAN_TOOLS, False)),
                        CONF_ALLOW_TEMPLATE_EVAL: bool(
                            user_input.get(CONF_ALLOW_TEMPLATE_EVAL, False)
                        ),
                        CONF_NOTIFY_SERVICE: notify_svc,
                        CONF_DEFAULT_THEME: str(
                            user_input.get(CONF_DEFAULT_THEME, "system") or "system"
                        ),
                    },
                )

        return self.async_show_form(
            step_id="init",
            data_schema=_build_schema(self.hass, user_input or current, saved_notify),
            errors=errors,
        )
