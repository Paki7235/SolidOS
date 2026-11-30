// Tasto della barra degli strumenti degli editor: un simbolo o un testo corto, acceso o spento.
import QtQuick
import QtQuick.Controls
import SolidUI

Rectangle {
    id: t
    property string simbolo: ""
    property string testo: ""
    property bool attivo: false
    property bool grassetto: false
    property bool corsivo: false
    property bool sottolineato: false
    property string suggerimento: ""
    property bool abilitato: true
    signal premuto()
    implicitWidth: testo && !simbolo ? Math.max(34, etichetta.implicitWidth + 18) : 34
    implicitHeight: 34
    radius: 8
    opacity: abilitato ? 1 : 0.35
    color: attivo ? Qt.rgba(Tema.accento.r, Tema.accento.g, Tema.accento.b, 0.22) : (sopra.hovered && abilitato ? Tema.superficieAlta : "transparent")
    HoverHandler { id: sopra }
    Simbolo { visible: t.simbolo !== ""; anchors.centerIn: parent; nome: t.simbolo; lato: 18; colore: t.attivo ? Tema.accento : Tema.testo }
    Text {
        id: etichetta
        visible: t.simbolo === ""
        anchors.centerIn: parent
        text: t.testo
        color: t.attivo ? Tema.accento : Tema.testo
        font.family: t.testo === "fx" ? "serif" : Tema.font
        font.pixelSize: 15
        font.bold: t.grassetto; font.italic: t.corsivo; font.underline: t.sottolineato
    }
    MouseArea { anchors.fill: parent; enabled: t.abilitato; cursorShape: Qt.PointingHandCursor; onClicked: t.premuto() }
    ToolTip.visible: sopra.hovered && t.suggerimento !== ""; ToolTip.text: t.suggerimento; ToolTip.delay: 500
    Accessible.role: Accessible.Button; Accessible.name: suggerimento || testo
}
