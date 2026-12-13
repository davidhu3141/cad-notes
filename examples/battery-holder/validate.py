"""Geometric checks, mesh checks and parameter-change checks. Run after model.py."""

from dataclasses import replace
import json
from math import isclose
from pathlib import Path
import time

import trimesh
from build123d import Pos, import_step
from model import Parameters, build_model


def overlap_volume(a, b):
    return sum(shape.volume for shape in a.intersect(b))


def run_checks():
    start = time.perf_counter()
    p = Parameters()
    model = build_model(p)
    results = []

    def check(name, condition, **measurements):
        results.append({"check": name, "passed": bool(condition), **measurements})

    for name in ("box", "locator_print", "locator_installed"):
        shape = model[name]
        check(f"{name}: valid single solid", shape.is_valid and len(shape.solids()) == 1,
              solid_count=len(shape.solids()), volume_mm3=round(shape.volume, 6))

    bounds = model["box"].bounding_box()
    check("outer dimensions follow F plus outward wall offset",
          isclose(bounds.size.X, p.length + 2*p.wall_thickness, abs_tol=1e-6)
          and isclose(bounds.size.Y, p.width + 2*p.wall_thickness, abs_tol=1e-6)
          and isclose(bounds.min.Z, -p.base_thickness, abs_tol=1e-6),
          bounding_box_mm=[round(bounds.size.X, 4), round(bounds.size.Y, 4), round(bounds.size.Z, 4)])

    cells = model["batteries"]
    check("reference cell count matches slot count", len(cells) == p.battery_count,
          battery_count=len(cells))
    intersections = [overlap_volume(model["box"], cell) for cell in cells]
    check("all reference batteries clear the holder solid", max(intersections) < 1e-6,
          max_intersection_mm3=round(max(intersections), 9))
    distances = [model["box"].distance_to(cell) for cell in cells]
    check("all batteries contact their groove bottoms", max(distances) < 1e-5,
          max_distance_mm=round(max(distances), 9))
    minimum_cell_gap = min(cells[i].distance_to(cells[i+1]) for i in range(len(cells)-1))
    check("neighboring batteries retain requested gap", isclose(minimum_cell_gap, p.battery_gap, abs_tol=1e-5),
          minimum_gap_mm=round(minimum_cell_gap, 6))
    check("groove arcs are shallow and separated by flat lands",
          0 < p.groove_depth < p.groove_radius and p.pitch > 2*p.groove_half_chord,
          depth_mm=p.groove_depth, radius_mm=p.groove_radius,
          horizontal_land_mm=round(p.pitch - 2*p.groove_half_chord, 6))

    upper_box = Pos(0, 0, p.stack_pitch) * model["box"]
    upper_locator = Pos(0, 0, p.stack_pitch) * model["locator_installed"]
    stack_pairs = [(lower, upper) for lower in (model["box"], model["locator_installed"])
                   for upper in (upper_box, upper_locator)]
    stack_intersections = [overlap_volume(a, b) for a, b in stack_pairs]
    check("two stacked holders have no solid overlap", max(stack_intersections) < 1e-6,
          max_intersection_mm3=round(max(stack_intersections), 9))
    stack_contact = model["box"].distance_to(upper_locator)
    check("upper glue plate contacts lower locating rim", stack_contact < 1e-5,
          contact_distance_mm=round(stack_contact, 9))
    lower_battery_intersections = [overlap_volume(upper_locator, cell) for cell in cells]
    check("stacked upper locator clears all lower batteries", max(lower_battery_intersections) < 1e-6,
          max_intersection_mm3=round(max(lower_battery_intersections), 9),
          vertical_envelope_clearance_mm=round(p.rim_top-p.locator_height-p.battery_top, 6))
    check("glued locator does not overlap holder body", overlap_volume(model["box"], model["locator_installed"]) < 1e-6
          and model["box"].distance_to(model["locator_installed"]) < 1e-5)

    output = Path(__file__).parent / "output"
    for stem, key in (("holder_body", "box"), ("bottom_locator", "locator_print")):
        mesh = trimesh.load(output / f"{stem}.stl", force="mesh")
        check(f"{stem}: STL watertight and correctly oriented",
              mesh.is_watertight and mesh.is_winding_consistent and mesh.volume > 0,
              triangle_count=len(mesh.faces))
        restored = import_step(output / f"{stem}.step")
        check(f"{stem}: STEP round-trip preserves solid and volume",
              restored.is_valid and len(restored.solids()) == 1
              and isclose(restored.volume, model[key].volume, rel_tol=1e-7),
              volume_delta_mm3=round(restored.volume-model[key].volume, 8))

    for count in (1, 3):
        variant_p = replace(p, battery_count=count)
        variant = build_model(variant_p)
        variant_cells = variant["batteries"]
        check(f"count={count}: regenerates valid fitting geometry",
              variant["box"].is_valid and variant["locator_print"].is_valid
              and len(variant_cells) == count
              and all(overlap_volume(variant["box"], cell) < 1e-6 for cell in variant_cells)
              and isclose(variant["box"].bounding_box().size.Y,
                          variant_p.width + 2*variant_p.wall_thickness, abs_tol=1e-6),
              outer_width_mm=round(variant["box"].bounding_box().size.Y, 6))

    for label, invalid in (("zero count", replace(p, battery_count=0)),
                           ("semicircle instead of shallow arc", replace(p, h_inner_high=p.h_inner_low+p.groove_radius)),
                           ("locator bottoms out", replace(p, locator_height=p.rim_height))):
        rejected = False
        try:
            build_model(invalid)
        except ValueError:
            rejected = True
        check(f"invalid parameter rejected: {label}", rejected)

    report = {"passed": all(item["passed"] for item in results),
              "checks_passed": sum(item["passed"] for item in results), "checks_total": len(results),
              "elapsed_seconds": round(time.perf_counter()-start, 2), "results": results,
              "not_verified": ["Physical print fit and printer-specific tolerances", "Glue adhesion and long-term load capacity",
                               "Strength of the 0.4 mm plate", "Arbitrary parameter combinations beyond tested cases"]}
    (output / "validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    for item in results:
        print(("PASS " if item["passed"] else "FAIL ") + item["check"])
    print(f"{report['checks_passed']}/{report['checks_total']} checks passed in {report['elapsed_seconds']} seconds")
    if not report["passed"]:
        raise SystemExit(1)
    return report


if __name__ == "__main__":
    run_checks()
