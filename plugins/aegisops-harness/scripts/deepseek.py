#!/usr/bin/env python3
"""Launch AegisOps with DeepSeek for one Claude Code or Codex CLI session."""
import argparse
import json
import os
from pathlib import Path
import sys


PLUGIN = Path(__file__).resolve().parents[1]
CATALOG = PLUGIN / 'codex' / 'deepseek-models.json'
MODELS = ('deepseek-flash', 'deepseek-v4-pro')
REVIEW_MODEL = 'AEGISOPS_DEEPSEEK_REVIEW_MODEL'


def validate(model):
    if model not in MODELS:
        raise ValueError('unsupported DeepSeek model, choose ' + ' or '.join(MODELS))
    if not os.environ.get('DEEPSEEK_API_KEY', '').strip():
        raise ValueError('set DEEPSEEK_API_KEY in the environment before starting DeepSeek')


def codex_options(model):
    """The independent reviewer starts its own CLI and needs the same provider settings."""
    validate(model)
    # Use a dedicated provider ID so this session doesn't pick up a user's deepseek profile.
    return ['--model', model,
            '-c', 'model_provider="aegisops_deepseek"',
            '-c', 'model_providers.aegisops_deepseek={name="DeepSeek",base_url="https://api.deepseek.com/",'
                  'wire_api="responses",env_key="DEEPSEEK_API_KEY"}',
            '-c', 'model_catalog_json=' + json.dumps(str(CATALOG), ensure_ascii=False),
            '-c', 'model_reasoning_effort="high"',
            '-c', 'web_search="disabled"']


def claude_session(env, model, review_model):
    validate(model)
    for name in ('ANTHROPIC_API_KEY', 'ANTHROPIC_CUSTOM_HEADERS', 'CLAUDE_CODE_OAUTH_TOKEN', 'CLAUDE_CODE_USE_BEDROCK',
                 'CLAUDE_CODE_USE_VERTEX', 'CLAUDE_CODE_USE_FOUNDRY'):
        env.pop(name, None)
    # The bundled reviewer names the sonnet alias. Cover both that and inherited subagents.
    env.update(ANTHROPIC_BASE_URL='https://api.deepseek.com/anthropic',
               ANTHROPIC_AUTH_TOKEN=env.pop('DEEPSEEK_API_KEY'),
               ANTHROPIC_MODEL=model + '[1m]',
               ANTHROPIC_DEFAULT_OPUS_MODEL=model + '[1m]',
               ANTHROPIC_DEFAULT_SONNET_MODEL=review_model + '[1m]',
               ANTHROPIC_DEFAULT_HAIKU_MODEL='deepseek-flash',
               CLAUDE_CODE_SUBAGENT_MODEL=review_model,
               CLAUDE_CODE_EFFORT_LEVEL='max',
               CLAUDE_CODE_AUTO_COMPACT_WINDOW='786432')
    return ['claude', '--plugin-dir', str(PLUGIN), '--model', env['ANTHROPIC_MODEL']]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('host', choices=('claude', 'codex'))
    parser.add_argument('--model', choices=MODELS, default=MODELS[0], help='writer (default: %(default)s)')
    parser.add_argument('--review-model', choices=MODELS, help='reviewer (default: same as writer)')
    args = parser.parse_args()
    env = os.environ.copy()
    review_model = args.review_model or args.model
    try:
        if args.host == 'claude':
            command = claude_session(env, args.model, review_model)
        else:
            env['AEGISOPS_HARNESS_PLUGIN_ROOT'] = str(PLUGIN)
            env[REVIEW_MODEL] = review_model
            # Keep the non-secret selector even if shell inheritance filters the API key.
            # A reviewer with no key must stop instead of reverting to the default provider.
            command = ['codex', '--no-daemon', *codex_options(args.model),
                       '-c', f'shell_environment_policy.set.{REVIEW_MODEL}="{review_model}"']
        os.execvpe(command[0], command, env)
    except ValueError as error:
        parser.error(str(error))
    except OSError as error:
        parser.error(f'cannot start {args.host} ({error.strerror}), check the CLI on PATH')


if __name__ == '__main__':
    sys.exit(main())
