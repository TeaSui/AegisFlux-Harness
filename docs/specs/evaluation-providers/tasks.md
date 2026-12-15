# Tasks

## T1: Outcome mapping
Blocked by: none
Covers: EVP-1
Test: python3 -m unittest discover -s tests -p test_evaluation_providers.py -k evp_1
Files: tools/otel_evaluation.py, tests/test_evaluation_providers.py
- [x] Verify mapping and disabled behavior without network access.

## T2: Bind scores to provider subjects
Blocked by: T1
Covers: EVP-2, EVP-5
Test: python3 -m unittest discover -s tests -p test_evaluation_providers.py -k evp_2 -k evp_5
Files: tools/otel_evaluation.py, tools/otel-evaluate.py, tests/test_evaluation_providers.py
- [ ] Verify both wire contracts against fixtures. Reject unrelated projects or runs.

## T3: Handle uncertain writes
Blocked by: T2
Covers: EVP-3
Test: python3 -m unittest discover -s tests -p test_evaluation_providers.py -k evp_3
Files: tools/otel_evaluation.py, tests/test_evaluation_providers.py
- [ ] No automatic repost. Check deadlines, contention, replay and redaction.

## T4: Check live scores
Blocked by: T3
Covers: EVP-4
Test: python3 tools/otel-evaluate.py --help
Files: docs/telemetry.md, docs/specs/evaluation-providers/runtime-checks.md
- [ ] Read back synthetic pass and failure scores in local Langfuse. Verify replay. Keep LangSmith offline.
