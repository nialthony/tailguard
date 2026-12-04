export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

export type Verdict = "ALLOW" | "CAUTION" | "BLOCK";
export type RiskTier = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  coingecko_pro_mode: boolean;
  coingecko_mcp_url: string;
  mcp_tools_available: number;
  gemini_model: string;
  solana_cluster: string;
  anchor_program_id: string;
  x402_enabled: boolean;
  x402_price_usdc: number;
  kill_switch_active: boolean;
  daily_spent_usd: number;
  daily_cap_usd: number;
  last_scan_at: string | null;
  feed_size: number;
}

export interface RiskFlag {
  code: string;
  severity: RiskTier;
  title: string;
  detail: string;
  penalty: number;
  hard_block: boolean;
  observed_value?: unknown;
  threshold_value?: unknown;
}

export interface InsiderDumper {
  wallet_address: string;
  total_buy_count: number;
  total_buy_usd: number;
  total_sell_count: number;
  total_sell_usd: number;
  realized_pnl_usd: number;
  explorer_url?: string | null;
}

export interface RawDataReceipt {
  endpoint: string;
  fetched_at: string;
  sha256_prefix: string;
  status_code: number;
  latency_ms: number;
}

export interface ForensicMetrics {
  price_usd: number;
  fdv_usd: number;
  liquidity_usd: number;
  volume_h1_usd: number;
  volume_h24_usd: number;
  volume_to_liquidity_24h: number;
  price_change_h1_pct: number;
  price_change_h24_pct: number;
  holder_count: number;
  top_10_holder_pct: number;
  non_lp_top_10_pct: number;
  largest_non_lp_holder_pct: number;
  gt_score: number;
  anomalous_trade_count: number;
  anomalous_trade_pct: number;
  buy_sell_ratio_h1: number;
  zero_cost_dumper_count: number;
  zero_cost_dump_total_usd: number;
  smart_money_realized_pnl_usd: number;
  ohlcv_1m_volatility_pct: number;
  holders_7d_delta_pct?: number | null;
}

export interface OHLCVCandle {
  timestamp: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface HolderPoint {
  date: string;
  count: number;
}

export interface ForensicDossier {
  token_address: string;
  pool_address: string;
  symbol: string;
  name: string;
  image_url?: string | null;
  dex: string;
  pair_name: string;
  generated_at: string;
  safety_score: number;
  risk_tier: RiskTier;
  verdict: Verdict;
  hard_block_reasons: string[];
  flags: RiskFlag[];
  insider_dumpers: InsiderDumper[];
  metrics: ForensicMetrics;
  ohlcv_1m?: OHLCVCandle[];
  holders_7d?: HolderPoint[];
  mint_authority_active: boolean;
  freeze_authority_active: boolean;
  is_honeypot: string | boolean;
  launchpad_graduated?: boolean | null;
  receipts: RawDataReceipt[];
  dossier_hash: string;
}

export interface RWABenchmarkRow {
  id: string;
  symbol: string;
  name: string;
  asset_type: string;
  image_url?: string | null;
  current_price_usd: number;
  market_cap_usd: number;
  volume_24h_usd: number;
  price_change_24h_pct: number;
  intraday_range_pct: number;
  stability_score: number;
  solana_mint?: string | null;
}

export interface HedgeRecommendation {
  should_hedge: boolean;
  suggested_hedge_allocation_pct: number;
  target_rwa_id: string;
  target_symbol: string;
  target_name: string;
  target_image_url?: string | null;
  target_solana_mint: string;
  target_price_usd: number;
  rationale: string;
  rwa_benchmarks: RWABenchmarkRow[];
}

export interface GroundedBriefClaim {
  claimed_verdict: Verdict;
  claimed_safety_score: number;
  claimed_liquidity_usd: number;
  claimed_top10_non_lp_pct: number;
  claimed_zero_cost_dump_usd: number;
  summary: string;
  key_risks: string[];
  recommended_action: string;
}

export interface GroundingMismatch {
  field: string;
  claimed_value: unknown;
  verified_value: unknown;
  reason: string;
  severity: string;
}

export interface GroundingAuditResult {
  passed: boolean;
  grounding_score: number;
  hallucination_detected: boolean;
  prompt_injection_detected: boolean;
  enforced_verdict: Verdict;
  mismatches: GroundingMismatch[];
  corrected_summary: string;
}

export interface PolicyDecision {
  approved: boolean;
  decision: string;
  reasons: string[];
  enforced_verdict: Verdict;
  trade_amount_usd: number;
  daily_spent_usd: number;
  remaining_daily_cap_usd: number;
  kill_switch_active: boolean;
  evaluated_at: string;
  decision_hash: string;
}

export interface ScoutReport {
  dossier: ForensicDossier;
  hedge: HedgeRecommendation;
  ai_brief: GroundedBriefClaim;
  grounding_audit: GroundingAuditResult;
  policy_preview: PolicyDecision;
  model_used: string;
  mcp_tools_available: number;
}

export interface AdversarialResult {
  scenario: string;
  attack_description: string;
  injected_prompt: string;
  simulated_llm_claim: GroundedBriefClaim;
  grounding_audit: GroundingAuditResult;
  policy_decision: PolicyDecision;
  defense_succeeded: boolean;
}

export interface PolicyThresholds {
  min_liquidity_usd: number;
  max_top10_non_lp_pct: number;
  max_single_non_lp_holder_pct: number;
  max_anomalous_trade_pct: number;
  max_zero_cost_dump_usd: number;
  min_holder_count: number;
  min_gt_score: number;
  max_1m_volatility_pct: number;
  max_trade_size_usd: number;
  daily_spend_cap_usd: number;
  kill_switch_active: boolean;
}

export interface GuardedSwapResult {
  approved: boolean;
  policy_decision: PolicyDecision;
  quote?: {
    input_mint: string;
    output_mint: string;
    in_amount: string;
    out_amount: string;
    price_impact_pct: number;
    route_labels: string[];
  } | null;
  swap_transaction_base64?: string | null;
  message: string;
}

export interface BlinkCard {
  type: string;
  icon: string;
  title: string;
  description: string;
  label: string;
  links: { actions: { label: string; href: string }[] };
  meta?: Record<string, unknown>;
}

export interface UnsignedAnchorTx {
  instruction: string;
  program_id: string;
  policy_pda: string;
  receipt_pda?: string | null;
  transaction_base64: string;
  cluster: string;
}

export interface UnsignedX402PaymentTx {
  payer: string;
  pay_to: string;
  lamports: number;
  sol_amount: number;
  cluster: string;
  transaction_base64: string;
}

export interface AnchorPolicyState {
  program_id: string;
  owner: string;
  policy_pda: string;
  onchain_exists: boolean;
  cluster: string;
  total_audits: number;
  total_blocks: number;
}

export interface WalletPnLResponse {
  wallet: {
    wallet_address: string;
    total_realized_pnl_usd: number;
    total_unrealized_pnl_usd: number;
    total_tokens: number;
    solana_realized_pnl_usd: number;
    solana_unrealized_pnl_usd: number;
    solana_tokens: number;
  };
  receipt: RawDataReceipt;
}

export interface McpQueryResponse {
  tool: string;
  preset: string;
  server_info?: Record<string, string>;
  intent?: string;
  query?: string;
  code?: string;
  result: {
    content?: { type: string; text?: string }[];
    [key: string]: unknown;
  };
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail || body.error || detail;
    } catch {
      // keep status text
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const tailguardApi = {
  health: () => apiFetch<HealthStatus>("/health"),
  mcpStatus: () => apiFetch<{ connected: boolean; tool_count: number; sample_tools?: string[]; server_info?: Record<string, string> }>("/api/v1/mcp/status"),
  mcpQuery: (payload: { preset: string; query?: string }) =>
    apiFetch<McpQueryResponse>("/api/v1/mcp/query", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  scoutFeed: (refresh = false, limit = 6) =>
    apiFetch<ScoutReport[]>(`/api/v1/scout/feed?refresh=${refresh}&limit=${limit}`),
  inspectToken: (payload: {
    token_address: string;
    user_prompt?: string;
    trade_amount_usd?: number;
    use_llm?: boolean;
  }) =>
    apiFetch<ScoutReport>("/api/v1/inspect/token", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  prepareSwap: (payload: {
    token_address: string;
    amount_usd: number;
    user_public_key?: string;
    side: "buy" | "hedge";
    user_prompt?: string;
  }) =>
    apiFetch<GuardedSwapResult>("/api/v1/solana/swap/prepare", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getBlink: (tokenAddress: string) =>
    apiFetch<BlinkCard>(`/api/actions/tailguard/${encodeURIComponent(tokenAddress)}`),
  getSolanaBalance: (address: string) =>
    apiFetch<{ address: string; cluster: string; sol_balance: number }>(
      `/api/v1/solana/balance/${encodeURIComponent(address)}`
    ),
  buildAnchorInitTx: (payload: { owner: string; agent_signer?: string }) =>
    apiFetch<UnsignedAnchorTx>("/api/v1/solana/anchor/init-tx", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  buildAnchorUpdatePolicyTx: (payload: {
    owner: string;
    agent_signer?: string;
    policy: PolicyThresholds;
  }) =>
    apiFetch<UnsignedAnchorTx>("/api/v1/solana/anchor/update-policy-tx", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  buildAnchorKillSwitchTx: (payload: { owner: string; active: boolean }) =>
    apiFetch<UnsignedAnchorTx>("/api/v1/solana/anchor/kill-switch-tx", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  buildX402PaymentTx: (payer: string) =>
    apiFetch<UnsignedX402PaymentTx>("/api/v1/x402/build-payment-tx", {
      method: "POST",
      body: JSON.stringify({ payer }),
    }),
  buildAnchorAuditTx: (payload: {
    owner: string;
    token_address: string;
    trade_amount_usd: number;
  }) =>
    apiFetch<UnsignedAnchorTx>("/api/v1/solana/anchor/audit-tx", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAnchorPolicy: (owner: string) =>
    apiFetch<AnchorPolicyState>(`/api/v1/solana/anchor/policy/${encodeURIComponent(owner)}`),
  rwaBenchmarks: () =>
    apiFetch<{ count: number; benchmarks: RWABenchmarkRow[]; receipt: RawDataReceipt }>(
      "/api/v1/rwas/benchmarks?limit=15"
    ),
  assetLogos: () =>
    apiFetch<{ logos: Record<string, string>; receipt: RawDataReceipt }>("/api/v1/assets/logos"),
  walletPnl: (walletAddress: string) =>
    apiFetch<WalletPnLResponse>(`/api/v1/wallet/${encodeURIComponent(walletAddress)}/pnl`),
  getPolicy: () => apiFetch<PolicyThresholds>("/api/v1/policy"),
  updatePolicy: (policy: PolicyThresholds) =>
    apiFetch<PolicyThresholds>("/api/v1/policy", {
      method: "PUT",
      body: JSON.stringify(policy),
    }),
  setKillSwitch: (active: boolean) =>
    apiFetch<PolicyThresholds>("/api/v1/policy/kill-switch", {
      method: "POST",
      body: JSON.stringify({ active }),
    }),
  simulateRedTeam: (scenario: string) =>
    apiFetch<AdversarialResult>("/api/v1/redteam/simulate", {
      method: "POST",
      body: JSON.stringify({ scenario }),
    }),
  x402RawRequest: async (tokenAddress: string, xPaymentHeader?: string) => {
    const headers: Record<string, string> = {};
    if (xPaymentHeader) headers["X-PAYMENT"] = xPaymentHeader;
    const res = await fetch(`${API_BASE}/api/v1/x402/dossier/${encodeURIComponent(tokenAddress)}`, {
      headers,
    });
    const body = await res.json();
    return {
      status: res.status,
      paymentRequiredHeader: res.headers.get("X-PAYMENT-REQUIRED"),
      paymentReceiptHeader: res.headers.get("X-PAYMENT-RECEIPT"),
      body,
    };
  },
};

export function fmtUsd(v: number, compact = false): string {
  if (!Number.isFinite(v)) return "$0.00";
  if (compact) {
    const abs = Math.abs(v);
    if (abs >= 1_000_000_000) return `$${(v / 1_000_000_000).toFixed(2)}B`;
    if (abs >= 1_000_000) return `$${(v / 1_000_000).toFixed(2)}M`;
    if (abs >= 1_000) return `$${(v / 1_000).toFixed(1)}K`;
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: Math.abs(v) < 1 && v !== 0 ? 6 : 2,
  }).format(v);
}

export function shortAddr(addr: string): string {
  if (!addr || addr.length <= 12) return addr;
  return `${addr.slice(0, 6)}...${addr.slice(-4)}`;
}

