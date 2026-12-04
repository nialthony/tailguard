# TailGuard — Autonomous Policy-Guarded Long-Tail & RWA Agent on Solana

> Built for **Long Tail: a CoinGecko API Hackathon on Solana** (*Track: AI Agents*)

### Live Production Deployments (Try Now)
- **Live Web App:** [https://tailguard-web.vercel.app](https://tailguard-web.vercel.app)
- **Live FastAPI Backend & Swagger:** [https://tailguard-six.vercel.app/docs](https://tailguard-six.vercel.app/docs) ([`/health`](https://tailguard-six.vercel.app/health))
- **Live Solana Blink (`dial.to`):** [Inspect JUP Blink on Dialect](https://dial.to/?action=solana-action%3Ahttps%3A%2F%2Ftailguard-six.vercel.app%2Fapi%2Factions%2Ftailguard%2FJUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN)
- **Live Anchor PolicyGuard (Solana Devnet sBPFv3):** [`9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM`](https://solscan.io/account/9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM?cluster=devnet)

**TailGuard** is an autonomous, zero-hallucination Solana long-tail forensics and guarded execution agent powered by the **CoinGecko Analyst API** + **CoinGecko Remote MCP Server** and enforced natively on **Solana** via an **Anchor PolicyGuard program**, **Jupiter routing**, **Solana Actions/Blinks**, **x402 USDC micropayments**, and a **Human-in-the-Loop Telegram Bot**.

---

## Why TailGuard?
90% of crypto AI agents are unverified LLM wrappers that hallucinate liquidity, get tricked by prompt injection, and buy rugs. **TailGuard separates reasoning from enforcement**:
1. **CoinGecko Analyst+ Deep Ingestion (`7+ endpoints + Remote MCP`):**
   - Onchain Solana Trending & New Pools (`/onchain/networks/solana/trending_pools`, `/new_pools`)
   - Recent Pool Trades with built-in anomaly flags (`/pools/{pool}/trades` → `is_anomalous`)
   - Minute-Level OHLCV Volatility (`/pools/{pool}/ohlcv/minute`)
   - Token Security, Authorities, Launchpad Graduation & GT Score (`/tokens/{addr}/info`)
   - Non-LP Holder Concentration & 7-Day Holder Trend (`/top_holders`, `/holders_chart`)
   - **Zero-Cost Insider Dump Detector** via `/top_traders` (flags wallets dumping thousands of USD with `0` onchain buys)
   - Solana Wallet PnL Audits (`/onchain/wallets/{addr}/pnl?networks=solana`)
   - **Tokenized Stocks, ETFs & Commodities Safe-Havens** (`/rwas/markets`) for automated defensive hedging
   - **CoinGecko Remote MCP Server** (`https://mcp.api.coingecko.com/mcp`, Streamable HTTP JSON-RPC 2.0)
2. **Zero-Hallucination Grounding Auditor:**
   - Every Gemini 3.5 structured brief is deterministically cross-checked against raw CoinGecko SHA-256 provenance receipts. Any hallucinated metric, verdict weakening, or prompt-injection override is immediately caught and hard-overridden.
3. **4-Layer Native Solana Stack:**
   - **Anchor Onchain PolicyGuard (`anchor/programs/tailguard_policy/src/lib.rs`):** Enforces per-trade caps, rolling 24h daily spend caps, min liquidity, max top-10 concentration, emergency kill-switch, and immutable `AuditReceipt` PDAs onchain.
   - **Policy-Gated Jupiter Swap & RWA Auto-Hedge:** Blocked tokens are rejected *before* hitting Jupiter; defensive hedges route into Tokenized Gold / xStocks / USDC.
   - **Solana Actions & Blinks (Spec v2.1.3):** `/actions.json` + `/api/actions/tailguard/{token}` — blocked tokens automatically strip buy buttons and only expose defensive RWA hedging + onchain receipt logging.
   - **x402 Solana USDC Micropayments:** `/api/v1/x402/dossier/{token}` returns HTTP `402 Payment Required` (`$0.01 USDC`) with Solana tx verification and replay protection so external agents can buy grounded dossiers.

---

## Live Solana Devnet Deployment (sBPFv3 Verified)

The `tailguard_policy` Anchor program is deployed and verified live on **Solana Devnet** (compiled for sBPFv3):

- **Program ID:** [`9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM`](https://solscan.io/account/9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM?cluster=devnet)
- **Live `PolicyConfig` PDA:** [`3FpTn8cTXppyaGRHQSWcmm9DgsKxms5GzVaUk77cjdxH`](https://solscan.io/account/3FpTn8cTXppyaGRHQSWcmm9DgsKxms5GzVaUk77cjdxH?cluster=devnet)
- **Verified `initialize_policy` Tx:** [`5Z82Bj6r...SQeisvY`](https://solscan.io/tx/5Z82Bj6ruNgQmgxGZz65WcPzv5pkB7UsMw3SAV3pD5arVkCbwCo2U94HrhAob8wZA152uwhKcAJ8ZkuMzSQeisvY?cluster=devnet)
- **Verified `log_blocked_audit` Tx (`AuditReceipt` PDA `DZiEFAA9...XYZR`):** [`wh8hzWXD...aEsgzf`](https://solscan.io/tx/wh8hzWXDCyfkYziLNPXapDn3vVwxBFs7cVFoyWm61KMxMfGHSw3m8uwiKo8VBP97kTnMfPxPrYpNUYrQcaEsgzf?cluster=devnet)

---

## Architecture

```text
d:\long-tail-hackathon\
├── backend/
│   ├── app/
│   │   ├── coingecko/       # Async Analyst API client (TTL cache + SHA-256 receipts) & Remote MCP client
│   │   ├── engine/          # Deterministic Forensics, Zero-Hallucination Grounding Auditor, RWA Hedge Analyzer
│   │   ├── agent/           # Gemini 3.5 Grounded Reasoner, Hard PolicyGate, Autonomous Scout & Red-Team Simulator
│   │   ├── solana/          # Anchor PDA/tx bridge (solders), Jupiter Router, Solana Blinks, x402 USDC Gate
│   │   ├── bot/             # Async Telegram Human-in-the-Loop Bot
│   │   └── main.py          # FastAPI API Server
│   ├── scripts/             # Live CoinGecko Analyst + MCP diagnostic probe
│   └── tests/               # 21 automated forensic, adversarial red-team, & Solana security tests
├── anchor/
│   └── programs/tailguard_policy/src/lib.rs   # Anchor 0.30 PolicyConfig & AuditReceipt PDA program
└── web/                     # Next.js 15 + Tailwind v4 Mission Control Terminal UI
```

---

## Quickstart (Judge Verification in < 2 Minutes)

### 1. Configure Environment
```bash
cp .env.example .env
# Add your COINGECKO_API_KEY (Analyst/Pro) and GEMINI_API_KEY
```

### 2. Run Backend & Security Test Suite
```bash
cd backend
uv sync --extra dev

# Verify live CoinGecko Analyst + MCP connectivity
uv run python scripts/probe_coingecko.py

# Run all 21 forensic, adversarial red-team, Anchor, Jupiter, Blink & x402 tests
uv run pytest -v

# Start FastAPI server (http://localhost:8000)
uv run uvicorn app.main:app --reload --port 8000
```

### 3. Run Web Mission Control UI
```bash
cd web
npm install
npm run dev
# Open http://localhost:3000
```

### 4. Optional: Run Telegram Bot
```bash
cd backend
uv run python -m app.bot.telegram_bot
```

---

## Production Cloud Deployment

### Backend (Render Blueprint / Railway / Docker)
1. **Render (1-Click Blueprint):** Connect `https://github.com/nialthony/tailguard` as a Blueprint using `render.yaml` and fill in `COINGECKO_API_KEY` + `GEMINI_API_KEY`.
2. **Railway / Docker VPS:** Point Root Directory to `backend/` (uses `backend/Dockerfile`, binds `0.0.0.0:$PORT`, sets `CORS_ORIGINS=*`).
3. Verify `https://<your-backend-url>/health` and `https://<your-backend-url>/actions.json`.

### Frontend (Vercel)
1. Import `https://github.com/nialthony/tailguard` in Vercel with **Root Directory** set to `web`.
2. Add environment variable `NEXT_PUBLIC_API_BASE_URL=https://<your-backend-url>`.
3. Deploy and test live Solana Blinks directly via the **Open in dial.to** button inside the Swap & Guard view.

---

## Key Demo Flows (3-Minute Walkthrough)
1. **Live Autonomous Solana Scout:** Scan trending/new Solana DEX pools and inspect a real `BLOCK` token caught via CoinGecko's `/top_traders` **Zero-Cost Insider Dump** signature + mint/freeze authority + 7 SHA-256 receipts.
2. **Red-Team Attack Lab:** Click **Prompt Injection + Honeypot Rug**, **Zero-Cost Insider Dump Trap**, and **Spend Cap Bypass** to watch TailGuard catch hallucinations and reject execution deterministically.
3. **Solana Execution & Blinks:** Attempt a guarded Jupiter buy on a blocked token (rejected by PolicyGate), then trigger **Auto-Hedge → Tokenized Gold (XAU)**, preview the live **Solana Blink Card**, and build an unsigned **Anchor AuditReceipt PDA** transaction.
4. **x402 Agent Commerce & Wallet PnL:** Execute the 3-step HTTP `402` → Pay `$0.01 USDC` (`200 OK`) → Replay Attack (`402 Rejected`) flow, and audit any Solana wallet's PnL live via CoinGecko Analyst+.

