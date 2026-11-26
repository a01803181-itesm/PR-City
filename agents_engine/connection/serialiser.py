from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List

from agents.traffic_light import VTL
from agents.vehicle import Vehicle

if TYPE_CHECKING:
    from model.model import PRCityModel

def serialise_model_state(model: PRCityModel, tick: int) -> Dict[str, Any]:
    vehicles: List[Dict[str, Any]] = []
    vtls: List[Dict[str, Any]] = []

    for agent in model.agents:
        if isinstance(agent, Vehicle) and agent.cell is not None:
            x, z = agent.cell.coordinate
            vehicles.append(
                {
                    "id": agent.unique_id,
                    "x": x,
                    "z": z,
                    "direction": agent.direction.name,
                }
            )
        elif isinstance(agent, VTL) and agent.cell is not None:
            x, z = agent.cell.coordinate
            vtls.append(
                {
                    "id": agent.unique_id,
                    "x": x,
                    "z": z,
                    "direction": agent.direction.name,
                    "light": agent.light.name,
                }
            )

    return {
        "tick": tick,
        "vehicles": vehicles,
        "vtls": vtls,
    }