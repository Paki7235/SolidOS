"""Documenti: la suite di SolidOS (come quella del telefono): testi (Word), fogli (Excel),
presentazioni (PowerPoint) e PDF, senza app esterne.

- Pagina iniziale: Crea (Testo, Foglio, Presentazione, Apri PDF), Recenti con la ricerca.
- I documenti nuovi vanno nella cartella Documenti; quelli aperti da File si modificano al loro
  posto. Se un file ha parti che qui non si sanno modificare (immagini, tabelle…) o non si può
  scrivere, si salva una copia «(modificato)» accanto, così l'originale resta intatto.
- Si salva da soli: chiudendo il documento, cambiando documento e ogni 30 secondi se è cambiato.
- Esporta in PDF e Stampa per tutti e tre i tipi.
"""

from __future__ import annotations

import base64
import os
import sys
import time
from pathlib import Path

from ..documenti import formati as F
from ..documenti import formule as FX
from ..i18n import T
from ..ponte import Backend, crea_ponte
from ..sistema import cartella_utente, config_utente, leggi_json, scrivi_json

COLORI_SFONDO = ["FFFFFF", "F4F1EA", "1F2937", "0F172A", "6B4EFF", "2563EB", "16A34A", "F59E0B", "DC2626", "EC4899"]
COLORI_TESTO = ["1F1F1F", "EF4444", "F59E0B", "16A34A", "2563EB", "8B5CF6", "EC4899", "6B7280"]
COLORI_CELLA = ["", "FFFDE68A", "FFBBF7D0", "FFBFDBFE", "FFFECACA", "FFE9D5FF", "FFE5E7EB"]


def cartella() -> Path:
    c = cartella_utente("DOCUMENTS", "Documenti")
    c.mkdir(parents=True, exist_ok=True)
    return c


def libero(nome: str, dove: Path | None = None) -> Path:
    dove = dove or cartella()
    base, est = (nome.rsplit(".", 1) + [""])[:2]
    f, n = dove / nome, 2
    while f.exists():
        f = dove / f"{base} {n}.{est}"
        n += 1
    return f


def _percorso(p: str) -> str:
    return p[7:] if str(p).startswith("file://") else str(p)


class Aperto:
    """Un documento aperto: da dove viene, dove si salva, il contenuto e se è cambiato."""

    def __init__(self, percorso: str) -> None:
        self.percorso = percorso
        self.nome = os.path.basename(percorso)
        self.tipo = F.tipo(self.nome)
        self.scrivibile = os.access(percorso, os.W_OK)
        self.doc = None
        self.modificato = False


class BackendDocumenti(Backend):
    def __init__(self) -> None:
        self._aperti: dict[str, Aperto] = {}
        self.modello = None          # ModelloFoglio (per la griglia del foglio)

    # ── avvio, recenti ──────────────────────────────────────────────────────
    def avvio(self) -> str:
        argomenti = [a for a in sys.argv[1:] if not a.startswith("-") and os.path.isfile(_percorso(a))]
        return str(Path(_percorso(argomenti[0])).resolve()) if argomenti else ""

    def _ricorda(self, percorso: str) -> None:
        f = config_utente("documenti-recenti.json")
        recenti = [r for r in leggi_json(f, []) if r != percorso]
        scrivi_json(f, ([percorso] + recenti)[:60])

    def recenti(self, cerca: str = "") -> list:
        """I recenti (aperti o creati) e i documenti nella cartella Documenti, senza doppioni."""
        visti, out = set(), []
        elenco = leggi_json(config_utente("documenti-recenti.json"), [])
        try:
            nella_cartella = sorted((p for p in cartella().iterdir() if p.is_file() and F.tipo(p.name) != "altro"),
                                    key=lambda p: -p.stat().st_mtime)[:80]
        except OSError:
            nella_cartella = []
        for p in [Path(x) for x in elenco] + nella_cartella:
            s = str(p)
            if s in visti or not p.is_file():
                continue
            visti.add(s)
            if cerca and cerca.lower() not in p.name.lower():
                continue
            st = p.stat()
            out.append({"percorso": s, "nome": p.name, "tipo": F.tipo(p.name), "quando": _quando(st.st_mtime),
                        "dove": T("In Documenti") if p.parent == cartella() else str(p.parent).replace(str(Path.home()), "~"),
                        "mio": p.parent == cartella()})
        return out

    def togliRecente(self, percorso: str) -> None:
        f = config_utente("documenti-recenti.json")
        scrivi_json(f, [r for r in leggi_json(f, []) if r != percorso])

    def elimina(self, percorso: str) -> dict:
        import subprocess

        p = _percorso(percorso)
        try:
            ok = subprocess.run(["gio", "trash", p], capture_output=True, timeout=10).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        if not ok:
            return {"ok": False, "messaggio": T("Non riesco a spostarlo nel cestino")}
        self.togliRecente(p)
        return {"ok": True, "messaggio": T("Spostato nel cestino")}

    def rinomina(self, percorso: str, nome: str) -> dict:
        p = Path(_percorso(percorso))
        nome = "".join(c for c in nome.strip() if c not in '/\\:*?"<>|')[:120]
        if not nome:
            return {"ok": False}
        nuovo = p.with_name(nome + p.suffix)
        if nuovo.exists():
            return {"ok": False, "messaggio": T("C'è già un documento con questo nome")}
        p.rename(nuovo)
        self.togliRecente(str(p))
        self._ricorda(str(nuovo))
        return {"ok": True, "percorso": str(nuovo)}

    def crea(self, tipo: str) -> str:
        if tipo == "testo":
            f, dati = libero(T("Documento") + ".docx"), F.Testo.scrivi_docx(F.DocTesto([F.Paragrafo()]))
        elif tipo == "foglio":
            f, dati = libero(T("Foglio") + ".xlsx"), F.Foglio.scrivi_xlsx(F.DocFoglio())
        else:
            f, dati = libero(T("Presentazione") + ".pptx"), F.Presentazione.scrivi_pptx(F.DocPresentazione())
        f.write_bytes(dati)
        return str(f)

    # ── apertura ────────────────────────────────────────────────────────────
    def apri(self, percorso: str) -> dict:
        p = _percorso(percorso)
        if not os.path.isfile(p):
            return {"ok": False, "messaggio": T("Il file non c'è più")}
        a = Aperto(p)
        if a.tipo == "altro":
            return {"ok": False, "messaggio": T("Documenti non apre questo tipo di file")}
        self._ricorda(p)
        risposta = {"ok": True, "percorso": p, "nome": a.nome, "tipo": a.tipo, "scrivibile": a.scrivibile, "completo": True}
        try:
            dati = Path(p).read_bytes()
            if a.tipo == "testo":
                a.doc = F.Testo.leggi(a.nome, dati)
                risposta["html"] = html_da_testo(a.doc)
                risposta["semplice"] = "\n".join(p.testo for p in a.doc.paragrafi)
            elif a.tipo == "foglio":
                a.doc = F.Foglio.leggi(a.nome, dati)
                risposta["schede"] = [s.nome for s in a.doc.schede]
            elif a.tipo == "presentazione":
                a.doc = F.Presentazione.leggi(a.nome, dati)
            elif a.tipo == "apple":
                ant = F.anteprima_apple(dati)
                if not ant:
                    return {"ok": False, "messaggio": T("Questo file di Pages, Numbers o Keynote non contiene un'anteprima da mostrare")}
                tmp = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / f"solidos-anteprima-{os.getpid()}.{ant[0]}"
                tmp.write_bytes(ant[1])
                risposta.update(anteprima=str(tmp), formato=ant[0])
        except Exception as e:  # noqa: BLE001 — file rovinato o formato non supportato
            return {"ok": False, "messaggio": T("Non riesco ad aprire «{n}»: {e}", n=a.nome, e=str(e)[:160])}
        if a.doc is not None and getattr(a.doc, "completo", True) is False:
            risposta["completo"] = False
        self._aperti[p] = a
        if a.tipo == "foglio" and self.modello is not None:
            self.modello.mostra(a.doc, 0)
        return risposta

    def chiudi(self, percorso: str) -> dict:
        r = self.salva(percorso)
        self._aperti.pop(_percorso(percorso), None)
        return r

    # ── salvataggio ─────────────────────────────────────────────────────────
    def salva(self, percorso: str, documento_testo=None) -> dict:
        """Salva se è cambiato; risponde dove (il nome cambia se si è fatta una copia)."""
        p = _percorso(percorso)
        a = self._aperti.get(p)
        if a is None:
            return {"ok": True, "percorso": p}
        if documento_testo is not None and a.tipo == "testo":
            a.doc = testo_da_documento(documento_testo.textDocument() if hasattr(documento_testo, "textDocument") else documento_testo,
                                       a.doc.completo if a.doc else True)
            a.modificato = True
        if not a.modificato:
            return {"ok": True, "percorso": p}
        estensione = F.salvataggio(a.nome)
        if a.tipo == "testo":
            if a.nome.lower().endswith((".txt", ".md")):
                dati, estensione = F.Testo.scrivi_txt(a.doc), None
            else:
                dati, estensione = F.Testo.scrivi_docx(a.doc), "docx"
        elif a.tipo == "foglio":
            if a.nome.lower().endswith((".csv", ".tsv")):
                dati, estensione = F.Foglio.scrivi_csv(a.doc, "\t" if a.nome.lower().endswith(".tsv") else ";"), None
            else:
                dati, estensione = F.Foglio.scrivi_xlsx(a.doc), "xlsx"
        elif a.tipo == "presentazione":
            dati, estensione = F.Presentazione.scrivi_pptx(a.doc), "pptx"
        else:
            return {"ok": True, "percorso": p}
        stesso_formato = a.nome.lower().endswith("." + estensione) if estensione else True
        copia = not a.scrivibile or not getattr(a.doc, "completo", True) or not stesso_formato
        try:
            if copia:
                base = a.nome.rsplit(".", 1)[0]
                suffisso = "" if (a.scrivibile and getattr(a.doc, "completo", True)) else " (" + T("modificato") + ")"
                dove = Path(p).parent if os.access(Path(p).parent, os.W_OK) else cartella()
                nuovo = libero(f"{base}{suffisso}.{estensione}", dove) if (suffisso or not stesso_formato) else Path(p)
                nuovo.write_bytes(dati)
                self._aperti.pop(p, None)
                a.percorso, a.nome, a.scrivibile = str(nuovo), nuovo.name, True
                if hasattr(a.doc, "completo"):
                    a.doc.completo = True
                self._aperti[str(nuovo)] = a
                self._ricorda(str(nuovo))
                a.modificato = False
                return {"ok": True, "percorso": str(nuovo), "nome": nuovo.name,
                        "messaggio": T("Salvato come «{n}»: l'originale resta com'era", n=nuovo.name)}
            tmp = Path(p + ".salvataggio")
            tmp.write_bytes(dati)
            tmp.replace(p)
        except OSError as e:
            return {"ok": False, "percorso": p, "messaggio": T("Non riesco a salvare: {e}", e=str(e))}
        a.modificato = False
        return {"ok": True, "percorso": p}

    # ── testo ───────────────────────────────────────────────────────────────
    def formatta(self, documento, inizio: int, fine: int, cosa: str, valore="") -> dict:
        """Applica un formato alla selezione (o al paragrafo): b, i, u, colore, allin, elenco, titolo."""
        from PyQt6.QtGui import QColor, QFont, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextListFormat

        d = documento.textDocument() if hasattr(documento, "textDocument") else documento
        c = QTextCursor(d)
        c.setPosition(int(inizio))
        c.setPosition(int(fine), QTextCursor.MoveMode.KeepAnchor)
        stato = self.statoFormato(documento, inizio, fine)
        c.beginEditBlock()
        if cosa in ("b", "i", "u", "colore"):
            if inizio == fine:
                c.select(QTextCursor.SelectionType.WordUnderCursor)
            f = QTextCharFormat()
            if cosa == "b":
                f.setFontWeight(QFont.Weight.Normal if stato["b"] else QFont.Weight.Bold)
            elif cosa == "i":
                f.setFontItalic(not stato["i"])
            elif cosa == "u":
                f.setFontUnderline(not stato["u"])
            else:
                f.setForeground(QColor("#" + str(valore)) if valore and valore != "1F1F1F" else QColor("#1F1F1F"))
            c.mergeCharFormat(f)
        elif cosa == "allin":
            from PyQt6.QtCore import Qt

            b = QTextBlockFormat()
            b.setAlignment({"centro": Qt.AlignmentFlag.AlignHCenter, "destra": Qt.AlignmentFlag.AlignRight,
                            "giustificato": Qt.AlignmentFlag.AlignJustify}.get(str(valore), Qt.AlignmentFlag.AlignLeft))
            c.mergeBlockFormat(b)
        elif cosa == "elenco":
            lista = c.currentList()
            if lista:
                blocco = c.block()
                lista.remove(blocco)
                bf = blocco.blockFormat()
                bf.setIndent(0)
                c.setBlockFormat(bf)
            else:
                c.createList(QTextListFormat.Style.ListDisc)
        elif cosa == "titolo":
            livello = int(valore or 0)
            b = QTextBlockFormat()
            b.setHeadingLevel(livello)
            c.mergeBlockFormat(b)
            # il blocco intero prende la grandezza del titolo
            ini, fin = c.selectionStart(), c.selectionEnd()
            c.setPosition(d.findBlock(ini).position())
            ultimo = d.findBlock(fin)
            c.setPosition(ultimo.position() + max(0, ultimo.length() - 1), QTextCursor.MoveMode.KeepAnchor)
            f = QTextCharFormat()
            f.setFontPointSize({1: 26, 2: 18, 3: 14}.get(livello, 12))
            f.setFontWeight(QFont.Weight.Bold if livello else QFont.Weight.Normal)
            c.mergeCharFormat(f)
        c.endEditBlock()
        return self.statoFormato(documento, inizio, fine)

    def statoFormato(self, documento, inizio: int, fine: int) -> dict:
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QTextCursor

        d = documento.textDocument() if hasattr(documento, "textDocument") else documento
        c = QTextCursor(d)
        c.setPosition(int(fine) if int(fine) > int(inizio) else int(inizio))
        f = c.charFormat()
        b = c.block()
        al = b.blockFormat().alignment()
        allin = ("centro" if al & Qt.AlignmentFlag.AlignHCenter else "destra" if al & Qt.AlignmentFlag.AlignRight
                 else "giustificato" if al & Qt.AlignmentFlag.AlignJustify else "sinistra")
        return {"b": f.fontWeight() >= 600, "i": f.fontItalic(), "u": f.fontUnderline(), "allin": allin,
                "elenco": b.textList() is not None, "titolo": b.blockFormat().headingLevel()}

    def contaParole(self, documento) -> str:
        d = documento.textDocument() if hasattr(documento, "textDocument") else documento
        t = d.toPlainText()
        return T("{p} parole, {c} caratteri", p=len(t.split()), c=len(t))

    def segnaModificato(self, percorso: str) -> None:
        a = self._aperti.get(_percorso(percorso))
        if a:
            a.modificato = True

    # ── foglio ──────────────────────────────────────────────────────────────
    def _foglio(self, percorso: str) -> Aperto | None:
        a = self._aperti.get(_percorso(percorso))
        return a if a and a.tipo == "foglio" else None

    def mostraScheda(self, percorso: str, scheda: int) -> None:
        a = self._foglio(percorso)
        if a and self.modello:
            self.modello.mostra(a.doc, int(scheda))

    def cella(self, percorso: str, scheda: int, r: int, c: int) -> dict:
        """Cosa si vede nella barra della formula (in italiano) e il formato della cella."""
        a = self._foglio(percorso)
        if not a:
            return {}
        x = a.doc.schede[int(scheda)].cella(int(r), int(c)) or F.Cella()
        v = x.v
        if v.startswith("="):
            v = FX.in_italiano(v)
        elif F._e_numero(v):
            v = v.replace(".", ",")
        return {"testo": v, "b": x.b, "i": x.i, "sfondo": x.sfondo, "allin": x.allin, "indirizzo": F.indirizzo(int(r), int(c))}

    def metti(self, percorso: str, scheda: int, r: int, c: int, testo: str) -> None:
        a = self._foglio(percorso)
        if not a:
            return
        t = str(testo)
        if t.startswith("="):
            v = FX.in_inglese(t)
        elif t in ("VERO", "FALSO"):
            v = "TRUE" if t == "VERO" else "FALSE"
        else:
            v = F.numero_da_testo(t) or t
        a.doc.schede[int(scheda)].metti(int(r), int(c), v)
        a.modificato = True
        self.modello.aggiorna()

    def stileCella(self, percorso: str, scheda: int, r1: int, c1: int, r2: int, c2: int, cosa: str, valore="") -> None:
        a = self._foglio(percorso)
        if not a:
            return
        s = a.doc.schede[int(scheda)]
        prima = s.celle.get((int(r1), int(c1))) or F.Cella()
        for r in range(min(r1, r2), max(r1, r2) + 1):
            for c in range(min(c1, c2), max(c1, c2) + 1):
                x = s.celle.setdefault((r, c), F.Cella())
                if cosa == "b":
                    x.b = not prima.b
                elif cosa == "i":
                    x.i = not prima.i
                elif cosa == "sfondo":
                    x.sfondo = str(valore)
                elif cosa == "allin":
                    x.allin = "" if prima.allin == valore else str(valore)
                elif cosa == "cancella":
                    s.celle.pop((r, c), None)
        a.modificato = True
        self.modello.aggiorna()

    def righeColonne(self, percorso: str, scheda: int, cosa: str, dove: int) -> None:
        """Inserisce o toglie una riga o una colonna (cosa: riga+, riga-, colonna+, colonna-)."""
        a = self._foglio(percorso)
        if not a:
            return
        s = a.doc.schede[int(scheda)]
        dove = int(dove)
        nuove = {}
        for (r, c), x in s.celle.items():
            if cosa == "riga+":
                nuove[(r + 1 if r >= dove else r, c)] = x
            elif cosa == "riga-":
                if r != dove:
                    nuove[(r - 1 if r > dove else r, c)] = x
            elif cosa == "colonna+":
                nuove[(r, c + 1 if c >= dove else c)] = x
            elif cosa == "colonna-":
                if c != dove:
                    nuove[(r, c - 1 if c > dove else c)] = x
        s.celle = nuove
        a.modificato = True
        self.modello.aggiorna()

    def schede(self, percorso: str, cosa: str, indice: int = 0, nome: str = "") -> list:
        """Fogli del documento: aggiungi, rinomina, elimina; risponde i nomi."""
        a = self._foglio(percorso)
        if not a:
            return []
        sch = a.doc.schede
        if cosa == "aggiungi":
            n = len(sch) + 1
            while any(s.nome == f"{T('Foglio')}{n}" for s in sch):
                n += 1
            sch.append(F.Scheda(f"{T('Foglio')}{n}"))
            a.modificato = True
        elif cosa == "rinomina" and nome.strip():
            sch[int(indice)].nome = nome.strip()[:31]
            a.modificato = True
        elif cosa == "elimina" and len(sch) > 1:
            del sch[int(indice)]
            a.modificato = True
        return [s.nome for s in sch]

    def funzioni(self) -> list:
        return FX.FUNZIONI_ITALIANE

    def riepilogo(self, percorso: str, scheda: int, r1: int, c1: int, r2: int, c2: int) -> str:
        """Somma, media e conteggio della selezione (come nella barra in basso di Excel)."""
        a = self._foglio(percorso)
        if not a:
            return ""
        numeri = []
        for r in range(min(r1, r2), max(r1, r2) + 1):
            for c in range(min(c1, c2), max(c1, c2) + 1):
                v = FX.valore_cella(a.doc, int(scheda), r, c)
                if isinstance(v, float) and not isinstance(v, bool):
                    numeri.append(v)
        if len(numeri) < 2:
            return ""
        return T("Somma {s}   Media {m}   Numeri {n}", s=FX.testo(sum(numeri)), m=FX.testo(sum(numeri) / len(numeri)), n=len(numeri))

    # ── presentazione ───────────────────────────────────────────────────────
    def _pres(self, percorso: str) -> Aperto | None:
        a = self._aperti.get(_percorso(percorso))
        return a if a and a.tipo == "presentazione" else None

    def diapositive(self, percorso: str) -> list:
        a = self._pres(percorso)
        if not a:
            return []
        out = []
        for d in a.doc.diapositive:
            img = ""
            if d.immagine:
                mime = "jpeg" if d.estensione_immagine in ("jpg", "jpeg") else d.estensione_immagine
                img = f"data:image/{mime};base64," + base64.b64encode(d.immagine).decode()
            r, g, b = int(d.sfondo[0:2], 16), int(d.sfondo[2:4], 16), int(d.sfondo[4:6], 16)
            out.append({"titolo": d.titolo, "testo": d.testo, "sfondo": "#" + d.sfondo, "immagine": img,
                        "scuro": (r * 299 + g * 587 + b * 114) / 1000 < 128})
        return out

    def diapositiva(self, percorso: str, n: int, campo: str, valore: str) -> None:
        a = self._pres(percorso)
        if not a or not (0 <= int(n) < len(a.doc.diapositive)):
            return
        d = a.doc.diapositive[int(n)]
        if campo in ("titolo", "testo"):
            if getattr(d, campo) == valore:
                return
            setattr(d, campo, str(valore))
        elif campo == "sfondo":
            d.sfondo = str(valore).lstrip("#").upper()[:6]
        elif campo == "immagine":
            p = Path(_percorso(valore)) if valore else None
            if p and p.is_file():
                d.immagine, d.estensione_immagine = p.read_bytes(), p.suffix.lstrip(".").lower() or "png"
            else:
                d.immagine = None
        a.modificato = True

    def diapositiveCambia(self, percorso: str, cosa: str, n: int) -> int:
        """nuova, duplica, su, giu, elimina; risponde la diapositiva da mostrare."""
        a = self._pres(percorso)
        if not a:
            return 0
        lista, n = a.doc.diapositive, int(n)
        if cosa == "nuova":
            lista.insert(n + 1, F.Diapositiva(sfondo=lista[n].sfondo if lista else "FFFFFF"))
            n += 1
        elif cosa == "duplica":
            d = lista[n]
            lista.insert(n + 1, F.Diapositiva(d.titolo, d.testo, d.sfondo, d.immagine, d.estensione_immagine))
            n += 1
        elif cosa == "su" and n > 0:
            lista[n - 1], lista[n] = lista[n], lista[n - 1]
            n -= 1
        elif cosa == "giu" and n < len(lista) - 1:
            lista[n + 1], lista[n] = lista[n], lista[n + 1]
            n += 1
        elif cosa == "elimina":
            if len(lista) > 1:
                del lista[n]
            n = min(n, len(lista) - 1)
        a.modificato = True
        return n

    def coloriSfondo(self) -> list:
        return ["#" + c for c in COLORI_SFONDO]

    def coloriTesto(self) -> list:
        return COLORI_TESTO

    def coloriCella(self) -> list:
        return COLORI_CELLA

    # ── PDF e stampa ────────────────────────────────────────────────────────
    def esportaPdf(self, percorso: str, documento_testo=None, stampa: bool = False) -> dict:
        p = _percorso(percorso)
        a = self._aperti.get(p)
        if a is None:
            return {"ok": False}
        if stampa:
            dest = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / f"solidos-stampa-{os.getpid()}.pdf"
        else:
            dest = libero(a.nome.rsplit(".", 1)[0] + ".pdf", Path(p).parent if os.access(Path(p).parent, os.W_OK) else cartella())
        try:
            from ..documenti import pdf

            if a.tipo == "testo":
                d = documento_testo.textDocument() if hasattr(documento_testo, "textDocument") else documento_testo
                pdf.testo(d, str(dest))
            elif a.tipo == "foglio":
                pdf.foglio(a.doc, str(dest))
            elif a.tipo == "presentazione":
                pdf.presentazione(a.doc, str(dest))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "messaggio": T("PDF non creato: {e}", e=str(e)[:160])}
        if stampa:
            return self.stampa(str(dest))
        self._ricorda(str(dest))
        return {"ok": True, "percorso": str(dest), "messaggio": T("Creato «{n}»", n=dest.name)}

    def stampa(self, percorso: str) -> dict:
        from ..sistema import esegui

        try:
            ok = esegui(["lp", _percorso(percorso)]).returncode == 0
        except Exception:  # noqa: BLE001
            ok = False
        return {"ok": ok, "messaggio": T("Inviato alla stampante") if ok else T("Nessuna stampante disponibile")}


# ── testo: dal modello al testo ricco di Qt e ritorno ─────────────────────────
def _e(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def html_da_testo(doc: F.DocTesto) -> str:
    righe = []
    in_elenco = False
    for p in doc.paragrafi:
        if p.elenco and not in_elenco:
            righe.append("<ul>")
            in_elenco = True
        elif not p.elenco and in_elenco:
            righe.append("</ul>")
            in_elenco = False
        tag = "li" if p.elenco else {1: "h1", 2: "h2", 3: "h3"}.get(p.titolo, "p")
        allin = {"centro": "center", "destra": "right", "giustificato": "justify"}.get(p.allin, "left")
        pezzi = []
        for z in p.pezzi:
            stile = []
            if z.b:
                stile.append("font-weight:700")
            if z.i:
                stile.append("font-style:italic")
            if z.u:
                stile.append("text-decoration:underline")
            if z.colore:
                stile.append(f"color:#{z.colore}")
            if z.dim and not p.titolo:
                stile.append(f"font-size:{z.dim:g}pt")
            t = _e(z.testo).replace("\n", "<br/>")
            pezzi.append(f'<span style="{";".join(stile)}">{t}</span>' if stile else t)
        righe.append(f'<{tag} align="{allin}" style="white-space:pre-wrap">{"".join(pezzi) or "<br/>"}</{tag}>')
    if in_elenco:
        righe.append("</ul>")
    return ('<html><body style="font-family:Inter,\'Noto Sans\',sans-serif;font-size:12pt">'
            '<style>h1{font-size:26pt} h2{font-size:18pt} h3{font-size:14pt} p,li{margin-top:0;margin-bottom:6px}</style>'
            + "".join(righe) + "</body></html>")


def testo_da_documento(d, completo: bool = True) -> F.DocTesto:
    """Da QTextDocument (quello che si vede nell'editor) al modello da salvare."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QTextFormat

    doc = F.DocTesto(completo=completo)
    b = d.begin()
    while b.isValid():
        bf = b.blockFormat()
        al = bf.alignment()
        livello = bf.headingLevel()
        par = F.Paragrafo(allin="centro" if al & Qt.AlignmentFlag.AlignHCenter else "destra" if al & Qt.AlignmentFlag.AlignRight
                          else "giustificato" if al & Qt.AlignmentFlag.AlignJustify else "sinistra",
                          elenco=b.textList() is not None, titolo=min(3, livello) if livello else 0)
        testo = b.text().replace(" ", "\n")
        for r in b.textFormats():
            f = r.format
            pezzo = testo[r.start:r.start + r.length]
            if not pezzo:
                continue
            colore = ""
            if f.hasProperty(QTextFormat.Property.ForegroundBrush):
                c = f.foreground().color().name()[1:].upper()
                colore = "" if c in ("000000", "1F1F1F") else c
            par.pezzi.append(F.Pezzo(pezzo, b=f.fontWeight() >= 600 and not par.titolo, i=f.fontItalic(), u=f.fontUnderline(),
                                     dim=0 if par.titolo else (f.fontPointSize() if f.fontPointSize() and abs(f.fontPointSize() - 12) > 0.1 else 0),
                                     colore=colore))
        doc.paragrafi.append(par)
        b = b.next()
    if not doc.paragrafi:
        doc.paragrafi.append(F.Paragrafo())
    return doc


def _quando(t: float) -> str:
    from datetime import datetime

    d = datetime.fromtimestamp(t)
    oggi = datetime.now().date()
    if d.date() == oggi:
        return T("Oggi") + " " + d.strftime("%H:%M")
    if (oggi - d.date()).days == 1:
        return T("Ieri")
    return d.strftime("%d/%m/%Y")


def main() -> int:
    from ..qmlapp import esegui_app
    from ..documenti.modello import ModelloFoglio

    def contesto(app):
        b = BackendDocumenti()
        b.modello = ModelloFoglio()
        return {"ponte": crea_ponte(b), "modelloFoglio": b.modello}

    return esegui_app("documenti", "Documenti/Main.qml", contesto)


if __name__ == "__main__":
    sys.exit(main())
