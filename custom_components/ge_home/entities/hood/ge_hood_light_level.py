from gehomesdk import ErdCodeType

from ...protocols import ApplianceApiProtocol
from ..common import GeErdSelect
from .ge_hood_light_options import detect_hood_light_level


class GeHoodLightLevelSelect(GeErdSelect):
    def __init__(
            self,
            api: ApplianceApiProtocol,
            erd_code: ErdCodeType,
            control_erd_code: ErdCodeType | None = None,
            enabled_default: bool = True
        ):
        self._availability, converter = detect_hood_light_level(api)
        super().__init__(
            api,
            erd_code,
            converter,
            control_erd_code=control_erd_code,
            entity_registry_enabled_default=enabled_default,
        )
