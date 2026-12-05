"use client";

import { PublicKey, VersionedTransaction } from "@solana/web3.js";
import { transact } from "@solana-mobile/mobile-wallet-adapter-protocol";

const MWA_AUTH_STORAGE_KEY = "tailguard_mwa_auth_v1";
const BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

export type WalletTransport = "injected" | "mwa";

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

let activeTransport: WalletTransport = "injected";
let cachedMwaAuthToken: string | null = null;

function getAppIdentity() {
  const origin =
    typeof window !== "undefined" ? window.location.origin : "https://tailguard-web.vercel.app";
  return {
    name: "TailGuard",
    uri: origin,
    icon: "/brand/app-icon-192.png",
  };
}

export function isMobileDevice(): boolean {
  if (typeof navigator === "undefined") return false;
  return /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);
}

export function isAndroidDevice(): boolean {
  if (typeof navigator === "undefined") return false;
  return /Android/i.test(navigator.userAgent);
}

export function phantomBrowseUrl(): string {
  if (typeof window === "undefined") return "https://phantom.app/";
  const target = encodeURIComponent(window.location.href);
  const ref = encodeURIComponent(window.location.origin);
  return `https://phantom.app/ul/browse/${target}?ref=${ref}`;
}

export function solflareBrowseUrl(): string {
  if (typeof window === "undefined") return "https://solflare.com/";
  const target = encodeURIComponent(window.location.href);
  const ref = encodeURIComponent(window.location.origin);
  return `https://solflare.com/ul/v1/browse/${target}?ref=${ref}`;
}

export function base64ToUint8Array(b64: string): Uint8Array {
  const normalized = b64.replace(/-/g, "+").replace(/_/g, "/");
  const binary = atob(normalized);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
}

export function bytesToBase58(bytes: Uint8Array): string {
  if (bytes.length === 0) return "";
  const digits = [0];
  for (let i = 0; i < bytes.length; i += 1) {
    let carry = bytes[i];
    for (let j = 0; j < digits.length; j += 1) {
      carry += digits[j] << 8;
      digits[j] = carry % 58;
      carry = (carry / 58) | 0;
    }
    while (carry > 0) {
      digits.push(carry % 58);
      carry = (carry / 58) | 0;
    }
  }
  let output = "";
  for (let k = 0; k < bytes.length && bytes[k] === 0; k += 1) {
    output += "1";
  }
  for (let q = digits.length - 1; q >= 0; q -= 1) {
    output += BASE58_ALPHABET[digits[q]];
  }
  return output;
}

function decodeMwaAddress(rawAddress: string): string {
  // MWA 2.0 returns base64-encoded 32-byte public key; handle base58 fallback safely too
  try {
    const rawBytes = base64ToUint8Array(rawAddress);
    if (rawBytes.length === 32) {
      return new PublicKey(rawBytes).toBase58();
    }
  } catch {
    // fall through to base58 parse
  }
  return new PublicKey(rawAddress).toBase58();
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

export async function connectInjectedWallet(): Promise<{
  address: string;
  walletName: string;
  transport: WalletTransport;
}> {
  const detected = getSolanaWalletProvider();
  if (!detected) {
    throw new Error(
      "No browser wallet extension detected. On mobile, use Solana Mobile Wallet Adapter or open TailGuard inside Phantom or Solflare."
    );
  }
  const res = await detected.provider.connect();
  const pk =
    (res && typeof res === "object" && "publicKey" in res ? res.publicKey?.toString() : null) ||
    detected.provider.publicKey?.toString();
  if (!pk) {
    throw new Error(`${detected.name} did not return a public key.`);
  }
  activeTransport = "injected";
  return { address: pk, walletName: detected.name, transport: "injected" };
}

export async function connectViaMobileWalletAdapter(): Promise<{
  address: string;
  walletName: string;
  transport: WalletTransport;
}> {
  const storedToken =
    cachedMwaAuthToken ||
    (typeof window !== "undefined" ? window.sessionStorage.getItem(MWA_AUTH_STORAGE_KEY) : null);

  const authResult = await transact(async (wallet) => {
    return wallet.authorize({
      chain: "solana:devnet",
      identity: getAppIdentity(),
      auth_token: storedToken || undefined,
    });
  });

  const firstAccount = authResult.accounts?.[0];
  if (!firstAccount?.address) {
    throw new Error("Mobile Wallet Adapter did not return an authorized Solana account.");
  }

  cachedMwaAuthToken = authResult.auth_token;
  try {
    window.sessionStorage.setItem(MWA_AUTH_STORAGE_KEY, authResult.auth_token);
  } catch {
    // ignore storage limits
  }

  activeTransport = "mwa";
  const address = decodeMwaAddress(firstAccount.address);
  return {
    address,
    walletName: firstAccount.label || "Mobile Wallet Adapter",
    transport: "mwa",
  };
}

export async function connectSolanaWallet(): Promise<{
  address: string;
  walletName: string;
  transport: WalletTransport;
}> {
  if (getSolanaWalletProvider()) {
    return connectInjectedWallet();
  }
  if (isAndroidDevice()) {
    return connectViaMobileWalletAdapter();
  }
  throw new Error(
    "No Solana wallet detected. On Android use Mobile Wallet Adapter, or open TailGuard inside Phantom or Solflare."
  );
}

export async function disconnectSolanaWallet(): Promise<void> {
  if (activeTransport === "mwa") {
    const token =
      cachedMwaAuthToken ||
      (typeof window !== "undefined" ? window.sessionStorage.getItem(MWA_AUTH_STORAGE_KEY) : null);
    cachedMwaAuthToken = null;
    try {
      window.sessionStorage.removeItem(MWA_AUTH_STORAGE_KEY);
    } catch {
      // ignore
    }
    if (token) {
      try {
        await transact(async (wallet) => {
          await wallet.deauthorize({ auth_token: token });
        });
      } catch {
        // user dismissed wallet sheet; local disconnect still completes
      }
    }
    activeTransport = "injected";
    return;
  }

  const detected = getSolanaWalletProvider();
  if (detected?.provider.disconnect) {
    try {
      await detected.provider.disconnect();
    } catch {
      // ignore provider-specific disconnect rejection
    }
  }
}

export async function signAndSendBase64Tx(txBase64: string): Promise<string> {
  if (activeTransport === "mwa") {
    const token =
      cachedMwaAuthToken ||
      (typeof window !== "undefined" ? window.sessionStorage.getItem(MWA_AUTH_STORAGE_KEY) : null);

    const rawSigB64 = await transact(async (wallet) => {
      const auth = await wallet.authorize({
        chain: "solana:devnet",
        identity: getAppIdentity(),
        auth_token: token || undefined,
      });
      cachedMwaAuthToken = auth.auth_token;
      const result = await wallet.signAndSendTransactions({
        payloads: [txBase64],
      });
      return result.signatures?.[0];
    });

    if (!rawSigB64) {
      throw new Error("Mobile Wallet Adapter did not return a transaction signature.");
    }
    // MWA returns base64-encoded 64-byte signature; convert to standard Base58 for Solscan & RPC
    const sigBytes = base64ToUint8Array(rawSigB64);
    return sigBytes.length === 64 ? bytesToBase58(sigBytes) : rawSigB64;
  }

  const detected = getSolanaWalletProvider();
  if (!detected || !detected.provider.signAndSendTransaction) {
    throw new Error(
      "No Solana wallet capable of signing was detected. Connect via Mobile Wallet Adapter (Android) or open TailGuard inside Phantom or Solflare on Devnet."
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
