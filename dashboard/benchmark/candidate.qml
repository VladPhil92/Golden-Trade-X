import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    visible: true
    width: 1050
    height: 720
    minimumWidth: 720
    minimumHeight: 480
    title: "GTX | Benchmark QML | SYNTHETIC"
    color: "#1A1D27"
    property var fixture: JSON.parse(fixtureJson)
    property int selected: 0
    property int frameIndex: 0

    // Explicit diagnostic only. No timing or display-driver certification.
    function runFunctionalSmoke() {
        if (navigation.count !== 12 || refreshCheck.checked)
            return false
        for (let i = 0; i < navigation.count; ++i) {
            const button = navigation.itemAt(i)
            if (!button || button.text !== fixture.views[i])
                return false
            window.selected = i
            if (viewTitle.text !== fixture.views[i])
                return false
        }
        for (const idx of [1, 0]) {
            window.frameIndex = idx
            const frame = fixture.frames[idx]
            if (rowsView.count !== 100 || frame.rows.length !== 100 || frame.points.length !== 1000)
                return false
            if (rowsView.model[0].value !== frame.rows[0].value)
                return false
            chart.requestPaint()
        }
        return true
    }

    Timer {
        interval: 1000
        repeat: true
        running: refreshCheck.checked
        onTriggered: {
            window.frameIndex = 1 - window.frameIndex
            chart.requestPaint()
        }
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 12
        ColumnLayout {
            Layout.alignment: Qt.AlignTop
            Repeater {
                id: navigation
                model: window.fixture.views
                Button {
                    required property int index
                    required property string modelData
                    Layout.fillWidth: true
                    text: modelData
                    onClicked: window.selected = index
                }
            }
            CheckBox {
                id: refreshCheck
                text: "Refresh 1 Hz"
                checked: false
                contentItem: Text {
                    text: refreshCheck.text
                    font: refreshCheck.font
                    color: "#F0EDE6"
                    leftPadding: refreshCheck.indicator.width + refreshCheck.spacing
                    verticalAlignment: Text.AlignVCenter
                }
            }
            Label { color: "#F0EDE6"; text: "Fixture: " + fixtureHash }
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Label { color: "#F0EDE6"; text: "SINTÉTICO · N/D cuenta · SIN ÓRDENES" }
            Label {
                id: viewTitle
                color: "#F0EDE6"
                text: window.fixture.views[window.selected]
                font.pixelSize: 22
            }
            Canvas {
                id: chart
                Layout.fillWidth: true
                Layout.preferredHeight: 200
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                onPaint: {
                    const ctx = getContext("2d")
                    ctx.fillStyle = "#1A1D27"
                    ctx.fillRect(0, 0, width, height)
                    const points = window.fixture.frames[window.frameIndex].points
                    ctx.beginPath()
                    ctx.strokeStyle = "#C6A36D"
                    ctx.lineWidth = 2
                    for (let i = 0; i < points.length; ++i) {
                        const x = i * Math.max(width - 1, 1) / (points.length - 1)
                        const y = (100 - points[i]) * Math.max(height - 1, 1) / 100
                        if (i === 0) ctx.moveTo(x, y)
                        else ctx.lineTo(x, y)
                    }
                    ctx.stroke()
                }
            }
            RowLayout {
                Label { color: "#F0EDE6"; text: "ID sintético"; Layout.fillWidth: true }
                Label { color: "#F0EDE6"; text: "Valor arbitrario"; Layout.fillWidth: true }
            }
            ListView {
                id: rowsView
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: window.fixture.frames[window.frameIndex].rows
                ScrollBar.vertical: ScrollBar {}
                delegate: RowLayout {
                    required property var modelData
                    width: ListView.view.width
                    height: 26
                    Label { color: "#F0EDE6"; text: modelData.id; Layout.fillWidth: true }
                    Label { color: "#F0EDE6"; text: modelData.value.toString(); Layout.fillWidth: true }
                }
            }
        }
    }
}
