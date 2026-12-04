"""Generate interlocking rectangular slot paths for a rectangular part."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET

from svgpathtools import Line, Path as SVGPath


class SlotGenerator:
    """Create rectangular edge notches for press-fit laser-cut parts."""

    def __init__(
        self,
        material_thickness_mm: float = 3.0,
        slot_width_mm: float | None = None,
    ) -> None:
        self.material = float(material_thickness_mm)
        self.slot_width = (
            self.material + 0.1 if slot_width_mm is None else float(slot_width_mm)
        )
        if not math.isfinite(self.material) or self.material <= 0:
            raise ValueError("material_thickness_mm must be a finite positive number.")
        if not math.isfinite(self.slot_width) or self.slot_width <= 0:
            raise ValueError("slot_width_mm must be a finite positive number.")

    def add_tabs_to_rectangle(
        self,
        width_mm: float,
        height_mm: float,
        n_tabs_per_side: int = 2,
    ) -> list[SVGPath]:
        """Return one closed outline with inward rectangular notches.

        Notches are evenly spaced on every side. Their width is ``slot_width``;
        their depth is half the material thickness.
        """
        width = float(width_mm)
        height = float(height_mm)
        if not math.isfinite(width) or not math.isfinite(height) or width <= 0 or height <= 0:
            raise ValueError("Rectangle dimensions must be finite positive numbers.")
        if isinstance(n_tabs_per_side, bool) or not isinstance(n_tabs_per_side, int):
            raise ValueError("n_tabs_per_side must be a non-negative integer.")
        if n_tabs_per_side < 0:
            raise ValueError("n_tabs_per_side must be a non-negative integer.")

        depth = self.material / 2
        if depth >= min(width, height):
            raise ValueError("Notch depth must be smaller than both rectangle dimensions.")

        sides = (
            (complex(0, 0), complex(width, 0), complex(0, 1), width),
            (complex(width, 0), complex(width, height), complex(-1, 0), height),
            (complex(width, height), complex(0, height), complex(0, -1), width),
            (complex(0, height), complex(0, 0), complex(1, 0), height),
        )
        points = [sides[0][0]]
        for start, end, inward, length in sides:
            tangent = (end - start) / length
            spacing = length / (n_tabs_per_side + 1)
            if n_tabs_per_side and self.slot_width >= spacing:
                raise ValueError("Slot width must be smaller than the spacing between slots.")

            for index in range(n_tabs_per_side):
                center = spacing * (index + 1)
                notch_start = start + tangent * (center - self.slot_width / 2)
                notch_end = start + tangent * (center + self.slot_width / 2)
                points.extend((
                    notch_start,
                    notch_start + inward * depth,
                    notch_end + inward * depth,
                    notch_end,
                ))
            points.append(end)

        points.pop()
        outline = SVGPath(*(
            Line(points[index], points[(index + 1) % len(points)])
            for index in range(len(points))
        ))
        return [outline]

    def add_tabs_to_circle(self, radius_mm: float, n_tabs: int = 8) -> list[SVGPath]:
        """Circle notch geometry is deferred pending a defined mating design."""
        raise NotImplementedError(
            "Circular tabs are not defined yet; specify inward notches or outward tabs."
        )

    def generate_interlocking_slots(
        self,
        piece1_path: SVGPath,
        piece2_path: SVGPath,
    ) -> list[SVGPath]:
        """Interlocking geometry is deferred until slot direction and placement are defined."""
        raise NotImplementedError(
            "Interlocking slots need a defined joint orientation and placement."
        )


def _svg_length_mm(value: str, name: str) -> float:
    match = re.fullmatch(
        r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*(mm)?\s*",
        value,
    )
    if not match:
        raise ValueError(f"{name} must be a numeric SVG coordinate in mm.")
    result = float(match.group(1))
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite.")
    return result


def add_tabs_to_svg(
    svg_text: str,
    generator: SlotGenerator,
    n_tabs_per_side: int = 2,
) -> str:
    """Replace untransformed SVG rectangles with tab-notched closed paths.

    Rectangle coordinates are interpreted as millimeters. All non-rectangle
    SVG elements and rectangle presentation attributes are retained.
    """
    try:
        parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
        root = ET.fromstring(svg_text, parser=parser)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid SVG XML: {exc}") from exc

    if root.tag.rsplit("}", 1)[-1] != "svg":
        raise ValueError("Input document root must be <svg>.")

    rectangles: list[ET.Element] = []

    def has_transform(element: ET.Element) -> bool:
        if "transform" in element.attrib:
            return True
        style = element.get("style", "")
        return any(
            name.strip().lower() == "transform" and value.strip().lower() != "none"
            for declaration in style.split(";")
            if ":" in declaration
            for name, value in (declaration.split(":", 1),)
        )

    def collect(element: ET.Element, inherited_transform: bool = False) -> None:
        for child in list(element):
            transformed = inherited_transform or has_transform(child)
            if child.tag.rsplit("}", 1)[-1] == "rect":
                if transformed:
                    raise ValueError("Transformed rectangles are not supported.")
                rectangles.append(child)
            else:
                collect(child, transformed)

    collect(root, has_transform(root))
    if not rectangles:
        raise ValueError("SVG must contain at least one untransformed <rect>.")

    replacements: list[tuple[ET.Element, ET.Element]] = []
    for rectangle in rectangles:
        if any(
            _svg_length_mm(rectangle.get(attribute, "0"), attribute) != 0
            for attribute in ("rx", "ry")
        ):
            raise ValueError("Rounded rectangles are not supported.")
        x = _svg_length_mm(rectangle.get("x", "0"), "rect x")
        y = _svg_length_mm(rectangle.get("y", "0"), "rect y")
        width = _svg_length_mm(rectangle.get("width", ""), "rect width")
        height = _svg_length_mm(rectangle.get("height", ""), "rect height")
        path = generator.add_tabs_to_rectangle(width, height, n_tabs_per_side)[0]
        translated = SVGPath(*(
            Line(segment.start + complex(x, y), segment.end + complex(x, y))
            for segment in path
        ))

        namespace = root.tag[1:].split("}", 1)[0] if root.tag.startswith("{") else ""
        path_tag = "{" + namespace + "}path" if namespace else "path"
        attributes = {
            key: value for key, value in rectangle.attrib.items()
            if key not in {"x", "y", "width", "height", "rx", "ry", "transform"}
        }
        attributes["d"] = translated.d()
        replacements.append((rectangle, ET.Element(path_tag, attributes)))

    for old_element, new_element in replacements:
        for parent in root.iter():
            children = list(parent)
            if old_element in children:
                parent.remove(old_element)
                parent.insert(children.index(old_element), new_element)
                break

    if root.tag.startswith("{"):
        ET.register_namespace("", root.tag[1:].split("}", 1)[0])
    return ET.tostring(root, encoding="unicode")


def generate_slot_edges(
    rect_w: float,
    rect_h: float,
    material_mm: float,
    slot_width_mm: float | None = None,
    n_tabs: int = 4,
) -> list[SVGPath]:
    """Return open, three-edge paths for slots centered on rectangle edges.

    The first four slots are centered on each side. Additional slots, up to
    ``n_tabs``, are placed at quarter points along the longer sides. The
    rectangle origin is its top-left corner; slot depth is ``material_mm``.
    """
    rect_w = float(rect_w)
    rect_h = float(rect_h)
    material_mm = float(material_mm)
    slot_width = material_mm + 0.1 if slot_width_mm is None else float(slot_width_mm)

    values = (rect_w, rect_h, material_mm, slot_width)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Rectangle, material and slot dimensions must be finite.")
    if rect_w <= 0 or rect_h <= 0 or material_mm <= 0 or slot_width <= 0:
        raise ValueError("Rectangle, material and slot dimensions must be positive.")
    if material_mm >= min(rect_w, rect_h):
        raise ValueError("Material depth must be smaller than both rectangle dimensions.")
    if isinstance(n_tabs, bool) or not isinstance(n_tabs, int) or n_tabs < 4:
        raise ValueError("n_tabs must be an integer of at least 4.")

    edges = [
        ("top", rect_w, rect_h / 2),
        ("right", rect_h, rect_w / 2),
        ("bottom", rect_w, rect_h / 2),
        ("left", rect_h, rect_w / 2),
    ]
    longest = max(rect_w, rect_h)
    long_edge_names = {
        name for name, length, _ in edges if math.isclose(length, longest)
    }

    quarter_positions: list[tuple[str, float]] = []
    if {"top", "bottom"} <= long_edge_names:
        quarter_positions.extend([
            ("top", 0.25), ("bottom", 0.25),
            ("top", 0.75), ("bottom", 0.75),
        ])
    if {"left", "right"} <= long_edge_names:
        quarter_positions.extend([
            ("right", 0.25), ("left", 0.25),
            ("right", 0.75), ("left", 0.75),
        ])

    extra_count = n_tabs - 4
    if extra_count > len(quarter_positions):
        raise ValueError(
            f"n_tabs cannot exceed {4 + len(quarter_positions)} "
            "for this rectangle using quarter-point slots."
        )

    positions = {name: [0.5] for name, _, _ in edges}
    for name, fraction in quarter_positions[:extra_count]:
        positions[name].append(fraction)

    for name, length, _ in edges:
        centers = sorted(fraction * length for fraction in positions[name])
        if slot_width >= length:
            raise ValueError(f"Slot width must be smaller than the {name} edge.")
        if any(
            right - left <= slot_width
            for left, right in zip(centers, centers[1:])
        ):
            raise ValueError(f"Slots overlap along the {name} edge.")

    paths: list[SVGPath] = []
    for name, length, _ in edges:
        for fraction in positions[name]:
            along = fraction * length
            half_width = slot_width / 2

            if name == "top":
                start = complex(along - half_width, 0)
                inner_start = complex(along - half_width, material_mm)
                inner_end = complex(along + half_width, material_mm)
                end = complex(along + half_width, 0)
            elif name == "bottom":
                start = complex(along - half_width, rect_h)
                inner_start = complex(along - half_width, rect_h - material_mm)
                inner_end = complex(along + half_width, rect_h - material_mm)
                end = complex(along + half_width, rect_h)
            elif name == "right":
                start = complex(rect_w, along - half_width)
                inner_start = complex(rect_w - material_mm, along - half_width)
                inner_end = complex(rect_w - material_mm, along + half_width)
                end = complex(rect_w, along + half_width)
            else:
                start = complex(0, along - half_width)
                inner_start = complex(material_mm, along - half_width)
                inner_end = complex(material_mm, along + half_width)
                end = complex(0, along + half_width)

            paths.append(SVGPath(
                Line(start, inner_start),
                Line(inner_start, inner_end),
                Line(inner_end, end),
            ))

    return paths
