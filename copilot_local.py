import ctypes
import ctypes.wintypes as wintypes
import threading
import time
from datetime import datetime
from pathlib import Path

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Firmas de API de Win32 para seguridad en 64 bits
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = wintypes.SHORT

user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
user32.keybd_event.restype = None

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL

user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL

user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE

kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p

kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL

user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND

user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int

user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL

user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL

user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL

user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.PeekMessageW.restype = wintypes.BOOL

user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.TranslateMessage.restype = wintypes.BOOL

user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = ctypes.c_long

user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL

kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
VK_B = 0x42
VK_M = 0x4D
VK_CONTROL = 0x11
VK_ALT = 0x12
VK_SHIFT = 0x10
VK_C = 0x43
KEYEVENTF_KEYUP = 0x0002
WM_QUIT = 0x0012
WM_HOTKEY = 0x0312
PM_REMOVE = 0x0001
HOTKEY_ID_B = 9001
HOTKEY_ID_M = 9002
CF_UNICODETEXT = 13

ESTADO_COPILOT_PATH = Path(r"D:\Mascota\ultimo_estado_copilot.txt")


def _esperar_soltar_teclas(timeout: float = 0.6):
    inicio = time.monotonic()
    while (time.monotonic() - inicio) < timeout:
        ctrl_abajo = user32.GetAsyncKeyState(VK_CONTROL) & 0x8000
        alt_abajo = user32.GetAsyncKeyState(VK_ALT) & 0x8000
        shift_abajo = user32.GetAsyncKeyState(VK_SHIFT) & 0x8000
        if not (ctrl_abajo or alt_abajo or shift_abajo):
            break
        time.sleep(0.02)


def _copiar_seleccion_activa(espera_post: float = 0.22):
    try:
        _esperar_soltar_teclas()
        for vk in (VK_ALT, VK_SHIFT, VK_CONTROL, VK_B, VK_M):
            user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.06)
        user32.keybd_event(VK_CONTROL, 0, 0, 0)
        user32.keybd_event(VK_C, 0, 0, 0)
        time.sleep(0.05)
        user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(espera_post)
    except Exception:
        pass


def leer_portapapeles_seguro(max_chars: int = 3500, reintentos: int = 3) -> str:
    for intento in range(max(1, reintentos)):
        try:
            if not user32.OpenClipboard(None):
                if intento < reintentos - 1:
                    time.sleep(0.03)
                continue
            try:
                handle = user32.GetClipboardData(CF_UNICODETEXT)
                if not handle:
                    return ""
                ptr = kernel32.GlobalLock(handle)
                if not ptr:
                    return ""
                try:
                    texto = ctypes.wstring_at(ptr) or ""
                finally:
                    kernel32.GlobalUnlock(handle)
            finally:
                user32.CloseClipboard()
            texto = texto.strip()
            return texto[:max_chars] + "\n...[truncado]" if len(texto) > max_chars else texto
        except Exception:
            if intento < reintentos - 1:
                time.sleep(0.03)
    return ""


def obtener_ventana_activa() -> dict:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return {"hwnd": 0, "titulo": "", "entorno": "general", "timestamp": datetime.now().isoformat()}
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    titulo = buf.value.strip()
    t_low = titulo.lower()
    if "visual studio code" in t_low:
        entorno = "vscode"
    elif any(k in t_low for k in ("powershell", "windows terminal", "cmd.exe")):
        entorno = "terminal"
    elif any(k in t_low for k in ("comfyui", "n8n", "ollama", "localhost", "127.0.0.1")):
        entorno = "ia_local"
    elif any(k in t_low for k in ("chrome", "edge", "firefox", "brave")):
        entorno = "navegador"
    else:
        entorno = "general"
    return {
        "hwnd": int(hwnd),
        "titulo": titulo,
        "entorno": entorno,
        "timestamp": datetime.now().isoformat(),
    }


def _leer_estado_bruma() -> str:
    if ESTADO_COPILOT_PATH.exists():
        try:
            return ESTADO_COPILOT_PATH.read_text(encoding="utf-8").strip()[:1000]
        except Exception:
            return ""
    return ""


def construir_prompt_copilot(hotkey_id: int = HOTKEY_ID_B) -> tuple[str, dict]:
    ctx = obtener_ventana_activa()
    ctx["hotkey"] = "Ctrl+Alt+M" if hotkey_id == HOTKEY_ID_M else "Ctrl+Alt+B"

    clip_antes = leer_portapapeles_seguro()
    # Evitar enviar Ctrl+C sobre consolas/terminales donde puede actuar como señal de interrupción
    if ctx["entorno"] != "terminal":
        _copiar_seleccion_activa()
    clip_despues = leer_portapapeles_seguro()

    seleccion_nueva = bool(clip_despues and clip_despues != clip_antes)
    clip_util = clip_despues if seleccion_nueva else ""
    ctx["seleccion_capturada"] = seleccion_nueva
    ctx["tiene_portapapeles_previo"] = bool(clip_antes)

    estado_bruma = _leer_estado_bruma()
    titulo_seguro = ctx["titulo"] or "Sin titulo"
    encabezado = (
        "[MODO COPILOT - CONTEXTO ACTIVO]\n"
        f"Ventana activa: {titulo_seguro} (entorno: {ctx['entorno']}, atajo: {ctx['hotkey']})\n"
    )
    if estado_bruma:
        encabezado += f"Estado Bruma:\n{estado_bruma}\n"

    regla_final = (
        " Escribe solo la respuesta final en espanol en 2 o 3 oraciones cortas, "
        "sin razonamiento interno, sin viñetas ni encabezados."
    )

    if clip_util:
        prompt = (
            f"{encabezado}"
            f"Codigo o texto seleccionado:\n```\n{clip_util}\n```\n"
            "Detecta el bug o punto clave y da la correccion o mejora directa."
            f"{regla_final}"
        )
    elif clip_antes:
        prompt = (
            f"{encabezado}"
            f"No hubo seleccion nueva en la ventana activa; ultimo texto en portapapeles:\n```\n{clip_antes}\n```\n"
            "Si parece codigo o error, indica el fallo y como corregirlo; si no, da una observacion breve para la ventana."
            f"{regla_final}"
        )
    else:
        prompt = (
            f"{encabezado}"
            f"Observacion breve para {titulo_seguro}."
            f"{regla_final}"
        )
    return prompt, ctx


class ObservadorCopilot:
    def __init__(self, on_hotkey_callback=None, logger=None, cooldown_seg: float = 1.5):
        self.on_hotkey_callback = on_hotkey_callback
        self.logger = logger
        self.cooldown_seg = max(0.2, float(cooldown_seg))
        self._activo = False
        self._ultimo_disparo = 0.0
        self._hilo_id = None
        self._lock = threading.Lock()

    def iniciar_hotkey_global(self):
        with self._lock:
            if self._activo:
                return
            self._activo = True

        def _disparar(hk_id: int):
            try:
                prompt, ctx = construir_prompt_copilot(hotkey_id=hk_id)
                if callable(self.on_hotkey_callback):
                    self.on_hotkey_callback(prompt, ctx)
            except Exception as exc:
                if callable(self.logger):
                    self.logger(f"Error construyendo prompt Copilot: {exc}")

        def _loop_hotkey():
            self._hilo_id = int(kernel32.GetCurrentThreadId())
            reg_b = user32.RegisterHotKey(None, HOTKEY_ID_B, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_B)
            err_b = kernel32.GetLastError() if not reg_b else 0
            reg_m = user32.RegisterHotKey(None, HOTKEY_ID_M, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_M)
            err_m = kernel32.GetLastError() if not reg_m else 0

            if callable(self.logger):
                activos = [k for k, ok in [("Ctrl+Alt+B", reg_b), ("Ctrl+Alt+M", reg_m)] if ok]
                detalle_err = []
                if not reg_b:
                    detalle_err.append(f"Ctrl+Alt+B err={err_b}")
                if not reg_m:
                    detalle_err.append(f"Ctrl+Alt+M err={err_m}")
                sufijo = f" ({', '.join(detalle_err)})" if detalle_err else ""
                self.logger(
                    "Hotkeys Copilot registradas: "
                    + (", ".join(activos) if activos else "NINGUNA")
                    + sufijo
                )

            if not (reg_b or reg_m):
                with self._lock:
                    self._activo = False
                    self._hilo_id = None
                return

            msg = wintypes.MSG()
            try:
                while self._activo:
                    res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                    if res in (0, -1):
                        break
                    if msg.message == WM_HOTKEY and msg.wParam in (HOTKEY_ID_B, HOTKEY_ID_M):
                        hk_pulsada = int(msg.wParam)
                        ahora = time.monotonic()
                        while user32.PeekMessageW(ctypes.byref(msg), None, WM_HOTKEY, WM_HOTKEY, PM_REMOVE):
                            pass
                        if (ahora - self._ultimo_disparo) >= self.cooldown_seg:
                            self._ultimo_disparo = ahora
                            threading.Thread(target=_disparar, args=(hk_pulsada,), daemon=True).start()
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
            finally:
                for reg, hk_id in [(reg_b, HOTKEY_ID_B), (reg_m, HOTKEY_ID_M)]:
                    if reg:
                        user32.UnregisterHotKey(None, hk_id)
                with self._lock:
                    self._hilo_id = None
                    self._activo = False

        threading.Thread(target=_loop_hotkey, daemon=True).start()

    def detener(self):
        with self._lock:
            self._activo = False
            tid = self._hilo_id
        if tid:
            user32.PostThreadMessageW(int(tid), WM_QUIT, 0, 0)