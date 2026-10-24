"""Planning and atomic creation tests, independent of Fusion."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from huegelschaeffer.plan import SectionPlan, parallel_offset, create_sections


def plane(z=0, normal=(0, 0, 1), name='Plane'):
    return SimpleNamespace(isValid=True, name=name,
        geometry=SimpleNamespace(origin=SimpleNamespace(asArray=lambda: (0, 0, z)),
                                 normal=SimpleNamespace(asArray=lambda: normal)))


def ready_plan():
    plan = SectionPlan()
    plan.rails = [SimpleNamespace(isValid=True, entityToken=str(i)) for i in range(3)]
    plan.set_reference(plane())
    return plan


class PlanTests(unittest.TestCase):
    def test_irregular_signed_offsets_and_edit(self):
        plan = ready_plan()
        for offset in (0, 1.3, -4.1, 8.9):
            plan.add(offset, f'{offset} cm')
        plan.add(2.7, '27 mm', replace=1)
        self.assertEqual([p.offset for p in plan.planes], [0, 2.7, -4.1, 8.9])
        self.assertEqual(plan.planes[1].expression, '27 mm')
        with self.assertRaisesRegex(ValueError, 'already'):
            plan.add(2.7)
        with self.assertRaisesRegex(ValueError, 'already'):
            plan.add(0, replace=1)
        self.assertEqual(plan.planes[1].offset, 2.7)

    def test_existing_parallel_and_opposite_normals(self):
        plan = ready_plan()
        existing = plane(-3, normal=(0, 0, -1))
        plan.add_existing(existing)
        self.assertEqual(plan.planes[0].offset, -3)
        with self.assertRaisesRegex(ValueError, 'read-only'):
            plan.add(-4, replace=0)
        with self.assertRaisesRegex(ValueError, 'parallel'):
            plan.add_existing(plane(normal=(1, 0, 0)))
        plan.planes.pop()
        self.assertTrue(existing.isValid)

    def test_reference_change_is_atomic(self):
        plan = ready_plan()
        plan.add_existing(plane(5))
        original = plan.reference
        with self.assertRaisesRegex(ValueError, 'parallel'):
            plan.set_reference(plane(normal=(1, 0, 0)))
        self.assertIs(plan.reference, original)
        self.assertEqual(plan.planes[0].offset, 5)
        plan.set_reference(plane(2))
        self.assertEqual(plan.planes[0].offset, 3)

    def test_deleted_plane_and_repeated_rails_rejected(self):
        plan = ready_plan()
        existing = plane(2)
        plan.add_existing(existing)
        existing.isValid = False
        with self.assertRaisesRegex(ValueError, 'no longer'):
            plan.validate()
        existing.isValid = True
        plan.rails[2] = plan.rails[0]
        with self.assertRaisesRegex(ValueError, 'different'):
            plan.validate()

    def test_creation_preserves_existing_planes_and_rail_order(self):
        plan = ready_plan()
        existing = plane(3)
        plan.add_existing(existing)
        plan.add(7.3, '73 mm')
        root = object()
        new_plane = Mock(isValid=True)
        make_plane = Mock(return_value=(new_plane, True))
        sketch = Mock(isValid=True)
        make_section = Mock(return_value={'sketch': sketch})
        result = create_sections(plan, root, make_plane, make_section, lambda expression: expression)
        make_plane.assert_called_once_with(root, plan.reference, 7.3, '73 mm')
        self.assertIs(make_section.call_args_list[0].args[1], existing)
        self.assertEqual(make_section.call_args_list[0].args[3:],
                         (plan.rails[0], plan.rails[2], plan.rails[1]))
        self.assertEqual(len(result), 2)
        sketch.deleteMe.assert_not_called()
        new_plane.deleteMe.assert_not_called()

    def test_failure_cleans_owned_objects_but_not_reference_or_existing(self):
        plan = ready_plan()
        existing = plane(1)
        existing.deleteMe = Mock()
        plan.reference.deleteMe = Mock()
        plan.add_existing(existing)
        plan.add(4, '40 mm')
        owned = Mock(isValid=True)
        sketch = Mock(isValid=True)
        make_plane = Mock(return_value=(owned, True))
        make_section = Mock(side_effect=[{'sketch': sketch}, ValueError('no rail intersection')])
        with self.assertRaisesRegex(ValueError, 'Section 2.*no rail intersection'):
            create_sections(plan, object(), make_plane, make_section, lambda text: text)
        sketch.deleteMe.assert_called_once()
        owned.deleteMe.assert_called_once()
        existing.deleteMe.assert_not_called()
        plan.reference.deleteMe.assert_not_called()

    def test_zero_offset_reference_never_owned(self):
        plan = ready_plan()
        plan.add(0, '0 mm')
        plan.reference.deleteMe = Mock()
        with self.assertRaisesRegex(ValueError, 'Section 1'):
            create_sections(plan, object(), Mock(return_value=(plan.reference, False)),
                            Mock(side_effect=ValueError('bad rails')), lambda text: text)
        plan.reference.deleteMe.assert_not_called()


if __name__ == '__main__':
    unittest.main()
