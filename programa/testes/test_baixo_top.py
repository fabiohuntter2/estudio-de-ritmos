"""Testes do timbre BAIXO TOP: som, notas presas, latência, seções, acordes, arquivo e WAV."""
import json
import os
import sys
import tempfile
import time
import unittest
from dataclasses import replace

import mido
import numpy as np
import soundfile as sf

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))

from nucleo import acordes as AC                       # noqa: E402
from nucleo import baixo_top as BT                     # noqa: E402
from nucleo import exportar as EX                      # noqa: E402
from nucleo.ritmo import (PPQ, SECOES, SONS_INTERNOS, Nota, Ritmo, ritmo_demo, ritmo_vazio)  # noqa: E402
from nucleo.sintetizador import Sintetizador           # noqa: E402
from nucleo.tocador import Tocador                     # noqa: E402

CANAL, PISTA = 10, 2


def on(n, v=100, c=CANAL):
    return mido.Message("note_on", channel=c, note=n, velocity=v)


def off(n, c=CANAL):
    return mido.Message("note_off", channel=c, note=n)


def synth(aj=None, sr=44100):
    return Sintetizador({CANAL: (BT.NOME, 0.8)}, sr, {CANAL: aj} if aj else None)


def tocar(s, n, bloco=256):
    return np.concatenate([s.misturar(bloco) for _ in range(-(-n // bloco))])[:n, 0]


def hz(x, sr):
    """Afinação pelos cruzamentos de zero, com interpolação."""
    i = np.flatnonzero((x[1:] >= 0) & (x[:-1] < 0))
    t = i - x[i] / (x[i + 1] - x[i])
    return sr / np.mean(np.diff(t))


def ritmo_baixo_top(aj=None):
    r = ritmo_demo()
    r.pistas[PISTA].som_interno = BT.NOME
    r.pistas[PISTA].baixo_top = aj
    for nome in SECOES:                                 # garante baixo em todas as seções
        s = r.secoes[nome]
        if not s.pistas.get(PISTA):
            s.pistas[PISTA] = [Nota(k * PPQ, PPQ - 20, 36, 105) for k in range(4 * s.compassos)]
    return r


class TesteSom(unittest.TestCase):
    def test_afinacao_em_toda_a_faixa(self):
        for sr in (44100, 48000, 96000):
            for nota in range(28, 53, 4):
                for oitava in (-1, 0, 1):
                    s = synth(BT.AjustesBaixoTop(oitava=oitava), sr)
                    s.enviar(on(nota))
                    x = tocar(s, 2 * sr)[sr:]
                    cents = 1200 * np.log2(hz(x, sr) / BT.frequencia(nota, oitava))
                    self.assertLess(abs(cents), 0.5, (sr, nota, oitava))

    def test_senoide_limpa(self):
        x = BT.OsciladorBaixoTop(33, BT.PADRAO, 44100).bloco(44100, 44100)      # 1 s de 55 Hz, já sustentado
        e = np.abs(np.fft.rfft(x)) ** 2
        self.assertLess(10 * np.log10((e.sum() - e[55]) / e[55] + 1e-20), -90)

    def test_envelope_do_preset(self):
        x = np.abs(BT.OsciladorBaixoTop(81, BT.PADRAO, 44100).bloco(0, 88200))
        pico = lambda t: x[int(t * 44100):int(t * 44100) + 200].max()
        self.assertAlmostEqual(pico(0.015), 1.0, delta=0.01)
        self.assertAlmostEqual(pico(1.0), 90 / 128, delta=0.01)

    def test_blocos_nao_mudam_o_som(self):
        ref = None
        for b in (64, 257, 441, 4096):
            s = synth(); s.enviar(on(40)); a = tocar(s, 30000, b)
            ref = a if ref is None else ref
            np.testing.assert_allclose(a, ref, atol=1e-6)

    def test_sem_estalo(self):
        """Tocar, repetir, trocar de nota, soltar e parar: nenhuma emenda salta mais que a própria onda permite."""
        s = synth()
        partes = []
        for m in (on(40, 127), on(40, 127), off(40), on(45, 127), off(45), on(28, 127), off(28),
                  mido.Message("control_change", channel=CANAL, control=123, value=0)):
            s.enviar(m); partes.append(tocar(s, 2560))
        x = np.concatenate(partes)
        passo = np.abs(np.diff(x)).max()
        self.assertLess(passo, 0.03)

    def test_repeticao_mantem_o_ataque(self):
        """Mesma nota em sequência: o ataque não pode variar de força conforme a fase da cauda anterior."""
        s, picos = synth(), []
        for k in range(30):
            s.enviar(on(33, 110)); a = tocar(s, 256 * (20 + k % 7)); s.enviar(off(33)); tocar(s, 256 * 2)
            picos.append(np.sqrt(np.mean(a[1500:4500] ** 2)))
        self.assertLess(20 * np.log10(max(picos) / min(picos)), 1.0)


class TesteEstabilidade(unittest.TestCase):
    def test_nota_longa_e_soltura(self):
        s = synth(); s.enviar(on(36)); x = tocar(s, 60 * 44100, 1024)
        self.assertGreater(np.abs(x[-4410:]).max(), 0.1)                        # 1 minuto e continua firme
        s.enviar(off(36)); tocar(s, 44100)
        self.assertEqual(s.vozes, [])

    def test_sustentacao_zero_libera_a_voz(self):
        s = synth(BT.AjustesBaixoTop(sustentacao=0, decaimento_ms=100))
        s.enviar(on(36)); tocar(s, 22050)
        self.assertEqual(s.vozes, [])

    def test_nao_prende_nota(self):
        def som_mudou(s): s.canais = {CANAL: ("bateria", 0.8)}; s.enviar(off(36))
        def ficou_mudo(s): s.canais = {CANAL: (BT.NOME, 0.0)}; s.enviar(off(36))
        def entrou_vst(s): s.ligar_vst(CANAL, None); s.vsts.clear()
        def saida_mudou(s): s.soltar_tudo()
        def parou(s): s.enviar(mido.Message("control_change", channel=CANAL, control=123, value=0))
        for caso in (som_mudou, ficou_mudo, entrou_vst, saida_mudou, parou):
            s = synth(); s.enviar(on(36)); tocar(s, 4410); caso(s); tocar(s, 44100)
            self.assertEqual(s.vozes, [], caso.__name__)

    def test_parar_nao_reabre_a_cauda(self):
        s = synth(BT.AjustesBaixoTop(release_ms=3000)); s.enviar(on(57)); tocar(s, 44100)
        s.enviar(off(57)); tocar(s, 256 * 300)
        antes = np.abs(tocar(s, 2560)).max()
        s.enviar(mido.Message("control_change", channel=CANAL, control=123, value=0))
        self.assertLessEqual(np.abs(tocar(s, 2560)).max(), antes * 1.01)
        self.assertEqual(s.vozes, [])

    def test_uso_aleatorio(self):
        rng = np.random.default_rng(7)
        s = synth()
        for _ in range(4000):
            n = int(rng.integers(0, 128))
            s.enviar(on(n, int(rng.integers(1, 128))) if rng.random() < 0.5 else off(n))
            if rng.random() < 0.05:
                s.baixo_top = {CANAL: BT.AjustesBaixoTop(*(float(rng.uniform(*BT.LIMITES[c])) for c in
                               ("ataque_ms", "decaimento_ms", "sustentacao", "release_ms")), int(rng.integers(-3, 4)))}
            a = s.misturar(64)
            self.assertTrue(np.isfinite(a).all() and np.abs(a).max() <= 1.0)
            self.assertLessEqual(len(s.vozes), s.MAX_VOZES)
        s.soltar_tudo(); tocar(s, 44100)
        self.assertEqual(s.vozes, [])


class TesteLatencia(unittest.TestCase):
    def test_primeiro_bloco_ja_tem_som(self):
        s = synth(); s.enviar(on(40))
        self.assertGreater(np.abs(s.misturar(256)).max(), 0.05)

    def test_custo_por_bloco(self):
        """Folga larga (o computador do teste varia): 8 notas têm de custar menos de 1/4 do tempo do bloco."""
        s = synth()
        t = time.perf_counter(); s.enviar(on(30)); t_nota = time.perf_counter() - t
        for n in range(31, 38):
            s.enviar(on(n))
        custos = []
        for _ in range(2000):
            t = time.perf_counter(); s.misturar(256); custos.append(time.perf_counter() - t)
        self.assertLess(np.median(custos), 256 / 44100 / 4)
        self.assertLess(t_nota, 0.005)


class TesteRitmo(unittest.TestCase):
    def test_disponivel_junto_com_os_outros(self):
        self.assertEqual([s for s in SONS_INTERNOS if s != BT.NOME],
                         ["bateria", "baixo", "violao", "piano", "pad", "sanfona", "metais", "orgao"])

    def test_todas_as_secoes_ao_vivo_seguem_o_acorde(self):
        r = ritmo_baixo_top()
        for nome in SECOES:
            for ac, pc in (("C", 0), ("Am", 9), ("F", 5), ("G7", 7), ("C/E", 4)):
                s = Sintetizador(); s.configurar_de_ritmo(r)
                t = Tocador(r); notas = []
                t.adicionar_saida(s.enviar)
                t.adicionar_saida(lambda m: notas.append(m.note) if m.type == "note_on" and m.channel == CANAL else None)
                t.definir_acorde(AC.parse_acorde(ac)); t.tocando = True; t._entrar(nome, 0)
                t.avancar(PPQ // 2)
                self.assertTrue(notas and notas[0] % 12 == pc, (nome, ac, notas))
                self.assertTrue(any(v.sem_fim for v in s.vozes), nome)
                t.definir_acorde(AC.parse_acorde("D"))                       # troca no meio da nota
                t.parar(); tocar(s, 44100)
                self.assertFalse(any(v.sem_fim for v in s.vozes), nome)

    def test_todas_as_secoes_no_wav(self):
        r = ritmo_baixo_top()
        for i, p in enumerate(r.pistas):
            p.mudo = i != PISTA
        with tempfile.TemporaryDirectory() as d:
            for nome in SECOES:
                ev, tot = EX.gerar_eventos(r, EX.parse_roteiro(nome + ": A"))
                c = os.path.join(d, "x.wav")
                info = EX.renderizar(r, ev, tot, c)
                self.assertEqual(info["pistas"], {"Bass (Baixo)": "som interno: BAIXO TOP"}, nome)
                x, sr = sf.read(c)
                nota = next(m.note for _, m in ev if m.type == "note_on")
                self.assertAlmostEqual(hz(x[2000:12000, 0], sr), BT.frequencia(nota), delta=0.5, msg=nome)
                self.assertLess(np.abs(x).max(), 0.9)

    def test_ajustes_chegam_no_wav(self):
        with tempfile.TemporaryDirectory() as d:
            saidas = []
            for aj in (None, BT.AjustesBaixoTop(oitava=1), BT.AjustesBaixoTop(sustentacao=0.1, decaimento_ms=50)):
                r = ritmo_vazio(); r.pistas[PISTA].som_interno, r.pistas[PISTA].baixo_top = BT.NOME, aj
                c = os.path.join(d, "x.wav")
                EX.renderizar(r, [(0, on(33)), (4 * PPQ, off(33))], 4 * PPQ, c)
                saidas.append(sf.read(c)[0][:, 0])
            self.assertAlmostEqual(hz(saidas[1][:40000], 44100) / hz(saidas[0][:40000], 44100), 2.0, delta=0.01)
            fim = [np.abs(x[30000:40000]).max() for x in saidas]
            self.assertLess(fim[2], fim[0] / 3)


    def test_release_longo_nao_e_cortado_no_wav(self):
        """O WAV tem de terminar junto com a cauda da última nota, sem corte seco."""
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "x.wav")
            for ms in (334.0, 1500.0, 3000.0):
                r = ritmo_vazio(); r.pistas[PISTA].som_interno = BT.NOME
                r.pistas[PISTA].baixo_top = BT.AjustesBaixoTop(release_ms=ms)
                EX.renderizar(r, [(0, on(45)), (4 * PPQ, off(45))], 4 * PPQ, c)
                x, sr = sf.read(c)
                self.assertGreater(len(x) / sr, 2.0 + ms / 1000, ms)
                self.assertLess(np.abs(x[-441:]).max(), 1e-4, ms)


class TesteArquivo(unittest.TestCase):
    def ida_e_volta(self, r):
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "t.ritmo"); r.salvar(c)
            return Ritmo.abrir(c)

    def test_salva_e_abre(self):
        aj = BT.AjustesBaixoTop(12.0, 640.0, 0.42, 210.0, -1)
        r = ritmo_baixo_top(aj); r.pistas[PISTA].volume = 0.63
        p = self.ida_e_volta(r).pistas[PISTA]
        self.assertEqual((p.som_interno, p.baixo_top, p.volume), (BT.NOME, aj, 0.63))

    def test_ritmo_sem_o_timbre_nao_muda_de_formato(self):
        self.assertTrue(all("baixo_top" not in p for p in ritmo_demo().para_dict()["pistas"]))

    def test_arquivo_do_pacote_de_testes_e_valores_ruins(self):
        d = ritmo_demo().para_dict()
        d["pistas"][PISTA].update(som_interno="TOP -24", campo_do_futuro=1)
        self.assertEqual(Ritmo.de_dict(json.loads(json.dumps(d))).pistas[PISTA].baixo_top, replace(BT.PADRAO, oitava=-2))
        for ruim in ("x", [1], {"ataque_ms": "abc", "release_ms": float("nan"), "oitava": 99, "sustentacao": -5}):
            d["pistas"][PISTA].update(som_interno=BT.NOME, baixo_top=ruim)
            aj = Ritmo.de_dict(d).pistas[PISTA].baixo_top
            for c, (lo, hi) in BT.LIMITES.items():
                self.assertTrue(lo <= getattr(aj, c) <= hi, (ruim, c))


if __name__ == "__main__":
    unittest.main(verbosity=2)
