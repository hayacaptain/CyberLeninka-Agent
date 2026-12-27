"""Warm Ollama and index saved papers in a single background worker."""
import logging
import os
import json
from threading import Event, Thread
from urllib.request import Request, urlopen
from .retrieval import chunks, fragment_text, vectors
from .storage import Library

pending = Event()

def warmup():
    payload = dict(model=os.getenv("OLLAMA_MODEL","qwen2.5:3b"), messages=[], stream=False,
                   options=dict(num_ctx=4096), keep_alive="30m")
    req = Request(os.getenv("OLLAMA_URL","http://127.0.0.1:11434").rstrip("/")+"/api/chat",
                  data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    with urlopen(req, timeout=120) as response:
        response.read()

def index_library(path):
    lib = Library(path)
    try:
        batch = []
        for row in chunks(lib.articles()):
            batch.append(fragment_text(row))
            if len(batch)==32:
                vectors(batch,lib.db)
                batch.clear()
        if batch:
            vectors(batch,lib.db)
    finally:
        lib.db.close()

def worker(path):
    try:
        warmup()
    except Exception as exc:
        logging.warning("Не удалось заранее загрузить модель: %s",exc)
    while True:
        pending.wait()
        pending.clear()
        try:
            index_library(path)
        except Exception as exc:
            logging.warning("Фоновая индексация прервана: %s",exc)

def start(path):
    pending.set()
    Thread(target=worker,args=(path,),daemon=True).start()
