"""
==========================================================================
 SIMULADOR DE MEMÓRIA VIRTUAL COM PAGINAÇÃO
 Trabalho de Sistemas Operacionais
==========================================================================

 Modelo de hardware/software fictício (conforme enunciado):
   - Memória virtual : 1 MB   -> 128 páginas de 8 KB
   - Memória física  : 64 KB  ->   8 frames  de 8 KB
   - Página = Frame  : 8 KB   (offset de 13 bits)
   - Endereço virtual: 20 bits  [ pagina(7) | offset(13) ]
   - Endereço físico : 16 bits  [ frame(3)  | offset(13) ]

 Técnicas escolhidas:
   - MULTITHREADING: cada "processo leve" é uma thread.
   - PRODUTOR/CONSUMIDOR: os processos (produtores) geram requisições de
     acesso e as colocam numa fila compartilhada; a MMU (consumidor) retira
     as requisições, traduz os endereços e trata as faltas de página.
   - LOCK: protege as estruturas compartilhadas (tabela de páginas e frames).
   - SUBSTITUIÇÃO DE PÁGINAS: algoritmo LRU (Least Recently Used).
     A vítima escolhida é sempre a página USADA HÁ MAIS TEMPO. A ideia se
     baseia no princípio da localidade temporal: uma página acessada
     recentemente tende a ser acessada de novo em breve, então é melhor
     manter as recentes e descartar as "esquecidas".
==========================================================================
"""

import threading
import queue
import collections
import time

KB = 1024
MB = 1024 * KB

TAMANHO_PAGINA = 8 * KB
TAMANHO_MEMORIA_VIRTUAL = 1 * MB
TAMANHO_MEMORIA_FISICA = 64 * KB

NUM_PAGINAS = TAMANHO_MEMORIA_VIRTUAL // TAMANHO_PAGINA
NUM_FRAMES = TAMANHO_MEMORIA_FISICA // TAMANHO_PAGINA


BITS_OFFSET = TAMANHO_PAGINA.bit_length() - 1
MASCARA_OFFSET = TAMANHO_PAGINA - 1
BITS_VIRTUAL = TAMANHO_MEMORIA_VIRTUAL.bit_length() - 1
BITS_FISICO = TAMANHO_MEMORIA_FISICA.bit_length() - 1
BITS_PAGINA = BITS_VIRTUAL - BITS_OFFSET
BITS_FRAME = BITS_FISICO - BITS_OFFSET


class BackingStore:
    def __init__(self):
        self._paginas = [f"DADOS<<pagina {p:03d}>>" for p in range(NUM_PAGINAS)]

    def ler_pagina(self, num_pagina):
        return self._paginas[num_pagina]


class EntradaTabelaPaginas:
    def __init__(self):
        self.presente = False
        self.frame = None


class MemoriaPrincipal:
    def __init__(self):
        self.pagina_no_frame = [None] * NUM_FRAMES
        self.conteudo = [None] * NUM_FRAMES

    def primeiro_frame_livre(self):
        for i, ocupante in enumerate(self.pagina_no_frame):
            if ocupante is None:
                return i
        return None


class MMU:
    def __init__(self, memoria, tabela, backing):
        self.memoria = memoria
        self.tabela = tabela
        self.backing = backing

        self.ordem_uso = collections.deque()
        self.lock = threading.Lock()

        self.acessos = 0
        self.faltas = 0
        self.acertos = 0
        self.substituicoes = 0

    def _marcar_uso(self, pagina):
        if pagina in self.ordem_uso:
            self.ordem_uso.remove(pagina)
        self.ordem_uso.append(pagina)

    def traduzir(self, proc_id, contador, endereco_virtual):
        with self.lock:
            self.acessos += 1

            pagina = endereco_virtual >> BITS_OFFSET
            offset = endereco_virtual & MASCARA_OFFSET

            if endereco_virtual >= TAMANHO_MEMORIA_VIRTUAL:
                print(
                    f"[P{proc_id}] EV={endereco_virtual:#07x} INVÁLIDO "
                    f"(fora do espaço virtual de 1 MB)\n"
                )
                return

            print(
                f"[P{proc_id}] Acesso #{contador}  "
                f"EV={endereco_virtual:#07x} ({endereco_virtual})  ->  "
                f"página={pagina}  offset={offset}"
            )

            entrada = self.tabela[pagina]

            if entrada.presente:
                self.acertos += 1
                self._marcar_uso(pagina)
                print(
                    f"        ACERTO  -> página {pagina} já está no "
                    f"frame {entrada.frame} (recência atualizada)"
                )
            else:
                self.faltas += 1
                print(f"        *** FALTA DE PÁGINA na página {pagina} ***")
                self._tratar_falta(pagina)

            frame = entrada.frame
            endereco_fisico = (frame << BITS_OFFSET) | offset
            conteudo = self.memoria.conteudo[frame]

            print(
                f"        EF={endereco_fisico:#06x} ({endereco_fisico})  ->  "
                f"frame={frame}  offset={offset}"
            )
            print(f"        CONTEÚDO: {conteudo}\n")

    def _tratar_falta(self, pagina):
        frame = self.memoria.primeiro_frame_livre()

        if frame is None:
            vitima = self.ordem_uso.popleft()
            frame = self.tabela[vitima].frame
            self.tabela[vitima].presente = False
            self.tabela[vitima].frame = None
            self.substituicoes += 1
            print(f"        sem frames livres -> SUBSTITUIÇÃO (LRU)")
            print(
                f"        vítima: página {vitima} "
                f"(menos recentemente usada; liberou o frame {frame})"
            )
        else:
            print(f"        frame livre encontrado: frame {frame}")

        self.memoria.pagina_no_frame[frame] = pagina
        self.memoria.conteudo[frame] = self.backing.ler_pagina(pagina)
        self.tabela[pagina].presente = True
        self.tabela[pagina].frame = frame
        self._marcar_uso(pagina)
        print(
            f"        página {pagina} carregada no frame {frame} "
            f"(tabela de páginas atualizada)"
        )


class Processo(threading.Thread):
    def __init__(self, proc_id, enderecos, fila):
        super().__init__()
        self.proc_id = proc_id
        self.enderecos = enderecos
        self.fila = fila

    def run(self):
        for i, ev in enumerate(self.enderecos, start=1):
            self.fila.put((self.proc_id, i, ev))
            time.sleep(0.02)


def montar_endereco(pagina, offset=0):
    """Monta um endereço virtual a partir de página + offset."""
    return (pagina << BITS_OFFSET) | offset


def imprimir_cabecalho():
    print("=" * 70)
    print(" SIMULADOR DE MEMÓRIA VIRTUAL COM PAGINAÇÃO ".center(70, "="))
    print("=" * 70)
    print(
        f" Memória virtual : {TAMANHO_MEMORIA_VIRTUAL:>8} bytes "
        f"(1 MB)  -> {NUM_PAGINAS} páginas de {TAMANHO_PAGINA} bytes (8 KB)"
    )
    print(
        f" Memória física  : {TAMANHO_MEMORIA_FISICA:>8} bytes "
        f"(64 KB) -> {NUM_FRAMES} frames  de {TAMANHO_PAGINA} bytes (8 KB)"
    )
    print(
        f" Endereço virtual: {BITS_VIRTUAL} bits "
        f"[ página: {BITS_PAGINA} bits | offset: {BITS_OFFSET} bits ]"
    )
    print(
        f" Endereço físico : {BITS_FISICO} bits "
        f"[ frame: {BITS_FRAME} bits | offset: {BITS_OFFSET} bits ]"
    )
    print(f" Substituição    : LRU (Least Recently Used)")
    print("=" * 70 + "\n")


def imprimir_relatorio(mmu, memoria, tabela):
    print("=" * 70)
    print(" RELATÓRIO FINAL ".center(70, "="))
    print("=" * 70)
    print("\n Ocupação da memória principal (8 frames):")
    for f in range(NUM_FRAMES):
        ocupante = memoria.pagina_no_frame[f]
        if ocupante is None:
            print(f"   frame {f}: <livre>")
        else:
            print(f"   frame {f}: página {ocupante:<3} | {memoria.conteudo[f]}")

    print("\n Tabela de páginas (apenas páginas presentes):")
    presentes = [(p, e.frame) for p, e in enumerate(tabela) if e.presente]
    for p, fr in presentes:
        print(f"   página {p:<3} -> frame {fr}  (presente)")

    print("\n Ordem de uso atual (LRU -> MRU):")
    print("   " + "  ->  ".join(f"pág {p}" for p in mmu.ordem_uso))

    print("\n Estatísticas:")
    print(f"   Total de acessos          : {mmu.acessos}")
    print(f"   Acertos (página presente) : {mmu.acertos}")
    print(f"   Faltas de página          : {mmu.faltas}")
    print(f"   Substituições (LRU)       : {mmu.substituicoes}")
    if mmu.acessos:
        taxa = 100 * mmu.faltas / mmu.acessos
        print(f"   Taxa de faltas            : {taxa:.1f}%")
    print("=" * 70)


def main():
    imprimir_cabecalho()

    # --- Estruturas compartilhadas ---
    backing = BackingStore()
    tabela = [EntradaTabelaPaginas() for _ in range(NUM_PAGINAS)]
    memoria = MemoriaPrincipal()
    mmu = MMU(memoria, tabela, backing)
    fila = queue.Queue()

    plano_p1 = [
        montar_endereco(0, 10),
        montar_endereco(0, 200),
        montar_endereco(1, 0),
        montar_endereco(3, 1),
    ]
    plano_p2 = [
        montar_endereco(4, 0),
        montar_endereco(5, 8),
        montar_endereco(6, 0),
        montar_endereco(7, 64),
        montar_endereco(8, 0),
        montar_endereco(9, 0),
    ]

    p1 = Processo(1, plano_p1, fila)
    p2 = Processo(2, plano_p2, fila)
    total_acessos = len(plano_p1) + len(plano_p2)

    print(">> Iniciando 2 processos leves (threads) que vão acessar a " "memória...\n")
    p1.start()
    p2.start()

    for _ in range(total_acessos):
        proc_id, contador, ev = fila.get()
        mmu.traduzir(proc_id, contador, ev)
        fila.task_done()

    p1.join()
    p2.join()

    imprimir_relatorio(mmu, memoria, tabela)


if __name__ == "__main__":
    main()
