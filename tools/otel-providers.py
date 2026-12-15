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
    parser.add_argument('providers', nargs='+', choices=ORIGINS)
    args = parser.parse_args()
    targets = [Provider.configured(name) for name in args.providers]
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
