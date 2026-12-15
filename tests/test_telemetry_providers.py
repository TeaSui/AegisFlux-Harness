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

    def test_tpr_1_restricted_transport(self):
        import http.server
        import threading
        hits = []

        class Handler(http.server.BaseHTTPRequestHandler):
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
                    p = self.p.Provider(name, 'http://127.0.0.1:%s' % server.server_port, 'project','secret','public')
                    self.assertTrue(hasattr(p,'export'))
                    with self.assertRaises(ValueError):
                        p.export({})
            finally:
                server.shutdown()
        self.assertEqual([h[0] for h in hits], ['/api/public/otel/v1/traces', '/otel/v1/traces'])
        self.assertNotIn('x-api-key', hits[0][1])
        self.assertNotIn('Authorization', hits[1][1])
        self.assertEqual(hits[1][1]['Langsmith-Project'], 'project')
