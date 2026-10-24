import sys, json, adsk.core

def run(context):
    print('activeCommand', adsk.core.Application.get().userInterface.activeCommand)
    for name, module in list(sys.modules.items()):
        if not name.endswith('huegelschaeffer.command'):
            continue
        print('module',name, 'file',module.__file__)
        print('runtime rebuild names',module.Session.rebuild_list.__code__.co_names)
        print('runtime init names',module.Session.__init__.__code__.co_names)
        for session in module._sessions.values():
            print('rails',session.rails_ready(), 'selected',session.selected, 'reference',session.plan.reference)
            if session.plan.reference:
                print('reference normal',session.plan.reference.geometry.normal.asArray())
            print('initial added',session.initial_plane_added,'display rows',getattr(session,'display_rows',None))
            for key in ('plane_distance','plane_list','plane_add','plane_remove'):
                item=session.get(key)
                print(key,'valid',item.isValid,'visible',item.isVisible,'enabled',item.isEnabled,'parent',item.parentCommandInput)
                if key=='plane_distance':
                    print('manipulator',item.manipulatorOrigin.asArray(),item.manipulatorDirection.asArray())
            table=session.get('plane_list')
            print('table rows',table.rowCount,'minimumRows',table.minimumVisibleRows)
            for row in range(table.rowCount):
                for column in range(2):
                    item=table.getInputAtPosition(row,column)
                    print('cell',row,column,item.id if item else None)
