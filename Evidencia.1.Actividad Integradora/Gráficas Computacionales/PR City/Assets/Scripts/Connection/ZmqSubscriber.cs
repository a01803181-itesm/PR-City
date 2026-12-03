using System;
using System.Threading;
using AsyncIO;
using NetMQ;
using NetMQ.Sockets;
using UnityEngine;

public class ZmqSubscriber : MonoBehaviour
{
    [SerializeField] private string pubEndpoint = "tcp://127.0.0.1:5555";
    [SerializeField] private string syncEndpoint = "tcp://127.0.0.1:5556";

    private Thread _listenerThread;
    private volatile bool _running;
    private readonly object _stateLock = new();
    private string _latestRawJson;
    private CityStateDto _latestState;

    private void Awake()
    {
        ForceDotNet.Force();
    }

    private void Start()
    {
        StartListener();
    }

    public void StartListener()
    {
        if (_running) return;

        _running = true;
        _listenerThread = new Thread(ListenLoop) { IsBackground = true };
        _listenerThread.Start();
    }

    public void StopListener()
    {
        if (!_running && _listenerThread == null) return;

        _running = false;

        if (_listenerThread != null && _listenerThread.IsAlive)
        {
            _listenerThread.Join(1500);
        }
        _listenerThread = null;

        lock (_stateLock)
        {
            _latestRawJson = null;
            _latestState = null;
        }
    }

    public void Restart()
    {
        StopListener();
        StartListener();
    }

    public CityStateDto GetLatestState()
    {
        string raw = null;
        lock (_stateLock)
        {
            if (_latestRawJson != null)
            {
                raw = _latestRawJson;
                _latestRawJson = null;
            }
        }

        if (raw != null)
        {
            _latestState = JsonUtility.FromJson<CityStateDto>(raw);
        }

        return _latestState;
    }

    private void ListenLoop()
    {
        try
        {
            using var subSocket = new SubscriberSocket();
            subSocket.Options.Linger = TimeSpan.Zero;
            subSocket.Options.ReceiveHighWatermark = 2;
            subSocket.Connect(pubEndpoint);
            subSocket.SubscribeToAnyTopic();

            Thread.Sleep(150);

            using (var syncSocket = new RequestSocket())
            {
                syncSocket.Options.Linger = TimeSpan.Zero;
                syncSocket.Connect(syncEndpoint);

                bool sent = false;
                while (_running && !sent)
                {
                    sent = syncSocket.TrySendFrame(TimeSpan.FromMilliseconds(250), "READY");
                }

                if (!_running) return;

                while (_running)
                {
                    if (syncSocket.TryReceiveFrameString(TimeSpan.FromMilliseconds(250), out string stepZeroJson))
                    {
                        lock (_stateLock)
                        {
                            _latestRawJson = stepZeroJson;
                        }
                        break;
                    }
                }
            }

            while (_running)
            {
                if (subSocket.TryReceiveFrameString(TimeSpan.FromMilliseconds(100), out string json))
                {
                    lock (_stateLock)
                    {
                        _latestRawJson = json;
                    }
                }
            }
        }
        catch (Exception ex)
        {
            Debug.LogException(ex);
        }
    }

    private void OnDestroy()
    {
        StopListener();
        NetMQConfig.Cleanup(false);
    }
}