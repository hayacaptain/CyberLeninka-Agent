#!/usr/bin/python3
"""Ubuntu launcher. GTK runs as the current user, never under sudo."""
import os
import shutil
import subprocess
import threading
import time
import urllib.request
from urllib.parse import urlsplit
from pathlib import Path
import gi
gi.require_version("Gtk","3.0")
gi.require_version("WebKit2","4.1")
from gi.repository import Gtk, WebKit2, GLib

ROOT = Path(__file__).resolve().parents[1]
HOME = "http://127.0.0.1:8765/"
os.chdir(ROOT)
GLib.set_application_name("КиберЛенинка Агент")
window = Gtk.Window(title="КиберЛенинка Агент")
window.set_default_size(1120,790)
window.set_icon_from_file(str(ROOT/"desktop/icon.png"))
window.connect("destroy", Gtk.main_quit)
stack = Gtk.Stack()
window.add(stack)
label = Gtk.Label(label="КиберЛенинка Агент\n\nПроверяю локальный сервер…")
label.set_line_wrap(True)
label.set_max_width_chars(75)
label.set_selectable(True)
label.set_justify(Gtk.Justification.CENTER)
stack.add_named(label,"status")
view = WebKit2.WebView()
stack.add_named(view,"app")

def navigation(browser,decision,kind):
    if kind not in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION, WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
        return False
    uri = decision.get_navigation_action().get_request().get_uri()
    if uri.startswith(HOME):
        return False
    decision.ignore()
    if urlsplit(uri).scheme=="https" and urlsplit(uri).hostname=="cyberleninka.ru":
        Gtk.show_uri_on_window(window,uri,0)
    return True

view.connect("decide-policy",navigation)
def ready():
    try:
        with urllib.request.urlopen(HOME,timeout=2) as res:
            return res.geturl()==HOME and "КиберЛенинка Агент" in res.read(10000).decode()
    except (OSError,ValueError):
        return False

def display():
    stack.set_visible_child_name("app")
    view.load_uri(HOME)
    view.grab_focus()

def start():
    try:
        if not ready():
            docker=shutil.which("docker")
            if not docker:
                raise RuntimeError("Установи Docker с Compose.")
            cmd=[docker,"compose","--project-directory",str(ROOT),"-f",str(ROOT/"compose.yaml"),"up","-d","app"]
            if subprocess.run([docker,"info"],capture_output=True).returncode:
                cmd=["pkexec",*cmd]
            GLib.idle_add(label.set_text,"Запускаю Docker и Qwen…\nПри первом запуске загрузка может занять несколько минут.")
            proc=subprocess.run(cmd,capture_output=True,text=True)
            if proc.returncode:
                raise RuntimeError(proc.stderr[-700:] or "Запуск Docker отменён.")
            for _ in range(60):
                if ready():
                    break
                time.sleep(1)
            else:
                raise RuntimeError("Сервер на порту 8765 не ответил.")
        GLib.idle_add(display)
    except Exception as exc:
        GLib.idle_add(label.set_text,f"Не удалось открыть приложение.\n{exc}\n\nВ папке проекта выполни sudo docker compose up -d --build app и открой приложение снова.")

window.maximize()
window.show_all()
threading.Thread(target=start,daemon=True).start()
Gtk.main()
