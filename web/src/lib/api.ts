export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

export type Verdict = "ALLOW" | "CAUTION" | "BLOCK" | "UNKNOWN";
export type RiskTier = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
export type FindingCategory = "OBSERVED_RISK" | "WARNING" | "UNKNOWN";

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  coingecko_pro_mode: boolean;
  coingecko_configured?: boolean;
  coingecko_mcp_url: string;
  mcp_tools_available: number;
  gemini_model: string;
  gemini_configured?: boolean;
  solana_cluster: string;
  anchor_program_id: string;
  x402_enabled: boolean;
  x402_price_usdc: number;
  x402_devnet_onchain_strict?: boolean;
  kill_switch_active: boolean;
  daily_spent_usd: number;
  daily_cap_usd: number;
  max_trade_size_usd?: number;
  max_slippage_bps?: number;
  max_data_age_seconds?: number;
  persistence_mode?: string;
  last_scan_at: string | null;
  feed_size: number;
}

export interface RiskFlag {
  code: string;
  category?: FindingCategory | string;
  severity: RiskTier;
  title: string;
  detail: string;
  scope_note?: string | null;
  penalty: number;
  hard_block: boolean;
  observed_value?: unknown;
  threshold_value?: unknown;
  data_source?: string;
  observed_at?: string | null;
  evidence_ref?: string | null;
}

export interface Token2022ExtensionFinding {
  extension: string;
  risk_level: string;
  hard_block: boolean;
  summary: string;
}

export interface SolanaTokenSecuritySnapshot {
  mint_address: string;
  rpc_verified: boolean;
  rpc_error?: string | null;
  token_program_id?: string | null;
  token_standard: "spl-token" | "token-2022" | "unknown" | string;
  is_token_2022: boolean;
  decimals?: number | null;
  mint_authority?: string | null;
  freeze_authority?: string | null;
  mint_authority_status: string;
  freeze_authority_status: string;
  extensions: string[];
  risky_extensions: Token2022ExtensionFinding[];
  transfer_fee_bps?: number | null;
  permanent_delegate?: string | null;
  transfer_hook_program?: string | null;
  default_account_state?: string | null;
  fetched_at: string;
  evidence_ref?: string | null;
}

export interface StructuredRiskAssessment {
  verdict: "ALLOW" | "WARN" | "BLOCK" | "UNKNOWN" | string;
  severity: RiskTier;
  evidence_coverage: number;
  confidence: "LOW" | "MEDIUM" | "HIGH" | string;
  data_freshness: "FRESH" | "STALE" | "UNKNOWN" | string;
  observed_risk_count: number;
  warning_count: number;
  unknown_count: number;
  contradiction_detected: boolean;
  onchain_rpc_verified: boolean;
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
  market_cap_usd?: number | null;
  liquidity_usd: number;
  volume_m5_usd?: number;
  volume_h1_usd: number;
  volume_h24_usd: number;
  volume_to_liquidity_24h: number;
  volume_acceleration_ratio?: number | null;
  price_change_h1_pct: number;
  price_change_h24_pct: number;
  buys_h1?: number;
  sells_h1?: number;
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
  pool_created_at?: string | null;
  pool_age_hours?: number | null;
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
  decimals?: number;
  image_url?: string | null;
  dex: string;
  pair_name: string;
  pool_source_endpoint?: string;
  generated_at: string;
  data_oldest_fetched_at?: string | null;
  freshness_status?: "fresh" | "stale" | "unknown" | string;
  safety_score: number;
  risk_tier: RiskTier;
  verdict: Verdict;
  hard_block_reasons: string[];
  flags: RiskFlag[];
  insider_dumpers: InsiderDumper[];
  top_traders_sampled?: number;
  metrics: ForensicMetrics;
  ohlcv_1m?: OHLCVCandle[];
  holders_7d?: HolderPoint[];
  mint_authority_active: boolean;
  freeze_authority_active: boolean;
  mint_authority_status?: "active" | "revoked" | "unknown" | string;
  freeze_authority_status?: "active" | "revoked" | "unknown" | string;
  is_honeypot: string | boolean;
  launchpad_graduated?: boolean | null;
  data_missing_sources?: string[];
  data_stale_sources?: string[];
  data_freshness_seconds?: number | null;
  clock_skew_detected?: boolean;
  scoring_methodology_note?: string;
  receipts: RawDataReceipt[];
  onchain_security?: SolanaTokenSecuritySnapshot | null;
  assessment?: StructuredRiskAssessment | null;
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
  status?: "recommendation_only" | string;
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
  metadata_injection_detected?: boolean;
  ai_overridden?: boolean;
  enforced_verdict: Verdict;
  mismatches: GroundingMismatch[];
  corrected_summary: string;
}

export interface PolicyDecision {
  approved: boolean;
  decision: string;
  action?: "ALLOW" | "REQUIRE_CONFIRMATION" | "BLOCK" | string;
  confirmation_required?: boolean;
  reasons: string[];
  warnings?: string[];
  enforced_verdict: Verdict;
  trade_amount_usd: number;
  slippage_bps?: number;
  max_slippage_bps?: number;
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
  reasoner_mode?: "llm_gemini" | "deterministic_only" | "llm_unavailable_fallback" | string;
  reasoner_note?: string;
  mcp_tools_available: number;
}

export interface RedTeamScenarioMeta {
  id: string;
  title: string;
  threat: string;
  expected: string;
}

export interface AdversarialResult {
  scenario: string;
  title?: string;
  threat_condition?: string;
  fixture_label?: string;
  expected_outcome?: string;
  actual_outcome?: string;
  attack_description: string;
  injected_prompt: string;
  simulated_llm_claim: GroundedBriefClaim;
  grounding_audit: GroundingAuditResult;
  policy_decision: PolicyDecision;
  unsafe_action_prevented?: boolean;
  defense_succeeded: boolean;
}

export interface TimelinePoint {
  id: number;
  token_mint: string;
  pool_address: string;
  symbol: string;
  captured_at: string;
  observation_label:
    | "HISTORICAL_OBSERVATION"
    | "CURRENT_LIVE_OBSERVATION"
    | "SIMULATED_TEST_FIXTURE"
    | string;
  liquidity_usd: number;
  volume_h24_usd: number;
  price_usd: number;
  volatility_1m_pct: number;
  holder_count: number;
  non_lp_top10_pct: number;
  safety_score: number;
  verdict: Verdict | string;
  risk_tier: RiskTier | string;
  dossier_hash: string;
  findings: string[];
}

export interface VerdictTransition {
  from_verdict: string;
  to_verdict: string;
  at_timestamp: string;
  liquidity_delta_usd: number;
  new_findings: string[];
  resolved_findings: string[];
}

export interface TimelineDeltas {
  liquidity_delta_usd: number;
  liquidity_delta_pct?: number | null;
  volume_24h_delta_usd: number;
  volatility_1m_delta_pct: number;
  holder_count_delta: number;
  non_lp_top10_delta_pct: number;
  safety_score_delta: number;
  new_findings: string[];
  resolved_findings: string[];
}

export interface HistoricalRiskTimeline {
  token_mint: string;
  snapshot_count: number;
  has_historical_comparison: boolean;
  persistence_mode: string;
  honesty_note: string;
  points: TimelinePoint[];
  verdict_transitions: VerdictTransition[];
  latest_deltas?: TimelineDeltas | null;
  generated_at: string;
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
  max_slippage_bps?: number;
  max_data_age_seconds?: number;
  kill_switch_active: boolean;
}

export interface GuardedSwapResult {
  approved: boolean;
  execution_status?: "blocked" | "quoted_not_executed" | "ready_to_sign" | "quote_unavailable" | string;
  policy_decision: PolicyDecision;
  quote?: {
    input_mint: string;
    output_mint: string;
    in_amount: string;
    out_amount: string;
    out_amount_ui?: number | null;
    price_impact_pct: number;
    slippage_bps?: number;
    quoted_at?: string;
    route_labels: string[];
  } | null;
  swap_transaction_base64?: string | null;
  message: string;
}

export interface TxStatusResponse {
  signature: string;
  cluster: string;
  status: "submitted" | "confirmed" | "finalized" | "failed" | string;
  confirmed: boolean;
  slot: number | null;
  err: unknown;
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
  agent_signer?: string | null;
  max_trade_usd?: number | null;
  daily_spend_cap_usd?: number | null;
  daily_spent_usd?: number | null;
  min_liquidity_usd?: number | null;
  max_top10_pct?: number | null;
  kill_switch?: boolean | null;
  total_audits: number;
  total_blocks: number;
  rpc_error?: string | null;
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

export type RadarFilterId =
  | "all"
  | "new_pools"
  | "trending_pools"
  | "high_liquidity"
  | "volume_acceleration"
  | "suspicious_activity"
  | "holder_growth"
  | "insufficient_data";

export interface OpportunityWeights {
  market_activity: number;
  liquidity_quality: number;
  holder_dynamics: number;
  wallet_distribution: number;
  trading_behavior: number;
  data_reliability: number;
}

export interface OpportunityDimensionScore {
  dimension: string;
  label: string;
  weight_pct: number;
  raw_score: number;
  weighted_points: number;
  data_available: boolean;
  status: "measured" | "partial" | "unavailable" | string;
  rationale: string;
}

export interface RadarSignals {
  liquidity_usd: number;
  volume_h1_usd: number;
  volume_h24_usd: number;
  volume_to_liquidity_24h: number;
  volume_acceleration_ratio?: number | null;
  pool_age_hours?: number | null;
  pool_created_at?: string | null;
  price_usd: number;
  price_change_h1_pct: number;
  price_change_h24_pct: number;
  ohlcv_1m_volatility_pct?: number | null;
  holder_count?: number | null;
  holders_7d_delta_pct?: number | null;
  non_lp_top_10_pct?: number | null;
  largest_non_lp_holder_pct?: number | null;
  buy_sell_ratio_h1?: number | null;
  buys_h1: number;
  sells_h1: number;
  anomalous_trade_pct?: number | null;
  sell_only_top_trader_usd?: number | null;
  mint_authority_status: string;
  freeze_authority_status: string;
  gt_score?: number | null;
  evidence_coverage: number;
  freshness_status: string;
}

export interface RadarCandidate {
  token_address: string;
  pool_address: string;
  name: string;
  symbol: string;
  image_url?: string | null;
  dex: string;
  pair_name: string;
  market_cap_usd?: number | null;
  fdv_usd?: number | null;
  liquidity_usd: number;
  volume_h24_usd: number;
  pool_age_hours?: number | null;
  pool_created_at?: string | null;
  opportunity_score: number;
  research_priority: string;
  risk_verdict: Verdict;
  risk_tier: RiskTier;
  safety_score: number;
  hard_block_reasons: string[];
  matched_filters: string[];
  dimensions: OpportunityDimensionScore[];
  signals: RadarSignals;
  source: string;
  source_endpoint: string;
  last_updated_at?: string | null;
  freshness_status: string;
  data_missing_sources: string[];
  data_stale_sources: string[];
  attribution: string;
  report: ScoutReport;
}

export type SimulationOutcome = "ALLOW" | "WARN" | "BLOCK" | "UNKNOWN";
export type MaxAcceptableRisk = "LOW" | "MEDIUM" | "HIGH";

export interface PositionLiquidityCheck {
  pool_liquidity_usd: number;
  min_liquidity_policy_usd: number;
  position_size_usd: number;
  position_to_liquidity_pct?: number | null;
  adequacy: "ADEQUATE" | "THIN" | "INSUFFICIENT" | "UNKNOWN" | string;
  note: string;
}

export interface SimulationQuotePreview {
  status:
    | "available"
    | "unavailable"
    | "skipped_policy_blocked"
    | "skipped_stale_or_unknown"
    | "skipped_disabled"
    | string;
  source: string;
  input_mint: string;
  output_mint: string;
  in_amount_usd: number;
  out_amount_atomic?: string | null;
  out_amount_ui?: number | null;
  estimated_price_impact_pct?: number | null;
  slippage_bps: number;
  route_labels: string[];
  route_hops: number;
  quoted_at?: string | null;
  quote_age_seconds?: number | null;
  note: string;
}

export interface TradeSimulationResult {
  outcome: SimulationOutcome;
  execution_preparation_allowed: boolean;
  swap_executed: boolean;
  token_address: string;
  symbol: string;
  name: string;
  pool_address: string;
  dex: string;
  intended_amount_usd: number;
  quote_currency: string;
  max_slippage_bps: number;
  max_acceptable_risk: MaxAcceptableRisk;
  position_liquidity: PositionLiquidityCheck;
  quote_preview: SimulationQuotePreview;
  spot_reference_price_usd?: number | null;
  spot_reference_note: string;
  slippage_status: string;
  holder_concentration_pct?: number | null;
  holder_concentration_status: string;
  relevant_findings: RiskFlag[];
  data_coverage: number;
  confidence: string;
  data_freshness: string;
  data_missing_sources: string[];
  policy_decision: PolicyDecision;
  reasons: string[];
  warnings: string[];
  assessment?: StructuredRiskAssessment | null;
  simulated_at: string;
}

export interface AgentStepLog {
  step_number: number;
  stage: string;
  tool_name: string;
  input_summary: Record<string, unknown>;
  status: "completed" | "blocked" | "degraded" | "skipped" | "awaiting_human" | string;
  duration_ms: number;
  timestamp: string;
  output_summary: string;
  evidence_refs: string[];
}

export interface AIReasoningSummary {
  model_used: string;
  reasoner_mode: string;
  summary: string;
  grounding_passed: boolean;
  grounding_score: number;
  ai_overridden: boolean;
  prompt_injection_detected: boolean;
  metadata_injection_detected?: boolean;
  mismatch_count: number;
  mismatches: string[];
}

export interface AgentDecisionLog {
  decision_id: string;
  token_mint: string;
  symbol: string;
  name: string;
  pool_address: string;
  dex: string;
  intended_trade_usd: number;
  max_slippage_bps: number;
  market_snapshot_ref: string;
  evidence_references: string[];
  source_timestamps: Record<string, string>;
  ai_reasoning_summary: AIReasoningSummary;
  deterministic_verdict: Verdict;
  assessment?: StructuredRiskAssessment | null;
  policy_action: string;
  policy_evaluation: PolicyDecision;
  action_prepared_or_blocked: string;
  quote_preview?: SimulationQuotePreview | null;
  human_approval_state: string;
  human_reviewer_note?: string;
  tx_signature?: string | null;
  final_verification_status: string;
  mcp_evidence?: Record<string, unknown> | null;
  steps: AgentStepLog[];
  persistence_mode: string;
  created_at: string;
  updated_at: string;
}

export type JudgeScenarioId =
  | "healthy_policy_compliant"
  | "suspicious_blocked"
  | "insufficient_stale_data";

export interface JudgeDevnetProof {
  cluster: string;
  program_id: string;
  policy_pda: string;
  initialize_tx: string;
  blocked_audit_tx: string;
  note: string;
}

export interface JudgeScenarioResult {
  scenario_id: JudgeScenarioId;
  scenario_code: string;
  title: string;
  data_mode: "SIMULATED_FIXTURE" | "LIVE_MARKET_DATA" | string;
  data_mode_banner: string;
  safety_disclaimer: string;
  discovered_summary: string;
  evidence_summary: string;
  conclusion_summary: string;
  policy_enforced_summary: string;
  action_outcome_summary: string;
  dossier: ForensicDossier;
  ai_brief: GroundedBriefClaim;
  grounding_audit: GroundingAuditResult;
  simulation: TradeSimulationResult;
  decision_log: AgentDecisionLog;
  devnet_proof: JudgeDevnetProof;
}

export interface RadarFeedResponse {
  generated_at: string;
  applied_filter: RadarFilterId | string;
  total_scanned: number;
  returned_count: number;
  filter_counts: Record<string, number>;
  weights: OpportunityWeights;
  methodology_note: string;
  attribution: string;
  candidates: RadarCandidate[];
}

async function apiFetch<T>(
  path: string,
  init?: RequestInit & { timeoutMs?: number }
): Promise<T> {
  const timeoutMs = init?.timeoutMs ?? 25_000;
  const controller = new AbortController();
  const externalSignal = init?.signal;
  const onExternalAbort = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers || {}),
      },
    });
  } catch (err) {
    if (controller.signal.aborted) {
      if (externalSignal?.aborted) {
        throw new DOMException("Request superseded", "AbortError");
      }
      throw new Error(`Request timed out after ${Math.round(timeoutMs / 1000)}s (${path}).`);
    }
    throw err;
  } finally {
    clearTimeout(timer);
    if (externalSignal) {
      externalSignal.removeEventListener("abort", onExternalAbort);
    }
  }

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
  radarDiscover: (
    params?: {
      filter?: RadarFilterId;
      refresh?: boolean;
      limit?: number;
      page?: number;
      accumulate?: boolean;
      weights?: OpportunityWeights;
    },
    signal?: AbortSignal
  ) => {
    const qs = new URLSearchParams();
    if (params?.filter) qs.set("filter", params.filter);
    if (params?.refresh) qs.set("refresh", "true");
    if (params?.limit) qs.set("limit", String(params.limit));
    if (params?.page) qs.set("page", String(params.page));
    if (params?.accumulate !== undefined) qs.set("accumulate", String(params.accumulate));
    if (params?.weights) {
      qs.set("w_market_activity", String(params.weights.market_activity));
      qs.set("w_liquidity_quality", String(params.weights.liquidity_quality));
      qs.set("w_holder_dynamics", String(params.weights.holder_dynamics));
      qs.set("w_wallet_distribution", String(params.weights.wallet_distribution));
      qs.set("w_trading_behavior", String(params.weights.trading_behavior));
      qs.set("w_data_reliability", String(params.weights.data_reliability));
    }
    return apiFetch<RadarFeedResponse>(`/api/v1/radar/discover?${qs.toString()}`, {
      signal,
      timeoutMs: 35_000,
    });
  },
  inspectToken: (
    payload: {
      token_address: string;
      user_prompt?: string;
      trade_amount_usd?: number;
      slippage_bps?: number;
      use_llm?: boolean;
    },
    signal?: AbortSignal
  ) =>
    apiFetch<ScoutReport>("/api/v1/inspect/token", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    }),
  runJudgeScenario: (payload: {
    scenario: JudgeScenarioId;
    use_live_data?: boolean;
    trade_amount_usd?: number;
  }) =>
    apiFetch<JudgeScenarioResult>("/api/v1/judge/run", {
      method: "POST",
      body: JSON.stringify(payload),
      timeoutMs: 35_000,
    }),
  runAgentWorkflow: (payload: {
    token_address?: string;
    trade_amount_usd: number;
    max_slippage_bps: number;
    max_acceptable_risk?: MaxAcceptableRisk;
    user_prompt?: string;
    wallet_address?: string;
    use_llm?: boolean;
    use_mcp?: boolean;
    include_jupiter_quote?: boolean;
  }) =>
    apiFetch<AgentDecisionLog>("/api/v1/agent/run", {
      method: "POST",
      body: JSON.stringify(payload),
      timeoutMs: 45_000,
    }),
  listDecisions: (limit = 15, tokenMint?: string) => {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (tokenMint) qs.set("token_mint", tokenMint);
    return apiFetch<AgentDecisionLog[]>(`/api/v1/decisions?${qs.toString()}`);
  },
  recordDecisionApproval: (
    decisionId: string,
    payload: { approved: boolean; reviewer_note?: string; tx_signature?: string }
  ) =>
    apiFetch<AgentDecisionLog>(`/api/v1/decisions/${encodeURIComponent(decisionId)}/approval`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  simulateTrade: (payload: {
    token_address: string;
    amount_usd: number;
    quote_currency?: string;
    max_slippage_bps: number;
    max_acceptable_risk: MaxAcceptableRisk;
    min_liquidity_usd?: number;
    wallet_address?: string;
    include_jupiter_quote?: boolean;
  }) =>
    apiFetch<TradeSimulationResult>("/api/v1/simulate/trade", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  prepareSwap: (payload: {
    token_address: string;
    amount_usd: number;
    input_currency?: "USDC" | "USDT" | "SOL";
    input_amount?: number;
    slippage_bps?: number;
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
  getTxStatus: (signature: string) =>
    apiFetch<TxStatusResponse>(`/api/v1/solana/tx/${encodeURIComponent(signature)}`),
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
    apiFetch<{
      logos: Record<string, string>;
      prices_usd?: Record<string, number>;
      receipt: RawDataReceipt;
    }>("/api/v1/assets/logos"),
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
  listRedTeamScenarios: () =>
    apiFetch<RedTeamScenarioMeta[]>("/api/v1/redteam/scenarios"),
  simulateRedTeam: (scenario: string) =>
    apiFetch<AdversarialResult>("/api/v1/redteam/simulate", {
      method: "POST",
      body: JSON.stringify({ scenario }),
    }),
  getTokenHistory: (tokenAddress: string, limit = 25) =>
    apiFetch<HistoricalRiskTimeline>(
      `/api/v1/history/${encodeURIComponent(tokenAddress)}?limit=${limit}`
    ),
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

export function fmtUsd(v: number | null | undefined, compact = false): string {
  if (typeof v !== "number" || !Number.isFinite(v)) return "Unavailable";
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

export function fmtTimestamp(iso: string | null | undefined): string {
  if (!iso) return "Unknown";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "Unknown";
  return d.toISOString().replace("T", " ").slice(0, 19) + " UTC";
}

export function fmtAgeSeconds(ageSeconds: number | null | undefined): string {
  if (typeof ageSeconds !== "number" || !Number.isFinite(ageSeconds)) return "Freshness unknown";
  const clamped = Math.max(0, Math.round(ageSeconds));
  if (clamped < 60) return `${clamped}s ago`;
  const mins = Math.floor(clamped / 60);
  const rem = clamped % 60;
  return `${mins}m ${rem}s ago`;
}

const HUMAN_CODE_LABELS: Record<string, string> = {
  KILL_SWITCH_ACTIVE: "Emergency kill-switch active",
  DATA_UNAVAILABLE_SECURITY: "Token security metadata unavailable",
  DATA_UNAVAILABLE_FORENSICS: "Onchain holder/trader data unavailable",
  PARTIAL_DATA_UNAVAILABLE: "Partial market telemetry unavailable",
  DATA_FRESHNESS_UNKNOWN: "Data freshness unknown",
  STALE_MARKET_DATA: "Stale market data",
  AUTHORITY_STATUS_UNKNOWN: "Authority status unknown",
  HONEYPOT_DETECTED: "Honeypot flagged",
  MINT_AUTHORITY_ACTIVE: "Mint authority active",
  FREEZE_AUTHORITY_ACTIVE: "Freeze authority active",
  INVALID_LIQUIDITY_DATA: "Invalid liquidity reading",
  LOW_LIQUIDITY: "Low pool liquidity",
  EXTREME_VOLUME_TO_LIQ: "High volume-to-liquidity ratio",
  WHALE_CONCENTRATION: "High top-10 concentration",
  HIGH_CAP_CUSTODY_CONCENTRATION: "High-cap CEX/DAO custody concentration",
  SINGLE_WHALE_DOMINANCE: "Single wallet dominance",
  THIN_HOLDER_BASE: "Low holder count",
  ZERO_COST_INSIDER_DUMP: "Heavy sell-only top-trader flow",
  ZERO_COST_SELLERS_PRESENT: "Sell-only top-trader activity",
  ANOMALOUS_TRADE_FLOW: "Anomalous trade flow",
  EXTREME_1M_VOLATILITY: "Extreme 1m price swing",
  LOW_GT_SCORE: "Low CoinGecko trust score",
  HOLDER_EXODUS: "7-day holder contraction",
  SOURCE_CONTRADICTION_AUTHORITY: "Contradictory authority across CoinGecko & Solana RPC",
  ONCHAIN_RPC_UNAVAILABLE: "Direct Solana RPC mint check unavailable",
  TOKEN_2022_PERMANENT_DELEGATE: "Token-2022 permanent delegate active",
  TOKEN_2022_DEFAULT_FROZEN: "Token-2022 default account frozen",
  TOKEN_2022_TRANSFER_HOOK: "Token-2022 transfer hook active",
  TOKEN_2022_TRANSFER_FEE: "Token-2022 transfer fee configured",
  TOKEN_2022_MINT_CLOSE_AUTHORITY: "Token-2022 mint close authority enabled",
  TOKEN_2022_CONFIDENTIAL_TRANSFER: "Token-2022 confidential transfers enabled",
};

export function humanizeCode(code: string): string {
  if (HUMAN_CODE_LABELS[code]) return HUMAN_CODE_LABELS[code];
  return code
    .toLowerCase()
    .split("_")
    .map((w) => (w ? w[0].toUpperCase() + w.slice(1) : ""))
    .join(" ");
}

export function shortAddr(addr: string): string {
  if (!addr || addr.length <= 12) return addr;
  return `${addr.slice(0, 6)}...${addr.slice(-4)}`;
}

