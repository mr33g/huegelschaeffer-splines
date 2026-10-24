import sys,json

def run(context):
    module=next(m for n,m in sys.modules.items() if n.endswith('huegelschaeffer.command'))
    session=next(iter(module._sessions.values()))
    print(json.dumps({'rails':[r.entityToken for r in session.plan.rails], 'reference':session.plan.reference.entityToken,'planes':[(p.offset,p.expression) for p in session.plan.planes]}))
