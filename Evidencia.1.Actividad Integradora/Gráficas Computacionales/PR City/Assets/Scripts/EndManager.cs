using UnityEngine;

public class EndManager : MonoBehaviour
{
    [Tooltip("Escena final")]
    public string notificacionEsperada = "X";

    public static event System.Action<string> OnNotificacion;

    public static void Enviar(string nombre)
    {
        Debug.Log("Termino");
        OnNotificacion?.Invoke(nombre);
    }

    private void Awake()
    {
        CambiarHijos(false);
    }

    private void OnEnable()
    {
        OnNotificacion += RecibirNotificacion;
    }

    private void OnDisable()
    {
        OnNotificacion -= RecibirNotificacion;
    }

    public void RecibirNotificacion(string nombre)
    {
        if (nombre == notificacionEsperada)
            CambiarHijos(true);
    }

    private void CambiarHijos(bool activo)
    {
        foreach (Transform hijo in transform)
            hijo.gameObject.SetActive(activo);
    }
}