from __future__ import annotations
import json
from typing import Any, Dict

import zmq
from zmq import Context

from server.serialiser import serialise_model_state
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from model.model import PRCityModel
from utils.logger import logger, SUCCESS

PUB_ADDRESS: str = "tcp://127.0.0.1:5555"
REP_ADDRESS: str = "tcp://127.0.0.1:5556"

class CityStatePublisher:
    def __init__(self, model: PRCityModel) -> None:
        self._context: Context = zmq.Context.instance()
        self._socket = self._context.socket(zmq.PUB)
        self._socket.setsockopt(zmq.LINGER, 0)
        self._socket.bind(PUB_ADDRESS)
        
        self._sync = self._context.socket(zmq.REP)
        self._sync.setsockopt(zmq.LINGER, 0)
        self._sync.bind(REP_ADDRESS)
        logger.info("Waiting for Unity client handshake on port 5556...")
        msg = self._sync.recv_string()
        if msg == "READY":
            step_zero = serialise_model_state(model=model, tick=0)
            self._sync.send_string(json.dumps(step_zero))
            logger.log(SUCCESS, "Unity synchronised. Starting simulation loop.")

    def publish(self, payload: Dict[str, Any]) -> None:
        self._socket.send_string(json.dumps(payload))

    def close(self) -> None:
        self._socket.close()
        self._sync.close()
        self._context.term()