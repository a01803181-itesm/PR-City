using UnityEngine;
using UnityEngine.UIElements;

public class Menu : MonoBehaviour
{
    private VisualElement root;
    private Slider vehicles;
    private Slider pedestrians;
    private Button restartSimulation; 

    void OnEnable()
    {
        root = GetComponent<UIDocument>().rootVisualElement;
        root.style.display = DisplayStyle.None;

        vehicles = root.Q<Slider>("Vehicles");
        pedestrians = root.Q<Slider>("Pedestrians");
        restartSimulation = root.Q<Button>("Restart-Simulation");
        restartSimulation.clicked += () => RestartSimulation();
    }

    void RestartSimulation()
    {
        Debug.Log($"<color=yellow>Vehicles: {vehicles.value}</color>");
        Debug.Log($"<color=yellow>Pedestrians: {pedestrians.value}</color>");
    }

    void Update()
    {
        if (Input.GetKeyDown(KeyCode.Escape))
        {
            root.style.display = root.style.display == DisplayStyle.None ? DisplayStyle.Flex : DisplayStyle.None;
        }
    }
}