# import time

# from model.model import PRCityModel
# from connection.publisher import CityStatePublisher
# from connection.serialiser import serialise_model_state

# def main() -> None:
#     model = PRCityModel(n_vehicles=10)
#     publisher = CityStatePublisher("tcp://127.0.0.1:5555")
#     tick_interval = 0.5

#     try:
#         tick = 0
#         while True:
#             model.step()
#             tick += 1
#             publisher.publish(serialise_model_state(model, tick))
#             time.sleep(tick_interval)
#     except KeyboardInterrupt:
#         pass
#     finally:
#         publisher.close()


# if __name__ == "__main__":
#     main()
from model.model import PRCityModel

if __name__ == "__main__":
    model: PRCityModel = PRCityModel(n_vehicles=10, n_pedestrians=10)