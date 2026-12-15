"""Operator-only publication of a confirmed verification outcome."""
import os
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
    return provider.publish_score(subject, identifier, when, value)
