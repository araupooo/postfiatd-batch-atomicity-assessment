# Postfiatd batch transaction atomicity and inner-transaction authorization assessment

Pinned upstream: postfiatorg/postfiatd `0085a1ff885d6a446369cf73a4430f75af22be55`. All file:line citations are at this commit, verified in a local checkout of the pinned commit.

Labels: [source-derived] = read directly from pinned source; [modelled] = deterministic harness model of that source, not a live node run; [unsupported] = not established by this pack.

## Source inventory [source-derived]
- `src/xrpld/app/tx/detail/Batch.cpp#L211-L218` exactly one of tfAllOrNothing/tfOnlyOne/tfUntilFailure/tfIndependent must be set, else `temINVALID_FLAG` (L218).
- `Batch.cpp#L221-L233` inner count must be at least 2 (`temARRAY_EMPTY` L226) and at most maxBatchTxCount (`temARRAY_TOO_LARGE` L233); `include/xrpl/protocol/Protocol.h#L321` maxBatchTxCount = 8.
- `Batch.cpp#L278-L282` duplicate inner transactions `temREDUNDANT` (L282).
- `Batch.cpp#L286-L291` nested Batch inner transaction `temINVALID` (L291).
- `Batch.cpp#L293-L299` disabled inner types `temINVALID_INNER_BATCH` (L299); list in `Batch.h#L58-L74` (vault and loan transaction types).
- `Batch.cpp#L302-L308` inner must carry tfInnerBatchTxn, else `temINVALID_FLAG` (L308).
- `Batch.cpp#L241-L268` inner must not carry TxnSignature (`temBAD_SIGNATURE` L250), Signers (`temBAD_SIGNER` L259), or a non-empty SigningPubKey (`temBAD_REGKEY` L268).
- `Batch.cpp#L327-L334` inner fee must be native and zero, else `temBAD_FEE` (L334); outer fee aggregates batch base + inner base fees + per-signer base fee with overflow checks (`Batch.cpp#L52-L176`).
- `Batch.cpp#L338-L346` inner preflight failure `temINVALID_INNER_BATCH` (L346).
- `Batch.cpp#L349-L369` exactly one of Sequence/TicketSequence per inner, else `temSEQ_AND_TICKET` (L358/L369).
- `Batch.cpp#L372-L396` duplicate sequence/ticket per account rejected (`temREDUNDANT` L383/L396) only under tfAllOrNothing/tfUntilFailure.
- `Batch.cpp#L412-L494` every non-outer inner account and counterparty must appear exactly once in BatchSigners; signer == outer `temBAD_SIGNER` (L456), duplicate signer `temREDUNDANT` (L464), unmatched signer `temBAD_SIGNER` (L473), bad batch signature `temBAD_SIGNATURE` (L486), missing required signer `temBAD_SIGNER` (L494); signers array > 8 `temARRAY_TOO_LARGE` (L440).
- `src/xrpld/app/tx/detail/apply.cpp#L182-L252` applyBatchTransactions: each inner applies in a per-tx view pushed to the whole-batch view only if applied (tes/tec-claim); tfAllOrNothing failure returns false so the whole-batch view is discarded (rollback, L235-L238, caller L278-L281); tfUntilFailure breaks on first failure (L240-L241); tfOnlyOne breaks after first success (L243-L244); tfIndependent continues through failures; returns whether any inner applied (L247).

## Harness cases [modelled]
Deterministic model in `harness/batch.py`, unedited output in `evidence/harness.log`, fresh-clone transcript in `evidence/transcript.txt`. 36 cases:
all-or-nothing-success, all-or-nothing-rollback, only-one-first-success, only-one-then-success, until-failure-stops, independent-continues, independent-none-applied, mode-multiple-flags, inner-count-one, inner-count-nine, inner-count-eight-ok, nested-batch, disabled-inner-vault, disabled-inner-loanpay, duplicate-inner, missing-inner-flag, inner-signature-present, inner-signers-present, inner-pubkey-nonempty, inner-fee-nonzero, seq-and-ticket, neither-seq-nor-ticket, duplicate-seq-allornothing, duplicate-seq-independent-allowed, unauthorized-inner-account, authorized-inner-signer, signer-is-outer, duplicate-signer, counterparty-must-sign, amendment-batch-off, fee-model-3-inner-1-signer, fee-insufficient-modelled, account-delete-interaction-rollback, resource-exhaustion-max-batch, shrunk-manifest, manifest-tamper (full SHA-256 digests printed).

## Findings
1. **HIGH** [modelled] Mode confusion is the main atomicity risk: only tfAllOrNothing rolls back the whole batch on inner failure; tfUntilFailure/tfIndependent commit earlier inners, and tfOnlyOne commits exactly the first success. Clients assuming atomicity in other modes can leave partial state. Remediation: explicit mode selection UX; simulate inner outcomes before signing.
2. **MEDIUM** [source-derived] Authorization is all-or-nothing at preflight: every non-outer inner account/counterparty must batch-sign exactly once (Batch.cpp#L412-L494), and inners themselves must be unsigned with zero fee (L241-L334) — a single missing/extra signer rejects the whole batch. Remediation: signer-set construction checklist in client libraries.
3. **MEDIUM** [source-derived] Duplicate sequence/ticket protection is mode-dependent: enforced under AllOrNothing/UntilFailure (Batch.cpp#L372-L396) but not Independent/OnlyOne, where duplicate sequences rely on normal sequence checking at apply. Remediation: document per-mode sequence semantics; prefer tickets for independent inners.
4. **LOW** [source-derived] Bounds are tight and explicit: 2-8 inners, max 8 signers, no nesting, vault/loan inners disabled (Batch.cpp#L221-L299, Batch.h#L58-L74). Remediation: none; keep.
5. **LOW** [modelled] Fee/resource cost scales linearly (batch base + inner fees + per-signer fee, overflow-checked Batch.cpp#L52-L176); max batch modelled at 180 units. Remediation: quote aggregate fee before submission.
6. **INFO** [unsupported] Live amendment activation (featureBatch), real fee amounts, tec-claim inner fee-burning nuances, and concurrent-ledger behaviour are not measured here.

## Claim-to-evidence index
- Modes/atomicity: [source-derived] Batch.cpp#L211-L218, apply.cpp#L182-L252; cases all-or-nothing-success, all-or-nothing-rollback, only-one-first-success, only-one-then-success, until-failure-stops, independent-continues, independent-none-applied, mode-multiple-flags.
- Inner count/type bounds: [source-derived] Batch.cpp#L221-L308, Batch.h#L58-L74, Protocol.h#L321; cases inner-count-one, inner-count-nine, inner-count-eight-ok, nested-batch, disabled-inner-vault, disabled-inner-loanpay, duplicate-inner, missing-inner-flag.
- Inner signing/fee rules: [source-derived] Batch.cpp#L241-L346; cases inner-signature-present, inner-signers-present, inner-pubkey-nonempty, inner-fee-nonzero.
- Sequence/ticket: [source-derived] Batch.cpp#L349-L396; cases seq-and-ticket, neither-seq-nor-ticket, duplicate-seq-allornothing, duplicate-seq-independent-allowed.
- Batch signer authorization: [source-derived] Batch.cpp#L412-L494; cases unauthorized-inner-account, authorized-inner-signer, signer-is-outer, duplicate-signer, counterparty-must-sign.
- Amendments: [modelled] case amendment-batch-off (feature gate referenced in Batch.cpp preflight documentation L180-L184).
- Fees/resource exhaustion: [source-derived] Batch.cpp#L52-L176; [modelled] cases fee-model-3-inner-1-signer, fee-insufficient-modelled, resource-exhaustion-max-batch.
- Account deletion interaction: [modelled] case account-delete-interaction-rollback.
- Manifest guards: [modelled] cases shrunk-manifest, manifest-tamper, full digests in evidence/harness.log.
- Live activation/fees: [unsupported] — Finding 6.

## Reproduction
`git clone <repo> && cd <repo> && sha256sum -c evidence/SHA256SUMS && bash run_all.sh; echo exit=$?` — see `evidence/transcript.txt`. CI verifies the committed manifest before regeneration. Exit 0, `harness=PASS`.
