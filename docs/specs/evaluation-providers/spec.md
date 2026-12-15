# SPEC: Evaluation score providers

## Goal
Publish a deterministic AIDLC verification outcome to a confirmed trace or run and independently verify the stored score through a common interface.

## Context
- The operator selected score publishing and readback, with Langfuse live locally and LangSmith offline. [Trace binding](../telemetry-providers/spec.md) precedes any score write.
- [Langfuse v4 OpenAPI](https://cloud.langfuse.com/generated/api/openapi.yml) defines Basic-authenticated batch `POST /api/public/scores` with id, traceId, name, value, dataType and timestamp. HTTP 202 queues a batch. HTTP 207 requires inspection and must not be retried. Read `GET /api/public/v3/scores` by id including subject.
- [LangSmith OpenAPI](https://api.smith.langchain.com/openapi.json) defines API-key-authenticated `GET /api/v1/runs/{run_id}`, `POST /api/v1/feedback` with id, run_id, key and score and `GET /api/v1/feedback/{feedback_id}`. Use the provider's run UUID, never a guessed conversion from a span ID.
- Assumption: the first score is numeric `aegisops.verify.passed`, 1 for a successful verification gate and 0 for a failed gate. A usage error or incomplete verification produces no score (added).

## Constraints
Use an explicit operator action outside the engineering gate. Support interchangeable providers, a disabled default, immutable outcome inputs and a bounded readback operation. Distinguish queued, verified, rejected, skipped and unconfirmed results. Never treat telemetry or score data as lifecycle proof.

### Security
Protect verification integrity, provider credentials and tenant isolation against forged identifiers, replays and untrusted responses.
- SEC-1. Bind the result to a known provider, project, observed verification operation and validated run identity before posting. Reject unrelated targets. Never accept a caller-provided arbitrary score or free text.
- SEC-2. Send only fixed fields and typed values. Use the routing contract's trusted credentials and transport constraints in a separate process. Never forward provider response bodies.
- SEC-3. Use stable per-run identities and timestamps on repeat publication. Bound waiting and prevent duplicate automatic writes on ambiguous responses. Preserve the original command exit on any failure.

## Acceptance Criteria
- [ ] EVP-1: Common evaluation mapping handles pass, failure, missing outcome and disabled operation identically for each provider. Test: test_evp_1_outcomes
- [ ] EVP-2: Provider contract fixtures validate exact request shapes and matching subject, key, value, ID and project on readback. Reject mismatches before claiming success. Test: test_evp_2_contracts
- [ ] EVP-3: Duplicate or concurrent attempts, timeouts, partial acceptance, authorization errors, malformed data and eventual consistency stay bounded and sanitized. Disabling publication stops writes. Test: test_evp_3_failures
- [ ] EVP-4: Publish synthetic pass and failure scores to confirmed local Langfuse traces, verify both persisted values and demonstrate safe replay (Verify: manual — read back the matching score subjects in disposable Langfuse)
- [ ] EVP-5: Exercise LangSmith offline against the documented run and feedback contract. Report live status separately. Test: test_evp_5_langsmith

## Non-Goals
- Billable judges, remote dataset execution, automatic upload of conversations, approvals or CI waivers (added).
