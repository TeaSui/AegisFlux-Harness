"""SLM-1..SLM-5: what a user, a hook or a gate can observe is recorded from the unmodified base and replayed after a
deletion. A recording is JSON under tests/golden/slim/. Re-record only on a base that is known good:
SLIM_RECORD=1 python3 -m unittest tests.test_slim_golden. Run: python3 -m unittest tests.test_slim_golden -v
"""
import ast
import hashlib
import json
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_aidlc import ENV, aidlc  # noqa: E402
from test_proof import ConfigCase  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN = ROOT / 'plugins' / 'aegisops-harness'
HOOKS = PLUGIN / 'hooks'
GOLDEN = pathlib.Path(__file__).resolve().parent / 'golden' / 'slim'
RECORD = os.environ.get('SLIM_RECORD') == '1'
THIS = 'test_slim_golden.py'


def compare(testcase, name, data):
    """Record `data` (RECORD=1) or require it to equal the recording."""
    text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + '\n'
    path = GOLDEN / (name + '.json')
    if RECORD:
        GOLDEN.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return
    testcase.assertTrue(path.exists(), f'no recording {path.name}: record it on the base with SLIM_RECORD=1')
    recorded = json.loads(path.read_text(encoding='utf-8'))
    now = json.loads(text)
    changed = sorted(k for k in set(recorded) | set(now) if recorded.get(k) != now.get(k))
    testcase.assertEqual(changed, [], 'behavior differs from the recording for: ' + ', '.join(changed[:10]))


class Golden(ConfigCase):
    """A repository per scenario, every path and date in its output normalized."""

    def setUp(self):
        super().setUp()
        # `aidlc ci` takes its base, branch and summary file from the CI provider's variables: a recording made on a
        # developer machine must not depend on whether the replay runs in CI
        for name in [n for n in os.environ if n.startswith(('GITHUB_', 'BITBUCKET_', 'AIDLC_')) and n != 'AIDLC_GH'
                     or n in ('CI', 'GIT_DIR', 'GIT_WORK_TREE')]:
            del os.environ[name]

    def norm(self, text):
        text = str(text)
        for real, label in ((self.base.resolve(), '<TMP>'), (self.base, '<TMP>'), (PLUGIN, '<PLUGIN>'), (ROOT, '<ROOT>')):
            text = text.replace(str(real), label).replace('/private' + str(real), label)
        text = re.sub(r'/private(?=<TMP>)', '', text)
        text = re.sub(r'\d{4}-\d{2}-\d{2}', '<DATE>', text)
        text = re.sub(r'\b[0-9a-f]{12,40}\b', '<SHA>', text)
        text = re.sub(r'tmp[a-z0-9_]{6,}', 'tmp<ID>', text)
        text = re.sub(r'\d+(\.\d+)? ?s\b', '<SECS>', text)
        return text

    def tree(self):
        """{relative path: hash of its normalized text} for the working tree, minus .git."""
        found = {}
        for path in sorted(self.repo.rglob('*')):
            rel = path.relative_to(self.repo)
            if '.git' in rel.parts or not path.is_file() or '__pycache__' in rel.parts:
                continue
            body = self.norm(path.read_bytes().decode('utf-8', 'replace'))
            found[rel.as_posix()] = hashlib.sha1(body.encode()).hexdigest()[:10]
        return found

    def reset(self):
        subprocess.run(['git', 'reset', '-q', '--hard'], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(['git', 'clean', '-fdxq'], cwd=self.repo, check=True, capture_output=True)

    def run_cli(self, argv):
        before = self.tree()
        code, out, err = self.cli(*argv)
        after = self.tree()
        files = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
        return {'argv': list(argv), 'code': code, 'out': self.norm(out), 'err': self.norm(err), 'files': files}

    # stage fixtures: the same builders the suite uses ---------------------------------------------------------
    def stage(self, name):
        if name == 'none':
            return
        if name == 'proposed':
            self.readme(status='proposed', approved_by=None, plan_approved_by=None)
            self.spec_file('spec.md', '# SPEC: refunds\n\n## Goal\nx\n')
        elif name == 'specified':
            self.specified_ready(status='specified', plan_approved_by=None)
        elif name == 'planned':
            self.config_on_main()
            self.planned_ready()
            self.readme(status='planned')
        elif name == 'executing':
            self.config_on_main()
            self.ready()
        elif name == 'verified':
            self.config_on_main()
            self.ready()
            self.advance_verified()
        self.git('add', '-A')
        self.git('commit', '-q', '--allow-empty', '-m', 'fixture')


class CliGolden(Golden):
    STAGES = ('none', 'proposed', 'specified', 'planned', 'executing', 'verified')
    GATES = ('specified', 'planned', 'executing', 'verified', 'integrated', 'learned')

    def commands(self, stage):
        spec = 'refunds'
        base = [['status'], ['status', '--json'], ['check', spec], ['check', spec, '--json'], ['next', spec],
                ['advance', spec, 'proposed', '--back', '--reason', 'r'], ['approve', spec], ['approve', spec, '--plan'],
                ['verify', spec], ['verify', spec, '--json'], ['ci', '--base', 'main', '--require', 'none'],
                ['ci', '--base', 'main'], ['ci', '--base', 'main', '--json']]
        base += [['check', spec, '--to', gate] for gate in self.GATES]
        base += [['advance', spec, gate] for gate in self.GATES]
        return base

    def test_slm_2_cli_matches_recording(self):
        recorded = {}
        for stage in self.STAGES:
            self.setUp()
            self.stage(stage)
            for argv in self.commands(stage):
                recorded[f'{stage}: {" ".join(argv)}'] = self.run_cli(argv)
                self.reset()
        # help of every command, parse errors, and the commands that write a new file
        self.setUp()
        parser = aidlc.build_parser()
        names = sorted(next(a for a in parser._actions if a.dest == 'command').choices)
        # argparse words its help and its errors differently from one Python to the next (CI runs 3.9 and 3.12): only
        # the options a help page names, and the exit code, are recorded
        for argv in [['--help']] + [[name, '--help'] for name in names] + [['nope'], ['check'], ['advance', 'x', 'nope']]:
            try:
                got = self.run_cli(argv)
            except SystemExit as stop:
                got = {'code': stop.code, 'out': '', 'err': '', 'files': []}
            recorded['help: ' + ' '.join(argv)] = {
                'code': got['code'], 'options': sorted(set(re.findall(r'--[A-Za-z][\w-]*', got['out']))),
                'names': sorted(set(w for w in names if re.search(r'\b' + w + r'\b', got['out']))), 'files': got['files']}
        for argv in (['init', 'brand-new', '--key', 'BNW'], ['init', 'refunds', '--key', 'RFD'], ['rules', 'init'],
                     ['rules', 'sync']):
            recorded['write: ' + ' '.join(argv)] = self.run_cli(argv)
            self.reset()
        with mock.patch('shutil.which', return_value=None):
            for stack in ('java', 'node', 'go', 'rust', 'php', 'python'):
                recorded[f'config: --stack {stack}'] = self.run_cli(['config', 'init', '--stack', stack, '--json'])
                self.reset()
            recorded['config: flags'] = self.run_cli(['config', 'init', '--cmd', 'true', '--junit', 'none — x'])
            self.reset()
            recorded['config: nothing to read'] = self.run_cli(['config', 'init'])
            self.reset()
            self.write('build.gradle', "plugins { id 'java' }\ntask cucumber(type: Test) {}\n")
            self.commit('gradle')
            recorded['config: gradle no-install'] = self.run_cli(['config', 'init', '--no-install'])
            self.reset()
            self.setUp()  # a fresh repository: a build.gradle left over would send `config init` to the installer
            self.write('package.json', '{}')
            self.commit('node')
            recorded['config: node auto'] = self.run_cli(['config', 'init'])
            self.reset()
        compare(self, 'cli', recorded)

    def test_slm_4_gates_match_recording(self):
        """The verdict of every gate on every stage fixture, as the Python API the hooks use sees it."""
        recorded = {}
        for stage in self.STAGES[1:]:
            self.setUp()
            self.stage(stage)
            spec = self.spec
            for gate in self.GATES:
                findings = aidlc.check(spec, gate)
                recorded[f'{stage}: check {gate}'] = [[level, self.norm(message)] for level, message in findings]
            recorded[f'{stage}: stage'] = aidlc.stage(spec)
            recorded[f'{stage}: status'] = json.loads(self.norm(json.dumps(aidlc.status(self.repo), default=str)))
        compare(self, 'gates', recorded)


class HookGolden(Golden):
    def setUp(self):
        super().setUp()
        self.bin = self.base / 'bin'
        self.bin.mkdir()
        fake = self.bin / 'gitleaks'  # one scanner on every machine: it flags the text SECRETMARK
        fake.write_text('#!/bin/sh\nif grep -rq SECRETMARK . 2>/dev/null; then echo leak >&2; exit 1; fi\nexit 0\n')
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)

    def run_hook(self, hook, payload):
        env = {**os.environ, **ENV, 'PATH': f'{self.bin}{os.pathsep}{os.environ["PATH"]}',
               'CLAUDE_PLUGIN_ROOT': str(PLUGIN)}
        raw = payload if isinstance(payload, str) else json.dumps(payload)
        done = subprocess.run([sys.executable, str(HOOKS / hook)], input=raw, capture_output=True, text=True, cwd=self.repo,
                              env=env, timeout=120)
        return {'code': done.returncode, 'out': self.norm(done.stdout), 'err': self.norm(done.stderr)}

    def bash(self, command):
        return {'tool_name': 'Bash', 'tool_input': {'command': command}, 'cwd': str(self.repo)}

    def edit(self, tool, rel):
        return {'tool_name': tool, 'tool_input': {'file_path': str(self.repo / rel), 'old_string': 'a', 'new_string': 'b',
                                                   'content': 'c'}, 'cwd': str(self.repo)}

    def test_slm_3_hooks_match_recording(self):
        recorded = {}
        commands = ['git commit -m x', 'git -C . commit -m x', '/usr/bin/git push', 'git -c user.name=a commit -m x',
                    'save() { git commit -m x; }; save', 'find . -name "*.txt" -exec git commit -m x {} \\;',
                    'bash -c "git commit -m x"', 'echo "git commit"', 'git status', 'git stash push', 'ls',
                    'git push origin HEAD', 'gh pr merge 1', 'gh pr merge 1 --auto', 'gh api -X PUT repos/o/r/pulls/1/merge',
                    'gh pr create --title t', 'python3 aidlc.py approve refunds', 'aidlc approve refunds --plan',
                    'aidlc approve refunds --delegated', 'cd x && aidlc approve refunds', 'echo hi | aidlc approve refunds']
        for stage in ('none', 'proposed', 'executing', 'verified'):
            self.setUp()
            self.stage(stage)
            self.write('clean.txt', 'ok\n')
            self.git('add', '-A')
            for command in commands:
                for hook in ('security-gate.py', 'integrate-gate.py'):
                    recorded[f'{stage}: {hook}: {command}'] = self.run_hook(hook, self.bash(command))
            self.write('leak.txt', 'SECRETMARK\n')
            self.git('add', '-A')
            for command in ('git commit -m x', 'git push', 'git -C . commit -m x'):
                recorded[f'{stage}: leak: security-gate.py: {command}'] = self.run_hook('security-gate.py', self.bash(command))
            self.git('reset', '-q', 'leak.txt')
            for tool in ('Edit', 'Write', 'MultiEdit'):
                for rel in ('docs/specs/refunds/spec.md', 'docs/specs/refunds/plan.md', '.aidlc.json', 'src/app.py',
                            'docs/specs/other/spec.md'):
                    for hook in ('spec-guard.py', 'config-guard.py'):
                        recorded[f'{stage}: {hook}: {tool} {rel}'] = self.run_hook(hook, self.edit(tool, rel))
            for hook in ('spec-guard.py', 'config-guard.py', 'security-gate.py', 'integrate-gate.py'):
                recorded[f'{stage}: {hook}: bad json'] = self.run_hook(hook, 'nope')
                recorded[f'{stage}: {hook}: other tool'] = self.run_hook(hook, {'tool_name': 'Read', 'tool_input': {}})
            for tool in ('mcp__github__merge_pull_request', 'mcp__github__create_pull_request',
                         'mcp__github__enable_pr_auto_merge'):
                recorded[f'{stage}: integrate-gate.py: {tool}'] = self.run_hook(
                    'integrate-gate.py', {'tool_name': tool, 'tool_input': {'pullNumber': 1}, 'cwd': str(self.repo)})
            recorded[f'{stage}: integrate-gate.py: Skill approve'] = self.run_hook(
                'integrate-gate.py', {'tool_name': 'Skill', 'tool_input': {'skill': 'aegisops-harness:approve',
                                                                           'args': 'refunds'}, 'cwd': str(self.repo)})
            self.reset()
        compare(self, 'hooks', recorded)


class SurfaceGolden(unittest.TestCase):
    def test_slm_5_public_surface_unchanged(self):
        parser = aidlc.build_parser()
        sub = next(a for a in parser._actions if a.dest == 'command')
        surface = {}
        for name, command in sub.choices.items():
            surface['command ' + name] = [
                [list(a.option_strings), a.dest, repr(a.default), sorted(map(str, a.choices or [])), bool(a.required)]
                for a in command._actions if a.dest != 'help']
        hooks = json.loads((HOOKS / 'hooks.json').read_text())
        surface['hooks.json'] = hooks
        surface['files'] = sorted(p.relative_to(PLUGIN).as_posix() for p in PLUGIN.rglob('*')
                                  if p.is_file() and '__pycache__' not in p.parts)
        surface['skills'] = sorted(p.parent.name for p in (PLUGIN / 'skills').glob('*/SKILL.md'))
        surface['agents'] = sorted(p.stem for p in (PLUGIN / 'agents').glob('*.md'))
        surface['plugin.json keys'] = sorted(json.loads((PLUGIN / '.claude-plugin' / 'plugin.json').read_text()))
        sample, findings = aidlc.parse_config(json.dumps({
            'schema': 1, 'verify': {'tiers': {'fast': {'cmd': 'true', 'junit': 'a/*.xml'}, 'slow': {'cmd': 'true', 'junit': 'none — x'}},
                                    'layers': {'unit': 'u'}, 'guardrails': {'lint': 'none — x', 'secrets': 'none — x',
                                                                           'mutation': 'none — x'}}, 'ci': 'none — x'}), 'sample')
        surface['config fields'] = sorted(sample)
        surface['config findings'] = [list(f) for f in findings]
        compare(self, 'surface', surface)


def test_names():
    """Every test function of every test module but this one: 'file::Class.test'."""
    names = []
    for path in sorted(pathlib.Path(__file__).resolve().parent.glob('test_*.py')):
        if path.name == THIS:
            continue
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                names += [f'{path.name}::{node.name}.{f.name}' for f in node.body
                          if isinstance(f, ast.FunctionDef) and f.name.startswith('test')]
            elif isinstance(node, ast.FunctionDef) and node.name.startswith('test'):
                names.append(f'{path.name}::{node.name}')
    return names


class SuiteNames(unittest.TestCase):
    def test_slm_1_existing_suite_names_are_all_still_present(self):
        path = GOLDEN / 'tests.json'
        if RECORD:
            GOLDEN.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(test_names(), indent=1) + '\n', encoding='utf-8')
            return
        self.assertTrue(path.exists(), 'no recording tests.json: record it on the base with SLIM_RECORD=1')
        missing = sorted(set(json.loads(path.read_text(encoding='utf-8'))) - set(test_names()))
        self.assertEqual(missing, [], 'a test of the base is missing: ' + ', '.join(missing[:10]))


if __name__ == '__main__':
    unittest.main()
