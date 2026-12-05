using System;
using UnityEngine;
using UnityEngine.UIElements;
using Debug = UnityEngine.Debug;

public class Menu : MonoBehaviour
{
    [Header("References")]
    [SerializeField] private ZmqSubscriber zmqSubscriber;

    [Header("Mesa Engine Config")]
    [SerializeField] private bool autoLaunchPython = true;
    [SerializeField] private string agentsEngineFolder = "../../../agents_engine";
    [SerializeField] private string entryScript = "main.py";

    private string venvPythonRelativePath;
    public event Action OnSimulationRestarted;

    private VisualElement root;
    private Slider vehicles;
    private Slider pedestrians;
    private Button restartSimulation;
    private MesaEngineManager _engine;

    private static string ResolveVenvPath()
    {
        bool isMacOrLinux =
            Application.platform == RuntimePlatform.OSXEditor ||
            Application.platform == RuntimePlatform.OSXPlayer ||
            Application.platform == RuntimePlatform.LinuxEditor ||
            Application.platform == RuntimePlatform.LinuxPlayer;

        return isMacOrLinux ? ".venv/bin/python3" : ".venv/Scripts/python.exe";
    }

    private void Awake()
    {
        _engine = new MesaEngineManager();
        if (autoLaunchPython)
        {
            venvPythonRelativePath = ResolveVenvPath();
            _engine.Start(GetUnityRoot(), agentsEngineFolder, venvPythonRelativePath, entryScript, 100, 100);
            Debug.Log($".venv path: {venvPythonRelativePath}");
        }
    }

    private void OnEnable()
    {
        root = GetComponent<UIDocument>().rootVisualElement;
        root.style.display = DisplayStyle.None;

        vehicles = root.Q<Slider>("Vehicles");
        pedestrians = root.Q<Slider>("Pedestrians");
        restartSimulation = root.Q<Button>("Restart-Simulation");
        restartSimulation.clicked += RestartSimulation;
    }

    private void OnDisable()
    {
        if (restartSimulation != null)
        {
            restartSimulation.clicked -= RestartSimulation;
        }
    }

    private void Update()
    {
        if (Input.GetKeyDown(KeyCode.Escape))
            root.style.display = root.style.display == DisplayStyle.None ? DisplayStyle.Flex : DisplayStyle.None;
    }

    private void OnApplicationQuit() => _engine.Stop();
    private void OnDestroy() => _engine.Stop();

    private void RestartSimulation()
    {
        int v = Mathf.RoundToInt(vehicles.value);
        int p = Mathf.RoundToInt(pedestrians.value);
        
        Debug.Log($"<color=yellow>Vehicles: {v}</color>");
        Debug.Log($"<color=yellow>Pedestrians: {p}</color>");

        if (zmqSubscriber != null)
            zmqSubscriber.StopListener();
        _engine.Stop();
        OnSimulationRestarted?.Invoke();

        if (autoLaunchPython)
        {
            _engine.Start(GetUnityRoot(), agentsEngineFolder, venvPythonRelativePath, entryScript, v, p);
        }

        if (zmqSubscriber != null)
            zmqSubscriber.StartListener();

        root.style.display = DisplayStyle.None;
    }

    private static string GetUnityRoot() => System.IO.Directory.GetParent(Application.dataPath).FullName;
}