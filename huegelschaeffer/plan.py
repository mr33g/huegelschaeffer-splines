"""Section-plane planning; no document objects are created while editing."""

from dataclasses import dataclass
import math


@dataclass
class SectionPlane:
    offset: float
    expression: str = ''
    existing: object = None

    @property
    def name(self):
        return self.existing.name if self.existing is not None else 'New section plane'


def plane_frame(plane):
    """Construction-plane geometry is in root coordinates, including proxies."""
    if not plane.isValid:
        raise ValueError('The selected plane no longer exists.')
    geometry = plane.geometry
    origin = tuple(geometry.origin.asArray())
    normal = tuple(geometry.normal.asArray())
    length = math.sqrt(sum(v * v for v in normal))
    if length < 1e-12:
        raise ValueError('The selected plane has no valid normal.')
    return origin, tuple(v / length for v in normal)


def parallel_offset(reference, plane):
    origin, normal = plane_frame(reference)
    other_origin, other_normal = plane_frame(plane)
    if abs(sum(a * b for a, b in zip(normal, other_normal))) < 1.0 - 1e-8:
        raise ValueError('Select a plane parallel to the reference plane.')
    return sum((b - a) * n for a, b, n in zip(origin, other_origin, normal))


class SectionPlan:
    def __init__(self):
        self.rails = [None, None, None]  # upper, middle, lower
        self.reference = None
        self.planes = []

    def set_reference(self, reference):
        plane_frame(reference)
        offsets = [parallel_offset(reference, p.existing) if p.existing is not None
                   else p.offset for p in self.planes]
        for i, offset in enumerate(offsets):
            if any(abs(offset - previous) < 1e-7 for previous in offsets[:i]):
                raise ValueError('This reference would put two sections on the same plane.')
        self.reference = reference
        for plane, offset in zip(self.planes, offsets):
            plane.offset = offset

    def add(self, offset, expression='', existing=None, replace=None):
        if self.reference is None:
            raise ValueError('Select a reference plane first.')
        if not math.isfinite(offset):
            raise ValueError('Enter a finite distance.')
        if any(abs(offset - p.offset) < 1e-7 for i, p in enumerate(self.planes)
               if i != replace):
            raise ValueError('There is already a section at this distance.')
        plane = SectionPlane(offset, expression, existing)
        if replace is None:
            self.planes.append(plane)
            return len(self.planes) - 1
        if self.planes[replace].existing is not None:
            raise ValueError('Existing planes are read-only. Remove one from the list to replace it.')
        self.planes[replace] = plane
        return replace

    def add_existing(self, plane):
        if self.reference is None:
            raise ValueError('Select a reference plane first.')
        offset = parallel_offset(self.reference, plane)
        return self.add(offset, existing=plane)

    def validate(self):
        if any(rail is None or not rail.isValid for rail in self.rails):
            raise ValueError('Select three valid sketch curves.')
        if len({rail.entityToken for rail in self.rails}) != 3:
            raise ValueError('Select a different spline for each rail.')
        if self.reference is None:
            raise ValueError('Select a reference plane.')
        self.set_reference(self.reference)
        if not self.planes:
            raise ValueError('Add at least one section plane.')


def create_sections(plan, root, make_plane, make_section, value_input):
    """Commit all sections or remove this attempt's objects on any failure.

    Existing planes and a zero-offset reference plane never enter the owned list.
    Fusion also wraps the execute event in an undo transaction.
    """
    plan.validate()
    owned_planes, sketches = [], []
    try:
        for index, entry in enumerate(plan.planes):
            try:
                if entry.existing is not None:
                    plane = entry.existing
                else:
                    plane, owned = make_plane(root, plan.reference, entry.offset,
                                              value_input(entry.expression))
                    if owned:
                        owned_planes.append(plane)
                result = make_section(root, plane, entry.offset,
                                      plan.rails[0], plan.rails[2], plan.rails[1])
                sketches.append(result['sketch'])
            except Exception as error:
                raise ValueError('Section {} ({}): {}'.format(index + 1, entry.name, error)) from error
    except Exception:
        for entity in reversed(sketches):
            if entity.isValid:
                entity.deleteMe()
        for plane in reversed(owned_planes):
            if plane.isValid:
                plane.deleteMe()
        raise
    return sketches
