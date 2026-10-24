import sys,adsk.core

def run(context):
    module=next(m for n,m in sys.modules.items() if n.endswith('huegelschaeffer.command'))
    state=module._smoke
    app=adsk.core.Application.get()
    print('documents', [app.documents.item(i).name for i in range(app.documents.count)])
    state.doc.close(False)
    if state.original.isValid:
        state.original.activate()
    print('closed temporary verification document')
