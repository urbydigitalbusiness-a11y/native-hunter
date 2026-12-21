"use client";

import { useEffect, useState } from "react";

type Summary = Record<string, number>;
type Ad = {
  observation_id: string; title: string | null; description: string | null;
  creative_image_url: string | null; publisher_name: string | null;
  publisher_domain: string | null; network_name: string | null;
  offer_name: string | null; advertiser_name: string | null;
  landing_page_url: string | null; device_type: string | null; observed_at: string;
};
type Library = { items: Ad[]; total: number; limit: number; offset: number };
const labels: [string, string][] = [
  ["ads", "Anúncios"], ["observations", "Ocorrências"], ["offers", "Ofertas"],
  ["publishers", "Publishers"], ["networks", "Redes"], ["landing_pages", "Landing pages"],
];
function safeUrl(value: string | null) {
  if (!value) return undefined;
  try { const url = new URL(value); return ["https:", "http:"].includes(url.protocol) ? url.href : undefined; }
  catch { return undefined; }
}
export default function DashboardPage() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [library, setLibrary] = useState<Library | null>(null);
  const [search, setSearch] = useState("");
  const [device, setDevice] = useState("");
  const [filters, setFilters] = useState({ search: "", device: "" });
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError("");
    const params = new URLSearchParams({ limit: "30", offset: String(offset), country_code: "AR" });
    if (filters.search) params.set("search", filters.search);
    if (filters.device) params.set("device_type", filters.device);
    Promise.all([
      fetch("/api/dashboard/summary", { signal: controller.signal }).then(r => { if (!r.ok) throw Error(); return r.json(); }),
      fetch("/api/dashboard/library?" + params, { signal: controller.signal }).then(r => { if (!r.ok) throw Error(); return r.json(); }),
    ]).then(([s, l]) => { setSummary(s); setLibrary(l); })
      .catch(() => { if (!controller.signal.aborted) { setError("Não foi possível carregar a API. Verifique BACKEND_API_URL e o backend."); setLibrary(null); setSummary(null); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [filters, offset]);
  return (
    <main className="min-h-screen bg-[#0b1020] text-slate-100">
      <div className="mx-auto max-w-7xl px-5 py-8">
        <header className="border-b border-white/10 pb-6">
          <p className="text-xs font-semibold uppercase tracking-widest text-emerald-300">Argentina · Finance Intelligence</p>
          <h1 className="mt-2 text-3xl font-semibold">Native Intelligence</h1>
          <p className="mt-2 text-sm text-slate-400">Biblioteca visual de anúncios e evidências coletadas.</p>
        </header>
        <section className="mt-7">
          <h2 className="mb-4 text-xl font-semibold">Visão geral</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {labels.map(([key, label]) => <div key={key} className="rounded-xl border border-white/10 bg-[#121a2d] p-4">
              <p className="text-sm text-slate-400">{label}</p><p className="mt-1 text-2xl font-semibold">{summary?.[key] ?? "—"}</p>
            </div>)}
          </div>
        </section>
        <section className="mt-9">
          <h2 className="text-xl font-semibold">Ad Library</h2>
          <form className="my-4 flex flex-wrap gap-3" onSubmit={e => { e.preventDefault(); setOffset(0); setFilters({ search: search.trim(), device }); }}>
            <input className="rounded-lg border border-white/20 bg-[#121a2d] px-3 py-2" placeholder="Buscar título, oferta ou publisher" value={search} onChange={e => setSearch(e.target.value)} />
            <select aria-label="Dispositivo" className="rounded-lg bg-[#121a2d] px-3 py-2" value={device} onChange={e => setDevice(e.target.value)}>
              <option value="">Todos os dispositivos</option><option value="mobile">Mobile</option><option value="desktop">Desktop</option>
            </select>
            <button className="rounded-lg bg-emerald-400 px-4 py-2 font-semibold text-slate-950">Buscar</button>
          </form>
          {error && <p role="alert" className="text-amber-300">{error}</p>}
          {loading && <p className="text-slate-400">Carregando…</p>}
          {!loading && library && library.items.length === 0 && <p className="text-slate-400">Nenhum anúncio encontrado.</p>}
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {library?.items.map(ad => <article key={ad.observation_id} className="overflow-hidden rounded-xl border border-white/10 bg-[#121a2d]">
              {safeUrl(ad.creative_image_url) ? <img src={safeUrl(ad.creative_image_url)} alt="Criativo do anúncio" className="aspect-video w-full object-cover" /> : <div className="flex aspect-video items-center justify-center bg-slate-800 text-sm text-slate-400">Sem imagem disponível</div>}
              <div className="space-y-2 p-4">
                <p className="text-xs text-emerald-300">{ad.network_name ?? "Rede não identificada"} · {ad.device_type ?? "Dispositivo não identificado"}</p>
                <h3 className="font-semibold">{ad.title ?? "Sem título"}</h3>
                <p className="text-sm text-slate-300">{ad.description}</p>
                <p className="text-xs text-slate-400">{ad.publisher_name ?? ad.publisher_domain} · {ad.offer_name ?? "Oferta não identificada"}</p>
                <p className="text-xs text-slate-400">Observado em {new Date(ad.observed_at).toLocaleString("pt-BR")}</p>
                {safeUrl(ad.landing_page_url) && <a className="text-sm text-emerald-300 underline" href={safeUrl(ad.landing_page_url)} target="_blank" rel="noopener noreferrer">Abrir landing page</a>}
              </div>
            </article>)}
          </div>
          {library && <div className="mt-5 flex items-center gap-4">
            <button disabled={offset === 0 || loading} onClick={() => setOffset(Math.max(0, offset - 30))} className="rounded border px-3 py-2 disabled:opacity-40">Anterior</button>
            <span className="text-sm text-slate-400">{library.total} ocorrências</span>
            <button disabled={offset + 30 >= library.total || loading} onClick={() => setOffset(offset + 30)} className="rounded border px-3 py-2 disabled:opacity-40">Próxima</button>
          </div>}
        </section>
      </div>
    </main>
  );
}
