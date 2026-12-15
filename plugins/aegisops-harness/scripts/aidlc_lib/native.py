"""Single-turn, in-memory observer for a copy of a native CLI JSONL stream."""
import json

from aidlc_lib import telemetry as ot


class Turn:
    def __init__(self, runtime, trace, parent):
        self.runtime = runtime
        self.trace = trace
        self.parent = parent
        self.root = None
        self.tools = {}
        self.finished = False
        self.session = None

    def tool(self, key, category=None, success=None):
        if not isinstance(key, str) or not 0 < len(key) <= 256:
            return
        if category:
            if key not in self.tools and len(self.tools) < ot._MAX_SPANS - 1:
                self.tools[key] = ot._Span(self.trace, self.root.id, 'aegisops.tool',
                                           {'aegisops.tool.category': category})
        elif key in self.tools:
            span = self.tools[key]
            if 'status' not in span.data:
                span.end()
                if type(success) is bool:
                    span.data['status'] = {'code': 1 if success else 2}

    def claude(self, event):
        kind = event.get('type')
        if kind == 'result':
            self.finish(event, event.get('is_error') is False)
        elif kind in ('assistant', 'user'):
            for block in event.get('message', {}).get('content', []):
                if not isinstance(block, dict):
                    continue
                if kind == 'assistant' and block.get('type') == 'tool_use':
                    category = {'Bash': 'shell', 'Edit': 'edit', 'Write': 'edit', 'Read': 'read',
                                'Agent': 'agent'}.get(block.get('name'), 'other')
                    self.tool(block.get('id'), category)
                elif kind == 'user' and block.get('type') == 'tool_result':
                    self.tool(block.get('tool_use_id'), success=block.get('is_error', False) is False)

    def codex(self, event):
        kind = event.get('type')
        if kind in ('turn.completed', 'turn.failed'):
            self.finish(event, kind == 'turn.completed')
        item = event.get('item', {})
        category = {'command_execution': 'shell', 'mcp_tool_call': 'other',
                    'file_change': 'edit', 'collab_tool_call': 'agent'}.get(item.get('type'))
        if category and kind == 'item.started':
            self.tool(item.get('id'), category)
        elif category and kind == 'item.completed':
            code = item.get('exit_code')
            ok = code == 0 if type(code) is int else item.get('status') == 'completed'
            self.tool(item.get('id'), success=ok)

    def accept(self, event):
        kind = event.get('type')
        session = event.get('session_id') if self.runtime == 'claude' else event.get('thread_id')
        if session is not None:
            if not isinstance(session, str) or not 0 < len(session) <= 256 or self.session not in (None, session):
                raise ValueError('invalid session')
            self.session = session
        if self.root and kind == 'thread.started' or self.finished and kind in ('turn.completed', 'turn.failed', 'result'):
            raise ValueError('mixed events')
        start = (kind == 'system' and event.get('subtype') == 'init' if self.runtime == 'claude'
                 else kind == 'turn.started')
        if start:
            if self.root:
                raise ValueError('expected one turn')
            self.root = ot._Span(self.trace, self.parent, 'aegisops.agent', {'aegisops.runtime': self.runtime})
        elif self.root and not self.finished:
            if self.runtime == 'claude':
                self.claude(event)
            else:
                self.codex(event)

    def finish(self, event, ok):
        self.finished = True
        self.root.end()
        self.root.data['status'] = {'code': 1 if ok else 2}


def _observe(runtime, stream):
    endpoint = ot._endpoint()
    if not endpoint or runtime not in ('claude', 'codex'):
        return
    trace, parent, sampled = ot._parent()
    if not sampled:
        return
    turn = Turn(runtime, trace, parent)
    remaining = 16 * 1024 * 1024
    for _ in range(4097):
        line = stream.readline(262145)
        if not line:
            break
        remaining -= len(line)
        if len(line) > 262144 or remaining < 0:
            return
        turn.accept(json.loads(line.decode('utf-8'), object_pairs_hook=ot._unique_fields,
                               parse_constant=ot._invalid_constant))
    else:
        return
    if turn.finished:
        tools = [span.data for span in turn.tools.values() if 'status' in span.data]
        ot._export(endpoint, ot._payload(turn.root, tools))


def observe(runtime, stream):
    """Drain even discarded streams so a pipe cannot abort the native command."""
    try:
        _observe(runtime, stream)
    except Exception:
        pass
    finally:
        try:
            while stream.read(65536):
                pass
        except OSError:
            pass
