"""Opens the real window in both modes and saves a picture of each.

Run by CI, where it catches anything that only breaks once Windows is involved:
    python tests/open_app.py <folder>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication

from ui.main_window import MainWindow

folder = Path(sys.argv[1])
folder.mkdir(parents=True, exist_ok=True)
app = QApplication(sys.argv)

for mode in ("pc", "laptop"):
    window = MainWindow(initial_mode=mode)
    window.show()
    wait = QEventLoop()
    QTimer.singleShot(2500, wait.quit)
    wait.exec()
    assert window.grab().save(str(folder / f"{mode}.png")), mode
    window.close()
    print(f"{mode}: ok")
