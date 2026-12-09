"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Archive, BriefcaseBusiness, Radar, Settings2, Sunrise } from "lucide-react";

const DESTINOS = [
  { href: "/", rotulo: "Hoje", Icone: Sunrise },
  { href: "/negocios", rotulo: "Negócios", Icone: BriefcaseBusiness },
  { href: "/radar", rotulo: "Radar", Icone: Radar },
  { href: "/arquivo", rotulo: "Arquivo", Icone: Archive },
  { href: "/ajustes", rotulo: "Ajustes", Icone: Settings2 },
];

export default function Nav() {
  const atual = usePathname();
  return (
    <nav className="nav" aria-label="Principal">
      {DESTINOS.map(({ href, rotulo, Icone }) => {
        const ativo = href === "/" ? atual === "/" : atual.startsWith(href);
        return (
          <Link key={href} href={href} aria-current={ativo ? "page" : undefined}>
            <Icone size={24} aria-hidden />
            {rotulo}
          </Link>
        );
      })}
    </nav>
  );
}
