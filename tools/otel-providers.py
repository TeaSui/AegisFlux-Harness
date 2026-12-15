#!/usr/bin/env python3
"""Start a private Collector for selected projects. Supply credentials to this process only."""
import argparse
import shutil
import sys

from otel_providers import Provider, ORIGINS, collector


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collector', default='otelcol-contrib')
    parser.add_argument('--port', type=int, default=4318)
    parser.add_argument('--check-trace', help='read back a stored verification instead of starting the Collector')
    parser.add_argument('--run', help='LangSmith run UUID')
    parser.add_argument('--project-id', help='LangSmith project UUID')
    parser.add_argument('providers', nargs='+', choices=ORIGINS)
    args = parser.parse_args()
    targets = [Provider.configured(name) for name in args.providers]
    if args.check_trace:
        for target in targets:
            code, _ = target.lookup(args.check_trace, args.run, args.project_id)
            print(target.name, 'confirmed verification exit', code)
        return
    with collector(shutil.which(args.collector), targets, args.port) as process:
        print('Collector listening on loopback', flush=True)
        process.wait()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        sys.exit('Provider configuration or Collector failed')
