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
        for bad in (dict(outcome(1), command_exit=124), dict(outcome(1), slow_exit=124),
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
        record = {'trace':TRACE,'outcome':outcome(1)}
        with mock.patch.object(self.e.Langfuse,'stored',return_value=True), \
                mock.patch.object(p,'request') as get:
            for children in ([],[dict(child,parentObservationId='a'*16)], [dict(child,traceId='b'*32)],
                             [child,child], [dict(child,metadata={'attributes.aegisops.exit_code':124})]):
                get.return_value=200,{'data':[root]+children}
                with self.assertRaises(ValueError):
                    self.e.publish(p,record)
            get.return_value=200,{'data':[root,child]}
            self.assertEqual(self.e.publish(p,record),'verified')
