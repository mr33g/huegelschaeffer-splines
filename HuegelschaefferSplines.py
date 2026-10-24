"""Fusion add-in entry point.

Toolbar registration adapted from airfoil-splines-for-fusion (MIT).
"""

import os
import importlib
import traceback

import adsk.core

from .huegelschaeffer import command as _command
from .huegelschaeffer import preview as _preview

COMMAND_ID = _command.COMMAND_ID
COMMAND_NAME = _command.COMMAND_NAME

_handlers = []
_ui = None

# Match the Solid/Surface Insert-panel scaffolding in Airfoil Splines.
_TOOLBARS = (
    ('FusionSolidEnvironment', 'SolidTab', ('InsertPanel', 'SolidInsertPanel')),
    ('FusionSurfaceEnvironment', 'SurfaceTab', ('InsertPanel', 'SurfaceInsertPanel')),
)


def _panels(ui):
    for workspace_id, tab_id, panel_ids in _TOOLBARS:
        workspace = ui.workspaces.itemById(workspace_id)
        tab = workspace.toolbarTabs.itemById(tab_id) if workspace else None
        if tab:
            for panel_id in panel_ids:
                panel = tab.toolbarPanels.itemById(panel_id)
                if panel:
                    yield panel


def run(context):
    global _ui
    try:
        _ui = adsk.core.Application.get().userInterface
        if _handlers:
            return
        # Fusion retains imported submodules across add-in Stop/Run cycles.
        # Reload after stopping so handlers use the current source checkout.
        importlib.reload(_preview)
        importlib.reload(_command)
        definition = _ui.commandDefinitions.itemById(COMMAND_ID)
        if not definition:
            definition = _ui.commandDefinitions.addButtonDefinition(
                COMMAND_ID, COMMAND_NAME,
                'Create editable Hügelschäffer span splines from three sketch rails',
                os.path.join(os.path.dirname(__file__), 'resources', COMMAND_ID),
            )
        handler = _command.CommandCreatedHandler(_ui)
        definition.commandCreated.add(handler)
        _handlers.append(handler)
        for panel in _panels(_ui):
            if not panel.controls.itemById(COMMAND_ID):
                panel.controls.addCommand(definition)
    except Exception:
        error = traceback.format_exc()
        stop(context)
        if _ui:
            _ui.messageBox('Failed to start:\n' + error, COMMAND_NAME)


def stop(context):
    ui = _ui or adsk.core.Application.get().userInterface
    try:
        for panel in _panels(ui):
            control = panel.controls.itemById(COMMAND_ID)
            if control:
                control.deleteMe()
        definition = ui.commandDefinitions.itemById(COMMAND_ID)
        if definition:
            definition.deleteMe()
    finally:
        _command.stop_sessions()
        _handlers.clear()
