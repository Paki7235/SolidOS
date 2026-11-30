// Editor della presentazione (PowerPoint, LibreOffice): a sinistra le miniature, al centro la
// diapositiva con titolo e testo (a punti) da scrivere e l'immagine; in alto Nuova, Presenta,
// Immagine, Sfondo, Duplica, Sposta, Elimina. «Presenta» va a tutto schermo: frecce, spazio o
// clic per andare avanti, Esc per uscire.
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtQuick.Window
import SolidUI

Item {
    id: ed
    property var documento: null
    property var diapositive: []
    property int n: 0
    property bool presenta: false
    readonly property var d: diapositive.length ? diapositive[Math.min(n, diapositive.length - 1)] : ({ titolo: "", testo: "", sfondo: "#FFFFFF", immagine: "", scuro: false })
    signal chiudi()
    signal avviso(string testo)
    signal rinominato(var r)

    function ricarica() { diapositive = ponte.chiama("diapositive", [documento.percorso]); campi() }
    // titolo e testo della diapositiva scelta (non mentre li si sta scrivendo)
    function campi() {
        var x = diapositive[Math.min(n, diapositive.length - 1)]
        if (!x) return
        if (!titolo.activeFocus && titolo.text !== x.titolo) titolo.text = x.titolo
        if (!corpo.activeFocus && corpo.text !== x.testo) corpo.text = x.testo
    }
    function salva(avvisa) {
        manda()
        var r = ponte.chiama("salva", [documento.percorso])
        if (r.percorso && r.percorso !== documento.percorso) { documento.percorso = r.percorso; documento.nome = r.nome; rinominato(r) }
        if (r.messaggio) avviso(r.messaggio); else if (avvisa) avviso(I18n.t("Salvata"))
    }
    // i testi scritti vanno nel documento (subito prima di cambiare diapositiva o salvare)
    function manda() {
        if (!documento || !diapositive.length) return
        ponte.chiama("diapositiva", [documento.percorso, n, "titolo", titolo.text])
        ponte.chiama("diapositiva", [documento.percorso, n, "testo", corpo.text])
    }
    function vai(k) { manda(); ricarica(); n = Math.max(0, Math.min(diapositive.length - 1, k)) }
    function cambia(cosa) { manda(); n = ponte.chiama("diapositiveCambia", [documento.percorso, cosa, n]); ricarica() }
    onDocumentoChanged: if (documento) { n = 0; ricarica() }
    onNChanged: { titolo.focus = false; corpo.focus = false; campi() }

    FileDialog {
        id: sceltaImmagine
        title: I18n.t("Scegli un'immagine")
        nameFilters: [I18n.t("Immagini") + " (*.png *.jpg *.jpeg *.gif)"]
        onAccepted: { ed.manda(); ponte.chiama("diapositiva", [ed.documento.percorso, ed.n, "immagine", selectedFile.toString()]); ed.ricarica() }
    }

    Rectangle { anchors.fill: parent; color: Tema.chiaro ? "#ECECEF" : "#16171B" }
    ColumnLayout {
        anchors.fill: parent
        spacing: 0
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
                Pulsante { text: "+ " + I18n.t("Diapositiva"); onClicked: ed.cambia("nuova") }
                Strumento { simbolo: "immagine"; suggerimento: I18n.t("Immagine"); onPremuto: sceltaImmagine.open() }
                Strumento { visible: !!ed.d.immagine; simbolo: "chiudi"; suggerimento: I18n.t("Togli l'immagine"); onPremuto: { ed.manda(); ponte.chiama("diapositiva", [ed.documento.percorso, ed.n, "immagine", ""]); ed.ricarica() } }
                Strumento { id: tastoSfondo; simbolo: "secchiello"; suggerimento: I18n.t("Sfondo"); onPremuto: menuSfondo.popup(tastoSfondo, 0, tastoSfondo.height + 4) }
                Strumento { simbolo: "duplica"; suggerimento: I18n.t("Duplica"); onPremuto: ed.cambia("duplica") }
                Strumento { simbolo: "freccia-su"; suggerimento: I18n.t("Sposta prima"); abilitato: ed.n > 0; onPremuto: ed.cambia("su") }
                Strumento { simbolo: "freccia-giu"; suggerimento: I18n.t("Sposta dopo"); abilitato: ed.n < ed.diapositive.length - 1; onPremuto: ed.cambia("giu") }
                Strumento { simbolo: "cestino"; suggerimento: I18n.t("Elimina la diapositiva"); abilitato: ed.diapositive.length > 1; onPremuto: ed.cambia("elimina") }
                Rectangle { width: 1; height: 22; color: Tema.bordo; Layout.leftMargin: 4; Layout.rightMargin: 4 }
                Pulsante { text: I18n.t("Presenta"); principale: true; onClicked: { ed.manda(); ed.ricarica(); ed.presenta = true } }
                Strumento { id: tastoAltro; simbolo: "elenco"; suggerimento: I18n.t("Altro"); onPremuto: menuAltro.popup(tastoAltro, 0, tastoAltro.height + 4) }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Tema.bordo }
        }
        Rectangle {
            visible: !!ed.documento && ed.documento.completo === false
            Layout.fillWidth: true; Layout.preferredHeight: 34
            color: Tema.chiaro ? "#FFF6DA" : "#3A3218"
            Text { anchors.centerIn: parent; width: parent.width - 32; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                   text: I18n.t("Questa presentazione ha parti che Documenti non sa modificare (tabelle, grafici, animazioni): le modifiche si salvano in una copia.")
                   color: Tema.testo; font.family: Tema.font; font.pixelSize: 12 }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            // miniature
            ListView {
                id: miniature
                Layout.preferredWidth: 200
                Layout.fillHeight: true
                clip: true
                model: ed.diapositive
                spacing: 12
                topMargin: 16; bottomMargin: 16
                ScrollBar.vertical: ScrollBar {}
                delegate: Item {
                    width: miniature.width; height: 120
                    Text { x: 10; y: 4; text: index + 1; color: index === ed.n ? Tema.accento : Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 12; font.weight: Font.DemiBold }
                    Rectangle {
                        x: 30; width: 152; height: 114
                        color: modelData.sfondo
                        border.color: index === ed.n ? Tema.accento : "#22000000"; border.width: index === ed.n ? 3 : 1
                        radius: 4
                        clip: true
                        Text { x: 10; y: 10; width: parent.width - 20; text: modelData.titolo; elide: Text.ElideRight; color: modelData.scuro ? "#FFFFFF" : "#1F1F1F"; font.family: "Inter"; font.pixelSize: 11; font.bold: true }
                        Text { x: 10; y: 32; width: (modelData.immagine ? 0.5 : 1) * (parent.width - 20); height: 70; text: modelData.testo; wrapMode: Text.WordWrap; elide: Text.ElideRight; color: modelData.scuro ? "#E5E7EB" : "#374151"; font.family: "Inter"; font.pixelSize: 7 }
                        Image { visible: !!modelData.immagine; x: parent.width * 0.52; y: 30; width: parent.width * 0.42; height: 72; source: modelData.immagine; fillMode: Image.PreserveAspectFit }
                    }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: ed.vai(index) }
                }
            }
            Rectangle { Layout.fillHeight: true; width: 1; color: Tema.bordo }
            // diapositiva
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Rectangle {
                    id: diapositiva
                    readonly property real lato: Math.min((parent.width - 60) / 4, (parent.height - 60) / 3)
                    anchors.centerIn: parent
                    width: lato * 4; height: lato * 3
                    color: ed.d.sfondo
                    border.color: "#22000000"
                    readonly property color colore: ed.d.scuro ? "#FFFFFF" : "#1F1F1F"
                    TextArea {
                        id: titolo
                        x: parent.width * 0.06; y: parent.height * 0.05
                        width: parent.width * 0.88; height: parent.height * 0.17
                        wrapMode: TextEdit.Wrap
                        verticalAlignment: TextEdit.AlignVCenter
                        placeholderText: I18n.t("Titolo")
                        placeholderTextColor: ed.d.scuro ? "#80FFFFFF" : "#801F1F1F"
                        color: diapositiva.colore
                        font.family: "Inter"; font.pixelSize: diapositiva.height * 0.075; font.bold: true
                        background: Rectangle { color: "transparent"; border.color: titolo.activeFocus ? Tema.accento : "transparent"; border.width: 1; radius: 4 }
                        onActiveFocusChanged: if (!activeFocus) ed.manda()
                    }
                    TextArea {
                        id: corpo
                        x: parent.width * 0.06; y: parent.height * 0.25
                        width: parent.width * (ed.d.immagine ? 0.42 : 0.88); height: parent.height * 0.68
                        wrapMode: TextEdit.Wrap
                        placeholderText: I18n.t("Testo: ogni riga è un punto")
                        placeholderTextColor: ed.d.scuro ? "#80FFFFFF" : "#801F1F1F"
                        color: diapositiva.colore
                        font.family: "Inter"; font.pixelSize: diapositiva.height * 0.042
                        leftPadding: diapositiva.height * 0.045
                        background: Rectangle {
                            color: "transparent"; border.color: corpo.activeFocus ? Tema.accento : "transparent"; border.width: 1; radius: 4
                            // i pallini dei punti, uno per riga scritta
                            Repeater {
                                model: corpo.text.split("\n")
                                Text {
                                    visible: modelData.trim() !== ""
                                    x: 4; y: corpo.topPadding + index * corpo.font.pixelSize * 1.35
                                    text: "•"; color: diapositiva.colore; font.pixelSize: corpo.font.pixelSize
                                }
                            }
                        }
                        onActiveFocusChanged: if (!activeFocus) ed.manda()
                    }
                    Image {
                        visible: !!ed.d.immagine
                        x: parent.width * (corpo.text.trim() ? 0.52 : 0.17); y: parent.height * 0.25
                        width: parent.width * (corpo.text.trim() ? 0.42 : 0.66); height: parent.height * 0.66
                        source: ed.d.immagine; fillMode: Image.PreserveAspectFit
                    }
                }
            }
        }
    }
    Menu {
        id: menuSfondo
        Instantiator {
            model: ponte.chiama0("coloriSfondo")
            MenuItem {
                onTriggered: { ed.manda(); ponte.chiama("diapositiva", [ed.documento.percorso, ed.n, "sfondo", modelData]); ed.ricarica() }
                contentItem: Row { spacing: 10; leftPadding: 8
                    Rectangle { width: 16; height: 16; radius: 4; color: modelData; border.color: Tema.bordo; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: I18n.t(["Bianco", "Carta", "Grafite", "Notte", "Viola", "Blu", "Verde", "Ambra", "Rosso", "Rosa"][index]); color: Tema.testo; font.family: Tema.font; font.pixelSize: 13 } }
            }
            onObjectAdded: function (i, o) { menuSfondo.insertItem(i, o) }
            onObjectRemoved: function (i, o) { menuSfondo.removeItem(o) }
        }
    }
    Menu {
        id: menuAltro
        MenuItem { text: I18n.t("Presenta dall'inizio"); onTriggered: { ed.manda(); ed.ricarica(); ed.n = 0; ed.presenta = true } }
        MenuItem { text: I18n.t("Salva adesso") + "  (Ctrl+S)"; onTriggered: ed.salva(true) }
        MenuItem { text: I18n.t("Esporta in PDF"); onTriggered: { ed.salva(false); ed.avviso(ponte.chiama("esportaPdf", [ed.documento.percorso, null, false]).messaggio) } }
        MenuItem { text: I18n.t("Stampa"); onTriggered: { ed.manda(); ed.avviso(ponte.chiama("esportaPdf", [ed.documento.percorso, null, true]).messaggio) } }
    }

    // ── Presentazione a tutto schermo ──
    Window {
        id: proiezione
        visible: ed.presenta
        visibility: ed.presenta ? Window.FullScreen : Window.Hidden
        color: "#000000"
        title: ed.documento ? ed.documento.nome : ""
        property int k: ed.n
        onVisibleChanged: if (visible) { k = ed.n; contenitore.forceActiveFocus() }
        Item {
            id: contenitore
            anchors.fill: parent
            focus: true
            Keys.onPressed: function (e) {
                if (e.key === Qt.Key_Escape) ed.presenta = false
                else if ([Qt.Key_Right, Qt.Key_Down, Qt.Key_Space, Qt.Key_PageDown, Qt.Key_Return].indexOf(e.key) >= 0) { if (proiezione.k < ed.diapositive.length - 1) proiezione.k++; else ed.presenta = false }
                else if ([Qt.Key_Left, Qt.Key_Up, Qt.Key_PageUp, Qt.Key_Backspace].indexOf(e.key) >= 0) proiezione.k = Math.max(0, proiezione.k - 1)
                else if (e.key === Qt.Key_Home) proiezione.k = 0
                e.accepted = true
            }
            readonly property var s: ed.diapositive[Math.min(proiezione.k, ed.diapositive.length - 1)] || ({})
            Rectangle {
                readonly property real lato: Math.min(parent.width / 4, parent.height / 3)
                anchors.centerIn: parent
                width: lato * 4; height: lato * 3
                color: contenitore.s.sfondo || "#FFFFFF"
                Text { x: parent.width * 0.06; y: parent.height * 0.05; width: parent.width * 0.88; height: parent.height * 0.17; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap
                       text: contenitore.s.titolo || ""; color: contenitore.s.scuro ? "#FFFFFF" : "#1F1F1F"; font.family: "Inter"; font.pixelSize: parent.height * 0.075; font.bold: true }
                Text { x: parent.width * 0.06; y: parent.height * 0.25; width: parent.width * (contenitore.s.immagine ? 0.42 : 0.88); wrapMode: Text.WordWrap; lineHeight: 1.25
                       text: (contenitore.s.testo || "").split("\n").map(function (r) { return r.trim() ? "•  " + r : "" }).join("\n")
                       color: contenitore.s.scuro ? "#F3F4F6" : "#1F2937"; font.family: "Inter"; font.pixelSize: parent.height * 0.045 }
                Image { visible: !!contenitore.s.immagine; x: parent.width * ((contenitore.s.testo || "").trim() ? 0.52 : 0.17); y: parent.height * 0.25
                        width: parent.width * ((contenitore.s.testo || "").trim() ? 0.42 : 0.66); height: parent.height * 0.66; source: contenitore.s.immagine || ""; fillMode: Image.PreserveAspectFit }
            }
            MouseArea { anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton
                        onClicked: function (m) { if (m.button === Qt.RightButton) proiezione.k = Math.max(0, proiezione.k - 1); else if (proiezione.k < ed.diapositive.length - 1) proiezione.k++; else ed.presenta = false } }
            Text { anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 16; text: (proiezione.k + 1) + " / " + ed.diapositive.length; color: "#80FFFFFF"; font.family: Tema.font; font.pixelSize: 14 }
        }
    }
}
