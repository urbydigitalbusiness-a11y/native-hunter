"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { EmptyState, ErrorState } from "@/components/Shell";
import { apiGet, fmtDate, safeUrl, type AdDetail } from "@/lib/api";

export default function AdDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [detail, setDetail] = useState<AdDetail | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    apiGet<AdDetail>(`/api/backend/dashboard/ads/${encodeURIComponent(id)}`, controller.signal)
      .then(setDetail)
      .catch(() => { if (!controller.signal.aborted) setError("Não foi possível carregar este anúncio. Ele pode não existir ou a API está indisponível."); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [id]);

  if (loading) return <p className="text-slate-400">Carregando…</p>;
  if (error || !detail) return <ErrorState message={error || "Anúncio não encontrado."} />;

  const creative = safeUrl(detail.creative_image_url);
  return (
    <div className="space-y-8">
      <Link href="/" className="text-sm text-emerald-300 underline">← Voltar à biblioteca</Link>
      <section className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <div className="overflow-hidden rounded-xl border border-white/10 bg-[#121a2d]">
          {creative ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={creative} alt="Criativo do anúncio" className="w-full object-cover" />
          ) : (
            <div className="flex aspect-video items-center justify-center text-sm text-slate-400">Sem imagem do criativo armazenada</div>
          )}
        </div>
        <div className="space-y-3">
          <p className="text-xs font-medium uppercase tracking-widest text-emerald-300">
            {detail.network_name ?? "Rede não identificada"} · {detail.status}
          </p>
          <h1 className="text-2xl font-semibold leading-snug">{detail.title ?? "Sem título"}</h1>
          {detail.description && <p className="text-slate-300">{detail.description}</p>}
          {detail.call_to_action && <p className="text-sm text-slate-400">CTA: {detail.call_to_action}</p>}
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div><dt className="text-slate-500">Anunciante</dt><dd>{detail.advertiser_name ?? "Não identificado"}</dd></div>
            <div><dt className="text-slate-500">Oferta</dt><dd>{detail.offer_name ?? "Não identificada"}</dd></div>
            <div><dt className="text-slate-500">Primeira observação</dt><dd>{fmtDate(detail.first_seen_at)}</dd></div>
            <div><dt className="text-slate-500">Última observação</dt><dd>{fmtDate(detail.last_seen_at)}</dd></div>
            <div><dt className="text-slate-500">Observações</dt><dd>{detail.observation_count}</dd></div>
            <div><dt className="text-slate-500">Dispositivos</dt><dd>{detail.devices.join(", ") || "—"}</dd></div>
          </dl>
          <p className="text-sm text-slate-400">Publishers: {detail.publishers.join(", ") || "—"}</p>
          {safeUrl(detail.landing_page_url) && (
            <a href={safeUrl(detail.landing_page_url)} target="_blank" rel="noopener noreferrer"
              className="inline-block rounded-lg bg-emerald-400 px-4 py-2 font-semibold text-slate-950">
              Abrir oferta / landing page
            </a>
          )}
        </div>
      </section>

      <section>
        <h2 className="mb-4 text-xl font-semibold">Histórico de observações e evidências</h2>
        {detail.observations.length === 0 ? (
          <EmptyState title="Sem observações registradas" hint="Este anúncio existe sem observações vinculadas." />
        ) : (
          <div className="space-y-5">
            {detail.observations.map((o) => {
              const shot = safeUrl(o.evidence_screenshot_url);
              return (
                <article key={o.observation_id} className="rounded-xl border border-white/10 bg-[#121a2d] p-4">
                  <div className="flex flex-wrap justify-between gap-2 text-sm">
                    <p className="font-medium">
                      {o.publisher_name ?? o.publisher_domain} · {o.device_type ?? "dispositivo n/d"}
                      {o.viewport_width ? ` · ${o.viewport_width}×${o.viewport_height}` : ""}
                    </p>
                    <p className="text-slate-400">{fmtDate(o.observed_at)}</p>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-4 text-sm">
                    {safeUrl(o.source_url) && (
                      <a href={safeUrl(o.source_url)} target="_blank" rel="noopener noreferrer" className="text-emerald-300 underline">Abrir página de origem</a>
                    )}
                    {safeUrl(o.landing_page_url) && (
                      <a href={safeUrl(o.landing_page_url)} target="_blank" rel="noopener noreferrer" className="text-slate-300 underline">Abrir landing page</a>
                    )}
                    {shot && (
                      <a href={shot} target="_blank" rel="noopener noreferrer" className="text-slate-300 underline">Screenshot em tamanho completo</a>
                    )}
                  </div>
                  {shot ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={shot} alt="Captura de tela completa da página de origem"
                      className="mt-4 max-h-[720px] w-full rounded-lg border border-white/10 object-contain object-top bg-slate-900" loading="lazy" />
                  ) : (
                    <p className="mt-3 text-sm text-slate-400">Screenshot de evidência não armazenado para esta observação.</p>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
