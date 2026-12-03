"use client";

import { useEffect, useState } from "react";
import { ExternalLinkIcon } from "@/components/Icons";
import { AnchorPolicyState, PolicyThresholds, shortAddr, tailguardApi } from "@/lib/api";
import {
  getPhantomProvider,
  signAndSendBase64Tx,
  solscanAccountUrl,
  solscanTxUrl,
} from "@/lib/solanaWallet";

const DEFAULT_TOKEN = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN";
const DEFAULT_OWNER = "3TVp4pHfVzU8oapZUkVtmBhd2EVMjCTkeZ7MPkhH9VRB";

export function X402PolicyTab() {
  const [token, setToken] = useState(DEFAULT_TOKEN);
  const [x402Log, setX402Log] = useState<{
    step: string;
    status: number;
    header?: string | null;
    body: unknown;
  } | null>(null);
  const [lastPaymentHeader, setLastPaymentHeader] = useState<string | null>(null);
  const [loadingX402, setLoadingX402] = useState(false);
  const [x402Error, setX402Error] = useState<string | null>(null);

  const [policy, setPolicy] = useState<PolicyThresholds | null>(null);
  const [savingPolicy, setSavingPolicy] = useState(false);
  const [policyMsg, setPolicyMsg] = useState<string | null>(null);

  const [ownerInput, setOwnerInput] = useState(DEFAULT_OWNER);
  const [anchorState, setAnchorState] = useState<AnchorPolicyState | null>(null);
  const [anchorError, setAnchorError] = useState<string | null>(null);
  const [anchorInitSig, setAnchorInitSig] = useState<string | null>(null);
  const [anchorBusy, setAnchorBusy] = useState(false);

  useEffect(() => {
    tailguardApi.getPolicy().then(setPolicy).catch(() => {});
    tailguardApi.getAnchorPolicy(DEFAULT_OWNER).then(setAnchorState).catch(() => {});
  }, []);

  const step1Challenge = async () => {
    setLoadingX402(true);
    setX402Error(null);
    try {
      const res = await tailguardApi.x402RawRequest(token);
      setX402Log({
        step: "Step 1: Unpaid request returned HTTP 402 challenge",
        status: res.status,
        header: res.paymentRequiredHeader,
        body: res.body,
      });
    } catch (err) {
      setX402Error(err instanceof Error ? err.message : "x402 request failed.");
    } finally {
      setLoadingX402(false);
    }
  };

  const step2PayAndUnlock = async () => {
    setLoadingX402(true);
    setX402Error(null);
    try {
      const sig = `demo_x402_agent_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
      const header = btoa(
        JSON.stringify({ tx_signature: sig, payer: "ExternalAgentSolana111", amount_usdc: 0.01 })
      );
      setLastPaymentHeader(header);
      const res = await tailguardApi.x402RawRequest(token, header);
      setX402Log({
        step: "Step 2: Paid $0.01 USDC via X-PAYMENT header and unlocked verified dossier",
        status: res.status,
        header: res.paymentReceiptHeader,
        body: res.body,
      });
    } catch (err) {
      setX402Error(err instanceof Error ? err.message : "x402 verification failed.");
    } finally {
      setLoadingX402(false);
    }
  };

  const step3ReplayAttack = async () => {
    if (!lastPaymentHeader) return;
    setLoadingX402(true);
    setX402Error(null);
    try {
      const res = await tailguardApi.x402RawRequest(token, lastPaymentHeader);
      setX402Log({
        step: "Step 3: Replayed identical tx signature and received HTTP 402 rejection",
        status: res.status,
        header: null,
        body: res.body,
      });
    } catch (err) {
      setX402Error(err instanceof Error ? err.message : "Replay test failed.");
    } finally {
      setLoadingX402(false);
    }
  };

  const savePolicy = async () => {
    if (!policy) return;
    setSavingPolicy(true);
    setPolicyMsg(null);
    try {
      const updated = await tailguardApi.updatePolicy(policy);
      setPolicy(updated);
      setPolicyMsg("PolicyGate rules updated.");
    } catch (err) {
      setPolicyMsg(err instanceof Error ? err.message : "Failed to save policy.");
    } finally {
      setSavingPolicy(false);
    }
  };

  const deriveAnchor = async () => {
    setAnchorError(null);
    try {
      const state = await tailguardApi.getAnchorPolicy(ownerInput);
      setAnchorState(state);
    } catch (err) {
      setAnchorError(err instanceof Error ? err.message : "Invalid Solana public key.");
    }
  };

  const initPolicyOnchain = async () => {
    setAnchorBusy(true);
    setAnchorError(null);
    setAnchorInitSig(null);
    try {
      let owner = ownerInput.trim();
      const provider = getPhantomProvider();
      if (provider) {
        const conn = await provider.connect();
        owner = conn.publicKey.toString();
        setOwnerInput(owner);
      }
      const unsigned = await tailguardApi.buildAnchorInitTx({ owner });
      const sig = await signAndSendBase64Tx(unsigned.transaction_base64);
      setAnchorInitSig(sig);
      const refreshed = await tailguardApi.getAnchorPolicy(owner);
      setAnchorState(refreshed);
    } catch (err) {
      setAnchorError(err instanceof Error ? err.message : "Could not initialize Policy PDA onchain.");
    } finally {
      setAnchorBusy(false);
    }
  };

  return (
    <div className="mx-auto grid max-w-6xl gap-6 lg:grid-cols-12">
      {/* Left: x402 Solana USDC Micropayments */}
      <section className="rounded-3xl border border-[#202738] bg-[#121620] p-6 lg:col-span-7">
        <h1 className="text-xl font-semibold tracking-tight text-white">
          x402 Solana USDC agent commerce
        </h1>
        <p className="mt-1 text-sm text-[#8E98AD]">
          External agents pay $0.01 USDC per call over HTTP 402 to buy CoinGecko-grounded forensic dossiers, protected against signature replay.
        </p>

        <div className="mt-5">
          <label htmlFor="x402-token-mint" className="block text-xs font-medium text-[#CBD5E1]">
            Target Solana token mint
          </label>
          <input
            id="x402-token-mint"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            className="mt-1.5 min-h-[44px] w-full rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-2 font-data text-xs text-white focus:border-[#14F195]"
          />
        </div>

        <div className="mt-4 flex flex-wrap gap-2.5">
          <button
            type="button"
            onClick={step1Challenge}
            disabled={loadingX402}
            className="min-h-[44px] rounded-xl border border-[#202738] bg-[#0C0F17] px-4 py-2 text-xs font-semibold text-white transition hover:border-[#2E374E] hover:bg-[#191F2E] disabled:opacity-50"
          >
            1. Request unpaid (402)
          </button>
          <button
            type="button"
            onClick={step2PayAndUnlock}
            disabled={loadingX402}
            className="min-h-[44px] rounded-xl bg-[#14F195] px-4 py-2 text-xs font-semibold text-[#08090D] transition hover:bg-[#2BF5A1] disabled:opacity-50"
          >
            2. Pay $0.01 USDC and unlock
          </button>
          <button
            type="button"
            onClick={step3ReplayAttack}
            disabled={loadingX402 || !lastPaymentHeader}
            className="min-h-[44px] rounded-xl border border-[#F43F5E]/40 bg-[#2A1219] px-4 py-2 text-xs font-semibold text-[#FDA4AF] transition hover:bg-[#3A1721] disabled:opacity-40"
          >
            3. Test replay rejection
          </button>
        </div>

        {x402Error && (
          <div role="alert" className="mt-4 rounded-xl border border-[#F43F5E]/40 bg-[#2A1219] p-3 text-xs text-[#FDA4AF]">
            {x402Error}
          </div>
        )}

        {x402Log ? (
          <div className="mt-5 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#202738] bg-[#0C0F17] px-3.5 py-2.5 text-xs">
              <span className="text-[#CBD5E1]">{x402Log.step}</span>
              <span
                className={`rounded-lg px-2 py-0.5 font-data font-semibold ${
                  x402Log.status === 200
                    ? "bg-[#0F2A21] text-[#14F195]"
                    : "bg-[#271E0F] text-[#FCD34D]"
                }`}
              >
                HTTP {x402Log.status}
              </span>
            </div>
            {x402Log.header && (
              <div className="truncate rounded-xl bg-[#0C0F17] px-3.5 py-2 font-data text-[11px] text-[#8E98AD]">
                Header: {x402Log.header}
              </div>
            )}
            <pre className="max-h-72 overflow-auto rounded-xl border border-[#202738] bg-[#08090D] p-3.5 font-data text-[11px] leading-relaxed text-[#CBD5E1]">
              {JSON.stringify(x402Log.body, null, 2)}
            </pre>
          </div>
        ) : (
          <div className="mt-5 rounded-xl border border-[#202738] bg-[#0C0F17] p-5 text-xs text-[#8E98AD]">
            Run Step 1 to inspect the live HTTP 402 Solana USDC challenge header, then Step 2 to unlock the dossier and Step 3 to verify replay protection.
          </div>
        )}
      </section>

      {/* Right: Hard PolicyThresholds + Anchor PDA */}
      <div className="space-y-6 lg:col-span-5">
        <section className="rounded-3xl border border-[#202738] bg-[#121620] p-6">
          <h2 className="text-base font-semibold text-white">PolicyGate thresholds</h2>
          <p className="mt-1 text-xs text-[#8E98AD]">
            Deterministic limits enforced before any Jupiter swap quote or execution.
          </p>

          {policy ? (
            <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
              {(
                [
                  ["min_liquidity_usd", "Min liquidity (USD)"],
                  ["max_top10_non_lp_pct", "Max non-LP top 10 (%)"],
                  ["max_zero_cost_dump_usd", "Max insider dump (USD)"],
                  ["max_trade_size_usd", "Max trade size (USD)"],
                  ["daily_spend_cap_usd", "Daily spend cap (USD)"],
                  ["max_1m_volatility_pct", "Max 1m volatility (%)"],
                ] as const
              ).map(([field, label]) => (
                <div key={field}>
                  <label htmlFor={`policy-${field}`} className="block text-[11px] text-[#8E98AD]">
                    {label}
                  </label>
                  <input
                    id={`policy-${field}`}
                    type="number"
                    value={policy[field]}
                    onChange={(e) =>
                      setPolicy({ ...policy, [field]: Number(e.target.value) || 0 })
                    }
                    className="mt-1 min-h-[40px] w-full rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-1.5 font-data text-xs text-white focus:border-[#14F195]"
                  />
                </div>
              ))}
            </div>
          ) : (
            <div className="mt-4 rounded-xl bg-[#0C0F17] p-4 text-xs text-[#8E98AD]">
              Loading active PolicyGate thresholds from backend...
            </div>
          )}

          <div className="mt-4 flex items-center justify-between gap-3">
            <button
              type="button"
              onClick={savePolicy}
              disabled={savingPolicy || !policy}
              className="min-h-[44px] rounded-xl bg-[#14F195] px-4 py-2 text-xs font-semibold text-[#08090D] transition hover:bg-[#2BF5A1] disabled:opacity-50"
            >
              {savingPolicy ? "Saving..." : "Save thresholds"}
            </button>
            {policyMsg && <span className="text-xs text-[#14F195]">{policyMsg}</span>}
          </div>
        </section>

        <section className="rounded-3xl border border-[#202738] bg-[#121620] p-6">
          <h2 className="text-base font-semibold text-white">Anchor PolicyGuard PDA</h2>
          <p className="mt-1 text-xs text-[#8E98AD]">
            Derive the deterministic onchain PolicyConfig PDA for any Solana owner wallet.
          </p>

          <div className="mt-3">
            <label htmlFor="anchor-owner-input" className="block text-xs text-[#CBD5E1]">
              Owner wallet public key
            </label>
            <div className="mt-1.5 flex gap-2">
              <input
                id="anchor-owner-input"
                value={ownerInput}
                onChange={(e) => setOwnerInput(e.target.value)}
                className="min-h-[44px] w-full rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-2 font-data text-xs text-white focus:border-[#14F195]"
              />
              <button
                type="button"
                onClick={deriveAnchor}
                className="min-h-[44px] shrink-0 rounded-xl border border-[#202738] bg-[#0C0F17] px-4 py-2 text-xs font-semibold text-white hover:border-[#2E374E] hover:bg-[#191F2E]"
              >
                Derive
              </button>
            </div>
          </div>

          {anchorError && (
            <div role="alert" className="mt-3 text-xs text-[#FDA4AF]">
              {anchorError}
            </div>
          )}

          {anchorState && (
            <dl className="mt-4 space-y-2 rounded-xl border border-[#202738] bg-[#0C0F17] p-3.5 font-data text-[11px]">
              <div>
                <dt className="text-[#8E98AD]">Program ID</dt>
                <dd className="break-all text-[#CBD5E1]">
                  <a
                    href={solscanAccountUrl(anchorState.program_id, anchorState.cluster)}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 hover:text-[#14F195] hover:underline"
                  >
                    {anchorState.program_id}
                    <ExternalLinkIcon className="h-3 w-3 shrink-0" />
                  </a>
                </dd>
              </div>
              <div>
                <dt className="text-[#8E98AD]">Policy PDA</dt>
                <dd className="break-all text-[#14F195]">
                  <a
                    href={solscanAccountUrl(anchorState.policy_pda, anchorState.cluster)}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 hover:underline"
                  >
                    {anchorState.policy_pda}
                    <ExternalLinkIcon className="h-3 w-3 shrink-0" />
                  </a>
                </dd>
              </div>
              <div className="flex items-center justify-between pt-1 text-[#CBD5E1]">
                <span>Cluster: {anchorState.cluster}</span>
                <span>{anchorState.onchain_exists ? "Initialized onchain" : "Ready to initialize"}</span>
              </div>
            </dl>
          )}

          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={initPolicyOnchain}
              disabled={anchorBusy}
              className="min-h-[44px] rounded-xl bg-[#14F195] px-4 py-2 text-xs font-semibold text-[#08090D] transition hover:bg-[#2BF5A1] disabled:opacity-50"
            >
              {anchorBusy ? "Waiting for Phantom..." : "Initialize Policy PDA on Devnet"}
            </button>
            {anchorInitSig && (
              <a
                href={solscanTxUrl(anchorInitSig, anchorState?.cluster || "devnet")}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 font-data text-xs text-[#14F195] hover:underline"
              >
                Solscan tx: {shortAddr(anchorInitSig)}
                <ExternalLinkIcon className="h-3 w-3" />
              </a>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
