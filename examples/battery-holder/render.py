"""Off-screen previews with pip-installable PyVista/VTK; no CAD GUI or dev server."""

from pathlib import Path
import json
import numpy as np
import pyvista as pv
from build123d import Pos
from model import Parameters, build_model

ROOT = Path(__file__).parent
COLORS = {"box": "#4b806d", "locator": "#c99450", "battery": "#687582", "button": "#d4b67d"}


def to_mesh(shape):
    vertices, triangles = shape.tessellate(0.035, 0.10)
    points = np.array([[vertex.X, vertex.Y, vertex.Z] for vertex in vertices])
    faces = np.column_stack([np.full(len(triangles), 3), np.asarray(triangles)]).ravel()
    return pv.PolyData(points, faces).clean()


def render_scene(filename, items, camera=(1.7, -0.9, 1.8), section=False, size=(1440, 960)):
    plotter = pv.Plotter(off_screen=True, window_size=size)
    plotter.set_background("#f6f5f1")
    plotter.enable_anti_aliasing("ssaa")
    for shape, color in items:
        mesh = to_mesh(shape)
        if section:
            # Keep y >= 0 and cap the cut, so this is a section of actual CAD geometry.
            mesh = mesh.clip_closed_surface(normal=(0, 1, 0), origin=(0, 0, 0))
        if mesh.n_points == 0:
            continue
        plotter.add_mesh(mesh, color=color, smooth_shading=True, split_sharp_edges=True,
                         ambient=0.28, diffuse=0.7, specular=0.25, specular_power=35)
        if color in (COLORS["box"], COLORS["locator"]):
            edges = mesh.extract_feature_edges(boundary_edges=True, non_manifold_edges=False,
                                               feature_edges=True, manifold_edges=False, feature_angle=40)
            plotter.add_mesh(edges, color="#355349", line_width=1.0, opacity=0.40)
    plotter.camera_position = [tuple(300 * v for v in camera), (0, 0, 0), (0, 0, 1)]
    plotter.enable_parallel_projection()
    plotter.reset_camera()
    if section:
        # Fit the visible X/Z section instead of the invisible retained Y depth.
        zmin = min(shape.bounding_box().min.Z for shape, _ in items)
        zmax = max(shape.bounding_box().max.Z for shape, _ in items)
        plotter.camera_position = [(0, -300, (zmin+zmax)/2), (0, 0, (zmin+zmax)/2), (0, 0, 1)]
        plotter.camera.parallel_scale = (zmax-zmin)/2 * 1.18
    else:
        plotter.camera.zoom(1.12)
    plotter.show(screenshot=str(ROOT / "preview" / filename), auto_close=True)
    print(f"Rendered {filename}", flush=True)


def main():
    p = Parameters()
    model = build_model(p)
    preview = ROOT / "preview"
    preview.mkdir(exist_ok=True)
    empty = [(model["box"], COLORS["box"]), (model["locator_installed"], COLORS["locator"])]
    cell_items = []
    for index in range(p.battery_count):
        shift = Pos(0, p.battery_y(index), 0)
        cell_items.extend([(shift * model["cell_body"], COLORS["battery"]),
                           (shift * model["cell_button"], COLORS["button"])])
    loaded = empty + cell_items
    render_scene("empty_holder.png", empty)
    render_scene("loaded_holder.png", loaded)
    layout = [(Pos(0, 0, p.base_thickness)*model["box"], COLORS["box"]),
              (Pos(p.length+2*p.wall_thickness+p.print_gap, 0, 0)*model["locator_print"], COLORS["locator"])]
    render_scene("print_layout.png", layout, camera=(1.4, -1.1, 2.0))
    stacked = loaded + [(Pos(0, 0, p.stack_pitch) * shape, color) for shape, color in loaded]
    render_scene("stacked_holders.png", stacked, camera=(1.7, -1.0, 1.2))
    render_scene("stack_section.png", stacked, camera=(0, -1, 0), section=True, size=(1440, 1000))
    (preview / "render-info.json").write_text(json.dumps({
        "renderer": "PyVista / VTK", "pyvista": pv.__version__, "vtk": pv.vtk_version_info.__str__(),
        "geometry": "Tessellated directly from build123d B-rep, 0.035 mm linear tolerance",
        "views": ["empty_holder.png", "loaded_holder.png", "print_layout.png", "stacked_holders.png", "stack_section.png"],
        "stack_section": "CAD meshes cut at y=0 and capped; reference batteries included",
    }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
