"""Exercise the wizard, including Fusion clearing hidden selection inputs."""
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import test_addin_lifecycle as lifecycle
from test_section_plan import plane


class Input:
    def __init__(self, owner, key, name='', value=None, kind='value'):
        self.owner, self._id, self._name, self.kind = owner, key, name, kind
        self.isValid, self.isEnabled = True, True
        self._visible = True
        self._value = value
        self.selections = []
        self.rows = []
        self.toolbar = []
        self.selectedRow = -1
        self._expression = '0 cm'
        self.children = Inputs(owner.registry)
        self.formattedText = ''
        owner.registry[key] = self

    @property
    def id(self):
        if not self.isValid:
            raise RuntimeError('An API Object refers to a deleted Object')
        return self._id

    @property
    def name(self):
        # CommandInput.name is read-only in the real Fusion Python API.
        return self._name

    @property
    def isVisible(self):
        return self._visible

    @isVisible.setter
    def isVisible(self, visible):
        self._visible = visible
        if not visible:
            self.clearSelection()
            if self.kind == 'group':
                for child in self.children.created:
                    child.clearSelection()

    @property
    def selectionCount(self):
        return len(self.selections)

    def selection(self, index):
        return SimpleNamespace(entity=self.selections[index])

    def addSelection(self, entity):
        if entity in self.selections:
            return False
        self.selections.append(entity)
        return True

    def clearSelection(self):
        self.selections.clear()

    def addSelectionFilter(self, name):
        valid = {'SketchPoints', 'SketchCurves', 'Vertices', 'Edges', 'Faces',
                 'ConstructionPoints', 'ConstructionPlanes', 'ConstructionLines'}
        if name not in valid:
            raise RuntimeError('invalid argument filter: ' + name)
        self.filter = name
        self.filters = getattr(self, 'filters', []) + [name]

    def clearSelectionFilter(self):
        self.filters = []

    def setSelectionLimits(self, *args):
        self.limits = args

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, value):
        self._value = value
        if self.kind == 'distance':
            self._expression = f'{value} cm'

    @property
    def expression(self):
        return self._expression

    @expression.setter
    def expression(self, text):
        self._expression = text
        try:
            self._value = float(text.split()[0]) / (10 if 'mm' in text else 1)
        except ValueError:
            pass

    @property
    def isValidExpression(self):
        return self._expression != 'invalid'

    def setManipulator(self, origin, normal):
        self.manipulator_was_enabled = self.isEnabled
        self.manipulator = origin, normal
        self.manipulator_updates = getattr(self, 'manipulator_updates', 0) + 1

    @property
    def rowCount(self):
        return len(self.rows)

    def addCommandInput(self, item, row, column):
        while len(self.rows) <= row:
            self.rows.append([])
        while len(self.rows[row]) <= column:
            self.rows[row].append(None)
        self.rows[row][column] = item

    def addToolbarCommandInput(self, item):
        self.toolbar.append(item)

    def removeInput(self, row, column):
        # Reproduce observed Fusion behavior: removal invalidates the wrapper.
        self.rows[row][column].deleteMe()
        self.rows[row][column] = None

    def deleteRow(self, row):
        for item in self.rows.pop(row):
            if item is not None:
                item.deleteMe()

    def deleteMe(self):
        self.isValid = False
        self.owner.registry.pop(self._id, None)


class Inputs:
    def __init__(self, registry=None):
        self.registry = registry if registry is not None else {}
        self.created = []

    def itemById(self, key):
        return self.registry.get(key)

    def new(self, key, name='', value=None, kind='value'):
        item = Input(self, key, name, value, kind)
        self.created.append(item)
        return item

    def addSelectionInput(self, key, name, prompt):
        return self.new(key, name, kind='selection')

    def addBoolValueInput(self, key, name, checkbox, resources, value):
        return self.new(key, name, value)

    def addTextBoxCommandInput(self, key, name, text, rows, readonly):
        return self.new(key, name, text)

    def addGroupCommandInput(self, key, name):
        return self.new(key, name, kind='group')

    def addDistanceValueCommandInput(self, key, name, value):
        return self.new(key, name, value, 'distance')

    def addStringValueInput(self, key, name, value):
        return self.new(key, name, value)

    def addTableCommandInput(self, key, name, columns, ratios):
        return self.new(key, name, kind='table')


class WizardTests(unittest.TestCase):
    def setUp(self):
        lifecycle.LifecycleTests.setUp(self)
        self.module = sys.modules['test_addin.huegelschaeffer.command']
        self.command = Mock(commandInputs=Inputs())
        core = sys.modules['adsk.core']
        core.ValueInput = SimpleNamespace(createByReal=lambda v: v, createByString=lambda v: v)
        core.Point3D = SimpleNamespace(create=lambda *v: v)
        core.Vector3D = SimpleNamespace(create=lambda *v: v)
        core.BooleanOptions = SimpleNamespace(TrueBooleanOption=True)
        core.Application.get.return_value.activeProduct.unitsManager = SimpleNamespace(
            defaultLengthUnits='mm', convert=lambda v, source, target: v * 10 if target == 'mm' else v,
            formatValue=lambda v, *args: f'{v * 10:.2f} mm')
        sys.modules['adsk.fusion'].Design = SimpleNamespace(cast=lambda v: v)
        self.patches = [
            patch.object(self.module, 'sample_rails', return_value=[(0, 0, 0)]),
            patch.object(self.module, 'preview_frame', return_value=(
                (0, 0, 0), (0, 0, 1), (1, 0, 0), (0, 1, 0), 2, 2)),
            patch.object(self.module, 'PlanePreview'),
        ]
        for patcher in self.patches:
            patcher.start()
        self.session = self.module.Session(self.command, self.ui)

    def tearDown(self):
        for patcher in reversed(self.patches):
            patcher.stop()
        lifecycle.LifecycleTests.tearDown(self)

    def change(self, key):
        self.session.changed(self.session.get(key))

    def select_rails(self):
        self.rails = [SimpleNamespace(isValid=True, entityToken=str(i)) for i in range(3)]
        for key, rail in zip(self.module.RAIL_IDS, self.rails):
            self.session.get(key).addSelection(rail)
            self.change(key)

    def start_planes(self):
        self.select_rails()
        self.reference = plane()
        self.session.get('reference_plane').addSelection(self.reference)
        self.change('reference_plane')

    def add_plane(self, expression):
        if not (len(self.session.plan.planes) == 1 and self.session.plan.planes[0].offset == 0):
            self.change('plane_add')
        self.session.get('plane_distance').expression = expression
        self.change('plane_distance')

    def test_geometry_filters_are_explicit_and_supported(self):
        self.start_planes()
        picker = self.session.get('reference_plane')
        self.assertEqual(set(picker.filters), set(self.module.PLACEMENT_FILTERS))
        self.assertEqual(picker.limits, (0, 0))
        self.assertTrue(picker.hasFocus)
        with self.assertRaises(RuntimeError):
            picker.addSelectionFilter('All')
        self.change('plane_remove')
        self.assertEqual(picker.filters, ['ConstructionPlanes'])
        self.assertEqual(picker.limits, (0, 1))
        self.assertFalse(self.session.get('plane_distance').isVisible)

    def test_combined_selectors_and_focus(self):
        for removed in ('planes_page', 'back', 'plane_hint', 'existing_plane', 'existing_add', 'plane_apply', 'plane_point'):
            self.assertIsNone(self.session.get(removed))
        self.assertTrue(self.session.get('reference_plane').isVisible)
        self.assertFalse(self.session.get('plane_list').isVisible)
        self.start_planes()
        for key in self.module.RAIL_IDS:
            self.assertTrue(self.session.get(key).isVisible)
            self.assertEqual(self.session.get(key).selectionCount, 1)
        self.assertTrue(self.session.get('middle_rail').hasFocus)
        self.assertTrue(self.session.get('lower_rail').hasFocus)
        self.assertTrue(self.session.get('reference_plane').hasFocus)
        self.assertTrue(self.session.get('plane_list').isVisible)
        self.assertTrue(self.session.get('plane_list').isFullWidth)
        self.command.setDialogInitialSize.assert_not_called()
        self.assertTrue(self.session.get('plane_distance').isEnabled)
        self.assertEqual(len(self.session.plan.planes), 1)
        self.assertEqual(self.session.selected, 0)
        self.assertEqual(self.session.plan.planes[0].offset, 0)
        self.assertTrue(self.session.placement_active)

    def test_table_inputs_remain_accessible_when_root_lookup_cannot_find_them(self):
        inputs = self.command.commandInputs
        lookup = inputs.itemById

        def root_lookup(key):
            table = lookup('plane_list')
            if key in ('plane_add', 'plane_remove', 'plane_distance'):
                return None  # Toolbar controls may also belong to the table.
            if any(item is not None and item.id == key
                   for row in table.rows for item in row):
                return None
            return lookup(key)

        with patch.object(inputs, 'itemById', side_effect=root_lookup):
            self.start_planes()
            distance = self.session.get('plane_distance')
            self.assertIsNone(inputs.itemById(distance.id))
            for count in (2, 3, 4):
                self.change('plane_add')
                self.assertEqual(len(self.session.plan.planes), count)
                self.assertTrue(distance.isValid)
                self.assertIs(self.session.get('plane_distance'), distance)
            self.session.get('plane_list').selectedRow = self.session.display_rows.index(0)
            self.change('plane_list')
            distance.expression = '-23 mm'
            self.change('plane_distance')
            self.assertEqual(self.session.plan.planes[0].offset, -2.3)
            self.change('plane_remove')
            self.assertEqual(len(self.session.plan.planes), 3)
            self.assertTrue(distance.isValid)

    def test_planes_share_startup_editor_without_deleting_it(self):
        distance = self.session.get('plane_distance')
        self.start_planes()
        table = self.session.get('plane_list')
        with patch.object(table, 'deleteRow', side_effect=AssertionError('Do not rebuild rows')):
            self.change('plane_add')
            self.assertIs(self.session.get('plane_distance'), distance)
            self.assertEqual(self.session.row_inputs[3].value, '0.00 mm')
            picker = self.session.get('reference_plane')
            picker.selections = [self.reference, object()]
            picker.selection = lambda index: SimpleNamespace(
                point=SimpleNamespace(asArray=lambda: (0, 0, 3.7)))
            self.change('reference_plane')
            self.assertEqual(self.session.plan.planes[1].offset, 3.7)
            table.selectedRow = self.session.display_rows.index(0)
            self.change('plane_list')
            self.assertIs(table.rows[0][1], distance)
            self.assertEqual(table.rows[1][1].value, '37.00 mm')
            distance.value = -1.2
            self.session.changed(distance)
            self.assertEqual(self.session.plan.planes[0].offset, -1.2)
            self.assertTrue(distance.isValid)

    def test_native_editor_never_leaves_its_startup_cell(self):
        distance = self.session.get('plane_distance')
        table = self.session.get('plane_list')
        self.assertIs(table.rows[0][1], distance)
        with patch.object(table, 'removeInput', side_effect=AssertionError('Removal invalidates inputs')):
            self.start_planes()
            for _ in range(3):
                self.change('plane_add')
                self.assertIs(table.rows[0][1], distance)
            for index in (0, 2, 1):
                table.selectedRow = self.session.display_rows.index(index)
                self.change('plane_list')
                self.assertEqual(self.session.selected, index)
                self.assertIs(table.rows[0][1], distance)
            for _ in range(4):
                self.change('plane_remove')
                self.assertIs(table.rows[0][1], distance)
                self.assertTrue(distance.isValid)
            self.change('plane_add')
            self.assertIs(table.rows[0][1], distance)

    def test_no_native_distance_inputs_are_created_after_startup(self):
        distance = self.session.get('plane_distance')
        with patch.object(self.command.commandInputs, 'addDistanceValueCommandInput',
                          side_effect=AssertionError('Native arrows must be created at startup')):
            self.start_planes()
            for _ in range(3):
                self.change('plane_add')
                self.assertIs(self.session.get('plane_distance'), distance)
                self.assertTrue(distance.isValid)
            for _ in range(4):
                self.change('plane_remove')
                self.assertTrue(distance.isValid)
            self.assertEqual(len(self.session.plan.planes), 0)
            self.change('plane_add')
            self.assertIs(self.session.get('plane_list').rows[0][1], distance)
            self.assertTrue(distance.isEnabled)
            self.assertTrue(distance.isValid)

    def test_clicking_row_cell_loads_selected_plane_in_fixed_editor(self):
        self.start_planes()
        self.add_plane('13 mm')
        self.add_plane('25 mm')
        table = self.session.get('plane_list')
        table.selectedRow = self.session.display_rows.index(0)
        self.session.changed(table.rows[table.selectedRow][0])
        self.assertEqual(self.session.selected, 0)
        self.assertEqual(self.session.get('plane_distance').value, 1.3)
        self.assertEqual(self.session.row_inputs[0].value, 'Plane 1')
        self.assertTrue(self.session.get('plane_distance').isFullWidth)

    def test_validation_defers_row_activation_and_preserves_create_validity(self):
        self.start_planes()
        self.add_plane('13 mm')
        self.add_plane('25 mm')
        distance = self.session.get('plane_distance')
        self.session.get('plane_list').selectedRow = self.session.display_rows.index(0)
        args = SimpleNamespace()
        with patch.object(self.session, 'changed', wraps=self.session.changed) as changed:
            self.module.ValidateHandler(self.session).notify(args)
            changed.assert_not_called()
        self.assertEqual(self.session.selected, 1)
        self.assertEqual(distance.value, 2.5)
        self.assertTrue(args.areInputsValid)
        self.assertTrue(self.session.row_selection_pending)
        self.session.row_handler.notify(None)
        self.assertEqual(self.session.selected, 0)
        self.assertEqual(distance.value, 1.3)
        self.assertFalse(self.session.row_selection_pending)
        self.module.ValidateHandler(self.session).notify(args)
        self.assertTrue(args.areInputsValid)

    def test_queued_row_activation_is_ignored_after_close(self):
        self.start_planes()
        self.add_plane('13 mm')
        self.add_plane('25 mm')
        self.session.get('plane_list').selectedRow = self.session.display_rows.index(0)
        self.session.request_table_selection()
        self.session.close()
        self.session.row_handler.notify(None)
        self.assertEqual(self.session.selected, 1)

    def test_second_plane_uses_document_units_and_initializes_enabled_arrow(self):
        self.start_planes()
        self.change('plane_add')
        distance = self.session.get('plane_distance')
        self.assertEqual(distance.expression, '10.0 mm')
        self.assertTrue(distance.isEnabled)
        self.assertTrue(distance.isVisible)
        self.assertTrue(distance.manipulator_was_enabled)
        self.assertEqual(distance.manipulator, ((0, 0, 0), (0, 0, 1)))
        self.assertIs(self.session.manipulator_input, distance)
        self.assertEqual(float(self.session.distance_expression(1.234567).split()[0]), 1.234567 * 10)

    def test_default_row_is_added_once_with_reference_selected_first(self):
        reference = self.session.get('reference_plane')
        reference.addSelection(plane())
        self.change('reference_plane')
        self.assertEqual(len(self.session.plan.planes), 0)
        self.select_rails()
        self.assertEqual(len(self.session.plan.planes), 1)
        self.assertTrue(self.session.placement_active)
        self.assertTrue(reference.hasFocus)
        self.change('plane_remove')
        self.assertEqual(len(self.session.plan.planes), 0)
        self.change('lower_rail')
        self.assertEqual(len(self.session.plan.planes), 0)
        self.assertFalse(self.session.placement_active)

    def test_add_edit_remove_execute(self):
        self.start_planes()
        self.add_plane('13 mm')
        self.add_plane('-42 mm')
        self.assertEqual([p.offset for p in self.session.plan.planes], [1.3, -4.2])
        self.assertEqual(len(self.session.get('plane_list').rows[0]), 2)
        self.session.get('plane_list').selectedRow = self.session.display_rows.index(0)
        self.change('plane_list')
        self.session.get('plane_distance').expression = '25 mm'
        self.change('plane_distance')
        self.assertEqual(self.session.plan.planes[0].offset, 2.5)
        self.assertIs(self.session.row_inputs[1], self.session.get('plane_distance'))
        self.assertEqual(self.session.row_inputs[1].value, 2.5)
        self.assertTrue(self.session.row_inputs[1].isValid)
        self.change('plane_remove')
        self.assertEqual(len(self.session.plan.planes), 1)
        self.assertTrue(self.session.valid())
        plan_module = sys.modules['test_addin.huegelschaeffer.plan']
        with patch.object(plan_module, 'create_sections') as create:
            self.session.execute()
            create.assert_called_once()

    def test_geometry_clicks_replace_one_row_using_last_pick(self):
        self.start_planes()
        picker = self.session.get('reference_plane')
        for height in (2, -3, 4):
            picker.selections = [self.reference, object(), object()]
            picker.selection = lambda index, z=height: SimpleNamespace(point=SimpleNamespace(asArray=lambda: (10, 20, z)))
            self.change('reference_plane')
            self.assertEqual(len(self.session.plan.planes), 1)
            self.assertEqual(self.session.plan.planes[0].offset, height)
            self.assertEqual(picker.selectionCount, 1)
            self.assertIs(picker.selections[0], self.reference)
            self.assertIs(self.session.plan.reference, self.reference)
        distance = self.session.get('plane_distance')
        distance.value = -5
        self.change('plane_distance')
        self.assertEqual(self.session.plan.planes[0].offset, -5)
        self.assertEqual(len(self.session.plan.planes), 1)
        self.change('plane_add')
        self.assertEqual(len(self.session.plan.planes), 2)
        self.assertIs(self.session.get('plane_distance'), distance)
        self.assertTrue(distance.isValid)
        self.assertIs(self.session.get('plane_list').rows[0][1], distance)

    def test_duplicate_and_invalid_distance_block_execution(self):
        self.start_planes()
        self.add_plane('13 mm')
        self.add_plane('25 mm')
        self.session.get('plane_distance').expression = '13 mm'
        self.change('plane_distance')
        self.assertEqual(self.session.plan.planes[1].offset, 2.5)
        self.assertIn('already', self.session.get('status').formattedText)
        self.assertFalse(self.session.valid())
        self.session.get('plane_distance').expression = 'invalid'
        self.assertFalse(self.session.valid())

    def test_geometry_pick_preserves_distance_beyond_display_precision(self):
        self.start_planes()
        picker = self.session.get('reference_plane')
        height = 1.23456789012345
        picker.selections = [self.reference, object()]
        picker.selection = lambda index: SimpleNamespace(
            point=SimpleNamespace(asArray=lambda: (0, 0, height)))
        self.change('reference_plane')
        self.assertAlmostEqual(self.session.plan.planes[0].offset, height, places=14)
        self.assertNotEqual(self.session.plan.planes[0].offset, round(height * 10, 3) / 10)

    def test_preview_restores_arrow_for_first_and_second_plane(self):
        self.start_planes()
        handler = self.module.PreviewHandler(self.session)
        for index in range(2):
            if index:
                self.change('plane_add')
            distance = self.session.get('plane_distance')
            before = distance.manipulator_updates
            # Simulate Fusion losing the native widget on preview reset.
            distance.manipulator = None
            handler.notify(SimpleNamespace())
            self.assertEqual(distance.manipulator_updates, before + 1)
            self.assertTrue(distance.isEnabled)
            self.assertTrue(distance.isVisible)
            self.assertTrue(distance.manipulator_was_enabled)
            self.assertIsNotNone(distance.manipulator)

    def test_drag_keeps_manipulator_stable(self):
        self.start_planes()
        distance = self.session.get('plane_distance')
        initial = distance.manipulator_updates
        with patch.object(self.session, 'update_visibility') as update:
            for value in (1.1, 2.2, -4.4):
                distance.value = value
                self.change('plane_distance')
            update.assert_not_called()
        self.assertEqual(distance.manipulator_updates, initial)
        self.assertEqual(self.session.plan.planes[0].offset, -4.4)
        self.session.close()
        self.session.preview.clear.assert_called()


if __name__ == '__main__':
    unittest.main()
