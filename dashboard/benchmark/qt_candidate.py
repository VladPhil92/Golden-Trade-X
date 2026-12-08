"""Optional QML candidate; install PySide6 only in a separate test environment."""
import sys
from pathlib import Path

from dashboard.benchmark.fixture import digest, serialized


def main():
    try:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine
    except ImportError as exc:
        raise SystemExit("PySide6 is not installed in the isolated benchmark environment.") from exc

    app = QGuiApplication(sys.argv[:1])
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("fixtureJson", serialized())
    engine.rootContext().setContextProperty("fixtureHash", digest()[:12])
    engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name("candidate.qml").resolve())))
    if not engine.rootObjects():
        raise SystemExit("QML failed to load")
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
