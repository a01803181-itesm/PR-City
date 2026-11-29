import json
from typing import Any, Dict

import zmq
from zmq import Context

class CityStatePublisher:
    def __init__(self, endpoint: str = "tcp://127.0.0.1:5555") -> None:
        self._context: Context = zmq.Context.instance()
        self._socket = self._context.socket(zmq.PUB)
        self._socket.setsockopt(zmq.LINGER, 0)
        self._socket.bind(endpoint)

    def publish(self, payload: Dict[str, Any]) -> None:
        self._socket.send_string(json.dumps(payload))

    def close(self) -> None:
        self._socket.close()