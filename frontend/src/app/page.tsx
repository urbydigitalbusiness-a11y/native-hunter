const sections = [
  ["Ad Library", "Biblioteca visual de anúncios capturados"],
  ["Offers", "Ofertas e funis identificados"],
  ["Advertisers", "Marcas e anunciantes"],
  ["Publishers", "Portais e páginas monitoradas"],
  ["Networks", "Redes publicitárias identificadas"],
  ["Landing Pages", "Páginas de destino e evidências"],
  ["Trends", "Recorrência e evolução das aparições"],
  ["Agents", "Execução, filas e integridade dos workers"],
];

const metrics = [
  ["Anúncios capturados", "—"],
  ["Ofertas identificadas", "—"],
  ["Publishers cadastrados", "—"],
  ["Redes identificadas", "—"],
];

export default function DashboardPage() {
  return (
    <main className="min-h-screen bg-[#0b1020] text-slate-100">
      <div className="mx-auto max-w-7xl px-6 py-8">
        <header className="flex flex-col gap-5 border-b border-white/10 pb-7 md:flex-row md:items-center md:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.28em] text-emerald-300">Argentina · Finance Intelligence</p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight">Native Intelligence</h1>
            <p className="mt-2 text-sm text-slate-400">Central de inteligência competitiva para Native Ads.</p>
          </div>
          <div className="inline-flex w-fit items-center gap-2 rounded-full border border-emerald-400/20 bg-emerald-400/10 px-3 py-2 text-xs text-emerald-200">
            <span className="h-2 w-2 rounded-full bg-emerald-300" />
            Ambiente de desenvolvimento
          </div>
        </header>

        <section className="mt-8">
          <div className="mb-4 flex items-end justify-between">
            <div>
              <h2 className="text-lg font-semibold">Visão geral</h2>
              <p className="mt-1 text-sm text-slate-400">Os indicadores serão preenchidos após conectar os serviços.</p>
            </div>
            <span className="text-xs text-slate-500">Sem dados de produção</span>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {metrics.map(([label, value]) => (
              <div key={label} className="rounded-2xl border border-white/10 bg-[#121a2d] p-5">
                <p className="text-sm text-slate-400">{label}</p>
                <p className="mt-3 text-3xl font-semibold">{value}</p>
                <p className="mt-2 text-xs text-slate-500">Aguardando integração</p>
              </div>
            ))}
          </div>
        </section>

        <section className="mt-10">
          <h2 className="text-lg font-semibold">Módulos</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {sections.map(([name, description]) => (
              <div key={name} className="rounded-2xl border border-white/10 bg-[#121a2d] p-5 transition hover:border-emerald-300/40">
                <h3 className="font-medium">{name}</h3>
                <p className="mt-2 text-sm leading-6 text-slate-400">{description}</p>
                <p className="mt-5 text-xs font-medium text-emerald-300">Planejado para o MVP</p>
              </div>
            ))}
          </div>
        </section>

        <footer className="mt-12 border-t border-white/10 pt-5 text-xs text-slate-500">
          Native Ads Intelligence Miner · v0.1.0 · Interface inicial — nenhum anúncio foi coletado ainda.
        </footer>
      </div>
    </main>
  );
}
