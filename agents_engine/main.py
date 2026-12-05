"""Headless CLI runner that steps the PR-City Mesa model and streams state to Unity over ZeroMQ.

Usage:
    python main.py [n_vehicles] [n_pedestrians]

Defaults to 10 vehicles and 10 pedestrians when command-line arguments are omitted.
"""

import sys
import time
from model.model import PRCityModel
from server.publisher import CityStatePublisher
from server.serialiser import serialise_model_state
from utils.logger import logger

if __name__ == "__main__":
    vehicles: int = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    pedestrians: int = int(sys.argv[2]) if len(sys.argv) > 2 else 10

    model: PRCityModel = PRCityModel(n_vehicles=vehicles, n_pedestrians=pedestrians)
    publisher: CityStatePublisher = CityStatePublisher(model=model)

    tick: int = 0
    try:
        while model.running:
            time.sleep(0.2)
            model.step()
            tick += 1
            payload = serialise_model_state(model, tick)
            publisher.publish(payload)
        publisher.publish({"finished": True})
        logger.info("MESA SIMULATION TERMINATED")
        time.sleep(0.2)
    finally:
        publisher.close()