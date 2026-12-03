import sys
from model.model import PRCityModel

if __name__ == "__main__":
    model: PRCityModel = PRCityModel(n_vehicles=int(sys.argv[1]) if sys.argv[1] else 10, n_pedestrians=int(sys.argv[2]) if sys.argv[2] else 10)