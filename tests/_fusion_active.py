import sys,adsk.core

def run(context):
    print(adsk.core.Application.get().userInterface.activeCommand)
