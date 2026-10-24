import adsk.core, adsk.fusion, sys
from pathlib import Path
from types import SimpleNamespace
import threading

def run(_context: str):
    adsk.autoTerminate(False)
    app = adsk.core.Application.get()
    entry = next(module for key,module in sys.modules.items() if key.endswith('HuegelschaefferSplines_py') and hasattr(module, 'stop'))
    command_module = sys.modules[entry.__name__ + '.huegelschaeffer.command']
    previous = getattr(command_module, '_smoke', None)
    if previous is not None:
        if getattr(previous, 'definition', None):
            previous.definition.deleteMe()
        previous.doc.close(False)
    entry.stop(None)
    source = Path(command_module.__file__)
    exec(compile(source.read_text('utf-8'), str(source), 'exec'), command_module.__dict__)
    entry.CommandCreatedHandler = command_module.CommandCreatedHandler
    entry.stop_sessions = command_module.stop_sessions
    exec(compile(Path(entry.__file__).read_text('utf-8'), entry.__file__, 'exec'), entry.__dict__)
    entry.run(None)
    original = app.activeDocument
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    doc.name = 'Huegelschaeffer UI smoke test'
    design = adsk.fusion.Design.cast(app.activeProduct)
    root = design.rootComponent
    side = root.sketches.add(root.yZConstructionPlane)
    middle_sketch = root.sketches.add(root.xYConstructionPlane)
    def spline(sketch, points):
        local = [sketch.modelToSketchSpace(adsk.core.Point3D.create(*p)) for p in points]
        return sketch.sketchCurves.sketchControlPointSplines.add(local, adsk.fusion.SplineDegrees.SplineDegreeThree)
    upper = spline(side, [(0,y,2) for y in (1,6,13,20)])
    lower = spline(side, [(0,y,-2) for y in (1,6,13,20)])
    middle = spline(middle_sketch, [(1,y,0) for y in (1,6,13,20)])
    state = SimpleNamespace(doc=doc, original=original, rails=(upper,middle,lower), root=root,
                            result={}, handlers=[])
    command_module._smoke = state

    class Activate(adsk.core.CommandEventHandler):
        def notify(self, args):
            if 'started' in state.result:
                return
            session = state.session
            command = session.command
            state.result['started'] = True
            for key, rail in zip(command_module.RAIL_IDS, state.rails):
                session.get(key).addSelection(rail)
                session.changed(session.get(key))
            state.result['rails_visible'] = all(session.get(k).isVisible for k in command_module.RAIL_IDS)
            state.result['has_next_button'] = session.get('next') is not None
            state.result['has_review_page'] = session.get('review') is not None
            session.get('reference_plane').addSelection(root.xZConstructionPlane)
            session.changed(session.get('reference_plane'))
            for index, expression in enumerate(('50 mm','110 mm')):
                if index:
                    session.changed(session.get('plane_add'))
                session.get('plane_distance').expression = expression
                session.changed(session.get('plane_distance'))
            state.result['plane_count'] = len(session.plan.planes)
            state.result['valid_before_create'] = session.valid()
            state.result['status'] = session.get('status').formattedText
            state.result['ok_button'] = command.okButtonText
            state.result['table_visible'] = session.get('plane_list').isVisible
            state.result['arrow_direction'] = session.get('plane_distance').manipulatorDirection.asArray()
            state.result['cells'] = [[session.get('plane_list').getInputAtPosition(r,c).id for c in range(2)] for r in range(session.get('plane_list').rowCount)]
            state.result['buttons_visible'] = [session.get(k).isVisible for k in ('plane_add','plane_remove')]
            state.result['preview_fill_valid'] = [outline.fill.isValid for outline in session.preview.outlines]
            state.result['preview_fill_opacity'] = [outline.fill.getOpacity() for outline in session.preview.outlines]
            session.get('plane_list').selectedRow = session.display_rows.index(0)
            validation = SimpleNamespace()
            command_module.ValidateHandler(session).notify(validation)
            state.result['valid_during_row_change'] = validation.areInputsValid
            state.result['queued_row_change'] = session.row_selection_pending
            state.result['row_click_selected'] = session.selected
            state.result['row_click_distance'] = session.get('plane_distance').value
            state.result['distance_full_width'] = session.get('plane_distance').isFullWidth
            class Commit(adsk.core.CustomEventHandler):
                def notify(self, args):
                    state.result['valid_before_commit'] = session.valid()
                    state.result['selected_before_commit'] = session.selected
                    state.result['execute_requested'] = command.doExecute(True)
                    state.result['sketch_count_after_commit'] = root.sketches.count
                    print(state.result)
            commit_id = 'HuegelschaefferSmokeCommit'
            app.unregisterCustomEvent(commit_id)
            commit_event = app.registerCustomEvent(commit_id)
            commit_handler = Commit()
            state.handlers.append(commit_handler)
            commit_event.add(commit_handler)
            threading.Timer(1.0, lambda: app.fireCustomEvent(commit_id)).start()


    class Created(adsk.core.CommandCreatedEventHandler):
        def notify(self, args):
            state.result['created'] = True
            command_module.CommandCreatedHandler(app.userInterface).notify(args)
            state.session = next(iter(command_module._sessions.values()))
            handler = Activate()
            state.handlers.append(handler)
            args.command.activate.add(handler)

    stale_definition = app.userInterface.commandDefinitions.itemById('HuegelschaefferSmokeTestCommand')
    if stale_definition:
        stale_definition.deleteMe()
    definition = app.userInterface.commandDefinitions.addButtonDefinition(
        'HuegelschaefferSmokeTestCommand', 'Huegelschaeffer smoke test', 'Temporary integration check')
    handler = Created()
    state.handlers.append(handler)
    definition.commandCreated.add(handler)
    state.definition = definition
    class Launch(adsk.core.CustomEventHandler):
        def notify(self, args):
            state.result['launched'] = definition.execute()
    state.event_id = 'HuegelschaefferSmokeLaunch'
    app.unregisterCustomEvent(state.event_id)
    event = app.registerCustomEvent(state.event_id)
    launch = Launch()
    state.handlers.append(launch)
    event.add(launch)
    threading.Timer(1.0, lambda: app.fireCustomEvent(state.event_id)).start()
    print('Reloaded add-in and started temporary-document UI smoke test.')
