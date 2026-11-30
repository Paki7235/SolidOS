"""I formati dei documenti, letti e scritti da SolidOS senza app esterne (stessa logica del
telefono: SolidOS-Android, Formati.kt).

Testo: .docx .docm .dotx (Word), .odt (LibreOffice), .rtf, .txt, .md, .doc (Word vecchio).
Foglio: .xlsx .xlsm .xltx (Excel), .ods, .csv, .tsv, .xls (Excel vecchio).
Presentazione: .pptx .pptm .ppsx .potx (PowerPoint), .odp, .ppt .pps (PowerPoint vecchio).
I file nuovi e quelli modificati si salvano nei formati di Office (.docx .xlsx .pptx), che si
aprono ovunque; .txt .csv .tsv restano come sono.

Per i formati vecchi (binari) servono: antiword o catdoc (.doc), python3-xlrd (.xls),
python3-olefile (.ppt). Se mancano, si dice che quel file non si può aprire.
"""

from __future__ import annotations

import io
import re
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass, field
from xml.parsers import expat

TESTO = {"docx", "docm", "dotx", "dotm", "doc", "dot", "odt", "ott", "rtf", "txt", "md"}
FOGLIO = {"xlsx", "xlsm", "xltx", "xltm", "xls", "xlt", "ods", "ots", "csv", "tsv"}
PRESENTAZIONE = {"pptx", "pptm", "ppsx", "ppsm", "potx", "potm", "ppt", "pps", "pot", "odp", "otp"}
APPLE = {"pages", "numbers", "key"}


def estensione(nome: str) -> str:
    return nome.rsplit(".", 1)[-1].lower() if "." in nome else ""


def tipo(nome: str) -> str:
    e = estensione(nome)
    if e in TESTO:
        return "testo"
    if e in FOGLIO:
        return "foglio"
    if e in PRESENTAZIONE:
        return "presentazione"
    if e == "pdf":
        return "pdf"
    if e in APPLE:
        return "apple"
    return "altro"


def salvataggio(nome: str) -> str | None:
    """Il formato in cui si salva un file di quel tipo (None: resta il suo)."""
    e = estensione(nome)
    if e in {"docx", "txt", "md", "xlsx", "csv", "tsv", "pptx"}:
        return None
    return {"testo": "docx", "foglio": "xlsx", "presentazione": "pptx"}.get(tipo(nome))


# ── zip e xml ────────────────────────────────────────────────────────────────
def leggi_zip(dati: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(dati)) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}


def scrivi_zip(parti: list[tuple[str, bytes | str]]) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, dati in parti:
            z.writestr(nome, dati.encode("utf-8") if isinstance(dati, str) else dati)
    return b.getvalue()


def xml(dati: bytes | None, inizio=None, testo=None, fine=None) -> None:
    """Scorre un XML elemento per elemento (nomi con il prefisso, es. «w:p»)."""
    if not dati:
        return
    p = expat.ParserCreate()
    p.buffer_text = True
    if inizio:
        p.StartElementHandler = inizio
    if testo:
        p.CharacterDataHandler = testo
    if fine:
        p.EndElementHandler = fine
    p.Parse(dati, True)


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _normalizza(percorso: str) -> str:
    out: list[str] = []
    for x in percorso.split("/"):
        if x == "..":
            if out:
                out.pop()
        elif x not in (".", ""):
            out.append(x)
    return "/".join(out)


def _relazioni(zip_: dict, file: str) -> dict[str, str]:
    cartella = file.rsplit("/", 1)[0] if "/" in file else ""
    rels = f"{cartella}/_rels/{file.rsplit('/', 1)[-1]}.rels".lstrip("/")
    m: dict[str, str] = {}

    def ini(n, a):
        if n == "Relationship" and a.get("Target"):
            t = a["Target"]
            m[a.get("Id", "")] = t[1:] if t.startswith("/") else _normalizza(f"{cartella}/{t}" if cartella else t)
    xml(zip_.get(rels), ini)
    return m


# ═════════════════════════════ TESTO ══════════════════════════════════════
@dataclass
class Pezzo:
    testo: str
    b: bool = False
    i: bool = False
    u: bool = False
    dim: float = 0
    colore: str = ""          # «RRGGBB» o vuoto


@dataclass
class Paragrafo:
    pezzi: list = field(default_factory=list)
    allin: str = "sinistra"   # sinistra | centro | destra | giustificato
    elenco: bool = False
    titolo: int = 0           # 0 testo, 1 titolo, 2 titolo 1, 3 titolo 2

    @property
    def testo(self) -> str:
        return "".join(p.testo for p in self.pezzi)


@dataclass
class DocTesto:
    paragrafi: list = field(default_factory=list)
    completo: bool = True     # False: c'erano parti (immagini, tabelle…) che qui non si vedono


class Testo:
    @staticmethod
    def leggi(nome: str, dati: bytes) -> DocTesto:
        e = estensione(nome)
        if e in ("docx", "docm", "dotx", "dotm"):
            return Testo._docx(dati)
        if e in ("odt", "ott"):
            return Testo._odt(dati)
        if e == "rtf" or dati[:5] == b"{\\rtf":
            return Testo._rtf(dati)
        if e in ("doc", "dot"):
            return Testo._doc_vecchio(dati)
        t = dati.decode("utf-8", "replace").replace("\r\n", "\n")
        return DocTesto([Paragrafo([Pezzo(r)] if r else []) for r in t.split("\n")])

    @staticmethod
    def _docx(dati: bytes) -> DocTesto:
        z = leggi_zip(dati)
        doc = DocTesto()
        s = {"par": None, "pezzo": None, "inT": False, "inRPr": False, "inPPr": False}

        def ini(n, a):
            par, pezzo = s["par"], s["pezzo"]
            if n == "w:p":
                s["par"], s["inPPr"] = Paragrafo(), False
            elif n == "w:pPr":
                s["inPPr"] = True
            elif n == "w:pStyle" and s["inPPr"] and par:
                v = (a.get("w:val") or "").lower()
                if v in ("title", "titolo"):
                    par.titolo = 1
                elif v.startswith("heading") or v.startswith("titolo"):
                    cifre = "".join(c for c in v if c.isdigit())
                    par.titolo = min(3, max(1, int(cifre or 1)) + 1)      # Titolo 1 → 2, Titolo 2 e oltre → 3
                if "list" in v:
                    par.elenco = True
            elif n == "w:jc" and s["inPPr"] and par:
                par.allin = {"center": "centro", "right": "destra", "end": "destra", "both": "giustificato",
                             "distribute": "giustificato"}.get(a.get("w:val"), "sinistra")
            elif n == "w:numPr" and s["inPPr"] and par:
                par.elenco = True
            elif n == "w:r":
                s["pezzo"] = Pezzo("")
            elif n == "w:rPr":
                s["inRPr"] = not s["inPPr"]
            elif s["inRPr"] and pezzo is not None:
                if n == "w:b":
                    pezzo.b = a.get("w:val") not in ("0", "false")
                elif n == "w:i":
                    pezzo.i = a.get("w:val") not in ("0", "false")
                elif n == "w:u":
                    pezzo.u = a.get("w:val") != "none"
                elif n == "w:sz":
                    try:
                        pezzo.dim = float(a.get("w:val", "0")) / 2
                    except ValueError:
                        pass
                elif n == "w:color" and len(a.get("w:val", "")) == 6 and a.get("w:val") != "auto":
                    pezzo.colore = a["w:val"].upper()
            if n == "w:t":
                s["inT"] = True
            elif n == "w:tab" and not s["inPPr"] and s["pezzo"] is not None:
                s["pezzo"].testo += "\t"
            elif n in ("w:br", "w:cr") and s["pezzo"] is not None:
                s["pezzo"].testo += "\n"
            elif n in ("w:drawing", "w:pict", "w:object", "w:tbl", "w:footnoteReference", "w:fldSimple"):
                doc.completo = False

        def txt(t):
            if s["inT"] and s["pezzo"] is not None:
                s["pezzo"].testo += t

        def fin(n):
            if n == "w:t":
                s["inT"] = False
            elif n == "w:rPr":
                s["inRPr"] = False
            elif n == "w:pPr":
                s["inPPr"] = False
            elif n == "w:r":
                if s["pezzo"] and s["pezzo"].testo and s["par"] is not None:
                    s["par"].pezzi.append(s["pezzo"])
                s["pezzo"] = None
            elif n == "w:p":
                if s["par"] is not None:
                    doc.paragrafi.append(s["par"])
                s["par"] = None
        xml(z.get("word/document.xml"), ini, txt, fin)
        if not doc.paragrafi:
            doc.paragrafi.append(Paragrafo())
        return doc

    @staticmethod
    def scrivi_docx(doc: DocTesto) -> bytes:
        corpo = []
        for p in doc.paragrafi:
            corpo.append("<w:p><w:pPr>")
            if p.titolo > 0:
                corpo.append(f'<w:pStyle w:val="{"Title" if p.titolo == 1 else "Heading" + str(p.titolo - 1)}"/>')
            if p.elenco:
                corpo.append('<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>')
            jc = {"centro": "center", "destra": "right", "giustificato": "both"}.get(p.allin)
            if jc:
                corpo.append(f'<w:jc w:val="{jc}"/>')
            corpo.append("</w:pPr>")
            for z in p.pezzi:
                corpo.append("<w:r><w:rPr>")
                if z.b:
                    corpo.append("<w:b/>")
                if z.i:
                    corpo.append("<w:i/>")
                if z.u:
                    corpo.append('<w:u w:val="single"/>')
                if z.colore:
                    corpo.append(f'<w:color w:val="{z.colore}"/>')
                if z.dim > 0:
                    corpo.append(f'<w:sz w:val="{int(z.dim * 2)}"/>')
                corpo.append("</w:rPr>")
                for k, riga in enumerate(z.testo.split("\n")):
                    if k:
                        corpo.append("<w:br/>")
                    for j, pezzo in enumerate(riga.split("\t")):
                        if j:
                            corpo.append("<w:tab/>")
                        if pezzo:
                            corpo.append(f'<w:t xml:space="preserve">{esc(pezzo)}</w:t>')
                corpo.append("</w:r>")
            corpo.append("</w:p>")
        w = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
             'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
        testa = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        documento = (f'{testa}<w:document {w}><w:body>{"".join(corpo)}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                     '<w:pgMar w:top="1418" w:right="1134" w:bottom="1134" w:left="1134" w:header="709" w:footer="709" w:gutter="0"/>'
                     '</w:sectPr></w:body></w:document>')

        def stile(ident, nome, dim, grassetto):
            return (f'<w:style w:type="paragraph" w:styleId="{ident}"><w:name w:val="{nome}"/><w:basedOn w:val="Normal"/>'
                    '<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="120"/></w:pPr>'
                    f'<w:rPr>{"<w:b/>" if grassetto else ""}<w:sz w:val="{dim}"/></w:rPr></w:style>')
        stili = (f'{testa}<w:styles {w}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
                 '<w:sz w:val="24"/><w:lang w:val="it-IT"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/>'
                 '</w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
                 + stile("Title", "Title", 52, True) + stile("Heading1", "heading 1", 36, True) + stile("Heading2", "heading 2", 28, True)
                 + '<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/><w:basedOn w:val="Normal"/>'
                 '<w:pPr><w:ind w:left="720"/></w:pPr></w:style></w:styles>')
        numerazione = (f'{testa}<w:numbering {w}><w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>'
                       '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/>'
                       '<w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>')
        tipi = (f'{testa}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" '
                'ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/></Types>')
        rels = (f'{testa}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        doc_rels = (f'{testa}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/></Relationships>')
        return scrivi_zip([("[Content_Types].xml", tipi), ("_rels/.rels", rels), ("word/document.xml", documento),
                           ("word/_rels/document.xml.rels", doc_rels), ("word/styles.xml", stili), ("word/numbering.xml", numerazione)])

    @staticmethod
    def scrivi_txt(doc: DocTesto) -> bytes:
        return "\n".join(p.testo for p in doc.paragrafi).encode("utf-8")

    @staticmethod
    def _odt(dati: bytes) -> DocTesto:
        z = leggi_zip(dati)
        stili: dict[str, tuple] = {}
        s = {"nome": ""}

        def ini_stili(n, a):
            if n == "style:style":
                s["nome"] = a.get("style:name", "")
            if n in ("style:text-properties", "style:paragraph-properties"):
                b, i, u, al = stili.get(s["nome"], (False, False, False, None))
                al2 = {"center": "centro", "end": "destra", "right": "destra", "justify": "giustificato"}.get(a.get("fo:text-align", ""), al)
                stili[s["nome"]] = (b or a.get("fo:font-weight") == "bold", i or a.get("fo:font-style") == "italic",
                                    u or a.get("style:text-underline-style", "none") != "none", al2)
        xml(z.get("styles.xml"), ini_stili)
        xml(z.get("content.xml"), ini_stili)
        doc = DocTesto()
        st = {"par": None, "elenco": 0, "pila": []}
        vuoto = (False, False, False, None)

        def ini(n, a):
            if n == "text:list":
                st["elenco"] += 1
            elif n in ("text:p", "text:h"):
                sv = stili.get(a.get("text:style-name", ""), vuoto)
                livello = int(a.get("text:outline-level", "1") or 1) if n == "text:h" else 0
                st["par"] = Paragrafo(allin=sv[3] or "sinistra", elenco=st["elenco"] > 0,
                                      titolo=min(2, max(1, livello)) + 1 if n == "text:h" else 0)
                st["pila"] = [sv]
            elif n == "text:span":
                sv = stili.get(a.get("text:style-name", ""), vuoto)
                t = st["pila"][-1] if st["pila"] else vuoto
                st["pila"].append((sv[0] or t[0], sv[1] or t[1], sv[2] or t[2], None))
            elif st["par"] is not None and n == "text:tab":
                st["par"].pezzi.append(Pezzo("\t"))
            elif st["par"] is not None and n == "text:line-break":
                st["par"].pezzi.append(Pezzo("\n"))
            elif st["par"] is not None and n == "text:s":
                st["par"].pezzi.append(Pezzo(" " * int(a.get("text:c", "1") or 1)))
            elif n in ("draw:frame", "table:table"):
                doc.completo = False

        def txt(t):
            if st["par"] is not None:
                sv = st["pila"][-1] if st["pila"] else vuoto
                st["par"].pezzi.append(Pezzo(t, sv[0], sv[1], sv[2]))

        def fin(n):
            if n == "text:list":
                st["elenco"] -= 1
            elif n == "text:span" and st["pila"]:
                st["pila"].pop()
            elif n in ("text:p", "text:h"):
                if st["par"] is not None:
                    doc.paragrafi.append(st["par"])
                st["par"] = None
        xml(z.get("content.xml"), ini, txt, fin)
        if not doc.paragrafi:
            doc.paragrafi.append(Paragrafo())
        return doc

    @staticmethod
    def _rtf(dati: bytes) -> DocTesto:
        """RTF: testo, grassetto, corsivo, sottolineato, paragrafi e lettere accentate."""
        s = dati.decode("latin-1")
        doc = DocTesto()
        par = Paragrafo()
        st = {"b": False, "i": False, "u": False, "salta": False, "uc": 1}
        pila: list[dict] = []
        da_saltare = 0
        k = 0
        da_saltare_gruppi = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "header", "footer", "listtable",
                             "listoverridetable", "rsidtbl", "generator", "themedata", "datastore", "latentstyles", "xmlnstbl"}

        def scrivi(t):
            if st["salta"] or not t:
                return
            ultimo = par.pezzi[-1] if par.pezzi else None
            if ultimo and (ultimo.b, ultimo.i, ultimo.u) == (st["b"], st["i"], st["u"]):
                ultimo.testo += t
            else:
                par.pezzi.append(Pezzo(t, st["b"], st["i"], st["u"]))
        while k < len(s):
            c = s[k]
            if c == "{":
                pila.append(dict(st))
                k += 1
            elif c == "}":
                st = pila.pop() if pila else {"b": False, "i": False, "u": False, "salta": False, "uc": 1}
                k += 1
            elif c == "\\":
                k += 1
                if k >= len(s):
                    break
                d = s[k]
                if d == "'":
                    h = s[k + 1:k + 3]
                    k += 3
                    if da_saltare > 0:
                        da_saltare -= 1
                    else:
                        try:
                            scrivi(bytes([int(h, 16)]).decode("cp1252", "replace"))
                        except ValueError:
                            pass
                elif d == "*":
                    st["salta"] = True
                    k += 1
                elif d in "\\{}":
                    scrivi(d)
                    k += 1
                elif d == "~":
                    scrivi(" ")
                    k += 1
                elif d in "\n\r":
                    if not st["salta"]:
                        doc.paragrafi.append(par)
                        par = Paragrafo()
                    k += 1
                elif d.isalpha():
                    ini = k
                    while k < len(s) and s[k].isalpha():
                        k += 1
                    parola = s[ini:k]
                    ni = k
                    if k < len(s) and (s[k] == "-" or s[k].isdigit()):
                        k += 1
                        while k < len(s) and s[k].isdigit():
                            k += 1
                    try:
                        num = int(s[ni:k])
                    except ValueError:
                        num = None
                    if k < len(s) and s[k] == " ":
                        k += 1
                    if parola in da_saltare_gruppi:
                        st["salta"] = True
                    elif parola in ("par", "line"):
                        if not st["salta"]:
                            doc.paragrafi.append(par)
                            par = Paragrafo(allin=par.allin)
                    elif parola == "pard":
                        par.allin = "sinistra"
                    elif parola in ("qc", "qr", "qj"):
                        par.allin = {"qc": "centro", "qr": "destra", "qj": "giustificato"}[parola]
                    elif parola == "tab":
                        scrivi("\t")
                    elif parola in ("b", "i"):
                        st[parola] = num != 0
                    elif parola == "ul":
                        st["u"] = num != 0
                    elif parola == "ulnone":
                        st["u"] = False
                    elif parola == "plain":
                        st["b"] = st["i"] = st["u"] = False
                    elif parola == "uc":
                        st["uc"] = num if num is not None else 1
                    elif parola == "u":
                        cp = num or 0
                        if cp < 0:
                            cp += 65536
                        scrivi(chr(cp))
                        da_saltare = st["uc"]
                    else:
                        speciali = {"bullet": "•", "emdash": "—", "endash": "–", "lquote": "‘", "rquote": "’", "ldblquote": "“", "rdblquote": "”"}
                        if parola in speciali:
                            scrivi(speciali[parola])
                else:
                    k += 1
            elif c in "\r\n":
                k += 1
            else:
                if da_saltare > 0:
                    da_saltare -= 1
                else:
                    scrivi(c)
                k += 1
        if par.pezzi:
            doc.paragrafi.append(par)
        if not doc.paragrafi:
            doc.paragrafi.append(Paragrafo())
        return doc

    @staticmethod
    def _doc_vecchio(dati: bytes) -> DocTesto:
        """Word vecchio (.doc): il testo, con antiword o catdoc."""
        with tempfile.NamedTemporaryFile(suffix=".doc") as f:
            f.write(dati)
            f.flush()
            for comando in (["antiword", "-w", "0", f.name], ["catdoc", "-w", "-d", "utf-8", f.name]):
                if shutil.which(comando[0]):
                    r = subprocess.run(comando, capture_output=True, timeout=60)
                    if r.returncode == 0:
                        righe = r.stdout.decode("utf-8", "replace").replace("\r", "").split("\n")
                        return DocTesto([Paragrafo([Pezzo(x)] if x else []) for x in righe], completo=False)
        raise ValueError("Per i file .doc di Word vecchio serve un componente che arriva con l'aggiornamento")


# ═════════════════════════════ FOGLIO ═════════════════════════════════════
@dataclass
class Cella:
    v: str = ""
    b: bool = False
    sfondo: str = ""       # «AARRGGBB» o vuoto
    i: bool = False
    allin: str = ""


class Scheda:
    def __init__(self, nome: str) -> None:
        self.nome = nome
        self.celle: dict[tuple[int, int], Cella] = {}

    def cella(self, r: int, c: int) -> Cella | None:
        return self.celle.get((r, c))

    def valore(self, r: int, c: int) -> str:
        x = self.celle.get((r, c))
        return x.v if x else ""

    def metti(self, r: int, c: int, v: str) -> None:
        x = self.celle.setdefault((r, c), Cella())
        x.v = v
        if not v and not x.b and not x.sfondo and not x.i and not x.allin:
            del self.celle[(r, c)]

    @property
    def righe(self) -> int:
        return max((r for r, _ in self.celle), default=-1) + 1

    @property
    def colonne(self) -> int:
        return max((c for _, c in self.celle), default=-1) + 1


@dataclass
class DocFoglio:
    schede: list = field(default_factory=lambda: [Scheda("Foglio1")])
    completo: bool = True


def nome_colonna(c: int) -> str:
    n, s = c + 1, ""
    while n > 0:
        m = (n - 1) % 26
        s = chr(ord("A") + m) + s
        n = (n - 1) // 26
    return s


def indirizzo(r: int, c: int) -> str:
    return nome_colonna(c) + str(r + 1)


def posizione(rif: str) -> tuple[int, int] | None:
    """«B12» → (11, 1)"""
    m = re.match(r"^\$?([A-Za-z]{1,3})\$?(\d+)$", rif.strip())
    if not m:
        return None
    c = 0
    for ch in m.group(1).upper():
        c = c * 26 + (ord(ch) - ord("A") + 1)
    return int(m.group(2)) - 1, c - 1


def numero_xml(d: float) -> str:
    return str(int(d)) if d == int(d) and abs(d) < 1e15 else repr(d)


def numero_da_testo(t: str) -> str | None:
    """«48,20» o «1.250,5» → «48.2» (il numero si conserva con il punto)."""
    s = t.strip().removesuffix("€").removeprefix("€").strip()
    if not s:
        return None
    if re.match(r"^-?\d+(\.\d+)?([eE][-+]?\d+)?$", s):
        return s
    if re.match(r"^-?\d{1,3}(\.\d{3})*(,\d+)?$", s) or re.match(r"^-?\d+,\d+$", s):
        try:
            return numero_xml(float(s.replace(".", "").replace(",", ".")))
        except ValueError:
            return None
    return None


class Foglio:
    @staticmethod
    def leggi(nome: str, dati: bytes) -> DocFoglio:
        e = estensione(nome)
        if e in ("xlsx", "xlsm", "xltx", "xltm"):
            return Foglio._xlsx(dati)
        if e in ("ods", "ots"):
            return Foglio._ods(dati)
        if e == "csv":
            return Foglio._csv(dati, nome)
        if e == "tsv":
            return Foglio._csv(dati, nome, "\t")
        return Foglio._xls(dati)

    @staticmethod
    def _xlsx(dati: bytes) -> DocFoglio:
        z = leggi_zip(dati)
        condivise: list[str] = []
        s = {"cur": None, "inT": False}

        def ini_s(n, a):
            if n == "si":
                s["cur"] = []
            if n == "t":
                s["inT"] = True
            if n == "rPh":
                s["inT"] = False

        def txt_s(t):
            if s["inT"] and s["cur"] is not None:
                s["cur"].append(t)

        def fin_s(n):
            if n == "t":
                s["inT"] = False
            if n == "si":
                condivise.append("".join(s["cur"] or []))
                s["cur"] = None
        xml(z.get("xl/sharedStrings.xml"), ini_s, txt_s, fin_s)
        # stili: grassetto, corsivo, sfondo, allineamento
        font_bi: list[tuple] = []
        riempimenti: list[str] = []
        xf: list[list] = []
        st = {"dentro": "", "fb": False, "fi": False, "fill": "", "inXfs": False}

        def ini_st(n, a):
            if n in ("fonts", "fills", "cellXfs"):
                st["dentro"], st["inXfs"] = n, n == "cellXfs"
            elif n == "font" and st["dentro"] == "fonts":
                st["fb"] = st["fi"] = False
            elif n == "b" and st["dentro"] == "fonts":
                st["fb"] = a.get("val") != "0"
            elif n == "i" and st["dentro"] == "fonts":
                st["fi"] = a.get("val") != "0"
            elif n == "fill":
                st["fill"] = ""
            elif n == "fgColor" and st["dentro"] == "fills" and len(a.get("rgb", "")) == 8:
                st["fill"] = a["rgb"].upper()
            elif n == "xf" and st["inXfs"]:
                xf.append([int(a.get("fontId", 0) or 0), int(a.get("fillId", 0) or 0), ""])
            elif n == "alignment" and st["inXfs"] and xf:
                xf[-1][2] = {"center": "centro", "right": "destra", "left": "sinistra"}.get(a.get("horizontal", ""), "")

        def fin_st(n):
            if n == "font" and st["dentro"] == "fonts":
                font_bi.append((st["fb"], st["fi"]))
            elif n == "fill":
                riempimenti.append(st["fill"])
            elif n in ("fonts", "fills", "cellXfs"):
                st["dentro"], st["inXfs"] = "", False
        xml(z.get("xl/styles.xml"), ini_st, None, fin_st)
        rel = _relazioni(z, "xl/workbook.xml")
        fogli: list[tuple[str, str]] = []
        xml(z.get("xl/workbook.xml"), lambda n, a: fogli.append((a.get("name", "Foglio"), rel.get(a.get("r:id", ""), ""))) if n == "sheet" else None)
        doc = DocFoglio([])
        for nome_f, file in fogli:
            sch = Scheda(nome_f)
            c = {"rif": "", "tipo": "", "stile": 0, "testo": [], "formula": [], "cosa": ""}

            def ini(n, a, c=c):
                if n == "c":
                    c.update(rif=a.get("r", ""), tipo=a.get("t", ""), stile=int(a.get("s", 0) or 0), testo=[], formula=[])
                elif n in ("v", "t", "f"):
                    c["cosa"] = n
                elif n in ("drawing", "mergeCell", "conditionalFormatting", "dataValidation"):
                    doc.completo = False

            def txt(t, c=c):
                if c["cosa"] in ("v", "t"):
                    c["testo"].append(t)
                elif c["cosa"] == "f":
                    c["formula"].append(t)

            def fin(n, c=c, sch=sch):
                if n in ("v", "t", "f"):
                    c["cosa"] = ""
                if n == "c":
                    pos = posizione(c["rif"])
                    if not pos:
                        return
                    testo, formula = "".join(c["testo"]), "".join(c["formula"])
                    if formula:
                        valore = "=" + formula
                    elif c["tipo"] == "s":
                        try:
                            valore = condivise[int(testo)]
                        except (ValueError, IndexError):
                            valore = ""
                    elif c["tipo"] == "b":
                        valore = "TRUE" if testo == "1" else "FALSE"
                    else:
                        valore = testo
                    x = xf[c["stile"]] if c["stile"] < len(xf) else None
                    f = font_bi[x[0]] if x and x[0] < len(font_bi) else (False, False)
                    bg = riempimenti[x[1]] if x and x[1] < len(riempimenti) else ""
                    if valore or f[0] or bg:
                        sch.celle[pos] = Cella(valore, f[0], bg, f[1], x[2] if x else "")
            xml(z.get(file), ini, txt, fin)
            doc.schede.append(sch)
        if not doc.schede:
            doc.schede.append(Scheda("Foglio1"))
        return doc

    @staticmethod
    def scrivi_xlsx(doc: DocFoglio) -> bytes:
        from .formule import calcola

        stili: list[tuple] = [((False, "", False), "")]

        def stile(c: Cella) -> int:
            k = ((c.b, c.sfondo, c.i), c.allin)
            if k in stili:
                return stili.index(k)
            stili.append(k)
            return len(stili) - 1
        parti = []
        for k, s in enumerate(doc.schede):
            x = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheetData>']
            righe: dict[int, list] = {}
            for (r, c), cella in s.celle.items():
                righe.setdefault(r, []).append((c, cella))
            for r in sorted(righe):
                x.append(f'<row r="{r + 1}">')
                for c, cella in sorted(righe[r], key=lambda t: t[0]):
                    ref, st_ = indirizzo(r, c), stile(cella)
                    sa = f' s="{st_}"' if st_ > 0 else ""
                    v = cella.v
                    if v.startswith("=") and len(v) > 1:
                        val = calcola(doc, k, v)
                        if isinstance(val, bool):
                            x.append(f'<c r="{ref}"{sa} t="b"><f>{esc(v[1:])}</f><v>{1 if val else 0}</v></c>')
                        elif isinstance(val, float):
                            x.append(f'<c r="{ref}"{sa}><f>{esc(v[1:])}</f><v>{numero_xml(val)}</v></c>')
                        else:
                            x.append(f'<c r="{ref}"{sa} t="str"><f>{esc(v[1:])}</f><v>{esc(str(val))}</v></c>')
                    elif _e_numero(v):
                        x.append(f'<c r="{ref}"{sa}><v>{v}</v></c>')
                    elif v in ("TRUE", "FALSE"):
                        x.append(f'<c r="{ref}"{sa} t="b"><v>{1 if v == "TRUE" else 0}</v></c>')
                    elif not v:
                        x.append(f'<c r="{ref}"{sa}/>')
                    else:
                        x.append(f'<c r="{ref}"{sa} t="inlineStr"><is><t xml:space="preserve">{esc(v)}</t></is></c>')
                x.append("</row>")
            x.append("</sheetData></worksheet>")
            parti.append((f"xl/worksheets/sheet{k + 1}.xml", "".join(x)))
        ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        testa = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        fonts = ('<fonts count="4"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font>'
                 '<font><i/><sz val="11"/><name val="Calibri"/></font><font><b/><i/><sz val="11"/><name val="Calibri"/></font></fonts>')
        colori = []
        for (t, _) in stili:
            if t[1] and t[1] not in colori:
                colori.append(t[1])
        fills = (f'<fills count="{2 + len(colori)}"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
                 + "".join(f'<fill><patternFill patternType="solid"><fgColor rgb="{c}"/><bgColor indexed="64"/></patternFill></fill>' for c in colori)
                 + "</fills>")
        xfs = [f'<cellXfs count="{len(stili)}">']
        for (t, al) in stili:
            font = (1 if t[0] else 0) + (2 if t[2] else 0)
            fill = 0 if not t[1] else 2 + colori.index(t[1])
            a = {"centro": "center", "destra": "right", "sinistra": "left"}.get(al)
            xfs.append(f'<xf numFmtId="0" fontId="{font}" fillId="{fill}" borderId="0" xfId="0"'
                       + (' applyFont="1"' if font else "") + (' applyFill="1"' if fill else "")
                       + (f' applyAlignment="1"><alignment horizontal="{a}"/></xf>' if a else "/>"))
        xfs.append("</cellXfs>")
        styles = (f'{testa}<styleSheet {ns}>{fonts}{fills}<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
                  '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                  + "".join(xfs) + '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        workbook = (f'{testa}<workbook {ns} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                    + "".join(f'<sheet name="{esc(s.nome[:31])}" sheetId="{k + 1}" r:id="rId{k + 1}"/>' for k, s in enumerate(doc.schede))
                    + '</sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
        n = len(doc.schede)
        wb_rels = (f'{testa}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{k + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                             f'Target="worksheets/sheet{k + 1}.xml"/>' for k in range(n))
                   + f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        tipi = (f'{testa}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" '
                'ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                + "".join(f'<Override PartName="/xl/worksheets/sheet{k + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                          for k in range(n)) + "</Types>")
        rels = (f'{testa}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        return scrivi_zip([("[Content_Types].xml", tipi), ("_rels/.rels", rels), ("xl/workbook.xml", workbook),
                           ("xl/_rels/workbook.xml.rels", wb_rels), ("xl/styles.xml", styles)] + parti)

    @staticmethod
    def _csv(dati: bytes, nome: str, sep: str | None = None) -> DocFoglio:
        t = dati.decode("utf-8", "replace").removeprefix("﻿")
        prima = t.split("\n", 1)[0]
        sep = sep or max([";", ",", "\t"], key=prima.count)
        s = Scheda(nome.rsplit(".", 1)[0][:31] or "Foglio1")
        r = c = 0
        campo: list[str] = []
        virgolette = False
        k = 0

        def chiudi():
            v = "".join(campo)
            if v:
                s.metti(r, c, numero_da_testo(v) or v)
            campo.clear()
        while k < len(t):
            ch = t[k]
            if virgolette and ch == '"' and k + 1 < len(t) and t[k + 1] == '"':
                campo.append('"')
                k += 1
            elif ch == '"':
                virgolette = not virgolette
            elif not virgolette and ch == sep:
                chiudi()
                c += 1
            elif not virgolette and ch in "\r\n":
                chiudi()
                if ch == "\r" and k + 1 < len(t) and t[k + 1] == "\n":
                    k += 1
                r += 1
                c = 0
            else:
                campo.append(ch)
            k += 1
        chiudi()
        return DocFoglio([s])

    @staticmethod
    def scrivi_csv(doc: DocFoglio, sep: str = ";") -> bytes:
        from .formule import calcola, testo as testo_valore

        s = doc.schede[0]
        righe = []
        for r in range(s.righe):
            campi = []
            for c in range(s.colonne):
                v = s.valore(r, c)
                if v.startswith("="):
                    v = testo_valore(calcola(doc, 0, v))
                if sep in v or '"' in v or "\n" in v:
                    v = '"' + v.replace('"', '""') + '"'
                campi.append(v)
            righe.append(sep.join(campi))
        return ("\r\n".join(righe) + "\r\n").encode("utf-8")

    @staticmethod
    def _ods(dati: bytes) -> DocFoglio:
        z = leggi_zip(dati)
        doc = DocFoglio([])
        st = {"s": None, "r": 0, "c": 0, "ripeti": 1, "ripeti_riga": 1, "valore": None, "formula": "", "testo": [], "inP": False}

        def ini(n, a):
            if n == "table:table":
                st["s"], st["r"] = Scheda(a.get("table:name", "Foglio")), 0
            elif n == "table:table-row":
                st["c"] = 0
                st["ripeti_riga"] = int(a.get("table:number-rows-repeated", "1") or 1)
            elif n in ("table:table-cell", "table:covered-table-cell"):
                st["ripeti"] = min(1000, int(a.get("table:number-columns-repeated", "1") or 1))
                vt = a.get("office:value-type")
                if vt in ("float", "percentage", "currency"):
                    st["valore"] = a.get("office:value")
                elif vt == "boolean":
                    st["valore"] = "TRUE" if a.get("office:boolean-value") == "true" else "FALSE"
                elif vt == "date":
                    st["valore"] = a.get("office:date-value")
                else:
                    st["valore"] = None
                f = a.get("table:formula")
                st["formula"] = Foglio._ods_formula(f) if f else ""
                st["testo"] = []
            elif n == "text:p":
                if st["testo"]:
                    st["testo"].append("\n")
                st["inP"] = True
            elif n == "text:s":
                st["testo"].append(" ")

        def txt(t):
            if st["inP"]:
                st["testo"].append(t)

        def fin(n):
            if n == "text:p":
                st["inP"] = False
            elif n in ("table:table-cell", "table:covered-table-cell"):
                v = st["formula"] or st["valore"] or "".join(st["testo"])
                if v and st["s"] is not None:
                    for i in range(st["ripeti"]):
                        st["s"].metti(st["r"], st["c"] + i, v)
                st["c"] += st["ripeti"]
            elif n == "table:table-row":
                st["r"] += 1 if st["ripeti_riga"] > 1000 else st["ripeti_riga"]
            elif n == "table:table":
                if st["s"] is not None:
                    doc.schede.append(st["s"])
                st["s"] = None
        xml(z.get("content.xml"), ini, txt, fin)
        if not doc.schede:
            doc.schede.append(Scheda("Foglio1"))
        return doc

    @staticmethod
    def _ods_formula(f: str) -> str:
        f = f.split(":=", 1)[1] if ":=" in f else f.removeprefix("=")

        def sost(m):
            foglio, a, b = m.group(1), m.group(2), m.group(4)
            return (f"'{foglio}'!" if foglio else "") + a + (f":{b}" if b else "")
        return "=" + re.sub(r"\[\$?'?([^\]'.]*)'?\.(\$?[A-Z]+\$?\d+)(:\.(\$?[A-Z]+\$?\d+))?\]", sost, f).replace(";", ",")

    @staticmethod
    def _xls(dati: bytes) -> DocFoglio:
        """Excel vecchio (.xls), con xlrd (valori; le formule arrivano già calcolate)."""
        try:
            import xlrd
        except ImportError as e:
            raise ValueError("Per i file .xls di Excel vecchio serve un componente che arriva con l'aggiornamento") from e
        wb = xlrd.open_workbook(file_contents=dati, formatting_info=False)
        doc = DocFoglio([], completo=False)
        for sh in wb.sheets():
            s = Scheda(sh.name)
            for r in range(sh.nrows):
                for c in range(sh.ncols):
                    cella = sh.cell(r, c)
                    if cella.ctype == xlrd.XL_CELL_NUMBER:
                        s.metti(r, c, numero_xml(cella.value))
                    elif cella.ctype == xlrd.XL_CELL_BOOLEAN:
                        s.metti(r, c, "TRUE" if cella.value else "FALSE")
                    elif cella.ctype == xlrd.XL_CELL_DATE:
                        s.metti(r, c, numero_xml(cella.value))
                    elif cella.ctype == xlrd.XL_CELL_TEXT and cella.value:
                        s.metti(r, c, str(cella.value))
            doc.schede.append(s)
        if not doc.schede:
            doc.schede.append(Scheda("Foglio1"))
        return doc


def _e_numero(v: str) -> bool:
    try:
        float(v)
        return bool(v) and v.strip() == v and not v.lower() in ("nan", "inf", "-inf", "infinity")
    except ValueError:
        return False


# ═══════════════════════════ PRESENTAZIONE ════════════════════════════════
@dataclass
class Diapositiva:
    titolo: str = ""
    testo: str = ""
    sfondo: str = "FFFFFF"        # «RRGGBB»
    immagine: bytes | None = None
    estensione_immagine: str = "png"


@dataclass
class DocPresentazione:
    diapositive: list = field(default_factory=lambda: [Diapositiva()])
    completo: bool = True


class Presentazione:
    @staticmethod
    def leggi(nome: str, dati: bytes) -> DocPresentazione:
        e = estensione(nome)
        if e in ("pptx", "pptm", "ppsx", "ppsm", "potx", "potm"):
            return Presentazione._pptx(dati)
        if e in ("odp", "otp"):
            return Presentazione._odp(dati)
        return Presentazione._ppt_vecchio(dati)

    @staticmethod
    def _pptx(dati: bytes) -> DocPresentazione:
        z = leggi_zip(dati)
        rel = _relazioni(z, "ppt/presentation.xml")
        ordine: list[str] = []
        xml(z.get("ppt/presentation.xml"), lambda n, a: ordine.append(rel[a["r:id"]]) if n == "p:sldId" and a.get("r:id") in rel else None)
        doc = DocPresentazione([])
        for file in ordine:
            d = Diapositiva()
            rel_s = _relazioni(z, file)
            st = {"titolo": False, "inT": False, "inBg": False, "paragrafi": [], "par": []}

            def ini(n, a, st=st, d=d, rel_s=rel_s):
                if n == "p:sp":
                    st.update(titolo=False, paragrafi=[], par=[])
                elif n == "p:ph":
                    st["titolo"] = a.get("type") in ("title", "ctrTitle")
                elif n == "a:p":
                    st["par"] = []
                elif n == "a:t":
                    st["inT"] = True
                elif n == "a:br":
                    st["par"].append("\n")
                elif n == "p:bg":
                    st["inBg"] = True
                elif n == "a:srgbClr" and st["inBg"] and len(a.get("val", "")) == 6:
                    d.sfondo = a["val"].upper()
                elif n == "a:blip" and d.immagine is None and a.get("r:embed") in rel_s:
                    f = rel_s[a["r:embed"]]
                    d.immagine = z.get(f)
                    d.estensione_immagine = estensione(f)
                elif n in ("a:tbl", "c:chart", "p:graphicFrame"):
                    doc.completo = False

            def txt(t, st=st):
                if st["inT"]:
                    st["par"].append(t)

            def fin(n, st=st, d=d):
                if n == "a:t":
                    st["inT"] = False
                elif n == "p:bg":
                    st["inBg"] = False
                elif n == "a:p":
                    st["paragrafi"].append("".join(st["par"]))
                elif n == "p:sp":
                    t = "\n".join(st["paragrafi"]).strip("\n")
                    if t.strip():
                        if st["titolo"] and not d.titolo:
                            d.titolo = t
                        else:
                            d.testo = "\n".join(x for x in (d.testo, t) if x.strip())
            xml(z.get(file), ini, txt, fin)
            doc.diapositive.append(d)
        if not doc.diapositive:
            doc.diapositive.append(Diapositiva())
        return doc

    @staticmethod
    def scrivi_pptx(doc: DocPresentazione) -> bytes:
        ns = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
              'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
        testa = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        rt = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

        def casella(ident, nome, x, y, w, h, testo, dim, grassetto, elenco, tipo_ph, colore):
            ph = f'<p:ph type="{tipo_ph}"/>' if tipo_ph else '<p:ph idx="1"/>'
            paragrafi = []
            for r in testo.split("\n"):
                ppr = ('<a:pPr marL="342900" indent="-342900"><a:buChar char="•"/></a:pPr>' if elenco and r.strip() else "<a:pPr><a:buNone/></a:pPr>")
                corsa = (f'<a:r><a:rPr lang="it-IT" sz="{dim}"{" b=\"1\"" if grassetto else ""} dirty="0"><a:solidFill><a:srgbClr val="{colore}"/></a:solidFill>'
                         f"</a:rPr><a:t>{esc(r)}</a:t></a:r>") if r else ""
                paragrafi.append(f'<a:p>{ppr}{corsa}<a:endParaRPr lang="it-IT" sz="{dim}"/></a:p>')
            return (f'<p:sp><p:nvSpPr><p:cNvPr id="{ident}" name="{nome}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr>{ph}</p:nvPr></p:nvSpPr>'
                    f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm></p:spPr><p:txBody><a:bodyPr wrap="square"><a:normAutofit/></a:bodyPr>'
                    f'<a:lstStyle/>{"".join(paragrafi)}</p:txBody></p:sp>')
        parti: list[tuple[str, bytes | str]] = []
        tipi_img: set[str] = set()
        for k, d in enumerate(doc.diapositive):
            r, g, b = int(d.sfondo[0:2], 16), int(d.sfondo[2:4], 16), int(d.sfondo[4:6], 16)
            col = "FFFFFF" if (r * 299 + g * 587 + b * 114) / 1000 < 128 else "1F1F1F"
            con_img = d.immagine is not None
            forme = casella(2, "Titolo", 457200, 274638, 8229600, 1143000, d.titolo, 4000, True, False, "title", col)
            if d.testo.strip():
                forme += casella(3, "Testo", 457200, 1600200, 4000000 if con_img else 8229600, 4525963, d.testo, 2400, False, True, None, col)
            if con_img:
                x = 1600200 if not d.testo.strip() else 4686300
                w = 5943600 if not d.testo.strip() else 4000500
                forme += ('<p:pic><p:nvPicPr><p:cNvPr id="4" name="Immagine"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
                          '<p:blipFill><a:blip r:embed="rId2"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
                          f'<p:spPr><a:xfrm><a:off x="{x}" y="1600200"/><a:ext cx="{w}" cy="4525963"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')
            parti.append((f"ppt/slides/slide{k + 1}.xml",
                          f'{testa}<p:sld {ns}><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="{d.sfondo}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
                          '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
                          f'{forme}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'))
            rels = f'<Relationship Id="rId1" Type="{rt}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            if con_img:
                e = d.estensione_immagine if d.estensione_immagine in ("png", "jpeg", "jpg", "gif") else "png"
                tipi_img.add(e)
                parti.append((f"ppt/media/immagine{k + 1}.{e}", d.immagine))
                rels += f'<Relationship Id="rId2" Type="{rt}/image" Target="../media/immagine{k + 1}.{e}"/>'
            parti.append((f"ppt/slides/_rels/slide{k + 1}.xml.rels",
                          f'{testa}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}</Relationships>'))
        n = len(doc.diapositive)
        pres = (f'{testa}<p:presentation {ns} saveSubsetFonts="1"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>'
                + "".join(f'<p:sldId id="{256 + i}" r:id="rId{i + 3}"/>' for i in range(n))
                + '</p:sldIdLst><p:sldSz cx="9144000" cy="6858000" type="screen4x3"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
        pres_rels = (f'{testa}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                     f'<Relationship Id="rId1" Type="{rt}/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
                     f'<Relationship Id="rId2" Type="{rt}/theme" Target="theme/theme1.xml"/>'
                     + "".join(f'<Relationship Id="rId{i + 3}" Type="{rt}/slide" Target="slides/slide{i + 1}.xml"/>' for i in range(n))
                     + "</Relationships>")
        vuoto = '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>'
        master = (f'{testa}<p:sldMaster {ns}>{vuoto}<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
                  'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
                  '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>')
        master_rels = (f'{testa}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       f'<Relationship Id="rId1" Type="{rt}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
                       f'<Relationship Id="rId2" Type="{rt}/theme" Target="../theme/theme1.xml"/></Relationships>')
        layout = (f'{testa}<p:sldLayout {ns} type="obj" preserve="1"><p:cSld name="Titolo e contenuto"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
                  '<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
        layout_rels = (f'{testa}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       f'<Relationship Id="rId1" Type="{rt}/slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>')

        def c(nome, v):
            return f'<a:{nome}><a:srgbClr val="{v}"/></a:{nome}>'
        font = '<a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/>'
        tre = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3
        tema = (f'{testa}<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="SolidOS"><a:themeElements><a:clrScheme name="SolidOS">'
                '<a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1><a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>'
                + c("dk2", "1F1F1F") + c("lt2", "F4F1EA") + c("accent1", "6B4EFF") + c("accent2", "3B82F6") + c("accent3", "22C55E")
                + c("accent4", "F59E0B") + c("accent5", "EF4444") + c("accent6", "14B8A6") + c("hlink", "3B82F6") + c("folHlink", "8B5CF6")
                + f'</a:clrScheme><a:fontScheme name="SolidOS"><a:majorFont>{font}</a:majorFont><a:minorFont>{font}</a:minorFont></a:fontScheme>'
                f'<a:fmtScheme name="SolidOS"><a:fillStyleLst>{tre}</a:fillStyleLst><a:lnStyleLst>'
                '<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="25400"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
                '<a:ln w="38100"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst>'
                + "<a:effectStyle><a:effectLst/></a:effectStyle>" * 3
                + f"</a:effectStyleLst><a:bgFillStyleLst>{tre}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>")
        pt = "application/vnd.openxmlformats-officedocument.presentationml"
        tipi = (f'{testa}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" '
                'ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                + "".join(f'<Default Extension="{e}" ContentType="image/{"jpeg" if e == "jpg" else e}"/>' for e in sorted(tipi_img))
                + f'<Override PartName="/ppt/presentation.xml" ContentType="{pt}.presentation.main+xml"/>'
                f'<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="{pt}.slideMaster+xml"/>'
                f'<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="{pt}.slideLayout+xml"/>'
                '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
                + "".join(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="{pt}.slide+xml"/>' for i in range(1, n + 1))
                + "</Types>")
        rels = (f'{testa}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" '
                f'Type="{rt}/officeDocument" Target="ppt/presentation.xml"/></Relationships>')
        return scrivi_zip([("[Content_Types].xml", tipi), ("_rels/.rels", rels), ("ppt/presentation.xml", pres),
                           ("ppt/_rels/presentation.xml.rels", pres_rels), ("ppt/slideMasters/slideMaster1.xml", master),
                           ("ppt/slideMasters/_rels/slideMaster1.xml.rels", master_rels), ("ppt/slideLayouts/slideLayout1.xml", layout),
                           ("ppt/slideLayouts/_rels/slideLayout1.xml.rels", layout_rels), ("ppt/theme/theme1.xml", tema)] + parti)

    @staticmethod
    def _odp(dati: bytes) -> DocPresentazione:
        z = leggi_zip(dati)
        doc = DocPresentazione([])
        st = {"d": None, "classe": "", "testo": [], "inP": False, "inFrame": False}

        def ini(n, a):
            if n == "draw:page":
                st["d"] = Diapositiva()
            elif n == "draw:frame":
                st.update(inFrame=True, classe=a.get("presentation:class", ""), testo=[])
            elif n == "draw:image" and st["d"] is not None and st["d"].immagine is None:
                h = a.get("xlink:href", "")
                if h in z:
                    st["d"].immagine, st["d"].estensione_immagine = z[h], estensione(h)
            elif n == "text:p":
                if st["testo"]:
                    st["testo"].append("\n")
                st["inP"] = True
            elif n == "text:s":
                st["testo"].append(" ")

        def txt(t):
            if st["inP"] and st["inFrame"]:
                st["testo"].append(t)

        def fin(n):
            if n == "text:p":
                st["inP"] = False
            elif n == "draw:frame":
                st["inFrame"] = False
                t = "".join(st["testo"]).strip()
                d = st["d"]
                if t and d is not None:
                    if st["classe"] == "title" and not d.titolo:
                        d.titolo = t
                    else:
                        d.testo = "\n".join(x for x in (d.testo, t) if x.strip())
            elif n == "draw:page":
                if st["d"] is not None:
                    doc.diapositive.append(st["d"])
                st["d"] = None
        xml(z.get("content.xml"), ini, txt, fin)
        if not doc.diapositive:
            doc.diapositive.append(Diapositiva())
        return doc

    @staticmethod
    def _ppt_vecchio(dati: bytes) -> DocPresentazione:
        """PowerPoint vecchio (.ppt): i testi delle diapositive, letti dai record del file."""
        try:
            import olefile
        except ImportError as e:
            raise ValueError("Per i file .ppt di PowerPoint vecchio serve un componente che arriva con l'aggiornamento") from e
        with olefile.OleFileIO(io.BytesIO(dati)) as ole:
            flusso = ole.openstream("PowerPoint Document").read()
        per_diapositiva: list[Diapositiva] = []
        elenco: list[Diapositiva] = []
        st = {"corrente": None, "tipo_testo": 1}

        def aggiungi(d, t):
            if d is None:
                return
            s = t.replace("\r", "\n").replace("\x0b", "\n").strip()
            if not s or s == "*":
                return
            if st["tipo_testo"] in (0, 6) and not d.titolo:
                d.titolo = s
            else:
                d.testo = "\n".join(x for x in (d.testo, s) if x.strip())

        def scorri(ini, fine, in_slide, in_lista):
            k = ini
            while k + 8 <= fine:
                ver_inst = flusso[k] | (flusso[k + 1] << 8)
                tipo_r = flusso[k + 2] | (flusso[k + 3] << 8)
                lung = int.from_bytes(flusso[k + 4:k + 8], "little")
                corpo, dopo = k + 8, k + 8 + lung
                if dopo > fine:
                    return
                if tipo_r == 0x03EE:
                    st["corrente"] = Diapositiva()
                    per_diapositiva.append(st["corrente"])
                    scorri(corpo, dopo, True, False)
                    st["corrente"] = None
                elif tipo_r == 0x0FF0 and (ver_inst >> 4) == 0:
                    scorri(corpo, dopo, False, True)
                elif tipo_r == 0x03F3 and in_lista:
                    elenco.append(Diapositiva())
                elif tipo_r == 0x0F9F:
                    st["tipo_testo"] = flusso[corpo]
                elif tipo_r == 0x0FA0:
                    aggiungi(st["corrente"] if in_slide else (elenco[-1] if elenco else None), flusso[corpo:dopo].decode("utf-16-le", "replace"))
                elif tipo_r == 0x0FA8:
                    aggiungi(st["corrente"] if in_slide else (elenco[-1] if elenco else None), flusso[corpo:dopo].decode("latin-1"))
                elif (ver_inst & 0xF) == 0xF:
                    scorri(corpo, dopo, in_slide, in_lista)
                k = dopo
        scorri(0, len(flusso), False, False)
        usate = elenco if any(d.titolo.strip() or d.testo.strip() for d in elenco) else [d for d in per_diapositiva if d.titolo.strip() or d.testo.strip()]
        return DocPresentazione(usate or [Diapositiva()], completo=False)


# ═══════════════════════════ FILE DI APPLE ════════════════════════════════
def anteprima_apple(dati: bytes) -> tuple[str, bytes] | None:
    """Pages, Numbers e Keynote: formato chiuso; se il file contiene l'anteprima, si mostra quella."""
    try:
        z = leggi_zip(dati)
    except zipfile.BadZipFile:
        return None
    for n in ("QuickLook/Preview.pdf", "preview.pdf", "Preview.pdf"):
        if n in z:
            return "pdf", z[n]
    for n in ("preview.jpg", "QuickLook/Thumbnail.jpg", "preview-web.jpg", "preview-micro.jpg"):
        if n in z:
            return "jpg", z[n]
    return None
