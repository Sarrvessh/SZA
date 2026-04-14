"""
SZA — Desktop Launcher
Starts the Streamlit backend and opens a native window via PyWebView.
Usage: python desktop_launcher.py
"""
import sys
import os
import time
import subprocess
import socket

# Fix Windows terminal encoding for Unicode
if sys.platform == "win32":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

STREAMLIT_PORT = 8501
STREAMLIT_HOST = "localhost"


def _bootstrap_default_context() -> bool:
    """Load first local user into runtime context for background workers."""
    import sqlite3
    from core.config import DB_PATH
    from core.local_db import set_current_user_id, set_current_workspace_id, get_or_create_workspace

    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT id FROM users LIMIT 1").fetchone()
        conn.close()
        if not row:
            return False

        user_id = row["id"]
        set_current_user_id(user_id)
        ws_id = get_or_create_workspace(user_id)
        set_current_workspace_id(ws_id)
        return True
    except Exception as e:
        print(f"[SZA] Context bootstrap warning: {e}")
        return False


def find_free_port(start=9600, end=9699):
    """Find a free port in range."""
    for port in range(start, end):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("", port))
                return port
            except OSError:
                continue
    return start


def start_streamlit(port: int):
    """Start Streamlit server as a subprocess."""
    app_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
    cmd = [
        sys.executable, "-m", "streamlit", "run", app_path,
        "--server.port", str(port),
        "--server.address", STREAMLIT_HOST,
        "--server.headless", "true",
        "--browser.gatherUsageStats", "false",
        "--theme.base", "dark",
        "--theme.primaryColor", "#00f0ff",
        "--theme.backgroundColor", "#0a0e17",
        "--theme.secondaryBackgroundColor", "#111827",
        "--theme.textColor", "#f1f5f9",
    ]

    env = os.environ.copy()
    env["SZA_ENVIRONMENT"] = "desktop"

    process = subprocess.Popen(
        cmd, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    return process


def wait_for_server(port: int, timeout: int = 30):
    """Wait until the Streamlit server is ready."""
    import urllib.request
    start = time.time()
    while time.time() - start < timeout:
        try:
            urllib.request.urlopen(f"http://{STREAMLIT_HOST}:{port}/_stcore/health")
            return True
        except Exception:
            time.sleep(0.5)
    return False


def open_native_window(port: int):
    """Open a native desktop window using PyWebView."""
    try:
        import webview
        window = webview.create_window(
            title="∞ SZA — DevOps AI Command Center",
            url=f"http://{STREAMLIT_HOST}:{port}",
            width=1400,
            height=900,
            resizable=True,
            min_size=(1000, 600),
        )
        webview.start()
    except ImportError:
        print("PyWebView not installed. Opening in browser...")
        import webbrowser
        webbrowser.open(f"http://{STREAMLIT_HOST}:{port}")
        # Keep alive
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass


def main():
    print("""
    ╔══════════════════════════════════════════╗
    ║    ∞  S Z A                             ║
    ║    Desktop Launcher                       ║
    ║    Starting backend...                    ║
    ╚══════════════════════════════════════════╝
    """)

    port = find_free_port()
    print(f"[SZA] Starting on port {port}...")

    # Start Streamlit
    process = start_streamlit(port)

    # Initialize local runtime context for background workers.
    print("[SZA] Initializing local runtime context...")
    from core.local_db import init_db
    init_db()
    if _bootstrap_default_context():
        print("[SZA] Runtime context ready.")
    else:
        print("[SZA] No local user found yet; watcher will stay idle until login/setup.")

    # Start Gamified UI Watcher & SRE Bot
    try:
        from core.sre_watcher import SREWatcher
        sre_bot = SREWatcher(check_interval=300) # Ping every 5 minutes
        sre_bot.start()
        print("🛡️ Autonomous SRE Watcher Active.")
    except Exception as e:
        print("SRE Watcher warning:", e)

    if process.poll() is not None:
        print(f"[SZA] Streamlit exited early with code {process.returncode}")
        return

    print(f"Streamlit process successfully spawned on port {port}. Booting frontend view...")
    if wait_for_server(port):
        print(f"[SZA] Server ready at http://{STREAMLIT_HOST}:{port}")
    else:
        print("[SZA] WARNING: Server may not be ready yet")

    # Open window
    try:
        open_native_window(port)
    finally:
        print("[SZA] Shutting down...")
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        print("[SZA] Goodbye! ∞")


if __name__ == "__main__":
    main()
