"""Operator-only publication of a confirmed verification outcome."""
import os
from dataclasses import dataclass
import uuid

from otel_providers import require

KEY = 'aegisops.verify.passed'


def score(result):
    """Map complete AIDLC verify results. Do not serialize the result or its findings."""
    if not isinstance(result, dict) or result.get('command') != 'verify':
        return None
    code, command = result.get('exit'), result.get('command_exit')
    if type(code) is not int or code not in (0, 1) or type(command) is not int:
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
    if not code and (command or junit['failed'] or result.get('slow_exit', 0) != 0):
        return None
    return 1 - code


@dataclass(frozen=True)
class Evaluation:
    subject: str
    identifier: str
    when: str
    value: int


class Langfuse:
    @staticmethod
    def stored(provider, item):
        path = '/api/public/v3/scores?id=' + item.identifier + '&fields=subject'
        status, response = provider.request(path)
        rows = response['data']
        require(status == 200 and isinstance(rows, list) and len(rows) <= 1)
        if not rows:
            return False
        row = rows[0]
        require(row['projectId'] == provider.project and row['id'] == item.identifier
                and row['name'] == KEY and row['dataType'] == 'NUMERIC'
                and type(row['value']) in (int, float) and row['value'] == item.value
                and row['subject'] == {'kind': 'trace', 'id': item.subject})
        return True

    @staticmethod
    def create(provider, item):
        body = [{'id': item.identifier, 'traceId': item.subject, 'name': KEY, 'value': item.value,
                 'timestamp': item.when, 'dataType': 'NUMERIC'}]
        status, result = provider.request('/api/public/scores', body)
        return status == 202 and result.get('message') == 'Accepted'


class LangSmith:
    @staticmethod
    def stored(provider, item):
        status, row = provider.request('/api/v1/feedback/' + item.identifier, allow_missing=True)
        if status == 404:
            return False
        require(status == 200 and row['id'] == item.identifier and row['run_id'] == item.subject
                and row['key'] == KEY and type(row['score']) in (int, float) and row['score'] == item.value)
        return True

    @staticmethod
    def create(provider, item):
        body = {'id': item.identifier, 'run_id': item.subject, 'key': KEY, 'score': item.value,
                'extend_trace_retention': False}
        status, row = provider.request('/api/v1/feedback', body)
        return status == 200 and row.get('id') == item.identifier


ADAPTERS = {'langfuse': Langfuse, 'langsmith': LangSmith}


def publish(provider, record, run=None, project_id=None):
    if os.environ.get('AEGISOPS_TELEMETRY') != '1':
        return 'skipped'
    value = score(record.get('outcome'))
    if value is None:
        return 'skipped'
    trace = record['trace']
    code, when = provider.lookup(trace, run, project_id)
    require(code == 1 - value)
    subject = run if provider.name == 'langsmith' else trace
    identity = '/'.join((provider.name, provider.project, subject, KEY))
    identifier = str(uuid.uuid5(uuid.NAMESPACE_URL, identity))
    adapter = ADAPTERS[provider.name]
    item = Evaluation(subject, identifier, when, value)
    if adapter.stored(provider, item):
        return 'verified'
    if not adapter.create(provider, item):
        return 'rejected'
    return 'verified' if adapter.stored(provider, item) else 'queued'
