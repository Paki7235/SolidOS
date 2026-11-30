// Documenti: la suite di SolidOS. Pagina iniziale con «Crea» (Testo, Foglio, Presentazione,
// Apri PDF), la ricerca e i recenti; si apre l'editor giusto per ogni tipo di file (Word, Excel,
// PowerPoint, LibreOffice, RTF, testo, CSV, PDF, anteprima di Pages/Numbers/Keynote).
// Si salva da soli: tornando ai documenti, chiudendo la finestra e ogni 30 secondi.
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import SolidUI

Finestra {
    id: finestra
    width: 1180
    height: 800
    minimumWidth: 760
    minimumHeight: 520
    title: aperto ? aperto.nome + " — " + I18n.t("Documenti") : I18n.t("Documenti")

    property var aperto: null           // risposta di «apri»: percorso, nome, tipo…
    property var recenti: []
    property string cerca: ""
    property bool chiudendo: false

    function avviso(t) { messaggio.mostra(t) }
    function ricarica() { recenti = ponte.chiama("recenti", [cerca]) }
    function apri(percorso) {
        if (aperto) salvaEChiudi()
        var r = ponte.chiama("apri", [percorso])
        if (!r.ok) { avviso(r.messaggio); ricarica(); return }
        aperto = r
    }
    function crea(tipo) { apri(ponte.chiama("crea", [tipo])) }
    function salvaEChiudi() {
        if (!aperto) return
        if (editor.item && editor.item.salva) editor.item.salva(false)
        ponte.chiama("chiudi", [aperto.percorso])
        aperto = null
        ricarica()
    }
    Component.onCompleted: { ricarica(); var f = ponte.chiama0("avvio"); if (f) apri(f) }
    onClosing: function (c) { if (aperto && editor.item && editor.item.salva) editor.item.salva(false) }
    Timer { interval: 30000; repeat: true; running: !!finestra.aperto; onTriggered: if (editor.item && editor.item.salva) editor.item.salva(false) }
    Shortcut { sequences: [StandardKey.Open]; onActivated: sceltaFile.open() }
    Shortcut { sequences: [StandardKey.Save]; onActivated: if (editor.item && editor.item.salva) editor.item.salva(true) }

    FileDialog {
        id: sceltaFile
        title: I18n.t("Apri un documento")
        nameFilters: [I18n.t("Documenti") + " (*.docx *.doc *.odt *.rtf *.txt *.md *.xlsx *.xls *.ods *.csv *.tsv *.pptx *.ppt *.pps *.ppsx *.odp *.pdf *.pages *.numbers *.key)",
                      I18n.t("Testi") + " (*.docx *.doc *.odt *.rtf *.txt *.md)", I18n.t("Fogli") + " (*.xlsx *.xls *.ods *.csv *.tsv)",
                      I18n.t("Presentazioni") + " (*.pptx *.ppt *.pps *.ppsx *.odp)", "PDF (*.pdf)", I18n.t("Tutti i file") + " (*)"]
        onAccepted: finestra.apri(selectedFile.toString())
    }
    FileDialog {
        id: sceltaPdf
        title: I18n.t("Apri un PDF")
        nameFilters: ["PDF (*.pdf)"]
        onAccepted: finestra.apri(selectedFile.toString())
    }

    // ── Pagina iniziale ──
    Flickable {
        id: iniziale
        anchors.fill: parent
        visible: !finestra.aperto
        contentHeight: colonna.implicitHeight + 60
        clip: true
        ScrollBar.vertical: ScrollBar {}
        DropArea { anchors.fill: parent; onDropped: function (d) { if (d.hasUrls) finestra.apri(d.urls[0].toString()) } }
        ColumnLayout {
            id: colonna
            width: Math.min(parent.width - 64, 860)
            x: (parent.width - width) / 2
            y: 28
            spacing: 16
            RowLayout {
                Layout.fillWidth: true
                Text { text: I18n.t("Documenti"); color: Tema.testo; font.family: Tema.font; font.pixelSize: 30; font.weight: Font.Bold; Layout.fillWidth: true }
                Pulsante { text: I18n.t("Sfoglia…"); onClicked: sceltaFile.open() }
            }
            CampoRicerca {
                Layout.fillWidth: true
                placeholderText: I18n.t("Cerca tra i documenti")
                onTextChanged: { finestra.cerca = text; finestra.ricarica() }
            }
            Text { text: I18n.t("Crea"); color: Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 13; font.weight: Font.DemiBold; Layout.topMargin: 6 }
            RowLayout {
                Layout.fillWidth: true
                spacing: 14
                Repeater {
                    model: [{ t: "testo", n: I18n.t("Testo"), d: I18n.t("come Word") }, { t: "foglio", n: I18n.t("Foglio"), d: I18n.t("come Excel") },
                            { t: "presentazione", n: I18n.t("Presentazione"), d: I18n.t("come PowerPoint") }, { t: "pdf", n: I18n.t("Apri PDF"), d: I18n.t("leggi e stampa") }]
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 128
                        radius: 16
                        color: sopraC.hovered ? Tema.superficieAlta : Tema.superficie
                        border.color: sopraC.hovered ? Tema.bordo : "transparent"
                        HoverHandler { id: sopraC }
                        Column {
                            anchors.centerIn: parent
                            spacing: 8
                            IconaTipo { anchors.horizontalCenter: parent.horizontalCenter; tipo: modelData.t; lato: 52 }
                            Text { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.n; color: Tema.testo; font.family: Tema.font; font.pixelSize: 14; font.weight: Font.DemiBold }
                            Text { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.d; color: Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 11 }
                        }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: modelData.t === "pdf" ? sceltaPdf.open() : finestra.crea(modelData.t) }
                    }
                }
            }
            Text { text: I18n.t("Recenti"); color: Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 13; font.weight: Font.DemiBold; Layout.topMargin: 10 }
            Text {
                visible: finestra.recenti.length === 0
                Layout.fillWidth: true; wrapMode: Text.WordWrap
                text: finestra.cerca ? I18n.t("Nessun documento trovato") : I18n.t("Qui trovi i documenti che crei e quelli che apri, anche quelli arrivati con Mail o con Vicina.")
                color: Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 14
            }
            Rectangle {
                visible: finestra.recenti.length > 0
                Layout.fillWidth: true
                Layout.preferredHeight: elencoRecenti.implicitHeight
                radius: 16; color: Tema.superficie
                ColumnLayout {
                    id: elencoRecenti
                    width: parent.width
                    spacing: 0
                    Repeater {
                        model: finestra.recenti
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 60
                            radius: 16
                            color: sopraR.hovered ? Qt.rgba(0.5, 0.5, 0.5, 0.08) : "transparent"
                            HoverHandler { id: sopraR }
                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 10
                                spacing: 14
                                IconaTipo { tipo: modelData.tipo; lato: 38 }
                                ColumnLayout {
                                    Layout.fillWidth: true; spacing: 1
                                    Text { Layout.fillWidth: true; text: modelData.nome; elide: Text.ElideMiddle; color: Tema.testo; font.family: Tema.font; font.pixelSize: 14 }
                                    Text { text: modelData.quando + " · " + modelData.dove; color: Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 12 }
                                }
                                Strumento { simbolo: "elenco"; suggerimento: I18n.t("Altro"); onPremuto: { menuDoc.doc = modelData; menuDoc.popup() } }
                            }
                            MouseArea { anchors.fill: parent; z: -1; cursorShape: Qt.PointingHandCursor; onClicked: finestra.apri(modelData.percorso) }
                            Rectangle { visible: index < finestra.recenti.length - 1; anchors.bottom: parent.bottom; x: 66; width: parent.width - 66; height: 1; color: Tema.bordo; opacity: 0.6 }
                        }
                    }
                }
            }
            Text {
                Layout.fillWidth: true; Layout.topMargin: 6; wrapMode: Text.WordWrap
                text: I18n.t("Documenti apre i file di Word, Excel, PowerPoint, LibreOffice e i PDF. I file nuovi si salvano in formato Office (.docx, .xlsx, .pptx), che si apre ovunque.")
                color: Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 12
            }
        }
    }
    Menu {
        id: menuDoc
        property var doc: null
        MenuItem { text: I18n.t("Apri"); onTriggered: finestra.apri(menuDoc.doc.percorso) }
        MenuItem { text: I18n.t("Rinomina…"); enabled: !!menuDoc.doc && menuDoc.doc.mio; onTriggered: { campoNome.text = menuDoc.doc.nome.replace(/\.[^.]+$/, ""); dialogoNome.open() } }
        MenuItem { text: I18n.t("Togli dai recenti"); onTriggered: { ponte.chiama("togliRecente", [menuDoc.doc.percorso]); finestra.ricarica() } }
        MenuItem { text: I18n.t("Sposta nel cestino"); onTriggered: { finestra.avviso(ponte.chiama("elimina", [menuDoc.doc.percorso]).messaggio); finestra.ricarica() } }
    }
    Dialog {
        id: dialogoNome
        anchors.centerIn: parent; modal: true
        title: I18n.t("Rinomina")
        standardButtons: Dialog.Cancel | Dialog.Ok
        CampoTesto { id: campoNome; width: 320 }
        onAccepted: { var r = ponte.chiama("rinomina", [menuDoc.doc.percorso, campoNome.text]); if (!r.ok && r.messaggio) finestra.avviso(r.messaggio); finestra.ricarica() }
    }

    // ── Editor ──
    Loader {
        id: editor
        objectName: "editor"
        anchors.fill: parent
        visible: !!finestra.aperto
        source: !finestra.aperto ? "" : ({ testo: "EditorTesto.qml", foglio: "EditorFoglio.qml", presentazione: "EditorPresentazione.qml",
                                            pdf: "LettorePdf.qml", apple: "LettorePdf.qml" })[finestra.aperto.tipo]
        onLoaded: item.documento = finestra.aperto
    }
    Connections {
        target: editor.item
        ignoreUnknownSignals: true
        function onChiudi() { finestra.salvaEChiudi() }
        function onAvviso(t) { finestra.avviso(t) }
        function onRinominato(r) { var a = Object.assign({}, finestra.aperto); a.percorso = r.percorso; a.nome = r.nome; finestra.aperto = a }
    }
    Messaggio { id: messaggio }
}
