# Selective row repair (experimental, no model inference)

Retain structurally valid rows when a batch can be tied to trusted row IDs and
each source line is independent. Ask the sender to fix just the rejected rows,
then validate the whole reconstructed batch before use. Both arms use exactly
the same JSON schema, evidence, validation and retry wording. Only the scope of
the second request differs. This strategy works with JSON or an AXL host.
It is not a benefit unique to AXL serialization.

Malformed documents, unknown IDs and duplicates cannot identify a safe repair
scope; use a full replay instead. If every row was rejected, a selective retry
has identical cost to full replay. Typed validation is not correctness: the
test shows that a wrong integer can still pass. Do not apply this policy to
cross-dependent rows, partially execute outputs, or treat it as authorization.

## Measured result

Each tokenizer counted 36 deterministic fault-injection runs: four seeds, three
batch sizes, and three fault densities. The figures include the constructed
first input, first (partly wrong) output and the second input and output,
including schema and retry instructions. They are unpadded offline text tokens,
not provider templates, billed usage, or newly generated responses.

| Batch and rejected rows | Gemma reduction | Qwen reduction |
| --- | ---: | ---: |
| 8 rows, 1 rejected | 34.54% | 34.35% |
| 32 rows, 1 rejected | 45.39% | 45.32% |
| 128 rows, 1 rejected | 48.79% | 48.77% |
| 128 rows, 64 rejected | 24.62% | 24.59% |
| All rows rejected | 0.00% | 0.00% |

The fixed repair contents reconcile exactly to a full replay in all fixtures.
That is a mechanical check only. It does not establish that real models can
correct selected rows equally reliably. In the cost model an additional full
replay always costs more on that individual case than immediate full replay;
the report includes the break-even fallback fraction under its fixed-size
assumption. A live trial should introduce faults independently of the agent,
measure output correctness, retries and tokens, and keep non-repairable cases.
Restrict an initial trial to independent rows with a sparse rejection pattern.

## Reproduce

```sh
python -m unittest discover -s experimental/axl3/selective_repair -v
python experimental/axl3/selective_repair/study.py \
  --tokenizer /path/to/tokenizer.json --output /tmp/axl-repair-tokens.json
```

Pinned tokenizer file hashes: Gemma 4 E2B IT
`ab26b2add729e6f645bd869f228f14190a06615538f3be6f7786f33d13d78ad2`;
Qwen 2.5 Coder 0.5B Instruct
`c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539`.
The tokenizer files are not vendored.
