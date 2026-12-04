"use client";

import { VersionedTransaction } from "@solana/web3.js";

export interface SolanaWalletProvider {
  isPhantom?: boolean;
  isSolflare?: boolean;
  isBackpack?: boolean;
  publicKey?: { toString: () => string };
  connect: () => Promise<{ publicKey?: { toString: () => string } } | void>;
  disconnect?: () => Promise<void>;
  signAndSendTransaction?: (
    transaction: VersionedTransaction
  ) => Promise<{ signature: string } | string>;
}

export function getSolanaWalletProvider(): {
  provider: SolanaWalletProvider;
  name: string;
} | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as {
    phantom?: { solana?: SolanaWalletProvider };
    solflare?: SolanaWalletProvider;
    backpack?: { solana?: SolanaWalletProvider };
    solana?: SolanaWalletProvider;
  };
  if (w.phantom?.solana?.connect) return { provider: w.phantom.solana, name: "Phantom" };
  if (w.solflare?.connect) return { provider: w.solflare, name: "Solflare" };
  if (w.backpack?.solana?.connect) return { provider: w.backpack.solana, name: "Backpack" };
  if (w.solana?.connect) return { provider: w.solana, name: "Solana Wallet" };
  return null;
}

export async function connectSolanaWallet(): Promise<{ address: string; walletName: string }> {
  const detected = getSolanaWalletProvider();
  if (!detected) {
    throw new Error(
      "No Solana wallet extension found. Install Phantom, Solflare, or Backpack and switch it to Solana Devnet."
    );
  }
  const res = await detected.provider.connect();
  const pk =
    (res && typeof res === "object" && "publicKey" in res ? res.publicKey?.toString() : null) ||
    detected.provider.publicKey?.toString();
  if (!pk) {
    throw new Error(`${detected.name} did not return a public key.`);
  }
  return { address: pk, walletName: detected.name };
}

export async function disconnectSolanaWallet(): Promise<void> {
  const detected = getSolanaWalletProvider();
  if (detected?.provider.disconnect) {
    try {
      await detected.provider.disconnect();
    } catch {
      // ignore provider-specific disconnect rejection
    }
  }
}

export function base64ToUint8Array(b64: string): Uint8Array {
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
}

export async function signAndSendBase64Tx(txBase64: string): Promise<string> {
  const detected = getSolanaWalletProvider();
  if (!detected || !detected.provider.signAndSendTransaction) {
    throw new Error(
      "No Solana wallet capable of signing transactions was detected. Install Phantom or Solflare and switch to Solana Devnet."
    );
  }
  if (!detected.provider.publicKey) {
    await detected.provider.connect();
  }
  const vtx = VersionedTransaction.deserialize(base64ToUint8Array(txBase64));
  const res = await detected.provider.signAndSendTransaction(vtx);
  const sig = typeof res === "string" ? res : res?.signature;
  if (!sig) {
    throw new Error(`${detected.name} did not return a transaction signature.`);
  }
  return sig;
}

export function solscanTxUrl(signature: string, cluster = "devnet"): string {
  const suffix = cluster === "mainnet-beta" ? "" : `?cluster=${encodeURIComponent(cluster)}`;
  return `https://solscan.io/tx/${signature}${suffix}`;
}

export function solscanAccountUrl(address: string, cluster = "devnet"): string {
  const suffix = cluster === "mainnet-beta" ? "" : `?cluster=${encodeURIComponent(cluster)}`;
  return `https://solscan.io/account/${address}${suffix}`;
}
