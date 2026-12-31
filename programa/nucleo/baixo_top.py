"""BAIXO TOP: contrabaixo nativo, feito a partir do preset "BAIXO TOP.fst" do Fabio (3x Osc, FL Studio).

O que o arquivo do preset guarda (evento 213 = 3x Osc; evento de envelope de volume):
  - 3 osciladores em SENOIDE, todos em -24 semitons, afinação fina, fase e detune em zero;
    volume do osc 2 = 0, do osc 3 = 48/128; fase aleatória, AM e HQ desligados.
    Três senoides iguais e em fase somam uma senoide só: aqui ela é calculada direto, sem amostras.
  - envelope: ataque 100 (mínimo), espera 5298, decaimento 24952, sustentação 90/128,
    release 16928 com curva -101/128.
O preset guarda os tempos em unidades do FL (100 a 65536), não em milissegundos. A conversão usada é
5 s x (valor/65536)², uma ESTIMATIVA: para calibrar com uma gravação do FL, basta mudar `_segundos`.

O -24 não é somado aqui: no FL se toca duas oitavas acima; no programa a pista de baixo já é grave.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, fields

# numpy só é importado onde se gera som: o modelo do ritmo usa este módulo e precisa abrir sem ele
# (é assim que os testes do plugin rodam).

NOME = "BAIXO TOP"
NOME_ANTIGO_24 = "TOP -24"       # segundo timbre do pacote de testes: hoje é o BAIXO TOP com oitava -2


def _segundos(valor_fl: int) -> float:
    return 5.0 * (valor_fl / 65536) ** 2


ESPERA = _segundos(5298)         # ~33 ms no volume máximo antes de decair
CURVA_RELEASE = 4.0              # equivale à curva de -79% do preset: cai rápido e termina suave

# campo -> (mínimo, máximo)
LIMITES = {"ataque_ms": (1.0, 500.0), "decaimento_ms": (10.0, 3000.0), "sustentacao": (0.0, 1.0),
           "release_ms": (10.0, 3000.0), "oitava": (-3, 3)}


@dataclass(frozen=True)
class AjustesBaixoTop:
    ataque_ms: float = 1.0
    decaimento_ms: float = round(_segundos(24952) * 1000)
    sustentacao: float = round(90 / 128, 3)
    release_ms: float = round(_segundos(16928) * 1000)
    oitava: int = 0

    @staticmethod
    def de_dict(d) -> "AjustesBaixoTop":
        """Aceita arquivo incompleto ou editado à mão: valor ausente ou inválido volta ao padrão."""
        d = d if isinstance(d, dict) else {}
        v = {}
        for f in fields(AjustesBaixoTop):
            lo, hi = LIMITES[f.name]
            try:
                x = float(d[f.name])
                if not math.isfinite(x):
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                continue
            x = max(lo, min(hi, x))
            v[f.name] = int(round(x)) if f.name == "oitava" else x
        return AjustesBaixoTop(**v)


PADRAO = AjustesBaixoTop()


def frequencia(nota: int, oitava: int = 0) -> float:
    return 440.0 * 2.0 ** ((nota + 12 * oitava - 69) / 12)


def curva_release(resto):
    """resto: 1 (acabou de soltar) a 0 (fim). Devolve o ganho, de 1 a 0."""
    import numpy as np
    piso = math.exp(-CURVA_RELEASE)
    return (np.exp(-CURVA_RELEASE * (1.0 - resto)) - piso) / (1.0 - piso)


class OsciladorBaixoTop:
    """Gera a nota bloco a bloco: não há nada para preparar antes de tocar, nem limite de duração."""
    __slots__ = ("passo", "sr", "aj")

    def __init__(self, nota: int, aj: AjustesBaixoTop, sr: int):
        hz = frequencia(nota, aj.oitava)
        while hz > 0.45 * sr:                       # nota absurda de tão aguda: desce em vez de distorcer
            hz /= 2
        self.passo, self.sr, self.aj = 2.0 * math.pi * hz / sr, sr, aj

    def bloco(self, inicio: int, n: int):
        import numpy as np
        i = np.arange(inicio, inicio + n, dtype=np.float64)
        t = i / self.sr
        a = self.aj
        ataque = a.ataque_ms / 1000
        amp = np.minimum(1.0, t / ataque)
        amp -= (1.0 - a.sustentacao) * np.clip((t - ataque - ESPERA) / (a.decaimento_ms / 1000), 0.0, 1.0)
        return (np.sin(self.passo * i) * amp).astype(np.float32)

    def acabou(self, pos: int) -> bool:
        """Só termina sozinha quando a sustentação é zero; senão, soa até soltar a nota."""
        a = self.aj
        return a.sustentacao <= 0 and pos / self.sr > (a.ataque_ms + a.decaimento_ms) / 1000 + ESPERA
