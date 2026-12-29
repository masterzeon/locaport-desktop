"""Desktop controls for the loopback server. Tk stays on the main thread."""

import logging
import os
import sys
import threading
import webbrowser
from contextlib import suppress
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import font, ttk
except ImportError:  # Minimal Python installations can still serve the web UI.
    tk = None

if __package__:
    from .app_info import APP_VERSION_NUMBER, ROOT
else:
    from app_info import APP_VERSION_NUMBER, ROOT

logger = logging.getLogger("LocaPort")


def install_launcher(executable, icon):
    """Opt-in Linux Applications entry for an extracted, relocatable ZIP."""
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    directory = Path(base) / "applications"
    target = directory / "com.github.masterzeon.locaport.desktop"
    if not str(executable).isprintable() or not str(icon).isprintable():
        raise ValueError("Choose a folder without control characters.")
    # Desktop Entry Exec has its own quoting and field codes. Escape those
    # before escaping backslashes for the outer key/value file.
    quoted = "".join("\\" + c if c in '\\$"`' else c for c in str(executable))
    command = quoted.replace("%", "%%").replace("\\", "\\\\")
    image = str(icon).replace("\\", "\\\\")
    directory.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "[Desktop Entry]\nType=Application\nName=LocaPort\n"
        f'Exec="{command}"\nIcon={image}\n'
        "Terminal=false\nStartupWMClass=Locaport\nCategories=Utility;\n",
        encoding="utf-8",
    )
    return target


def open_page(url):
    try:
        if webbrowser.open(url):
            return True
    except (OSError, webbrowser.Error):
        pass
    logger.warning("Open %s in your browser.", url)
    return False


class StatusWindow:
    def __init__(self, root, url, shutdown):
        self.root = root
        self.url = url
        self.shutdown = shutdown
        self.stopping = False
        root.withdraw()
        root.title("LocaPort")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        if sys.platform == "darwin":
            root.createcommand("::tk::mac::Quit", self.quit)
            root.createcommand("::tk::mac::ReopenApplication", self.show)

        icons = ROOT / "images"
        self.mark = tk.PhotoImage(file=icons / "status.png")
        self.tray = tk.PhotoImage(file=icons / "tray.png")
        # Finder and the Dock use the padded multi-resolution bundle icon.
        if sys.platform != "darwin" or not getattr(sys, "frozen", False):
            large = tk.PhotoImage(file=icons / "LocaPort.png")
            root.iconphoto(True, large, self.mark, self.tray)

        body = ttk.Frame(root, padding=(22, 18))
        body.grid()
        header = ttk.Frame(body)
        header.grid(sticky="ew")
        header.columnconfigure(1, weight=1)
        ttk.Label(header, image=self.mark).grid(row=0, column=0, rowspan=2)
        self.heading = font.nametofont("TkDefaultFont").copy()
        self.heading.configure(size=17, weight="bold")
        ttk.Label(header, text="LocaPort", font=self.heading).grid(
            row=0, column=1, sticky="w", padx=(12, 20)
        )
        ttk.Label(header, text=f"v{APP_VERSION_NUMBER}").grid(
            row=0, column=2, sticky="e"
        )
        self.status = ttk.Label(header, text="Local server running")
        self.status.grid(row=1, column=1, columnspan=2, sticky="w", padx=12)

        address = ttk.Entry(body, width=34, justify="center")
        address.insert(0, url)
        address.configure(state="readonly")
        address.grid(sticky="ew", pady=(18, 14), ipady=3)
        actions = ttk.Frame(body)
        actions.grid(sticky="ew")
        self.stop = ttk.Button(
            actions, text="Quit LocaPort", command=self.quit
        )
        self.stop.pack(side="left")
        self.open = ttk.Button(
            actions,
            text="Open in Browser",
            command=self.open_browser,
            default="active",
        )
        self.open.pack(side="right", padx=(12, 0))
        address.bind("<Return>", self.open_browser)

        # Tk 9 adds a menu bar / tray shortcut. The window is always usable,
        # including on older Tk and desktops without a tray host.
        with suppress(tk.TclError):
            show = root.register(self.show)
            root.tk.call(
                "tk",
                "systray",
                "create",
                "-image",
                self.tray,
                "-text",
                "LocaPort",
                "-button1",
                show,
                "-button3",
                show,
            )

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def open_browser(self, event=None):
        if not self.stopping:
            self.status.configure(
                text="Local server running"
                if open_page(self.url)
                else "Open the address below in your browser."
            )

    def quit(self):
        if self.stopping:
            return
        self.stopping = True
        self.open.state(["disabled"])
        self.stop.state(["disabled"])
        self.status.configure(text="Stopping local server…")
        self.shutdown()

    def run(self, running, launch_browser):
        def check_server():
            if not running():
                self.root.quit()
            else:
                self.root.after(200, check_server)

        self.root.deiconify()
        if launch_browser:
            self.root.after_idle(self.open_browser)
        self.root.after(200, check_server)
        self.root.mainloop()

    def close(self):
        with suppress(tk.TclError):
            self.root.tk.call("tk", "systray", "destroy")
        self.root.destroy()


def create_window(url, shutdown):
    if tk is None:
        logger.warning("Tk is unavailable. Use Exit in the browser.")
        return None
    try:
        root = tk.Tk(className="LocaPort")
    except tk.TclError:
        logger.warning("No desktop available. Use Exit in the browser.")
        return None
    try:
        return StatusWindow(root, url, shutdown)
    except Exception:
        root.destroy()
        raise


def run_server(server, cleanup, *, launch_browser=True, desktop=True):
    url = f"http://127.0.0.1:{server.server_port}"
    logger.info("LocaPort is running at %s", url)
    window = create_window(url, server.shutdown) if desktop else None

    def serve():
        try:
            server.serve_forever(poll_interval=0.2)
        finally:
            cleanup()

    if window is None:
        if launch_browser:
            open_page(url)
        serve()
        return

    # Browser Exit and desktop Quit both stop the same server. Keep Tk
    # responsive while the device worker clears the location and disconnects.
    worker = threading.Thread(target=serve, name="LocaPort HTTP")
    worker.start()
    try:
        window.run(worker.is_alive, launch_browser)
    finally:
        if worker.is_alive():
            server.shutdown()
        worker.join()
        window.close()
