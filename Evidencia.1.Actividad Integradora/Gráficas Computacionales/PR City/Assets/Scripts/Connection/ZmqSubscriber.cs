using System;
using System.Threading;
using AsyncIO;
using NetMQ;
using NetMQ.Sockets;
using UnityEngine;

public class ZmqSubscriber : MonoBehaviour
{
    [SerializeField] private string endpoint = "tcp://127.0.0.1:5555";

    private Thread _listenerThread;
    private volatile bool _running;
    private readonly object _stateLock = new object();
    private CityStateDto _latestState;

    public CityStateDto GetLatestState()
    {
        lock (_stateLock)
        {
            return _latestState;
        }
    }

    private void Start()
    {
        ForceDotNet.Force();
        _running = true;
        _listenerThread = new Thread(ListenLoop) { IsBackground = true };
        _listenerThread.Start();
    }

    private void ListenLoop()
    {
        using (var subscriber = new SubscriberSocket())
        {
            subscriber.Options.ReceiveHighWatermark = 1;
            subscriber.Connect(endpoint);
            subscriber.SubscribeToAnyTopic();

            while (_running)
            {
                if (subscriber.TryReceiveFrameString(TimeSpan.FromMilliseconds(100), out string json))
                {
                    var parsed = JsonUtility.FromJson<CityStateDto>(json);
                    lock (_stateLock)
                    {
                        _latestState = parsed;
                    }
                }
            }
        }
    }

    private void OnDestroy()
    {
        _running = false;
        _listenerThread?.Join(500);
        NetMQConfig.Cleanup(false);
    }
}