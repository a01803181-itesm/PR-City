using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Threading;
using NetMQ;
using NetMQ.Sockets;
using UnityEngine;

[Serializable]
public class MobileAgentDto
{
    public int id;
    public int x;
    public int z;
    public string direction;
    public bool wait;
    public bool arrived;
    public string cell_type;
}

[Serializable]
public class TrafficLightDto
{
    public int id;
    public int index;
    public int x;
    public int z;
    public string direction;
    public string light;
}

[Serializable]
public class CityStatePayloadDto
{
    public int tick;
    public bool finished;
    public List<MobileAgentDto> vehicles;
    public List<MobileAgentDto> pedestrians;
    public List<TrafficLightDto> vtls;
    public List<TrafficLightDto> ptls;
}

public class PRCityUnityBridge : MonoBehaviour
{
    [Header("Menu")]
    [SerializeField] private Menu menu;
    [Header("ZeroMQ")]
    [SerializeField] private string endpoint = "tcp://127.0.0.1:5555";

    [Header("Prefabs Semáforos")]
    [SerializeField] private GameObject vtlPrefab;
    [SerializeField] private GameObject ptlPrefab;

    [Header("Mapa")]
    [SerializeField] private Transform mapOrigin;
    [SerializeField] private float cellCenterOffset = 0.5f;
    [SerializeField] private LayerMask roadAndSidewalkMask = ~0;
    [SerializeField] private float rayHeight = 25f;

    [Header("Autos")]
    [SerializeField] private GameObject vehiclePrefab1;
    [SerializeField] private GameObject vehiclePrefab2;
    [SerializeField] private GameObject vehiclePrefab3;
    [SerializeField] private GameObject vehiclePrefab4;
    [SerializeField] private float vehicleSpeed = 14f;

    [Header("Peatones y Puente")]
    [SerializeField] private GameObject pedestrianPrefab1;
    [SerializeField] private GameObject pedestrianPrefab2;
    [SerializeField] private float pedestrianSpeed = 5f;
    [SerializeField] private float bridgeElevation = 3.5f;
    [SerializeField] private string bridgeCellType = "FOOTBRIDGE";


    // Prueba para colisiones de autos
    [Header("Separación Laeral Autos")]
    [SerializeField] private float cellSize = 1f;
    [SerializeField] private float offsetCarril = 0.25f;
    [SerializeField] private float detectionRadius = 0.85f;

    private readonly ConcurrentQueue<string> _queue = new();
    private readonly Dictionary<int, GameObject> _vehicles = new();
    private readonly Dictionary<int, GameObject> _pedestrians = new();
    private readonly Dictionary<int, GameObject> _vtls = new();
    private readonly Dictionary<int, GameObject> _ptls = new();

    private readonly Dictionary<int, Vector3> _vehicleTargets = new();
    private readonly Dictionary<int, Vector3> _pedestrianTargets = new();

    private Thread _thread;
    private volatile bool _running;
    private int _lastTick = -1;
    private bool _hasFinished;

    private void OnEnable()
    {
        if (menu != null)
        {
            menu.OnSimulationRestarted += HandleSimulationRestarted;
        }
    }

    private void OnDisable()
    {
        if (menu != null)
        {
            menu.OnSimulationRestarted -= HandleSimulationRestarted;
        }
    }

    public void HandleSimulationRestarted()
    {
        while (_queue.TryDequeue(out _)) { }
        _lastTick = -1;
        DestroyAndClear(_vehicles);
        DestroyAndClear(_pedestrians);
        DestroyAndClear(_vtls);
        DestroyAndClear(_ptls);

        _vehicleTargets.Clear();
        _pedestrianTargets.Clear();
    }

    private void DestroyAndClear(Dictionary<int, GameObject> pool)
    {
        foreach (var kvp in pool)
        {
            if (kvp.Value != null)
            {
                Destroy(kvp.Value);
            }
        }
        pool.Clear();
    }

    private void Start()
    {
        _running = true;
        _thread = new Thread(ReceiveLoop) { IsBackground = true };
        _thread.Start();
    }

    private void ReceiveLoop()
    {
        AsyncIO.ForceDotNet.Force();
        using (var sub = new SubscriberSocket())
        {
            sub.Options.ReceiveHighWatermark = 50;
            sub.Connect(endpoint);
            sub.Subscribe("");

            while (_running)
            {
                if (sub.TryReceiveFrameString(TimeSpan.FromMilliseconds(50), out string json))
                {
                    _queue.Enqueue(json);
                }
            }
        }
        NetMQConfig.Cleanup();
    }

    private void Update()
    {
        string latestStateJson = null;
        bool finishedReceived = false;
        
        while (_queue.TryDequeue(out string msg))
        {
            if (string.IsNullOrEmpty(msg)) continue;

            if (msg.Contains("\"finished\""))
            {
                CityStatePayloadDto endMsg = JsonUtility.FromJson<CityStatePayloadDto>(msg);
                if (endMsg != null && endMsg.finished)
                {
                    finishedReceived = true;
                    continue;
                }
            }
            latestStateJson = msg;
        }

        if (!string.IsNullOrEmpty(latestStateJson))
        {
            CityStatePayloadDto state = JsonUtility.FromJson<CityStatePayloadDto>(latestStateJson);
            if (state != null && state.tick > _lastTick)
            {
                _lastTick = state.tick;
                SyncVehicles(state.vehicles);
                SyncPedestrians(state.pedestrians);
                SyncLightGroup(state.vtls, _vtls, "VTL");
                SyncLightGroup(state.ptls, _ptls, "PTL");
            }
        }

        MoveSmoothly(_vehicles, _vehicleTargets, vehicleSpeed);
        MoveSmoothly(_pedestrians, _pedestrianTargets, pedestrianSpeed);

        if (finishedReceived && !_hasFinished)
        {
            _hasFinished = true;
            Debug.Log($"[PR-City] <color=green> Simulation finished notification received from Mesa.</color>");
            EndManager.Enviar("X");
        }
    }

    private void SyncVehicles(List<MobileAgentDto> items)
    {
        if (items == null) return;

        HashSet<int> seen = new HashSet<int>();
        foreach (var dto in items)
        {
            seen.Add(dto.id);
            bool isNew = false;

            if (!_vehicles.TryGetValue(dto.id, out GameObject go))
            {
                GameObject prefab = PickVehiclePrefab();
                if (prefab == null) continue;

                go = Instantiate(prefab, transform);
                go.name = $"Vehicle_{dto.id}";
                _vehicles[dto.id] = go;
                isNew = true;
            }

            if (!go.activeSelf) go.SetActive(true);

            Vector3 baseTarget = GetGroundPosition(dto.x, dto.z, 0f);

            // Vector3 targetPos = GetGroundPosition(dto.x, dto.z, 0f);
            // UpdateFacingRotation(go, targetPos, dto.direction, isNew);
            UpdateFacingRotation(go, baseTarget, dto.direction, isNew);

             //Prueba colisión
            Vector3 lateralOffset = Vector3.zero;
            foreach (var otherKvp in _vehicles)
            {
                if (otherKvp.Key == dto.id) continue;

                GameObject otherGo = otherKvp.Value;
                if (otherGo == null || !otherGo.activeSelf) continue;

                float dist = Vector3.Distance(go.transform.position, otherGo.transform.position);
                if (dist < detectionRadius && dto.id > otherKvp.Key)
                {
                    lateralOffset = go.transform.right * (cellSize * offsetCarril);
                    break;
                }
            }

            Vector3 finalTarget = baseTarget + lateralOffset;
            _vehicleTargets[dto.id] = finalTarget;

            // _vehicleTargets[dto.id] = targetPos;
            // if (isNew) go.transform.position = targetPos;
            if (isNew) go.transform.position = finalTarget;
        }

        DeactivateMissing(_vehicles, _vehicleTargets, seen);
    }

    private void SyncPedestrians(List<MobileAgentDto> items)
    {
        if (items == null) return;

        HashSet<int> seen = new HashSet<int>();
        foreach (var dto in items)
        {
            seen.Add(dto.id);
            bool isNew = false;

            if (!_pedestrians.TryGetValue(dto.id, out GameObject go))
            {
                GameObject prefab = PickPedestrianPrefab();
                if (prefab == null) continue;

                go = Instantiate(prefab, transform);
                go.name = $"Pedestrian_{dto.id}";
                _pedestrians[dto.id] = go;
                isNew = true;
            }

            if (!go.activeSelf) go.SetActive(true);

            bool onBridge = !string.IsNullOrEmpty(dto.cell_type) &&
                            dto.cell_type.Trim().Equals(bridgeCellType, StringComparison.OrdinalIgnoreCase);

            float extraY = onBridge ? bridgeElevation : 0f;
            Vector3 targetPos = GetGroundPosition(dto.x, dto.z, extraY);

            UpdateFacingRotation(go, targetPos, dto.direction, isNew);

            _pedestrianTargets[dto.id] = targetPos;
            if (isNew) go.transform.position = targetPos;
        }

        DeactivateMissing(_pedestrians, _pedestrianTargets, seen);
    }

    private Vector3 GetGroundPosition(int gridX, int gridZ, float extraY)
    {
        Vector3 local = new Vector3(gridX + cellCenterOffset, 0f, gridZ + cellCenterOffset);
        Vector3 worldPos = mapOrigin != null ? mapOrigin.TransformPoint(local) : local;

        Vector3 rayStart = new Vector3(worldPos.x, worldPos.y + rayHeight, worldPos.z);
        if (Physics.Raycast(rayStart, Vector3.down, out RaycastHit hit, rayHeight * 2f, roadAndSidewalkMask))
        {
            worldPos.y = hit.point.y;
        }

        worldPos.y += extraY;
        return worldPos;
    }

    private void UpdateFacingRotation(GameObject go, Vector3 targetPos, string direction, bool isNew)
    {
        if (isNew)
        {
            go.transform.rotation = SideToRotation(direction);
            return;
        }

        Vector3 horizontalDelta = targetPos - go.transform.position;
        horizontalDelta.y = 0f;

        if (horizontalDelta.sqrMagnitude > 0.0001f)
        {
            go.transform.rotation = Quaternion.LookRotation(horizontalDelta.normalized, Vector3.up);
        }
        else
        {
            go.transform.rotation = SideToRotation(direction);
        }
    }

    private void MoveSmoothly(Dictionary<int, GameObject> pool, Dictionary<int, Vector3> targets, float speed)
    {
        foreach (var kvp in pool)
        {
            GameObject go = kvp.Value;
            if (go == null || !go.activeSelf) continue;

            if (targets.TryGetValue(kvp.Key, out Vector3 target))
            {
                go.transform.position = Vector3.MoveTowards(
                    go.transform.position,
                    target,
                    speed * Time.deltaTime
                );
            }
        }
    }

    private void DeactivateMissing(Dictionary<int, GameObject> pool, Dictionary<int, Vector3> targets, HashSet<int> seen)
    {
        foreach (var kvp in pool)
        {
            if (!seen.Contains(kvp.Key))
            {
                kvp.Value.SetActive(false);
                targets.Remove(kvp.Key);
            }
        }
    }

    private GameObject PickVehiclePrefab()
    {
        int n = UnityEngine.Random.Range(1, 5);
        return n switch
        {
            1 => vehiclePrefab1,
            2 => vehiclePrefab2,
            3 => vehiclePrefab3,
            4 => vehiclePrefab4,
            _ => vehiclePrefab1
        };
    }

    private GameObject PickPedestrianPrefab()
    {
        return UnityEngine.Random.Range(1, 3) == 1 ? pedestrianPrefab1 : pedestrianPrefab2;
    }

    private void SyncLightGroup(List<TrafficLightDto> items, Dictionary<int, GameObject> pool, string prefix)
    {
        if (items == null) return;

        HashSet<int> seen = new HashSet<int>();
        foreach (var dto in items)
        {
            seen.Add(dto.id);
            if (!pool.TryGetValue(dto.id, out GameObject go))
            {
                GameObject prefab = prefix == "VTL" ? vtlPrefab : ptlPrefab;
                if (prefab == null) continue;

                go = Instantiate(prefab, transform);
                go.name = $"{prefix}_{dto.id}";
                pool[dto.id] = go;
            }

            if (!go.activeSelf) go.SetActive(true);

            float yOffset = prefix == "VTL" ? 1f : 0f;
            go.transform.position = GetGroundPosition(dto.x, dto.z, yOffset);
            go.transform.rotation = SideToRotation(dto.direction);
            ApplyLightColor(go, dto.light, prefix);
        }

        foreach (var kvp in pool)
        {
            if (!seen.Contains(kvp.Key))
            {
                kvp.Value.SetActive(false);
            }
        }
    }

    private Quaternion SideToRotation(string side)
    {
        return side switch
        {
            "X_POSITIVE" => Quaternion.Euler(0f, -90f, 0f),
            "X_NEGATIVE" => Quaternion.Euler(0f, 90f, 0f),
            "Z_POSITIVE" => Quaternion.Euler(0f, 180f, 0f),
            "Z_NEGATIVE" => Quaternion.Euler(0f, 0f, 0f),
            _ => Quaternion.identity
        };
    }

    private void ApplyLightColor(GameObject lightGo, string lightName, string prefix)
    {
        if (prefix == "VTL")
        {
            Transform red = lightGo.transform.Find("Red");
            Transform yellow = lightGo.transform.Find("Yellow");
            Transform green = lightGo.transform.Find("Green");

            if (red != null) red.gameObject.SetActive(lightName == "RED");
            if (yellow != null) yellow.gameObject.SetActive(lightName == "YELLOW");
            if (green != null) green.gameObject.SetActive(lightName == "GREEN");
        }
        else if (prefix == "PTL")
        {
            Transform red = lightGo.transform.Find("Red");
            Transform green = lightGo.transform.Find("Green");

            if (red != null) red.gameObject.SetActive(lightName == "RED");
            if (green != null) green.gameObject.SetActive(lightName == "GREEN");
        }
    }

    private void OnDestroy()
    {
        _running = false;
        if (_thread != null && _thread.IsAlive)
        {
            _thread.Join(500);
        }
    }
}



// using System;

// using System.Collections.Concurrent;

// using System.Collections.Generic;

// // using System.Numerics;

// using System.Threading;

// using NetMQ;

// using NetMQ.Sockets;

// using UnityEngine;





// [Serializable]

// public class MobileAgentDto

// {

// public int id;

// public int x;

// public int z;

// public string direction;

// public bool wait;

// public bool arrived;

// public string cell_type;

// }



// [Serializable]

// public class TrafficLightDto

// {

// public int id;

// public int index;

// public int x;

// public int z;

// public string direction;

// public string light;

// }



// [Serializable]

// public class CityStatePayloadDto

// {

// public int tick;

// public List<MobileAgentDto> vehicles;

// public List<MobileAgentDto> pedestrians;

// public List<TrafficLightDto> vtls;

// public List<TrafficLightDto> ptls;

// }



// public class PRCityUnityBridge : MonoBehaviour

// {

// [Header("ZeroMQ")]

// [SerializeField] private string endpoint = "tcp://127.0.0.1:5555";



// [Header("Prefabs")]

// [SerializeField] private GameObject vehiclePrefab;

// [SerializeField] private GameObject pedestrianPrefab;

// [SerializeField] private GameObject vtlPrefab;

// [SerializeField] private GameObject ptlPrefab;



// [Header("Mapa")]

// [SerializeField] private Transform mapOrigin;

// [SerializeField] private float cellCenterOffset = 0.5f;

// [SerializeField] private LayerMask surfaceMask = ~0;

// [SerializeField] private float rayHeight = 25f;



// [Header("Autos")]

// [SerializeField] private GameObject vehiclePrefab1;

// [SerializeField] private GameObject vehiclePrefab2;

// [SerializeField] private GameObject vehiclePrefab3;

// [SerializeField] private GameObject vehiclePrefab4;



// [Header("Pedestrians")]

// [SerializeField] private GameObject pedestrianPrefab1;

// [SerializeField] private GameObject pedestrianPrefab2;



// [Header("Puente peatonal")]

// [SerializeField] private float bridgeHeight = 1.5f;

// [SerializeField] private float elevationSpeed = 6.0f;



// [SerializeField] private string bridgeCellType = "FOOTBRIDGE";




// private readonly ConcurrentQueue<string> _queue = new ConcurrentQueue<string>();

// private readonly Dictionary<int, GameObject> _vehicles = new Dictionary<int, GameObject>();

// private readonly Dictionary<int, GameObject> _pedestrians = new Dictionary<int, GameObject>();

// private readonly Dictionary<int, GameObject> _vtls = new Dictionary<int, GameObject>();

// private readonly Dictionary<int, GameObject> _ptls = new Dictionary<int, GameObject>();

// private readonly Dictionary<int, Vector3> _targetPosition = new Dictionary<int, Vector3>();





// private Thread _thread;

// private volatile bool _running;

// private int _lastTick = -1;



// private void Start()

// {

// _running = true;

// _thread = new Thread(ReceiveLoop) { IsBackground = true };

// _thread.Start();

// }



// private void ReceiveLoop()

// {

// AsyncIO.ForceDotNet.Force();

// using (var sub = new SubscriberSocket())

// {

// sub.Options.ReceiveHighWatermark = 50;

// sub.Connect(endpoint);

// sub.Subscribe("");



// while (_running)

// {

// if (sub.TryReceiveFrameString(TimeSpan.FromMilliseconds(50), out string json))

// {

// _queue.Enqueue(json);

// }

// }

// }

// NetMQConfig.Cleanup();

// }



// private void Update()

// {

// string latest = null;

// while (_queue.TryDequeue(out string msg))

// {

// latest = msg;

// }



// if (string.IsNullOrEmpty(latest)) return;



// CityStatePayloadDto state = JsonUtility.FromJson<CityStatePayloadDto>(latest);

// if (state == null) return;



// if (state.tick <= _lastTick) return;

// _lastTick = state.tick;



// SyncMobileGroup(state.vehicles, _vehicles, "Vehicle");

// SyncMobileGroup(state.pedestrians, _pedestrians, "Pedestrian");

// SyncLightGroup(state.vtls, _vtls, "VTL");

// SyncLightGroup(state.ptls, _ptls, "PTL");



// MoveAgentSmoothly(_vehicles);

// MoveAgentSmoothly(_pedestrians);

// }



// // private void SyncMobileGroup(

// // List<MobileAgentDto> items,

// // Dictionary<int, GameObject> pool,

// // GameObject prefab,

// // string prefix)

// // {

// // if (items == null || prefab == null) return;



// // HashSet<int> seen = new HashSet<int>();

// // foreach (var dto in items)

// // {

// // seen.Add(dto.id);

// // if (!pool.TryGetValue(dto.id, out GameObject go))

// // {

// // go = Instantiate(prefab, transform);

// // go.name = $"{prefix}_{dto.id}";

// // pool[dto.id] = go;

// // }



// // if (!go.activeSelf) go.SetActive(true);

// // go.transform.position = GridToWorld(dto.x, dto.z);

// // go.transform.rotation = SideToRotation(dto.direction);

// // }



// // foreach (var kvp in pool)

// // {

// // if (!seen.Contains(kvp.Key))

// // {

// // kvp.Value.SetActive(false);

// // }

// // }

// // }



// // ------------------ PRUEBA ------------------



// private void SyncMobileGroup(

// List<MobileAgentDto> items,

// Dictionary<int, GameObject> pool,

// string prefix)

// {

// if (items == null) return;



// HashSet<int> seen = new HashSet<int>();

// foreach (var dto in items)

// {


// seen.Add(dto.id);

// bool isNew = false;



// if (!pool.TryGetValue(dto.id, out GameObject go))

// {



// GameObject prefab = PickMobilePrefab(prefix);

// if (prefab == null) continue;



// go = Instantiate(prefab, transform);

// go.name = $"{prefix}_{dto.id}";

// pool[dto.id] = go;

// isNew = true;

// }



// if (!go.activeSelf) go.SetActive(true);



// Vector3 nextPos = GridToWorld(dto.x, dto.z);







// if (prefix == "Vehicle")

// {

// if (isNew)

// {

// go.transform.rotation = SideToRotation(dto.direction, "Vehicle");

// }

// else

// {

// UnityEngine.Vector3 moveDir = nextPos - go.transform.position;

// moveDir.y = 0f;



// if (moveDir.sqrMagnitude > 0.0001f)

// {

// go.transform.rotation = UnityEngine.Quaternion.LookRotation(moveDir.normalized, Vector3.up);

// }

// else

// {

// go.transform.rotation = SideToRotation(dto.direction, "Vehicle");

// }

// }

// }

// else if (prefix == "Pedestrian")

// {

// float heightOffset = GetHeight(dto.cell_type);

// Console.WriteLine(heightOffset.ToString());

// nextPos = GridToWorld(dto.x, dto.z, heightOffset);



// // go.transform.rotation = SideToRotation(dto.direction, "Pedestrian");

// if (isNew)

// {

// go.transform.rotation = SideToRotation(dto.direction, "Pedestrian");

// }

// else

// {

// Vector3 moveDir = nextPos - go.transform.position;

// moveDir.y = 0f;



// if (moveDir.sqrMagnitude > 0.0001f)

// {

// go.transform.rotation = Quaternion.LookRotation(moveDir.normalized, Vector3.up);

// }

// else

// {

// go.transform.rotation = SideToRotation(dto.direction, "Pedestrian");

// }



// _targetPosition[dto.id] = nextPos;

// if (isNew)

// {

// go.transform.position = nextPos;

// }

// }

// }

// go.transform.position = nextPos;

// }



// foreach (var kvp in pool)

// {

// if (!seen.Contains(kvp.Key))

// {

// kvp.Value.SetActive(false);

// }

// }

// }





// private GameObject PickMobilePrefab(string prefix)

// {

// if (prefix == "Vehicle")

// {

// int n_auto = UnityEngine.Random.Range(1, 5);

// return n_auto switch

// {

// 1 => vehiclePrefab1,

// 2 => vehiclePrefab2,

// 3 => vehiclePrefab3,

// 4 => vehiclePrefab4,

// _ => vehiclePrefab1

// };

// }

// else

// {

// int n_pedestrian = UnityEngine.Random.Range(1, 3);

// return n_pedestrian == 1 ? pedestrianPrefab1 : pedestrianPrefab2;

// }

// }



// private void SyncLightGroup(

// List<TrafficLightDto> items,

// Dictionary<int, GameObject> pool,

// string prefix)

// {

// if (items == null) return;



// HashSet<int> seen = new HashSet<int>();

// foreach (var dto in items)

// {

// seen.Add(dto.id);

// if (!pool.TryGetValue(dto.id, out GameObject go))

// {



// GameObject prefab = prefix == "VTL" ? vtlPrefab : ptlPrefab;

// if (prefab == null) continue;



// go = Instantiate(prefab, transform);

// go.name = $"{prefix}_{dto.id}";

// pool[dto.id] = go;

// }



// if (!go.activeSelf) go.SetActive(true);



// if (prefix == "VTL")

// {

// go.transform.position = GridToWorld(dto.x, dto.z, 1f);

// go.transform.rotation = SideToRotation(dto.direction, "VTL");

// }

// else

// {

// go.transform.position = GridToWorld(dto.x, dto.z);

// go.transform.rotation = SideToRotation(dto.direction, "PTL");

// }



// ApplyLightColor(go, dto.light, prefix);



// }



// foreach (var kvp in pool)

// {

// if (!seen.Contains(kvp.Key))

// {

// kvp.Value.SetActive(false);

// }

// }

// }



// // private Vector3 GridToWorld(int gridX, int gridZ)

// // {

// // Vector3 local = new Vector3(gridX + cellCenterOffset, 0f, gridZ + cellCenterOffset);

// // Vector3 worldPos = mapOrigin != null ? mapOrigin.TransformPoint(local) : local;



// // Vector3 origin = new Vector3(worldPos.x, worldPos.y + rayHeight, worldPos.z);

// // if (Physics.Raycast(origin, Vector3.down, out RaycastHit hit, rayHeight * 2f, surfaceMask))

// // {

// // worldPos.y = hit.point.y;

// // }

// // return worldPos;

// // }



// // ------------------ PRUEBA ------------------



// private Vector3 GridToWorld(int gridX, int gridZ, float gridY = 0)

// {

// Vector3 local = new Vector3(gridX + cellCenterOffset, gridY, gridZ + cellCenterOffset);

// Vector3 worldPos = mapOrigin != null ? mapOrigin.TransformPoint(local) : local;



// Vector3 origin = new Vector3(worldPos.x, worldPos.y + rayHeight, worldPos.z);

// if (Physics.Raycast(origin, Vector3.down, out RaycastHit hit, rayHeight * 2f, surfaceMask))

// {

// worldPos.y = hit.point.y + gridY;

// }

// return worldPos;

// }



// private Quaternion SideToRotation(string side, string prefix)

// {



// if (prefix == "Pedestrian")

// {

// switch (side)

// {

// case "X_POSITIVE": return Quaternion.Euler(0f, -90f, 0f);

// case "X_NEGATIVE": return Quaternion.Euler(0f, 90f, 0f);

// case "Z_POSITIVE": return Quaternion.Euler(0f, 180f, 0f);

// case "Z_NEGATIVE": return Quaternion.Euler(0f, 0f, 0f);

// default: return Quaternion.identity;

// }

// }

// else

// {

// switch (side)

// {

// case "X_POSITIVE": return Quaternion.Euler(0f, -90f, 0f);

// case "X_NEGATIVE": return Quaternion.Euler(0f, 90f, 0f);

// case "Z_POSITIVE": return Quaternion.Euler(0f, 180f, 0f);

// case "Z_NEGATIVE": return Quaternion.Euler(0f, 0f, 0f);

// default: return Quaternion.identity;

// }

// }



// }



// private void ApplyLightColor(GameObject lightGo, string lightName, string prefix)

// {



// if (prefix == "VTL")

// {

// Transform red = lightGo.transform.Find("Red");

// Transform yellow = lightGo.transform.Find("Yellow");

// Transform green = lightGo.transform.Find("Green");



// if (red != null) red.gameObject.SetActive(lightName == "RED");

// if (yellow != null) yellow.gameObject.SetActive(lightName == "YELLOW");

// if (green != null) green.gameObject.SetActive(lightName == "GREEN");

// }


// if (prefix == "PTL")

// {

// Transform red = lightGo.transform.Find("Red");

// Transform green = lightGo.transform.Find("Green");



// if (red != null) red.gameObject.SetActive(lightName == "RED");

// if (green != null) green.gameObject.SetActive(lightName == "GREEN");

// }

// }



// private void OnDestroy()

// {

// _running = false;

// if (_thread != null && _thread.IsAlive)

// {

// _thread.Join(500);

// }

// }



// private float GetHeight(string cellType)

// {

// if (string.IsNullOrEmpty(cellType)) return 0;



// if (cellType == bridgeCellType)

// {

// return bridgeHeight;

// }



// // // Esto se usará despues ya cuando funcione bien, es para que suban los peatones únicamente si usan el puente

// // if (cellType == elevatorCellType)

// // {

// // return bridgeHeight;

// // }



// return 0f;

// }





// private void MoveAgentSmoothly(Dictionary<int, GameObject> pool)

// {

// foreach (var kvp in pool)

// {

// GameObject go = kvp.Value;

// if (go == null || !go.activeSelf) continue;



// if (_targetPosition.TryGetValue(kvp.Key, out Vector3 target))

// {

// go.transform.position = Vector3.MoveTowards(

// go.transform.position,

// target,

// elevationSpeed * Time.deltaTime

// );

// }

// }

// }

// }