"use client";

import { useEffect, useState } from "react";
import { ExternalLinkIcon } from "@/components/Icons";
import { AnchorPolicyState, PolicyThresholds, shortAddr, tailguardApi } from "@/lib/api";
import {
  connectSolanaWallet,
  signAndSendBase64Tx,
  solscanAccountUrl,
  solscanTxUrl,
} from "@/lib/solanaWallet";

const DEFAULT_TOKEN = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN";
const LIVE_DEVNET_OWNER = "3TVp4pHfVzU8oapZUkVtmBhd2EVMjCTkeZ7MPkhH9VRB";

interface X402PolicyTabProps {
  connectedWallet?: string;
  onWalletConnected?: (address: string) => void;
}

export function X402PolicyTab({ connectedWallet = "", onWalletConnected }: X402PolicyTabProps) {
  const [token, setToken] = useState(DEFAULT_TOKEN);
  const [manualTxSig, setManualTxSig] = useState("");
  const [x402Log, setX402Log] = useState<{
    step: string;
    status: number;
    header?: string | null;
    txSig?: string | null;
    body: unknown;
  } | null>(null);
  const [lastPaymentHeader, setLastPaymentHeader] = useState<string | null>(null);
  const [loadingX402, setLoadingX402] = useState(false);
  const [x402Error, setX402Error] = useState<string | null>(null);

  const [policy, setPolicy] = useState<PolicyThresholds | null>(null);
  const [savingPolicy, setSavingPolicy] = useState(false);
  const [policyMsg, setPolicyMsg] = useState<string | null>(null);
  const [policyTxSig, setPolicyTxSig] = useState<string | null>(null);

  const [ownerInput, setOwnerInput] = useState(connectedWallet || LIVE_DEVNET_OWNER);
  const [anchorState, setAnchorState] = useState<AnchorPolicyState | null>(null);
  const [anchorError, setAnchorError] = useState<string | null>(null);
  const [anchorInitSig, setAnchorInitSig] = useState<string | null>(null);
  const [anchorBusy, setAnchorBusy] = useState(false);

  useEffect(() => {
    tailguardApi.getPolicy().then(setPolicy).catch(() => {});
    const targetOwner = connectedWallet || LIVE_DEVNET_OWNER;
    setOwnerInput(targetOwner);
    tailguardApi.getAnchorPolicy(targetOwner).then(setAnchorState).catch(() => {});
  }, [connectedWallet]);

  const step1Challenge = async () => {
    setLoadingX402(true);
    setX402Error(null);
    try {
      const res = await tailguardApi.x402RawRequest(token.trim());
      setX402Log({
        step: "Step 1: Unpaid request returned HTTP 402 Solana Devnet challenge",
        status: res.status,
        header: res.paymentRequiredHeader,
        body: res.body,
      });
    } catch (err) {
      setX402Error(err instanceof Error ? err.message : "x402 challenge request failed.");
    } finally {
      setLoadingX402(false);
    }
  };

  const step2PayRealDevnetAndUnlock = async () => {
    setLoadingX402(true);
    setX402Error(null);
    try {
      let payer = connectedWallet;
      if (!payer) {
        const conn = await connectSolanaWallet();
        payer = conn.address;
        onWalletConnected?.(payer);
      }

      // 1. Build a real Solana Devnet transfer tx (0.0001 SOL to treasury)
      const unsigned = await tailguardApi.buildX402PaymentTx(payer);
      // 2. Sign and broadcast via Phantom / Solflare / Backpack on Solana Devnet
      const txSig = await signAndSendBase64Tx(unsigned.transaction_base64);
      setManualTxSig(txSig);

      // 3. Wait briefly for Devnet confirmation and retry x402 endpoint with real tx signature
      const header = btoa(JSON.stringify({ tx_signature: txSig, payer }));
      setLastPaymentHeader(header);

      let res = await tailguardApi.x402RawRequest(token.trim(), header);
      for (let attempt = 0; attempt < 5 && res.status === 402; attempt += 1) {
        await new Promise((r) => setTimeout(r, 2500));
        res = await tailguardApi.x402RawRequest(token.trim(), header);
      }

      setX402Log({
        step:
          res.status === 200
            ? "Step 2: Real Solana Devnet payment verified onchain via RPC and dossier unlocked"
            : "Step 2: Transaction broadcast to Devnet; click Verify tx signature once finalized",
        status: res.status,
        header: res.paymentReceiptHeader,
        txSig,
        body: res.body,
      });
    } catch (err) {
      setX402Error(
        err instanceof Error
          ? err.message
          : "Real Devnet x402 payment failed. Ensure your wallet is on Solana Devnet with at least 0.001 SOL."
      );
    } finally {
      setLoadingX402(false);
    }
  };

  const verifyManualSignature = async () => {
    const sig = manualTxSig.trim();
    if (!sig) return;
    setLoadingX402(true);
    setX402Error(null);
    try {
      const header = btoa(JSON.stringify({ tx_signature: sig }));
      setLastPaymentHeader(header);
      const res = await tailguardApi.x402RawRequest(token.trim(), header);
      setX402Log({
        step: "Verified Devnet transaction signature on Solana RPC",
        status: res.status,
        header: res.paymentReceiptHeader,
        txSig: sig,
        body: res.body,
      });
    } catch (err) {
      setX402Error(err instanceof Error ? err.message : "Signature verification failed.");
    } finally {
      setLoadingX402(false);
    }
  };

  const step3ReplayAttack = async () => {
    if (!lastPaymentHeader) return;
    setLoadingX402(true);
    setX402Error(null);
    try {
      const res = await tailguardApi.x402RawRequest(token.trim(), lastPaymentHeader);
      setX402Log({
        step: "Step 3: Replayed identical Devnet tx signature and received HTTP 402 rejection",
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

  const savePolicyOnchainAndLocal = async () => {
    if (!policy) return;
    setSavingPolicy(true);
    setPolicyMsg(null);
    setPolicyTxSig(null);
    try {
      const updated = await tailguardApi.updatePolicy(policy);
      setPolicy(updated);
      if (connectedWallet && anchorState?.onchain_exists && anchorState.owner === connectedWallet) {
        const unsigned = await tailguardApi.buildAnchorUpdatePolicyTx({
          owner: connectedWallet,
          policy: updated,
        });
        const sig = await signAndSendBase64Tx(unsigned.transaction_base64);
        setPolicyTxSig(sig);
        setPolicyMsg("Submitted update_policy tx to Solana Devnet; verifying confirmation...");
        let confirmed = false;
        let failed = false;
        for (let attempt = 0; attempt < 5; attempt += 1) {
          try {
            const st = await tailguardApi.getTxStatus(sig);
            if (st.confirmed) {
              confirmed = true;
              break;
            }
            if (st.status === "failed") {
              failed = true;
              break;
            }
          } catch {
            // retry
          }
          await new Promise((r) => setTimeout(r, 2000));
        }
        setPolicyMsg(
          failed
            ? "Solana Devnet update_policy transaction failed onchain; check Solscan."
            : confirmed
            ? "Confirmed onchain update to Solana Devnet PolicyConfig PDA."
            : "Submitted to Solana Devnet (not yet confirmed; verify signature on Solscan)."
        );
      } else {
        setPolicyMsg(
          "Updated active PolicyGate thresholds (connect owner wallet with an initialized PDA to sync onchain)."
        );
      }
    } catch (err) {
      setPolicyMsg(err instanceof Error ? err.message : "Failed to save policy.");
    } finally {
      setSavingPolicy(false);
    }
  };

  const deriveAnchor = async () => {
    setAnchorError(null);
    try {
      const state = await tailguardApi.getAnchorPolicy(ownerInput.trim());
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
      let owner = connectedWallet;
      if (!owner) {
        const conn = await connectSolanaWallet();
        owner = conn.address;
        onWalletConnected?.(owner);
      }
      setOwnerInput(owner);
      const unsigned = await tailguardApi.buildAnchorInitTx({ owner });
      const sig = await signAndSendBase64Tx(unsigned.transaction_base64);
      setAnchorInitSig(sig);
      await new Promise((r) => setTimeout(r, 3000));
      const refreshed = await tailguardApi.getAnchorPolicy(owner);
      setAnchorState(refreshed);
    } catch (err) {
      setAnchorError(
        err instanceof Error
          ? err.message
          : "Could not initialize Policy PDA on Solana Devnet."
      );
    } finally {
      setAnchorBusy(false);
    }
  };

  return (
    <div className="mx-auto grid w-full max-w-6xl min-w-0 gap-6 lg:grid-cols-12">
      {/* Left: Real Onchain x402 Solana Devnet Micropayments */}
      <section className="min-w-0 rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6 lg:col-span-7">
        <h1 className="text-xl font-semibold tracking-tight text-white">
          Real onchain x402 Solana Devnet commerce
        </h1>
        <p className="mt-1 text-sm text-[#8E98AD]">
          Strict HTTP 402 settlement verified directly on Solana Devnet RPC (no demo bypass). Every payment checks recipient balance delta, transaction freshness, and replay protection.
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
            onClick={step2PayRealDevnetAndUnlock}
            disabled={loadingX402}
            className="min-h-[44px] rounded-xl bg-[#14F195] px-4 py-2 text-xs font-semibold text-[#08090D] transition hover:bg-[#2BF5A1] disabled:opacity-50"
          >
            {loadingX402 ? "Confirming on Devnet..." : "2. Pay 0.0001 SOL on Devnet (Wallet)"}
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

        {/* Manual Devnet Tx Signature Verifier */}
        <form
          className="mt-4 flex flex-wrap gap-2 sm:flex-nowrap"
          onSubmit={(e) => {
            e.preventDefault();
            verifyManualSignature();
          }}
        >
          <label htmlFor="manual-x402-sig" className="sr-only">
            Verify an existing Solana Devnet payment signature
          </label>
          <input
            id="manual-x402-sig"
            value={manualTxSig}
            onChange={(e) => setManualTxSig(e.target.value)}
            placeholder="Or paste a confirmed Solana Devnet tx signature to verify"
            className="min-h-[40px] w-full rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-2 font-data text-xs text-white placeholder:text-[#8E98AD] focus:border-[#14F195]"
          />
          <button
            type="submit"
            disabled={loadingX402 || !manualTxSig.trim()}
            className="min-h-[40px] shrink-0 rounded-xl border border-[#2E374E] bg-[#0C0F17] px-3.5 py-2 text-xs font-semibold text-white hover:border-[#14F195] hover:text-[#14F195] disabled:opacity-40"
          >
            Verify tx
          </button>
        </form>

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
            {x402Log.txSig && (
              <div className="flex items-center justify-between rounded-xl bg-[#0C0F17] px-3.5 py-2 font-data text-xs">
                <span className="text-[#8E98AD]">Devnet settlement tx:</span>
                <a
                  href={solscanTxUrl(x402Log.txSig, "devnet")}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-[#14F195] hover:underline"
                >
                  {shortAddr(x402Log.txSig)}
                  <ExternalLinkIcon className="h-3 w-3" />
                </a>
              </div>
            )}
            {x402Log.header && (
              <div className="truncate rounded-xl bg-[#0C0F17] px-3.5 py-2 font-data text-[11px] text-[#8E98AD]">
                Header: {x402Log.header}
              </div>
            )}
            <pre className="max-h-72 max-w-full overflow-x-auto overflow-y-auto rounded-xl border border-[#202738] bg-[#08090D] p-3.5 font-data text-[11px] leading-relaxed text-[#CBD5E1]">
              {JSON.stringify(x402Log.body, null, 2)}
            </pre>
          </div>
        ) : (
          <div className="mt-5 rounded-xl border border-[#202738] bg-[#0C0F17] p-5 text-xs text-[#8E98AD]">
            Run Step 1 to inspect the HTTP 402 Solana challenge, then Step 2 with a Devnet wallet (Phantom, Solflare, or Backpack) to broadcast a real 0.0001 SOL settlement tx and verify it onchain.
          </div>
        )}
      </section>

      {/* Right: Hard PolicyThresholds + Live Anchor Devnet PDA */}
      <div className="min-w-0 space-y-6 lg:col-span-5">
        <section className="min-w-0 rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6">
          <h2 className="text-base font-semibold text-white">PolicyGate thresholds</h2>
          <p className="mt-1 text-xs text-[#8E98AD]">
            Enforced with hard safety floors offchain and synchronized to your Solana Devnet PolicyConfig PDA when owned by your connected wallet.
          </p>

          {policy ? (
            <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
              {(
                [
                  ["min_liquidity_usd", "Min liquidity (USD)"],
                  ["max_top10_non_lp_pct", "Max non-LP top 10 (%)"],
                  ["max_zero_cost_dump_usd", "Max sell-only top-trader flow (USD)"],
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

          <div className="mt-4 space-y-2">
            <button
              type="button"
              onClick={savePolicyOnchainAndLocal}
              disabled={savingPolicy || !policy}
              className="min-h-[44px] rounded-xl bg-[#14F195] px-4 py-2 text-xs font-semibold text-[#08090D] transition hover:bg-[#2BF5A1] disabled:opacity-50"
            >
              {savingPolicy ? "Saving..." : "Save and sync policy"}
            </button>
            {policyMsg && <div className="text-xs text-[#CBD5E1]">{policyMsg}</div>}
            {policyTxSig && (
              <a
                href={solscanTxUrl(policyTxSig, "devnet")}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 font-data text-xs text-[#14F195] hover:underline"
              >
                Onchain update tx: {shortAddr(policyTxSig)}
                <ExternalLinkIcon className="h-3 w-3" />
              </a>
            )}
          </div>
        </section>

        <section className="min-w-0 rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6">
          <h2 className="text-base font-semibold text-white">Live Solana Devnet Anchor PDA</h2>
          <p className="mt-1 text-xs text-[#8E98AD]">
            Reads live onchain PolicyConfig PDA state directly from Solana Devnet program 9EazfS...56vwM.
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
                Read PDA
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
                <dt className="text-[#8E98AD]">Program ID (sBPFv3)</dt>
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
                <dt className="text-[#8E98AD]">PolicyConfig PDA</dt>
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
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[#CBD5E1]">
                <span>Cluster: {anchorState.cluster}</span>
                <span className={anchorState.onchain_exists ? "text-[#14F195]" : "text-[#FCD34D]"}>
                  {anchorState.onchain_exists
                    ? `Onchain active (${anchorState.total_audits} audits, ${anchorState.total_blocks} blocks)`
                    : "Not initialized for this wallet"}
                </span>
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
              {anchorBusy ? "Waiting for wallet..." : "Initialize my Policy PDA on Devnet"}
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
