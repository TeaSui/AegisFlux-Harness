"""Contracts for explicitly selected telemetry destinations."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue((ROOT / 'tools/otel_providers.py').is_file(), 'provider module missing')
        import otel_providers as providers
        self.p = providers

    def test_tpr_1_routing(self):
        for selected in (['langfuse'], ['langsmith'], ['langfuse', 'langsmith']):
            config = self.p.routes(selected, 4318, 4319)
            data = json.dumps(config)
            self.assertIn('127.0.0.1:4318', data)
            self.assertNotIn('0.0.0.0', data)
            self.assertNotIn('API_KEY', data)
            self.assertIn('env:AEGISOPS_ROUTE', data)
            self.assertEqual(len(config['exporters']), len(selected))
            for name in ['langsmith','langfuse']:
                self.assertEqual('http://127.0.0.1:4319/' + name in data, name in selected)
        for invalid in ([], ['other'], ['langsmith'] * 2):
            with self.assertRaises(ValueError):
                self.p.routes(invalid, 4318, 4319)
        for url in ('http://example.org', 'https://example.org', 'http://127.0.0.1:0',
                    'http://127.0.0.1:5000@host', 'https://cloud.langfuse.com/other'):
            with self.assertRaises(ValueError):
                self.p.Provider('langfuse', url, 'project', 'opaque', 'public')

    def test_tpr_1_strip_untrusted_fields(self):
        self.assertTrue(hasattr(self.p,'sanitize'))
        span = {'traceId': 'a'*32, 'spanId': 'b'*16, 'name': 'aegisops.agent',
                'startTimeUnixNano': '11', 'endTimeUnixNano': '29',
                'attributes': [{'key': 'aegisops.runtime', 'value': {'stringValue': 'codex'}},
                               {'key': 'prompt', 'value': {'stringValue': 'private'}}],
                'status': {'code': 1, 'message': 'private'}, 'events': ['private'], 'links': ['private']}
        scope = {'scope': {'name': 'aegisops.harness', 'version': 'private'}, 'spans': [span]}
        resource = {'attributes': [{'key': 'service.name','value': {'stringValue': 'aegisops-harness'}}]}
        data = {'resourceSpans': [{'resource':resource,'scopeSpans':[scope]}]}
        clean = self.p.sanitize(data)
        self.assertNotIn('private', json.dumps(clean))
        self.assertIn('codex', json.dumps(clean))
        span['attributes'][0]['value']['stringValue'] = 'private'
        with self.assertRaises(ValueError):
            self.p.sanitize(data)
        span['name'] = 'private'
        with self.assertRaises(ValueError):
            self.p.sanitize(data)

    def test_tpr_1_session_id_allowlist(self):
        session = 'a' * 32
        item = {'key': 'session.id', 'value': {'stringValue': session}}
        self.assertEqual(self.p._fields([item]), [item])
        for value in ('private', '0' * 32, 'A' * 32, 'a' * 31, 'a' * 33, 123):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.p._fields([{'key': 'session.id', 'value': {'stringValue': value}}])
        with self.assertRaises(ValueError):
            self.p._fields([item, item])

    def test_tpr_1_restricted_transport(self):
        import http.server
        import threading
        hits = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == '/api/public/projects':
                    payload = {'data': [{'id': 'trial'}]}
                elif self.path == '/api/v1/sessions?name=trial&limit=2':
                    payload = [{'name': 'trial', 'id': 'de1dfeca-1655-49e7-91a0-966a42c49f1e'}]
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(payload).encode())

            def do_POST(self):
                hits.append((self.path, self.headers))
                self.rfile.read(int(self.headers['Content-Length']))
                self.send_response(307 if len(hits) == 1 else 308)
                self.send_header('Location', '/private')
                self.end_headers()

            def log_message(self, *args):
                pass

        with http.server.HTTPServer(('127.0.0.1',0), Handler) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                for name in ('langfuse','langsmith'):
                    p = self.p.Provider(name, 'http://127.0.0.1:%s' % server.server_port, 'trial','secret','public')
                    self.assertTrue(hasattr(p,'export'))
                    with self.assertRaises(ValueError):
                        p.export({})
            finally:
                server.shutdown()
        self.assertEqual([h[0] for h in hits], ['/api/public/otel/v1/traces', '/otel/v1/traces'])
        self.assertNotIn('x-api-key', hits[0][1])
        self.assertNotIn('Authorization', hits[1][1])
        self.assertEqual(hits[1][1]['Langsmith-Project'], 'trial')

    def test_tpr_3_readback(self):
        from unittest import mock
        trace = 'c'*32
        row = dict(name='aegisops.aidlc.verify', projectId='trial', traceId=trace,
                   startTime='2026-12-15T04:38:55.728Z', level='DEFAULT',
                   metadata={'attributes.aegisops.exit_code': 0, 'attributes.aegisops.command':'verify'})
        p = self.p.Provider('langfuse','http://127.0.0.1:5000','trial','test','public')
        self.assertTrue(hasattr(p,'lookup'))
        with mock.patch.object(p,'request',return_value=(200,{'data':[row]})) as get:
            self.assertEqual(p.lookup(trace), (0, row['startTime']))
            self.assertIn('traceId=' + trace,get.call_args.args[0])
            for rows in ([], [row,row], [dict(row,projectId='other')], [dict(row, traceId='a'*32)],
                         [dict(row,level='ERROR')], [dict(row,metadata={})]):
                get.return_value=(200,{'data':rows})
                with self.assertRaises(ValueError):
                    p.lookup(trace)
            with self.assertRaises(ValueError):
                p.lookup('private?query')
        with self.assertRaises(ValueError):
            self.p._bounded('langfuse', lambda: __import__('time').sleep(0.2),0.01)

    def test_tpr_5_langsmith(self):
        from unittest import mock
        run = '526850c1-ea34-4d61-b49e-a005b46229b4'
        project = 'de1dfeca-1655-49e7-91a0-966a42c49f1e'
        p = self.p.Provider('langsmith','http://127.0.0.1:5000','trial','test')
        row = dict(name='aegisops.aidlc.verify',session_id=project,id=run,start_time='2026-12-15T04:38:55Z',
                   extra={'metadata':{'aegisops_trace_id':'a'*32,'aegisops_exit_code':1}})
        self.assertTrue(hasattr(p,'lookup'))
        def read(path):
            if path == '/api/v1/sessions?name=trial&limit=2':
                return 200,[dict(name='trial',id=project)]
            return 200,row

        with mock.patch.object(p,'request',side_effect=read) as get:
            self.assertEqual(p.lookup('a'*32,run,project),(1,row['start_time']))
            self.assertEqual(get.call_args.args[0],'/api/v1/runs/'+run)
            for args in [('b'*32,run,project), ('a'*32,project,project),('a'*32,run,run)]:
                with self.assertRaises(ValueError):
                    p.lookup(*args)

    def test_tpr_1_project_before_export(self):
        from unittest import mock
        for name in ('langsmith', 'langfuse'):
            p = self.p.Provider(name, 'http://127.0.0.1:5000','expected','test','public')
            with mock.patch.object(p, 'request', return_value=(200, {'data': [{'id': 'other'}]})) as call:
                with self.assertRaises(ValueError):
                    p.export({})
                self.assertFalse(any(len(c.args) > 1 for c in call.call_args_list))

    def test_tpr_3_wrong_project_name(self):
        from unittest import mock
        p = self.p.Provider('langsmith','http://127.0.0.1:5000','expected','test')
        run = '526850c1-ea34-4d61-b49e-a7bbfdbf33c0'
        project = 'de1dfeca-1655-49e7-91a0-966a42c49f1e'
        row = dict(name='aegisops.aidlc.verify',session_id=project,id=run,start_time='2026-12-15T04:38:55Z',
                   extra={'metadata':{'aegisops_trace_id':'a'*32,'aegisops_exit_code':1}})
        with mock.patch.object(p,'request',return_value=(200,row)):
            with self.assertRaises(ValueError):
                p.lookup('a'*32,run,project)


    def test_tpr_3_destination_capacity_is_independent(self):
        import threading
        from unittest import mock
        first = self.p.Provider('langfuse', 'http://127.0.0.1:5000','test','key','public')
        second = self.p.Provider('langsmith','http://127.0.0.1:5001','trial','key')
        blocked = threading.Event()
        ready = mock.MagicMock()
        ready.status = 200
        ready.read.return_value = b'{}'
        ready.getheaders.return_value = []
        slow = mock.MagicMock()
        slow.request.side_effect = lambda *a: blocked.wait(3)
        healthy = mock.MagicMock()
        healthy.getresponse.return_value.__enter__.return_value = ready
        with mock.patch.object(self.p.http.client, 'HTTPConnection',
                               side_effect=lambda host, port, timeout: slow if port == 5000 else healthy):
            try:
                for i in range(8):
                    with self.assertRaises(ValueError):
                        first.request('/test', timeout=0.02)
                try:
                    other = second.request('/test')
                except ValueError:
                    self.fail('a failed destination used all the healthy provider slots')
                self.assertEqual(other,(200,{}))
            finally:
                blocked.set()

    def test_tpr_3_sanitized_timestamp_failure(self):
        from unittest import mock
        row = {'traceId':'a'*32,'projectId':'trial','name':'aegisops.aidlc.verify','level':'DEFAULT',
               'startTime':'private-sentinel',
               'metadata':{'attributes.aegisops.command':'verify','attributes.aegisops.exit_code':0}}
        p = self.p.Provider('langfuse','http://127.0.0.1:5000','trial','key','public')
        with mock.patch.object(p,'request',return_value=(200,{'data':[row]})):
            with self.assertRaises(ValueError) as failure:
                p.lookup('a'*32)
            self.assertNotIn('private-sentinel',str(failure.exception))
