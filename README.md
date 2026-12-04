<p align="center">
  <img src="logo/tailguard-logo-horizontal-dark.png" alt="TailGuard: Policy-Guarded Long-Tail Forensics and Execution Agent on Solana" width="680" />
</p>

<p align="center">
  <strong>Autonomous, policy-guarded long-tail forensics, RWA auto-hedging, and execution firewall on Solana.</strong><br />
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
  <a href="https://tailguard-web.vercel.app"><strong>Live Web App</strong></a> &nbsp;|&nbsp;
  <a href="https://tailguard-six.vercel.app/docs"><strong>Swagger API</strong></a> &nbsp;|&nbsp;
  <a href="https://dial.to/?action=solana-action%3Ahttps%3A%2F%2Ftailguard-six.vercel.app%2Fapi%2Factions%2Ftailguard%2FJUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"><strong>Live Solana Blink (dial.to)</strong></a> &nbsp;|&nbsp;
  <a href="https://solscan.io/account/9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM?cluster=devnet"><strong>Anchor Program (Solscan Devnet)</strong></a>
</p>

---

## Overview

Most crypto trading agents wrap a language model around a spot-price endpoint and hand it execution access. When fed newly launched Solana pools, those agents hallucinate liquidity, miss insider distribution, and fold under prompt injection.

**TailGuard separates reasoning from enforcement.** A deterministic forensics engine evaluates live **CoinGecko Analyst API** onchain datasets and **CoinGecko Remote MCP** tool calls first, audits every **Gemini 3.5** output against raw SHA-256 data receipts, and gates every Solana swap behind both an offchain **PolicyGate** and a live **Anchor PolicyGuard** program on Solana Devnet.

If a token fails forensic checks (active mint/freeze authority, honeypot flag, thin liquidity, non-LP whale concentration, or zero-cost insider dumping), TailGuard blocks the entry before Jupiter is called and routes defensive capital into tokenized safe-haven RWAs (such as Tokenized Gold or xStocks).

---

## Live Deployments & Onchain Verification

Every component listed below is deployed and verifiable right now:

| Component | Target / Identifier | Verification Link |
| :--- | :--- | :--- |
| **Web Application** | Next.js 15 + Tailwind v4 (Vercel) | [tailguard-web.vercel.app](https://tailguard-web.vercel.app) |
| **FastAPI Backend** | Python 3.12 + `uv` (Vercel) | [tailguard-six.vercel.app/health](https://tailguard-six.vercel.app/health) · [Swagger Docs](https://tailguard-six.vercel.app/docs) |
| **Solana Actions / Blinks** | Spec v2.1.3 (`actions.json` + live card) | [actions.json](https://tailguard-six.vercel.app/actions.json) · [Open in dial.to](https://dial.to/?action=solana-action%3Ahttps%3A%2F%2Ftailguard-six.vercel.app%2Fapi%2Factions%2Ftailguard%2FJUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN) |
| **x402 Micropayment Endpoint** | HTTP `402 Payment Required` (`$0.01 USDC`) | [GET /api/v1/x402/dossier/JUP...](https://tailguard-six.vercel.app/api/v1/x402/dossier/JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN) |
| **Anchor Program (sBPFv3)** | `9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM` | [Solscan Devnet Account](https://solscan.io/account/9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM?cluster=devnet) |
| **Live `PolicyConfig` PDA** | `3FpTn8cTXppyaGRHQSWcmm9DgsKxms5GzVaUk77cjdxH` | [Solscan Devnet PDA](https://solscan.io/account/3FpTn8cTXppyaGRHQSWcmm9DgsKxms5GzVaUk77cjdxH?cluster=devnet) |
| **Verified `initialize_policy` Tx** | `5Z82Bj6r...SQeisvY` | [Solscan Devnet Tx](https://solscan.io/tx/5Z82Bj6ruNgQmgxGZz65WcPzv5pkB7UsMw3SAV3pD5arVkCbwCo2U94HrhAob8wZA152uwhKcAJ8ZkuMzSQeisvY?cluster=devnet) |
| **Verified `log_blocked_audit` Tx** | `wh8hzWXD...aEsgzf` (`AuditReceipt` PDA `DZiEFAA9...XYZR`) | [Solscan Devnet Tx](https://solscan.io/tx/wh8hzWXDCyfkYziLNPXapDn3vVwxBFs7cVFoyWm61KMxMfGHSw3m8uwiKo8VBP97kTnMfPxPrYpNUYrQcaEsgzf?cluster=devnet) |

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
        B1["ForensicsEngine\n(Zero-Cost Insider Dump + 7 Hard Rules)"]
        B2["RWAHedgeAnalyzer\n(Safe-Haven Stability Ranking)"]
        B3["Gemini 3.5 Reasoner\n(Structured JSON Claims)"]
        B4["GroundingAuditor\n(SHA-256 Receipt & Anti-Injection Check)"]
        B5["PolicyGate\n(Caps, Slippage, Kill-Switch)"]
    end

    subgraph SOL["Solana Native Execution & Distribution"]
        C1["Anchor PolicyGuard Program\n(Devnet sBPFv3 PDAs)"]
        C2["Jupiter Swap & RWA Auto-Hedge Router"]
        C3["Solana Actions & Blinks v2.1.3"]
        C4["x402 USDC Pay-Per-Call Gate"]
        C5["Next.js Guarded Swap UI + Telegram Bot"]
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
| **Zero-Cost Insider Dump Detector** | `/onchain/networks/solana/tokens/{addr}/top_traders` | Flags wallets selling large USD volume with `total_buy_count == 0` (insider/dev/airdrop dumps) |
| **Wallet PnL Forensics** | `/onchain/wallets/{addr}/pnl?networks=solana` | Audits any Solana wallet's realized and unrealized long-tail PnL |
| **Tokenized RWAs & Safe-Havens** | `/rwas/markets`, `/rwas/{id}` | Ranks tokenized commodities and stocks (Gold `XAU`, `NVDA`, `BRK.Bx`) for automated hedging |
| **CoinGecko Remote MCP** | `https://mcp.api.coingecko.com/mcp` (`execute`, `search_docs`) | Live sandboxed Code-Mode queries directly from the UI and backend (`/api/v1/mcp/query`) |

---

## Solana Native Stack

1. **Anchor PolicyGuard Program (`anchor/programs/tailguard_policy/src/lib.rs`):**
   - Deployed to Solana Devnet targeting **sBPFv3** via GitHub Actions ([deploy-anchor-devnet.yml](.github/workflows/deploy-anchor-devnet.yml)).
   - Enforces `max_trade_usd_cents`, rolling 24-hour `daily_spend_cap_cents`, `min_liquidity_usd`, `max_top10_bps`, and an owner-only emergency `kill_switch` inside a `PolicyConfig` PDA.
   - Writes immutable `AuditReceipt` PDAs (`validate_and_record_execution` and `log_blocked_audit`) keyed by the CoinGecko dossier hash, signable directly in Phantom from the web UI.
2. **Policy-Gated Jupiter Swap & RWA Auto-Hedge (`backend/app/solana/jupiter.py`):**
   - Blocked tokens are rejected by `PolicyGate` *before* any Jupiter quote call is issued.
   - Defensive hedges (`side=hedge`) remain permitted on blocked tokens (unless the emergency kill-switch is engaged) so traders can rotate exposure to Tokenized Gold, xStocks, or USDC.
3. **Solana Actions & Blinks v2.1.3 (`backend/app/solana/blinks.py`):**
   - `GET /actions.json` and `GET/POST /api/actions/tailguard/{token_address}` dynamically adapt buttons to the forensic verdict.
   - Blocked tokens automatically strip all buy actions from the Blink card and reject crafted `POST` buy requests server-side, leaving only defensive RWA hedging and onchain receipt logging.
4. **x402 Solana USDC Micropayments (`backend/app/solana/x402.py`):**
   - `GET /api/v1/x402/dossier/{token_address}` returns HTTP `402 Payment Required` with an `X-PAYMENT-REQUIRED` Solana USDC challenge (`$0.01 USDC`).
   - Retrying with an `X-PAYMENT` proof unlocks the grounded CoinGecko dossier with `X-PAYMENT-RECEIPT` and enforces single-use signature replay protection.
5. **Telegram Human-in-the-Loop Bot (`backend/app/bot/telegram_bot.py`):**
   - Async `httpx` command runner supporting `/scan`, `/inspect <CA>`, `/pnl <wallet>`, `/rwa`, and `/killswitch on|off`.

---

## Adversarial Security & Automated Verification

Full findings, fixes, and live Solana Devnet onchain Anchor error-code proofs are documented in [SECURITY_AUDIT.md](SECURITY_AUDIT.md).

TailGuard ships with **21 automated tests** verified on every push by [GitHub Actions CI](.github/workflows/ci.yml):

- **`test_forensics_engine.py`** (7 tests): LP exclusion from non-LP top-10 concentration, mint/freeze/honeypot hard blocks, low-liquidity rugs, zero-cost insider dump detection, anomalous trade spikes, 1m volatility flags, and kill-switch override.
- **`test_grounding_and_redteam.py`** (7 tests): grounded claim pass, hallucinated liquidity detection, verdict-tampering override, prompt-injection detection, per-trade and cumulative daily spend caps, slippage caps, defensive hedge exception, and all 3 live red-team scenarios.
- **`test_rwa_hedge.py`** (1 test): safe-haven stability ranking and allocation scaling by risk tier.
- **`test_solana_stack.py`** (6 tests): deterministic Anchor PDA/discriminator derivation, unsigned `solders` transaction serialization, Jupiter pre-quote refusal on blocked tokens, x402 HTTP 402 challenge + replay rejection, Solana Blinks spec headers, and Telegram kill-switch controls.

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
| `POST` | `/api/v1/solana/swap/prepare` | Policy-gated Jupiter swap or RWA auto-hedge quote and transaction builder |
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

# Run all 21 forensic, adversarial, and Solana tests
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
