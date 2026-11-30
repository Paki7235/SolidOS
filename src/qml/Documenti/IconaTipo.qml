// Icona del tipo di documento: tessera colorata con il simbolo bianco (come sul telefono).
import QtQuick
import SolidUI

Rectangle {
    id: icona
    property string tipo: "testo"
    property int lato: 40
    width: lato; height: lato
    radius: lato * 0.28
    color: ({ testo: "#3B82F6", foglio: "#22C55E", presentazione: "#F59E0B", pdf: "#EF4444" })[tipo] || "#64748B"
    Simbolo {
        anchors.centerIn: parent
        nome: ({ testo: "doc-testo", foglio: "doc-foglio", presentazione: "doc-presentazione", pdf: "doc-pdf" })[icona.tipo] || "doc-altro"
        lato: Math.round(icona.lato * 0.58)
        colore: "#FFFFFF"
    }
}
