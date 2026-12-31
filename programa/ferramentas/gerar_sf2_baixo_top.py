"""Gera "BAIXO TOP.sf2" com os mesmos parâmetros de nucleo/baixo_top.py.

É o arquivo usado pelo Huntter Keyboards e pelo Huntter Programador (motor MeltySynth), e abre em
qualquer tocador de SF2. Uso:  python ferramentas/gerar_sf2_baixo_top.py "BAIXO TOP.sf2"
"""
import math
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nucleo import baixo_top as BT  # noqa: E402

CICLO, TAXA, NOTA = 1000, 55000, 33          # 1000 amostras por ciclo a 55 kHz = Lá de 55 Hz exato
PICO = 0.5                                   # nível próximo do baixo do banco GM dos programas
QUEDA_MELTY = 9.226                          # MeltySynth: ganho = exp(-9.226 * t / tempo)


def timecents(s):
    return max(-12000, min(8000, round(1200 * math.log2(s))))


def geradores(aj=BT.PADRAO):
    sus = max(aj.sustentacao, 1e-5)
    dec, rel = aj.decaimento_ms / 1000, aj.release_ms / 1000
    g = [(34, timecents(aj.ataque_ms / 1000)), (35, timecents(BT.ESPERA))]
    if sus < 1:                              # chega na sustentação no mesmo tempo do preset
        g.append((36, timecents(QUEDA_MELTY * dec / -math.log(sus))))
    g += [(37, min(1440, round(-200 * math.log10(sus)))),
          (38, timecents(QUEDA_MELTY * rel / BT.CURVA_RELEASE)),
          (51, 12 * aj.oitava), (54, 1)]
    return g


def gerar(caminho, aj=BT.PADRAO):
    onda = np.round(np.sin(2 * np.pi * np.arange(4 * CICLO) / CICLO) * PICO * 32767).astype("<i2")
    pcm = onda.tobytes() + bytes(46 * 2)

    def ck(nome, d):
        return nome + struct.pack("<I", len(d)) + d + bytes(len(d) & 1)

    def lista(tipo, *cks):
        return ck(b"LIST", tipo + b"".join(cks))

    def txt(s, n=20):
        return s.encode("ascii")[:n - 1].ljust(n, b"\0")

    def zstr(s):
        b = s.encode("ascii") + b"\0"
        return b + bytes(len(b) & 1)

    g = geradores(aj) + [(53, 0)]            # sampleID é sempre o último
    gen = b"".join(struct.pack("<Hh", *x) for x in g)
    mod0 = bytes(10)
    pdta = lista(
        b"pdta",
        ck(b"phdr", txt(BT.NOME) + struct.pack("<HHHIII", 33, 0, 0, 0, 0, 0)
           + txt("EOP") + struct.pack("<HHHIII", 0, 0, 1, 0, 0, 0)),
        ck(b"pbag", struct.pack("<HHHH", 0, 0, 1, 0)), ck(b"pmod", mod0),
        ck(b"pgen", struct.pack("<HhHh", 41, 0, 0, 0)),
        ck(b"inst", txt(BT.NOME) + struct.pack("<H", 0) + txt("EOI") + struct.pack("<H", 1)),
        ck(b"ibag", struct.pack("<HHHH", 0, 0, len(g), 0)), ck(b"imod", mod0),
        ck(b"igen", gen + bytes(4)),
        ck(b"shdr", txt("Senoide") + struct.pack("<IIIIIBbHH", 0, len(onda), CICLO, 3 * CICLO, TAXA, NOTA, 0, 0, 1)
           + txt("EOS") + struct.pack("<IIIIIBbHH", 0, 0, 0, 0, 0, 0, 0, 0, 0)))
    corpo = b"sfbk" + lista(b"INFO", ck(b"ifil", struct.pack("<HH", 2, 1)), ck(b"isng", zstr("EMU8000")),
                            ck(b"INAM", zstr("BAIXO TOP")), ck(b"IENG", zstr("Fabio Huntter"))) \
        + lista(b"sdta", ck(b"smpl", pcm)) + pdta
    with open(caminho, "wb") as f:
        f.write(ck(b"RIFF", corpo))


if __name__ == "__main__":
    destino = sys.argv[1] if len(sys.argv) > 1 else "BAIXO TOP.sf2"
    gerar(destino)
    print(destino, os.path.getsize(destino), "bytes")
