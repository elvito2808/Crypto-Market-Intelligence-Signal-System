# Evidence available at inspection

All history previously viewed, including evaluation halves. No untouched holdout. M05 original 53 + 46 capture sets and initial M06 manifest, history and reference reproduced. Report hashes and section selectors are in each real packet. R1 and R2 attempted KuCoin, Binance, Coinbase and OKX, only KuCoin successful. R2 gap diagnostic only. R3/R4 share a bar boundary, R5 is the final audit. Each uses the recorded KuCoin/Binance/Gate cohort. No new attempt or expansion. See [eligibility](../m06-validation/expanded-validation/source-eligibility.md) and [R5 exclusions](../m06-validation/final-audit/targeted-evidence-report.md). The new comparison set describes diagnostic review, including R5 where original planning had no comparison use. Binance bars retained, undated books excluded.

[Exact absent raw paths](missing-bodies.json) from directory/name.raw, each with expected SHA-256 in the linked source. None replaced.

|Index|Missing|Blocked reproduction|
|---|---:|---|
|[Expanded records](../m06-validation/expanded-validation/historical-dataset-manifest.json)|257|Inventory, cases, evaluation, numerical, M061 results and downstream path work|
|[Paths sources](../m06-validation/final-audit/paths.json)|251|Minute ordering|
|[Target records](../m06-validation/final-audit/target.json)|33|Targeted intake and earlier history|
|[Refine records](../m06-validation/final-audit/refine.json)|82|Trade ordering|

Also absent under /workspace are manifest.json in expanded-{bars0,bars1,book0,book1,context,meta} and audit-{ident,context,bars,book}, expanded-history/{binance,gate,gate_tail,kucoin}.jsonl and path-audit/{binance,gate,kucoin}.jsonl. Restore original audit-trades/*.jsonl with its directory. Exact trade index filenames are not established by the glob reader. Use original offline capture backup only. Stored reports support diagnostic reading, not fresh verification of bodies.

Synthetic facts are stipulated inputs, including closed bar summaries and ATR, never historical measurements. Venue names label fixture channels, including bundled context, without asserting actual exchange publication. Synthetic hashes are covered by the canonical input digest in results. No credentials or raw captures added.
