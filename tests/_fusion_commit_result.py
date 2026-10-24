import sys

def run(context):
    module=next(m for n,m in sys.modules.items() if n.endswith('huegelschaeffer.command'))
    state=module._smoke
    print('result',state.result)
    print('sketches',state.root.sketches.count)
