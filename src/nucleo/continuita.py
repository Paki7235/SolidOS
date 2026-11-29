"""Continuità tra PC e telefono (come l'ecosistema Apple), attraverso il Solid ID.

Ogni dispositivo scrive nella tabella «attivita» quello che passa all'altro:
- «link»: una pagina da continuare (dal telefono: Condividi › Continua sul PC);
- «testo»: un testo da incollare (finisce negli appunti);
- «chiamata»: il telefono squilla (il PC lo dice, con chi chiama);
- «chiama»: il PC chiede al telefono di chiamare un numero (da Contatti sul PC).
Il PC le legge ogni pochi secondi (servizio del Solid ID) e le mostra come notifiche con il
pulsante per aprirle. Le righe sono visibili solo al proprietario.
"""
from __future__ import annotations

import subprocess
import threading
import time
from urllib.parse import quote

from . import branding
from .i18n import T
from .sistema import avvia, config_utente, leggi_json, scrivi_json

TABELLA = "attivita"


def _stato_file():
    return config_utente("continuita.json")


def _mio() -> str:
    from . import solidid

    return solidid.sessione().get("dispositivo_id", "") or ""


def invia(tipo: str, titolo: str, dati: dict | None = None, per: str | None = None) -> dict:
    """Manda un'attività agli altri dispositivi (o a uno solo, «per»)."""
    from . import solidid

    if not solidid.collegato():
        return {"ok": False, "messaggio": T("Accedi al Solid ID")}
    riga = {"da": _mio(), "tipo": tipo, "titolo": str(titolo)[:200], "dati": dati or {}}
    if per:
        riga["per"] = per
    try:
        solidid.rest("POST", TABELLA, riga, rappresenta=False)
    except solidid.ErroreSolidID as e:
        return {"ok": False, "messaggio": str(e)}
    return {"ok": True}


def chiama_dal_telefono(numero: str, nome: str = "") -> bool:
    """Contatti sul PC › chiama: se c'è un telefono con lo stesso Solid ID, chiama lui."""
    from . import solidid

    try:
        telefoni = [d for d in solidid.dispositivi() if d.get("tipo") == "telefono"]
    except Exception:  # noqa: BLE001
        telefoni = []
    if not telefoni:
        return False
    r = invia("chiama", nome or numero, {"numero": numero}, per=telefoni[0]["id"])
    if r.get("ok"):
        _notifica(T("Chiamata dal telefono"), T("Il telefono sta per chiamare {n}", n=nome or numero), [])
    return bool(r.get("ok"))


def _notifica(titolo: str, testo: str, azioni: list[tuple[str, str]]) -> str:
    comando = ["notify-send", f"--app-name={branding.nome()}", "--icon=phone-symbolic", "--expire-time=60000"]
    if azioni:
        comando.append("--wait")
    for k, t in azioni:
        comando.append(f"--action={k}={t}")
    comando += [titolo, testo]
    try:
        return subprocess.run(comando, capture_output=True, text=True, timeout=70).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _mostra(a: dict) -> None:
    tipo, titolo, dati = a.get("tipo"), a.get("titolo") or "", a.get("dati") or {}
    if tipo == "link":
        url = dati.get("url", "")
        if _notifica(T("Dal telefono"), titolo or url, [("apri", T("Apri"))]) == "apri" and url:
            avvia(["xdg-open", url])
    elif tipo == "testo":
        testo = dati.get("testo", titolo)
        try:
            subprocess.run(["wl-copy", testo], timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        _notifica(T("Dal telefono"), T("Testo copiato negli appunti: {t}", t=testo[:80]), [])
    elif tipo == "chiamata":
        _notifica(T("Chiamata sul telefono"), titolo or dati.get("numero", "") or T("Numero sconosciuto"), [])


def ricevi() -> int:
    """Un giro: legge le attività arrivate dagli altri dispositivi e le mostra."""
    from . import solidid

    if not solidid.collegato():
        return 0
    stato = leggi_json(_stato_file(), {})
    mio = _mio()
    if not stato.get("ultimo"):
        # la prima volta si parte da adesso (niente notifiche vecchie)
        stato["ultimo"] = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
        scrivi_json(_stato_file(), stato)
        return 0
    righe = solidid.rest("GET", TABELLA, filtri=f"select=*&creato=gt.{quote(stato['ultimo'])}&order=creato") or []
    nuove = 0
    for a in righe:
        stato["ultimo"] = a.get("creato") or stato["ultimo"]
        if a.get("da") == mio or (a.get("per") and a.get("per") != mio):
            continue
        threading.Thread(target=_mostra, args=(a,), daemon=True).start()
        nuove += 1
    scrivi_json(_stato_file(), stato)
    return nuove


def main() -> int:
    """«python3 -m nucleo.continuita manda <indirizzo>»: manda una pagina al telefono."""
    import sys

    if len(sys.argv) >= 3 and sys.argv[1] == "manda":
        url = sys.argv[2]
        r = invia("link", sys.argv[3] if len(sys.argv) > 3 else url, {"url": url})
        print(r.get("messaggio") or T("Mandato al telefono"))
        return 0 if r.get("ok") else 1
    print("Uso: python3 -m nucleo.continuita manda <indirizzo> [titolo]")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
