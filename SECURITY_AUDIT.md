# TailGuard Internal Security Review & Solana Devnet Verification Log

> **Disclaimer:** This document is an internal engineering security review and Devnet verification log produced during development. It is **not** a third-party security audit or formal certification.

**Updated:** December 9, 2026  
**Scope:** Anchor Smart Contract (`anchor/programs/tailguard_policy/src/lib.rs`), FastAPI Backend (`backend/app/`), Solana Token-2022 RPC Inspector (`backend/app/solana/token_inspector.py`), Autonomous Agent Workflow & SQLite Store (`backend/app/agent/workflow.py`, `backend/app/storage.py`), x402 Solana Payment Gate (`backend/app/solana/x402.py`), Solana Blinks (`backend/app/solana/blinks.py`), and Next.js Web Client (`web/src/`).  
**Target Cluster:** Solana Devnet (`9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM`, compiled for sBPFv3).

---

## 1. Findings Identified & Remediated

| ID | Severity | Component | Finding | Remediation Applied |
| :--- | :--- | :--- | :--- | :--- |
| **TG-01** | **Critical** | `backend/app/solana/x402.py` | Unverified `demo_x402_*` signature strings bypassed payment verification, and onchain RPC verification only checked `meta.err is None` without validating recipient, amount, or transaction freshness. | Removed `demo_x402_*` bypass completely. Added `POST /api/v1/x402/build-payment-tx` for real Solana Devnet transfers and strict `getTransaction` verification checking Base58 Ed25519 signature format, `meta.err is None`, actual recipient balance delta (SPL USDC or Devnet SOL `>= 100,000` lamports to treasury), `blockTime` freshness (`<= 30m`), and SQLite-backed single-use replay protection. |
| **TG-02** | **High** | `backend/app/main.py`, `blinks.py` | `token_address`, `wallet_address`, and `owner` only checked string length (`30..60`), allowing URL path traversal (`../../../../...`) into CoinGecko Pro API requests. | Created `validate_solana_pubkey()` in `backend/app/security.py` using `solders.pubkey.Pubkey.from_string`, rejecting illegal characters and invalid Base58 keys with HTTP `400` across all routes. |
| **TG-03** | **High** | `backend/app/main.py`, `policy_gate.py`, `anchor_guard.py` | `PUT /api/v1/policy` allowed unauthenticated weakening of guardrails, and syncing a user's Devnet `PolicyConfig` PDA previously mutated the global singleton `scout.policy_gate`, creating cross-user policy leakage. | Enforced hard policy safety floors (`min_liquidity_usd >= $5,000`, `max_top10_non_lp_pct <= 75%`, `max_trade_size_usd <= $50,000`, `max_data_age_seconds` in `30..600`, `daily_spend_cap_usd >= max_trade_size_usd`), added optional `POLICY_ADMIN_TOKEN` (`X-TailGuard-Admin-Token`), and introduced `PolicyGate.for_request()` + `AnchorPolicyClient.resolve_request_policy_gate()` so swap, Blink, and Anchor routes evaluate isolated request-scoped policies. |
| **TG-04** | **High** | `backend/app/main.py`, `anchor_guard.py` | `POST /api/v1/solana/anchor/audit-tx` built `validate_and_record_execution` without re-evaluating `PolicyGate` (slippage, freshness, caps, kill-switch), and Anchor `get_recent_blockhash` silently tolerated empty responses. | Enforced request-scoped `PolicyGate` inside `/api/v1/solana/anchor/audit-tx` before building `validate_and_record_execution` (while still allowing `log_blocked_audit` proofs), unified `effective_top10` encoding, surfaced `rpc_error` on `AnchorPolicyState`, and raised explicit `RuntimeError` on missing blockhash. |
| **TG-05** | **High** | `backend/app/engine/forensics.py`, `solana/token_inspector.py`, `policy_gate.py` | Relying solely on CoinGecko metadata could miss Token-2022 dangerous extensions (`PermanentDelegate`, `TransferHook`, `DefaultAccountState=frozen`) or fail to catch CoinGecko-vs-RPC contradictions; missing data risked ambiguous verdicts. | Added read-only Solana RPC `SolanaTokenInspector` (`getAccountInfo` `jsonParsed`) with SHA-256 receipts, Token-2022 extension hard blocks, `SOURCE_CONTRADICTION_AUTHORITY` cross-source conflict detection, explicit `Verdict.UNKNOWN`, and fail-closed enforcement in `PolicyGate`, `TradeRiskSimulator`, `AutonomousAgentWorkflow`, and `Blinks`. |
| **TG-06** | **High** | `backend/app/engine/grounding.py`, `agent/reasoner.py` | Indirect prompt injection embedded inside external Solana token names, symbols, or pool names could trick an LLM into fabricating high liquidity or recommending `ALLOW` on a blocked pool. | Added `sanitize_untrusted_text()`, `metadata_injection_detected`, and narrative dollar-claim extraction (`narrative_liquidity_usd`) inside `GroundingAuditor`. Deterministic verdicts always override AI claims (`ai_overridden=true`). |
| **TG-07** | **Medium** | `backend/app/main.py`, `bot/telegram_bot.py` | Missing defensive HTTP security headers, per-IP rate limiting, secret redaction on upstream errors, and unauthorized Telegram `/killswitch` callers. | Added `SecurityHeadersMiddleware`, `SlidingWindowRateLimiter`, `sanitize_error_message()` stripping `CG-*` / `AIza*` keys, and `settings.telegram_chat_id` authorization check on Telegram `/killswitch`. |
| **TG-08** | **Medium** | `backend/app/coingecko/schemas.py`, `client.py` | `"NaN"` / `"inf"` float strings could corrupt metric math, and concurrent CoinGecko requests risked duplicate API quota burn or ignoring HTTP 429 `Retry-After`. | Guarded `to_float`/`to_int` with `math.isfinite`, added in-flight request deduplication, honored HTTP 429 `Retry-After`, and isolated `/rwas/markets` as opt-in (`include_rwa=False` default). |
| **TG-09** | **Medium** | `web/src/app/page.tsx`, `solanaWallet.ts` | Wallet connect previously fell back to `11111111111111111111111111111111` (System Program) when no extension was found. | Removed fake wallet fallback completely. Implemented real Phantom, Solflare, Backpack, and Android Mobile Wallet Adapter 2.0 connection with live Solana Devnet SOL balance and real Devnet signing. |

---

## 2. Anchor Smart Contract Review & Trust Boundaries (`tailguard_policy`)

Reviewed `anchor/programs/tailguard_policy/src/lib.rs` against standard Solana/Anchor vulnerability classes:

- **Signer & Ownership Checks:** `initialize_policy`, `update_policy`, and `set_kill_switch` require `owner: Signer<'info>` and `has_one = owner` with canonical PDA seeds `[b"policy", owner.key().as_ref()]`. Delegated `agent_signer` cannot alter thresholds or disengage `kill_switch`.
- **PDA Collision & Re-init Protection:** `AuditReceipt` accounts use Anchor `init` with deterministic seeds `[b"receipt", policy.key().as_ref(), &dossier_hash[..16]]`, preventing duplicate receipt overwrite.
- **Arithmetic Safety:** All spend counter additions (`daily_spent_cents`, `total_audits`, `total_blocks`) use `checked_add` with explicit `TailGuardError::ArithmeticOverflow` handling, and UTC day rollover resets `daily_spent_cents` cleanly.
- **Documented Trust Boundary (Honest Limitation):** The Anchor program deterministically validates the submitted `verdict`, `observed_liquidity_usd`, `observed_top10_bps`, `trade_amount_cents`, `daily_spend_cap_cents`, and `kill_switch` against the owner's `PolicyConfig` PDA on Solana Devnet. It relies on the signed off-chain agent/owner transaction to supply the CoinGecko + Solana RPC observed metrics and `dossier_hash` (there is no on-chain TLS oracle verifying CoinGecko payloads inside the program). Additional policy dimensions (`max_slippage_bps <= 500`, `max_data_age_seconds <= 300`, Token-2022 extension rules, and `UNKNOWN` fail-closed state) are enforced off-chain across `PolicyGate`, FastAPI request validation, `TradeRiskSimulator`, `AutonomousAgentWorkflow`, and Solana Blinks before any transaction or quote is prepared.

### Live Solana Devnet Onchain Simulation Proofs

Simulated directly against live Devnet program [`9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM`](https://solscan.io/account/9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM?cluster=devnet) and initialized `PolicyConfig` PDA [`3FpTn8cTXppyaGRHQSWcmm9DgsKxms5GzVaUk77cjdxH`](https://solscan.io/account/3FpTn8cTXppyaGRHQSWcmm9DgsKxms5GzVaUk77cjdxH?cluster=devnet):

| Test Vector | Onchain Result | Verified Anchor Error Code |
| :--- | :--- | :--- |
| `verdict = BLOCK` (`2`) | Rejected onchain | `Custom: 6003` (`ForensicBlockEnforced`) |
| `observed_liquidity_usd = $1,000` (`< $50,000`) | Rejected onchain | `Custom: 6004` (`LiquidityTooLow`) |
| `observed_top10_bps = 6000` (`60% > 35%`) | Rejected onchain | `Custom: 6005` (`HolderConcentrationTooHigh`) |
| `trade_amount_cents = 99900` (`$999 > $500`) | Rejected onchain | `Custom: 6006` (`MaxTradeExceeded`) |
| Compliant trade (`ALLOW`, `$250K` liq, `12%` top10, `$100`) | Accepted onchain | `err: None` |

---

## 3. Automated Test, Lint & Build Status

- **Backend Forensic, Agent & Security Suite (`uv run pytest -v`):** **74/74 PASSED** (covering all 9 remediations above, 6-dimension Radar discovery, Token-2022 RPC extensions & CoinGecko/RPC contradiction detection, fail-closed `UNKNOWN`, What-If Trade Risk Simulator, 10-stage Autonomous Agent Workflow & SQLite decision log persistence, human approval enforcement, all 3 Judge Mode scenarios, all 10 Red-Team adversarial scenarios, honest Historical Forensics Timeline transitions, request-scoped PolicyGate isolation, cross-layer 5.0% slippage ceiling, Devnet Blinks `HTTP 403` enforcement, and strict Devnet x402 verification).
- **Backend Static Analysis (`uv run ruff check app tests`):** **PASS** (0 errors).
- **Frontend Lint, Typecheck & Production Build (`npm run lint`, `tsc --noEmit`, `npm run build`):** **PASS** (0 ESLint errors, 0 TypeScript errors, clean production bundle).
- **Secret Hygiene (`git grep` audit):** Verified zero committed API keys, private keys, or `.env` credentials in tracked repository files.
