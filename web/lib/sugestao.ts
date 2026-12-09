import { enderecoPublico } from "./rede.ts";

export type TipoFonteSugerida = "pagina" | "rss" | "api";

export type FonteSugerida = {
  tipo: TipoFonteSugerida;
  endereco: string;
  motivo: string;
};

export type SugestaoRadar = {
  nome?: string;
  url?: string;
  o_que_me_afeta?: string;
  fontes_extra?: FonteSugerida[];
  palavras_chave?: string[];
  ativos?: string[];
};

export type TipoRadarPrompt = "servico" | "interesse" | "evento";

export function montarPrompt(tipo: TipoRadarPrompt, nome: string, descricao: string): string {
  const contexto = `Nome: ${nome.trim()}\nDescrição: ${descricao.trim() || "não informada"}`;
  const formato = tipo === "servico"
    ? `Pesquise o serviço e devolva um objeto JSON com estas propriedades:
{"nome":"nome curto do serviço","url":"URL oficial HTTPS da página de preços ou limites","o_que_me_afeta":"em português do Brasil, até 2 frases curtas: o que muda para o uso descrito","fontes_extra":[{"tipo":"pagina|rss|api","endereco":"URL HTTPS pública","motivo":"o que esta fonte acompanha"}]}
Em fontes_extra, inclua no máximo quatro fontes oficiais e úteis: lista de modelos, changelog, novidades, feed ou status. Se não encontrar uma fonte confiável, deixe fontes_extra vazio. Não invente URLs.`
    : `Pesquise o tema ou evento e devolva um objeto JSON com estas propriedades:
{"palavras_chave":["termos relevantes em português e inglês"],"ativos":["ativos de mercado diretamente ligados, como tickers ou commodities"]}
Use ativos vazio quando não houver ligação direta e clara. Não dê recomendações de compra ou venda.`;

  return [
    "Pesquise na web usando fontes atuais e confiáveis. Responda somente com JSON válido, sem cercas markdown nem texto antes ou depois.",
    contexto,
    formato,
  ].join("\n\n");
}

function objetoJson(texto: string): Record<string, unknown> | null {
  const tentativas = [...texto.matchAll(/```(?:json)?\s*([\s\S]*?)```/gi)].map((m) => m[1].trim());
  tentativas.push(texto.trim());

  for (const tentativa of tentativas) {
    try {
      const dado: unknown = JSON.parse(tentativa);
      if (dado && typeof dado === "object" && !Array.isArray(dado)) return dado as Record<string, unknown>;
    } catch {
      // Algumas respostas incluem uma frase junto do JSON; abaixo extraímos o objeto balanceado.
    }

    for (let inicio = tentativa.indexOf("{"); inicio >= 0; inicio = tentativa.indexOf("{", inicio + 1)) {
      let profundidade = 0;
      let emString = false;
      let escape = false;
      for (let fim = inicio; fim < tentativa.length; fim += 1) {
        const caractere = tentativa[fim];
        if (emString) {
          if (escape) escape = false;
          else if (caractere === "\\") escape = true;
          else if (caractere === '"') emString = false;
          continue;
        }
        if (caractere === '"') emString = true;
        else if (caractere === "{") profundidade += 1;
        else if (caractere === "}") {
          profundidade -= 1;
          if (profundidade === 0) {
            try {
              const dado: unknown = JSON.parse(tentativa.slice(inicio, fim + 1));
              if (dado && typeof dado === "object" && !Array.isArray(dado)) return dado as Record<string, unknown>;
            } catch {
              break;
            }
          }
        }
      }
    }
  }
  return null;
}

function textoValido(valor: unknown): string | undefined {
  return typeof valor === "string" && valor.trim() ? valor.trim() : undefined;
}

function listaValida(valor: unknown): string[] | undefined {
  if (!Array.isArray(valor)) return undefined;
  const itens = [...new Set(valor.map(textoValido).filter((item): item is string => !!item))];
  return itens.length ? itens : undefined;
}

function urlSegura(valor: unknown): string | undefined {
  const url = textoValido(valor);
  return url?.startsWith("https://") && enderecoPublico(url) ? url : undefined;
}

function fontesValidas(valor: unknown): FonteSugerida[] | undefined {
  if (!Array.isArray(valor)) return undefined;
  const fontes = valor.flatMap((item): FonteSugerida[] => {
    if (!item || typeof item !== "object" || Array.isArray(item)) return [];
    const fonte = item as Record<string, unknown>;
    const tipo = fonte.tipo;
    const endereco = urlSegura(fonte.endereco);
    const motivo = textoValido(fonte.motivo);
    if ((tipo !== "pagina" && tipo !== "rss" && tipo !== "api") || !endereco || !motivo) return [];
    return [{ tipo, endereco, motivo }];
  });
  return fontes.length ? fontes : undefined;
}

export function lerSugestao(texto: string): SugestaoRadar | null {
  const dado = objetoJson(texto);
  if (!dado) return null;

  const sugestao: SugestaoRadar = {};
  const nome = textoValido(dado.nome);
  const url = urlSegura(dado.url);
  const oQueMeAfeta = textoValido(dado.o_que_me_afeta);
  const fontesExtra = fontesValidas(dado.fontes_extra);
  const palavrasChave = listaValida(dado.palavras_chave);
  const ativos = listaValida(dado.ativos);

  if (nome) sugestao.nome = nome;
  if (url) sugestao.url = url;
  if (oQueMeAfeta) sugestao.o_que_me_afeta = oQueMeAfeta;
  if (fontesExtra) sugestao.fontes_extra = fontesExtra;
  if (palavrasChave) sugestao.palavras_chave = palavrasChave;
  if (ativos) sugestao.ativos = ativos;
  return Object.keys(sugestao).length ? sugestao : null;
}
