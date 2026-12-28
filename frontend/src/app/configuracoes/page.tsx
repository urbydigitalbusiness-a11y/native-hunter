"use client";

import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorState } from "@/components/Shell";
import { apiGet, apiSend } from "@/lib/api";

type Network = { id: string; name: string; website: string | null; status: string };
type Publisher = { id: string; name: string; domain: string; country_code: string; category: string | null; monitoring_status: string; priority: number };
type Page = { id: string; url: string; status: string; page_type: string | null; priority: number };

const inputClass = "rounded-lg border border-white/15 bg-[#0d1428] px-3 py-2 text-sm";
const buttonClass = "rounded-lg bg-emerald-400 px-3 py-2 text-sm font-semibold text-slate-950 disabled:opacity-50";
const ghostClass = "rounded-lg border border-white/20 px-3 py-1.5 text-sm disabled:opacity-50";

export default function ConfiguracoesPage() {
  const [networks, setNetworks] = useState<Network[]>([]);
  const [publishers, setPublishers] = useState<Publisher[]>([]);
  const [pages, setPages] = useState<Record<string, Page[]>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [networkName, setNetworkName] = useState("");
  const [publisherForm, setPublisherForm] = useState({ name: "", domain: "", country_code: "AR", category: "", priority: 2 });
  const [pageUrls, setPageUrls] = useState<Record<string, string>>({});
  const [country, setCountry] = useState("AR");
  const [keywords, setKeywords] = useState<string[]>([]);
  const [keyword, setKeyword] = useState("");

  const load = useCallback(async () => {
    try {
      const [n, p] = await Promise.all([
        apiGet<Network[]>("/api/backend/ad-networks?limit=100"),
        apiGet<Publisher[]>("/api/backend/publishers?limit=100"),
      ]);
      setNetworks(n); setPublishers(p); setError("");
    } catch {
      setError("Não foi possível carregar configurações da API.");
    }
  }, []);

  useEffect(() => {
    load();
    setCountry(localStorage.getItem("nh-country") || "AR");
    try { setKeywords(JSON.parse(localStorage.getItem("nh-keywords") || "[]")); } catch { setKeywords([]); }
  }, [load]);

  async function act(fn: () => Promise<unknown>, message: string) {
    setBusy(true); setError(""); setNotice("");
    try { await fn(); setNotice(message); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : "Falha na operação."); }
    finally { setBusy(false); }
  }

  async function loadPages(publisherId: string) {
    try {
      const data = await apiGet<Page[]>(`/api/backend/publishers/${publisherId}/pages?limit=100`);
      setPages((prev) => ({ ...prev, [publisherId]: data }));
    } catch { setError("Não foi possível carregar as páginas deste publisher."); }
  }

  function saveKeywords(next: string[]) {
    setKeywords(next);
    localStorage.setItem("nh-keywords", JSON.stringify(next));
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold">Configurações</h1>
        <p className="mt-1 text-sm text-slate-400">
          Redes e publishers nascem pausados. Ativar uma página com o worker rodando é o gatilho da coleta, faça só com autorização de coleta.
        </p>
      </div>
      {error && <ErrorState message={error} />}
      {notice && <p className="rounded-xl border border-emerald-400/30 bg-emerald-400/10 p-4 text-sm text-emerald-200">{notice}</p>}

      <section className="rounded-xl border border-white/10 bg-[#121a2d] p-5">
        <h2 className="mb-4 font-semibold">Redes de anúncios</h2>
        {networks.length === 0 ? (
          <EmptyState title="Nenhuma rede cadastrada" hint="Cadastre Taboola, Outbrain e MGID com o nome canônico exato. Elas nascem pausadas." />
        ) : (
          <ul className="mb-4 space-y-2 text-sm">
            {networks.map((n) => (
              <li key={n.id} className="flex flex-wrap items-center justify-between gap-3">
                <span>{n.name} <span className="text-slate-500">· {n.status}</span></span>
                <button disabled={busy} className={ghostClass}
                  onClick={() => act(() => apiSend(`/api/backend/ad-networks/${n.id}`, "PATCH", { status: n.status === "active" ? "paused" : "active" }), `Rede ${n.name} atualizada.`)}>
                  {n.status === "active" ? "Pausar" : "Ativar"}
                </button>
              </li>
            ))}
          </ul>
        )}
        <form className="flex flex-wrap gap-3" onSubmit={(e) => { e.preventDefault(); act(() => apiSend("/api/backend/ad-networks", "POST", { name: networkName.trim() }), "Rede criada pausada."); setNetworkName(""); }}>
          <input className={inputClass} placeholder="Nome canônico, ex.: Taboola" value={networkName} onChange={(e) => setNetworkName(e.target.value)} required />
          <button disabled={busy} className={buttonClass}>Criar pausada</button>
        </form>
      </section>

      <section className="rounded-xl border border-white/10 bg-[#121a2d] p-5">
        <h2 className="mb-4 font-semibold">Publishers e páginas</h2>
        {publishers.length === 0 ? (
          <EmptyState title="Nenhum publisher cadastrado" hint="Cadastre somente publishers aprovados. Eles nascem pausados e as páginas pendentes." />
        ) : (
          <div className="mb-5 space-y-4">
            {publishers.map((p) => (
              <div key={p.id} className="rounded-lg border border-white/10 p-4">
                <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
                  <span><strong>{p.name}</strong> <span className="text-slate-400">{p.domain} · {p.country_code} · {p.monitoring_status} · prioridade {p.priority}</span></span>
                  <span className="flex gap-2">
                    <button disabled={busy} className={ghostClass} onClick={() => loadPages(p.id)}>Ver páginas</button>
                    <button disabled={busy} className={ghostClass}
                      onClick={() => act(() => apiSend(`/api/backend/publishers/${p.id}`, "PATCH", { monitoring_status: p.monitoring_status === "active" ? "paused" : "active" }), `Publisher ${p.name} atualizado.`)}>
                      {p.monitoring_status === "active" ? "Pausar" : "Ativar"}
                    </button>
                  </span>
                </div>
                {pages[p.id] && (
                  <ul className="mt-3 space-y-2 text-sm">
                    {pages[p.id].length === 0 && <li className="text-slate-400">Nenhuma página cadastrada.</li>}
                    {pages[p.id].map((page) => (
                      <li key={page.id} className="flex flex-wrap items-center justify-between gap-3">
                        <span className="truncate text-slate-300">{page.url} <span className="text-slate-500">· {page.status}</span></span>
                        <button disabled={busy} className={ghostClass}
                          onClick={() => act(async () => { await apiSend(`/api/backend/publisher-pages/${page.id}`, "PATCH", { status: page.status === "active" ? "paused" : "active" }); await loadPages(p.id); }, "Página atualizada.")}>
                          {page.status === "active" ? "Pausar página" : "Ativar página"}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                <form className="mt-3 flex flex-wrap gap-3" onSubmit={(e) => {
                  e.preventDefault();
                  act(async () => {
                    await apiSend(`/api/backend/publishers/${p.id}/pages`, "POST", { url: (pageUrls[p.id] || "").trim() });
                    await loadPages(p.id);
                  }, "Página criada pendente.");
                  setPageUrls({ ...pageUrls, [p.id]: "" });
                }}>
                  <input className={`${inputClass} min-w-64 flex-1`} placeholder={`URL dentro de ${p.domain}`} required
                    value={pageUrls[p.id] || ""} onChange={(e) => setPageUrls({ ...pageUrls, [p.id]: e.target.value })} />
                  <button disabled={busy} className={buttonClass}>Adicionar página pendente</button>
                </form>
              </div>
            ))}
          </div>
        )}
        <form className="flex flex-wrap gap-3" onSubmit={(e) => {
          e.preventDefault();
          act(() => apiSend("/api/backend/publishers", "POST", {
            name: publisherForm.name.trim(), domain: publisherForm.domain.trim(),
            country_code: publisherForm.country_code, category: publisherForm.category.trim() || null,
            priority: publisherForm.priority,
          }), "Publisher criado pausado.");
        }}>
          <input className={inputClass} placeholder="Nome" required value={publisherForm.name} onChange={(e) => setPublisherForm({ ...publisherForm, name: e.target.value })} />
          <input className={inputClass} placeholder="domínio.com.ar" required value={publisherForm.domain} onChange={(e) => setPublisherForm({ ...publisherForm, domain: e.target.value })} />
          <input className={`${inputClass} w-20 uppercase`} maxLength={2} value={publisherForm.country_code} onChange={(e) => setPublisherForm({ ...publisherForm, country_code: e.target.value.toUpperCase() })} />
          <input className={inputClass} placeholder="Categoria" value={publisherForm.category} onChange={(e) => setPublisherForm({ ...publisherForm, category: e.target.value })} />
          <button disabled={busy} className={buttonClass}>Criar pausado</button>
        </form>
      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-white/10 bg-[#121a2d] p-5">
          <h2 className="mb-3 font-semibold">País padrão</h2>
          <p className="mb-3 text-sm text-slate-400">Preferência local deste navegador. O escopo de coleta do servidor é definido por CAPTURE_COUNTRY_CODE na API.</p>
          <div className="flex gap-3">
            <input className={`${inputClass} w-24 uppercase`} maxLength={2} value={country} onChange={(e) => setCountry(e.target.value.toUpperCase())} />
            <button className={buttonClass} onClick={() => { localStorage.setItem("nh-country", country); setNotice(`País padrão local: ${country}`); }}>Salvar local</button>
          </div>
        </div>
        <div className="rounded-xl border border-white/10 bg-[#121a2d] p-5">
          <h2 className="mb-3 font-semibold">Palavras-chave salvas</h2>
          <p className="mb-3 text-sm text-slate-400">Buscas salvas locais deste navegador, ainda sem modelo no banco. Clicar abre a biblioteca filtrada.</p>
          <div className="mb-3 flex flex-wrap gap-2">
            {keywords.length === 0 && <span className="text-sm text-slate-400">Nenhuma palavra-chave salva.</span>}
            {keywords.map((k) => (
              <span key={k} className="flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-sm">
                <a href={`/?search=${encodeURIComponent(k)}`} className="text-emerald-200 hover:underline">{k}</a>
                <button aria-label={`Remover ${k}`} onClick={() => saveKeywords(keywords.filter((x) => x !== k))}>×</button>
              </span>
            ))}
          </div>
          <form className="flex gap-3" onSubmit={(e) => {
            e.preventDefault();
            const value = keyword.trim();
            if (value && !keywords.includes(value)) saveKeywords([...keywords, value]);
            setKeyword("");
          }}>
            <input className={inputClass} placeholder="Ex.: crédito, jubilación, dólar" value={keyword} onChange={(e) => setKeyword(e.target.value)} />
            <button className={buttonClass}>Salvar</button>
          </form>
        </div>
      </section>
    </div>
  );
}
