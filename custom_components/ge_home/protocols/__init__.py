"""Shared structural protocols for decoupled sub-package boundaries."""

from .appliance_api import (
    ApplianceApiProtocol as ApplianceApiProtocol,
    CoffeeMakerApiProtocol as CoffeeMakerApiProtocol,
)
from .coordinator import GeCoordinatorProtocol as GeCoordinatorProtocol
from .entities import (
    IntValueEntityProtocol as IntValueEntityProtocol,
    TimerEntityProtocol as TimerEntityProtocol,
)
