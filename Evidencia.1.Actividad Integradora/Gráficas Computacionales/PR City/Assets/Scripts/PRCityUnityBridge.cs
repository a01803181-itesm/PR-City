using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
// using System.Numerics;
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
    public List<MobileAgentDto> vehicles;
    public List<MobileAgentDto> pedestrians;
    public List<TrafficLightDto> vtls;
    public List<TrafficLightDto> ptls;
}

public class PRCityUnityBridge : MonoBehaviour
{
    [Header("ZeroMQ")]
    [SerializeField] private string endpoint = "tcp://127.0.0.1:5555";

    [Header("Prefabs")]
    [SerializeField] private GameObject vehiclePrefab;
    [SerializeField] private GameObject pedestrianPrefab;
    [SerializeField] private GameObject vtlPrefab;
    [SerializeField] private GameObject ptlPrefab;

    [Header("Mapa")]
    [SerializeField] private Transform mapOrigin;
    [SerializeField] private float cellCenterOffset = 0.5f;
    [SerializeField] private LayerMask surfaceMask = ~0;
    [SerializeField] private float rayHeight = 25f;

    [Header("Autos")]
    [SerializeField] private GameObject vehiclePrefab1;
    [SerializeField] private GameObject vehiclePrefab2;
    [SerializeField] private GameObject vehiclePrefab3;
    [SerializeField] private GameObject vehiclePrefab4;

    [Header("Pedestrians")]
    [SerializeField] private GameObject pedestrianPrefab1;
    [SerializeField] private GameObject pedestrianPrefab2;
    

    private readonly ConcurrentQueue<string> _queue = new ConcurrentQueue<string>();
    private readonly Dictionary<int, GameObject> _vehicles = new Dictionary<int, GameObject>();
    private readonly Dictionary<int, GameObject> _pedestrians = new Dictionary<int, GameObject>();
    private readonly Dictionary<int, GameObject> _vtls = new Dictionary<int, GameObject>();
    private readonly Dictionary<int, GameObject> _ptls = new Dictionary<int, GameObject>();


    private Thread _thread;
    private volatile bool _running;
    private int _lastTick = -1;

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
        string latest = null;
        while(_queue.TryDequeue(out string msg))
        {
            latest = msg;
        }

        if (string.IsNullOrEmpty(latest)) return;

        CityStatePayloadDto state = JsonUtility.FromJson<CityStatePayloadDto>(latest);
        if (state == null) return;

        // SyncMobileGroup(state.vehicles, _vehicles, vehiclePrefab, "Vehicle");
        SyncMobileGroup(state.vehicles, _vehicles, "Vehicle");
        // SyncMobileGroup(state.pedestrians, _pedestrians, pedestrianPrefab, "Pedestrian");
        SyncMobileGroup(state.pedestrians, _pedestrians, "Pedestrian");

        // SyncLightGroup(state.vtls, _vtls, vtlPrefab, "VTL");
        SyncLightGroup(state.vtls, _vtls, "VTL");
        // SyncLightGroup(state.ptls, _ptls, ptlPrefab, "PTL");
        SyncLightGroup(state.ptls, _ptls, "PTL");
    }

    // private void SyncMobileGroup(
    //     List<MobileAgentDto> items,
    //     Dictionary<int, GameObject> pool,
    //     GameObject prefab,
    //     string prefix)
    // {
    //     if (items == null || prefab == null) return;

    //     HashSet<int> seen = new HashSet<int>();
    //     foreach (var dto in items)
    //     {
    //         seen.Add(dto.id);
    //         if (!pool.TryGetValue(dto.id, out GameObject go))
    //         {
    //             go = Instantiate(prefab, transform);
    //             go.name = $"{prefix}_{dto.id}";
    //             pool[dto.id] = go;
    //         }

    //         if (!go.activeSelf) go.SetActive(true);
    //         go.transform.position = GridToWorld(dto.x, dto.z);
    //         go.transform.rotation = SideToRotation(dto.direction);
    //     }

    //     foreach (var kvp in pool)
    //     {
    //         if (!seen.Contains(kvp.Key))
    //         {
    //             kvp.Value.SetActive(false);
    //         }
    //     }
    // }

    // ------------------ PRUEBA ------------------

    private void SyncMobileGroup(
        List<MobileAgentDto> items,
        Dictionary<int, GameObject> pool,
        string prefix)
    {
        if (items == null) return;

        HashSet<int> seen = new HashSet<int>();
        foreach (var dto in items)
        {
            
            seen.Add(dto.id);
            bool isNew = false;

            if (!pool.TryGetValue(dto.id, out GameObject go))
            {

                GameObject prefab = PickMobilePrefab(prefix);
                if (prefab == null) continue;

                go = Instantiate(prefab, transform);
                go.name = $"{prefix}_{dto.id}";
                pool[dto.id] = go;
                isNew = true;
            }

            if (!go.activeSelf) go.SetActive(true);

            Vector3 nextPos = GridToWorld(dto.x, dto.z);



            if (prefix == "Vehicle")
            {
                if (isNew)
                {
                    go.transform.rotation = SideToRotation(dto.direction, "Vehicle");
                }
                else
                {
                    UnityEngine.Vector3 moveDir = nextPos - go.transform.position;
                    moveDir.y = 0f;

                    if (moveDir.sqrMagnitude > 0.0001f)
                    {
                        go.transform.rotation = UnityEngine.Quaternion.LookRotation(moveDir.normalized, Vector3.up);
                    }
                    else
                    {
                        go.transform.rotation = SideToRotation(dto.direction, "Vehicle");
                    }
                }
            }
            else if (prefix == "Pedestrian")
            {
                // go.transform.rotation = SideToRotation(dto.direction, "Pedestrian");
                if (isNew)
                {
                    go.transform.rotation = SideToRotation(dto.direction, "Pedestrian");
                }
                else
                {
                    Vector3 moveDir = nextPos - go.transform.position;
                    moveDir.y = 0f;

                    if (moveDir.sqrMagnitude > 0.0001f)
                    {
                        go.transform.rotation = Quaternion.LookRotation(moveDir.normalized, Vector3.up);
                    }
                    else
                    {
                        go.transform.rotation = SideToRotation(dto.direction, "Pedestrian");
                    }
                }
            }
            go.transform.position = nextPos;
        }

        foreach (var kvp in pool)
        {
            if (!seen.Contains(kvp.Key))
            {
                kvp.Value.SetActive(false);
            }
        }
    }


    private GameObject PickMobilePrefab(string prefix)
    {
        if (prefix == "Vehicle")
        {
            int n_auto = UnityEngine.Random.Range(1, 5);
            return n_auto switch
            {
                1 => vehiclePrefab1,
                2 => vehiclePrefab2,
                3 => vehiclePrefab3,
                4 => vehiclePrefab4,
                _ => vehiclePrefab1
            };
        }
        else
        {
            int n_pedestrian = UnityEngine.Random.Range(1, 3);
            return n_pedestrian == 1 ? pedestrianPrefab1 : pedestrianPrefab2;
        }
    }

    private void SyncLightGroup(
        List<TrafficLightDto> items,
        Dictionary<int, GameObject> pool,
        string prefix)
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

            if (prefix == "VTL")
                {
                    go.transform.position = GridToWorld(dto.x, dto.z, 1f);
                    go.transform.rotation = SideToRotation(dto.direction, "VTL");
                }
                else
                {
                    go.transform.position = GridToWorld(dto.x, dto.z);
                    go.transform.rotation = SideToRotation(dto.direction, "PTL");
                }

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

    // private Vector3 GridToWorld(int gridX, int gridZ)
    // {
    //     Vector3 local = new Vector3(gridX + cellCenterOffset, 0f, gridZ + cellCenterOffset);
    //     Vector3 worldPos = mapOrigin != null ? mapOrigin.TransformPoint(local) : local;

    //     Vector3 origin = new Vector3(worldPos.x, worldPos.y + rayHeight, worldPos.z);
    //     if (Physics.Raycast(origin, Vector3.down, out RaycastHit hit, rayHeight * 2f, surfaceMask))
    //     {
    //         worldPos.y = hit.point.y;
    //     }
    //     return worldPos;
    // }

    // ------------------ PRUEBA ------------------

    private Vector3 GridToWorld(int gridX, int gridZ, float gridY = 0)
    {
        Vector3 local = new Vector3(gridX + cellCenterOffset, gridY, gridZ + cellCenterOffset);
        Vector3 worldPos = mapOrigin != null ? mapOrigin.TransformPoint(local) : local;

        Vector3 origin = new Vector3(worldPos.x, worldPos.y + rayHeight, worldPos.z);
        if (Physics.Raycast(origin, Vector3.down, out RaycastHit hit, rayHeight * 2f, surfaceMask))
        {
            worldPos.y = hit.point.y + gridY;
        }
        return worldPos;
    }

    private Quaternion SideToRotation(string side, string prefix)
    {

        if (prefix == "Pedestrian")
        {
            switch (side)
            {
                case "X_POSITIVE": return Quaternion.Euler(0f, -90f, 0f);
                case "X_NEGATIVE": return Quaternion.Euler(0f, 90f, 0f);
                case "Z_POSITIVE": return Quaternion.Euler(0f, 180f, 0f);
                case "Z_NEGATIVE": return Quaternion.Euler(0f, 0f, 0f);
                default: return Quaternion.identity;
            }
        }
        else
        {
            switch (side)
            {
                case "X_POSITIVE": return Quaternion.Euler(0f, -90f, 0f);
                case "X_NEGATIVE": return Quaternion.Euler(0f, 90f, 0f);
                case "Z_POSITIVE": return Quaternion.Euler(0f, 180f, 0f);
                case "Z_NEGATIVE": return Quaternion.Euler(0f, 0f, 0f);
                default: return Quaternion.identity;
            }
        }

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
        
        if (prefix == "PTL")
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
