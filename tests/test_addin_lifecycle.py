"""Lifecycle checks without requiring Autodesk Fusion to be installed."""
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]


class Collection:
    def __init__(self):
        self.items = {}

    def itemById(self, key):
        return self.items.get(key)

    def add(self, key):
        item = MagicMock()
        item.deleteMe.side_effect = lambda: self.items.pop(key, None)
        self.items[key] = item
        return item

    def addButtonDefinition(self, key, name, description, resources):
        assert Path(resources, '16x16.svg').is_file()
        return self.add(key)

    def addCommand(self, definition):
        return self.add('HuegelschaefferSplinesCommand')


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        adsk = types.ModuleType('adsk')
        core = types.ModuleType('adsk.core')
        fusion = types.ModuleType('adsk.fusion')
        adsk.core, adsk.fusion = core, fusion
        for name in ('CommandEventHandler', 'InputChangedEventHandler',
                     'CommandCreatedEventHandler', 'ValidateInputsEventHandler', 'CustomEventHandler'):
            setattr(core, name, type(name, (), {}))
        self.ui = MagicMock()
        self.ui.commandDefinitions = Collection()
        self.controls = []
        workspaces = Collection()
        for workspace_id, tab_id, panel_id in (
            ('FusionSolidEnvironment', 'SolidTab', 'SolidInsertPanel'),
            ('FusionSurfaceEnvironment', 'SurfaceTab', 'SurfaceInsertPanel'),
        ):
            ws = workspaces.add(workspace_id)
            ws.toolbarTabs = Collection()
            tab = ws.toolbarTabs.add(tab_id)
            tab.toolbarPanels = Collection()
            panel = tab.toolbarPanels.add(panel_id)
            panel.controls = Collection()
            self.controls.append(panel.controls)
        self.ui.workspaces = workspaces
        core.Application = MagicMock()
        core.Application.get.return_value.userInterface = self.ui
        self.modules = patch.dict(sys.modules, {
            'adsk': adsk, 'adsk.core': core, 'adsk.fusion': fusion,
        })
        self.modules.start()
        spec = importlib.util.spec_from_file_location(
            'test_addin', ROOT / 'HuegelschaefferSplines.py',
            submodule_search_locations=[str(ROOT)],
        )
        self.addin = importlib.util.module_from_spec(spec)
        sys.modules['test_addin'] = self.addin
        spec.loader.exec_module(self.addin)

    def tearDown(self):
        self.modules.stop()
        for name in list(sys.modules):
            if name == 'test_addin' or name.startswith('test_addin.'):
                sys.modules.pop(name)

    def test_start_close_stop_restart(self):
        addin = self.addin
        addin.run(None)
        definition = self.ui.commandDefinitions.itemById(addin.COMMAND_ID)
        self.assertIsNotNone(definition)
        definition.execute.assert_not_called()
        for controls in self.controls:
            self.assertIsNotNone(controls.itemById(addin.COMMAND_ID))
        addin.run(None)
        self.assertEqual(len(addin._handlers), 1)
        definition.commandCreated.add.assert_called_once()

        command_module = sys.modules['test_addin.huegelschaeffer.command']
        command_module._command_handlers[123] = [object()]
        command_module.DestroyHandler(123).notify(None)
        self.assertNotIn(123, command_module._command_handlers)
        self.assertEqual(len(addin._handlers), 1)

        addin.stop(None)
        addin.stop(None)
        self.assertFalse(addin._handlers)
        self.assertIsNone(self.ui.commandDefinitions.itemById(addin.COMMAND_ID))
        for controls in self.controls:
            self.assertIsNone(controls.itemById(addin.COMMAND_ID))
        addin.run(None)
        self.assertEqual(len(addin._handlers), 1)
        self.ui.messageBox.assert_not_called()

    def test_restart_reloads_cached_command_module(self):
        command_module = self.addin._command
        original = command_module.Session
        self.addin.run(None)
        self.assertIsNot(command_module.Session, original)
        self.addin.stop(None)
        command_module.CommandCreatedHandler = lambda ui: (_ for _ in ()).throw(
            AssertionError('Cached handler must be replaced'))
        self.addin.run(None)
        self.ui.messageBox.assert_not_called()
        self.assertEqual(len(self.addin._handlers), 1)

    def test_start_without_design_workspaces(self):
        self.ui.workspaces = Collection()
        self.addin.run(None)
        self.assertEqual(len(self.addin._handlers), 1)
        self.addin.stop(None)
        self.ui.messageBox.assert_not_called()

    def test_manifest_identifies_addin(self):
        manifest = json.loads((ROOT / 'HuegelschaefferSplines.manifest').read_text('utf-8'))
        self.assertEqual(manifest['type'], 'addin')
        self.assertTrue(manifest['runOnStartup'])
        self.assertNotEqual(manifest['id'], '04a83e63-f403-446a-9869-29a5e30cf272')


if __name__ == '__main__':
    unittest.main()
