"""La griglia del Foglio per QML (TableView): una scheda del documento, con i valori calcolati
dalle formule e il formato di ogni cella. Righe e colonne crescono con quello che c'è scritto
(sempre almeno 60 righe e 20 colonne, e un po' di spazio vuoto in più)."""

from __future__ import annotations

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt, pyqtSlot

from . import formati as F
from . import formule as FX

RUOLI = {"testo": Qt.ItemDataRole.UserRole + 1, "grassetto": Qt.ItemDataRole.UserRole + 2, "corsivo": Qt.ItemDataRole.UserRole + 3,
         "sfondo": Qt.ItemDataRole.UserRole + 4, "allin": Qt.ItemDataRole.UserRole + 5, "numero": Qt.ItemDataRole.UserRole + 6,
         "errore": Qt.ItemDataRole.UserRole + 7}


class ModelloFoglio(QAbstractTableModel):
    def __init__(self) -> None:
        super().__init__()
        self.doc: F.DocFoglio | None = None
        self.scheda = 0
        self._righe, self._colonne = 60, 20
        self._cache: dict[tuple[int, int], object] = {}

    # dimensioni
    def _misura(self) -> tuple[int, int]:
        if not self.doc:
            return 60, 20
        s = self.doc.schede[self.scheda]
        return max(60, s.righe + 30), max(20, s.colonne + 6)

    def mostra(self, doc: F.DocFoglio, scheda: int) -> None:
        self.beginResetModel()
        self.doc, self.scheda = doc, max(0, min(scheda, len(doc.schede) - 1))
        self._righe, self._colonne = self._misura()
        self._cache.clear()
        self.endResetModel()

    @pyqtSlot()
    def aggiorna(self) -> None:
        """Dopo una modifica: i valori (le formule dipendono da altre celle) si ricalcolano tutti."""
        righe, colonne = self._misura()
        if (righe, colonne) != (self._righe, self._colonne):
            self.beginResetModel()
            self._righe, self._colonne = righe, colonne
            self._cache.clear()
            self.endResetModel()
            return
        self._cache.clear()
        self.dataChanged.emit(self.index(0, 0), self.index(self._righe - 1, self._colonne - 1))

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else self._righe

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else self._colonne

    def roleNames(self) -> dict:
        nomi = {v: k.encode() for k, v in RUOLI.items()}
        nomi[Qt.ItemDataRole.DisplayRole] = b"display"          # per le intestazioni (A, B, C… e 1, 2, 3…)
        return nomi

    def _valore(self, r: int, c: int):
        if (r, c) not in self._cache:
            self._cache[(r, c)] = FX.valore_cella(self.doc, self.scheda, r, c)
        return self._cache[(r, c)]

    def data(self, indice: QModelIndex, ruolo: int = Qt.ItemDataRole.DisplayRole):
        if not self.doc or not indice.isValid():
            return None
        r, c = indice.row(), indice.column()
        cella = self.doc.schede[self.scheda].cella(r, c)
        if ruolo in (RUOLI["testo"], Qt.ItemDataRole.DisplayRole):
            if not cella or not cella.v:
                return ""
            return FX.testo(self._valore(r, c))
        if cella is None:
            return {RUOLI["grassetto"]: False, RUOLI["corsivo"]: False, RUOLI["sfondo"]: "", RUOLI["allin"]: "",
                    RUOLI["numero"]: False, RUOLI["errore"]: False}.get(ruolo)
        if ruolo == RUOLI["grassetto"]:
            return cella.b
        if ruolo == RUOLI["corsivo"]:
            return cella.i
        if ruolo == RUOLI["sfondo"]:
            s = cella.sfondo
            return "#" + (s[2:] if len(s) == 8 else s) if s else ""
        if ruolo == RUOLI["allin"]:
            return cella.allin
        if ruolo == RUOLI["numero"]:
            v = self._valore(r, c)
            return isinstance(v, float) and not isinstance(v, bool)
        if ruolo == RUOLI["errore"]:
            return isinstance(self._valore(r, c), FX.Errore)
        return None

    def headerData(self, sezione: int, orientamento, ruolo=Qt.ItemDataRole.DisplayRole):
        if ruolo != Qt.ItemDataRole.DisplayRole:
            return None
        return F.nome_colonna(sezione) if orientamento == Qt.Orientation.Horizontal else str(sezione + 1)
