"""Single-turn, in-memory observer for a copy of a native CLI JSONL stream."""
from decimal import Decimal, InvalidOperation
import json
import os

from aidlc_lib import telemetry as ot


_USAGE = {
    'claude': {'cache_read_input_tokens': 'read', 'cache_creation_input_tokens': 'write'},
    'codex': {'cached_input_tokens': 'read', 'cache_write_input_tokens': 'write',
              'reasoning_output_tokens': 'reasoning'},
}
_USAGE_NAMES = {'read': 'cache_read.input_tokens', 'write': 'cache_write.input_tokens',
                'reasoning': 'reasoning.output_tokens'}


def _tokens(runtime, usage):
    if not isinstance(usage, dict):
        return None
    fields = _USAGE[runtime]
    if any(field in usage and field not in fields for group in _USAGE.values() for field in group):
        return None
    counts = dict(input=usage.get('input_tokens'), output=usage.get('output_tokens'), read=0, write=0, reasoning=0)
    counts.update({key: usage.get(field, 0) for field, key in fields.items()})
    if not all(type(n) is int and 0 <= n <= 10**12 for n in counts.values()):
        return None
    # Claude reports uncached input. Codex input includes both cache categories.
    if runtime == 'codex':
        counts['input'] -= counts['read'] + counts['write']
    if counts['input'] < 0 or counts['reasoning'] > counts['output']:
        return None
    return counts


def _estimate(counts):
    card = os.environ.get('AEGISOPS_USD_PER_MILLION', '')
    if not counts or not card or len(card) > 512:
        return None
    try:
        rates = json.loads(card, parse_float=Decimal, parse_int=Decimal,
                           parse_constant=ot._invalid_constant, object_pairs_hook=ot._unique_fields)
        keys = {'input', 'output', 'read', 'write'}
        if not isinstance(rates, dict) or not {'input', 'output'} <= rates.keys() <= keys:
            return None
        if not all(isinstance(v, Decimal) and v.is_finite() and 0 <= v <= 10**6
                   and v.as_tuple().exponent >= -12 for v in rates.values()):
            return None
        return float(sum(rates[k] * counts[k] for k in keys if counts[k]) / Decimal(10**6))
    except (KeyError, ValueError, InvalidOperation, RecursionError):
        return None


def _account(runtime, event, attrs):
    usage = event.get('usage')
    counts = _tokens(runtime, usage)
    if counts:
        values = {'input_tokens': counts['input'] + counts['read'] + counts['write'],
                  'output_tokens': counts['output']}
        for field, key in _USAGE[runtime].items():
            if field in usage:
                values[_USAGE_NAMES[key]] = counts[key]
        attrs.extend(ot._attribute('gen_ai.usage.' + name, n) for name, n in values.items())
    cost = event.get('total_cost_usd') if runtime == 'claude' else None
    source = 'runtime'
    if (type(cost) not in (int, Decimal) or not 0 <= cost <= 10**12
            or (cost != 0 and float(cost) == 0)):
        cost = _estimate(counts)
        source = 'rate_card'
    if cost is not None:
        attrs.append({'key': 'aegisops.cost.usd', 'value': {'doubleValue': float(cost)}})
        attrs.append(ot._attribute('aegisops.cost.source', source))


class Turn:
    def __init__(self, runtime, trace, parent):
        self.runtime = runtime
        self.trace = trace
        self.parent = parent
        self.root = None
        self.tools = {}
        self.item_types = {}
        self.finished = False
        self.session = None

    def tool(self, key, category=None, success=None):
        if not isinstance(key, str) or not 0 < len(key) <= 256:
            return
        if category:
            if key in self.tools:
                self.tools[key] = None
            elif len(self.tools) < ot._MAX_SPANS - 1:
                self.tools[key] = ot._Span(self.trace, self.root.id, 'aegisops.tool',
                                           {'aegisops.tool.category': category})
        elif key in self.tools:
            span = self.tools[key]
            if span is None or 'status' in span.data:
                self.tools[key] = None
                return
            span.end()
            if type(success) is bool:
                span.data['status'] = {'code': 1 if success else 2}

    def claude(self, event):
        kind = event.get('type')
        if kind == 'result':
            self.finish(event, event.get('is_error') is False and event.get('subtype', 'success') == 'success')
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
            key = item.get('id')
            self.tool(key, category)
            if key in self.tools:
                self.item_types.setdefault(key, item['type'])
        elif category and kind == 'item.completed':
            key = item.get('id')
            if self.item_types.get(key) != item['type']:
                if key in self.tools:
                    self.tools[key] = None
                return
            code = item.get('exit_code')
            if category == 'shell':
                ok = type(code) is int and code == 0 and item.get('status', 'completed') == 'completed'
            else:
                ok = item.get('status') == 'completed' and not item.get('error')
            self.tool(key, success=ok)

    def accept(self, event):
        kind = event.get('type')
        session = event.get('session_id') if self.runtime == 'claude' else event.get('thread_id')
        if session is not None:
            if not isinstance(session, str) or not 0 < len(session) <= 256 or self.session not in (None, session):
                raise ValueError('invalid session')
            self.session = session
        if (self.root and kind == 'thread.started') or (
                self.finished and kind in ('turn.completed', 'turn.failed', 'result')):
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
        _account(self.runtime, event, self.root.data['attributes'])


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
        turn.accept(json.loads(line.decode('utf-8'), parse_float=Decimal, object_pairs_hook=ot._unique_fields,
                               parse_constant=ot._invalid_constant))
    else:
        return
    if turn.finished and ot._endpoint() == endpoint:
        tools = [span.data for span in turn.tools.values() if span is not None and 'status' in span.data]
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
