from homeassistant.components.water_heater import WaterHeaterEntityFeature
from homeassistant.const import STATE_OFF

ATTR_DOOR_STATUS = "door_status"
GE_FRIDGE_SUPPORT = (WaterHeaterEntityFeature.OPERATION_MODE | WaterHeaterEntityFeature.TARGET_TEMPERATURE)

HEATER_TYPE_FRIDGE = "fridge"
HEATER_TYPE_FREEZER = "freezer"
HEATER_TYPE_DISPENSER = "dispenser"

# Fridge/Freezer
OP_MODE_OFF = "Off"
OP_MODE_K_CUP = "K-Cup Brewing"
OP_MODE_NORMAL = "Normal"
OP_MODE_SABBATH = "Sabbath Mode"
OP_MODE_TURBO_COOL = "Turbo Cool"
OP_MODE_TURBO_FREEZE = "Turbo Freeze"

# Hot water. The presets are those of the SmartHQ app and the refrigerator's
# screen, with their temperatures in Fahrenheit.
HOT_WATER_MODE_OFF = STATE_OFF
HOT_WATER_MODE_CUSTOM = "custom"
HOT_WATER_PRESETS: dict[str, int] = {
    "warm": 90,
    "hot_cocoa": 150,
    "tea": 170,
    "soup": 185,
}
