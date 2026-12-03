using UnityEngine;
using UnityEngine.EventSystems;

public class CameraNavigator : MonoBehaviour
{
    [Header("Orbit & Look")]
    [SerializeField] private float orbitSensitivity = 3.5f;
    [SerializeField] private float lookSensitivity = 2.5f;
    [SerializeField] private float minPitch = -89f;
    [SerializeField] private float maxPitch = 89f;
    [SerializeField] private bool lockCursorDuringFlythrough = true;

    [Header("Pan & Zoom")]
    [SerializeField] private float panSensitivity = 0.08f;
    [SerializeField] private float dollyZoomSensitivity = 0.12f;
    [SerializeField] private float scrollZoomSensitivity = 0.18f;
    [SerializeField] private float initialPivotDistance = 20f;
    [SerializeField] private float minPivotDistance = 1f;
    [SerializeField] private float maxPivotDistance = 400f;

    [Header("Flythrough & Arrow Movement")]
    [SerializeField] private float flySpeed = 15f;
    [SerializeField] private float minFlySpeed = 2f;
    [SerializeField] private float maxFlySpeed = 150f;
    [SerializeField] private float flySpeedScrollStep = 2.5f;
    [SerializeField] private float shiftMultiplier = 3f;

    [Header("Smoothing")]
    [Tooltip("Higher values feel snappier. Set to 0 for instant response.")]
    [SerializeField] private float damping = 18f;

    private Vector3 targetPosition;
    private Vector3 pivot;
    private float pivotDistance;
    private float yaw;
    private float pitch;

    private bool isDraggingCamera;
    private bool isFlythroughActive;

    private void Awake()
    {
        Vector3 euler = transform.eulerAngles;
        yaw = euler.y;
        pitch = NormalizeAngle(euler.x);
        pitch = Mathf.Clamp(pitch, minPitch, maxPitch);

        targetPosition = transform.position;
        pivotDistance = Mathf.Clamp(initialPivotDistance, minPivotDistance, maxPivotDistance);
        pivot = targetPosition + Quaternion.Euler(pitch, yaw, 0f) * Vector3.forward * pivotDistance;

        Cursor.lockState = CursorLockMode.None;
        Cursor.visible = true;
    }

    private void OnDisable() => ReleaseCursor();

    private void Update()
    {
        float dt = Time.unscaledDeltaTime;

        bool altHeld = IsAltHeld();
        bool shiftHeld = IsShiftHeld();

        bool lmbDown = Input.GetMouseButtonDown(0);
        bool rmbDown = Input.GetMouseButtonDown(1);
        bool mmbDown = Input.GetMouseButtonDown(2);

        bool lmbHeld = Input.GetMouseButton(0);
        bool rmbHeld = Input.GetMouseButton(1);
        bool mmbHeld = Input.GetMouseButton(2);

        if (lmbDown || rmbDown || mmbDown)
        {
            if (!IsPointerOverUI())
                isDraggingCamera = true;
        }

        if (!lmbHeld && !rmbHeld && !mmbHeld)
        {
            isDraggingCamera = false;
        }

        float mouseX = Input.GetAxisRaw("Mouse X");
        float mouseY = Input.GetAxisRaw("Mouse Y");
        float scroll = Input.mouseScrollDelta.y;

        bool flythroughNow = isDraggingCamera && rmbHeld && !altHeld;
        UpdateFlythroughCursor(flythroughNow);

        if (flythroughNow)
        {
            HandleFreelook(mouseX, mouseY);
            HandleFlythroughMovement(dt, shiftHeld);

            if (Mathf.Abs(scroll) > 0.001f)
            {
                flySpeed = Mathf.Clamp(flySpeed + scroll * flySpeedScrollStep, minFlySpeed, maxFlySpeed);
            }
        }
        else
        {
            if (isDraggingCamera && altHeld && lmbHeld)
            {
                HandleOrbit(mouseX, mouseY);
            }
            else if (isDraggingCamera && altHeld && rmbHeld)
            {
                HandleDollyZoom(mouseX, mouseY);
            }
            else if (isDraggingCamera && mmbHeld)
            {
                HandlePan(mouseX, mouseY);
            }

            if (Mathf.Abs(scroll) > 0.001f && !IsPointerOverUI())
            {
                HandleScrollZoom(scroll);
            }

            if (Input.GetKeyDown(KeyCode.F))
            {
                FocusPivotOnCenterRay();
            }
        }

        HandleArrowKeyMovement(dt, shiftHeld);

        ApplyTransform(dt);
    }

    private void HandleOrbit(float mouseX, float mouseY)
    {
        yaw += mouseX * orbitSensitivity;
        pitch = Mathf.Clamp(pitch - mouseY * orbitSensitivity, minPitch, maxPitch);

        Quaternion rot = Quaternion.Euler(pitch, yaw, 0f);
        targetPosition = pivot - rot * Vector3.forward * pivotDistance;
    }

    private void HandleFreelook(float mouseX, float mouseY)
    {
        yaw += mouseX * lookSensitivity;
        pitch = Mathf.Clamp(pitch - mouseY * lookSensitivity, minPitch, maxPitch);

        Quaternion rot = Quaternion.Euler(pitch, yaw, 0f);
        pivot = targetPosition + rot * Vector3.forward * pivotDistance;
    }

    private void HandlePan(float mouseX, float mouseY)
    {
        Quaternion rot = Quaternion.Euler(pitch, yaw, 0f);
        Vector3 right = rot * Vector3.right;
        Vector3 up = rot * Vector3.up;

        float scale = Mathf.Max(0.25f, pivotDistance * panSensitivity);
        Vector3 delta = (-right * mouseX - up * mouseY) * scale;

        targetPosition += delta;
        pivot += delta;
    }

    private void HandleDollyZoom(float mouseX, float mouseY)
    {
        float dragDelta = mouseX + mouseY;
        if (Mathf.Approximately(dragDelta, 0f))
            return;

        ZoomAlongForward(dragDelta * dollyZoomSensitivity);
    }

    private void HandleScrollZoom(float scrollDelta)
    {
        ZoomAlongForward(scrollDelta * scrollZoomSensitivity);
    }

    private void ZoomAlongForward(float normalizedStep)
    {
        Quaternion rot = Quaternion.Euler(pitch, yaw, 0f);
        Vector3 forward = rot * Vector3.forward;

        float zoomAmount = pivotDistance * normalizedStep;
        float newDistance = pivotDistance - zoomAmount;

        if (newDistance < minPivotDistance)
        {
            float overshoot = minPivotDistance - newDistance;
            pivot += forward * overshoot;
            pivotDistance = minPivotDistance;
        }
        else
        {
            pivotDistance = Mathf.Clamp(newDistance, minPivotDistance, maxPivotDistance);
        }

        targetPosition = pivot - forward * pivotDistance;
    }

    private void HandleFlythroughMovement(float dt, bool shiftHeld)
    {
        Quaternion rot = Quaternion.Euler(pitch, yaw, 0f);
        Vector3 forward = rot * Vector3.forward;
        Vector3 right = rot * Vector3.right;

        Vector3 moveDir = Vector3.zero;
        if (Input.GetKey(KeyCode.W)) moveDir += forward;
        if (Input.GetKey(KeyCode.S)) moveDir -= forward;
        if (Input.GetKey(KeyCode.D)) moveDir += right;
        if (Input.GetKey(KeyCode.A)) moveDir -= right;
        if (Input.GetKey(KeyCode.E)) moveDir += Vector3.up;
        if (Input.GetKey(KeyCode.Q)) moveDir -= Vector3.up;

        if (moveDir.sqrMagnitude > 0.0001f)
        {
            float speed = flySpeed * (shiftHeld ? shiftMultiplier : 1f);
            Vector3 displacement = moveDir.normalized * (speed * dt);
            targetPosition += displacement;
            pivot += displacement;
        }
    }

    private void HandleArrowKeyMovement(float dt, bool shiftHeld)
    {
        Quaternion rot = Quaternion.Euler(pitch, yaw, 0f);
        Vector3 forward = rot * Vector3.forward;
        Vector3 right = rot * Vector3.right;

        Vector3 moveDir = Vector3.zero;
        if (Input.GetKey(KeyCode.UpArrow))    moveDir += forward;
        if (Input.GetKey(KeyCode.DownArrow))  moveDir -= forward;
        if (Input.GetKey(KeyCode.RightArrow)) moveDir += right;
        if (Input.GetKey(KeyCode.LeftArrow))  moveDir -= right;

        if (moveDir.sqrMagnitude > 0.0001f)
        {
            float speed = flySpeed * (shiftHeld ? shiftMultiplier : 1f);
            Vector3 displacement = moveDir.normalized * (speed * dt);
            targetPosition += displacement;
            pivot += displacement;
        }
    }

    private void FocusPivotOnCenterRay()
    {
        Quaternion rot = Quaternion.Euler(pitch, yaw, 0f);
        Ray ray = new Ray(targetPosition, rot * Vector3.forward);
        if (Physics.Raycast(ray, out RaycastHit hit, maxPivotDistance))
        {
            pivot = hit.point;
            pivotDistance = Mathf.Clamp(hit.distance, minPivotDistance, maxPivotDistance);
        }
    }

    private void ApplyTransform(float dt)
    {
        Quaternion targetRotation = Quaternion.Euler(pitch, yaw, 0f);

        if (damping <= 0f)
        {
            transform.SetPositionAndRotation(targetPosition, targetRotation);
        }
        else
        {
            float t = 1f - Mathf.Exp(-damping * dt);
            transform.position = Vector3.Lerp(transform.position, targetPosition, t);
            transform.rotation = Quaternion.Slerp(transform.rotation, targetRotation, t);
        }
    }

    private void UpdateFlythroughCursor(bool active)
    {
        if (active == isFlythroughActive)
            return;

        isFlythroughActive = active;
        if (active && lockCursorDuringFlythrough)
        {
            Cursor.lockState = CursorLockMode.Locked;
            Cursor.visible = false;
        }
        else
        {
            ReleaseCursor();
        }
    }

    private void ReleaseCursor()
    {
        isFlythroughActive = false;
        Cursor.lockState = CursorLockMode.None;
        Cursor.visible = true;
    }

    private static bool IsAltHeld()
    {
        return Input.GetKey(KeyCode.LeftAlt)
            || Input.GetKey(KeyCode.RightAlt)
            || Input.GetKey(KeyCode.AltGr);
    }

    private static bool IsShiftHeld()
    {
        return Input.GetKey(KeyCode.LeftShift)
            || Input.GetKey(KeyCode.RightShift);
    }

    private static bool IsPointerOverUI()
    {
        return EventSystem.current != null && EventSystem.current.IsPointerOverGameObject();
    }

    private static float NormalizeAngle(float angle)
    {
        while (angle > 180f) angle -= 360f;
        while (angle < -180f) angle += 360f;
        return angle;
    }
}
