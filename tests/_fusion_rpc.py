"""Local Fusion diagnostics over its discovered MCP endpoint."""
import json
from pathlib import Path
import sys
import urllib.request

def execute(script, read_only=True):
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}
    def call(payload):
        request = urllib.request.Request('http://127.0.0.1:27182/mcp', data=json.dumps(payload).encode(), headers=headers)
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.headers.get('MCP-Session-Id'):
                headers['MCP-Session-Id'] = response.headers['MCP-Session-Id']
            data = response.read().decode()
            return json.loads(data) if data else {}
    call({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2024-11-05', 'capabilities': {}, 'clientInfo': {'name': 'codex-local-diagnostics', 'version': '1'}}})
    call({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
    return call({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'fusion_mcp_execute', 'arguments': {'featureType': 'script', 'object': {'readOnly': read_only, 'script': script}}}})

if __name__ == '__main__':
    print(json.dumps(execute(Path(sys.argv[1]).read_text(encoding='utf-8-sig'), '--write' not in sys.argv), ensure_ascii=True))
