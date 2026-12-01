from gehomesdk import ErdCodeType
from gehomesdk.erd.values.dishwasher import ErdUserSetting, UserDryOptionSetting
from homeassistant.const import EntityCategory
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from ..common import GeErdPropertySensor

_FP_RUN_STATE_MAP = {
    UserDryOptionSetting.OFF: "Idle",
    UserDryOptionSetting.POWER_DRY: "Running",
    UserDryOptionSetting.MAX_DRY: "Paused",
    UserDryOptionSetting.FP_UNKNOWN_3: "Cycle Ending",
}


class GeDishDrawerRunStateSensor(GeErdPropertySensor):
    """Run state sensor for Fisher & Paykel DishDrawers.

    On F&P DishDrawers, bits 10-11 of 0x3007/0x3207 (decoded as dry_option)
    track the drawer's run state rather than a dry setting.
    """

    def __init__(
        self,
        api: ApplianceApiProtocol,
        erd_code: ErdCodeType,
        erd_override: str,
        entity_category: EntityCategory = EntityCategory.DIAGNOSTIC,
    ):
        super().__init__(
            api,
            erd_code=erd_code,
            erd_property="dry_option",
            erd_override=erd_override,
            icon_override="mdi:state-machine",
            entity_category=entity_category,
        )

    @cached_property
    def options(self) -> list[str] | None:
        """Return valid DishDrawer run state options."""
        return list(dict.fromkeys(_FP_RUN_STATE_MAP.values()))

    @property
    def native_value(self) -> str | None:  # type: ignore
        setting: ErdUserSetting | None = self.api.try_get_erd_value(self.erd_code)
        if setting is None:
            return None
        return _FP_RUN_STATE_MAP.get(setting.dry_option, self._stringify(setting.dry_option))
