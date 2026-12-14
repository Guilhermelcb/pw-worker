# Private owner-only meter snapshots

The existing one-shot Codex diagnostic is unchanged unless you explicitly select a new private output file. Use the official CLI with your own account, as in CODEX_LOCAL_DIAGNOSTIC.md. No new model turns, provider credential reads, scheduled execution or Hub requests are made.

```sh
mkdir -p "$HOME/.pw-meters"
chmod 700 "$HOME/.pw-meters"
python probe/codex_diagnostic.py meter --confirm-own-account --save-private "$HOME/.pw-meters/codex-before.json"
# After an independently chosen, authorized isolated observation:
python probe/codex_diagnostic.py meter --confirm-own-account --save-private "$HOME/.pw-meters/codex-after.json"
python probe/private_meter.py pair "$HOME/.pw-meters/codex-before.json" "$HOME/.pw-meters/codex-after.json" --confirm-same-account-and-isolated
```

Only make the isolation attestation when it is true, including other sessions and products sharing the allowance. Existing files are never overwritten. No account identifier, raw RPC, plan name, balances or credentials are saved. The normalized file contains provider, observation time and the two observed usage/reset fields only, in mode 0600 in an owner-only directory. The default diagnostic still prints presence flags only. Pair output includes local deltas; no upload. Changed reset, missing fields, saturation or unchanged meter are not positive usage evidence.

An explicitly selected local Claude statusline record can be converted to the same format without running inference:

```sh
python probe/private_meter.py claude .pw-probe/statusline.jsonl --line 2 --output "$HOME/.pw-meters/claude-before.json" --confirm-own-account
```

Use the actual line number for your observation. Cloud statusline telemetry has not been observed, so this is local-only. These records can be manually combined with reviewed aggregate usage counts in the Hub's offline capacity estimate worksheet; never send raw readings to the receiver or put them in either repository. No precise quota inference, calibration, automatic stop or contributor execution is provided. Delete local snapshots when no longer needed.
