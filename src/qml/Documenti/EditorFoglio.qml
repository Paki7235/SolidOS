// Editor del foglio (Excel, LibreOffice, CSV): griglia con le intestazioni, barra della formula
// (le formule si scrivono in italiano: =SOMMA(B2:B5)), grassetto, corsivo, colore di sfondo,
// allineamento, righe e colonne, funzioni; in basso i fogli e somma/media della selezione.
// Tastiera come in Excel: frecce, Invio e Tab per spostarsi, si scrive direttamente, Canc cancella.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import SolidUI

Item {
    id: ed
    property var documento: null
    property int scheda: 0
    property var schede: []
    property int r: 0
    property int c: 0
    property int ar: 0          // l'altro angolo della selezione
    property int ac: 0
    property bool modifica: false
    property string bozza: ""
    property var cella: ({})
    property string riepilogo: ""
    readonly property int r1: Math.min(r, ar)
    readonly property int r2: Math.max(r, ar)
    readonly property int c1: Math.min(c, ac)
    readonly property int c2: Math.max(c, ac)
    signal chiudi()
    signal avviso(string testo)
    signal rinominato(var r)

    function salva(avvisa) {
        if (modifica) conferma(0, 0)
        var r_ = ponte.chiama("salva", [documento.percorso])
        if (r_.percorso && r_.percorso !== documento.percorso) { documento.percorso = r_.percorso; documento.nome = r_.nome; rinominato(r_) }
        if (r_.messaggio) avviso(r_.messaggio); else if (avvisa) avviso(I18n.t("Salvato"))
    }
    onDocumentoChanged: if (documento) { schede = documento.schede; scheda = 0; ponte.chiama("mostraScheda", [documento.percorso, 0]); scegli(0, 0, false) }
    function scegli(nr, nc, estendi) {
        r = Math.max(0, nr); c = Math.max(0, nc)
        if (!estendi) { ar = r; ac = c }
        cella = ponte.chiama("cella", [documento.percorso, scheda, r, c])
        bozza = cella.testo || ""
        riepilogo = ponte.chiama("riepilogo", [documento.percorso, scheda, r1, c1, r2, c2])
        tabella.positionViewAtCell(Qt.point(c, r), TableView.Contain)
    }
    function inizia(testoIniziale) {
        modifica = true
        bozza = testoIniziale === undefined ? (cella.testo || "") : testoIniziale
    }
    function conferma(dr, dc) {
        if (modifica) {
            ponte.chiama("metti", [documento.percorso, scheda, r, c, bozza])
            modifica = false
        }
        scegli(r + dr, c + dc, false)
        tabella.forceActiveFocus()
    }
    function annullaModifica() { modifica = false; bozza = cella.testo || ""; tabella.forceActiveFocus() }
    function stile(cosa, valore) {
        ponte.chiama("stileCella", [documento.percorso, scheda, r1, c1, r2, c2, cosa, valore === undefined ? "" : valore])
        cella = ponte.chiama("cella", [documento.percorso, scheda, r, c])
    }
    function cambiaScheda(k) { if (modifica) conferma(0, 0); scheda = k; ponte.chiama("mostraScheda", [documento.percorso, k]); scegli(0, 0, false) }

    Rectangle { anchors.fill: parent; color: Tema.sfondo }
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
                Strumento { testo: "B"; grassetto: true; attivo: !!ed.cella.b; suggerimento: I18n.t("Grassetto") + " (Ctrl+B)"; onPremuto: ed.stile("b") }
                Strumento { testo: "I"; corsivo: true; attivo: !!ed.cella.i; suggerimento: I18n.t("Corsivo") + " (Ctrl+I)"; onPremuto: ed.stile("i") }
                Strumento { id: tastoSfondo; simbolo: "secchiello"; suggerimento: I18n.t("Colore della cella"); onPremuto: menuSfondo.popup(tastoSfondo, 0, tastoSfondo.height + 4) }
                Repeater {
                    model: [{ v: "sinistra", s: "allinea-sinistra", t: I18n.t("A sinistra") }, { v: "centro", s: "allinea-centro", t: I18n.t("Al centro") }, { v: "destra", s: "allinea-destra", t: I18n.t("A destra") }]
                    Strumento { simbolo: modelData.s; attivo: ed.cella.allin === modelData.v; suggerimento: modelData.t; onPremuto: ed.stile("allin", modelData.v) }
                }
                Rectangle { width: 1; height: 22; color: Tema.bordo; Layout.leftMargin: 4; Layout.rightMargin: 4 }
                Strumento { id: tastoRighe; simbolo: "griglia"; suggerimento: I18n.t("Righe e colonne"); onPremuto: menuRighe.popup(tastoRighe, 0, tastoRighe.height + 4) }
                Strumento { id: tastoFx; testo: "fx"; corsivo: true; suggerimento: I18n.t("Funzioni"); onPremuto: menuFunzioni.popup(tastoFx, 0, tastoFx.height + 4) }
                Rectangle { width: 1; height: 22; color: Tema.bordo; Layout.leftMargin: 4; Layout.rightMargin: 4 }
                Strumento { id: tastoAltro; simbolo: "elenco"; suggerimento: I18n.t("Altro"); onPremuto: menuAltro.popup(tastoAltro, 0, tastoAltro.height + 4) }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Tema.bordo }
        }
        Rectangle {
            visible: !!ed.documento && ed.documento.completo === false
            Layout.fillWidth: true; Layout.preferredHeight: 34
            color: Tema.chiaro ? "#FFF6DA" : "#3A3218"
            Text { anchors.centerIn: parent; width: parent.width - 32; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                   text: I18n.t("Questo foglio ha parti che Documenti non sa modificare (grafici, celle unite…): le modifiche si salvano in una copia.")
                   color: Tema.testo; font.family: Tema.font; font.pixelSize: 12 }
        }
        // barra della formula
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 40
            color: Tema.sfondo
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
                spacing: 8
                Rectangle {
                    Layout.preferredWidth: 72; Layout.preferredHeight: 28; radius: 6; color: Tema.superficie
                    Text { anchors.centerIn: parent; text: ed.r1 === ed.r2 && ed.c1 === ed.c2 ? (ed.cella.indirizzo || "") : (ed.cella.indirizzo || "") + "…"; color: Tema.testo; font.family: Tema.font; font.pixelSize: 13; font.weight: Font.DemiBold }
                }
                Text { text: "fx"; color: Tema.testoSecondario; font.family: "serif"; font.italic: true; font.pixelSize: 15 }
                TextField {
                    id: campo
                    Layout.fillWidth: true
                    text: ed.bozza
                    color: Tema.testo; font.family: Tema.font; font.pixelSize: 14
                    placeholderText: I18n.t("Scrivi un valore o una formula, es. =SOMMA(B2:B5)")
                    placeholderTextColor: Tema.testoSecondario
                    background: Rectangle { radius: 6; color: Tema.superficie; border.width: campo.activeFocus ? 2 : 0; border.color: Tema.accento }
                    onTextEdited: { ed.bozza = text; if (!ed.modifica) ed.modifica = true }
                    onAccepted: ed.conferma(1, 0)
                    Keys.onEscapePressed: ed.annullaModifica()
                    Keys.onTabPressed: ed.conferma(0, 1)
                }
            }
        }
        // griglia
        GridLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            columns: 2; rowSpacing: 0; columnSpacing: 0
            Rectangle { width: 46; height: 26; color: Tema.superficie; border.color: Tema.bordo; border.width: 0.5 }
            HorizontalHeaderView {
                id: intestazioni
                syncView: tabella
                Layout.fillWidth: true
                clip: true
                delegate: Rectangle {
                    implicitHeight: 26
                    readonly property bool scelta: column >= ed.c1 && column <= ed.c2
                    color: scelta ? Qt.rgba(Tema.accento.r, Tema.accento.g, Tema.accento.b, 0.18) : Tema.superficie
                    border.color: Tema.bordo; border.width: 0.5
                    Text { anchors.centerIn: parent; text: display; color: parent.scelta ? Tema.accento : Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 12; font.weight: Font.DemiBold }
                    MouseArea { anchors.fill: parent; onClicked: { ed.scegli(0, column, false); ed.ar = modelloFoglio.rowCount() - 1; ed.riepilogo = ponte.chiama("riepilogo", [ed.documento.percorso, ed.scheda, ed.r1, ed.c1, ed.r2, ed.c2]) } }
                }
            }
            VerticalHeaderView {
                id: numeri
                syncView: tabella
                Layout.fillHeight: true
                clip: true
                delegate: Rectangle {
                    implicitWidth: 46
                    readonly property bool scelta: row >= ed.r1 && row <= ed.r2
                    color: scelta ? Qt.rgba(Tema.accento.r, Tema.accento.g, Tema.accento.b, 0.18) : Tema.superficie
                    border.color: Tema.bordo; border.width: 0.5
                    Text { anchors.centerIn: parent; text: display; color: parent.scelta ? Tema.accento : Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 12 }
                    MouseArea { anchors.fill: parent; onClicked: { ed.scegli(row, 0, false); ed.ac = modelloFoglio.columnCount() - 1; ed.riepilogo = ponte.chiama("riepilogo", [ed.documento.percorso, ed.scheda, ed.r1, ed.c1, ed.r2, ed.c2]) } }
                }
            }
            TableView {
                id: tabella
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: modelloFoglio
                columnWidthProvider: function () { return 112 }
                rowHeightProvider: function () { return 28 }
                boundsBehavior: Flickable.StopAtBounds
                focus: true
                ScrollBar.vertical: ScrollBar {}
                ScrollBar.horizontal: ScrollBar {}
                delegate: Rectangle {
                    id: casella
                    required property int row
                    required property int column
                    required property string testo
                    required property bool grassetto
                    required property bool corsivo
                    required property string sfondo
                    required property string allin
                    required property bool numero
                    required property bool errore
                    readonly property bool attuale: row === ed.r && column === ed.c
                    readonly property bool scelta: row >= ed.r1 && row <= ed.r2 && column >= ed.c1 && column <= ed.c2
                    color: sfondo ? sfondo : "#FFFFFF"
                    border.color: "#E2E4E9"; border.width: 0.5
                    Rectangle { anchors.fill: parent; visible: casella.scelta && !casella.attuale; color: Qt.rgba(Tema.accento.r, Tema.accento.g, Tema.accento.b, 0.14) }
                    Text {
                        visible: !(casella.attuale && ed.modifica)
                        anchors.fill: parent; anchors.leftMargin: 6; anchors.rightMargin: 6
                        verticalAlignment: Text.AlignVCenter
                        horizontalAlignment: casella.allin === "centro" ? Text.AlignHCenter : casella.allin === "destra" ? Text.AlignRight
                                             : casella.allin === "sinistra" ? Text.AlignLeft : (casella.numero ? Text.AlignRight : Text.AlignLeft)
                        elide: casella.numero ? Text.ElideNone : Text.ElideRight
                        text: casella.testo
                        color: casella.errore ? "#DC2626" : "#111827"
                        font.family: "Inter"; font.pixelSize: 13; font.bold: casella.grassetto; font.italic: casella.corsivo
                    }
                    Rectangle { anchors.fill: parent; visible: casella.attuale; color: "transparent"; border.color: Tema.accento; border.width: 2 }
                    Loader {
                        anchors.fill: parent
                        active: casella.attuale && ed.modifica
                        sourceComponent: TextField {
                            text: ed.bozza
                            leftPadding: 6; rightPadding: 6; topPadding: 0; bottomPadding: 0
                            color: "#111827"; font.family: "Inter"; font.pixelSize: 13
                            background: Rectangle { color: "#FFFFFF"; border.color: Tema.accento; border.width: 2 }
                            Component.onCompleted: { forceActiveFocus(); cursorPosition = text.length }
                            onTextEdited: ed.bozza = text
                            onAccepted: ed.conferma(1, 0)
                            Keys.onEscapePressed: ed.annullaModifica()
                            Keys.onTabPressed: ed.conferma(0, 1)
                            Keys.onUpPressed: ed.conferma(-1, 0)
                            Keys.onDownPressed: ed.conferma(1, 0)
                        }
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: function (m) {
                            if (ed.modifica && !(casella.attuale)) {
                                // con una formula aperta, un clic aggiunge il riferimento alla cella
                                if (ed.bozza.startsWith("=") && /[=(;:+\-*\/&<>]$/.test(ed.bozza)) { ed.bozza += ponte.chiama("cella", [ed.documento.percorso, ed.scheda, casella.row, casella.column]).indirizzo; return }
                                ed.conferma(0, 0)
                            }
                            ed.scegli(casella.row, casella.column, (m.modifiers & Qt.ShiftModifier) !== 0)
                            tabella.forceActiveFocus()
                        }
                        onDoubleClicked: { ed.scegli(casella.row, casella.column, false); ed.inizia() }
                    }
                }
                Keys.onPressed: function (e) {
                    var estendi = (e.modifiers & Qt.ShiftModifier) !== 0
                    var muovi = function (dr, dc) { if (estendi) { ed.r = Math.max(0, ed.r + dr); ed.c = Math.max(0, ed.c + dc); ed.riepilogo = ponte.chiama("riepilogo", [ed.documento.percorso, ed.scheda, ed.r1, ed.c1, ed.r2, ed.c2]); tabella.positionViewAtCell(Qt.point(ed.c, ed.r), TableView.Contain) } else ed.scegli(ed.r + dr, ed.c + dc, false) }
                    if (e.key === Qt.Key_Up) muovi(-1, 0)
                    else if (e.key === Qt.Key_Down) muovi(1, 0)
                    else if (e.key === Qt.Key_Left) muovi(0, -1)
                    else if (e.key === Qt.Key_Right) muovi(0, 1)
                    else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) ed.scegli(ed.r + 1, ed.c, false)
                    else if (e.key === Qt.Key_Tab) ed.scegli(ed.r, ed.c + 1, false)
                    else if (e.key === Qt.Key_F2) ed.inizia()
                    else if (e.key === Qt.Key_Delete || e.key === Qt.Key_Backspace) { ed.stile("cancella"); ed.scegli(ed.r, ed.c, true) }
                    else if ((e.modifiers & Qt.ControlModifier) && e.key === Qt.Key_B) ed.stile("b")
                    else if ((e.modifiers & Qt.ControlModifier) && e.key === Qt.Key_I) ed.stile("i")
                    else if (e.text && e.text.length === 1 && e.text >= " " && !(e.modifiers & Qt.ControlModifier)) ed.inizia(e.text)
                    else return
                    e.accepted = true
                }
            }
        }
        // fogli e riepilogo
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 38
            color: Tema.superficie
            Rectangle { width: parent.width; height: 1; color: Tema.bordo }
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 14
                spacing: 4
                Repeater {
                    model: ed.schede
                    Rectangle {
                        Layout.preferredHeight: 28
                        Layout.preferredWidth: nomeScheda.implicitWidth + 28
                        radius: 7
                        color: index === ed.scheda ? Tema.sfondo : (sopraS.hovered ? Tema.superficieAlta : "transparent")
                        border.color: index === ed.scheda ? Tema.bordo : "transparent"
                        HoverHandler { id: sopraS }
                        Text { id: nomeScheda; anchors.centerIn: parent; text: modelData; color: index === ed.scheda ? Tema.testo : Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 13; font.weight: index === ed.scheda ? Font.DemiBold : Font.Normal }
                        MouseArea {
                            anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton; cursorShape: Qt.PointingHandCursor
                            onClicked: function (m) { if (m.button === Qt.RightButton) { menuScheda.k = index; menuScheda.popup() } else ed.cambiaScheda(index) }
                            onDoubleClicked: { menuScheda.k = index; nomeNuovo.text = modelData; dialogoScheda.open() }
                        }
                    }
                }
                Strumento { simbolo: "piu"; suggerimento: I18n.t("Nuovo foglio"); onPremuto: { ed.schede = ponte.chiama("schede", [ed.documento.percorso, "aggiungi", 0, ""]); ed.cambiaScheda(ed.schede.length - 1) } }
                Item { Layout.fillWidth: true }
                Text { text: ed.riepilogo; color: Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 12 }
            }
        }
    }

    Menu {
        id: menuSfondo
        Instantiator {
            model: ponte.chiama0("coloriCella")
            MenuItem {
                onTriggered: ed.stile("sfondo", modelData)
                contentItem: Row { spacing: 10; leftPadding: 8
                    Rectangle { width: 14; height: 14; radius: 3; color: modelData ? "#" + modelData.slice(2) : "#FFFFFF"; border.color: Tema.bordo; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: I18n.t(["Nessuno", "Giallo", "Verde", "Azzurro", "Rosso", "Viola", "Grigio"][index]); color: Tema.testo; font.family: Tema.font; font.pixelSize: 13 } }
            }
            onObjectAdded: function (i, o) { menuSfondo.insertItem(i, o) }
            onObjectRemoved: function (i, o) { menuSfondo.removeItem(o) }
        }
    }
    Menu {
        id: menuRighe
        MenuItem { text: I18n.t("Inserisci una riga sopra"); onTriggered: ponte.chiama("righeColonne", [ed.documento.percorso, ed.scheda, "riga+", ed.r]) }
        MenuItem { text: I18n.t("Inserisci una riga sotto"); onTriggered: ponte.chiama("righeColonne", [ed.documento.percorso, ed.scheda, "riga+", ed.r + 1]) }
        MenuItem { text: I18n.t("Inserisci una colonna a sinistra"); onTriggered: ponte.chiama("righeColonne", [ed.documento.percorso, ed.scheda, "colonna+", ed.c]) }
        MenuItem { text: I18n.t("Inserisci una colonna a destra"); onTriggered: ponte.chiama("righeColonne", [ed.documento.percorso, ed.scheda, "colonna+", ed.c + 1]) }
        MenuSeparator {}
        MenuItem { text: I18n.t("Elimina la riga") + " " + (ed.r + 1); onTriggered: ponte.chiama("righeColonne", [ed.documento.percorso, ed.scheda, "riga-", ed.r]) }
        MenuItem { text: I18n.t("Elimina la colonna") + " " + (ed.cella.indirizzo || "").replace(/\d+$/, ""); onTriggered: ponte.chiama("righeColonne", [ed.documento.percorso, ed.scheda, "colonna-", ed.c]) }
    }
    Menu {
        id: menuFunzioni
        Instantiator {
            model: ponte.chiama0("funzioni")
            MenuItem { text: modelData; onTriggered: { ed.inizia((ed.modifica && ed.bozza.startsWith("=") ? ed.bozza : "=") + modelData + "(") } }
            onObjectAdded: function (i, o) { menuFunzioni.insertItem(i, o) }
            onObjectRemoved: function (i, o) { menuFunzioni.removeItem(o) }
        }
    }
    Menu {
        id: menuScheda
        property int k: 0
        MenuItem { text: I18n.t("Rinomina…"); onTriggered: { nomeNuovo.text = ed.schede[menuScheda.k]; dialogoScheda.open() } }
        MenuItem { text: I18n.t("Elimina questo foglio"); enabled: ed.schede.length > 1; onTriggered: { ed.schede = ponte.chiama("schede", [ed.documento.percorso, "elimina", menuScheda.k, ""]); ed.cambiaScheda(0) } }
    }
    Dialog {
        id: dialogoScheda
        anchors.centerIn: parent; modal: true
        title: I18n.t("Nome del foglio")
        standardButtons: Dialog.Cancel | Dialog.Ok
        CampoTesto { id: nomeNuovo; width: 280 }
        onAccepted: ed.schede = ponte.chiama("schede", [ed.documento.percorso, "rinomina", menuScheda.k, nomeNuovo.text])
    }
    Menu {
        id: menuAltro
        MenuItem { text: I18n.t("Salva adesso") + "  (Ctrl+S)"; onTriggered: ed.salva(true) }
        MenuItem { text: I18n.t("Esporta in PDF"); onTriggered: { ed.salva(false); ed.avviso(ponte.chiama("esportaPdf", [ed.documento.percorso, null, false]).messaggio) } }
        MenuItem { text: I18n.t("Stampa"); onTriggered: ed.avviso(ponte.chiama("esportaPdf", [ed.documento.percorso, null, true]).messaggio) }
    }
}
