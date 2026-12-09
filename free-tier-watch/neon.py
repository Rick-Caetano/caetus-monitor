"""Cliente mínimo do Neon pela API SQL por HTTP, só com biblioteca padrão.

O runner do GitHub não faz `pip install`, então nada de psycopg: o Neon aceita
`POST https://<host>/sql` com a string de conexão no cabeçalho `Neon-Connection-String`.
Uma consulta com parâmetros (`$1`, `$2`...) ou um lote delas numa transação.
Uma instrução por consulta.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterable


class ErroNeon(RuntimeError):
    """Erro devolvido pelo Neon. A mensagem nunca leva a string de conexão."""


class Neon:
    def __init__(self, url: str, timeout: int = 30) -> None:
        self._url = url
        self._endpoint = f"https://{urllib.parse.urlparse(url).hostname}/sql"
        self._timeout = timeout

    def _post(self, corpo: dict[str, Any]) -> dict[str, Any]:
        req = urllib.request.Request(
            self._endpoint, data=json.dumps(corpo).encode("utf-8"), method="POST",
            headers={"Neon-Connection-String": self._url, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            bruto = exc.read().decode("utf-8", "replace")
            try:
                msg = json.loads(bruto).get("message") or bruto
            except json.JSONDecodeError:
                msg = bruto
            raise ErroNeon(f"Neon respondeu HTTP {exc.code}: {msg[:500]}") from None
        except urllib.error.URLError as exc:
            raise ErroNeon(f"Neon inacessível: {exc.reason}") from None

    def consultar(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        return self._post({"query": sql, "params": list(params)}).get("rows") or []

    def lote(self, consultas: Iterable[tuple[str, Iterable[Any]]]) -> list[list[dict[str, Any]]]:
        """Executa tudo numa transação: ou vai tudo, ou nada."""
        corpo = {"queries": [{"query": sql, "params": list(p)} for sql, p in consultas]}
        return [r.get("rows") or [] for r in self._post(corpo).get("results", [])]
