import os
import io
import base64
import ctypes
from ctypes import wintypes
import requests
from PIL import ImageGrab, Image

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ULTIMA_CAPTURA_PATH = os.path.join(BASE_DIR, "ultima_captura.jpg")
OLLAMA_GEN_URL = "http://localhost:11434/api/generate"
VISION_MODEL = "gemma4:e4b"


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


def capturar_optimizado_base64(solo_ventana_activa=True, max_dim=1600):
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

    img.save(ULTIMA_CAPTURA_PATH, format="JPEG", quality=88, optimize=True)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return b64, modo, img.size


def analizar_pantalla_directo(pregunta_usuario, solo_ventana_activa=True):
    b64, modo, tam = capturar_optimizado_base64(solo_ventana_activa=solo_ventana_activa)
    prompt_sistema = (
        "Eres Bruma, asistente técnico experto en ingeniería de sistemas, ciberseguridad y desarrollo. "
        "Analiza la captura de pantalla adjunta con precisión quirúrgica. "
        "Si hay código, logs o errores de terminal, identifica la causa raíz exacta y entrega la solución directa. "
        "Responde en español, conciso y estructurado.\n\n"
        f"Solicitud del usuario: {pregunta_usuario}"
    )

    resp = requests.post(
        OLLAMA_GEN_URL,
        json={
            "model": VISION_MODEL,
            "prompt": prompt_sistema,
            "images": [b64],
            "stream": False,
            "options": {"temperature": 0.2, "num_ctx": 4096}
        },
        timeout=90
    )
    resp.raise_for_status()
    data = resp.json()
    texto = (data.get("response") or "").strip()
    return texto, modo, tam
