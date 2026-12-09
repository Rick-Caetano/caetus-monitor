import type { NextConfig } from "next";

// Painel pessoal atrás de senha: toda página lê o cookie e o banco na hora.
// Modelo dinâmico clássico, sem cacheComponents.
const nextConfig: NextConfig = {
  // O repo do caetus-monitor fica dentro de outra pasta com package-lock.json.
  turbopack: { root: __dirname },
};

export default nextConfig;
