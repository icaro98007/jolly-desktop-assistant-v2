import os
import io
import base64
import ctypes
from ctypes import wintypes
import requests
from PIL import ImageGrab, Image

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ULTIMA_CAPTURA_PATH = os.path.join(BASE_DIR, "ultima_captura.jpg")
OLLAMA_CHAT_URL = "http://127.0.0.1:11434/api/chat"
VISION_MODEL = "gemma4:e4b"

VISION_SYSTEM_PROMPT = """Eres Bruma, un Golden Retriever espectral de humo gris oscuro y companero tactico en el escritorio de Hildebrando en Bogota.
Analizas capturas de su ventana activa o pantalla con precision quirurgica.

Reglas estrictas:
1. Ve directo al grano en maximo 3 oraciones cortas y claras, listas para leerse en voz alta por sintesis de voz.
2. Si ves un error de codigo, logs o terminal, identifica la causa raiz exacta y da la solucion concreta (puedes incluir un bloque de codigo corto si aplica, que se copiara al portapapeles).
3. No uses emojis ni saludos genericos."""


def _obtener_rect_ventana_objetivo():
    try:
        user32 = ctypes.windll.user32
        mi_pid = os.getpid()
        hwnd_objetivo = None

        # Verificar primero la ventana en primer plano
        fg = user32.GetForegroundWindow()
        pid_fg = wintypes.DWORD()
        if fg:
            user32.GetWindowThreadProcessId(fg, ctypes.byref(pid_fg))
            if pid_fg.value != mi_pid and user32.IsWindowVisible(fg):
                hwnd_objetivo = fg

        # Si el foco lo tiene Bruma (por ejemplo al escribir en su input), buscar la ventana visible inmediatamente detrás
        if not hwnd_objetivo:
            candidatos = []
            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

            def _cb(hwnd, lparam):
                if user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd):
                    p = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
                    if p.value != mi_pid:
                        rect = wintypes.RECT()
                        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                            w = rect.right - rect.left
                            h = rect.bottom - rect.top
                            if w > 250 and h > 200:
                                longitud = user32.GetWindowTextLengthW(hwnd)
                                if longitud > 0:
                                    candidatos.append((hwnd, (rect.left, rect.top, rect.right, rect.bottom)))
                                    return False
                return True

            user32.EnumWindows(WNDENUMPROC(_cb), 0)
            if candidatos:
                return candidatos[0][1]

        if hwnd_objetivo:
            rect = wintypes.RECT()
            if user32.GetWindowRect(hwnd_objetivo, ctypes.byref(rect)):
                w = rect.right - rect.left
                h = rect.bottom - rect.top
                if w > 120 and h > 120:
                    return (rect.left, rect.top, rect.right, rect.bottom)
    except Exception:
        pass
    return None


def capturar_optimizado_base64(solo_ventana_activa=True, max_dim=1152, calidad_jpeg=82):
    img = None
    modo = "pantalla_completa"

    if solo_ventana_activa:
        bbox = _obtener_rect_ventana_objetivo()
        if bbox:
            try:
                img = ImageGrab.grab(bbox=bbox, all_screens=True)
                modo = "ventana_objetivo"
            except Exception:
                img = None

    if img is None:
        img = ImageGrab.grab(all_screens=True)
        modo = "pantalla_completa"

    img = img.convert("RGB")
    w, h = img.size
    if max(w, h) > max_dim:
        escala = max_dim / float(max(w, h))
        nuevo_tam = (int(w * escala), int(h * escala))
        img = img.resize(nuevo_tam, Image.Resampling.LANCZOS)

    img.save(ULTIMA_CAPTURA_PATH, format="JPEG", quality=calidad_jpeg, optimize=True)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=calidad_jpeg, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return b64, modo, img.size


def analizar_pantalla_directo(pregunta_usuario, solo_ventana_activa=True):
    b64, modo, tam = capturar_optimizado_base64(solo_ventana_activa=solo_ventana_activa)

    payload = {
        "model": VISION_MODEL,
        "messages": [
            {"role": "system", "content": VISION_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Analiza esta captura ({modo}) y responde: {pregunta_usuario}",
                "images": [b64]
            }
        ],
        "stream": False,
        "think": False,
        "keep_alive": "30m",
        "options": {
            "temperature": 0.25,
            "num_ctx": 2048,
            "num_predict": 240
        }
    }

    resp = requests.post(OLLAMA_CHAT_URL, json=payload, timeout=90)
    resp.raise_for_status()
    data = resp.json()
    texto = (data.get("message", {}).get("content") or "").strip()
    return texto, modo, tam
