# Offline accounting audit

No inference, provider calls, server writes, file discovery or automatic calibration. Run against your own selected synthetic artifacts only, outside Claude.

```sh
python probe/offline_audit.py report /path/to/downloaded-probe.json
python probe/offline_audit.py meter .pw-probe/statusline.jsonl --before 2 --after 3 --confirm-isolated
```

The line numbers above are examples. Select readings from the same session and model. Confirm isolation only if no other account activity occurred. Unknown/missing windows, reset crossings, changed models, unchanged meters and overlapping usage do not establish capacity. Positive readings are observations only. The report command uses the latest usable cumulative checkpoint once, shows the relative raw token categories and checks monotonicity. Cache share is not context overhead attributable to a particular prompt or tool, and raw tokens do not establish subscription cost.

```sh
python probe/offline_audit.py fixtures main.fixture.jsonl child.fixture.jsonl --confirm-synthetic
```

This is a fixture-based accounting validation harness. Explicit synthetic files only: no discovery or reading of real subagent transcripts. It deduplicates identical cross-source assistant-message records and suppresses totals on cross-source conflicts, empty or incomplete sources. Tests use fabricated messages; live subagent coverage and provider billing remain unverified. This does not enable subagents in cloud tasks. Do not include actual account or project data.

Local interruption recovery remains evidence-only: an available local .pw-probe state JSON can be inspected using report, without replay or network calls. Lost VM state cannot be recovered. Archive remote reports only after independent confirmation the run ended. No new runs needed to use the offline tools.
