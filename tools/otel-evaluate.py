#!/usr/bin/env python3
"""Publish one confirmed verification score. Reads a bounded JSON object from stdin."""
import argparse
import os
import sys

from otel_evaluation import ADAPTERS, publish
from otel_providers import Provider, Rejected, decode, require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('provider', choices=ADAPTERS)
    parser.add_argument('--run', help='LangSmith run UUID')
    parser.add_argument('--project-id', help='LangSmith project UUID')
    args = parser.parse_args()
    if os.environ.get('AEGISOPS_TELEMETRY') != '1':
        print('skipped')
        return 1
    try:
        data = sys.stdin.buffer.read(524289)
        require(len(data) <= 524288)
        result = publish(Provider.configured(args.provider), decode(data), args.run, args.project_id)
    except Rejected:
        result = 'rejected'
    except Exception:
        result = 'unconfirmed'
    print(result)
    return 0 if result == 'verified' else 1


if __name__ == '__main__':
    sys.exit(main())
