"""Check evaluation publication against the exact verified subject."""
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
TRACE = 'c' * 32
WHEN = '2026-12-15T04:38:55.728Z'
RUN = '526850c1-ea34-4d61-b49e-a005b46229b4'
PROJECT = 'de1dfeca-1655-49e7-91a0-966a42c49f1e'


def outcome(exit_code):
    return {'command': 'verify', 'exit': exit_code, 'passes': not exit_code, 'command_exit': exit_code,
            'junit': {'cases': 1, 'failed': exit_code, 'passed': 1-exit_code, 'unreadable': False},
            'output_tail': 'private'}


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue((Path(__file__).resolve().parents[1] / 'tools/otel_evaluation.py').exists())
        import otel_evaluation as evaluation
        self.e = evaluation

    def test_evp_1_outcomes(self):
        for code in (0, 1):
            self.assertEqual(self.e.score(outcome(code)), 1-code)
        for bad in (dict(outcome(1), command_exit=124), dict(outcome(0), passes=False, exit=1, slow_exit=124),
                    dict(outcome(0), slow_exit=False),dict(outcome(0),slow_exit=None),
                    dict(outcome(0),slow_command='private'), {}, dict(outcome(0), command='status'), dict(outcome(0), exit=True), outcome(2),
                    dict(outcome(0), command_exit=1), dict(outcome(0), passes=False),
                    dict(outcome(0), junit=None), dict(outcome(0), junit={'unreadable': True})):
            self.assertIsNone(self.e.score(bad))
        with mock.patch.dict(os.environ, {}, clear=True):
            target = mock.Mock()
            self.assertEqual(self.e.publish(target, {'trace': TRACE, 'outcome': outcome(0)}),'skipped')
            self.assertEqual(target.mock_calls, [])

    @mock.patch.dict(os.environ, AEGISOPS_TELEMETRY='1')
    def test_evp_2_contracts(self):
        from otel_providers import Provider
        p = Provider('langfuse', 'http://127.0.0.1:5000', 'trial', 'secret', 'public')
        stored = []
        self.assertTrue(hasattr(self.e,'Langfuse'))

        def request(path, body=None, **options):
            if body is None:
                self.assertEqual(path, '/api/public/v3/scores?id=78e05731-4058-5c05-a052-b03744f48f2f&fields=subject')
                self.assertIn('fields=subject', path)
                return 200, {'data': stored}
            self.assertEqual(path, '/api/public/scores')
            [item] = body
            self.assertEqual(item, dict(id=item['id'], traceId=TRACE, name='aegisops.verify.passed',
                                        timestamp=WHEN, dataType='NUMERIC', value=1))
            stored.append(dict(item, projectId='trial',subject={'kind':'trace','id':TRACE}))
            return 202, {'message':'Accepted'}

        record = {'trace':TRACE,'outcome':outcome(0)}
        with mock.patch.object(p,'request',side_effect=request), mock.patch.object(p,'lookup',return_value=(0,WHEN)):
            self.assertEqual(self.e.publish(p,record),'verified')
            self.assertEqual(self.e.publish(p,record),'verified')
            self.assertEqual(len(stored),1)
            for k,v in [('timestamp','2025-12-14T10:23:11Z'), ('projectId','other'),('value',False),('name','other'),('id','other'),
                        ('subject',{'kind':'trace','id':'e'*32})]:
                with mock.patch.dict(stored[0],{k:v}), self.assertRaises(ValueError):
                    self.e.publish(p,record)
            with self.assertRaises(ValueError):
                self.e.publish(p,dict(record,outcome=outcome(1)))

    @mock.patch.dict(os.environ, AEGISOPS_TELEMETRY='1')
    def test_evp_5_langsmith(self):
        from otel_providers import Provider
        self.assertTrue(hasattr(self.e,'LangSmith'))
        p = Provider('langsmith','http://127.0.0.1:5000','trial','secret')
        feedback = {}

        def request(path, body=None, **options):
            if body is None:
                self.assertEqual(path,'/api/v1/feedback/4539b2ec-96f6-5bae-b3ec-180cb21f401c')
                return (200,feedback) if feedback else (404,{})
            self.assertEqual(path,'/api/v1/feedback')
            self.assertEqual(body,dict(id=body['id'],run_id=RUN,session_id=PROJECT,key='aegisops.verify.passed',
                                       score=0,extend_trace_retention=False))
            feedback.update(body)
            return 200,feedback

        with mock.patch.object(p,'request',side_effect=request), mock.patch.object(p,'lookup',return_value=(1,WHEN)):
            record = {'trace':TRACE,'outcome':outcome(1)}
            self.assertEqual(self.e.publish(p,record,RUN,PROJECT),'verified')
            with mock.patch.dict(feedback, {'session_id': RUN}), self.assertRaises(ValueError):
                self.e.publish(p,record,RUN,PROJECT)
            feedback['run_id']=PROJECT
            with self.assertRaises(ValueError):
                self.e.publish(p,record,RUN,PROJECT)

    @mock.patch.dict(os.environ, AEGISOPS_TELEMETRY='1')
    def test_evp_3_failures(self):
        from otel_providers import Provider
        p = Provider('langfuse','http://127.0.0.1:5000','trial','secret','public')
        record = {'trace':TRACE,'outcome':outcome(0)}
        with mock.patch.object(p,'lookup',return_value=(0, WHEN)), \
                mock.patch.object(self.e.Langfuse,'stored',side_effect=[False,False,True]), \
                mock.patch.object(self.e.Langfuse,'create',return_value=True) as write:
            self.assertEqual(self.e.publish(p,record),'verified')
            write.assert_called_once()
        with mock.patch.object(p,'lookup',return_value=(0, WHEN)), \
                mock.patch.object(self.e.Langfuse,'stored',return_value=False), \
                mock.patch.object(p,'request',return_value=(207, {'accepted':0,'rejected':1})) as call:
            self.assertEqual(self.e.publish(p,record),'rejected')
            call.assert_called_once()
            call.side_effect = TimeoutError('private')
            self.assertEqual(self.e.publish(p,record),'unconfirmed')
            self.assertEqual(call.call_count,2)

    @mock.patch.dict(os.environ, AEGISOPS_TELEMETRY='1')
    def test_evp_3_concurrent(self):
        import concurrent.futures
        import threading
        from otel_providers import Provider
        p = Provider('langfuse','http://127.0.0.1:5000','trial','secret','public')
        started, release = threading.Event(), threading.Event()

        def write(*args):
            started.set()
            release.wait(2)
            return True

        record = {'trace':TRACE,'outcome':outcome(0)}
        with mock.patch.object(p,'lookup',return_value=(0, WHEN)), \
                mock.patch.object(self.e.Langfuse,'stored',side_effect=[False,True]), \
                mock.patch.object(self.e.Langfuse,'create',side_effect=write) as post, \
                concurrent.futures.ThreadPoolExecutor(2) as pool:
            task = pool.submit(self.e.publish,p,record)
            try:
                self.assertTrue(started.wait(1))
                self.assertEqual(self.e.publish(p,record),'unconfirmed')
            finally:
                release.set()
            self.assertEqual(task.result(timeout=2),'verified')
            post.assert_called_once()

    @mock.patch.dict(os.environ, AEGISOPS_TELEMETRY='1')
    def test_evp_2_require_pinned_child(self):
        from otel_providers import Provider
        p = Provider('langfuse','http://127.0.0.1:5000','trial','key','public')
        root = dict(name='aegisops.aidlc.verify',projectId='trial',traceId=TRACE,id='e'*16,
                    level='ERROR',startTime=WHEN,
                    metadata={'attributes.aegisops.command':'verify','attributes.aegisops.exit_code':1})
        child = dict(root, name='aegisops.verify.pinned', parentObservationId='e'*16, id='b'*16)
        child['metadata'] = {'attributes.aegisops.exit_code': 1, 'attributes.aegisops.junit.cases': 1,
                             'attributes.aegisops.junit.passed': 0, 'attributes.aegisops.junit.failed': 1,
                             'attributes.aegisops.junit.unreadable': False}
        record = {'trace':TRACE,'outcome':outcome(1)}
        with mock.patch.object(self.e.Langfuse,'stored',return_value=True), \
                mock.patch.object(p,'request') as get:
            for children in ([],[dict(child,parentObservationId='a'*16)], [dict(child,traceId='b'*32)],
                             [child,child], [dict(child,metadata={'attributes.aegisops.exit_code':124})]):
                get.return_value=200,{'data':[root]+children}
                with self.assertRaises(ValueError):
                    self.e.publish(p,record)
            for identifier in [None, root['id'], 'bad', '0'*16]:
                get.return_value = 200, {'data': [root, dict(child, id=identifier)]}
                with self.subTest(identifier=identifier), self.assertRaises(ValueError):
                    self.e.publish(p, record)
            get.return_value=200,{'data':[root,child]}
            self.assertEqual(self.e.publish(p,record),'verified')

    @mock.patch.dict(os.environ, AEGISOPS_TELEMETRY='1')
    def test_evp_3_deadline(self):
        from otel_providers import Provider
        p = Provider('langfuse', 'http://127.0.0.1:5000', 'trial', 'secret', 'public')
        clock, writes, waits = [0], [], []

        def request(path, body=None, *, timeout=4):
            if body:
                writes.append(path)
                return 202, {'message': 'Accepted'}
            if writes:
                waits.append(timeout)
                clock[0] += timeout
            return 200, {'data': []}

        with mock.patch.object(p, 'lookup', return_value=(0, WHEN)), \
                mock.patch.object(p, 'request', side_effect=request), \
                mock.patch.object(self.e.time, 'monotonic', side_effect=lambda: clock[0]), \
                mock.patch.object(self.e.time, 'sleep', side_effect=lambda n: clock.__setitem__(0, clock[0] + n)):
            self.assertEqual(self.e.publish(p, {'trace': TRACE, 'outcome': outcome(0)}), 'queued')
        self.assertEqual(writes, ['/api/public/scores'])
        self.assertEqual(clock[0], 12)
        self.assertEqual(waits, [4, 4, 3.25])

    def test_evp_3_cli_auth_and_redaction(self):
        import json
        import subprocess
        from provider_fixture import endpoint
        root = dict(name='aegisops.aidlc.verify', projectId='trial', traceId=TRACE, id='e'*16,
                    level='DEFAULT', startTime=WHEN,
                    metadata={'attributes.aegisops.command': 'verify', 'attributes.aegisops.exit_code': 0})
        child = dict(root, name='aegisops.verify.pinned', parentObservationId=root['id'], id='b'*16)

        child['metadata'] = {'attributes.aegisops.exit_code': 0, 'attributes.aegisops.junit.cases': 1,
                             'attributes.aegisops.junit.passed': 1, 'attributes.aegisops.junit.failed': 0,
                             'attributes.aegisops.junit.unreadable': False}

        def reply(method, path, headers, body):
            if method == 'POST':
                return status, payload, []
            return 200, {'data': [root, child] if 'observations?' in path else []}, []

        data = json.dumps({'trace': TRACE, 'outcome': outcome(0)})
        cmd = [sys.executable, str(Path(__file__).resolve().parents[1] / 'tools/otel-evaluate.py'), 'langfuse']
        with endpoint(reply) as (url, hits):
            env = dict(LANGFUSE_ENDPOINT=url, LANGFUSE_PROJECT='trial', LANGFUSE_PUBLIC_KEY='public',
                       LANGFUSE_SECRET_KEY='private-key')
            for status, payload, expected in [(401, b'private', 'rejected'), (403, b'private', 'rejected'),
                                              (202, {'message': 'private'}, 'unconfirmed'),
                                              (202, b'{private', 'unconfirmed'),
                                              (207, {'accepted': 1, 'rejected': 1}, 'unconfirmed'),
                                              (0, {}, 'skipped')]:
                with self.subTest(status=status):
                    hits.clear()
                    env['AEGISOPS_TELEMETRY'] = '1' if status else '0'
                    result = subprocess.run(cmd, input=data, env=env, timeout=10, text=True, capture_output=True)
                    self.assertEqual([r[1] for r in hits if r[0] == 'POST'],
                                     ['/api/public/scores'] if status else [])
                    self.assertEqual((result.returncode, result.stdout.strip(), result.stderr), (1, expected, ''))
                    if not status:
                        self.assertEqual(hits, [])

    @mock.patch.dict(os.environ, AEGISOPS_TELEMETRY='1')
    def test_evp_5_langsmith_tpr_5_export_to_feedback(self):
        from otel_providers import Provider, sanitize
        from provider_fixture import endpoint
        child = '17147898-8288-48be-ae5b-bfe96f761eb4'
        stored = dict(id='4539b2ec-96f6-5bae-b3ec-180cb21f401c', run_id=RUN, session_id=PROJECT,
                      key='aegisops.verify.passed', score=0)
        feedback = {}
        score_path = '/api/v1/feedback/4539b2ec-96f6-5bae-b3ec-180cb21f401c'
        metadata = {'aegisops_trace_id': TRACE, 'aegisops_exit_code': 1}
        root = dict(name='aegisops.aidlc.verify', id=RUN, session_id=PROJECT, start_time=WHEN,
                    direct_child_run_ids=[child], extra={'metadata': metadata})
        tier = dict(name='aegisops.verify.pinned', id=child, session_id=PROJECT, parent_run_id=RUN,
                    extra={'metadata': metadata})

        tier['extra'] = {'metadata': dict(metadata, aegisops_junit_cases=1, aegisops_junit_failed=1,
                                         aegisops_junit_passed=0, aegisops_junit_unreadable=False)}
        resolved = dict(id=PROJECT, name='trial')

        def reply(method, path, headers, body):
            if path == '/api/v1/sessions?name=trial&limit=2':
                return 200, [resolved], []
            if path == '/otel/v1/traces':
                return 200, {}, []
            if path == '/api/v1/runs/' + RUN:
                return 200, root, []
            if path == '/api/v1/runs/' + child:
                return 200, tier, []
            if method == 'POST' and path == '/api/v1/feedback':
                feedback.update(body)
                return 200, feedback, []
            if path == score_path and feedback:
                return 200, stored, []
            return 404, {}, []

        with endpoint(reply) as (url, hits):
            provider = Provider('langsmith', url, 'trial', 'synthetic-secret')
            raw = dict(traceId=TRACE, spanId='d'*16, name='aegisops.aidlc.verify',
                       startTimeUnixNano='11', endTimeUnixNano='20', status={'code': 2},
                       attributes=[{'key': 'aegisops.exit_code', 'value': {'intValue': '1'}}])
            scope = {'scope': {'name': 'aegisops.harness'}, 'spans': [raw]}
            service = {'key': 'service.name', 'value': {'stringValue': 'aegisops-harness'}}
            provider.export(sanitize({'resourceSpans': [{'resource': {'attributes': [service]},
                                                         'scopeSpans': [scope]}]}))
            method, path, headers, body = hits[1]
            self.assertEqual((method, path), ('POST', '/otel/v1/traces'))
            self.assertEqual(headers['Langsmith-Project'], 'trial')
            [span] = body['resourceSpans'][0]['scopeSpans'][0]['spans']
            self.assertEqual(span['attributes'], [
                {'key': 'aegisops.exit_code', 'value': {'intValue': '1'}},
                {'key': 'langsmith.metadata.aegisops_trace_id', 'value': {'stringValue': TRACE}},
                {'key': 'langsmith.metadata.aegisops_exit_code', 'value': {'intValue': '1'}}])
            record = {'trace': TRACE, 'outcome': outcome(1)}
            for replacement in [dict(name='foreign'), dict(id=RUN)]:
                fresh = Provider('langsmith', url, 'trial', 'synthetic-secret')
                with mock.patch.dict(resolved, replacement), self.assertRaises(ValueError):
                    self.e.publish(fresh, record, RUN, PROJECT)
                self.assertFalse(any(hit[1] == '/api/v1/feedback' for hit in hits))
            for field, value in [('session_id', RUN), ('parent_run_id', PROJECT), ('id', RUN)]:
                with mock.patch.dict(tier, {field: value}), self.assertRaises(ValueError):
                    self.e.publish(provider, record, RUN, PROJECT)
                self.assertFalse(feedback)
            for _ in range(2):
                self.assertEqual(self.e.publish(provider, record, RUN, PROJECT), 'verified')
            for field, value in [('session_id', None), ('session_id', RUN), ('id', RUN),
                                 ('run_id', PROJECT), ('key', 'other'), ('score', 1), ('score', False)]:
                with mock.patch.dict(stored):
                    if value is None:
                        del stored[field]
                    else:
                        stored[field] = value
                    with self.subTest(field=field), self.assertRaises(ValueError):
                        self.e.publish(provider, record, RUN, PROJECT)
            self.assertEqual([hit[1] for hit in hits if hit[0] == 'POST'],
                             ['/otel/v1/traces', '/api/v1/feedback'])
            self.assertEqual(feedback, dict(id='4539b2ec-96f6-5bae-b3ec-180cb21f401c', score=0,
                                            run_id=RUN, session_id=PROJECT, key='aegisops.verify.passed',
                                            extend_trace_retention=False))
            self.assertEqual(hits[-1][1], score_path)
            for _, _, headers, _ in hits:
                self.assertEqual(headers['x-api-key'], 'synthetic-secret')
                self.assertNotIn('Authorization', headers)

    @mock.patch.dict(os.environ, AEGISOPS_TELEMETRY='1')
    def test_evp_1_missing_tier_report(self):
        from otel_providers import Provider
        p = Provider('langfuse', 'http://127.0.0.1:5000', 'trial', 'key', 'public')
        root = dict(name='aegisops.aidlc.verify', projectId='trial', traceId=TRACE, id='e'*16,
                    level='ERROR', startTime=WHEN,
                    metadata={'attributes.aegisops.command': 'verify', 'attributes.aegisops.exit_code': 1})
        fast_meta = {'attributes.aegisops.exit_code': 0, 'attributes.aegisops.junit.cases': 1,
                     'attributes.aegisops.junit.passed': 1, 'attributes.aegisops.junit.failed': 0,
                     'attributes.aegisops.junit.unreadable': False}
        fast = dict(root, name='aegisops.verify.pinned', id='b'*16, level='DEFAULT',
                    parentObservationId=root['id'], metadata=fast_meta)
        slow = dict(fast, name='aegisops.verify.slow', id='c'*16, level='ERROR',
                    metadata={'attributes.aegisops.exit_code': 1})
        data = dict(outcome(0), exit=1, passes=False, slow_exit=1)
        with mock.patch.object(p, 'request', return_value=(200, {'data': [root, fast, slow]})), \
                mock.patch.object(self.e.Langfuse, 'stored', return_value=True) as get:
            def publish():
                return self.e.publish(p, dict(trace=TRACE, outcome=data))

            with self.assertRaises(ValueError):
                publish()
            get.assert_not_called()
            slow['metadata'].update({'attributes.aegisops.junit.cases': 1, 'attributes.aegisops.junit.passed': 0,
                                     'attributes.aegisops.junit.failed': 1, 'attributes.aegisops.junit.unreadable': False})
            with self.assertRaises(ValueError):
                publish()
            data['junit'].update(cases=2, failed=1)
            with mock.patch.dict(slow, id=fast['id']), self.assertRaises(ValueError):
                publish()
            with mock.patch.dict(slow['metadata'], {'attributes.aegisops.junit.unreadable': True}), \
                    self.assertRaises(ValueError):
                publish()
            self.assertEqual(publish(), 'verified')
