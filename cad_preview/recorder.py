"""Freeze display meshes at checkpoints; no CAD operations run in the browser."""

from copy import deepcopy
import hashlib
import json
from math import isfinite
import os
from pathlib import Path
import re
import tempfile


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def atomic_write(path, value):
    """Publish one complete file, including when a viewer is reading the old one."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(encode(value))
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


class Recorder:
    """Record explicit object IDs and tessellate immediately to freeze each step.

    Positions are baked into mesh vertices in millimetres. Meshes are shared by
    content within a recording; steps still describe their whole visible scene.
    """

    def __init__(self, title, *, parameters=None, tolerance=0.06, angular_tolerance=0.12):
        if not title.strip():
            raise ValueError("A recording needs a title")
        if not all(isfinite(x) and x > 0 for x in (tolerance, angular_tolerance)):
            raise ValueError("Tessellation tolerances must be finite and positive")
        self.title = title
        self.parameters = deepcopy(parameters or {})
        self.tolerance = tolerance
        self.angular_tolerance = angular_tolerance
        self._steps = []
        self._meshes = {}

    def save_step(self, title, *, objects, description="", labels=None, colors=None,
                  visible=None, step_id=None):
        """Capture now, never retain mutable CAD shapes as historic state."""
        if not title.strip() or not objects:
            raise ValueError("A step needs a title and at least one object")
        step_id = step_id or f"step-{len(self._steps) + 1:02d}"
        if any(step["id"] == step_id for step in self._steps):
            raise ValueError(f"Duplicate step ID: {step_id}")
        labels, colors, visible = labels or {}, colors or {}, visible or {}
        pending_meshes, entries = {}, []
        for object_id, shape in objects.items():
            if not isinstance(object_id, str) or not object_id.strip():
                raise ValueError("Object IDs must be non-empty strings")
            vertices, triangles = shape.tessellate(self.tolerance, self.angular_tolerance)
            positions = [round(float(axis), 6) for vertex in vertices
                         for axis in (vertex.X, vertex.Y, vertex.Z)]
            indices = [int(index) for triangle in triangles for index in triangle]
            if not positions or not indices or len(indices) % 3:
                raise ValueError(f"Object has no triangle mesh: {object_id}")
            if not all(isfinite(axis) for axis in positions):
                raise ValueError(f"Object contains non-finite coordinates: {object_id}")
            if min(indices) < 0 or max(indices) >= len(positions) // 3:
                raise ValueError(f"Invalid mesh indices: {object_id}")
            mesh = {"positions": positions, "indices": indices}
            mesh_id = hashlib.sha256(encode(mesh).encode("utf-8")).hexdigest()
            pending_meshes[mesh_id] = mesh
            color = colors.get(object_id, "#4b806d")
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                raise ValueError(f"Use a six-digit hex color for {object_id}")
            entries.append({"id": object_id, "label": labels.get(object_id, object_id),
                            "mesh": mesh_id, "color": color,
                            "visible": bool(visible.get(object_id, True))})
        # Commit only after every object succeeds: a failed checkpoint adds no data.
        self._meshes.update(pending_meshes)
        self._steps.append({"id": step_id, "title": title, "description": description,
                            "objects": entries})
        return step_id

    def write(self, path):
        if not self._steps:
            raise ValueError("Cannot publish an empty recording")
        payload = {"schema": 1, "title": self.title, "units": "mm",
                   "parameters": self.parameters, "steps": self._steps,
                   "meshes": self._meshes}
        payload["revision"] = hashlib.sha256(encode(payload).encode("utf-8")).hexdigest()
        atomic_write(path, payload)
        return Path(path)
