"""Independent 50% registered-source/candidate overlay using a supplied transform.

This tool never estimates registration or changes the provided transform.  It
accepts the standard SIFT/RANSAC models and the explicitly named YuNet
face-landmark models emitted by ``face_landmark_registration``.
"""
from pathlib import Path

import cv2
import numpy as np

from ._visualization_common import image_tool_cli, read_bgr


def create_aligned_blend_50(src_path: str | Path, tgt_path: str | Path, *, registration: dict) -> np.ndarray:
    """Return BGR uint8 on the target grid, with target-only pixels outside overlap.

    The registration must belong to this exact image pair and decoded sizes.
    Unavailable/error results are rejected; there is no identity fallback.
    """
    if not isinstance(registration, dict) or registration.get("schema_version") != 1 or registration.get("status") != "estimated":
        raise ValueError("Require an estimated result from an independent registration tool")
    for key, path in [("src_path", src_path), ("tgt_path", tgt_path)]:
        recorded = registration.get(key)
        if not isinstance(recorded, str) or Path(recorded).expanduser().resolve() != Path(path).expanduser().resolve():
            raise ValueError("Registration belongs to a different source/target pair")
    source, target = read_bgr(src_path), read_bgr(tgt_path)
    if registration.get("source_size") != [source.shape[1], source.shape[0]] or registration.get("target_size") != [target.shape[1], target.shape[0]]:
        raise ValueError("Decoded image sizes differ from the registration result")
    transform = registration.get("transform")
    if not isinstance(transform, dict):
        raise ValueError("Registration transform is missing")
    matrix = np.asarray(transform.get("matrix_source_to_target"), dtype=np.float64)
    if matrix.shape != (2, 3) or not np.isfinite(matrix).all():
        raise ValueError("Invalid registration matrix")
    linear = matrix[:, :2]
    if not np.allclose(linear, [[linear[0, 0], -linear[1, 0]], [linear[1, 0], linear[0, 0]]], rtol=1e-8, atol=1e-10) or np.linalg.det(linear) <= 0:
        raise ValueError("Require uniform scale with optional rotation, without shear or reflection")
    model = registration.get("model")
    if model in {"uniform_scale_translation", "face_landmark_uniform_scale_translation"}:
        if not np.allclose(linear, np.eye(2) * linear[0, 0], atol=1e-10, rtol=1e-8) or linear[0, 0] <= 0:
            raise ValueError("Zoom-only registration must not contain rotation")
    elif model not in {"uniform_scale_rotation_translation", "face_landmark_uniform_scale_rotation_translation"}:
        raise ValueError("Unsupported registration model")
    height, width = target.shape[:2]
    warped = cv2.warpAffine(source, matrix, (width, height), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    coverage = cv2.warpAffine(np.ones(source.shape[:2], np.float32), matrix, (width, height),
                              flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    valid = coverage >= 1 - 1e-6
    if not valid.any():
        raise ValueError("Registration has no valid image overlap")
    result = target.copy()
    blend = cv2.addWeighted(warped, 0.5, target, 0.5, 0)
    result[valid] = blend[valid]
    return result


def main(argv=None) -> int:
    return image_tool_cli(create_aligned_blend_50, __doc__, argv, registration_required=True)


if __name__ == "__main__":
    raise SystemExit(main())
