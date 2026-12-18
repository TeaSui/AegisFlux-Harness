## T1: Launch the host with DeepSeek
Blocked by: none
Covers: DSK-1, DSK-2
- [x] Both hosts receive the intended endpoint and model without a key in arguments or a settings file change.
Test: python3 -m unittest discover -s tests -p test_deepseek.py -k LaunchTest
Files: tools/package-codex.py, plugins/aegisops-harness/scripts/deepseek.py, plugins/aegisops-harness/codex/deepseek-models.json, tests/test_deepseek.py

## T2: Route the independent reviewer and handle errors
Blocked by: T1
Covers: DSK-3, DSK-4
- [x] Readiness, code review and spec-free fixes use the requested model and reject incomplete or contradictory reports.
- [x] A failed launch or review cannot silently switch providers or print a key.
Test: python3 -m unittest discover -s tests -p test_deepseek.py -k ReviewTest
Files: plugins/aegisops-harness/scripts/codex-review.py, tests/test_deepseek.py, DEEPSEEK.md, README.md, CODEX.md
