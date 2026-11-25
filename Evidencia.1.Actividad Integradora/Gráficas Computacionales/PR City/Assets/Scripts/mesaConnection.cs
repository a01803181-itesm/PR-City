using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Threading;
using NetMQ;
using NetMQ.Sockets;
using UnityEngine;

[Serializable] public class AgentData { public int id; public string type; public int x; public int y; public string state; public string dir; }
[Serializable] public class EventData { public string type; public int id; public int target; }
[Serializable] public class StepRequest { public string cmd; }
[Serializable] public class StepReply { public int tick; public AgentData[] agents; public EventData[] events; public string error; }

public class PythonBridge : MonoBehaviour
{
    public string address = "tcp://127.0.0.1:5555";
    public float stepInterval = 0.5f;   // segundos entre pasos
    public float cellSize = 1f;         // tamaño de una celda en unidades de Unity

    Thread worker;
    volatile bool running;
    readonly ConcurrentQueue<string> outbox = new ConcurrentQueue<string>(); // requests hacia Python
    readonly ConcurrentQueue<string> inbox = new ConcurrentQueue<string>();  // respuestas de Python
    float timer;
    bool waitingReply;

    // Objetos en escena por id de agente
    readonly Dictionary<int, GameObject> objetos = new Dictionary<int, GameObject>();

    void Start()
    {
        AsyncIO.ForceDotNet.Force();   // necesario para NetMQ en Unity
        running = true;
        worker = new Thread(NetLoop) { IsBackground = true };
        worker.Start();
    }

    // Hilo de red: manda un request, espera la respuesta y la pasa al hilo principal
    void NetLoop()
    {
        using (var sock = new RequestSocket())
        {
            sock.Connect(address);
            while (running)
            {
                if (outbox.TryDequeue(out string req))
                {
                    sock.SendFrame(req);
                    if (sock.TryReceiveFrameString(TimeSpan.FromSeconds(5), out string resp))
                        inbox.Enqueue(resp);
                    else
                        inbox.Enqueue("{\"error\":\"timeout\"}");
                }
                else Thread.Sleep(5);
            }
        }
    }

    void Update()
    {
        // 1) procesar respuesta si llegó
        if (inbox.TryDequeue(out string json))
        {
            waitingReply = false;
            var reply = JsonUtility.FromJson<StepReply>(json);
            if (!string.IsNullOrEmpty(reply.error)) Debug.LogWarning("Python: " + reply.error);
            else Aplicar(reply);
        }

        // 2) pedir el siguiente paso
        timer += Time.deltaTime;
        if (!waitingReply && timer >= stepInterval)
        {
            timer = 0f;
            outbox.Enqueue(JsonUtility.ToJson(new StepRequest { cmd = "step" }));
            waitingReply = true;
        }
    }

    void Aplicar(StepReply r)
    {
        if (r.agents != null)
        {
            foreach (var a in r.agents)
            {
                if (!objetos.TryGetValue(a.id, out GameObject go))
                {
                    go = CrearObjeto(a);
                    objetos[a.id] = go;
                }

                // Celda (x, y) de Mesa -> (x, z) de Unity. Ajusta si tu mapa está invertido o desfasado.
                go.transform.position = new Vector3(a.x * cellSize, go.transform.position.y, a.y * cellSize);

                // TODO: semáforos -> cambiar color/material según a.state
                // TODO: coches -> rotar según a.dir
            }
        }

        if (r.events != null)
        {
            foreach (var ev in r.events)
            {
                Debug.Log($"Evento de Mesa: {ev.type} id={ev.id} target={ev.target}");
                // TODO: reaccionar al evento (por ejemplo "light_change")
            }
        }
    }

    GameObject CrearObjeto(AgentData a)
    {
        // TODO: instanciar los prefabs reales según a.type ("Vehicle", "VTL", "PTL")
        var go = GameObject.CreatePrimitive(PrimitiveType.Cube);
        go.name = $"{a.type}_{a.id}";
        return go;
    }

    void OnDestroy()
    {
        running = false;
        worker?.Join(500);
        NetMQConfig.Cleanup(false);   // evita que Unity se congele al parar el Play
    }
}