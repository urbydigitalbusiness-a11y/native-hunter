"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

const NAV = [
  { href: "/", label: "Visão geral", hint: "Indicadores e atividade" },
  { href: "/#biblioteca", label: "Biblioteca", hint: "Anúncios e evidências" },
  { href: "/agentes", label: "Agentes", hint: "Status dos sete agentes" },
  { href: "/operacoes", label: "Operações", hint: "Fila, execuções e falhas" },
  { href: "/configuracoes", label: "Configurações", hint: "Redes e publishers" },
];

export default function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [hash, setHash] = useState("");
  useEffect(() => {
    const update = () => setHash(window.location.hash);
    update();
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const nav = (
    <nav className="space-y-1" aria-label="Principal">
      {NAV.map((item) => {
        const [base, anchor] = item.href.split("#");
        const active = anchor
          ? pathname === "/" && hash === `#${anchor}`
          : base === "/"
            ? (pathname === "/" && !hash) || pathname.startsWith("/ads")
            : pathname.startsWith(base);
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={() => setOpen(false)}
            className={`block rounded-lg px-3 py-2.5 ${active ? "bg-emerald-400 text-slate-950" : "text-slate-200 hover:bg-white/10"}`}
          >
            <span className="block text-sm font-semibold">{item.label}</span>
            <span className={`block text-xs ${active ? "text-slate-700" : "text-slate-500"}`}>{item.hint}</span>
          </Link>
        );
      })}
    </nav>
  );
  return (
    <div className="min-h-screen bg-[#0b1020] text-slate-100 lg:flex">
      <aside className="hidden w-72 shrink-0 border-r border-white/10 bg-[#0d1428] lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col">
        <div className="border-b border-white/10 px-5 py-5">
          <p className="text-[11px] font-semibold uppercase tracking-widest text-emerald-300">Native Hunter · Argentina</p>
          <p className="mt-1 text-xl font-semibold">Native Intelligence</p>
          <p className="mt-1 text-xs text-slate-500">Inteligência de anúncios nativos</p>
        </div>
        <div className="flex-1 overflow-y-auto px-3 py-4">{nav}</div>
        <p className="border-t border-white/10 px-5 py-4 text-xs leading-relaxed text-slate-500">
          Dados reais da API e do banco. Sem coleta ativa, indicadores ficam zerados. Fixtures só identificadas como fixtures.
        </p>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-white/10 bg-[#0d1428]/95 px-5 py-3 backdrop-blur lg:hidden">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-widest text-emerald-300">Native Hunter · Argentina</p>
            <p className="font-semibold leading-tight">Native Intelligence</p>
          </div>
          <button
            type="button"
            aria-expanded={open}
            aria-label="Abrir navegação"
            onClick={() => setOpen(!open)}
            className="rounded-lg border border-white/20 px-3 py-2 text-sm"
          >
            Menu
          </button>
        </header>
        {open && <div className="border-b border-white/10 bg-[#0d1428] px-3 py-3 lg:hidden">{nav}</div>}
        <main className="mx-auto w-full max-w-7xl px-5 py-8">{children}</main>
      </div>
    </div>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="rounded-xl border border-dashed border-white/15 bg-[#121a2d] p-6 text-center">
      <p className="font-medium text-slate-200">{title}</p>
      {hint && <p className="mt-1 text-sm text-slate-400">{hint}</p>}
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <p role="alert" className="rounded-xl border border-amber-400/30 bg-amber-400/10 p-4 text-sm text-amber-200">
      {message}
    </p>
  );
}

export function BarChart({ title, rows }: { title: string; rows: { label: string | null; observations: number }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.observations));
  return (
    <div className="rounded-xl border border-white/10 bg-[#121a2d] p-4">
      <h2 className="mb-3 font-semibold">{title}</h2>
      {rows.length === 0 ? <p className="text-sm text-slate-400">Sem dados ainda.</p> : (
        <ul className="space-y-2.5 text-sm">
          {rows.map((row, i) => (
            <li key={i}>
              <div className="mb-1 flex justify-between gap-3">
                <span className="truncate text-slate-300">{row.label ?? "Não identificado"}</span>
                <span className="font-medium">{row.observations}</span>
              </div>
              <div className="h-2 overflow-hidden rounded bg-white/10" role="img" aria-label={`${row.label ?? "Não identificado"}: ${row.observations} observações`}>
                <div className="h-full rounded bg-emerald-400" style={{ width: `${Math.round((row.observations / max) * 100)}%` }} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
