"""Image I/O and shared primitives for independent visual evidence tools."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Callable

import cv2
import numpy as np


def read_bgr(path: str | Path) -> np.ndarray:
    path = Path(path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Image file does not exist: {path}")
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Cannot decode image: {path}")
    return image


def read_pair_on_source_grid(src_path: str | Path, tgt_path: str | Path) -> tuple:
    """Preserve the original six views' resize convention; no registration."""
    source, target = read_bgr(src_path), read_bgr(tgt_path)
    height, width = source.shape[:2]
    if target.shape[:2] != (height, width):
        target = cv2.resize(target, (width, height), interpolation=cv2.INTER_LINEAR)
    return source, target


def lab_differences(src_path: str | Path, tgt_path: str | Path) -> tuple:
    source, target = read_pair_on_source_grid(src_path, tgt_path)
    source_lab = cv2.cvtColor(source.astype(np.float32) / 255.0, cv2.COLOR_BGR2Lab)
    target_lab = cv2.cvtColor(target.astype(np.float32) / 255.0, cv2.COLOR_BGR2Lab)
    delta = target_lab - source_lab
    return delta[:, :, 0], np.sqrt(delta[:, :, 1] ** 2 + delta[:, :, 2] ** 2), delta


def edge_masks(source: np.ndarray, target: np.ndarray) -> tuple:
    source_edge = cv2.Canny(cv2.cvtColor(source, cv2.COLOR_BGR2GRAY), 40, 120) > 0
    target_edge = cv2.Canny(cv2.cvtColor(target, cv2.COLOR_BGR2GRAY), 40, 120) > 0
    return source_edge, target_edge


def paint_edges(canvas: np.ndarray, source_edge: np.ndarray, target_edge: np.ndarray) -> np.ndarray:
    canvas[source_edge] = [0, 0, 220]  # red in BGR
    canvas[target_edge] = [200, 220, 0]  # cyan in BGR
    canvas[source_edge & target_edge] = [255, 255, 255]
    return canvas


def encode_png(image: np.ndarray) -> bytes:
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError("Failed to encode evidence image as PNG")
    return encoded.tobytes()


def image_tool_cli(create_image: Callable, description: str, argv=None, *, registration_required=False) -> int:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("src_path")
    parser.add_argument("tgt_path")
    parser.add_argument("output_path", help="PNG file to create")
    parser.add_argument("--overwrite", action="store_true", help="Replace an existing output; input files are always protected")
    if registration_required:
        parser.add_argument("--registration", required=True, help="JSON result from one of the registration tools")
    args = parser.parse_args(argv)
    name = create_image.__module__.rsplit(".", 1)[-1]
    try:
        output = Path(args.output_path).expanduser().resolve()
        inputs = {Path(args.src_path).expanduser().resolve(), Path(args.tgt_path).expanduser().resolve()}
        kwargs = {}
        if registration_required:
            registration_path = Path(args.registration).expanduser().resolve()
            inputs.add(registration_path)
            kwargs["registration"] = json.loads(registration_path.read_text())
        # Resolve symlinks and also reject hard links to any input.
        if output in inputs or (output.exists() and any(p.exists() and output.samefile(p) for p in inputs)):
            raise ValueError("Output must not overwrite an input image or registration result")
        if output.suffix.lower() != ".png":
            raise ValueError("Evidence output must use a .png filename")
        image = create_image(args.src_path, args.tgt_path, **kwargs)
        encoded = encode_png(image)
        with output.open("wb" if args.overwrite else "xb") as stream:
            stream.write(encoded)
        print(json.dumps({"tool": name, "status": "generated", "output_path": str(output),
                          "size": [image.shape[1], image.shape[0]]}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, RuntimeError, cv2.error) as error:
        print(json.dumps({"tool": name, "status": "error", "reason": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
