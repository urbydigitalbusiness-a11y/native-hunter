"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV = [
  { href: "/", label: "Visão geral e biblioteca" },
  { href: "/agentes", label: "Agentes" },
  { href: "/operacoes", label: "Operações" },
  { href: "/configuracoes", label: "Configurações" },
];

export default function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  return (
    <div className="min-h-screen bg-[#0b1020] text-slate-100">
      <header className="border-b border-white/10 bg-[#0d1428]">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-8 gap-y-3 px-5 py-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-widest text-emerald-300">
              Native Hunter · Argentina
            </p>
            <p className="text-lg font-semibold leading-tight">Native Intelligence</p>
          </div>
          <nav className="flex flex-wrap gap-2" aria-label="Principal">
            {NAV.map((item) => {
              const active = item.href === "/" ? pathname === "/" || pathname.startsWith("/ads") : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`rounded-lg px-3 py-2 text-sm ${active ? "bg-emerald-400 font-semibold text-slate-950" : "text-slate-300 hover:bg-white/10"}`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-5 py-8">{children}</main>
      <footer className="border-t border-white/10 py-5">
        <p className="mx-auto max-w-7xl px-5 text-xs text-slate-500">
          Dados exibidos vêm da API e do banco configurados. Sem coleta real, os indicadores ficam zerados e as listas vazias. Fixtures só aparecem identificadas como fixtures.
        </p>
      </footer>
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
