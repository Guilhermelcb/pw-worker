# Fixture execution adapter

This is an offline deterministic state machine, not a production contributor. It has no CLI for live assignments, network client, provider invocation, shell commands, or arbitrary task execution. Only the fictional arithmetic data-review fixture and fixed simulated counters are accepted. The Hub integration suite supplies an in-process test transport.

The adapter persists claim intent before calling, stops rather than blindly retries a lost claim, journals cumulative checkpoints before sending, and replays identical checkpoint/result/final-usage operations after simulated loss. A lost failure response or interrupted step requires reconciliation. Missing usage does not become final known usage. Local file locking prevents overlapping use of the same fixture directory; it is not distributed locking.

The fixture checks expiration, known next-step cost against the reservation, and returned server stop signals. Exact next-step cost is known only because the work is fabricated. Actual model inference cannot be bounded this way; estimate overshoot and missing final provider telemetry are still unresolved. The journal uses private files, atomic replacement and directory fsync on POSIX; VM loss, remote persistent storage, crash fault injection and provider cancellation remain untested. No real credentials, contributor onboarding or scheduling enabled.

Run the worker unit suite with python -m pytest -q. See the Hub cross-repo tests for actual in-process API integration.
