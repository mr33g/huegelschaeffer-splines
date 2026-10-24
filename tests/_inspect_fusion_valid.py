import sys,json

def run(context):
    module=next(m for n,m in sys.modules.items() if n.endswith('huegelschaeffer.command'))
    for session in module._sessions.values():
        distance=session.get('plane_distance')
        print('valid',session.valid(),'expr valid',distance.isValidExpression,'value',repr(distance.value),'expression',repr(distance.expression),'selected',session.selected,'table row',session.get('plane_list').selectedRow)
        print('planes',[(repr(p.offset),p.expression) for p in session.plan.planes])
        print('status',session.get('status').formattedText)
        print('refs',[(k,session.get(k).selectionCount) for k in (*module.RAIL_IDS,'reference_plane')])
        print('validate handler',module.ValidateHandler.notify.__code__.co_names)
        print('visible',session.command.isOKButtonVisible)
