"""Limite de tentativas de login (LST-76, SEG-03 do LST-73).

Em memória, no processo da API (o Render roda uma instância). Por e-mail: a partir de 5 senhas erradas em 15 min,
o login fica barrado, mesmo com a senha certa, por 60 s, dobrando a cada erro novo até 15 min. Por IP: 20 erros em
15 min, para quem tenta muitos e-mails. Acertar a senha zera a conta do e-mail; a do IP só esvazia com o tempo.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

JANELA = 15 * 60
POR_EMAIL = 5
POR_IP = 20
ESPERA_BASE = 60
ESPERA_TETO = 15 * 60


class LimiteLogin:
    def __init__(self, relogio: Callable[[], float] = time.monotonic) -> None:
        self.relogio = relogio
        self._erros: dict[str, deque[float]] = defaultdict(deque)
        self._trava = threading.Lock()

    def _recentes(self, chave: str) -> deque[float]:
        fila, limite = self._erros[chave], self.relogio() - JANELA
        while fila and fila[0] < limite:
            fila.popleft()
        return fila

    def _espera(self, chave: str, maximo: int) -> int:
        fila = self._recentes(chave)
        if len(fila) < maximo:
            return 0
        espera = min(ESPERA_BASE * 2 ** (len(fila) - maximo), ESPERA_TETO)
        return max(0, int(fila[-1] + espera - self.relogio() + 0.999))

    def espera(self, email: str, ip: str) -> int:
        """Segundos até poder tentar de novo (0 = pode)."""
        with self._trava:
            return max(self._espera("e:" + email.lower(), POR_EMAIL), self._espera("i:" + ip, POR_IP))

    def falhou(self, email: str, ip: str) -> None:
        with self._trava:
            agora = self.relogio()
            self._recentes("e:" + email.lower()).append(agora)
            self._recentes("i:" + ip).append(agora)

    def acertou(self, email: str) -> None:
        with self._trava:
            self._erros.pop("e:" + email.lower(), None)
