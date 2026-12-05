"use client";

import { useState } from "react";
import { McpQueryResponse, tailguardApi } from "@/lib/api";

export function McpConsoleCard() {
  const [docQuery, setDocQuery] = useState("solana onchain top traders wallet pnl");
  const [loading, setLoading] = useState<string | null>(null);
  const [response, setResponse] = useState<McpQueryResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const runPreset = async (preset: string, query?: string) => {
    setLoading(preset);
    setError(null);
    try {
      const res = await tailguardApi.mcpQuery({ preset, query });
      setResponse(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CoinGecko MCP call failed.");
    } finally {
      setLoading(null);
    }
  };

  const renderedOutput = (() => {
    if (!response) return "";
    const textParts = (response.result?.content || [])
      .map((c) => c.text)
      .filter((t): t is string => Boolean(t));
    if (textParts.length > 0) return textParts.join("\n\n");
    return JSON.stringify(response.result, null, 2);
  })();

  return (
    <section className="min-w-0 overflow-hidden rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-white">
            Live CoinGecko Remote MCP execution
          </h2>
          <p className="mt-1 text-xs text-[#8E98AD]">
            Invoke read-only Code-Mode tools (execute and search_docs) directly on mcp.api.coingecko.com over Streamable HTTP JSON-RPC.
          </p>
        </div>
        {response?.server_info?.version && (
          <span className="font-data text-xs text-[#14F195]">
            Server v{response.server_info.version}
          </span>
        )}
      </div>

      <div className="mt-4 flex flex-wrap gap-2.5">
        <button
          type="button"
          onClick={() => runPreset("sol_vs_gold")}
          disabled={loading !== null}
          className="min-h-[44px] rounded-xl bg-[#14F195] px-4 py-2 text-xs font-semibold text-[#08090D] transition hover:bg-[#2BF5A1] disabled:opacity-50"
        >
          {loading === "sol_vs_gold" ? "Executing on MCP..." : "Execute: SOL vs Tokenized Gold"}
        </button>

        <button
          type="button"
          onClick={() => runPreset("solana_ecosystem_top")}
          disabled={loading !== null}
          className="min-h-[44px] rounded-xl border border-[#202738] bg-[#0C0F17] px-4 py-2 text-xs font-semibold text-white transition hover:border-[#2E374E] hover:bg-[#191F2E] disabled:opacity-50"
        >
          {loading === "solana_ecosystem_top"
            ? "Executing on MCP..."
            : "Execute: Top Solana Volume"}
        </button>
      </div>

      <form
        className="mt-4 flex flex-wrap gap-2 sm:flex-nowrap"
        onSubmit={(e) => {
          e.preventDefault();
          runPreset("search_docs", docQuery);
        }}
      >
        <label htmlFor="mcp-docs-query" className="sr-only">
          Search CoinGecko API documentation via MCP search_docs
        </label>
        <input
          id="mcp-docs-query"
          value={docQuery}
          onChange={(e) => setDocQuery(e.target.value)}
          placeholder="Search CoinGecko API docs via MCP (e.g. tokenized stocks rwa)"
          className="min-h-[44px] w-full rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-2 text-xs text-white placeholder:text-[#8E98AD] focus:border-[#14F195]"
        />
        <button
          type="submit"
          disabled={loading !== null || !docQuery.trim()}
          className="min-h-[44px] shrink-0 rounded-xl border border-[#2E374E] bg-[#0C0F17] px-4 py-2 text-xs font-semibold text-white transition hover:border-[#14F195] hover:text-[#14F195] disabled:opacity-50"
        >
          {loading === "search_docs" ? "Searching..." : "MCP search_docs"}
        </button>
      </form>

      {error && (
        <div
          role="alert"
          className="mt-4 rounded-xl border border-[#F43F5E]/40 bg-[#2A1219] p-3 text-xs text-[#FDA4AF]"
        >
          {error}
        </div>
      )}

      {response ? (
        <div className="mt-4 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#0C0F17] px-3.5 py-2 font-data text-xs text-[#CBD5E1]">
            <span>Tool called: {response.tool}</span>
            <span className="text-[#8E98AD]">{response.intent || response.query}</span>
          </div>
          <pre className="max-h-72 max-w-full overflow-x-auto overflow-y-auto rounded-xl border border-[#202738] bg-[#08090D] p-3.5 font-data text-[11px] leading-relaxed text-[#CBD5E1]">
            {renderedOutput}
          </pre>
        </div>
      ) : (
        <div className="mt-4 rounded-xl border border-[#202738] bg-[#0C0F17] p-4 text-xs text-[#8E98AD]">
          Run one of the live CoinGecko MCP commands above to inspect real JSON-RPC tool execution directly from CoinGecko&apos;s remote server.
        </div>
      )}
    </section>
  );
}

