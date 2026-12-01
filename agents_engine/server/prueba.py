# import time
# from server.publisher import CityStatePublisher
# from server.serialiser import serialise_model_state
# from model.model import PRCityModel

# def main(
#         n_vehicles: int = 10,
#         n_pedestrians: int = 10,
#         steps: int = 300,
#         tick_delay: float = 0.15,
#         endpoint: str = "tcp://127.0.0.1:5555",
# ) -> None:
#     model = PRCityModel(n_vehicles=n_vehicles, n_pedestrians=n_pedestrians)
#     publisher = CityStatePublisher(endpoint=endpoint)


#     time.sleep(1.0)

#     try:
#         for tick in range(steps):
#             model.step()
#             payload = serialise_model_state(model, tick)
#             publisher.publish(payload)
#             time.sleep(tick_delay)
#     finally:
#         publisher.close()


# if __name__ == '__main__':
#     main()

import time
from server.publisher import CityStatePublisher
from server.serialiser import serialise_model_state
from model.model import PRCityModel

if __name__ == "__main__":
    model = PRCityModel(n_vehicles=10, n_pedestrians=10)
    publisher = CityStatePublisher(endpoint="tcp://127.0.0.1:5555")

    time.sleep(1.0)

    try:
        for tick in range(300):
            model.step()
            payload = serialise_model_state(model, tick)
            publisher.publish(payload)
            time.sleep(0.15)
    finally:
        publisher.close()