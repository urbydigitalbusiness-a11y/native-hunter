"use client";

import { useEffect, useState } from "react";
import { EmptyState, ErrorState } from "@/components/Shell";
import { apiGet, fmtDate } from "@/lib/api";

type Agent = {
  role: string; name: string; reported: boolean;
  last_event_type: string | null; last_message: string | null;
  last_level: string | null; last_seen_at: string | null; log_count: number;
};

export default function AgentesPage() {
  const [agents, setAgents] = useState<Agent[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    const load = () =>
      apiGet<{ agents: Agent[] }>("/api/backend/dashboard/agents")
        .then((data) => { if (!cancelled) { setAgents(data.agents); setError(""); } })
        .catch(() => { if (!cancelled) setError("Não foi possível carregar o status dos agentes da API."); });
    load();
    const timer = setInterval(load, 30000);
    return () => { cancelled = true; clearInterval(timer); };
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Sete agentes</h1>
        <p className="mt-1 text-sm text-slate-400">
          Status derivado dos logs reais gravados na API, atualizado a cada 30s. Agente sem log aparece como nunca reportou, sem status inventado.
        </p>
      </div>
      {error && <ErrorState message={error} />}
      {!agents && !error && <p className="text-slate-400">Carregando…</p>}
      {agents && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {agents.map((agent) => (
            <article key={agent.role} className="rounded-xl border border-white/10 bg-[#121a2d] p-4">
              <div className="flex items-center justify-between gap-3">
                <h2 className="font-semibold">{agent.name}</h2>
                <span className={`rounded-full px-2 py-1 text-xs font-medium ${agent.reported ? "bg-emerald-400/15 text-emerald-300" : "bg-slate-700/60 text-slate-300"}`}>
                  {agent.reported ? "reportou atividade" : "aguardando / nunca reportou"}
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-500">{agent.role} · {agent.log_count} logs</p>
              {agent.reported ? (
                <div className="mt-3 space-y-1 text-sm text-slate-300">
                  <p>{agent.last_message}</p>
                  <p className="text-xs text-slate-500">
                    {agent.last_event_type} · {agent.last_level} · {fmtDate(agent.last_seen_at)}
                  </p>
                </div>
              ) : (
                <p className="mt-3 text-sm text-slate-400">Sem atividade registrada na API ainda.</p>
              )}
            </article>
          ))}
        </div>
      )}
      {agents && agents.every((a) => !a.reported) && (
        <EmptyState title="Nenhum agente reportou à API ainda" hint="Os sete chats estão verificados e aguardando configuração real. Quando a coleta for ativada, os logs aparecem aqui." />
      )}
    </div>
  );
}
