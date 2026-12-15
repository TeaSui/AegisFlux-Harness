"""Operator-only publication of a confirmed verification outcome."""
import os
import threading
import time
from dataclasses import dataclass
import uuid

from otel_providers import Rejected, require

KEY = 'aegisops.verify.passed'
_LOCK = threading.Lock()
_ACTIVE = set()


def score(result):
    """Map complete AIDLC verify results. Do not serialize the result or its findings."""
    if not isinstance(result, dict) or result.get('command') != 'verify':
        return None
    code, command = result.get('exit'), result.get('command_exit')
    if any(type(n) is not int or n not in (0, 1) for n in (code, command)):
        return None
    junit = result.get('junit')
    if not isinstance(junit, dict) or junit.get('unreadable') is not False:
        return None
    if not all(type(junit.get(k)) is int and junit[k] >= 0 for k in ('cases', 'passed', 'failed')):
        return None
    if not junit['cases'] or not 0 < junit['passed'] + junit['failed'] <= junit['cases']:
        return None
    if result.get('passes') is not (code == 0):
        return None
    if 'slow_command' in result and 'slow_exit' not in result:
        return None
    slow = result.get('slow_exit', 0)
    if slow is None:
        if not code or not (command or junit['failed']):
            return None
    elif type(slow) is not int or slow not in (0, 1) or (command and 'slow_exit' in result):
        return None
    if not code and (command or junit['failed'] or slow):
        return None
    return 1 - code


@dataclass(frozen=True)
class Evaluation:
    project: str
    subject: str
    identifier: str
    when: str
    value: int


class Langfuse:
    @staticmethod
    def stored(provider, item, *, timeout=4):
        path = '/api/public/v3/scores?id=' + item.identifier + '&fields=subject'
        status, response = provider.request(path, timeout=timeout)
        rows = response['data']
        require(status == 200 and isinstance(rows, list) and len(rows) <= 1)
        if not rows:
            return False
        row = rows[0]
        require(row['projectId'] == provider.project and row['id'] == item.identifier
                and row.get('timestamp') == item.when
                and row['name'] == KEY and row['dataType'] == 'NUMERIC'
                and type(row['value']) in (int, float) and row['value'] == item.value
                and row['subject'] == {'kind': 'trace', 'id': item.subject})
        return True

    @staticmethod
    def create(provider, item):
        body = [{'id': item.identifier, 'traceId': item.subject, 'name': KEY, 'value': item.value,
                 'timestamp': item.when, 'dataType': 'NUMERIC'}]
        status, result = provider.request('/api/public/scores', body)
        if status == 207:
            require(result.get('accepted') == 0 and result.get('rejected') == 1)
            return False
        require(status == 202 and result.get('message') == 'Accepted')
        return True


class LangSmith:
    @staticmethod
    def stored(provider, item, *, timeout=4):
        status, row = provider.request('/api/v1/feedback/' + item.identifier, allow_missing=True,
                                       timeout=timeout)
        if status == 404:
            return False
        require(status == 200 and row['id'] == item.identifier and row['run_id'] == item.subject
                and row.get('session_id') == item.project
                and row['key'] == KEY and type(row['score']) in (int, float) and row['score'] == item.value)
        return True

    @staticmethod
    def create(provider, item):
        body = {'id': item.identifier, 'run_id': item.subject, 'session_id': item.project,
                'key': KEY, 'score': item.value,
                'extend_trace_retention': False}
        status, row = provider.request('/api/v1/feedback', body)
        require(status == 200 and row.get('id') == item.identifier)
        return True


ADAPTERS = {'langfuse': Langfuse, 'langsmith': LangSmith}


def publish(provider, record, run=None, project_id=None):
    if os.environ.get('AEGISOPS_TELEMETRY') != '1':
        return 'skipped'
    value = score(record.get('outcome'))
    if value is None:
        return 'skipped'
    trace = record['trace']
    outcome = record['outcome']
    tiers = {'aegisops.verify.pinned': outcome['command_exit']}
    if outcome.get('slow_exit') is not None:
        tiers['aegisops.verify.slow'] = outcome['slow_exit']
    code, when = provider.lookup(trace, run, project_id, tiers=tiers, junit=outcome['junit'])
    require(code == 1 - value)
    subject = run if provider.name == 'langsmith' else trace
    project = project_id if provider.name == 'langsmith' else provider.project
    identity = '/'.join((provider.name, project, subject, KEY))
    identifier = str(uuid.uuid5(uuid.NAMESPACE_URL, identity))
    adapter = ADAPTERS[provider.name]
    item = Evaluation(project, subject, identifier, when, value)
    with _LOCK:
        if identifier in _ACTIVE:
            return 'unconfirmed'
        _ACTIVE.add(identifier)
    try:
        if adapter.stored(provider, item):
            return 'verified'
        try:
            try:
                accepted = adapter.create(provider, item)
            except Rejected:
                return 'rejected'
            if not accepted:
                return 'rejected'
            # Poll reads only. A slow or interrupted POST might have committed.
            deadline = time.monotonic() + 12
            for delay in (0, 0.25, 0.5, 1, 2, 3, 4):
                if time.monotonic() + delay >= deadline:
                    break
                time.sleep(delay)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                if adapter.stored(provider, item, timeout=min(4, remaining)):
                    return 'verified'
            return 'queued'
        except (ValueError, KeyError, TypeError, OSError):
            return 'unconfirmed'
    finally:
        with _LOCK:
            _ACTIVE.remove(identifier)
