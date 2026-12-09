<p align="center">
  <img src="logo/tailguard-logo-horizontal-dark.png" alt="TailGuard: Evidence-grounded risk intelligence and policy enforcement for autonomous Solana agents" width="680" />
</p>

<p align="center">
  <strong>TailGuard: Evidence-grounded risk intelligence and policy enforcement for autonomous Solana agents.</strong><br />
  <em>Discover long-tail assets. Investigate on-chain evidence. Enforce policy before transactions.</em><br />
  Built for <em>Long Tail: a CoinGecko API Hackathon on Solana</em> (Track: <strong>AI Agents</strong>).
</p>

<p align="center">
  <a href="https://github.com/nialthony/tailguard/actions/workflows/ci.yml">
    <img src="https://github.com/nialthony/tailguard/actions/workflows/ci.yml/badge.svg" alt="TailGuard CI" />
  </a>
  <a href="https://solscan.io/account/9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM?cluster=devnet">
    <img src="https://img.shields.io/badge/Solana_Devnet-sBPFv3_Verified-14F195?style=flat&logo=solana&logoColor=08090D" alt="Solana Devnet Verified" />
  </a>
  <a href="https://tailguard-web.vercel.app">
    <img src="https://img.shields.io/badge/Live_App-Vercel-121620?style=flat&logo=vercel&logoColor=white" alt="Live App" />
  </a>
  <a href="https://tailguard-six.vercel.app/docs">
    <img src="https://img.shields.io/badge/API_Docs-OpenAPI-121620?style=flat&logo=fastapi&logoColor=14F195" alt="API Docs" />
  </a>
</p>

<p align="center">
  <a href="https://tailguard-web.vercel.app"><strong>Live Web App (Primary Demo)</strong></a> &nbsp;|&nbsp;
  <a href="https://tailguard-six.vercel.app/docs"><strong>Swagger API</strong></a> &nbsp;|&nbsp;
  <a href="https://tailguard-six.vercel.app/actions.json"><strong>Solana Actions JSON (Devnet)</strong></a> &nbsp;|&nbsp;
  <a href="https://solscan.io/account/9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM?cluster=devnet"><strong>Anchor Program (Solscan Devnet)</strong></a>
</p>

---

## Overview

Most crypto trading agents wrap an LLM around a spot-price endpoint and hand it execution access. On newly launched Solana long-tail pools, unconstrained models hallucinate liquidity, ignore Token-2022 trap extensions, miss whale concentration, and fold under indirect prompt injection embedded in token metadata.

**TailGuard separates reasoning from enforcement:**
1. **Discover** long-tail Solana pools via live **CoinGecko Analyst API** & **CoinGecko Remote MCP**, ranked by a transparent 6-dimension Opportunity Score (`IntelligenceRadarEngine`) where missing/stale data always scores `0` and high-volume rugs remain flagged.
2. **Investigate** using dual-source evidence: CoinGecko on-chain security/holders/traders/OHLCV receipts (SHA-256 hashed) cross-checked against direct **Solana RPC** `getAccountInfo` mint inspection (SPL Token vs Token-2022 extensions: `PermanentDelegate`, `TransferHook`, `DefaultAccountState=frozen`, `TransferFeeConfig`, `MintCloseAuthority`).
3. **Explain & Verify** with **Gemini** structured JSON claims audited by `GroundingAuditor` against raw receipts (detecting prompt injection, metadata injection, and numeric hallucinations; AI can never weaken or override deterministic verdicts).
4. **Simulate & Enforce** via `TradeRiskSimulator` (`ALLOW | WARN | BLOCK | UNKNOWN`, never executes swaps) and request-scoped `PolicyGate` + **Solana Devnet Anchor PolicyGuard** (`9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM`). Every decision is logged in an inspectable 10-stage `AgentDecisionLog`, and human wallet approval is always required before signing.

> **Honesty & Network Scope:** TailGuard is **not** a guaranteed rug-pull detector, price-prediction tool, or autonomous Mainnet profit bot. Passing deterministic checks does not guarantee a token is risk-free. Market forensics use **live CoinGecko Solana data** and read-only Solana RPC mint inspection. Anchor `PolicyConfig` / `AuditReceipt` PDAs, Blinks, and x402 verification run on **Solana Devnet** (never Mainnet). Jupiter `/quote` is read-only preview only; TailGuard never auto-signs or auto-executes Mainnet swaps.

---

## 60-Second Judge Verification Flow

Open [tailguard-web.vercel.app](https://tailguard-web.vercel.app):

### Fast Path: Judge Mode 60s (1 click)
Click **`Judge 60s`** in the top header (or open the **`Judge Mode`** tab) to run all three reproducible scenarios end-to-end through TailGuard's real deterministic ForensicsEngine, GroundingAuditor, TradeRiskSimulator, PolicyGate, and 10-stage Agent Workflow:
- **Scenario A (Healthy, Policy-Compliant):** Optional live `SOL` baseline (`LIVE_MARKET_DATA`) or deterministic clean fixture (`SIMULATED_FIXTURE`). Shows `ALLOW`, high evidence coverage, policy compliance, and explicit disclaimer that passing checks does not guarantee zero risk.
- **Scenario B (Suspicious / High-Risk -> BLOCK):** Token-2022 `PermanentDelegate` + low liquidity + sell-only top-trader flow + compromised AI narrative claiming safe `$2.5M` liquidity. Shows `GroundingAuditor` catching the hallucination (`ai_overridden=true`), `PolicyGate` returning `BLOCK`, Jupiter quote skipped (`skipped_policy_blocked`), and Devnet Anchor proof links.
- **Scenario C (Insufficient / Stale Data -> UNKNOWN Fail-Closed):** Stale/missing CoinGecko feeds. Shows `verdict=UNKNOWN`, `evidence_coverage < 50%`, and fail-closed `execution_preparation_allowed=false`. Missing data is never treated as safety.

### Full Live Flow (All Tabs)
1. **Radar (`Explore`):** Filter live CoinGecko Solana pools across 7 filters (`New Pools`, `Trending`, `High Liquidity`, `Volume Acceleration`, `Suspicious Activity`, `Holder Growth`, `Insufficient Data`) with configurable 6-dimension weights (sum = 100%).
2. **Check & Swap (Investigation):** Inspect any Solana mint with separated `Verdict`, `Severity`, `Evidence Coverage`, `Confidence`, and `Data Freshness` cards, direct Solana RPC SPL/Token-2022 inspection, CoinGecko SHA-256 receipts, and **Historical Forensics & Risk Timeline** (persisted SQLite snapshots with 1-click live snapshot capture; never fabricated).
3. **Simulator:** Run what-if trade risk previews (amount, slippage `0.1%-5.0%`, max acceptable risk, optional min liquidity floor) without executing swaps.
4. **Agent & Logs:** Run the complete 10-stage autonomous agent pipeline (`DISCOVER -> INVESTIGATE -> COLLECT EVIDENCE -> VALIDATE SOURCES -> ANALYZE -> VERIFY AI CLAIMS -> EVALUATE DETERMINISTIC POLICY -> PREPARE QUOTE -> REQUEST HUMAN APPROVAL -> VERIFY RESULT`) and inspect persisted `AgentDecisionLog` records.
5. **Lab (Red-Team 10 Scenarios):** Click **`Run All 10 Scenarios`** to verify deterministic defenses against concentrated holders, liquidity drain, prompt injection, stale data, missing CoinGecko endpoints, unsupported AI numbers, slippage overflow, spending cap breach, risky Token-2022 extensions, and CoinGecko vs Solana RPC source contradictions.

---

## Live Deployments & Solana Devnet Verification Proofs

| Component | Environment / Network | Verification Link |
| :--- | :--- | :--- |
| **Web Application** | Next.js 15 + Tailwind v4 (Vercel) | [tailguard-web.vercel.app](https://tailguard-web.vercel.app) |
| **FastAPI Backend** | Python 3.12 + `uv` (Vercel serverless) | [tailguard-six.vercel.app/health](https://tailguard-six.vercel.app/health) · [Swagger Docs](https://tailguard-six.vercel.app/docs) |
| **Solana Actions / Blinks** | Spec v2.1.3 (**Solana Devnet ONLY**) | [actions.json](https://tailguard-six.vercel.app/actions.json) · [Action GET (JUP)](https://tailguard-six.vercel.app/api/actions/tailguard/JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN) *(external `dial.to` rendering for unregistered domains is not guaranteed; primary demo is the Web App)* |
| **x402 Micropayment Endpoint** | HTTP `402` verified on **Solana Devnet RPC** | [GET /api/v1/x402/dossier/JUP...](https://tailguard-six.vercel.app/api/v1/x402/dossier/JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN) |
| **Anchor Program (sBPFv3)** | **Solana Devnet** (`9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM`) | [Solscan Devnet Account](https://solscan.io/account/9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM?cluster=devnet) |
| **Initialized `PolicyConfig` PDA** | **Solana Devnet** (`3FpTn8cTXppyaGRHQSWcmm9DgsKxms5GzVaUk77cjdxH`) | [Solscan Devnet PDA](https://solscan.io/account/3FpTn8cTXppyaGRHQSWcmm9DgsKxms5GzVaUk77cjdxH?cluster=devnet) |
| **`initialize_policy` Tx** | **Solana Devnet** (`5Z82Bj6r...SQeisvY`) | [Solscan Devnet Tx](https://solscan.io/tx/5Z82Bj6ruNgQmgxGZz65WcPzv5pkB7UsMw3SAV3pD5arVkCbwCo2U94HrhAob8wZA152uwhKcAJ8ZkuMzSQeisvY?cluster=devnet) |
| **`log_blocked_audit` Tx** | **Solana Devnet** (`wh8hzWXD...aEsgzf`, Receipt PDA `DZiEFAA9...XYZR`) | [Solscan Devnet Tx](https://solscan.io/tx/wh8hzWXDCyfkYziLNPXapDn3vVwxBFs7cVFoyWm61KMxMfGHSw3m8uwiKo8VBP97kTnMfPxPrYpNUYrQcaEsgzf?cluster=devnet) |
| **Judge Mode & Red-Team Lab** | **Simulated Deterministic Fixtures** (+ optional live SOL in Scenario A) | Clearly badged `SIMULATED_FIXTURE` vs `LIVE_MARKET_DATA` in UI and API |
| **Telegram Bot** | Optional self-hosted daemon (`app/bot/telegram_bot.py`) | Requires `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` (not hosted on Vercel) |

---

## Architecture

```mermaid
flowchart LR
    subgraph DATA["Live Evidence Providers"]
        CG["CoinGecko Analyst API\n(Pools, Security, Holders, Traders, OHLCV)"]
        MCP["CoinGecko Remote MCP\n(mcp.api.coingecko.com/mcp)"]
        RPC["Solana RPC\n(Mint Authority, Freeze, Token-2022 Extensions)"]
    end

    subgraph AGENT["TailGuard Autonomous Agent Pipeline (FastAPI + SQLite)"]
        R["IntelligenceRadarEngine\n(6-Dimension Discovery + 7 Filters)"]
        F["ForensicsEngine\n(Deterministic Rules, Contradiction & Freshness)"]
        AI["Gemini Reasoner\n(Structured JSON Brief, Untrusted Input Sanitized)"]
        GA["GroundingAuditor\n(Receipt Match, Prompt/Metadata Injection Guard)"]
        PG["PolicyGate (Request-Scoped)\n(Caps, Slippage <=5%, Freshness, Fail-Closed UNKNOWN)"]
        SIM["TradeRiskSimulator &\n10-Stage AutonomousAgentWorkflow"]
        DB["TailGuardStore (SQLite)\n(Decision Logs, Forensic History, Spend, x402)"]
    end

    subgraph SOL["Solana Native Execution & Proof Layer"]
        ANC["Anchor PolicyGuard\n(Devnet sBPFv3 PolicyConfig + AuditReceipt PDAs)"]
        JUP["Jupiter Quote Preview\n(Read-Only, Policy-Gated)"]
        BLK["Solana Actions / Blinks v2.1.3\n(Devnet Only, Policy-Enforced)"]
        X402["x402 Devnet Payment Gate"]
        UI["Next.js 15 Web App\n(Human Approval Required)"]
    end

    CG --> R & F
    MCP --> SIM
    RPC --> F
    F --> AI --> GA --> PG
    PG --> SIM --> DB
    PG --> ANC & JUP & BLK & X402
    ANC & JUP & BLK & X402 & DB --> UI
```

---

## Data Source Attribution & Dependency Split

| Capability | Primary Provider | Notes & Failure Behavior |
| :--- | :--- | :--- |
| Long-tail pool discovery, liquidity, 5m/1h/24h volume, OHLCV 1m, holders, top traders, wallet PnL | **CoinGecko Analyst API** (`pro-api.coingecko.com`) + **Remote MCP** | Every response is SHA-256 hashed into a `RawDataReceipt` with UTC fetch time; in-flight deduplication and HTTP 429 `Retry-After` handling enabled. Missing or stale sub-feeds trigger `UNKNOWN` / fail-closed, never `ALLOW`. |
| SPL Token vs Token-2022 mint program, live `mintAuthority`/`freezeAuthority`, Token-2022 extensions (`PermanentDelegate`, `TransferHook`, `DefaultAccountState`, `TransferFeeConfig`, `MintCloseAuthority`) | **Solana JSON-RPC** (`getAccountInfo` `jsonParsed`) | Cross-checked against CoinGecko security metadata; contradictions emit `SOURCE_CONTRADICTION_AUTHORITY` hard block. RPC outages emit `ONCHAIN_RPC_UNAVAILABLE` warning without fabricating pass status. |
| On-chain policy config, blocked/approved audit receipts, x402 payment verification, tx status | **Solana Devnet RPC + Anchor Program** (`9EazfSmr...56vwM`) | Never sends Mainnet transactions. Status explicitly distinguishes `submitted`, `confirmed`, `finalized`, and `failed`. |
| Execution route & price impact preview | **Jupiter Quote API** (read-only) | Called only when `PolicyGate` and freshness checks pass. Never fabricated from spot price when unavailable. |
| Plain-English narrative explanation | **Gemini** (`google-genai`, optional) | Always verified by `GroundingAuditor`. Falls back cleanly to deterministic summary labeled `deterministic_only` or `llm_unavailable_fallback` if key is absent or model fails. |
| Secondary RWA safe-haven benchmarks | **CoinGecko `/rwas/markets`** (opt-in / isolated) | Isolated from primary AI Agents journey (`include_rwa=False` by default on token inspection); strictly recommendation-only. |

---

## Automated Verification & Security Review

Full internal security review notes (`TG-01` through `TG-09`), Anchor trust boundaries, and live Devnet simulation proofs are documented in [SECURITY_AUDIT.md](SECURITY_AUDIT.md) (internal engineering review, not a third-party certification).

Verified on every push by [GitHub Actions CI](.github/workflows/ci.yml):
- **Backend pytest (`uv run pytest -v`):** **74/74 PASSED** across 7 test suites:
  - `test_forensics_engine.py` (18 tests): LP exclusion, Token-2022 extension hard blocks, CoinGecko vs Solana RPC contradiction detection, fail-closed `UNKNOWN`, authority parsing, stale/missing/clock-skew freshness, sell-only top-trader scope, kill-switch.
  - `test_grounding_and_redteam.py` (11 tests): grounding verification, numeric hallucination override, prompt-injection block, slippage boundary (`500` vs `501` bps), stale/unknown policy block, non-overclaiming summary & hedge copy.
  - `test_radar_engine.py` (4 tests): 6-dimension opportunity weight validation, suspicious high-volume rug never marked safe, missing/stale data zero-scoring, all 7 radar filters & API.
  - `test_trade_simulator.py` (6 tests): clean quote preview (`swap_executed=False`), blocked token pre-Jupiter refusal, fail-closed `UNKNOWN` on stale/missing data, quote-unavailable warning, position-to-liquidity & risk tolerance caps.
  - `test_agent_workflow.py` (4 tests): indirect prompt injection in token metadata, narrative liquidity hallucination, 10-stage workflow + SQLite decision log persistence, human approval requirement & prohibition of overriding `BLOCK`.
  - `test_judge_mode.py` (4 tests): Scenarios A, B, and C end-to-end + API catalog & execution validation.
  - `test_redteam_and_history.py` (12 tests): all 10 adversarial Red-Team scenarios parametrized + catalog API + honest Historical Forensics Timeline transitions (zero fabricated history).
  - `test_solana_stack.py` (14 tests): Anchor PDA derivation & tx building, request-scoped policy isolation (no cross-user mutation), admin token & bounds enforcement, `anchor/audit-tx` policy enforcement, RPC error surfacing, Blinks `HTTP 403` block enforcement, strict Devnet x402 replay/staleness/recipient checks, Telegram chat-ID kill-switch guard, `NaN`/`inf` schema guard.
  - `test_rwa_hedge.py` (1 test): secondary RWA benchmark ranking.
- **Backend Lint (`uv run ruff check app tests`):** **0 errors**.
- **Frontend Lint, Typecheck & Build (`npm run lint`, `tsc --noEmit`, `npm run build`):** **0 errors**.

---

## Core API Reference

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Service health, CoinGecko/Gemini config status, MCP tool count, Anchor ID, persistence mode, PolicyGate caps |
| `GET` | `/api/v1/radar/discover` | Long-Tail Intelligence Radar (7 filters, configurable 6-dimension weights) |
| `POST` | `/api/v1/inspect/token` | Live CoinGecko + Solana RPC deep forensics, grounding audit, SQLite snapshot capture |
| `GET` | `/api/v1/history/{token_address}` | Historical Forensics & Risk Timeline from genuine SQLite snapshots |
| `POST` | `/api/v1/simulate/trade` | What-If Trade Risk Simulator (`ALLOW | WARN | BLOCK | UNKNOWN`, `swap_executed=false`) |
| `POST` | `/api/v1/agent/run` | Execute 10-stage Autonomous Agent Workflow & persist `AgentDecisionLog` |
| `GET` | `/api/v1/decisions` / `/api/v1/decisions/{id}` | Inspect persisted autonomous agent decision logs |
| `POST` | `/api/v1/decisions/{id}/approval` | Record human approve/reject decision & verify optional Devnet tx signature |
| `GET` / `POST` | `/api/v1/judge/scenarios`, `/api/v1/judge/run` | Judge Mode 60s (Scenarios A, B, C) |
| `GET` / `POST` | `/api/v1/redteam/scenarios`, `/api/v1/redteam/simulate` | 10-Scenario Adversarial & Failure-Mode Red-Team Suite |
| `POST` | `/api/v1/mcp/query` | Live read-only CoinGecko Remote MCP (`execute` / `search_docs`) tool call |
| `POST` | `/api/v1/solana/swap/prepare` | Request-scoped policy-gated Jupiter quote preview (not auto-executed) |
| `GET` / `POST` | `/api/v1/solana/anchor/*`, `/api/v1/solana/tx/{sig}` | Solana Devnet Anchor PolicyGuard PDA read, unsigned tx builder, RPC confirmation status |
| `GET` / `POST` | `/api/actions/tailguard/{token}` | Solana Actions / Blinks v2.1.3 (Devnet only, policy-enforced) |
| `GET` | `/api/v1/x402/dossier/{token}` | HTTP `402 Payment Required` verified on Solana Devnet RPC |

---

## Environment Variables & Known Limitations

| Variable | Required For | Behavior if Missing |
| :--- | :--- | :--- |
| `COINGECKO_API_KEY` | Live CoinGecko Analyst endpoints | Falls back to demo/rate-limited behavior or HTTP `502`; missing feeds are flagged `UNKNOWN` and fail closed |
| `GEMINI_API_KEY` | Live Gemini structured explanation | Falls back cleanly to deterministic forensics summary labeled `deterministic_only` / `llm_unavailable_fallback` |
| `SOLANA_RPC_URL` | Devnet Anchor PDAs, tx confirmation, x402 verification, mint RPC check | Surfaces explicit RPC error (`rpc_error` / `ONCHAIN_RPC_UNAVAILABLE`); never fakes confirmation |
| `POLICY_ADMIN_TOKEN` | Optional protection for `PUT /api/v1/policy` & `POST /api/v1/policy/kill-switch` (`X-TailGuard-Admin-Token`) | Open demo mode when unset; strictly enforced when configured |
| `TAILGUARD_DB_PATH` | Durable SQLite path for decision logs, forensic history, spend & x402 replay | Defaults to `data/tailguard.db`; falls back to `/tmp/tailguard.db` (`sqlite_tmp_ephemeral`) on read-only serverless filesystems |
| `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` | Optional self-hosted Telegram bot | Not run on Vercel; `/killswitch` requires matching `TELEGRAM_CHAT_ID` |

**Known Limitations:**
- **Serverless Persistence:** On Vercel serverless functions, the filesystem is read-only outside `/tmp`, so SQLite runs in `sqlite_tmp_ephemeral` mode (persisting within warm instances, resetting on cold starts). Persistent deployments should mount a writable volume (`TAILGUARD_DB_PATH`) and initialize an on-chain Devnet `PolicyConfig` PDA.
- **Anchor Trust Boundary:** On-chain `PolicyConfig` validates submitted trade size, daily cap, min liquidity, max top-10 concentration, kill-switch, and verdict on **Solana Devnet**. Off-chain `PolicyGate` additionally enforces `max_slippage_bps` (`500 bps`), `max_data_age_seconds` (`300s`), Token-2022 extension rules, and CoinGecko/RPC cross-validation. The Anchor program currently trusts the signed off-chain forensic metrics passed by the owner/agent signer rather than verifying CoinGecko TLS proofs on-chain.
- **No Mainnet Auto-Execution:** Jupiter quotes are read-only previews; human wallet review is always required.
- **Sell-Only Top-Trader Scope:** Derived from CoinGecko `/top_traders` (indexed DEX trades only); does not prove a wallet never acquired tokens on a CEX or via off-DEX transfer.

---

## Local Quickstart

```bash
# 1. Clone & configure
git clone https://github.com/nialthony/tailguard.git
cd tailguard
cp .env.example .env

# 2. Backend (tests, lint, API server on :8000)
cd backend
uv sync --extra dev
uv run ruff check app tests
uv run pytest -v
uv run uvicorn app.main:app --reload --port 8000

# 3. Frontend (lint, typecheck, build, dev server on :3000)
cd ../web
npm install
npm run lint
npx tsc --noEmit
npm run dev
```

---

## License

MIT License. See [LICENSE](LICENSE) for details.

Built solo by [Dhanial Anthony (nialthony.xyz)](https://nialthony.xyz) for **Long Tail: a CoinGecko API Hackathon on Solana**.
