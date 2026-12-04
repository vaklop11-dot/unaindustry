import pytest
from svgpathtools import Line

from fabagent.laser.slots import SlotGenerator


def test_rectangle_has_two_3_1_by_1_5_notches_per_side():
    generator = SlotGenerator(material_thickness_mm=3.0)
    paths = generator.add_tabs_to_rectangle(100, 50, n_tabs_per_side=2)

    assert len(paths) == 1
    path = paths[0]
    xmin, xmax, ymin, ymax = path.bbox()
    assert xmax - xmin == pytest.approx(100)
    assert ymax - ymin == pytest.approx(50)

    notch_bottoms = []
    for segment in path:
        assert isinstance(segment, Line)
        dx = abs(segment.end.real - segment.start.real)
        dy = abs(segment.end.imag - segment.start.imag)
        if dx == pytest.approx(3.1) and dy == pytest.approx(0):
            distance_to_horizontal_edge = min(
                abs(segment.start.imag - ymin),
                abs(ymax - segment.start.imag),
            )
            if distance_to_horizontal_edge == pytest.approx(1.5):
                notch_bottoms.append((segment, distance_to_horizontal_edge))
        elif dy == pytest.approx(3.1) and dx == pytest.approx(0):
            distance_to_vertical_edge = min(
                abs(segment.start.real - xmin),
                abs(xmax - segment.start.real),
            )
            if distance_to_vertical_edge == pytest.approx(1.5):
                notch_bottoms.append((segment, distance_to_vertical_edge))

    assert len(notch_bottoms) == 8
    assert all(depth == pytest.approx(1.5) for _, depth in notch_bottoms)


def test_slot_width_can_be_overridden():
    generator = SlotGenerator(material_thickness_mm=3, slot_width_mm=3.4)

    assert generator.slot_width == pytest.approx(3.4)


def test_rectangle_rejects_slots_that_would_overlap():
    generator = SlotGenerator(material_thickness_mm=3)

    with pytest.raises(ValueError, match="spacing"):
        generator.add_tabs_to_rectangle(8, 8, n_tabs_per_side=2)
