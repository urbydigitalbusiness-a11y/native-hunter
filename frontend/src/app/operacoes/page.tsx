"use client";

import { useEffect, useState } from "react";
import { EmptyState, ErrorState } from "@/components/Shell";
import { apiGet, fmtDate } from "@/lib/api";

type Job = { job_id: string; status: string; priority: number; attempts: number; max_attempts: number; scheduled_at: string | null; page_url: string | null };
type Run = { run_id: string; status: string; worker_name: string | null; started_at: string | null; finished_at: string | null; pages_checked: number; ads_detected: number; error_code: string | null; error_message: string | null };
type Failure = { agent_name: string; level: string; event_type: string; message: string; created_at: string | null };
type Operations = {
  jobs_by_status: Record<string, number>;
  runs_by_status: Record<string, number>;
  queue: Job[]; recent_jobs: Job[]; recent_runs: Run[]; failures: Failure[];
};

function StatusCounts({ title, counts }: { title: string; counts: Record<string, number> }) {
  const entries = Object.entries(counts);
  return (
    <div className="rounded-xl border border-white/10 bg-[#121a2d] p-4">
      <h2 className="mb-3 font-semibold">{title}</h2>
      {entries.length === 0 ? <p className="text-sm text-slate-400">Nenhum registro ainda.</p> : (
        <ul className="space-y-2 text-sm">
          {entries.map(([status, count]) => (
            <li key={status} className="flex justify-between"><span className="text-slate-300">{status}</span><span className="font-medium">{count}</span></li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function OperacoesPage() {
  const [data, setData] = useState<Operations | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    const load = () =>
      apiGet<Operations>("/api/backend/dashboard/operations")
        .then((d) => { if (!cancelled) { setData(d); setError(""); } })
        .catch(() => { if (!cancelled) setError("Não foi possível carregar operações da API."); });
    load();
    const timer = setInterval(load, 30000);
    return () => { cancelled = true; clearInterval(timer); };
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Operações</h1>
        <p className="mt-1 text-sm text-slate-400">Fila de captura, execuções e falhas reais da API, atualizado a cada 30s.</p>
      </div>
      {error && <ErrorState message={error} />}
      {!data && !error && <p className="text-slate-400">Carregando…</p>}
      {data && (
        <>
          <div className="grid gap-4 md:grid-cols-2">
            <StatusCounts title="Tarefas por status" counts={data.jobs_by_status} />
            <StatusCounts title="Execuções por status" counts={data.runs_by_status} />
          </div>
          <section className="rounded-xl border border-white/10 bg-[#121a2d] p-4">
            <h2 className="mb-3 font-semibold">Fila atual</h2>
            {data.queue.length === 0 ? <p className="text-sm text-slate-400">Fila vazia. Nenhuma tarefa aguardando ou executando.</p> : (
              <ul className="space-y-2 text-sm">
                {data.queue.map((job) => (
                  <li key={job.job_id} className="flex flex-wrap justify-between gap-2">
                    <span className="truncate text-slate-300">{job.page_url ?? job.job_id}</span>
                    <span className="text-slate-400">{job.status} · prioridade {job.priority} · tentativa {job.attempts}/{job.max_attempts} · {fmtDate(job.scheduled_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="rounded-xl border border-white/10 bg-[#121a2d] p-4">
            <h2 className="mb-3 font-semibold">Execuções recentes</h2>
            {data.recent_runs.length === 0 ? <p className="text-sm text-slate-400">Nenhuma execução registrada ainda.</p> : (
              <ul className="space-y-2 text-sm">
                {data.recent_runs.map((run) => (
                  <li key={run.run_id} className="flex flex-wrap justify-between gap-2">
                    <span className="text-slate-300">{run.status} · {run.worker_name ?? "worker n/d"} · {run.pages_checked} páginas · {run.ads_detected} anúncios</span>
                    <span className="text-slate-400">{fmtDate(run.started_at)}{run.error_code ? ` · ${run.error_code}` : ""}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="rounded-xl border border-white/10 bg-[#121a2d] p-4">
            <h2 className="mb-3 font-semibold">Falhas e avisos</h2>
            {data.failures.length === 0 ? <p className="text-sm text-slate-400">Nenhuma falha ou aviso registrado.</p> : (
              <ul className="space-y-2 text-sm">
                {data.failures.map((failure, i) => (
                  <li key={i} className="text-slate-300">
                    <span className={failure.level === "error" ? "text-red-300" : "text-amber-300"}>{failure.level}</span>
                    {" "}{failure.agent_name}: {failure.message}
                    <span className="text-slate-500"> · {fmtDate(failure.created_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
          {data.recent_jobs.length === 0 && data.recent_runs.length === 0 && (
            <EmptyState title="Pipeline ainda sem execuções" hint="Isso é o estado real antes da ativação da coleta na Argentina." />
          )}
        </>
      )}
    </div>
  );
}
