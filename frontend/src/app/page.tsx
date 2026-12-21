"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { BarChart, EmptyState, ErrorState } from "@/components/Shell";
import { apiGet, fmtDate, safeUrl, type Library, type Observation, type Overview } from "@/lib/api";

type Named = { id: string; name: string; status?: string; monitoring_status?: string; domain?: string };

const TOTAL_LABELS: [string, string][] = [
  ["ads", "Anúncios"], ["observations", "Observações"], ["creatives", "Criativos"],
  ["offers", "Ofertas"], ["publishers", "Publishers"], ["networks", "Redes"],
  ["landing_pages", "Landing pages"],
];

function AdCard({ ad }: { ad: Observation }) {
  const image = safeUrl(ad.creative_image_url);
  return (
    <article className="overflow-hidden rounded-xl border border-white/10 bg-[#121a2d]">
      <Link href={`/ads/${ad.ad_id}`} className="block">
        {image ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={image} alt="Criativo do anúncio" className="aspect-video w-full object-cover" loading="lazy" />
        ) : (
          <div className="flex aspect-video items-center justify-center bg-slate-800 px-4 text-center text-sm text-slate-400">
            Sem imagem do criativo armazenada
          </div>
        )}
      </Link>
      <div className="space-y-2 p-4">
        <p className="text-xs font-medium text-emerald-300">
          {ad.network_name ?? "Rede não identificada"} · {ad.device_type ?? "dispositivo n/d"} · {ad.country_code ?? "país n/d"}
        </p>
        <h3 className="font-semibold leading-snug">
          <Link href={`/ads/${ad.ad_id}`} className="hover:underline">{ad.title ?? "Sem título"}</Link>
        </h3>
        {ad.description && <p className="line-clamp-3 text-sm text-slate-300">{ad.description}</p>}
        <p className="text-xs text-slate-400">
          {ad.publisher_name ?? ad.publisher_domain ?? "Publisher n/d"}
          {ad.offer_name ? ` · ${ad.offer_name}` : ""}
        </p>
        <p className="text-xs text-slate-500">Observado em {fmtDate(ad.observed_at)}</p>
        <div className="flex flex-wrap gap-3 pt-1 text-sm">
          <Link href={`/ads/${ad.ad_id}`} className="text-emerald-300 underline">Detalhes e evidências</Link>
          {safeUrl(ad.source_url) && (
            <a href={safeUrl(ad.source_url)} target="_blank" rel="noopener noreferrer" className="text-slate-300 underline">Página de origem</a>
          )}
          {safeUrl(ad.landing_page_url) && (
            <a href={safeUrl(ad.landing_page_url)} target="_blank" rel="noopener noreferrer" className="text-slate-300 underline">Landing page</a>
          )}
        </div>
      </div>
    </article>
  );
}

export default function DashboardPage() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [library, setLibrary] = useState<Library | null>(null);
  const [networks, setNetworks] = useState<Named[]>([]);
  const [publishers, setPublishers] = useState<Named[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [offset, setOffset] = useState(0);
  const [form, setForm] = useState({ search: "", device: "", network: "", publisher: "", country: "AR", from: "", to: "" });
  const [filters, setFilters] = useState(form);

  useEffect(() => {
    const initial = new URLSearchParams(window.location.search).get("search");
    if (initial) {
      setForm((prev) => ({ ...prev, search: initial }));
      setFilters((prev) => ({ ...prev, search: initial }));
    }
    const controller = new AbortController();
    Promise.all([
      apiGet<Named[]>("/api/backend/ad-networks?limit=100", controller.signal).catch(() => []),
      apiGet<Named[]>("/api/backend/publishers?limit=100", controller.signal).catch(() => []),
    ]).then(([n, p]) => { setNetworks(n); setPublishers(p); });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError("");
    const params = new URLSearchParams({ limit: "30", offset: String(offset) });
    if (filters.country) params.set("country_code", filters.country);
    if (filters.search) params.set("search", filters.search);
    if (filters.device) params.set("device_type", filters.device);
    if (filters.network) params.set("network_id", filters.network);
    if (filters.publisher) params.set("publisher_id", filters.publisher);
    if (filters.from) params.set("observed_from", new Date(filters.from).toISOString());
    if (filters.to) params.set("observed_to", new Date(filters.to).toISOString());
    const overviewParams = filters.country ? `?country_code=${filters.country}` : "";
    Promise.all([
      apiGet<Overview>(`/api/backend/dashboard/overview${overviewParams}`, controller.signal),
      apiGet<Library>(`/api/backend/dashboard/library?${params}`, controller.signal),
    ])
      .then(([o, l]) => { setOverview(o); setLibrary(l); })
      .catch(() => {
        if (!controller.signal.aborted) {
          setError("Não foi possível carregar a API. Verifique BACKEND_API_URL, o token no servidor do frontend e se o backend está no ar.");
          setOverview(null); setLibrary(null);
        }
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [filters, offset]);

  const inputClass = "rounded-lg border border-white/15 bg-[#121a2d] px-3 py-2 text-sm";
  return (
    <div className="space-y-10">
      <section>
        <h1 className="text-2xl font-semibold">Visão geral</h1>
        <p className="mt-1 text-sm text-slate-400">
          Indicadores reais do banco{filters.country ? ` · país ${filters.country}` : ""}.
          {overview?.last_observed_at ? ` Última observação: ${fmtDate(overview.last_observed_at)}.` : " Nenhuma observação registrada ainda."}
        </p>
        {error && <div className="mt-4"><ErrorState message={error} /></div>}
        <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {TOTAL_LABELS.map(([key, label]) => (
            <div key={key} className="rounded-xl border border-white/10 bg-[#121a2d] p-4">
              <p className="text-sm text-slate-400">{label}</p>
              <p className="mt-1 text-2xl font-semibold">{overview?.totals[key] ?? "—"}</p>
            </div>
          ))}
          <div className="rounded-xl border border-emerald-400/20 bg-[#121a2d] p-4">
            <p className="text-sm text-slate-400">Observações 24h / 7d</p>
            <p className="mt-1 text-2xl font-semibold">
              {overview ? `${overview.observations_24h} / ${overview.observations_7d}` : "—"}
            </p>
          </div>
        </div>
        {overview && (
          <>
            <div className="mt-5 grid gap-4 lg:grid-cols-3">
              <BarChart title="Observações por rede" rows={overview.by_network} />
              <BarChart title="Observações por publisher" rows={overview.by_publisher} />
              <BarChart title="Observações por dispositivo" rows={overview.by_device} />
            </div>
            <div className="mt-4 rounded-xl border border-white/10 bg-[#121a2d] p-4">
              <h2 className="mb-3 font-semibold">Observações por dia, últimos 14 dias</h2>
              {overview.observations_by_day.length === 0 ? (
                <p className="text-sm text-slate-400">Sem observações nos últimos 14 dias.</p>
              ) : (
                <div className="flex h-36 items-end gap-2" role="img" aria-label="Gráfico de observações por dia">
                  {overview.observations_by_day.map((row) => {
                    const max = Math.max(1, ...overview.observations_by_day.map((r) => r.observations));
                    return (
                      <div key={row.day} className="flex min-w-0 flex-1 flex-col items-center gap-1">
                        <span className="text-xs font-medium">{row.observations}</span>
                        <div className="w-full rounded-t bg-emerald-400" style={{ height: `${Math.max(4, Math.round((row.observations / max) * 96))}px` }} />
                        <span className="w-full truncate text-center text-[10px] text-slate-500">{row.day.slice(5)}</span>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </>
        )}
        {overview && (
          <div className="mt-5 grid gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-white/10 bg-[#121a2d] p-4">
              <h2 className="mb-3 font-semibold">Atividade recente</h2>
              {overview.recent_observations.length === 0 ? (
                <p className="text-sm text-slate-400">Nenhuma observação recente. A coleta real ainda não foi ativada ou o banco está vazio.</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {overview.recent_observations.slice(0, 6).map((o) => (
                    <li key={o.observation_id} className="flex justify-between gap-3">
                      <Link href={`/ads/${o.ad_id}`} className="truncate text-emerald-200 hover:underline">{o.title ?? "Sem título"}</Link>
                      <span className="shrink-0 text-slate-400">{fmtDate(o.observed_at)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div className="rounded-xl border border-white/10 bg-[#121a2d] p-4">
              <h2 className="mb-3 font-semibold">Execuções e agentes recentes</h2>
              {overview.recent_runs.length === 0 && overview.recent_agent_logs.length === 0 ? (
                <p className="text-sm text-slate-400">Nenhuma execução ou log de agente registrado ainda.</p>
              ) : (
                <ul className="space-y-2 text-sm text-slate-300">
                  {overview.recent_runs.slice(0, 3).map((run) => (
                    <li key={run.run_id}>Execução {run.status} · {run.ads_detected} anúncios · {fmtDate(run.started_at)}</li>
                  ))}
                  {overview.recent_agent_logs.slice(0, 3).map((log, i) => (
                    <li key={i}>{log.agent_name}: {log.message}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </section>

      <section id="biblioteca" className="scroll-mt-24">
        <h2 className="text-2xl font-semibold">Biblioteca de anúncios</h2>
        <form
          className="my-4 flex flex-wrap gap-3"
          onSubmit={(e) => { e.preventDefault(); setOffset(0); setFilters({ ...form, search: form.search.trim() }); }}
        >
          <input className={`${inputClass} min-w-56 flex-1`} placeholder="Buscar título, descrição, oferta, publisher ou domínio"
            value={form.search} onChange={(e) => setForm({ ...form, search: e.target.value })} />
          <select aria-label="Rede" className={inputClass} value={form.network} onChange={(e) => setForm({ ...form, network: e.target.value })}>
            <option value="">Todas as redes</option>
            {networks.map((n) => <option key={n.id} value={n.id}>{n.name}</option>)}
          </select>
          <select aria-label="Publisher" className={inputClass} value={form.publisher} onChange={(e) => setForm({ ...form, publisher: e.target.value })}>
            <option value="">Todos os publishers</option>
            {publishers.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
          <select aria-label="Dispositivo" className={inputClass} value={form.device} onChange={(e) => setForm({ ...form, device: e.target.value })}>
            <option value="">Todos os dispositivos</option>
            <option value="mobile">Mobile</option>
            <option value="desktop">Desktop</option>
          </select>
          <input aria-label="País" className={`${inputClass} w-20 uppercase`} maxLength={2} placeholder="AR"
            value={form.country} onChange={(e) => setForm({ ...form, country: e.target.value.toUpperCase() })} />
          <input aria-label="Observado de" type="date" className={inputClass} value={form.from} onChange={(e) => setForm({ ...form, from: e.target.value })} />
          <input aria-label="Observado até" type="date" className={inputClass} value={form.to} onChange={(e) => setForm({ ...form, to: e.target.value })} />
          <button className="rounded-lg bg-emerald-400 px-4 py-2 font-semibold text-slate-950">Filtrar</button>
        </form>
        {loading && <p className="text-slate-400">Carregando…</p>}
        {!loading && library && library.items.length === 0 && (
          <EmptyState title="Nenhum anúncio encontrado" hint="Com a coleta ainda não ativada, a biblioteca fica vazia. Ajuste os filtros ou ative a primeira coleta controlada." />
        )}
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {library?.items.map((ad) => <AdCard key={ad.observation_id} ad={ad} />)}
        </div>
        {library && library.total > 0 && (
          <div className="mt-5 flex items-center gap-4">
            <button disabled={offset === 0 || loading} onClick={() => setOffset(Math.max(0, offset - 30))}
              className="rounded border border-white/20 px-3 py-2 disabled:opacity-40">Anterior</button>
            <span className="text-sm text-slate-400">{library.total} observações</span>
            <button disabled={offset + 30 >= library.total || loading} onClick={() => setOffset(offset + 30)}
              className="rounded border border-white/20 px-3 py-2 disabled:opacity-40">Próxima</button>
          </div>
        )}
      </section>
    </div>
  );
}
