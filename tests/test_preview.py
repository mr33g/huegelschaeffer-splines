"""Preview objects survive slider updates; rollback invalidation is recoverable."""
import sys
from types import SimpleNamespace
import unittest

import test_addin_lifecycle as lifecycle


class Lines:
    def __init__(self, coordinates):
        self._coordinates = coordinates
        self.updates = 0
        self.isVisible = True
        self.isValid = True

    @property
    def coordinates(self):
        return self._coordinates

    @coordinates.setter
    def coordinates(self, value):
        self._coordinates = value
        self.updates += 1

    def setOpacity(self, value, override):
        self.opacity = value

    def deleteMe(self):
        self.isValid = False


class Group:
    def __init__(self):
        self.isValid = True
        self.lines = []
        self.meshes = []

    def addLines(self, coordinates, indices, strip):
        line = Lines(coordinates)
        self.lines.append(line)
        return line

    def addMesh(self, coordinates, indices, normals, normal_indices):
        mesh = Lines(coordinates)
        self.meshes.append(mesh)
        return mesh

    def deleteMe(self):
        self.isValid = False


class Groups:
    def __init__(self):
        self.created = []

    def add(self):
        group = Group()
        self.created.append(group)
        return group


class PreviewTests(unittest.TestCase):
    def setUp(self):
        lifecycle.LifecycleTests.setUp(self)
        core, fusion = sys.modules['adsk.core'], sys.modules['adsk.fusion']
        core.Color = SimpleNamespace(create=lambda *rgba: rgba)
        fusion.CustomGraphicsCoordinates = SimpleNamespace(create=lambda coords: tuple(coords))
        fusion.CustomGraphicsSolidColorEffect = SimpleNamespace(create=lambda color: color)
        self.module = sys.modules['test_addin.huegelschaeffer.preview']
        self.root = SimpleNamespace(customGraphicsGroups=Groups())
        self.preview = self.module.PlanePreview(self.root)
        self.frame = ((0, 0, 0), (0, 0, 1), (1, 0, 0), (0, 1, 0), 2, 3)

    def tearDown(self):
        lifecycle.LifecycleTests.tearDown(self)

    def test_drag_updates_candidate_without_recreating_completed_planes(self):
        self.preview.draw(self.frame, [1, 3], candidate=5)
        group = self.preview.graphics
        completed = [outline.lines for outline in self.preview.outlines]
        candidate = self.preview.candidate.lines
        for value in range(6, 100):
            self.preview.draw(self.frame, [1, 3], candidate=value)
        self.assertIs(self.preview.graphics, group)
        self.assertTrue(group.isValid)
        self.assertEqual(len(group.lines), 3)
        self.assertEqual(len(self.root.customGraphicsGroups.created), 1)
        self.assertEqual([line.updates for line in completed], [0, 0])
        self.assertIs(self.preview.candidate.lines, candidate)
        self.assertEqual(candidate.updates, 94)
        self.assertEqual(candidate.coordinates[2::3], (99, 99, 99, 99))

    def test_candidate_can_hide_and_reappear_without_deleting_group(self):
        self.preview.draw(self.frame, [1], candidate=2)
        group = self.preview.graphics
        candidate = self.preview.candidate.lines
        self.preview.draw(self.frame, [1], candidate=None)
        self.assertFalse(candidate.isVisible)
        self.preview.draw(self.frame, [1], candidate=-2)
        self.assertIs(self.preview.candidate.lines, candidate)
        self.assertTrue(candidate.isVisible)
        self.assertIs(self.preview.graphics, group)

    def test_translucent_plane_fill_moves_with_outline_and_is_removed(self):
        self.preview.draw(self.frame, [1, 3], selected=1)
        first, active = self.preview.outlines
        self.assertLess(first.fill.opacity, active.fill.opacity)
        self.assertLess(active.fill.opacity, 1)
        self.preview.draw(self.frame, [1, 4], selected=1)
        self.assertEqual(active.fill.coordinates, active.lines.coordinates)
        self.preview.draw(self.frame, [1])
        self.assertFalse(active.fill.isValid)
        self.assertFalse(active.lines.isValid)

    def test_fusion_preview_reset_recreates_invalidated_graphics(self):
        self.preview.draw(self.frame, [1, 3], candidate=5)
        old_group = self.preview.graphics
        old_group.isValid = False
        self.preview.draw(self.frame, [1, 3], candidate=6)
        self.assertIsNot(self.preview.graphics, old_group)
        self.assertTrue(self.preview.graphics.isValid)
        self.assertEqual(len(self.preview.graphics.lines), 3)

    def test_remove_plane_and_clear_delete_only_the_owned_graphics(self):
        self.preview.draw(self.frame, [1, 3])
        group = self.preview.graphics
        first, second = [outline.lines for outline in self.preview.outlines]
        self.preview.draw(self.frame, [1])
        self.assertTrue(first.isValid)
        self.assertFalse(second.isValid)
        self.assertTrue(group.isValid)
        self.preview.clear()
        self.assertFalse(group.isValid)
        self.assertIsNone(self.preview.graphics)
        self.assertEqual(self.preview.outlines, [])
        self.preview.clear()


if __name__ == '__main__':
    unittest.main()
