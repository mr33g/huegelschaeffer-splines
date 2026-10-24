"""Persistent selectors and native plane table."""
import html
import traceback
import adsk.core
import adsk.fusion
from .geometry import _make_offset_plane, _create_editable_section
from .plan import SectionPlan, plane_frame
from .preview import PlanePreview, preview_frame, sample_rails
COMMAND_ID = 'HuegelschaefferSplinesCommand'
COMMAND_NAME = 'Hügelschäffer Splines'
RAIL_IDS = ('upper_rail', 'middle_rail', 'lower_rail')
PLACEMENT_FILTERS = ('SketchPoints', 'SketchCurves', 'Vertices', 'Edges', 'Faces',
                     'ConstructionPoints', 'ConstructionPlanes', 'ConstructionLines')
_command_handlers = {}
_sessions = {}

class Session:
    def __init__(self, command, ui):
        self.command, self.ui, self.inputs = command, ui, command.commandInputs
        self.controls = {}
        self.plan = SectionPlan()
        self.selected, self.row_serial = -1, 0
        self.updating = False
        self.placement_active = False
        self.initial_plane_added = False
        self.row_inputs, self.points = [], []
        self.preview = self.frame = None
        self.manipulator_input = None
        self.display_rows = []
        self.closed = False
        self.row_selection_pending = False
        self.row_event_id = '{}_row_{}'.format(COMMAND_ID, id(self))
        self.row_handler = RowSelectionHandler(self)
        self.row_event = adsk.core.Application.get().registerCustomEvent(self.row_event_id)
        self.row_event.add(self.row_handler)
        # Let Fusion size the dialog to its visible controls as the table grows.
        command.isExecutedWhenPreEmpted = False
        command.okButtonText = 'Create sections'
        command.isOKButtonVisible = True
        for key, label in zip(RAIL_IDS, ('Top line', 'Max width line', 'Bottom line')):
            self.selection(key, label, 'SketchCurves')
        self.selection('reference_plane', 'Reference plane', 'ConstructionPlanes')
        table = self.inputs.addTableCommandInput('plane_list', 'Section planes', 2, '1:3')
        self.controls['plane_list'] = table
        table.minimumVisibleRows, table.maximumVisibleRows = 1, 8
        table.hasGrid = False
        table.isFullWidth = True
        for key, label in (('plane_add', '+'), ('plane_remove', '-')):
            button = self.inputs.addBoolValueInput(key, label, False, '', False)
            button.tooltip = 'Add plane' if key == 'plane_add' else 'Remove selected plane'
            self.controls[key] = button
            table.addToolbarCommandInput(button)
        distance = self.inputs.addDistanceValueCommandInput('plane_distance', 'Distance', adsk.core.ValueInput.createByReal(0))
        self.idle_distance = distance
        self.controls['plane_distance'] = distance
        distance.hasMinimumValue = distance.hasMaximumValue = False
        distance.isFullWidth = True
        distance.tooltip = 'Distance of the selected section plane'
        label = self.inputs.addStringValueInput('active_plane_label', '', '')
        label.isReadOnly = True
        table.addCommandInput(label, 0, 0)
        table.addCommandInput(distance, 0, 1)
        self.row_inputs.extend((label, distance))
        self.controls['status'] = self.inputs.addTextBoxCommandInput('status', '', '', 2, True)
        design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
        if design:
            try:
                design.rootComponent.isOriginFolderLightBulbOn = True
                design.activeComponent.isOriginFolderLightBulbOn = True
            except (AttributeError, RuntimeError):
                pass
        self.tell()
        self.update_visibility()

    def get(self, key):
        # Fusion can stop finding inputs in the root collection after they
        # move into a table. Keep references to the persistent controls.
        if key in self.controls:
            return self.controls[key]
        return self.inputs.itemById(key)

    def selection(self, key, label, filter_name, maximum=1):
        item = self.inputs.addSelectionInput(key, label, 'Select ' + label.lower())
        filters = (filter_name,) if isinstance(filter_name, str) else filter_name
        for selection_filter in filters:
            item.addSelectionFilter(selection_filter)
        item.setSelectionLimits(0, maximum)
        item.isUseCurrentSelections = False
        self.controls[key] = item
        return item

    def tell(self, message=''):
        self.get('status').formattedText = html.escape(message)
        self.get('status').isVisible = bool(message)

    def rails_ready(self):
        return (all(r is not None and r.isValid for r in self.plan.rails)
                and len({r.entityToken for r in self.plan.rails}) == 3)

    def update_visibility(self):
        ready = self.rails_ready() and self.plan.reference is not None
        active = ready and 0 <= self.selected < len(self.plan.planes)
        for key in ('plane_list', 'plane_add', 'plane_remove'):
            self.get(key).isVisible = ready
        self.get('plane_distance').isEnabled = active
        self.get('plane_distance').isVisible = active
        if active != self.placement_active:
            picker = self.get('reference_plane')
            picker.clearSelectionFilter()
            for selection_filter in PLACEMENT_FILTERS if active else ('ConstructionPlanes',):
                picker.addSelectionFilter(selection_filter)
            picker.setSelectionLimits(0, 0 if active else 1)
            picker.commandPrompt = ('Click geometry to position the selected section plane'
                                    if active else 'Select the reference plane')
            self.placement_active = active
        self.get('plane_remove').isEnabled = active

    def format_distance(self, value):
        units = adsk.core.Application.get().activeProduct.unitsManager
        return units.formatValue(value, units.defaultLengthUnits, 2,
                                 adsk.core.BooleanOptions.TrueBooleanOption, 2, True)

    def rebuild_list(self):
        """Keep the startup-created editor fixed; show the active plane first."""
        table = self.get('plane_list')
        self.display_rows = ([self.selected] + [i for i in range(len(self.plan.planes))
                                             if i != self.selected]
                             if self.selected >= 0 else [])
        desired = max(1, len(self.display_rows))
        while len(self.row_inputs) // 2 > desired:
            table.deleteRow(len(self.row_inputs) // 2 - 1)
            del self.row_inputs[-2:]
        while len(self.row_inputs) // 2 < desired:
            row = len(self.row_inputs) // 2
            serial = self.row_serial
            self.row_serial += 1
            label = self.inputs.addStringValueInput('row_{}_name'.format(serial), '', '')
            value = self.inputs.addStringValueInput('row_{}_distance'.format(serial), '', '')
            label.isReadOnly = value.isReadOnly = True
            table.addCommandInput(label, row, 0)
            table.addCommandInput(value, row, 1)
            self.row_inputs.extend((label, value))
        for row, index in enumerate(self.display_rows):
            plane = self.plan.planes[index]
            label, value = self.row_inputs[row * 2:row * 2 + 2]
            label.value = 'Plane {}'.format(index + 1)
            if row:
                value.value = self.format_distance(plane.offset)
            else:
                value.expression = plane.expression
        self.frame = None
        table.selectedRow = 0 if self.display_rows else -1

    def refresh_preview(self, restore_manipulator=False):
        if self.preview is None:
            return
        if not self.rails_ready() or self.plan.reference is None:
            self.preview.clear()
            return
        frame = preview_frame(self.plan.reference, self.points)
        distance = self.get('plane_distance')
        if self.selected >= 0 and (restore_manipulator or frame != self.frame
                                   or distance is not self.manipulator_input):
            # Set the manipulator on an already visible, enabled input. Restore
            # it after Fusion's preview transaction even if the frame is unchanged.
            distance.isVisible = True
            distance.isEnabled = True
            distance.setManipulator(adsk.core.Point3D.create(*frame[0]),
                                    adsk.core.Vector3D.create(*frame[1]))
            self.manipulator_input = distance
        self.frame = frame
        self.preview.draw(frame, [p.offset for p in self.plan.planes], self.selected, None)

    def update_distance(self):
        distance = self.get('plane_distance')
        if not distance.isValidExpression:
            raise ValueError('Enter a valid distance.')
        if self.selected < 0:
            return
        self.plan.add(distance.value, distance.expression, replace=self.selected)
        # The active row contains the native editor and updates directly.

    def distance_expression(self, value):
        units = adsk.core.Application.get().activeProduct.unitsManager
        unit = units.defaultLengthUnits
        # Explicit document units prevent Fusion retaining our internal cm unit.
        converted = units.convert(value, 'cm', unit)
        # This expression determines geometry, not just its display. Preserve
        # float precision so geometry picks remain coincident with the plane.
        return '{} {}'.format(repr(converted), unit)

    def add_plane(self):
        offset = 0.0
        while any(abs(offset - p.offset) < 1e-7 for p in self.plan.planes):
            offset += 1.0
        self.selected = self.plan.add(offset, self.distance_expression(offset))
        self.rebuild_list()

    def changed(self, changed):
        if self.updating:
            return
        self.updating = True
        try:
            self.tell()
            key = changed.id
            if key.startswith('plane_distance'):
                self.update_distance()
                self.refresh_preview()
                return
            if key in RAIL_IDS:
                self.plan.rails = [self.get(k).selection(0).entity if self.get(k).selectionCount else None for k in RAIL_IDS]
                if changed.selectionCount:
                    for next_key in list(RAIL_IDS[RAIL_IDS.index(key) + 1:]) + ['reference_plane']:
                        if not self.get(next_key).selectionCount:
                            self.get(next_key).hasFocus = True
                            break
                if self.rails_ready():
                    self.points = sample_rails(self.plan.rails)
                    if self.preview is None:
                        design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
                        self.preview = PlanePreview(design.rootComponent)
            elif key == 'reference_plane':
                selection = self.get(key)
                if self.placement_active and selection.selectionCount > 1:
                    # Keep the reference selection and consume only the latest pick.
                    point = selection.selection(selection.selectionCount - 1).point
                    origin, normal = plane_frame(self.plan.reference)
                    offset = sum((b - a) * n for a, b, n in zip(origin, point.asArray(), normal))
                    reference = self.plan.reference
                    selection.clearSelection()
                    selection.addSelection(reference)
                    self.get('plane_distance').expression = self.distance_expression(offset)
                    self.update_distance()
                elif selection.selectionCount:
                    self.plan.set_reference(selection.selection(0).entity)
                else:
                    self.plan.reference = None
                self.frame = None
            elif key == 'plane_add':
                self.add_plane()
            elif key == 'plane_remove':
                if 0 <= self.selected < len(self.plan.planes):
                    self.plan.planes.pop(self.selected)
                    self.selected = min(self.selected, len(self.plan.planes) - 1)
                    self.rebuild_list()
            elif key == 'plane_list' or key.startswith('row_'):
                row = self.get('plane_list').selectedRow
                if 0 <= row < len(self.display_rows):
                    self.selected = self.display_rows[row]
                    self.rebuild_list()
            initialize = (not self.initial_plane_added and self.rails_ready()
                          and self.plan.reference is not None)
            if initialize:
                self.add_plane()
                self.initial_plane_added = True
            self.update_visibility()
            if (initialize or key in ('plane_add', 'plane_list')) and self.placement_active:
                self.get('reference_plane').hasFocus = True
            self.refresh_preview()
        except ValueError as error:
            self.tell(str(error))
        finally:
            self.updating = False

    def request_table_selection(self):
        """Queue row activation without modifying inputs during validation."""
        if self.updating or self.closed or self.row_selection_pending:
            return
        row = self.get('plane_list').selectedRow
        if 0 <= row < len(self.display_rows) and self.display_rows[row] != self.selected:
            self.row_selection_pending = True
            if not adsk.core.Application.get().fireCustomEvent(self.row_event_id):
                self.row_selection_pending = False

    def sync_table_selection(self):
        # Fusion can validate a read-only table row selection without emitting
        # inputChanged for either cell. Handle that selection path as well.
        if self.updating:
            return
        table = self.get('plane_list')
        row = table.selectedRow
        if 0 <= row < len(self.display_rows) and self.display_rows[row] != self.selected:
            self.changed(table)

    def valid(self):
        if not self.get('plane_distance').isValidExpression:
            return False
        if (0 <= self.selected < len(self.plan.planes)
                and abs(self.get('plane_distance').value - self.plan.planes[self.selected].offset) > 1e-7):
            return False
        try:
            self.plan.validate()
            return True
        except ValueError:
            return False

    def execute(self):
        from .plan import create_sections
        if not self.valid():
            raise ValueError('Select rails, a reference plane, and section planes first.')
        if self.preview is not None:
            self.preview.clear()
        design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
        create_sections(self.plan, design.rootComponent, _make_offset_plane, _create_editable_section,
                        lambda expression: adsk.core.ValueInput.createByString(expression) if expression else None)

    def close(self):
        if not self.closed:
            self.closed = True
            adsk.core.Application.get().unregisterCustomEvent(self.row_event_id)
        if self.preview is not None:
            self.preview.clear()

class RowSelectionHandler(adsk.core.CustomEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        session = self.session
        session.row_selection_pending = False
        if session.closed:
            return
        try:
            session.sync_table_selection()
        except Exception:
            adsk.core.Application.get().log(traceback.format_exc())
            session.tell('Could not activate the selected plane.')


class InputChangedHandler(adsk.core.InputChangedEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session
    def notify(self, args):
        try:
            self.session.changed(args.input)
        except Exception:
            adsk.core.Application.get().log(traceback.format_exc())
            self.session.tell('The operation failed. Check the selected geometry and try again.')

class PreviewHandler(adsk.core.CommandEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session
    def notify(self, args):
        args.isValidResult = False
        try:
            self.session.refresh_preview(restore_manipulator=True)
        except Exception:
            adsk.core.Application.get().log(traceback.format_exc())

class ValidateHandler(adsk.core.ValidateInputsEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session
    def notify(self, args):
        self.session.request_table_selection()
        args.areInputsValid = self.session.valid()

class ExecuteHandler(adsk.core.CommandEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session
    def notify(self, args):
        try:
            self.session.execute()
        except Exception as error:
            args.executeFailed = True
            args.executeFailedMessage = str(error)
            adsk.core.Application.get().log(traceback.format_exc())

class DestroyHandler(adsk.core.CommandEventHandler):
    def __init__(self, command_key):
        super().__init__()
        self.command_key = command_key
    def notify(self, args):
        session = _sessions.pop(self.command_key, None)
        try:
            if session is not None:
                session.close()
        finally:
            _command_handlers.pop(self.command_key, None)

def stop_sessions():
    for session in list(_sessions.values()):
        session.close()
    _sessions.clear()
    _command_handlers.clear()

class CommandCreatedHandler(adsk.core.CommandCreatedEventHandler):
    def __init__(self, ui):
        super().__init__()
        self.ui = ui
    def notify(self, args):
        try:
            command = args.command
            session = Session(command, self.ui)
            key = id(command)
            _sessions[key] = session
            handlers = [InputChangedHandler(session), ValidateHandler(session), ExecuteHandler(session), PreviewHandler(session), DestroyHandler(key)]
            _command_handlers[key] = handlers
            for event, handler in zip((command.inputChanged, command.validateInputs, command.execute, command.executePreview, command.destroy), handlers):
                event.add(handler)
        except Exception:
            self.ui.messageBox('Failed to open the command:\n' + traceback.format_exc(), COMMAND_NAME)
