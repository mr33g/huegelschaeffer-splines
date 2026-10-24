"""Temporary section-plane graphics; no construction geometry is created."""

import math
import adsk.core
import adsk.fusion

from .plan import plane_frame


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def sample_rails(rails):
    points = []
    for rail in rails:
        evaluator = rail.worldGeometry.evaluator
        ok, start, end = evaluator.getParameterExtents()
        if not ok:
            raise ValueError('Could not read the selected rail geometry.')
        ok, samples = evaluator.getPointsAtParameters([
            start + (end - start) * i / 32 for i in range(33)
        ])
        if not ok:
            raise ValueError('Could not sample the selected rail geometry.')
        points.extend(tuple(p.asArray()) for p in samples)
    return points


def preview_frame(reference, points):
    origin, normal = plane_frame(reference)
    seed = (1., 0., 0.) if abs(normal[0]) < .9 else (0., 1., 0.)
    u = _cross(normal, seed)
    length = math.sqrt(_dot(u, u))
    u = tuple(x / length for x in u)
    v = _cross(normal, u)
    relative = [tuple(p[i] - origin[i] for i in range(3)) for p in points]
    bounds = [(_dot(p, u), _dot(p, v)) for p in relative]
    low_u, high_u = min(p[0] for p in bounds), max(p[0] for p in bounds)
    low_v, high_v = min(p[1] for p in bounds), max(p[1] for p in bounds)
    center_u, center_v = (low_u + high_u) / 2, (low_v + high_v) / 2
    center = tuple(origin[i] + center_u*u[i] + center_v*v[i] for i in range(3))
    half_u = max((high_u - low_u) * .6, .5)
    half_v = max((high_v - low_v) * .6, .5)
    return center, normal, u, v, half_u, half_v


class PlanePreview:
    def __init__(self, root):
        self.root = root
        self.graphics = None
        self.outlines = []
        self.candidate = None

    def clear(self):
        if self.graphics is not None and self.graphics.isValid:
            self.graphics.deleteMe()
        self.graphics = None
        self.outlines.clear()
        self.candidate = None

    def draw(self, frame, offsets, selected=-1, candidate=None):
        center, normal, u, v, half_u, half_v = frame
        if self.graphics is None or not self.graphics.isValid:
            self.graphics = self.root.customGraphicsGroups.add()
            self.graphics.isChildrenSelectable = False
            self.graphics.isSelectable = False
            self.outlines.clear()
            self.candidate = None

        def coordinates(offset):
            coords = []
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                coords.extend(center[i] + offset*normal[i] + a*half_u*u[i] + b*half_v*v[i]
                              for i in range(3))
            return tuple(coords)

        # Retain the group and existing outlines throughout a drag. Only the
        # candidate's coordinates change; completed planes remain untouched.
        while len(self.outlines) > len(offsets):
            self.outlines.pop().delete()
        for index, offset in enumerate(offsets):
            coords = coordinates(offset)
            if index == len(self.outlines):
                self.outlines.append(_Outline(self.graphics, coords))
            self.outlines[index].update(coords, index == selected)
        if candidate is not None:
            coords = coordinates(candidate)
            if self.candidate is None:
                self.candidate = _Outline(self.graphics, coords)
            self.candidate.update(coords, True)
        elif self.candidate is not None:
            self.candidate.set_visible(False)
        # The command event redraws the viewport after this atomic update.


class _Outline:
    def __init__(self, group, coords):
        self.coords = coords
        self.highlighted = None
        coordinates = adsk.fusion.CustomGraphicsCoordinates.create(coords)
        self.lines = group.addLines(coordinates, [0, 1, 1, 2, 2, 3, 3, 0], False)
        self.lines.isSelectable = False
        self.fill = group.addMesh(coordinates, [0, 1, 2, 0, 2, 3], [], [])
        self.fill.isSelectable = False

    def update(self, coords, highlighted):
        if coords != self.coords:
            self.lines.coordinates = adsk.fusion.CustomGraphicsCoordinates.create(coords)
            self.fill.coordinates = adsk.fusion.CustomGraphicsCoordinates.create(coords)
            self.coords = coords
        if highlighted != self.highlighted:
            rgb = (230, 155, 45) if highlighted else (205, 165, 90)
            self.lines.color = adsk.fusion.CustomGraphicsSolidColorEffect.create(
                adsk.core.Color.create(*rgb, 255))
            self.fill.color = adsk.fusion.CustomGraphicsSolidColorEffect.create(
                adsk.core.Color.create(*rgb, 255))
            self.fill.setOpacity(0.24 if highlighted else 0.08, True)
            self.lines.weight = 1.5 if highlighted else 1.0
            self.highlighted = highlighted
        self.set_visible(True)

    def set_visible(self, visible):
        if self.lines.isVisible != visible:
            self.lines.isVisible = visible
        if self.fill.isVisible != visible:
            self.fill.isVisible = visible

    def delete(self):
        self.lines.deleteMe()
        self.fill.deleteMe()
