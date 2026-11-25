// FreeCamera.cs
// Cámara libre para recorrer la ciudad. Ponla en la Main Camera.
//
// Controles:
//   W/A/S/D     mover adelante/izquierda/atrás/derecha
//   Q / E       bajar / subir
//   Clic derecho (mantenido) + mover el mouse: girar la cámara
//   Shift       ir más rápido
//   Rueda del mouse: ajustar la velocidad

using UnityEngine;

public class FreeCamera : MonoBehaviour
{
    public float speed = 15f;
    public float fastMultiplier = 3f;
    public float lookSensitivity = 2f;

    float yaw;
    float pitch;

    void Start()
    {
        Vector3 e = transform.eulerAngles;
        yaw = e.y;
        pitch = e.x;
    }

    void Update()
    {
        // Girar solo mientras se mantiene el clic derecho
        if (Input.GetMouseButton(1))
        {
            Cursor.lockState = CursorLockMode.Locked;
            yaw += Input.GetAxis("Mouse X") * lookSensitivity;
            pitch -= Input.GetAxis("Mouse Y") * lookSensitivity;
            pitch = Mathf.Clamp(pitch, -89f, 89f);
            transform.rotation = Quaternion.Euler(pitch, yaw, 0f);
        }
        else
        {
            Cursor.lockState = CursorLockMode.None;
        }

        // Velocidad con la rueda del mouse
        speed = Mathf.Max(1f, speed + Input.mouseScrollDelta.y * 2f);

        float v = speed * (Input.GetKey(KeyCode.LeftShift) ? fastMultiplier : 1f);

        Vector3 dir = Vector3.zero;
        if (Input.GetKey(KeyCode.W)) dir += transform.forward;
        if (Input.GetKey(KeyCode.S)) dir -= transform.forward;
        if (Input.GetKey(KeyCode.D)) dir += transform.right;
        if (Input.GetKey(KeyCode.A)) dir -= transform.right;
        if (Input.GetKey(KeyCode.E)) dir += Vector3.up;
        if (Input.GetKey(KeyCode.Q)) dir -= Vector3.up;

        transform.position += dir.normalized * v * Time.deltaTime;
    }
}