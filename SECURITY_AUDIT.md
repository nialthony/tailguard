# TailGuard Internal Security Review & Solana Devnet Verification Log

> **Disclaimer:** This document is an internal engineering security review and Devnet test log produced during development. It is **not** a third-party security audit or formal certification.

**Date:** December 5, 2026  
**Scope:** Anchor Smart Contract (`anchor/programs/tailguard_policy/src/lib.rs`), FastAPI Backend (`backend/app/`), x402 Solana Payment Gate (`backend/app/solana/x402.py`), Solana Blinks (`backend/app/solana/blinks.py`), and Next.js Web Client (`web/src/`).  
**Target Cluster:** Solana Devnet (`9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM`, compiled for sBPFv3).

---

## 1. Findings Identified & Remediated

| ID | Severity | Component | Finding | Remediation Applied |
| :--- | :--- | :--- | :--- | :--- |
| **TG-01** | **Critical** | `backend/app/solana/x402.py` | Unverified `demo_x402_*` signature strings bypassed payment verification, and onchain RPC verification only checked `meta.err is None` without validating recipient, amount, or transaction freshness. | Removed `demo_x402_*` bypass completely. Added `POST /api/v1/x402/build-payment-tx` for real Solana Devnet transfers and strict `getTransaction` verification checking Base58 Ed25519 signature format, `meta.err is None`, actual recipient balance delta (SPL USDC or Devnet SOL `>= 100,000` lamports to treasury), `blockTime` freshness (`<= 30m`), and single-use replay protection. |
| **TG-02** | **High** | `backend/app/main.py`, `blinks.py` | `token_address`, `wallet_address`, and `owner` only checked string length (`30..60`), allowing URL path traversal (`../../../../...`) into CoinGecko Pro API requests. | Created `validate_solana_pubkey()` in `backend/app/security.py` using `solders.pubkey.Pubkey.from_string`, rejecting illegal characters and invalid Base58 keys with HTTP `400` across all routes. |
| **TG-03** | **High** | `backend/app/main.py` | `PUT /api/v1/policy` allowed unauthenticated weakening of guardrails (such as setting `min_liquidity_usd = 0`) and did not sync live onchain `PolicyConfig` PDA rules before swap preparation. | Enforced hard policy safety floors (`min_liquidity_usd >= $5,000`, `max_top10_non_lp_pct <= 75%`, `max_trade_size_usd <= $50,000`), added `POST /api/v1/solana/anchor/update-policy-tx`, and synced live Devnet `PolicyConfig` PDA rules inside `/api/v1/solana/swap/prepare` when a wallet has an initialized PDA. |
| **TG-04** | **Medium** | `backend/app/main.py` | Missing defensive HTTP security headers, per-IP rate limiting on expensive CoinGecko/Gemini/MCP routes, and secret redaction on upstream HTTP errors. | Added `SecurityHeadersMiddleware` (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` on API routes, `Referrer-Policy`, `Permissions-Policy`), `SlidingWindowRateLimiter` (40 req/60s per IP bucket), and `sanitize_error_message()` stripping accidental `CG-*` / `AIza*` keys. |
| **TG-05** | **Medium** | `web/src/app/page.tsx`, `solanaWallet.ts` | Wallet connect fell back silently to `11111111111111111111111111111111` (System Program) when no wallet extension was detected. | Removed fake wallet fallback completely. Implemented real Phantom, Solflare, and Backpack detection with live Solana Devnet SOL balance display (`/api/v1/solana/balance/{address}`) and real Devnet transaction signing for Anchor PDAs and x402 payments. |

---

## 2. Anchor Smart Contract Audit (`tailguard_policy`)

Reviewed `anchor/programs/tailguard_policy/src/lib.rs` against standard Solana/Anchor vulnerability classes:

- **Signer & Ownership Checks:** `initialize_policy`, `update_policy`, and `set_kill_switch` require `owner: Signer<'info>` and `has_one = owner` with canonical PDA seeds `[b"policy", owner.key().as_ref()]`. Delegated `agent_signer` cannot alter thresholds or disengage `kill_switch`.
- **PDA Collision & Re-init Protection:** `AuditReceipt` accounts use Anchor `init` with deterministic seeds `[b"receipt", policy.key().as_ref(), &dossier_hash[..16]]`, preventing duplicate receipt overwrite.
- **Arithmetic Safety:** All spend counter additions (`daily_spent_cents`, `total_audits`, `total_blocks`) use `checked_add` with explicit `TailGuardError::ArithmeticOverflow` handling, and UTC day rollover resets `daily_spent_cents` cleanly.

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

## 3. Automated Test Suite Status

- **Backend Security & Forensics (`uv run pytest -v`):** **37/37 PASSED** (covering all 5 findings above, cross-layer 5.0% slippage ceiling, high-cap CEX/DAO custody vs long-tail whale differentiation, quote-side spoofed-pool hijack resistance, missing/stale/mixed/unknown/clock-skew CoinGecko freshness, sell-only top-trader terminology & zero-liquidity denominator, recommendation-only hedge wording, Devnet-only Blink `OPTIONS`/CORS/`HTTP 403` BLOCK & stale enforcement, authority flag parsing, non-finite values, grounding overrides, prompt injection, `REQUIRE_CONFIRMATION` on caution verdicts, Jupiter upstream failure handling, Anchor tx serialization, x402 replay/staleness/recipient checks, and path traversal protection).
- **Frontend Production Build (`npm run build` & `tsc --noEmit`):** **PASS** (0 TypeScript errors; ESLint is not separately configured in `web/`; zero `demo_x402` or fake wallet fallbacks).

