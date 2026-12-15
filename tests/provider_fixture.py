"""Loopback transport fixture with operator-selected replies and request capture."""
import contextlib
import http.server
import json
import threading


@contextlib.contextmanager
def endpoint(reply):
    hits = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def handle_request(self):
            body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
            hits.append((self.command, self.path, self.headers, json.loads(body) if body else None))
            status, payload, headers = reply(*hits[-1])
            self.send_response(status)
            for key, value in headers:
                self.send_header(key, value)
            self.end_headers()
            try:
                self.wfile.write(payload if isinstance(payload, bytes) else json.dumps(payload).encode())
            except OSError:
                pass

        do_GET = do_POST = handle_request

    with http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        try:
            yield 'http://127.0.0.1:%d' % server.server_port, hits
        finally:
            server.shutdown()
            worker.join(2)
