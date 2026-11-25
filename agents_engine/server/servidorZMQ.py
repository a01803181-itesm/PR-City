"""
SERVIDOR PARA LINKEAR UNITY CON MESA
"""
import json
import zmq

from model.model import PRCityModel

ADDRESS = "tcp://127.0.0.1:5555"


def crear_modelo():
    return PRCityModel()


def serializar_agentes(model):
    """Convierte los agentes de mesa en JSONs"""
    datos = []
    for agent in model.agents:
        cell = getattr(agent, "cell", None)
        if cell is None:
            continue
        x, y = cell.coordinate
        datos.append({
            "id": int(agent.unique_id),
            "type": type(agent).__name__,       
            "x": int(x),
            "y": int(y),
            "state": str(getattr(agent, "state", "")),
            "dir": str(getattr(agent, "direction", "")),
        })
    return datos

def eventos_para_unity(model):
    """Funcion para mandar la informacion a unity"""
    outbox = getattr(model, "outbox", None)
    if outbox is None:
        return []
    salida = list(outbox)
    outbox.clear()
    return salida


def main():
    ctx = zmq.Context()
    sock = ctx.socket(zmq.REP)
    sock.bind(ADDRESS)
    print(f"Servidor escuchando en {ADDRESS}")

    model = crear_modelo()

    while True:
        msg = json.loads(sock.recv_string())
        cmd = msg.get("cmd")

        if cmd == "ping":
            reply = {"pong": True}

        elif cmd == "reset":
            model = crear_modelo()
            reply = {"tick": 0, "agents": serializar_agentes(model), "events": []}

        elif cmd == "step":
            model.step()
            reply = {
                "tick": int(model.time),
                "agents": serializar_agentes(model),
                "events": eventos_para_unity(model),
            }

        else:
            reply = {"error": f"comando desconocido: {cmd}"}

        sock.send_string(json.dumps(reply))


if __name__ == "__main__":
    main()