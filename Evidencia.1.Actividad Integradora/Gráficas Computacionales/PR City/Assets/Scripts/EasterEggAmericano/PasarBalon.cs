using UnityEngine;

public class PasarBalon : MonoBehaviour
{
    public Transform jugadorA;
    public Transform jugadorB;
    public Transform balon;

    public float duracionPase = 1.2f;   // segundos por pase
    public float alturaArco = 1.5f;     // altura máxima del arco
    public float pausa = 0.4f;          // espera al "atrapar"
    public float alturaManos = 1.2f;    // a qué altura sale/llega el balón

    float t;
    bool vaDeAaB = true;
    float espera;

    void Update()
    {
        if (espera > 0f) { espera -= Time.deltaTime; return; }

        Transform origen = vaDeAaB ? jugadorA : jugadorB;
        Transform destino = vaDeAaB ? jugadorB : jugadorA;

        Vector3 inicio = origen.position + Vector3.up * alturaManos;
        Vector3 fin = destino.position + Vector3.up * alturaManos;

        t += Time.deltaTime / duracionPase;
        Vector3 pos = Vector3.Lerp(inicio, fin, t);
        pos.y += Mathf.Sin(t * Mathf.PI) * alturaArco;   // arco parabólico
        balon.position = pos;

        // El balón gira mientras vuela
        balon.Rotate(Vector3.right, 360f * Time.deltaTime, Space.Self);

        // Los jugadores se miran entre sí
        MirarA(jugadorA, jugadorB);
        MirarA(jugadorB, jugadorA);

        if (t >= 1f)
        {
            t = 0f;
            vaDeAaB = !vaDeAaB;
            espera = pausa;
        }
    }

    void MirarA(Transform quien, Transform objetivo)
    {
        Vector3 dir = objetivo.position - quien.position;
        dir.y = 0;
        if (dir != Vector3.zero)
            quien.rotation = Quaternion.LookRotation(dir);
    }
}