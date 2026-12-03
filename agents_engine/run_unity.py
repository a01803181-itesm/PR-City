import time
from server.publisher import CityStatePublisher
from server.serialiser import serialise_model_state
from model.model import PRCityModel

if __name__ == "__main__":
    model = PRCityModel(n_vehicles=500, n_pedestrians=500)
    publisher = CityStatePublisher(endpoint="tcp://127.0.0.1:5555")

    time.sleep(1.0)

    try:
        for tick in range(300):
            model.step()
            payload = serialise_model_state(model, tick)
            publisher.publish(payload)
            time.sleep(1)
    finally:
        publisher.close()