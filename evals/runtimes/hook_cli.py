#!/usr/bin/env python3
"""Exercise installed Claude and Codex hooks with scripted responses and a disposable Git repo.

Run from a terminal. Codex prompts for trust in a new temporary home. Review only the
three local plugin handlers, then exit its UI without sending a prompt. No saved login
or trust state is imported. Qoder installation and event replay are tested separately.
"""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

from deepseek_cli import ROOT, messages, responses


class Loopback(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        path = self.path.split('?', 1)[0]
        if path not in ('/responses', '/anthropic/v1/messages'):
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if not body.get('tools'):
            self.send_error(400)
            return
        server = self.server
        inputs = body['input'] if path == '/responses' else body['messages']
        if server.started:
            # Keep only the result of the last synthetic tool call, never the full prompt.
            server.results.append(json.dumps(inputs[-1:]))
        server.started = True
        out = list(responses('done') if path == '/responses' else messages(body['model'], 'done'))
        if server.calls:
            name, args = server.calls.pop(0)
            number = str(len(server.results))
            if path == '/responses':
                item = dict(call_id='call_' + number, name=name)
                if name == 'apply_patch':
                    item.update(type='custom_tool_call', id='ctc_' + number, input=args, status='completed')
                else:
                    item.update(type='function_call', id='fc_' + number, arguments=json.dumps(args))
                out[1]['item'] = item
                out[2]['response']['output'] = [item]
            else:
                out[1]['content_block'] = dict(type='tool_use', id='toolu_' + number, name=name, input={})
                out[2]['delta'] = dict(type='input_json_delta', partial_json=json.dumps(args))
                out[4]['delta']['stop_reason'] = 'tool_use'
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()
        for event in out:
            self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def probe(home, server, host):
    project = home / 'project'
    env = dict(HOME=str(home), CODEX_HOME=str(home / '.codex'), XDG_CONFIG_HOME=str(home / '.config'),
               PATH=os.environ['PATH'], TERM=os.environ.get('TERM', 'xterm-256color'),
               NO_PROXY='localhost,127.0.0.1', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',
               GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    url = f'http://127.0.0.1:{server.server_port}'

    def run(*cmd, cwd=project):
        return subprocess.run(cmd, env=env, cwd=cwd, capture_output=True, text=True, input='',
                              timeout=60, check=True).stdout

    run('git', 'init', '-q', project, cwd=home)
    run('git', 'config', 'user.name', 'Fixture User')
    catalog = home / 'marketplace'
    run(sys.executable, ROOT / 'tools/package-codex.py', catalog)
    plugin = catalog / 'plugins/aegisops-harness'
    config = project / '.aidlc.json'
    original = b'{"schema":1}\n'
    config.write_bytes(original)
    note = project / 'ordinary.txt'
    print(host, run(host, '--version').strip(), flush=True)
    if host == 'codex':
        require(sys.stdin.isatty(), 'Run the Codex probe in a terminal to review the disposable installation.')
        (home / '.codex').mkdir(exist_ok=True)
        name = 'aegisops-harness@aegisops-harness-local'
        run('codex', 'plugin', 'marketplace', 'add', catalog)
        run('codex', 'plugin', 'add', name)
        installed, = (home / '.codex/plugins/cache').glob('aegisops-harness-local/aegisops-harness/*')
        for folder in ('hooks', 'scripts'):
            for path in (plugin / folder).rglob('*'):
                if path.is_file() and path.suffix != '.pyc':
                    require((installed / path.relative_to(plugin)).read_bytes() == path.read_bytes(),
                            'installed hook or script differs from the committed package')
        cmd = ['codex', '--no-daemon', '-c', 'model_provider="fixture"', '-c',
               f'model_providers.fixture={{name="Fixture",base_url="{url}",wire_api="responses"}}',
               '-m', 'deepseek-flash', '-c', 'model_catalog_json=' + json.dumps(str(installed / 'codex/deepseek-models.json'))]
        print('Review the three installed handlers via /hooks in the disposable home, then use /quit.', flush=True)
        subprocess.run([*cmd, '--no-alt-screen'], cwd=project, env=env, check=True)
        cmd += ['exec', '--sandbox', 'workspace-write', '--json']
        allow = [('apply_patch', '*** Begin Patch\n*** Add File: ordinary.txt\n+ok\n*** End Patch')]
        deny = [('apply_patch', '*** Begin Patch\n*** Update File: .aidlc.json\n@@\n-{"schema":1}\n+{"schema":2}\n*** End Patch')]
    else:
        env.update(ANTHROPIC_BASE_URL=url + '/anthropic', ANTHROPIC_AUTH_TOKEN='fixture-only')
        cmd = ['claude', '--plugin-dir', plugin, '--model', 'claude-sonnet-4-6', '-p',
               '--allowedTools', 'Read,Write,Edit', '--max-turns', '4', '--']
        allow = [('Write', dict(file_path=str(note), content='ok'))]
        deny = [('Read', dict(file_path=str(config))),
                ('Edit', dict(file_path=str(config), old_string='"schema":1', new_string='"schema":2'))]

    def turn(calls, prompt='Exercise the disposable hook fixture.'):
        server.calls, server.results, server.started = list(calls), [], False
        run(*cmd, prompt)
        require(len(server.results) == len(calls), f'{host}: incomplete scripted turn')
        return server.results

    results = turn(deny)
    require('config-guard:' in results[-1] and config.read_bytes() == original, f'{host}: missing config denial')
    turn(allow)
    require(note.read_text().strip() == 'ok', f'{host}: allowed edit failed')
    print(f'PASS {host} denied a pinned config edit and allowed an ordinary file', flush=True)
    if host == 'codex':
        folder = project / 'docs/specs/fixture'
        folder.mkdir(parents=True)
        readme = folder / 'README.md'
        readme.write_text('---\nstatus: proposed\nkey: XYZ\n---\n')
        (folder / 'spec.md').write_text('# Disposable fixture\n')
        call = ('exec_command', {'cmd': f'python3 "{installed}/scripts/aidlc.py" approve fixture'})
        require('approve-guard:' in turn([call])[0] and 'approved_by' not in readme.read_text(),
                'missing denial for unrequested approval')
        first, replay = turn([call, call], '$approve fixture')
        require('OK approved_by:' in first and 'approved_by: Fixture User' in readme.read_text()
                and 'approve-guard:' in replay, 'expected exactly one matching approval')
        print('PASS codex rejected missing intent, consumed one fixture approval and denied replay')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', choices=['claude', 'codex'])
    host = parser.parse_args().host
    for client in [host] if host else ['claude', 'codex']:
        with tempfile.TemporaryDirectory(prefix='aegisops-hook-') as tmp, HTTPServer(('127.0.0.1', 0), Loopback) as server:
            server.started = False
            server.calls, server.results = [], []
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                probe(Path(tmp).resolve(), server, client)
            finally:
                server.shutdown()
                thread.join()


if __name__ == '__main__':
    main()
