"""Keep Qt's linked libraries without importing the QML component catalog."""

from PyInstaller.utils.hooks.qt import add_qt6_dependencies

# The desktop uses Qt Widgets and WebEngine. It loads no QML documents.
# Collecting the whole QML tree also pulls in 3D, physics, charts and XR.
hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
