// Lettore di PDF della suite (anche per l'anteprima dei file di Pages, Numbers e Keynote):
// pagine una sotto l'altra, zoom, cerca nel documento, stampa.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Pdf
import SolidUI

Item {
    id: ed
    property var documento: null
    readonly property string file: !documento ? "" : (documento.anteprima || documento.percorso)
    readonly property bool immagine: !!documento && documento.formato === "jpg"
    signal chiudi()
    signal avviso(string testo)

    PdfDocument {
        id: pdf
        source: ed.file && !ed.immagine ? "file://" + ed.file : ""
        onStatusChanged: if (status === PdfDocument.Error) ed.avviso(I18n.t("Impossibile aprire il documento"))
    }
    Shortcut { sequence: StandardKey.Find; onActivated: cerca.forceActiveFocus() }
    Shortcut { sequence: StandardKey.ZoomIn; onActivated: vista.renderScale *= 1.2 }
    Shortcut { sequence: StandardKey.ZoomOut; onActivated: vista.renderScale /= 1.2 }
    Shortcut { sequence: StandardKey.Print; onActivated: ed.avviso(ponte.chiama("stampa", [ed.file]).messaggio) }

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
                spacing: 6
                Pulsante { text: "‹ " + I18n.t("Documenti"); onClicked: ed.chiudi() }
                Text { text: ed.documento ? ed.documento.nome : ""; color: Tema.testo; font.family: Tema.font; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideMiddle; Layout.maximumWidth: 300; Layout.leftMargin: 6 }
                Text {
                    visible: !!ed.documento && ed.documento.tipo === "apple"
                    text: I18n.t("Anteprima (il formato di Apple non si può modificare)"); color: Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 12
                }
                Item { Layout.fillWidth: true }
                Text { visible: pdf.pageCount > 0; text: I18n.t("Pagina") + " " + (vista.currentPage + 1) + " " + I18n.t("di") + " " + pdf.pageCount; color: Tema.testoSecondario; font.family: Tema.font; font.pixelSize: 13 }
                Strumento { visible: !ed.immagine; testo: "−"; suggerimento: I18n.t("Rimpicciolisci"); onPremuto: vista.renderScale /= 1.2 }
                Pulsante { visible: !ed.immagine; text: Math.round(vista.renderScale * 100) + "%"; onClicked: vista.scaleToWidth(vista.width, vista.height) }
                Strumento { visible: !ed.immagine; testo: "+"; suggerimento: I18n.t("Ingrandisci"); onPremuto: vista.renderScale *= 1.2 }
                CampoRicerca {
                    id: cerca
                    visible: !ed.immagine
                    Layout.preferredWidth: 220
                    placeholderText: I18n.t("Cerca nel documento")
                    onTextChanged: vista.searchString = text
                    onAccepted: vista.searchForward()
                }
                Strumento { visible: !ed.immagine; simbolo: "stampa"; suggerimento: I18n.t("Stampa") + " (Ctrl+P)"; onPremuto: ed.avviso(ponte.chiama("stampa", [ed.file]).messaggio) }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Tema.bordo }
        }
        PdfMultiPageView {
            id: vista
            visible: !ed.immagine
            Layout.fillWidth: true
            Layout.fillHeight: true
            document: pdf
        }
        Image {
            visible: ed.immagine
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 24
            source: ed.immagine ? "file://" + ed.file : ""
            fillMode: Image.PreserveAspectFit
        }
    }
}
