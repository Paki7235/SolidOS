"""Esporta in PDF (anche per stampare): testo, foglio e presentazione, disegnati da SolidOS."""

from __future__ import annotations

from PyQt6.QtCore import QMarginsF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen

from . import formati as F
from . import formule as FX


def _scrittore(percorso: str, orizzontale: bool = False) -> QPdfWriter:
    w = QPdfWriter(percorso)
    w.setResolution(150)
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4),
                                QPageLayout.Orientation.Landscape if orizzontale else QPageLayout.Orientation.Portrait,
                                QMarginsF(18, 18, 18, 18), QPageLayout.Unit.Millimeter))
    w.setCreator("SolidOS Documenti")
    return w


def testo(documento, percorso: str) -> None:
    """Il testo così come si vede (titoli, grassetti, colori, elenchi), in pagine A4."""
    copia = documento.clone()
    w = _scrittore(percorso)
    copia.print(w)


def foglio(doc: F.DocFoglio, percorso: str) -> None:
    """Ogni scheda: la tabella con le celle usate, su più pagine se serve."""
    w = _scrittore(percorso, orizzontale=True)
    p = QPainter(w)
    area = w.pageLayout().paintRectPixels(w.resolution())
    larghezza, altezza = area.width(), area.height()
    font = QFont("Inter", 11)
    p.setFont(font)
    alto_riga = 44
    prima = True
    for k, s in enumerate(doc.schede):
        if not s.celle:
            continue
        righe, colonne = s.righe, s.colonne
        # larghezza delle colonne dal testo più lungo (con un minimo e un massimo)
        metriche = p.fontMetrics()
        larghe = []
        for c in range(colonne):
            m = max([metriche.horizontalAdvance(FX.testo(FX.valore_cella(doc, k, r, c)) if s.valore(r, c) else "") for r in range(righe)] + [90])
            larghe.append(min(520, m + 24))
        # colonne che stanno in una pagina, poi le righe
        gruppi, attuale, somma = [], [], 0
        for c, lw in enumerate(larghe):
            if attuale and somma + lw > larghezza:
                gruppi.append(attuale)
                attuale, somma = [], 0
            attuale.append(c)
            somma += lw
        gruppi.append(attuale)
        per_pagina = max(1, int((altezza - 60) // alto_riga))
        for gruppo in gruppi:
            for inizio in range(0, righe, per_pagina):
                if not prima:
                    w.newPage()
                prima = False
                p.setPen(QColor("#6B7280"))
                p.drawText(QRectF(0, 0, larghezza, 40), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, s.nome)
                y = 50
                for r in range(inizio, min(righe, inizio + per_pagina)):
                    x = 0
                    for c in gruppo:
                        cella = s.cella(r, c)
                        rett = QRectF(x, y, larghe[c], alto_riga)
                        if cella and cella.sfondo:
                            colore = cella.sfondo[2:] if len(cella.sfondo) == 8 else cella.sfondo
                            p.fillRect(rett, QColor("#" + colore))
                        p.setPen(QPen(QColor("#D1D5DB"), 1))
                        p.drawRect(rett)
                        if cella and cella.v:
                            v = FX.valore_cella(doc, k, r, c)
                            f = QFont(font)
                            f.setBold(cella.b)
                            f.setItalic(cella.i)
                            p.setFont(f)
                            p.setPen(QColor("#111827"))
                            allin = {"centro": Qt.AlignmentFlag.AlignHCenter, "destra": Qt.AlignmentFlag.AlignRight,
                                     "sinistra": Qt.AlignmentFlag.AlignLeft}.get(cella.allin) or (
                                Qt.AlignmentFlag.AlignRight if isinstance(v, float) and not isinstance(v, bool) else Qt.AlignmentFlag.AlignLeft)
                            p.drawText(rett.adjusted(8, 0, -8, 0), allin | Qt.AlignmentFlag.AlignVCenter, FX.testo(v))
                            p.setFont(font)
                        x += larghe[c]
                    y += alto_riga
    if prima:
        p.drawText(QRectF(0, 0, larghezza, 40), Qt.AlignmentFlag.AlignLeft, "")
    p.end()


def presentazione(doc: F.DocPresentazione, percorso: str) -> None:
    """Una diapositiva per pagina, in orizzontale, come si vede nell'editor."""
    w = QPdfWriter(percorso)
    w.setResolution(150)
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape,
                                QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
    w.setCreator("SolidOS Documenti")
    p = QPainter(w)
    area = w.pageLayout().paintRectPixels(w.resolution())
    pw, ph = area.width(), area.height()
    # diapositive 4:3 centrate nella pagina
    lato = min(pw / 4, ph / 3)
    sw, sh = lato * 4, lato * 3
    ox, oy = (pw - sw) / 2, (ph - sh) / 2
    for k, d in enumerate(doc.diapositive):
        if k:
            w.newPage()
        p.fillRect(QRectF(0, 0, pw, ph), QColor("#" + d.sfondo))
        r, g, b = int(d.sfondo[0:2], 16), int(d.sfondo[2:4], 16), int(d.sfondo[4:6], 16)
        col = QColor("#FFFFFF" if (r * 299 + g * 587 + b * 114) / 1000 < 128 else "#1F1F1F")
        p.setPen(col)
        titolo = QFont("Inter")
        titolo.setPixelSize(int(sh * 0.08))
        titolo.setBold(True)
        p.setFont(titolo)
        p.drawText(QRectF(ox + sw * 0.06, oy + sh * 0.05, sw * 0.88, sh * 0.17), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, d.titolo)
        con_img = d.immagine is not None
        corpo = QFont("Inter")
        corpo.setPixelSize(int(sh * 0.045))
        p.setFont(corpo)
        if d.testo.strip():
            righe = "\n".join(("•  " + x) if x.strip() else "" for x in d.testo.split("\n"))
            p.drawText(QRectF(ox + sw * 0.06, oy + sh * 0.25, sw * (0.42 if con_img else 0.88), sh * 0.68),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, righe)
        if con_img:
            img = QImage.fromData(d.immagine)
            if not img.isNull():
                zona = QRectF(ox + sw * (0.52 if d.testo.strip() else 0.17), oy + sh * 0.25, sw * (0.42 if d.testo.strip() else 0.66), sh * 0.66)
                s = min(zona.width() / img.width(), zona.height() / img.height())
                iw, ih = img.width() * s, img.height() * s
                p.drawImage(QRectF(zona.x() + (zona.width() - iw) / 2, zona.y() + (zona.height() - ih) / 2, iw, ih), img)
    p.end()
