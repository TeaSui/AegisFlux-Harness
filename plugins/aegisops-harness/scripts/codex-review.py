#!/usr/bin/env python3
"""Run the lifecycle reviewer in a fresh Codex process with a read-only sandbox."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


PLUGIN = Path(__file__).resolve().parents[1]
SLUG = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
VERDICT = re.compile(r'^Verdict: (APPROVE|REQUEST_CHANGES)\s*$', re.M)


def run(repo, spec, base, round_number, timeout=900, executable='codex', mode='review'):
    if not SLUG.fullmatch(spec):
        return 2, 'codex-review: spec must be a kebab-case slug'
    repo = Path(repo).resolve()
    if not (repo / '.git').exists() and not subprocess.run(['git', 'rev-parse', '--git-dir'], cwd=repo,
                                                           capture_output=True).returncode == 0:
        return 2, 'codex-review: repository is not a git checkout'
    spec_dir = repo / 'docs' / 'specs' / spec
    if not (spec_dir / 'spec.md').is_file():
        return 2, f'codex-review: missing {spec_dir.relative_to(repo)}/spec.md'
    reviewer = (PLUGIN / 'agents' / 'code-reviewer.md').read_text(encoding='utf-8')
    if mode == 'readiness':
        reviewer += '\n\n' + (PLUGIN / 'references' / 'readiness-review.md').read_text(encoding='utf-8')
    prompt = (f'You are the independent AegisOps-Harness lifecycle reviewer in {mode} mode. This is round {round_number}. '
              'You did not implement the change. Do not modify files or run mutating commands. Read the spec, plan, '
              'tasks, current AGENTS.md, and this review contract, then inspect the diff and relevant source/tests. '
              'Use the exact output checklist and verdict format in the review contract. Every pass must cite evidence. '
              'Report REQUEST_CHANGES if any required review evidence is missing.\n\n'
              f'Repository: {repo}\nSpec: docs/specs/{spec}/\nDiff: git diff {base}...HEAD\n\n'
              f'## Review contract\n{reviewer}\n')
    with tempfile.TemporaryDirectory(prefix='aegisops-codex-review-') as temp:
        last_message = Path(temp) / 'review.txt'
        options = []
        model = os.environ.get('AEGISOPS_DEEPSEEK_REVIEW_MODEL')
        if model is not None:
            from deepseek import codex_options
            try:
                options = codex_options(model)
            except ValueError as error:
                return 2, f'codex-review: {error}'
        command = [executable, 'exec', *options, '--sandbox', 'read-only', '--ephemeral', '--cd', str(repo),
                   '--output-last-message', str(last_message), prompt]
        try:
            result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout,
                                    env=dict(os.environ, AEGISOPS_REVIEW_MODE='read-only'))
        except FileNotFoundError:
            return 2, 'codex-review: Codex CLI is unavailable; verification cannot pass without a reviewer'
        except subprocess.TimeoutExpired:
            return 2, f'codex-review: reviewer timed out after {timeout}s'
        if result.returncode:
            return 2, f'codex-review: reviewer failed with exit {result.returncode}'
        try:
            report = last_message.read_text(encoding='utf-8')
        except OSError:
            return 2, 'codex-review: reviewer returned no final report'
        if model is not None and os.environ['DEEPSEEK_API_KEY'] in report:
            return 2, 'codex-review: refusing to print a report containing the provider key'
        valid = VERDICT.search(report) if mode == 'review' else re.search(r'^Verdict: (READY|NOT_READY)\s*$', report, re.M)
        if not valid:
            expected = 'APPROVE|REQUEST_CHANGES' if mode == 'review' else 'READY|NOT_READY'
            return 2, f'codex-review: report is missing an exact Verdict: {expected} line'
        return 0, report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec', help='spec slug under docs/specs/')
    parser.add_argument('--repo', default='.', help='target git repository')
    parser.add_argument('--base', default='origin/main', help='diff base ref')
    parser.add_argument('--round', type=int, choices=(1, 2), default=1)
    parser.add_argument('--mode', choices=('review', 'readiness'), default='review')
    parser.add_argument('--timeout', type=int, default=900)
    parser.add_argument('--codex', default='codex', help='Codex CLI executable')
    args = parser.parse_args(argv)
    code, output = run(args.repo, args.spec, args.base, args.round, args.timeout, args.codex, args.mode)
    print(output, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == '__main__':
    sys.exit(main())
