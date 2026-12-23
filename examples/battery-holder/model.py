"""Battery-holder example. Units: mm. Run: python model.py"""

from dataclasses import asdict, dataclass
import json
from math import isfinite, sqrt
from pathlib import Path

from build123d import (
    Align, Box, Color, Compound, Cylinder, Pos, Rectangle, RectangleRounded,
    Rot, export_step, export_stl, extrude, loft,
)


@dataclass(frozen=True)
class Parameters:
    # Design quantities remain named Python variables, including the count.
    battery_count: int = 15
    battery_diameter: float = 10.5
    battery_length: float = 44.5  # Overall envelope, including positive button.
    button_length: float = 1.0
    button_radius: float = 1.9
    battery_gap: float = 2.0
    end_padding: float = 1.75
    side_padding: float = 2.0
    support_end_inset: float = 7.5  # Measured from F edge, as in the prompt formula.
    base_thickness: float = 2.0
    wall_thickness: float = 2.4
    h_inner_high: float = 4.0
    h_inner_low: float = 1.5
    groove_radial_clearance: float = 0.25
    wall_above_battery: float = 1.5
    rim_height: float = 2.0
    locator_height: float = 1.4
    locator_clearance: float = 0.25  # Per side, relative to C2.
    locator_tip_inset: float = 0.6  # Tapered option selected for this iteration.
    glue_plate_thickness: float = 0.4  # User-specified.
    print_gap: float = 12.0

    @property
    def length(self):
        return self.battery_length + 2 * self.end_padding

    @property
    def width(self):
        return (self.battery_count * self.battery_diameter
                + (self.battery_count - 1) * self.battery_gap + 2 * self.side_padding)

    @property
    def pitch(self):
        return self.battery_diameter + self.battery_gap

    @property
    def groove_radius(self):
        return self.battery_diameter / 2 + self.groove_radial_clearance

    @property
    def groove_depth(self):
        return self.h_inner_high - self.h_inner_low

    @property
    def groove_half_chord(self):
        return sqrt(2 * self.groove_radius * self.groove_depth - self.groove_depth ** 2)

    @property
    def battery_center_z(self):
        return self.h_inner_low + self.battery_diameter / 2

    @property
    def battery_top(self):
        return self.h_inner_low + self.battery_diameter

    @property
    def wall_top(self):
        return self.battery_top + self.wall_above_battery

    @property
    def rim_top(self):
        return self.wall_top + self.rim_height

    @property
    def stack_pitch(self):
        # Upper glue plate's underside bears on the lower positioning rim.
        return self.rim_top + self.base_thickness + self.glue_plate_thickness

    def battery_y(self, index):
        return (index - (self.battery_count - 1) / 2) * self.pitch

    def validate(self):
        if type(self.battery_count) is not int or self.battery_count < 1:
            raise ValueError("battery_count must be a positive integer")
        for name, value in asdict(self).items():
            if not isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive")
        if not 0 < self.groove_depth < self.groove_radius:
            raise ValueError("Require 0 < h_inner_high - h_inner_low < groove radius")
        if self.pitch <= 2 * self.groove_half_chord:
            raise ValueError("Grooves must leave a horizontal connecting land")
        if self.length <= 2 * self.support_end_inset:
            raise ValueError("Support must have positive length")
        if self.support_end_inset <= self.end_padding:
            raise ValueError("This example requires unsupported battery ends")
        if self.button_length >= self.battery_length or self.button_radius >= self.battery_diameter / 2:
            raise ValueError("Invalid simplified battery terminal dimensions")
        if self.wall_thickness / 2 <= self.locator_clearance + self.locator_tip_inset:
            raise ValueError("Locator inset would consume its rounded-corner radius")
        if self.locator_height >= self.rim_height:
            raise ValueError("Locator must not bottom out below the lower wall top")


def rounded_profile(p, inward=0.0):
    """C1 and its inward offsets; C1 corner centers are the F vertices."""
    return RectangleRounded(
        p.length + 2 * p.wall_thickness - 2 * inward,
        p.width + 2 * p.wall_thickness - 2 * inward,
        p.wall_thickness - inward,
    )


def build_model(p=Parameters(), *, recorder=None):
    p.validate()

    def save_step(title, objects, description, step_id):
        if recorder is None:
            return
        labels, colors = {}, {}
        for object_id in objects:
            key = object_id.removeprefix("upper-")
            prefix = "上層 · " if object_id.startswith("upper-") else ""
            if key == "holder":
                labels[object_id], colors[object_id] = prefix + "電池盒", "#4b806d"
            elif key == "locator":
                labels[object_id], colors[object_id] = prefix + "底部定位件", "#c99450"
            else:
                labels[object_id] = prefix + f"參考電池 {int(key.removeprefix('battery-')):02d}"
                colors[object_id] = "#87929d"
        recorder.save_step(title, objects=objects, description=description,
                           step_id=step_id, labels=labels, colors=colors)

    c1 = rounded_profile(p)
    c2 = rounded_profile(p, p.wall_thickness / 2)
    f = Rectangle(p.length, p.width)

    base = Pos(0, 0, -p.base_thickness) * extrude(c1, p.base_thickness)
    save_step("建立底板", {"holder": base},
              "以 F 為 z = 0 的參考面，底板向下延伸；底板外緣與外牆外輪廓齊平。", "base")
    walls = extrude(c1 - f, p.wall_top)
    rim = Pos(0, 0, p.wall_top) * extrude(c1 - c2, p.rim_height)
    support_length = p.length - 2 * p.support_end_inset
    support = Box(support_length, p.width, p.h_inner_high,
                  align=(Align.CENTER, Align.CENTER, Align.MIN))
    for index in range(p.battery_count):
        cutter = Pos(0, p.battery_y(index), p.h_inner_low + p.groove_radius) * Cylinder(
            p.groove_radius, support_length + 2, rotation=(0, 90, 0))
        support = support - cutter
    body = base + walls + support
    save_step("凹槽承托與外牆", {"holder": body},
              f"中央承托切出 {p.battery_count} 道淺圓弧槽，槽間保留水平段；外牆高於電池。", "grooves")
    box = body + rim
    box.label = "battery_holder_body"
    box.color = Color(0.20, 0.43, 0.34)
    save_step("加入堆疊定位框", {"holder": box},
              "在外牆頂面加入細框，保留中央開口，供另一盒的底部定位件插入。", "rim")

    # Build this separate printable part plate-down. Its installed pose is inverted.
    plate = extrude(c1, p.glue_plate_thickness)
    root_inset = p.wall_thickness / 2 + p.locator_clearance
    root = Pos(0, 0, p.glue_plate_thickness) * rounded_profile(p, root_inset)
    tip = Pos(0, 0, p.glue_plate_thickness + p.locator_height) * rounded_profile(
        p, root_inset + p.locator_tip_inset)
    locator_print = plate + loft([root, tip], ruled=True)
    locator_print.label = "bottom_locator_print_plate_down"
    locator_print.color = Color(0.83, 0.59, 0.29)
    locator_installed = Pos(0, 0, -p.base_thickness) * Rot(180, 0, 0) * locator_print
    locator_installed.label = "bottom_locator_installed"
    save_step("定位件分開列印", {
        "holder": Pos(0, 0, p.base_thickness) * box,
        "locator": Pos(p.length + 2 * p.wall_thickness + p.print_gap, 0, 0) * locator_print,
    }, f"底部定位件翻面放在盒體旁，{p.glue_plate_thickness:g} mm 薄片朝下，兩件均以底面 z = 0 擺放。", "print-layout")

    # Reference battery: conservative cylindrical body plus a reduced positive button.
    body_length = p.battery_length - p.button_length
    cell_body = Pos(-p.button_length / 2, 0, p.battery_center_z) * Cylinder(
        p.battery_diameter / 2, body_length, rotation=(0, 90, 0))
    cell_button = Pos(p.battery_length / 2 - p.button_length / 2, 0, p.battery_center_z) * Cylinder(
        p.button_radius, p.button_length, rotation=(0, 90, 0))
    reference_cell = cell_body + cell_button
    batteries = []
    for index in range(p.battery_count):
        battery = Pos(0, p.battery_y(index), 0) * reference_cell
        battery.label = f"reference_AAA_{index + 1:02d}"
        battery.color = Color(0.72, 0.73, 0.74)
        batteries.append(battery)
    assembled = {"holder": box, "locator": locator_installed,
                 **{f"battery-{index + 1:02d}": battery for index, battery in enumerate(batteries)}}
    save_step("裝配與電池預覽", assembled,
              f"定位件翻回安裝姿態，黏合於盒底；加入 {p.battery_count} 顆簡化 AAA 電池檢查擺放。", "assembled")
    if recorder is not None:
        stacked = {**assembled, **{f"upper-{key}": Pos(0, 0, p.stack_pitch) * shape
                                  for key, shape in assembled.items()}}
        save_step("兩盒堆疊", stacked,
                  "上層薄片接觸下層定位框，凸起進入框內；此處供觀察裝配，幾何間隙另由 validate.py 檢查。", "stacked")
    return {
        "box": box, "locator_print": locator_print,
        "locator_installed": locator_installed,
        "cell_body": cell_body, "cell_button": cell_button, "batteries": batteries,
    }


def export_model(parts, p=Parameters(), directory=None):
    directory = Path(directory or Path(__file__).parent)
    output = directory / "output"
    output.mkdir(parents=True, exist_ok=True)
    print_box = Pos(0, 0, p.base_thickness) * parts["box"]
    print_locator = parts["locator_print"]
    print_layout = Compound(children=[
        print_box,
        Pos(p.length + 2 * p.wall_thickness + p.print_gap, 0, 0) * print_locator,
    ], label="two_print_parts_no_reference_batteries")
    for name, shape in (("holder_body", print_box), ("bottom_locator", print_locator),
                        ("print_layout", print_layout)):
        if not export_step(shape, output / f"{name}.step"):
            raise RuntimeError(f"STEP export failed: {name}")
        if not export_stl(shape, output / f"{name}.stl", tolerance=0.025, angular_tolerance=0.08):
            raise RuntimeError(f"STL export failed: {name}")
    assembly = Compound(children=[parts["box"], parts["locator_installed"], *parts["batteries"]],
                        label="assembly_with_reference_batteries")
    export_step(assembly, output / "assembly_with_batteries.step")
    (output / "parameters.json").write_text(json.dumps({
        "units": "mm", "parameters": asdict(p), "derived": {
            "length": p.length, "width": p.width,
            "outer_length": p.length + 2 * p.wall_thickness,
            "outer_width": p.width + 2 * p.wall_thickness,
            "groove_depth": p.groove_depth,
            "horizontal_land": p.pitch - 2 * p.groove_half_chord,
            "battery_top": p.battery_top, "wall_top": p.wall_top,
            "rim_top": p.rim_top, "stack_pitch": p.stack_pitch,
        }}, indent=2), encoding="utf-8")
    return output


if __name__ == "__main__":
    parameters = Parameters()
    model = build_model(parameters)
    destination = export_model(model, parameters)
    print(f"Exported {parameters.battery_count} battery slots and two printable parts to {destination}")
