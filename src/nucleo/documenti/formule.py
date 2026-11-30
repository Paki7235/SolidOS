"""Le formule del Foglio (stessa logica del telefono: SolidOS-Android, Formule.kt).

Nel file si scrivono come in Excel in inglese (=SUM(B2:B5)), perché così si aprono ovunque;
sullo schermo si vedono e si scrivono in italiano (=SOMMA(B2:B5)), con il punto e virgola tra
gli argomenti e la virgola per i decimali, come l'Excel italiano.
"""

from __future__ import annotations

import math
import re
import time

from .formati import DocFoglio, numero_da_testo, numero_xml, posizione


class Errore(Exception):
    def __init__(self, codice: str) -> None:
        super().__init__(codice)
        self.codice = codice

    def __str__(self) -> str:
        return self.codice


NOMI = {
    "SUM": "SOMMA", "AVERAGE": "MEDIA", "MIN": "MIN", "MAX": "MAX", "COUNT": "CONTA.NUMERI", "COUNTA": "CONTA.VALORI",
    "IF": "SE", "ROUND": "ARROTONDA", "ABS": "ASS", "TODAY": "OGGI", "NOW": "ADESSO", "CONCATENATE": "CONCATENA",
    "AND": "E", "OR": "O", "NOT": "NON", "SQRT": "RADQ", "POWER": "POTENZA", "PRODUCT": "PRODOTTO",
    "SUMIF": "SOMMA.SE", "COUNTIF": "CONTA.SE", "LEN": "LUNGHEZZA", "UPPER": "MAIUSC", "LOWER": "MINUSC",
    "LEFT": "SINISTRA", "RIGHT": "DESTRA", "INT": "INT", "MEDIAN": "MEDIANA", "ROUNDUP": "ARROTONDA.PER.ECC",
    "ROUNDDOWN": "ARROTONDA.PER.DIF", "MOD": "RESTO", "TRUE": "VERO", "FALSE": "FALSO", "IFERROR": "SE.ERRORE",
    "TRIM": "ANNULLA.SPAZI", "AVERAGEIF": "MEDIA.SE", "COUNTBLANK": "CONTA.VUOTE", "PI": "PI.GRECO", "TEXT": "TESTO",
}
DA_ITALIANO = {v: k for k, v in NOMI.items()}
FUNZIONI_ITALIANE = sorted(v for v in NOMI.values() if v not in ("VERO", "FALSO"))


def in_italiano(f: str) -> str:
    """«=SUM(A1,2.5)» → «=SOMMA(A1;2,5)»"""
    return _traduci(f, True)


def in_inglese(f: str) -> str:
    """«=SOMMA(A1;2,5)» → «=SUM(A1,2.5)»"""
    return _traduci(f, False)


def _traduci(f: str, verso_it: bool) -> str:
    if not f.startswith("="):
        return f
    s, out, k = f[1:], ["="], 0
    while k < len(s):
        c = s[k]
        if c in "\"'":
            e = s.find(c, k + 1)
            e = len(s) - 1 if e < 0 else e
            out.append(s[k:e + 1])
            k = e + 1
        elif c.isalpha():
            ini = k
            while k < len(s) and (s[k].isalnum() or s[k] in "._$"):
                k += 1
            parola = s[ini:k]
            su = parola.upper()
            tradotta = NOMI.get(su) if verso_it else DA_ITALIANO.get(su)
            if tradotta and ((k < len(s) and s[k] == "(") or su in ("TRUE", "FALSE", "VERO", "FALSO")):
                out.append(tradotta)
            else:
                out.append(parola)
        elif c.isdigit():
            ini = k
            while k < len(s) and (s[k].isdigit() or s[k] == "." or (s[k] == "," and not verso_it and k + 1 < len(s) and s[k + 1].isdigit())):
                k += 1
            n = s[ini:k]
            out.append(n.replace(".", ",") if verso_it else n.replace(",", "."))
        elif verso_it and c == ",":
            out.append(";")
            k += 1
        elif not verso_it and c == ";":
            out.append(",")
            k += 1
        else:
            out.append(c)
            k += 1
    return "".join(out)


# ── calcolo ──────────────────────────────────────────────────────────────────
def calcola(doc: DocFoglio, scheda: int, formula: str, visitate: set | None = None):
    """Il valore di una formula (in inglese): float, str, bool o Errore."""
    try:
        return _Analizzatore(doc, scheda, formula.removeprefix("="), visitate if visitate is not None else set()).tutto()
    except Errore as e:
        return e
    except (RecursionError, ValueError, OverflowError, IndexError, TypeError, ZeroDivisionError):
        return Errore("#VALORE!")


def valore_cella(doc: DocFoglio, scheda: int, r: int, c: int, visitate: set | None = None):
    """Il valore mostrato in una cella."""
    visitate = visitate if visitate is not None else set()
    if scheda >= len(doc.schede):
        return ""
    v = doc.schede[scheda].valore(r, c)
    if v.startswith("=") and len(v) > 1:
        chiave = (scheda, r, c)
        if chiave in visitate:
            return Errore("#RIF.CIRC!")
        visitate.add(chiave)
        try:
            return calcola(doc, scheda, v, visitate)
        finally:
            visitate.discard(chiave)
    try:
        return float(v)
    except ValueError:
        pass
    if v == "TRUE":
        return True
    if v == "FALSE":
        return False
    return v


def testo(v) -> str:
    """Come si vede un valore: numeri all'italiana (1.250,5), VERO/FALSO, codici di errore."""
    if isinstance(v, bool):
        return "VERO" if v else "FALSO"
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return "#NUM!"
        if v == int(v) and abs(v) < 1e15:
            return f"{int(v):,}".replace(",", ".")
        intero, _, dec = f"{v:.10f}".rstrip("0").partition(".")
        intero = f"{int(intero):,}".replace(",", ".") if intero not in ("-0", "") else intero
        if v < 0 and not intero.startswith("-"):
            intero = "-" + intero
        return intero + ("," + dec if dec else "")
    if isinstance(v, Errore):
        return v.codice
    return str(v)


class _Intervallo:
    def __init__(self, an, f, r1, c1, r2, c2) -> None:
        self.an, self.f, self.r1, self.c1, self.r2, self.c2 = an, f, r1, c1, r2, c2

    def celle(self):
        sch = self.an.doc.schede[self.f]
        r_max, c_max = min(self.r2, sch.righe - 1), min(self.c2, sch.colonne - 1)
        return [(r, c) for r in range(self.r1, r_max + 1) for c in range(self.c1, c_max + 1)]

    def valori(self):
        out = []
        for r, c in self.celle():
            v = valore_cella(self.an.doc, self.f, r, c, self.an.visitate)
            if isinstance(v, Errore):
                raise v
            out.append(v)
        return out


class _Analizzatore:
    OPERATORI = ("<>", "<=", ">=", "=", "<", ">")

    def __init__(self, doc, scheda, s, visitate) -> None:
        self.doc, self.scheda, self.s, self.visitate, self.k = doc, scheda, s, visitate, 0

    def tutto(self):
        v = self.confronto()
        self.spazi()
        if self.k < len(self.s):
            raise Errore("#NOME?")
        return self.singolo(v)

    def spazi(self):
        while self.k < len(self.s) and self.s[self.k] == " ":
            self.k += 1

    def guarda(self, t):
        self.spazi()
        return self.s.startswith(t, self.k)

    def prendi(self, t):
        if self.guarda(t):
            self.k += len(t)
            return True
        return False

    def confronto(self):
        a = self.concatena()
        while True:
            op = next((o for o in self.OPERATORI if self.guarda(o)), None)
            if op is None:
                return a
            self.k += len(op)
            b = self.concatena()
            x, y = self.singolo(a), self.singolo(b)
            if isinstance(x, float) and isinstance(y, float):
                r = (x > y) - (x < y)
            else:
                tx, ty = testo(x).lower(), testo(y).lower()
                r = (tx > ty) - (tx < ty)
            a = {"=": r == 0, "<>": r != 0, "<": r < 0, ">": r > 0, "<=": r <= 0, ">=": r >= 0}[op]

    def concatena(self):
        a = self.somma()
        while self.prendi("&"):
            b = self.somma()
            a = testo(self.singolo(a)) + testo(self.singolo(b))
        return a

    def somma(self):
        a = self.prodotto()
        while True:
            if self.prendi("+"):
                a = self.num(a) + self.num(self.prodotto())
            elif self.prendi("-"):
                a = self.num(a) - self.num(self.prodotto())
            else:
                return a

    def prodotto(self):
        a = self.potenza()
        while True:
            if self.prendi("*"):
                a = self.num(a) * self.num(self.potenza())
            elif self.prendi("/"):
                d = self.num(self.potenza())
                if d == 0:
                    raise Errore("#DIV/0!")
                a = self.num(a) / d
            else:
                return a

    def potenza(self):
        a = self.unario()
        if self.prendi("^"):
            return float(self.num(a) ** self.num(self.potenza()))
        return a

    def unario(self):
        if self.prendi("-"):
            return -self.num(self.unario())
        if self.prendi("+"):
            return self.num(self.unario())
        v = self.primario()
        return self.num(v) / 100 if self.prendi("%") else v

    def primario(self):
        self.spazi()
        s = self.s
        if self.k >= len(s):
            raise Errore("#VALORE!")
        c = s[self.k]
        if c == "(":
            self.k += 1
            v = self.confronto()
            if not self.prendi(")"):
                raise Errore("#VALORE!")
            return v
        if c == '"':
            e = s.find('"', self.k + 1)
            if e < 0:
                raise Errore("#VALORE!")
            t = s[self.k + 1:e]
            self.k = e + 1
            return t
        if c.isdigit() or c == ".":
            m = re.match(r"\d*\.?\d+(?:[eE][-+]?\d+)?|\d+\.?", s[self.k:])
            self.k += m.end()
            return float(m.group(0))
        foglio, salva = self.scheda, self.k
        if c == "'":
            e = s.find("'", self.k + 1)
            if e > 0 and e + 1 < len(s) and s[e + 1] == "!":
                foglio = self.indice_foglio(s[self.k + 1:e])
                self.k = e + 2
        else:
            m = re.match(r"([A-Za-z_][A-Za-z0-9_. ]*)!", s[self.k:])
            if m:
                foglio = self.indice_foglio(m.group(1))
                self.k += m.end()
        ini = self.k
        while self.k < len(s) and (s[self.k].isalnum() or s[self.k] in "._$"):
            self.k += 1
        parola = s[ini:self.k].upper()
        if not parola:
            self.k = salva
            raise Errore("#NOME?")
        if self.guarda("(") and foglio == self.scheda and salva == ini:
            self.k += 1
            return self.funzione(parola)
        if parola == "TRUE":
            return True
        if parola == "FALSE":
            return False
        a = posizione(parola)
        if a is None:
            raise Errore("#NOME?")
        if self.prendi(":"):
            ini2 = self.k
            while self.k < len(s) and (s[self.k].isalnum() or s[self.k] == "$"):
                self.k += 1
            b = posizione(s[ini2:self.k])
            if b is None:
                raise Errore("#RIF!")
            return _Intervallo(self, foglio, min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
        v = valore_cella(self.doc, foglio, a[0], a[1], self.visitate)
        if isinstance(v, Errore):
            raise v
        return 0.0 if v == "" else v

    def indice_foglio(self, n):
        for i, sch in enumerate(self.doc.schede):
            if sch.nome.lower() == n.lower():
                return i
        raise Errore("#RIF!")

    def argomenti(self):
        out = []
        if self.prendi(")"):
            return out
        while True:
            out.append(self.confronto())
            if self.prendi(")"):
                return out
            if not self.prendi(",") and not self.prendi(";"):
                raise Errore("#VALORE!")

    def piatti(self, a):
        out = []
        for x in a:
            out.extend(x.valori() if isinstance(x, _Intervallo) else [x])
        return out

    def numeri(self, a):
        out = []
        for x in a:
            if isinstance(x, _Intervallo):
                out.extend(v for v in x.valori() if isinstance(v, float) and not isinstance(v, bool))
            else:
                out.append(self.num(x))
        return out

    def criterio(self, c):
        t = testo(self.singolo(c))
        op = next((o for o in self.OPERATORI if t.startswith(o)), "")
        resto = t[len(op):]
        try:
            n = float(resto.replace(",", "."))
        except ValueError:
            n = None

        def prova(v):
            if n is not None and isinstance(v, float):
                r = (v > n) - (v < n)
            else:
                a, b = testo(v).lower(), resto.lower()
                r = (a > b) - (a < b)
            if op == "<>":
                return r != 0
            if op == "<=":
                return r <= 0
            if op == ">=":
                return r >= 0
            if op == "<":
                return r < 0
            if op == ">":
                return r > 0
            if n is None and "*" in resto:
                return re.fullmatch(re.escape(resto.lower()).replace(r"\*", ".*"), testo(v).lower()) is not None
            return r == 0
        return prova

    def funzione(self, nome):
        en = DA_ITALIANO.get(nome, nome)
        if en == "IF":
            a = self.argomenti()
            cond = self.vero(self.singolo(a[0] if a else False))
            return self.singolo(a[1] if len(a) > 1 else True) if cond else self.singolo(a[2] if len(a) > 2 else False)
        if en == "IFERROR":
            ini = self.k
            try:
                a = self.argomenti()
                v = self.singolo(a[0])
                if isinstance(v, Errore):
                    raise v
                return v
            except Errore:
                self.k, livello, virgola = ini, 0, -1
                while self.k < len(self.s):
                    ch = self.s[self.k]
                    if ch == "(":
                        livello += 1
                    if ch == ")":
                        if livello == 0:
                            break
                        livello -= 1
                    if ch in ",;" and livello == 0 and virgola < 0:
                        virgola = self.k
                    self.k += 1
                fine = self.k
                self.k = virgola + 1
                alt = self.confronto()
                self.k = fine + 1
                return self.singolo(alt)
        a = self.argomenti()

        def arg(i, predefinito=None):
            if i < len(a):
                return a[i]
            if predefinito is None:
                raise Errore("#VALORE!")
            return predefinito
        if en == "SUM":
            return float(sum(self.numeri(a)))
        if en == "AVERAGE":
            n = self.numeri(a)
            if not n:
                raise Errore("#DIV/0!")
            return sum(n) / len(n)
        if en == "MIN":
            return min(self.numeri(a), default=0.0)
        if en == "MAX":
            return max(self.numeri(a), default=0.0)
        if en == "MEDIAN":
            n = sorted(self.numeri(a))
            if not n:
                return 0.0
            m = len(n) // 2
            return n[m] if len(n) % 2 else (n[m - 1] + n[m]) / 2
        if en == "PRODUCT":
            p = 1.0
            for x in self.numeri(a):
                p *= x
            return p
        if en == "COUNT":
            return float(sum(1 for v in self.piatti(a) if isinstance(v, float) and not isinstance(v, bool)))
        if en == "COUNTA":
            return float(sum(1 for v in self.piatti(a) if v != ""))
        if en == "COUNTBLANK":
            return float(sum(1 for v in self.piatti(a) if v == ""))
        if en in ("ROUND", "ROUNDUP", "ROUNDDOWN"):
            d = 10 ** self.num(arg(1, 0.0))
            x = self.num(arg(0)) * d
            if en == "ROUND":
                x = math.floor(abs(x) + 0.5) * (1 if x >= 0 else -1)
            elif en == "ROUNDUP":
                x = math.ceil(x) if x >= 0 else math.floor(x)
            else:
                x = math.floor(x) if x >= 0 else math.ceil(x)
            return x / d
        if en == "INT":
            return float(math.floor(self.num(arg(0))))
        if en == "MOD":
            d = self.num(arg(1))
            if d == 0:
                raise Errore("#DIV/0!")
            x = self.num(arg(0))
            return x - d * math.floor(x / d)
        if en == "ABS":
            return abs(self.num(arg(0)))
        if en == "SQRT":
            x = self.num(arg(0))
            if x < 0:
                raise Errore("#NUM!")
            return math.sqrt(x)
        if en == "POWER":
            return float(self.num(arg(0)) ** self.num(arg(1)))
        if en == "PI":
            return math.pi
        if en == "AND":
            return all(self.vero(v) for v in self.piatti(a))
        if en == "OR":
            return any(self.vero(v) for v in self.piatti(a))
        if en == "NOT":
            return not self.vero(self.singolo(arg(0)))
        if en == "TODAY":
            return float(math.floor(self.seriale()))
        if en == "NOW":
            return self.seriale()
        if en == "CONCATENATE":
            return "".join(testo(v) for v in self.piatti(a))
        if en == "LEN":
            return float(len(testo(self.singolo(arg(0)))))
        if en == "UPPER":
            return testo(self.singolo(arg(0))).upper()
        if en == "LOWER":
            return testo(self.singolo(arg(0))).lower()
        if en == "TRIM":
            return re.sub(" +", " ", testo(self.singolo(arg(0))).strip())
        if en == "LEFT":
            return testo(self.singolo(arg(0)))[:int(self.num(arg(1, 1.0)))]
        if en == "RIGHT":
            n = int(self.num(arg(1, 1.0)))
            t = testo(self.singolo(arg(0)))
            return t[-n:] if n else ""
        if en == "TEXT":
            return testo(self.singolo(arg(0)))
        if en in ("SUMIF", "AVERAGEIF", "COUNTIF"):
            zona = arg(0)
            if not isinstance(zona, _Intervallo):
                raise Errore("#VALORE!")
            prova = self.criterio(arg(1))
            somme = a[2] if len(a) > 2 and isinstance(a[2], _Intervallo) else zona
            celle, valori = zona.celle(), somme.celle()
            scelti = [i for i, (r, c) in enumerate(celle) if prova(valore_cella(self.doc, zona.f, r, c, self.visitate))]
            if en == "COUNTIF":
                return float(len(scelti))
            nums = []
            for i in scelti:
                if i < len(valori):
                    v = valore_cella(self.doc, somme.f, valori[i][0], valori[i][1], self.visitate)
                    if isinstance(v, float) and not isinstance(v, bool):
                        nums.append(v)
            if en == "SUMIF":
                return float(sum(nums))
            if not nums:
                raise Errore("#DIV/0!")
            return sum(nums) / len(nums)
        raise Errore("#NOME?")

    def seriale(self):
        return (time.time() + (time.localtime().tm_gmtoff or 0)) / 86400 + 25569

    def singolo(self, v):
        if isinstance(v, _Intervallo):
            valori = v.valori()
            return valori[0] if valori else 0.0
        return v

    @staticmethod
    def vero(v):
        if isinstance(v, bool):
            return v
        if isinstance(v, float):
            return v != 0
        if isinstance(v, str):
            return v.upper() in ("TRUE", "VERO")
        return False

    def num(self, v0):
        v = self.singolo(v0)
        if isinstance(v, bool):
            return 1.0 if v else 0.0
        if isinstance(v, float):
            return v
        if isinstance(v, int):
            return float(v)
        if isinstance(v, str):
            if not v:
                return 0.0
            n = numero_da_testo(v)
            if n is None:
                raise Errore("#VALORE!")
            return float(n)
        if isinstance(v, Errore):
            raise v
        raise Errore("#VALORE!")


__all__ = ["Errore", "FUNZIONI_ITALIANE", "calcola", "in_inglese", "in_italiano", "numero_xml", "testo", "valore_cella"]
