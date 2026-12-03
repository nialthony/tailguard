"use client";

import { VersionedTransaction } from "@solana/web3.js";

export interface PhantomProvider {
  isPhantom?: boolean;
  publicKey?: { toString: () => string };
  connect: () => Promise<{ publicKey: { toString: () => string } }>;
  disconnect?: () => Promise<void>;
  signAndSendTransaction?: (
    transaction: VersionedTransaction
  ) => Promise<{ signature: string }>;
}

export function getPhantomProvider(): PhantomProvider | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { solana?: PhantomProvider; phantom?: { solana?: PhantomProvider } };
  const provider = w.phantom?.solana ?? w.solana ?? null;
  return provider?.connect ? provider : null;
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
  const provider = getPhantomProvider();
  if (!provider || !provider.signAndSendTransaction) {
    throw new Error(
      "Phantom wallet was not detected. Install Phantom and switch its network to Solana Devnet to sign onchain."
    );
  }
  if (!provider.publicKey) {
    await provider.connect();
  }
  const vtx = VersionedTransaction.deserialize(base64ToUint8Array(txBase64));
  const res = await provider.signAndSendTransaction(vtx);
  if (!res?.signature) {
    throw new Error("Wallet did not return a transaction signature.");
  }
  return res.signature;
}

export function solscanTxUrl(signature: string, cluster = "devnet"): string {
  const suffix = cluster === "mainnet-beta" ? "" : `?cluster=${encodeURIComponent(cluster)}`;
  return `https://solscan.io/tx/${signature}${suffix}`;
}

export function solscanAccountUrl(address: string, cluster = "devnet"): string {
  const suffix = cluster === "mainnet-beta" ? "" : `?cluster=${encodeURIComponent(cluster)}`;
  return `https://solscan.io/account/${address}${suffix}`;
}

