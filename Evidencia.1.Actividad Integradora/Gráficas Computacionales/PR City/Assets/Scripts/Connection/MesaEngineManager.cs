using System;
using System.Diagnostics;
using System.IO;
using Debug = UnityEngine.Debug;
public class MesaEngineManager
{
    private Process _process;
    public bool IsRunning => _process != null && !_process.HasExited;
    public void Start(
        string unityProjectRoot,
        string agentsEngineFolder,
        string venvPythonRelativePath,
        string entryScript,
        double vehicles,
        double pedestrians)
    {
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

        _process = new Process
        {
            StartInfo = startInfo,
            EnableRaisingEvents = true,
        };

        _process.OutputDataReceived += (_, e) =>
        {
            if (!string.IsNullOrEmpty(e.Data))
                Debug.Log($"[Mesa] {e.Data}");
        };

        _process.ErrorDataReceived += (_, e) =>
        {
            if (!string.IsNullOrEmpty(e.Data))
                Debug.LogError($"[Mesa] <color=red>ERR: {e.Data}</color>");
        };

        _process.Start();
        _process.BeginOutputReadLine();
        _process.BeginErrorReadLine();

        Debug.Log($"[PR-City] <color=green>Started Mesa engine (PID: {_process.Id})</color>");
    }

    public void Stop()
    {
        if (_process == null) return;

        try
        {
            if (!_process.HasExited)
            {
                _process.Kill();
                _process.WaitForExit(2000);
                Debug.Log("[PR-City] Stopped Mesa engine process");
            }
        }
        catch (Exception ex)
        {
            Debug.LogWarning($"[PR-City] Failed to stop Mesa cleanly: {ex.Message}");
        }
        finally
        {
            _process.Dispose();
            _process = null;
        }
    }
}