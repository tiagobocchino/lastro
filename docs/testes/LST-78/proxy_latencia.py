"""LST-78 · Proxy TCP que atrasa cada pacote em ATRASO_MS por sentido: simula o Render (Virgínia) falando com o
Supabase (São Paulo), ~120 ms de ida e volta. Pacotes enviados juntos chegam juntos (o atraso não serializa nada).

Uso: python docs/testes/LST-78/proxy_latencia.py 6433 127.0.0.1:5433 60
"""

from __future__ import annotations

import asyncio
import sys
import time


async def encaminhar(leitor: asyncio.StreamReader, escritor: asyncio.StreamWriter, atraso: float) -> None:
    fila: asyncio.Queue = asyncio.Queue()

    async def entregar() -> None:
        while True:
            quando, dados = await fila.get()
            if dados is None:
                break
            espera = quando - time.monotonic()
            if espera > 0:
                await asyncio.sleep(espera)
            escritor.write(dados)
            await escritor.drain()
        escritor.close()

    tarefa = asyncio.create_task(entregar())
    try:
        while dados := await leitor.read(65536):
            fila.put_nowait((time.monotonic() + atraso, dados))
    finally:
        fila.put_nowait((0, None))
        await tarefa


async def main() -> None:
    porta, destino, atraso_ms = int(sys.argv[1]), sys.argv[2], float(sys.argv[3])
    host, porta_destino = destino.split(":")
    atraso = atraso_ms / 1000

    async def atender(cl_r: asyncio.StreamReader, cl_w: asyncio.StreamWriter) -> None:
        sv_r, sv_w = await asyncio.open_connection(host, int(porta_destino))
        await asyncio.gather(encaminhar(cl_r, sv_w, atraso), encaminhar(sv_r, cl_w, atraso), return_exceptions=True)

    servidor = await asyncio.start_server(atender, "127.0.0.1", porta)
    async with servidor:
        await servidor.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
