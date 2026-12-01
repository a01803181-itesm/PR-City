from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List

from agents.pedestrian import Pedestrian
from agents.traffic_light import PTL, VTL
from agents.vehicle import Vehicle

if TYPE_CHECKING:
    from model.model import PRCityModel

def _serialize_side(agent: Any) -> str:
    direction = getattr(agent, "direction", None)
    return direction.name if direction is not None else "X_POSITIVE"

def serialise_model_state(model: PRCityModel, tick: int) -> Dict[str, Any]:
    vehicles: List[Dict[str, Any]] = []
    pedestrians: List[Dict[str, Any]] = []
    vtls: List[Dict[str, Any]] = []
    ptls: List[Dict[str, Any]] = []

    for agent in model.agents:
        cell = getattr(agent, "cell", None)
        if cell is None:
            continue

        x, z = cell.coordinate
        cell_type = cell.cell_type.name if getattr(cell, "cell_type", None) else "ROAD"

        if isinstance(agent, Vehicle):
            vehicles.append(
                {
                    "id": int(agent.unique_id),
                    "x": int(x),
                    "z": int(z),
                    "direction": _serialize_side(agent),
                    "wait": bool(getattr(agent, "wait", False)),
                    "arrived": bool(getattr(agent, "arrived", False)),
                    "cell_type": cell_type,
                })
        elif isinstance(agent, Pedestrian):
            pedestrians.append({
              "id": int(agent.unique_id),
              "x": int(x),
              "z": int(z),
              "direction": _serialize_side(agent),
              "wait": bool(getattr(agent, "wait", False)),
              "arrived": bool(getattr(agent, "arrived", False)),
              "cell_type": cell_type,  
            })
        elif isinstance(agent, VTL):
            vtls.append({
                "id": int(agent.unique_id),
                "index": int(agent.index),
                "x": int(x),
                "z": int(z),
                "direction": _serialize_side(agent),
                "light": agent.light.name,
                })
        elif isinstance(agent, PTL):
            ptls.append({
                "id": int(agent.unique_id),
                "x": int(x),
                "z": int(z),
                "direction": _serialize_side(agent),
                "light": agent.light.name,
            })

    return {
        "tick": tick,
        "vehicles": vehicles,
        "pedestrians": pedestrians,
        "vtls": vtls,
        "ptls": ptls
    }