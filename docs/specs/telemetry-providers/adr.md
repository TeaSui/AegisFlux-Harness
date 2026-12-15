# Guarded Collector egress

**Decision.** On 2026-12-15 the operator explicitly approved guarded routing and authentication after reviewing the change to the plan. The Collector still selects destinations and owns independent queues. A separate loopback relay holds the provider credentials and reconstructs the allowed fields before sending. This supersedes the plan's placement of credential injection and filtering inside the Collector.

**Alternatives.** Direct authenticated Collector exports would remove a process. The pinned Collector HTTP client did not offer the redirect control required by SEC-2. Putting keys in the CLI would expose them to verification children.

**Boundary.** The Collector receives a fresh random route token in an isolated environment. The relay validates this token, restricts the path to a selected provider and rejects oversized input. A trusted operator controls the binary and local host. The OTLP receiver accepts local callers, so incoming spans cannot attest to a gate decision. The private relay applies fixed origins, TLS outside the test loopback, explicit credentials, bounded response decoding and refusal of redirects. The score client uses the same transport separately.

**Failure behavior.** Project validation is mandatory for every selected route before startup. Restart with a subset during a provider outage. Each running route has a 16-entry queue, one consumer, no retries and a six-second Collector timeout. The relay caps request workers at eight, body size at 512 KiB, spans per request at 128 and outstanding sends per destination at four. A provider timeout can drop spans. The CLI and lifecycle decisions remain independent.
