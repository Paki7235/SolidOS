// Editor di testo (Word, LibreOffice, RTF, testo): il foglio bianco al centro; in alto stile
// (Testo, Titolo, Titolo 1, Titolo 2), grassetto, corsivo, sottolineato, colore, elenco,
// allineamenti; «Altro»: Salva adesso, Esporta in PDF, Stampa, Conta le parole.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import SolidUI

Item {
    id: ed
    property var documento: null
    property bool modificato: false
    property bool caricando: true
    property var stato: ({ b: false, i: false, u: false, allin: "sinistra", elenco: false, titolo: 0 })
    readonly property bool soloTesto: !!documento && /\.(txt|md)$/i.test(documento.nome)
    signal chiudi()
    signal avviso(string testo)
    signal rinominato(var r)

    function salva(avvisa) {
        if (!documento || (!modificato && !avvisa)) return
        var r = ponte.chiama("salva", [documento.percorso, area.textDocument])
        modificato = false
        if (r.percorso && r.percorso !== documento.percorso) { documento.percorso = r.percorso; documento.nome = r.nome; rinominato(r) }
        if (r.messaggio) avviso(r.messaggio); else if (avvisa) avviso(I18n.t("Salvato"))
    }
    function aggiornaStato() { if (documento) stato = ponte.chiama("statoFormato", [area.textDocument, area.selectionStart, area.selectionEnd]) }
    function formatta(cosa, valore) {
        if (soloTesto) { avviso(I18n.t("Un file di solo testo (.txt) non tiene grassetti e colori: per usarli crea un documento di Testo")); return }
        var a = area.selectionStart, b = area.selectionEnd
        stato = ponte.chiama("formatta", [area.textDocument, a, b, cosa, valore === undefined ? "" : valore])
        area.forceActiveFocus(); area.select(a, b)
        modificato = true
    }
    onDocumentoChanged: if (documento && documento.html !== undefined) {
        caricando = true
        area.textFormat = soloTesto ? TextEdit.PlainText : TextEdit.RichText
        area.text = soloTesto ? documento.semplice : documento.html
        caricando = false; modificato = false
        area.cursorPosition = 0; area.forceActiveFocus(); aggiornaStato()
    }
    Shortcut { sequence: "Ctrl+B"; onActivated: ed.formatta("b") }
    Shortcut { sequence: "Ctrl+I"; onActivated: ed.formatta("i") }
    Shortcut { sequence: "Ctrl+U"; onActivated: ed.formatta("u") }
    Shortcut { sequence: StandardKey.Print; onActivated: ed.avviso(ponte.chiama("esportaPdf", [ed.documento.percorso, area.textDocument, true]).messaggio) }

    Rectangle { anchors.fill: parent; color: Tema.chiaro ? "#ECECEF" : "#16171B" }
    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        // barra
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 54
            color: Tema.superficie
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
                spacing: 4
                Pulsante { text: "‹ " + I18n.t("Documenti"); onClicked: ed.chiudi() }
                Text { text: ed.documento ? ed.documento.nome : ""; color: Tema.testo; font.family: Tema.font; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideMiddle; Layout.maximumWidth: 260; Layout.leftMargin: 6 }
                Item { Layout.fillWidth: true }
                Strumento { simbolo: "annulla"; suggerimento: I18n.t("Annulla") + " (Ctrl+Z)"; abilitato: area.canUndo; onPremuto: area.undo() }
                Strumento { simbolo: "rifai"; suggerimento: I18n.t("Ripeti") + " (Ctrl+Maiusc+Z)"; abilitato: area.canRedo; onPremuto: area.redo() }
                Rectangle { width: 1; height: 22; color: Tema.bordo; Layout.leftMargin: 4; Layout.rightMargin: 4 }
                Scelta {
                    visible: !ed.soloTesto
                    Layout.preferredWidth: 130
                    model: [{ testo: I18n.t("Testo"), valore: 0 }, { testo: I18n.t("Titolo"), valore: 1 }, { testo: I18n.t("Titolo 1"), valore: 2 }, { testo: I18n.t("Titolo 2"), valore: 3 }]
                    currentIndex: Math.max(0, Math.min(3, ed.stato.titolo))
                    onActivated: ed.formatta("titolo", currentValue)
                }
                Strumento { visible: !ed.soloTesto; testo: "B"; grassetto: true; attivo: ed.stato.b; suggerimento: I18n.t("Grassetto") + " (Ctrl+B)"; onPremuto: ed.formatta("b") }
                Strumento { visible: !ed.soloTesto; testo: "I"; corsivo: true; attivo: ed.stato.i; suggerimento: I18n.t("Corsivo") + " (Ctrl+I)"; onPremuto: ed.formatta("i") }
                Strumento { visible: !ed.soloTesto; testo: "U"; sottolineato: true; attivo: ed.stato.u; suggerimento: I18n.t("Sottolineato") + " (Ctrl+U)"; onPremuto: ed.formatta("u") }
                Strumento { id: tastoColore; visible: !ed.soloTesto; simbolo: "colore-testo"; suggerimento: I18n.t("Colore del testo"); onPremuto: menuColore.popup(tastoColore, 0, tastoColore.height + 4) }
                Strumento { visible: !ed.soloTesto; simbolo: "elenco-puntato"; attivo: ed.stato.elenco; suggerimento: I18n.t("Elenco puntato"); onPremuto: ed.formatta("elenco") }
                Rectangle { visible: !ed.soloTesto; width: 1; height: 22; color: Tema.bordo; Layout.leftMargin: 4; Layout.rightMargin: 4 }
                Repeater {
                    model: ed.soloTesto ? [] : [{ v: "sinistra", s: "allinea-sinistra", t: I18n.t("A sinistra") }, { v: "centro", s: "allinea-centro", t: I18n.t("Al centro") },
                                                { v: "destra", s: "allinea-destra", t: I18n.t("A destra") }, { v: "giustificato", s: "giustifica", t: I18n.t("Giustificato") }]
                    Strumento { simbolo: modelData.s; attivo: ed.stato.allin === modelData.v; suggerimento: modelData.t; onPremuto: ed.formatta("allin", modelData.v) }
                }
                Rectangle { width: 1; height: 22; color: Tema.bordo; Layout.leftMargin: 4; Layout.rightMargin: 4 }
                Strumento { id: tastoAltro; simbolo: "elenco"; suggerimento: I18n.t("Altro"); onPremuto: menuAltro.popup(tastoAltro, 0, tastoAltro.height + 4) }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Tema.bordo }
        }
        Rectangle {
            visible: !!ed.documento && ed.documento.completo === false
            Layout.fillWidth: true
            Layout.preferredHeight: 36
            color: Tema.chiaro ? "#FFF6DA" : "#3A3218"
            Text {
                anchors.centerIn: parent; width: parent.width - 32; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                text: I18n.t("Questo documento ha parti che Documenti non sa modificare (immagini o tabelle): le modifiche si salvano in una copia.")
                color: Tema.testo; font.family: Tema.font; font.pixelSize: 12
            }
        }
        // il foglio
        Flickable {
            id: scorri
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: width
            contentHeight: pagina.height + 64
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            function mostra(r) {
                var y = r.y + pagina.y + 32
                if (y < contentY) contentY = Math.max(0, y - 20)
                else if (y + r.height > contentY + height) contentY = Math.min(contentHeight - height, y + r.height - height + 40)
            }
            Rectangle {
                id: pagina
                x: (parent.width - width) / 2; y: 32
                width: Math.min(820, scorri.width - 48)
                height: Math.max(1100, area.implicitHeight + 160)
                color: "#FFFFFF"
                border.color: "#14000000"
                Rectangle { anchors.fill: parent; anchors.topMargin: 3; z: -1; color: "#14000000"; radius: 2 }
                TextEdit {
                    id: area
                    x: 80; y: 80
                    width: pagina.width - 160
                    wrapMode: TextEdit.Wrap
                    selectByMouse: true
                    persistentSelection: true
                    color: "#1F1F1F"
                    selectionColor: "#B4D5FE"
                    selectedTextColor: "#1F1F1F"
                    font.family: ed.soloTesto ? "monospace" : "Inter"
                    font.pointSize: 12
                    onTextChanged: if (!ed.caricando) ed.modificato = true
                    onCursorRectangleChanged: scorri.mostra(cursorRectangle)
                    onCursorPositionChanged: ed.aggiornaStato()
                    onSelectionEndChanged: ed.aggiornaStato()
                    Keys.onTabPressed: function (e) { insert(cursorPosition, "\t"); e.accepted = true }
                }
                MouseArea { anchors.fill: parent; z: -1; cursorShape: Qt.IBeamCursor; onClicked: { area.forceActiveFocus(); area.cursorPosition = area.length } }
            }
        }
    }
    Menu {
        id: menuColore
        Instantiator {
            model: ponte.chiama0("coloriTesto")
            MenuItem {
                onTriggered: ed.formatta("colore", modelData)
                contentItem: Row { spacing: 10; leftPadding: 8
                    Rectangle { width: 14; height: 14; radius: 7; color: "#" + modelData; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: I18n.t(["Nero", "Rosso", "Arancione", "Verde", "Blu", "Viola", "Rosa", "Grigio"][index]); color: Tema.testo; font.family: Tema.font; font.pixelSize: 13 } }
            }
            onObjectAdded: function (i, o) { menuColore.insertItem(i, o) }
            onObjectRemoved: function (i, o) { menuColore.removeItem(o) }
        }
    }
    Menu {
        id: menuAltro
        MenuItem { text: I18n.t("Salva adesso") + "  (Ctrl+S)"; onTriggered: ed.salva(true) }
        MenuItem { text: I18n.t("Esporta in PDF"); onTriggered: { ed.salva(false); ed.avviso(ponte.chiama("esportaPdf", [ed.documento.percorso, area.textDocument, false]).messaggio) } }
        MenuItem { text: I18n.t("Stampa") + "  (Ctrl+P)"; onTriggered: ed.avviso(ponte.chiama("esportaPdf", [ed.documento.percorso, area.textDocument, true]).messaggio) }
        MenuItem { text: I18n.t("Conta le parole"); onTriggered: ed.avviso(ponte.chiama("contaParole", [area.textDocument])) }
    }
}
