# Paired handoff and usage trial (experimental)

For each freshly generated synthetic inventory case, a sender extracts exact bin
IDs, arriving counts and commitments from unstructured lines. A separate fresh
receiver request sees only the validated handoff and a transfer rule, and computes
an ordered transfer list. Neither receives the answer. The receiver is scored
against an independent local calculation, not merely against the response schema.
The test covers three variants of one narrow workflow; it is not a blind holdout
or a broad measure of agent or tool success.

## Equal controls

- **Named JSON:** ordinary named records, validated using the same bounded codec.
- **Guarded JSON:** compact schema-pinned JSON using the reference host encoder.
- **AXL adapter:** models still emit ordinary JSON; the host pins the same schema
  and invokes the adapter. Compact JSON and AXL must produce the same bytes and
  receiver instructions from identical extraction results. These replicate the
  same model-facing contract, so differences between them in a live run are
  variance, not evidence of a language benefit.

All arms use the same instructions and validation apart from the presentation of
the handoff. The seeded assignment counterbalances all six arm orders within
each of the three task variants. Every attempt is stateless, with a fixed output
cap and zero requested temperature; that does not guarantee determinism on a
real backend. Retry only malformed JSON or invalid shape; a well-formed wrong
answer is not repaired with hidden gold. No generated text is executed.

The report keeps exact task success, paired outcome counts, sender extraction
agreement, attempts, retry counts and hashes; it does not log raw prompts or
completions. The live adapter counts endpoint-reported `prompt_tokens` plus
`completion_tokens` for every attempt, including malformed responses and
unsolved tasks. Missing or invalid usage makes the overall count and tokens per
success unavailable for that arm; no tokenizer estimates are substituted.
Backend errors stop the run, leaving remaining cases explicitly unobserved.
The figures are token counts, not billing estimates.

## Verify

Run from the repository root with Python 3.10+ and no external packages:

```sh
python -m unittest discover -s experimental/axl3/paired_handoff -v
python experimental/axl3/paired_handoff/paired_handoff.py --mock --output /tmp/axl-mock.json
```

The smoke path deliberately injects malformed sender and receiver replies
and valid-but-wrong results. At the default seed, each arm recovers 12 malformed
replies, solves 30 of 36 cases, and reports all 84 attempts. **These are test
outcomes, not model performance.** Mock UTF-8 bytes exclude the constant system
message and any backend chat template; model-token and cost fields are null.

## Live next step

An operator must supply an already-running local OpenAI-compatible
`/v1/chat/completions` endpoint and its model ID. Nothing is downloaded or
installed by the harness. No remote hosts, credentials, redirects, proxies,
or fallback providers are accepted. Use an endpoint that exposes accurate
input/output usage, is sandboxed appropriately, and does not forward requests
to a paid service:

```sh
python experimental/axl3/paired_handoff/paired_handoff.py \
  --local-origin http://127.0.0.1:8000 --model MODEL_ID \
  --seed 4133 --count 36 --retries 1 --output /tmp/axl-live.json
```

Record the served model revision and runtime settings separately; an ID alone
is not sufficient for reproduction. Use a new output path each time. Before
any adoption decision, precommit a fresh fixture set containing wider tasks,
a fixed acceptance rule and additional model configurations. Then report
paired differences in success first, and endpoint-reported tokens per solved
case second, including recoveries and unresolved work. No live results are
bundled or claimed here.
