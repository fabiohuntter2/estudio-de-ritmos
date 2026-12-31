"""Painel do timbre BAIXO TOP (aba 3 · Instrumentos): botões giratórios, desenho do envelope e oitava.

O painel só mostra e devolve valores; quem guarda no ritmo e avisa o sintetizador é o app.
"""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

from nucleo import baixo_top as BT


def _ms(v):
    return f"{v / 1000:.2f} s".replace(".", ",") if v >= 1000 else f"{v:.0f} ms"


def _pct(v):
    return f"{v * 100:.0f}%"


class Botao(tk.Canvas):
    """Botão giratório. Arraste para cima/baixo (Shift = fino), roda do mouse, setas; dois cliques = padrão."""
    L, A = 86, 104

    def __init__(self, master, cor, titulo, minimo, maximo, padrao, formato, ao_mudar, log=False):
        super().__init__(master, width=self.L, height=self.A, bg=cor["painel"], highlightthickness=1,
                         highlightbackground=cor["painel"], highlightcolor=cor["acento"], takefocus=1,
                         cursor="sb_v_double_arrow")
        self.cor, self.titulo, self.min, self.max, self.padrao = cor, titulo, minimo, maximo, padrao
        self.formato, self.ao_mudar, self.log = formato, ao_mudar, log
        self.valor, self.ligado = padrao, True
        self._y = 0
        self.bind("<Button-1>", self._pegar)
        self.bind("<B1-Motion>", self._arrastar)
        self.bind("<Double-Button-1>", lambda e: self._mudar(self.padrao))
        self.bind("<MouseWheel>", lambda e: self._passo(1 if e.delta > 0 else -1, e))
        self.bind("<Button-4>", lambda e: self._passo(1, e))
        self.bind("<Button-5>", lambda e: self._passo(-1, e))
        for tecla, d in (("Up", 1), ("Right", 1), ("Down", -1), ("Left", -1)):
            self.bind(f"<{tecla}>", lambda e, d=d: self._passo(d, e))
        self.desenhar()

    # posição 0..1 <-> valor (tempos usam escala logarítmica, para ter precisão nos curtos)
    @property
    def pos(self):
        if self.log:
            return math.log(self.valor / self.min) / math.log(self.max / self.min)
        return (self.valor - self.min) / (self.max - self.min)

    def _valor_de(self, pos):
        pos = max(0.0, min(1.0, pos))
        if self.log:
            return self.min * (self.max / self.min) ** pos
        return self.min + pos * (self.max - self.min)

    def _pegar(self, e):
        self.focus_set()
        self._y = e.y_root

    def _arrastar(self, e):
        fino = 5 if e.state & 1 else 1
        d, self._y = self._y - e.y_root, e.y_root
        self._mudar(self._valor_de(self.pos + d / 160 / fino))

    def _passo(self, d, e):
        self._mudar(self._valor_de(self.pos + d * (0.004 if e.state & 1 else 0.02)))
        return "break"

    def _mudar(self, v):
        if self.ligado and v != self.valor:
            self.valor = v
            self.desenhar()
            self.ao_mudar(v)

    def mostrar(self, valor, ligado=True):
        self.valor, self.ligado = max(self.min, min(self.max, valor)), ligado
        self.desenhar()

    def desenhar(self):
        self.delete("all")
        c, x, y, r = self.cor, self.L / 2, 50, 24
        vivo = c["acento"] if self.ligado else c["grade_forte"]
        texto = c["texto"] if self.ligado else c["texto2"]
        self.create_text(x, 9, text=self.titulo, fill=c["texto2"], font=("Segoe UI", 9))
        caixa = (x - r, y - r, x + r, y + r)
        self.create_arc(*caixa, start=225, extent=-270, style="arc", width=5, outline=c["grade"])
        p = self.pos
        if p > 0.003:
            self.create_arc(*caixa, start=225, extent=-270 * p, style="arc", width=5, outline=vivo)
        self.create_oval(x - 16, y - 16, x + 16, y + 16, fill=c["grade"], outline=c["grade_forte"])
        a = math.radians(225 - 270 * p)
        self.create_line(x + 6 * math.cos(a), y - 6 * math.sin(a), x + 14 * math.cos(a), y - 14 * math.sin(a),
                         fill=vivo, width=3, capstyle="round")
        self.create_text(x, 92, text=self.formato(self.valor), fill=texto, font=("Segoe UI", 10, "bold"))


class PainelBaixoTop(ttk.Labelframe):
    """ao_mudar(campo, valor) · ao_ativar() · ao_ouvir()"""

    CAMPOS = (("ataque_ms", "Ataque", _ms, True), ("decaimento_ms", "Decaimento", _ms, True),
              ("sustentacao", "Sustentação", _pct, False), ("release_ms", "Release", _ms, True))

    def __init__(self, master, cor, ao_mudar, ao_ativar, ao_ouvir, ao_pista):
        super().__init__(master, text=" BAIXO TOP ", padding=(12, 6, 12, 10))
        self.cor, self.ao_mudar = cor, ao_mudar
        self.aj, self.ligado = BT.PADRAO, False
        self.columnconfigure(1, weight=1)

        esq = ttk.Frame(self)
        esq.grid(row=0, column=0, sticky="nw", padx=(0, 14))
        self.lbl_uso = ttk.Label(esq, text="", font=("Segoe UI", 10, "bold"))
        self.lbl_uso.pack(anchor="w")
        self.var_pista = tk.StringVar()
        self.cb_pista = ttk.Combobox(esq, textvariable=self.var_pista, state="readonly", width=22)
        self.cb_pista.bind("<<ComboboxSelected>>", lambda e: ao_pista(self.cb_pista.current()))
        self.lbl_info = ttk.Label(esq, text="", style="Dica.TLabel", wraplength=200, justify="left")
        self.lbl_info.pack(anchor="w", pady=(2, 6))
        self.btn = ttk.Button(esq, style="Acao.TButton", command=lambda: ao_ouvir() if self.ligado else ao_ativar())
        self.btn.pack(anchor="w", fill="x")

        self.cv = tk.Canvas(self, width=180, height=104, bg=cor["fundo"], highlightthickness=0)
        self.cv.grid(row=0, column=1, sticky="nsew", padx=(0, 12))
        self.cv.bind("<Configure>", lambda e: self._envelope())

        dir_ = ttk.Frame(self)
        dir_.grid(row=0, column=2, sticky="ne")
        self.botoes = {"volume": Botao(dir_, cor, "Volume", 0.0, 1.0, 0.8, _pct, lambda v: ao_mudar("volume", v))}
        for campo, titulo, formato, log in self.CAMPOS:
            lo, hi = BT.LIMITES[campo]
            self.botoes[campo] = Botao(dir_, cor, titulo, lo, hi, getattr(BT.PADRAO, campo), formato,
                                       lambda v, c=campo: ao_mudar(c, v), log)
        for b in self.botoes.values():
            b.pack(side="left")

        oit = ttk.Frame(dir_)
        oit.pack(side="left", padx=(8, 0), anchor="n")
        ttk.Label(oit, text="Oitava", style="Dica.TLabel").pack()
        linha = ttk.Frame(oit)
        linha.pack(pady=(10, 14))
        self.b_menos = ttk.Button(linha, text="−", width=2, command=lambda: self._oitava(-1))
        self.b_menos.pack(side="left")
        self.lbl_oit = ttk.Label(linha, text="0", width=3, anchor="center", font=("Segoe UI", 13, "bold"))
        self.lbl_oit.pack(side="left")
        self.b_mais = ttk.Button(linha, text="+", width=2, command=lambda: self._oitava(1))
        self.b_mais.pack(side="left")
        self.b_padrao = ttk.Button(oit, text="Som original", command=lambda: ao_mudar("padrao", None))
        self.b_padrao.pack(fill="x")

    def _oitava(self, d):
        self.ao_mudar("oitava", self.aj.oitava + d)

    def mostrar(self, pistas, atual, volume=0.8, aj=None, faixa=(28, 52), aviso=""):
        """pistas: nomes das pistas que usam o timbre; atual: posição na lista, ou None se nenhuma usa."""
        self.ligado = atual is not None
        self.aj = aj or BT.PADRAO
        self.botoes["volume"].mostrar(volume, self.ligado)
        for campo, *_ in self.CAMPOS:
            self.botoes[campo].mostrar(getattr(self.aj, campo), self.ligado)
        lo, hi = BT.LIMITES["oitava"]
        o = self.aj.oitava
        self.lbl_oit.configure(text=f"{o:+d}" if o else "0")
        self.b_menos.configure(state="normal" if self.ligado and o > lo else "disabled")
        self.b_mais.configure(state="normal" if self.ligado and o < hi else "disabled")
        self.b_padrao.configure(state="normal" if self.ligado else "disabled")
        if len(pistas) > 1:
            self.cb_pista["values"] = pistas
            self.cb_pista.current(atual)
            self.lbl_uso.pack_forget()
            self.cb_pista.pack(anchor="w", before=self.lbl_info)
        else:
            self.cb_pista.pack_forget()
            self.lbl_uso.pack(anchor="w", before=self.lbl_info)
            self.lbl_uso.configure(text=pistas[0] if pistas else "Desligado")
        if self.ligado:
            g, a = (BT.frequencia(n, o) for n in faixa)
            info = aviso or f"Toca de {g:.0f} a {a:.0f} Hz."
            if not aviso and g < 30:
                info += " Abaixo de 30 Hz, a maioria das caixas não reproduz: suba a oitava."
            self.lbl_info.configure(text=info, foreground=self.cor["acento"] if aviso or g < 30 else self.cor["texto2"])
            self.btn.configure(text="▶  Ouvir nota")
        else:
            self.lbl_info.configure(text="Contrabaixo grave e redondo, do seu preset do FL.", foreground=self.cor["texto2"])
            self.btn.configure(text="Usar na pista de baixo")
        self._envelope()

    def _envelope(self):
        cv, c, a = self.cv, self.cor, self.aj
        cv.delete("all")
        L, A = max(cv.winfo_width(), 40), max(cv.winfo_height(), 40)
        x0, x1, y0, y1 = 10, L - 10, 12, A - 20
        # largura de cada trecho pela raiz do tempo: os curtos continuam visíveis
        partes = [math.sqrt(t) for t in (a.ataque_ms, BT.ESPERA * 1000, a.decaimento_ms, 250, a.release_ms)]
        esc = (x1 - x0) / sum(partes)
        xs = [x0]
        for p in partes:
            xs.append(xs[-1] + p * esc)
        y = lambda g: y1 - g * (y1 - y0)
        pts = [(xs[0], y(0)), (xs[1], y(1)), (xs[2], y(1)), (xs[3], y(a.sustentacao)), (xs[4], y(a.sustentacao))]
        for k in range(1, 21):
            pts.append((xs[4] + (xs[5] - xs[4]) * k / 20, y(a.sustentacao * float(BT.curva_release(1 - k / 20)))))
        for g in (0.5, 1.0):
            cv.create_line(x0, y(g), x1, y(g), fill=c["grade"], dash=(2, 4))
        cv.create_line(x0, y1, x1, y1, fill=c["grade"])
        cv.create_polygon(*[v for p in pts for v in p], xs[5], y1, fill="#4a3a1c" if self.ligado else c["preta"], outline="")
        cor = c["acento"] if self.ligado else c["grade_forte"]
        cv.create_line(*[v for p in pts for v in p], fill=cor, width=2, joinstyle="round")
        for i, t in ((2, "Decaimento"), (3, "Sustentação"), (4, "Release")):
            cv.create_line(xs[i], y0, xs[i], y1, fill=c["grade"])
            if xs[i + 1] - xs[i] > 62:
                cv.create_text((xs[i] + xs[i + 1]) / 2, A - 9, text=t, fill=c["texto2"], font=("Segoe UI", 8))
