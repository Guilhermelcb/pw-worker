# Claude cloud telemetry probe (synthetic only)

This is an isolated test repository, not the PW game repository. Do not attach private PW or personal files. Do not enable automatic contributions yet. Manual/local diagnostics do not contact the hub; the opt-in scheduled synthetic probe sends bounded aggregates to the configured hub. No probe reads provider credentials. It processes only the current synthetic session's documented hook transcript path, if provided, and status-line fields, if invoked. It records no prompts, tool contents, transcript paths, or account identifiers.

1. Disable paid overages in Claude settings. Check applicable provider restrictions. In a single-repository Claude Code cloud session outside a project thread, attach only this repository (or a subscriber-controlled fork if necessary); review committed settings and approve hooks if prompted.
2. Record five-hour and weekly usage percentages from the provider UI before the test, ideally without concurrent usage or a window reset. Start one manual cloud session with the prompt below. Check percentages after completion. If weekly change is too small or displayed as zero, do not invent a value; calibration remains blocked.
3. Check `.pw-probe/events.jsonl` inside the session. To observe a Stop event, send a second short turn after the first turn finishes. Later inspection itself consumes quota. Save aggregate output privately; never commit or publish account usage. Verify final events and usage fields, then repeat with a scheduled synthetic run only if supported and permitted. Status lines may not execute in headless cloud runtimes. Missing hooks or paths are a negative result, not zero usage.
4. Check final usage totals against provider session/usage displays where available. The reducer deduplicates repeated assistant message IDs and uses the largest counters, but transcript completeness, server-side tools and subagent usage are unverified. Disable subagents and web tools for this test. Until cumulative and final counters can be captured reliably, no real task claims should be enabled. This package does not autonomously run or interrupt the agent.

## Synthetic prompt

> Run a tiny synthetic telemetry test. Do not access the network or any unrelated files or connectors; do not spawn subagents. Use a shell command to calculate the sum of integers from 1 to 1000. Then use a second shell command to calculate their sum of squares. Return the two answers. Do not alter the probe code or settings. Stop. On a follow-up request, display only the aggregate JSON lines in `.pw-probe/events.jsonl`, never transcripts or credentials.

The probe is a test instrument, not a production worker. A future worker must submit trusted measured token totals separately from model-generated results, including usage after submission and failure. Unobserved runs and unsupported tools must fail closed.

Official references: https://code.claude.com/docs/en/claude-code-on-the-web ; https://code.claude.com/docs/en/settings ; https://code.claude.com/docs/en/hooks ; https://code.claude.com/docs/en/statusline .

## Local meter diagnostic

For an optional owner-only terminal diagnostic of the documented usage fields, see [LOCAL_METER_TEST.md](LOCAL_METER_TEST.md). No scheduled worker changes or hub connection are required.

See [OFFLINE_AUDIT.md](OFFLINE_AUDIT.md) for offline synthetic report, meter and multi-transcript fixture checks.

See [CODEX_LOCAL_DIAGNOSTIC.md](CODEX_LOCAL_DIAGNOSTIC.md) for a one-off local owner-only Codex capability check and offline synthetic usage audit.

See [PRIVATE_METERS.md](PRIVATE_METERS.md) for explicitly selected private owner-local meter snapshots.

The offline assignment fixture moved to the [Hub regression suite](https://github.com/Guilhermelcb/pw-contributor-hub/pull/20). Keep this repository for isolated synthetic telemetry and diagnostic contracts only.
