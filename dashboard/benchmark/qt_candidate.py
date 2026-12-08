"""Optional QML candidate; install PySide6 only in a separate test environment."""
import argparse
import json
import sys
from pathlib import Path

from dashboard.benchmark.fixture import digest, serialized


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke', action='store_true', help='Run explicit GUI functional diagnostic and exit')
    args = parser.parse_args(argv)
    try:
        from PySide6.QtCore import QTimer, QUrl
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine
        from PySide6.QtQuickControls2 import QQuickStyle
    except ImportError as exc:
        raise SystemExit("PySide6 is not installed in the isolated benchmark environment.") from exc

    app = QGuiApplication(sys.argv[:1])
    # Use a customizable style before any QML controls are loaded.
    QQuickStyle.setStyle("Basic")
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("fixtureJson", serialized())
    engine.rootContext().setContextProperty("fixtureHash", digest()[:12])
    engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name("candidate.qml").resolve())))
    if not engine.rootObjects():
        raise SystemExit("QML failed to load")
    if args.smoke:
        root = engine.rootObjects()[0]
        result = {"error": "GUI smoke did not complete"}

        def check():
            try:
                outcome = root.runFunctionalSmoke()
                if not outcome:
                    raise RuntimeError("QML navigation or workload check failed")
                result.pop("error", None)
            except Exception as exc:
                result["error"] = str(exc)
            finally:
                app.quit()

        QTimer.singleShot(250, check)
        QTimer.singleShot(10000, app.quit)
        app.exec()
        if "error" in result:
            raise SystemExit(result["error"])
        print(json.dumps({"candidate": "pyside6", "status": "GUI_FUNCTIONAL_SMOKE",
                          "fixture_sha256": digest(), "views_checked": 12, "rows": 100,
                          "points": 1000, "frames_checked": 2,
                          "rendered_frame_timing_measured": False,
                          "framework_selected": None, "operational_authority": False}))
        return 0
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
