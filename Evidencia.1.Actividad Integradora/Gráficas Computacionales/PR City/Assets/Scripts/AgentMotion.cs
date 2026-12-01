// using UnityEngine;

// public class AgentMotion : MonoBehaviour
// {
//     [SerializeField] private float moveSpeed = 5f;
//     [SerializeField] private float turnSpeed = 12f;

//     private Vector3 _targetPosition;
//     private Quaternion _targetRotation;
//     private bool _hasTarget;

//     public void SetTarget(Vector3 position, Quaternion rotation, bool snapImmeditely = false)
//     {
//         _targetPosition = position;
//         _targetRotation = rotation;

//         if (snapImmeditely || !_hasTarget)
//         {
//             transform.position = _targetPosition;
//             transform.rotation = _targetRotation;
//             _hasTarget = true;
//             return;
//         }

//         _hasTarget = true;
//     }

//     private void Update()
//     {
//         if (!_hasTarget) return;

//         Vector3 toTarget = _targetPosition - transform.position;
//         Vector3 flatDir = new Vector3(toTarget.x, 0f, toTarget.z);

//         if (flatDir.sqrMagnitude > 0.0001f)
//         {
//             Quaternion moveRot = Quaternion.LookRotation(flatDir.normalized, Vector3.up);
//             transform.rotation = Quaternion.Slerp(transform.rotation, moveRot, turnSpeed * Time.deltaTime);
//         }
//         else
//         {
//             transform.rotation = Quaternion.Slerp(transform.rotation, _targetRotation, turnSpeed * Time.deltaTime);
//         }

//         transform.position = Vector3.MoveTowards(
//             transform.position,
//             _targetPosition,
//             moveSpeed * Time.deltaTime
//         );
//     }
// }
using UnityEngine;

public class AgentMotion : MonoBehaviour
{
    [SerializeField] private float moveSpeed = 5f;
    [SerializeField] private float turnSpeed = 12f;

    private Vector3 _targetPosition;
    private Quaternion _targetRotation;
    private bool _hasTarget;

    public void SetTarget(Vector3 position, Quaternion rotation, bool snapImmediately = false)
    {
        _targetPosition = position;
        _targetRotation = rotation;

        if (snapImmediately || !_hasTarget)
        {
            transform.position = _targetPosition;
            transform.rotation = _targetRotation;
            _hasTarget = true;
            return;
        }

        _hasTarget = true;
    }

    private void Update()
    {
        if (!_hasTarget) return;

        Vector3 toTarget = _targetPosition - transform.position;
        Vector3 flatDir = new Vector3(toTarget.x, 0f, toTarget.z);

        if (flatDir.sqrMagnitude > 0.0001f)
        {
            Quaternion moveRot = Quaternion.LookRotation(flatDir.normalized, Vector3.up);
            transform.rotation = Quaternion.Slerp(transform.rotation, moveRot, turnSpeed * Time.deltaTime);
        }
        else
        {
            transform.rotation = Quaternion.Slerp(transform.rotation, _targetRotation, turnSpeed * Time.deltaTime);
        }

        transform.position = Vector3.MoveTowards(
            transform.position,
            _targetPosition,
            moveSpeed * Time.deltaTime
        );
    }
}