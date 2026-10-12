#!/usr/bin/env python3
"""Test YuNet model path parameter."""

from rubric_learning_v7.tools.batch_alignment import run_alignment_tools
from rubric_learning_v7.tools.batch_rois import run_roi_tools
import numpy as np

# Create test images
test_src = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
test_tgt = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)

print("=" * 60)
print("Testing YuNet model path parameter")
print("=" * 60)

print("\n1. Test with default path (searches multiple locations)")
print("-" * 60)
rois = run_roi_tools('/tmp/test_src.jpg', '/tmp/test_tgt.jpg')
print(f"roi_target_face_src: {rois['roi_target_face_src']['status']}")
if rois['roi_target_face_src']['status'] == 'unavailable':
    print(f"  Reason: {rois['roi_target_face_src']['reason']}")

print("\n2. Test with explicit model path")
print("-" * 60)
custom_model = '/path/to/custom/face_detection_yunet_2023mar.onnx'
rois = run_roi_tools('/tmp/test_src.jpg', '/tmp/test_tgt.jpg', yunet_model_path=custom_model)
print(f"roi_target_face_src: {rois['roi_target_face_src']['status']}")
if rois['roi_target_face_src']['status'] == 'unavailable':
    print(f"  Reason: {rois['roi_target_face_src']['reason']}")

print("\n3. Test alignment with YuNet model path")
print("-" * 60)
alignment = run_alignment_tools('/tmp/test_src.jpg', '/tmp/test_tgt.jpg', task_type='zoom', yunet_model_path=custom_model)
print(f"aligned_yunet_zoom: {alignment['aligned_yunet_zoom']['status']}")
if alignment['aligned_yunet_zoom']['status'] == 'unavailable':
    print(f"  Reason: {alignment['aligned_yunet_zoom']['reason']}")

print("\n4. Test with environment variable (set YUNET_MODEL_PATH)")
print("-" * 60)
import os
os.environ['YUNET_MODEL_PATH'] = '/another/path/to/model.onnx'
rois = run_roi_tools('/tmp/test_src.jpg', '/tmp/test_tgt.jpg')
print(f"roi_target_face_src: {rois['roi_target_face_src']['status']}")
if rois['roi_target_face_src']['status'] == 'unavailable':
    print(f"  Reason: {rois['roi_target_face_src']['reason']}")

print("\n" + "=" * 60)
print("✅ All parameter tests completed")
print("=" * 60)
print("\nUsage examples:")
print("  # Use default search paths")
print("  run_roi_tools('src.jpg', 'tgt.jpg')")
print()
print("  # Specify custom model path")
print("  run_roi_tools('src.jpg', 'tgt.jpg', yunet_model_path='/path/to/model.onnx')")
print()
print("  # Use environment variable")
print("  export YUNET_MODEL_PATH=/path/to/model.onnx")
print("  run_roi_tools('src.jpg', 'tgt.jpg')")
