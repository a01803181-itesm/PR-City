using UnityEngine;

public class LightManager : MonoBehaviour
{
    [SerializeField]
    int duration;

    // Colores de las fases
    [SerializeField]
    Color dayColor;

    [SerializeField]
    Color eveningColor;

    [SerializeField]
    Color nightColor;

    // Cosas del cyberpunk
    [SerializeField]
    float cyberpunkHalfRange = 20f;
    [SerializeField]
    float fadeAngle = 30f;

    // Game objects a modificar
    private GameObject sol;
    private GameObject luna;
    [SerializeField]
    GameObject easterEgg;

    // Luz de cada cosa
    private Light solLight;
    private Light lunaLight;

    // Variables a usar
    private float angle;
    private float distance;
    private float t;
    private float weight;
    // Nose como describirlo pero es el angulo/tiempo transcurrido
    private float elapsed;

    private bool inCyberpunk;

    void Start()
    {
        sol = transform.Find("Sol").gameObject;
        luna = transform.Find("Luna").gameObject;

        solLight = sol.GetComponent<Light>();
        lunaLight = luna.GetComponent<Light>();

        easterEgg.SetActive(false);

        solLight.color = dayColor;
        lunaLight.color = nightColor;
    }

    void Update()
    {
        if (duration <= 0)
        {
            return;
        }

        elapsed = (elapsed + Time.deltaTime) % duration;
        angle = elapsed / duration * 360f;

        transform.rotation = Quaternion.Euler(angle, 0f, 0f);

        // Checa si estamos pasando de cyberpunk a dia o noche
        distance = Mathf.Min(Mathf.Abs(angle - 90f), Mathf.Abs(angle - 270f));

        // Hace que gradualmente cambien los colores del cyberpunk
        t = Mathf.InverseLerp(cyberpunkHalfRange, cyberpunkHalfRange + fadeAngle, distance);
        weight = Mathf.SmoothStep(1f, 0f, t);

        solLight.color = Color.Lerp(dayColor, eveningColor, weight);
        lunaLight.color = Color.Lerp(nightColor, eveningColor, weight);

        // Activa el easter egg mientras esta el cyberpunk
        inCyberpunk = distance <= cyberpunkHalfRange;
        if (easterEgg.activeSelf != inCyberpunk)
            easterEgg.SetActive(inCyberpunk);
    }
}