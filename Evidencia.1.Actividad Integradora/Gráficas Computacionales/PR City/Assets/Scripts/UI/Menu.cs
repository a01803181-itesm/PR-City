using UnityEngine;
using UnityEngine.UIElements;
using Debug = UnityEngine.Debug;
using System;

public class Menu : MonoBehaviour
{
    [SerializeField] private bool autoLaunchPython = true;
    [SerializeField] private string agentsEngineFolder = "../../../agents_engine";
    [SerializeField] private string venvPythonRelativePath = ".venv/Scripts/python.exe";
    [SerializeField] private string entryScript = "main.py";
    private VisualElement root;
    private Slider vehicles;
    private Slider pedestrians;
    private Button restartSimulation;
    private MesaEngineManager _engine;

    private void Awake()
    {
        _engine = new MesaEngineManager();
        if (autoLaunchPython)
        {
            _engine.Start(GetUnityRoot(), agentsEngineFolder, venvPythonRelativePath, entryScript, 100, 100);
        }
    }
    void OnEnable()
    {
        root = GetComponent<UIDocument>().rootVisualElement;
        root.style.display = DisplayStyle.None;

        vehicles = root.Q<Slider>("Vehicles");
        pedestrians = root.Q<Slider>("Pedestrians");
        restartSimulation = root.Q<Button>("Restart-Simulation");
        restartSimulation.clicked += RestartSimulation;
    }
    void Update()
    {
        if (Input.GetKeyDown(KeyCode.Escape))
            root.style.display = root.style.display == DisplayStyle.None ? DisplayStyle.Flex : DisplayStyle.None;
    }
    void OnApplicationQuit() => _engine.Stop();
    void OnDestroy() => _engine.Stop();
    private void RestartSimulation()
    {
        double v = Math.Round(vehicles.value);
        double p = Math.Round(pedestrians.value);
        Debug.Log($"<color=yellow>Vehicles: {v}</color>");
        Debug.Log($"<color=yellow>Pedestrians: {p}</color>");
        _engine.Stop();
        _engine.Start(GetUnityRoot(), agentsEngineFolder, venvPythonRelativePath, entryScript, v, p);
        root.style.display = DisplayStyle.None;
    }

    private static string GetUnityRoot() => System.IO.Directory.GetParent(Application.dataPath).FullName;
}