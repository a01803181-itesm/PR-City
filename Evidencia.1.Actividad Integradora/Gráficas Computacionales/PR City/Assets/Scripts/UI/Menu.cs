using System;
using System.Diagnostics;
using UnityEngine;
using UnityEngine.UIElements;
using System.IO;
using Debug = UnityEngine.Debug;

public class Menu : MonoBehaviour
{
    [SerializeField]
    bool autoLaunchPython = true;
    [SerializeField]
    string agentsEngineFolder = "../../../agents_engine";
    [SerializeField]
    string venvPythonRelativePath = ".venv/Scripts/python.exe";
    [SerializeField]
    string entryScript = "main.py";
    private VisualElement root;
    private Slider vehicles;
    private Slider pedestrians;
    private Button restartSimulation;
    private Process _pythonProcess;

    private void Awake()
    {
        if (autoLaunchPython)
        {
            StartMesaEngine();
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
        {
            root.style.display = root.style.display == DisplayStyle.None ? DisplayStyle.Flex : DisplayStyle.None;
        }
    }
    void OnApplicationQuit() => StopMesaEngine();
    void OnDestroy() => StopMesaEngine();
    private void StartMesaEngine(double vehicles = 100, double pedestrians = 100)
    {
        string unityProjectRoot = Directory.GetParent(Application.dataPath).FullName;
        string workingDir = Path.GetFullPath(Path.Combine(unityProjectRoot, agentsEngineFolder));
        string pythonExe = Path.GetFullPath(Path.Combine(workingDir, venvPythonRelativePath));

        if (!File.Exists(pythonExe))
        {
            Debug.LogError($"[PR-City] Python venv executable not found at: {pythonExe}");
            return;
        }

        var startInfo = new ProcessStartInfo
        {
            FileName = pythonExe,
            Arguments = $"-u \"{entryScript}\" {vehicles} {pedestrians}",
            WorkingDirectory = workingDir,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
        };

        _pythonProcess = new Process
        {
            StartInfo = startInfo,
            EnableRaisingEvents = true,
        };

        _pythonProcess.OutputDataReceived += (_, e) =>
        {
            if (!string.IsNullOrEmpty(e.Data))
                Debug.Log($"[Mesa] {e.Data}");
        };

        _pythonProcess.ErrorDataReceived += (_, e) =>
        {
            if (!string.IsNullOrEmpty(e.Data))
                Debug.LogError($"[Mesa] <color=red>ERR: {e.Data}</color>");
        };

        _pythonProcess.Start();
        _pythonProcess.BeginOutputReadLine();
        _pythonProcess.BeginErrorReadLine();

        Debug.Log($"[PR-City] <color=green>Started Mesa engine (PID: {_pythonProcess.Id})</color>");
    }
    private void RestartSimulation()
    {
        Debug.Log($"<color=yellow>Vehicles: {Math.Round(vehicles.value)}</color>");
        Debug.Log($"<color=yellow>Pedestrians: {Math.Round(pedestrians.value)}</color>");
        StartMesaEngine(Math.Round(vehicles.value), Math.Round(pedestrians.value));
        root.style.display = DisplayStyle.None;
    }
    private void StopMesaEngine()
    {
        if (_pythonProcess == null) return;

        try
        {
            if (!_pythonProcess.HasExited)
            {
                _pythonProcess.Kill();
                _pythonProcess.WaitForExit(2000);
                Debug.Log("[PR-City] Stopped Mesa engine process");
            }
        }
        catch (Exception ex)
        {
            Debug.LogWarning($"[PR-City] Failed to stop Mesa cleanly: {ex.Message}");
        }
        finally
        {
            _pythonProcess.Dispose();
            _pythonProcess = null;
        }
    }

}