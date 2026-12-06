<p align="center">
  <img src="logo/tailguard-logo-horizontal-dark.png" alt="TailGuard: Policy-Guarded Long-Tail Forensics and Execution Agent on Solana" width="680" />
</p>

<p align="center">
  <strong>Policy-guarded Solana long-tail forensics, grounded AI reasoning, and execution firewall.</strong><br />
  Built for <em>Long Tail: a CoinGecko API Hackathon on Solana</em> (Track: AI Agents).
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

Most crypto trading agents wrap a language model around a spot-price endpoint and hand it execution access. When fed newly launched Solana pools, those agents hallucinate liquidity, miss insider distribution, and fold under prompt injection.

**TailGuard separates reasoning from enforcement.** A deterministic forensics engine evaluates live **CoinGecko Analyst API** onchain datasets and **CoinGecko Remote MCP** queries first, checks data freshness and availability (marking missing or stale feeds as unknown rather than passed), audits every **Gemini 3.5** structured brief against raw SHA-256 data receipts, and gates swap preparation behind both an offchain **PolicyGate** and an **Anchor PolicyGuard** program deployed on **Solana Devnet**.

> **Scope & Network Clarity:** Market forensics and token metadata use **live CoinGecko Solana data**. Anchor `PolicyConfig` / `AuditReceipt` PDAs and x402 verification run on **Solana Devnet** (never Mainnet). Jupiter `/quote` fetches real Solana routing quotes for preview only; TailGuard does not auto-execute Mainnet swaps. Passing TailGuard's checks does not prove a token is risk-free.

---

## 60-90 Second Judge Verification Flow (Golden Path)

Open [tailguard-web.vercel.app](https://tailguard-web.vercel.app) and follow this sequence on the **Swap & Guard** tab:

1. **Select a live Solana token/pool:** Pick any live trending Solana long-tail pool from the quick switcher or token picker, or click **`SOL (baseline)`** (or paste any Solana mint) to inspect live CoinGecko findings. Because data is live and default policy rules are strict (e.g. `35%` non-LP top-10 cap, `100` minimum reported holders), even major tokens can be flagged when CEX/DAO vaults or wrapped-SOL indexer counts trip a threshold.
2. **Set trade size and slippage:** Enter a USDC amount (within the `$500` per-trade policy cap) and choose a max slippage (`0.5%`, `1.0%`, `2.0%`, `5.0%`, or custom `0.1%–5.0%`). Slippage above `5.0%` (`500 bps`) is rejected consistently in the UI, FastAPI request validation, `PolicyGate`, and Solana Blinks (`HTTP 422`).
3. **Inspect CoinGecko data, freshness & per-factor findings:** Review the human-readable findings list (including dataset scope and denominator formula for sell-only top-trader flow), verify UTC timestamps and live data age (`Fresh`, `Stale > 5m`, or `Freshness unknown`), and click **`view`** on the receipts counter to inspect exact CoinGecko endpoints and SHA-256 prefixes.
4. **Run AI explanation + Grounding Audit:** Click **`Run Gemini 3.5 audit`** (or open **`Custom prompt`** to test prompt injection). The panel distinguishes live Gemini 3.5 output from deterministic scans or fallback summaries and checks numeric claims against raw receipts.
5. **Verify PolicyGate, Spot Reference vs Jupiter Quote:** Before quoting, any token estimate is explicitly labeled **`Spot reference only: not a Jupiter quote; execution output may differ`**. Blocked tokens disable swap execution and are rejected server-side before Jupiter is called (API, Solana Blinks `HTTP 403`, and Devnet Anchor `ForensicBlockEnforced`). Connected wallets on approved tokens fetch a real Jupiter quote (`QUOTED ONLY`, never auto-executed on Mainnet).
6. **Optional Solana Devnet Onchain Proof:** Connect a Solana Devnet wallet (Phantom/Solflare/Backpack on desktop, or Mobile Wallet Adapter 2.0 on Android), click **`Build Solana Devnet receipt tx`**, sign on **Devnet**, and observe RPC confirmation status (`Submitted` -> `Confirmed` / `Failed` via `GET /api/v1/solana/tx/{sig}`).

---

## Live Deployments & Verification Matrix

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
| **Red-Team Tab** | **Simulated Test Mode** (deterministic fixtures) | Separate from live CoinGecko audits; labeled in UI |
| **Telegram Bot** | Local / self-hosted optional daemon (`app/bot/telegram_bot.py`) | Requires `TELEGRAM_BOT_TOKEN` (not hosted on Vercel) |

---

## Architecture

```mermaid
flowchart LR
    subgraph CG["CoinGecko Analyst API + Remote MCP"]
        A1["Onchain Solana Pools, Trades & 1m OHLCV"]
        A2["Token Security, Top Holders & 7d Holders Chart"]
        A3["Top Traders & Solana Wallet PnL"]
        A4["Tokenized Stocks & Commodities (/rwas/markets)"]
        A5["Remote MCP (mcp.api.coingecko.com/mcp)"]
    end

    subgraph CORE["TailGuard Deterministic Engine (FastAPI + Asyncio)"]
        B1["ForensicsEngine\n(Sell-Only Top-Trader Flow + 7 Hard Rules)"]
        B2["RWAHedgeAnalyzer\n(Benchmark Recommendations Only)"]
        B3["Gemini 3.5 Reasoner\n(Structured JSON Claims)"]
        B4["GroundingAuditor\n(SHA-256 Receipt & Anti-Injection Check)"]
        B5["PolicyGate\n(Caps, Slippage, Freshness, Kill-Switch)"]
    end

    subgraph SOL["Solana Native Execution & Distribution"]
        C1["Anchor PolicyGuard Program\n(Devnet sBPFv3 PDAs)"]
        C2["Jupiter Quote Router (Preview Only)"]
        C3["Solana Actions v2.1.3 (Devnet Only)"]
        C4["x402 Devnet Pay-Per-Call Gate"]
        C5["Next.js Guarded Swap UI + Optional Bot"]
    end

    A1 & A2 & A3 --> B1
    A4 --> B2
    A5 --> B3
    B1 & B2 --> B3
    B3 --> B4
    B1 & B4 --> B5
    B5 --> C1 & C2 & C3 & C4
    C1 & C2 & C3 & C4 --> C5
```

---

## CoinGecko Analyst API & MCP Coverage

TailGuard uses 12 verified CoinGecko Analyst+ endpoints plus live Code-Mode MCP execution, hashing every raw JSON response into a provenance receipt (`RawDataReceipt`):

| Dataset | Endpoint / Tool | Forensic Role in TailGuard |
| :--- | :--- | :--- |
| **Trending & New Pools** | `/onchain/networks/solana/trending_pools`, `/new_pools`, `/tokens/{addr}/pools` | Continuous autonomous Solana long-tail discovery and liquidity depth ranking |
| **Trade Anomaly Detection** | `/onchain/networks/solana/pools/{pool}/trades` | Flags pools with elevated `is_anomalous` swap rates and buy/sell imbalances |
| **Minute OHLCV Volatility** | `/onchain/networks/solana/pools/{pool}/ohlcv/minute` | Computes 1m candle high/low swing volatility and renders live SVG price charts |
| **Token Security & Launchpad** | `/onchain/networks/solana/tokens/{addr}/info` | Hard-blocks active `mint_authority`, `freeze_authority`, honeypots, and checks `gt_score` |
| **Non-LP Holder Concentration** | `/onchain/networks/solana/tokens/{addr}/top_holders` | Excludes labeled `LP` vaults to isolate true non-LP whale concentration |
| **7-Day Holder Trend** | `/onchain/networks/solana/tokens/{addr}/holders_chart` | Detects holder exodus and renders 7-day holder growth sparklines |
| **Sell-Only Top-Trader Flow** | `/onchain/networks/solana/tokens/{addr}/top_traders` | Flags heavy sell-only volume with no indexed DEX buys in CoinGecko `/top_traders` (bounded to indexed DEX data; does not rule out CEX/transfer sources) |
| **Wallet PnL Forensics** | `/onchain/wallets/{addr}/pnl?networks=solana` | Audits any Solana wallet's realized and unrealized long-tail PnL |
| **Tokenized RWAs & Safe-Havens** | `/rwas/markets`, `/rwas/{id}` | Ranks tokenized commodities and stocks (Gold `XAU`, `NVDA`, `BRK.Bx`) for automated hedging |
| **CoinGecko Remote MCP** | `https://mcp.api.coingecko.com/mcp` (`execute`, `search_docs`) | Live sandboxed Code-Mode queries directly from the UI and backend (`/api/v1/mcp/query`) |

---

## Solana Native Stack

1. **Anchor PolicyGuard Program (`anchor/programs/tailguard_policy/src/lib.rs`):**
   - Deployed to Solana Devnet targeting **sBPFv3** via GitHub Actions ([deploy-anchor-devnet.yml](.github/workflows/deploy-anchor-devnet.yml)).
   - Enforces `max_trade_usd_cents`, rolling 24-hour `daily_spend_cap_cents`, `min_liquidity_usd`, `max_top10_bps`, and an owner-only emergency `kill_switch` inside a `PolicyConfig` PDA.
   - Writes immutable `AuditReceipt` PDAs (`validate_and_record_execution` and `log_blocked_audit`) keyed by the CoinGecko dossier hash, signable directly in Phantom from the web UI.
2. **Policy-Gated Jupiter Quote Preview & RWA Benchmark Recommendations (`backend/app/solana/jupiter.py`, `rwa_hedge.py`):**
   - Blocked or stale tokens are rejected by `PolicyGate` *before* any Jupiter quote call is issued.
   - RWA hedge items are explicitly labeled **Recommendation only (not quoted or executed)** until a user explicitly requests a Jupiter quote, and TailGuard never auto-executes Mainnet swaps or hedge positions.
3. **Solana Actions v2.1.3 (`backend/app/solana/blinks.py`, Solana Devnet Only):**
   - `GET /actions.json` and `OPTIONS/GET/POST /api/actions/tailguard/{token_address}` serve `X-Action-Version: 2.1.3` and Devnet-only `X-Blockchain-Ids: solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1` with CORS headers across all methods.
   - `POST` enforces `PolicyGate` (verdict, freshness, caps, slippage `<= 500 bps`, kill-switch, Devnet `PolicyConfig` PDA sync) and returns **Solana Devnet Anchor** transactions (`type: "transaction"`), never Mainnet transactions.
   - Manual verification: query `GET https://tailguard-six.vercel.app/actions.json` and `GET https://tailguard-six.vercel.app/api/actions/tailguard/<mint>`, or inspect with `https://dial.to/?action=solana-action:<url>&cluster=devnet` (note: third-party `dial.to` may restrict unregistered domains; the primary demo entrypoint is [tailguard-web.vercel.app](https://tailguard-web.vercel.app)).
4. **x402 Solana USDC Micropayments (`backend/app/solana/x402.py`):**
   - `GET /api/v1/x402/dossier/{token_address}` returns HTTP `402 Payment Required` with an `X-PAYMENT-REQUIRED` Solana USDC challenge (`$0.01 USDC`).
   - Retrying with an `X-PAYMENT` proof unlocks the grounded CoinGecko dossier with `X-PAYMENT-RECEIPT` and enforces single-use signature replay protection.
5. **Telegram Human-in-the-Loop Bot (`backend/app/bot/telegram_bot.py`):**
   - Async `httpx` command runner supporting `/scan`, `/inspect <CA>`, `/pnl <wallet>`, `/rwa`, and `/killswitch on|off`.

---

## Internal Security Review & Automated Verification

Internal security review notes, remediations (`TG-01` through `TG-05`), and Solana Devnet Anchor simulation logs are documented in [SECURITY_AUDIT.md](SECURITY_AUDIT.md) (this is an internal engineering log, not a third-party audit certification).

TailGuard ships with **37 automated backend tests** verified on every push by [GitHub Actions CI](.github/workflows/ci.yml):

- **`test_forensics_engine.py`** (16 tests): LP exclusion, high-cap CEX/DAO custody vs long-tail whale differentiation, Wrapped SOL holder handling, mint/freeze/honeypot hard blocks, CoinGecko `"no"`/`"unknown"` authority parsing, missing CoinGecko feeds, stale receipts, mixed fresh/stale sources, severe clock skew -> `unknown`, timezone normalization, sell-only top-trader scope & zero-liquidity denominator handling, zero/non-finite liquidity, anomalous trades, 1m volatility, and kill-switch override.
- **`test_grounding_and_redteam.py`** (11 tests): grounded claim pass, hallucinated liquidity detection, verdict-tampering override, prompt-injection detection, `REQUIRE_CONFIRMATION` on `CAUTION`, slippage boundary (`500 bps` pass vs `501 bps` reject on buy & hedge), stale/unknown freshness rejection, summary/hedge non-overclaiming regression test, invalid amount rejection, spend caps, defensive hedge exception, honest Gemini-unavailable fallback, and all 3 simulated red-team scenarios.
- **`test_rwa_hedge.py`** (1 test): RWA benchmark stability ranking and allocation scaling by risk tier.
- **`test_solana_stack.py`** (9 tests): deterministic Anchor PDA/discriminator derivation, unsigned `solders` tx serialization, quote-side spoofed-pool hijack resistance, Jupiter pre-quote refusal on blocked tokens, Jupiter upstream failure handling, strict Devnet x402 verification, cross-layer slippage/amount validation (`inspect`, `swap/prepare`, `policy`, `Blinks`), Blink BLOCK server-side `HTTP 403` + human labels, tx status validation, path-traversal protection, security headers, and Telegram kill-switch controls.

## Required Services, Environment Variables & Limitations

| Variable / Service | Required For | Behavior if Missing / Unavailable |
| :--- | :--- | :--- |
| `COINGECKO_API_KEY` | Live Solana pools, security info, top holders, top traders, wallet PnL, RWA markets | Demo/rate-limited fallback or HTTP `502`; missing sub-feeds are explicitly flagged `DATA_UNAVAILABLE` and never treated as passed |
| `GEMINI_API_KEY` | Live Gemini 3.5 structured AI explanation (`POST /api/v1/inspect/token` with `use_llm=true`) | UI displays deterministic forensics summary labeled `Deterministic Fallback (AI unavailable)`; no AI text is fabricated |
| `SOLANA_RPC_URL` (`devnet`) | Anchor `PolicyConfig` reads, tx building, Devnet SOL balance, tx confirmation status, strict x402 verification | Returns explicit RPC error; Devnet transactions are never falsely marked confirmed |
| Solana Wallet (Phantom / Solflare / Backpack / Android MWA 2.0) | Optional onchain Devnet Anchor receipts, PDA updates, and Devnet x402 payments | Public forensic audits, grounding checks, Jupiter quote previews, Blinks, and Red-Team simulations work without connecting a wallet |
| `TELEGRAM_BOT_TOKEN` | Optional self-hosted Telegram bot (`backend/app/bot/telegram_bot.py`) | Not hosted on Vercel serverless; run locally or on a worker host |

**Known Limitations:**
- Passing TailGuard's deterministic checks does not guarantee a token is free of rug-pull, smart-contract, or market risk.
- Anchor `PolicyConfig` / `AuditReceipt` PDAs enforce `max_trade_usd`, `daily_spend_cap`, `min_liquidity`, `max_top10_bps`, `kill_switch`, and `verdict` on **Solana Devnet**; `max_slippage_bps` (`500 bps` / `5.0%`) and `max_data_age_seconds` (`300s`) are enforced offchain by `PolicyGate`, FastAPI request validation, Solana Blinks, and the UI (not stored inside the current Devnet Anchor `PolicyConfig` struct).
- Jupiter `/quote` reads Mainnet Solana pools for preview only and never auto-executes Mainnet swaps.
- Sell-only top-trader detection uses CoinGecko `/top_traders` (top 10 indexed traders); "no recorded DEX buys" reflects that dataset only and cannot prove tokens were never bought on a CEX or transferred from another wallet.
- Offchain in-memory daily spend counters and x402 replay caches reset on serverless cold starts; persistent policy enforcement requires an initialized Devnet `PolicyConfig` PDA or external persistence.

---

## Core API Reference

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Service status, CoinGecko mode, MCP tool count, Anchor Program ID, PolicyGate state |
| `GET` | `/api/v1/scout/feed` | Autonomous live scan of trending and new Solana pools |
| `POST` | `/api/v1/inspect/token` | Deep CoinGecko forensics, 1m OHLCV, 7d holders, Gemini 3.5 grounded brief, RWA hedge plan |
| `GET` | `/api/v1/wallet/{address}/pnl` | Live Solana wallet realized and unrealized PnL audit |
| `GET` | `/api/v1/rwas/benchmarks` | Tokenized stocks and commodities safe-haven rankings |
| `POST` | `/api/v1/mcp/query` | Live read-only CoinGecko Remote MCP (`execute` / `search_docs`) tool call |
| `POST` | `/api/v1/solana/swap/prepare` | Policy-gated Jupiter quote preview (swap or defensive hedge benchmark; not auto-executed) |
| `GET` | `/api/v1/solana/tx/{signature}` | Verify live Solana Devnet RPC confirmation status (`submitted`, `confirmed`, `finalized`, or `failed`) |
| `GET` | `/api/v1/solana/anchor/policy/{owner}` | Derive and read live onchain `PolicyConfig` PDA state from Solana Devnet |
| `POST` | `/api/v1/solana/anchor/init-tx` | Build unsigned Anchor `initialize_policy` transaction for Phantom |
| `POST` | `/api/v1/solana/anchor/audit-tx` | Build unsigned Anchor `validate_and_record_execution` or `log_blocked_audit` tx |
| `GET/POST` | `/api/actions/tailguard/{token}` | Solana Actions / Blinks v2.1.3 endpoint |
| `GET` | `/api/v1/x402/dossier/{token}` | HTTP `402 Payment Required` pay-per-call verified dossier endpoint |
| `POST` | `/api/v1/redteam/simulate` | Live adversarial attack harness (`prompt_injection_rug`, `zero_cost_insider_trap`, `daily_cap_breach`) |

---

## Local Quickstart

### 1. Environment Setup
```bash
git clone https://github.com/nialthony/tailguard.git
cd tailguard
cp .env.example .env
# Add COINGECKO_API_KEY (Analyst/Pro) and GEMINI_API_KEY in .env
```

### 2. Backend, Live Probe & Test Suite
```bash
cd backend
uv sync --extra dev

# Verify all 12 CoinGecko Analyst endpoints + Remote MCP live
uv run python scripts/probe_coingecko.py

# Run all 37 forensic, grounding, adversarial, and Solana tests
uv run pytest -v

# Start FastAPI server (http://localhost:8000)
uv run uvicorn app.main:app --reload --port 8000
```

### 3. Web Application
```bash
cd web
npm install
npm run dev
# Open http://localhost:3000
```

### 4. Optional: Telegram Bot
```bash
cd backend
uv run python -m app.bot.telegram_bot
```

---

## Repository Layout

```text
tailguard/
├── .github/workflows/
│   ├── ci.yml                       # Automated pytest + Next.js production build CI
│   └── deploy-anchor-devnet.yml     # Agave sBPFv3 build & Solana Devnet QUIC deploy
├── anchor/
│   ├── Anchor.toml
│   └── programs/tailguard_policy/
│       └── src/lib.rs               # Anchor 0.31 PolicyConfig & AuditReceipt PDA program
├── backend/
│   ├── app/
│   │   ├── coingecko/               # Async Analyst API client + Remote MCP client
│   │   ├── engine/                  # ForensicsEngine, GroundingAuditor, RWAHedgeAnalyzer
│   │   ├── agent/                   # GeminiReasoner, PolicyGate, TailGuardScout
│   │   ├── solana/                  # Anchor bridge (solders), JupiterRouter, Blinks, x402Gate
│   │   ├── bot/                     # Async Telegram Human-in-the-Loop Bot
│   │   └── main.py                  # FastAPI server
│   ├── scripts/probe_coingecko.py   # Live CoinGecko Analyst + MCP diagnostic probe
│   ├── tests/                       # 21 forensic, red-team, and Solana unit tests
│   ├── Dockerfile                   # Container image for Docker / VPS / Railway / HF Spaces
│   ├── pyproject.toml               # uv dependency manifest + Vercel FastAPI entrypoint
│   └── vercel.json                  # Vercel Python serverless configuration
├── web/
│   ├── public/brand/                # Production TailGuard Stepped Aegis brand assets
│   └── src/
│       ├── app/                     # Next.js 15 App Router (Guarded Swap centerpiece)
│       ├── components/              # ForensicCharts, McpConsoleCard, TokenPicker, RedTeam, Explore, x402
│       └── lib/                     # Typed API client & Phantom Devnet transaction signer
└── logo/                            # Brand guidelines & master visual identity assets
```

---

## License

MIT License. See [LICENSE](LICENSE) for details.

Built solo by [Dhanial Anthony (nialthony.xyz)](https://nialthony.xyz) for **Long Tail: a CoinGecko API Hackathon on Solana**.
