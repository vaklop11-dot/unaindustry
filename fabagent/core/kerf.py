"""Kerf compensation for linear SVG paths using Clipper polygon offsets."""

from __future__ import annotations

import math
from collections.abc import Iterable
from pathlib import Path as FilePath
import xml.etree.ElementTree as ET

from svgpathtools import Line, Path as SVGPath


_CLIPPER_SCALE = 1_000_000
_COORDINATE_LIMIT_MM = 1_000_000_000
_POINT_TOLERANCE = 1e-9


def _same_point(first: complex, second: complex) -> bool:
    return (
        math.isclose(first.real, second.real, abs_tol=_POINT_TOLERANCE)
        and math.isclose(first.imag, second.imag, abs_tol=_POINT_TOLERANCE)
    )


def _to_clipper_path(path: SVGPath) -> tuple[list[tuple[int, int]], bool]:
    if not isinstance(path, SVGPath):
        raise TypeError("Each item in paths must be an svgpathtools.Path.")
    if not path:
        raise ValueError("Empty SVG paths cannot be offset.")
    if any(not isinstance(segment, Line) for segment in path):
        raise ValueError("Only linear SVG paths are supported; flatten curves first.")

    points = [complex(path[0].start)]
    for segment in path:
        if not _same_point(points[-1], complex(segment.start)):
            raise ValueError("SVG path segments must be continuous.")
        points.append(complex(segment.end))

    closed = _same_point(points[0], points[-1])
    if closed:
        points.pop()
    if len(points) < (3 if closed else 2):
        raise ValueError("Path has too few distinct points to offset.")

    clipper_path = []
    for point in points:
        if not math.isfinite(point.real) or not math.isfinite(point.imag):
            raise ValueError("Path coordinates must be finite.")
        if max(abs(point.real), abs(point.imag)) > _COORDINATE_LIMIT_MM:
            raise ValueError("Path coordinates exceed the supported range.")
        scaled = (
            int(round(point.real * _CLIPPER_SCALE)),
            int(round(point.imag * _CLIPPER_SCALE)),
        )
        if not clipper_path or scaled != clipper_path[-1]:
            clipper_path.append(scaled)

    if closed and len(clipper_path) > 1 and clipper_path[0] == clipper_path[-1]:
        clipper_path.pop()
    if len(clipper_path) < (3 if closed else 2):
        raise ValueError("Path has too few distinct points at Clipper precision.")

    return clipper_path, closed


def _from_clipper_path(points: list[tuple[int, int]]) -> SVGPath:
    coordinates = [
        complex(x / _CLIPPER_SCALE, y / _CLIPPER_SCALE)
        for x, y in points
    ]
    if len(coordinates) > 1 and _same_point(coordinates[0], coordinates[-1]):
        coordinates.pop()
    lines = [
        Line(coordinates[index], coordinates[(index + 1) % len(coordinates)])
        for index in range(len(coordinates))
    ]
    return SVGPath(*lines)


def offset_paths(
    paths: Iterable[SVGPath],
    kerf_mm: float,
    direction: str,
) -> list[SVGPath]:
    """Offset closed contours or buffer open lines by half the kerf.

    Closed contours are treated as independent outer polygons: ``in`` shrinks
    and ``out`` expands them. Open lines become round-capped stroked polygons
    of radius ``kerf_mm / 2``; their result is unioned by Clipper.
    """
    try:
        import pyclipper
    except ImportError as exc:
        raise RuntimeError(
            "pyclipper is required for kerf compensation; install pyclipper>=1.3."
        ) from exc

    try:
        kerf = float(kerf_mm)
    except (TypeError, ValueError) as exc:
        raise ValueError("kerf_mm must be a finite non-negative number.") from exc
    if not math.isfinite(kerf) or kerf < 0:
        raise ValueError("kerf_mm must be a finite non-negative number.")
    if direction not in ("in", "out"):
        raise ValueError("direction must be 'in' or 'out'.")

    closed_paths: list[list[tuple[int, int]]] = []
    open_paths: list[list[tuple[int, int]]] = []
    parsed_paths: list[tuple[list[tuple[int, int]], bool]] = []
    for path in paths:
        points, closed = _to_clipper_path(path)
        parsed_paths.append((points, closed))
        if closed:
            if pyclipper.Area(points) == 0:
                raise ValueError("Closed paths must enclose a non-zero area.")
            if not pyclipper.Orientation(points):
                points.reverse()
            closed_paths.append(points)
        else:
            open_paths.append(points)

    if kerf == 0:
        return [
            _from_clipper_path(points + ([points[0]] if closed else []))
            for points, closed in parsed_paths
        ]

    radius = kerf / 2
    delta = radius * _CLIPPER_SCALE
    results: list[SVGPath] = []

    if closed_paths:
        closed_offset = pyclipper.PyclipperOffset(
            miter_limit=2.0,
            arc_tolerance=_CLIPPER_SCALE * 0.01,
        )
        for points in closed_paths:
            closed_offset.AddPath(
                points,
                pyclipper.JT_MITER,
                pyclipper.ET_CLOSEDPOLYGON,
            )
        signed_delta = -delta if direction == "in" else delta
        results.extend(
            _from_clipper_path(points)
            for points in closed_offset.Execute(signed_delta)
        )

    if open_paths:
        open_offset = pyclipper.PyclipperOffset(
            miter_limit=2.0,
            arc_tolerance=_CLIPPER_SCALE * 0.01,
        )
        for points in open_paths:
            open_offset.AddPath(
                points,
                pyclipper.JT_ROUND,
                pyclipper.ET_OPENROUND,
            )
        results.extend(
            _from_clipper_path(points)
            for points in open_offset.Execute(delta)
        )

    return results


class KerfOffset:
    """Apply a kerf offset to linear SVG path elements."""

    def __init__(self, kerf_width_mm: float = 0.2) -> None:
        try:
            self.kerf = float(kerf_width_mm)
        except (TypeError, ValueError) as exc:
            raise ValueError("kerf_width_mm must be a finite non-negative number.") from exc
        if not math.isfinite(self.kerf) or self.kerf < 0:
            raise ValueError("kerf_width_mm must be a finite non-negative number.")

    def offset_svg_content(self, svg_content: str, direction: str = "inward") -> str:
        if direction == "inward":
            clipper_direction = "in"
        elif direction == "outward":
            clipper_direction = "out"
        else:
            raise ValueError("direction must be 'inward' or 'outward'.")
        if not isinstance(svg_content, str) or not svg_content.strip():
            raise ValueError("svg_content must be non-empty SVG XML.")

        try:
            parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
            root = ET.fromstring(svg_content, parser=parser)
        except ET.ParseError as exc:
            raise ValueError(f"Invalid SVG XML: {exc}") from exc
        if root.tag.rsplit("}", 1)[-1] != "svg":
            raise ValueError("Input document root must be <svg>.")

        elements = [
            element for element in root.iter()
            if element.tag.rsplit("}", 1)[-1] == "path"
        ]
        if not elements:
            raise ValueError("SVG must contain at least one <path> element.")

        for element in elements:
            data = element.get("d")
            if not data:
                raise ValueError("Every SVG <path> must have a non-empty d attribute.")
            try:
                path = SVGPath(*()) if not data.strip() else __import__(
                    "svgpathtools", fromlist=["parse_path"]
                ).parse_path(data)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid SVG path data: {exc}") from exc

            result = offset_paths([path], self.kerf, clipper_direction)
            if not result:
                raise ValueError("Kerf offset removed an SVG path completely.")
            element.set("d", " ".join(path.d() for path in result))

        if root.tag.startswith("{"):
            ET.register_namespace("", root.tag[1:].split("}", 1)[0])
        return ET.tostring(root, encoding="unicode")

    def offset_svg_file(
        self,
        input_svg: str | FilePath,
        output_svg: str | FilePath,
        direction: str = "inward",
    ) -> None:
        input_path = FilePath(input_svg)
        output_path = FilePath(output_svg)
        svg_content = input_path.read_text(encoding="utf-8")
        offset_content = self.offset_svg_content(svg_content, direction=direction)
        output_path.write_text(offset_content, encoding="utf-8")
