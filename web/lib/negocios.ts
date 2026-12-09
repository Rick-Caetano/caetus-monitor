export type TipoCard = "negocio" | "investimento" | "interesse";
export type Mercado = "BR" | "US" | "global";

export const TIPOS: { valor: TipoCard; rotulo: string; exemplo: string }[] = [
  { valor: "negocio", rotulo: "Meu negócio",
    exemplo: "Ex.: vendo sistema e bot de WhatsApp para escolas pequenas; uso IA e nuvem cobrada em dólar." },
  { valor: "investimento", rotulo: "Investimento",
    exemplo: "Ex.: tenho ações da Vale (VALE3), comprei pensando em minério e China." },
  { valor: "interesse", rotulo: "De interesse",
    exemplo: "Ex.: petróleo; quero entender combustível, inflação e Petrobras." },
];

export const MERCADOS: { valor: Mercado; rotulo: string }[] = [
  { valor: "BR", rotulo: "Brasil" },
  { valor: "US", rotulo: "EUA" },
  { valor: "global", rotulo: "Mundo" },
];
