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
        previous.definition.deleteMe()
        previous.doc.close(False)
    entry.stop(None)
    source = Path(command_module.__file__)
    exec(compile(source.read_text('utf-8'), str(source), 'exec'), command_module.__dict__)
    entry.CommandCreatedHandler = command_module.CommandCreatedHandler
    entry.stop_sessions = command_module.stop_sessions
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
            for index, expression in enumerate(('-50 mm','-110 mm')):
                if index:
                    session.changed(session.get('plane_add'))
                session.get('plane_distance').expression = expression
                session.changed(session.get('plane_distance'))
            state.result['plane_count'] = len(session.plan.planes)
            state.result['valid_before_create'] = session.valid()
            state.result['status'] = session.get('status').formattedText
            state.result['ok_button'] = command.okButtonText
            command.doExecute(True)

    class Created(adsk.core.CommandCreatedEventHandler):
        def notify(self, args):
            state.result['created'] = True
            command_module.CommandCreatedHandler(app.userInterface).notify(args)
            state.session = next(iter(command_module._sessions.values()))
            handler = Activate()
            state.handlers.append(handler)
            args.command.activate.add(handler)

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
