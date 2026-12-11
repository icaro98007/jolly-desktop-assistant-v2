import ctypes
import ctypes.wintypes as wintypes
import threading
import time
from datetime import datetime
from pathlib import Path

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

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
WM_HOTKEY = 0x0312
PM_REMOVE = 0x0001
HOTKEY_ID_B = 9001
HOTKEY_ID_M = 9002
CF_UNICODETEXT = 13


def _esperar_soltar_teclas(timeout: float = 0.6):
    inicio = time.monotonic()
    while (time.monotonic() - inicio) < timeout:
        ctrl_abajo = user32.GetAsyncKeyState(VK_CONTROL) & 0x8000
        alt_abajo = user32.GetAsyncKeyState(VK_ALT) & 0x8000
        shift_abajo = user32.GetAsyncKeyState(VK_SHIFT) & 0x8000
        if not (ctrl_abajo or alt_abajo or shift_abajo):
            break
        time.sleep(0.02)


def _copiar_seleccion_activa():
    try:
        _esperar_soltar_teclas()
        user32.keybd_event(VK_ALT, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_SHIFT, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_B, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_M, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.06)
        user32.keybd_event(VK_CONTROL, 0, 0, 0)
        user32.keybd_event(VK_C, 0, 0, 0)
        time.sleep(0.05)
        user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.18)
    except Exception:
        pass


def leer_portapapeles_seguro(max_chars: int = 3500) -> str:
    try:
        if not user32.OpenClipboard(None):
            return ""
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
    p = Path(r"D:\Mascota\ultimo_estado_copilot.txt")
    if p.exists():
        try:
            return p.read_text(encoding="utf-8").strip()[:1000]
        except Exception:
            return ""
    return ""


def construir_prompt_copilot() -> tuple[str, dict]:
    ctx = obtener_ventana_activa()
    _copiar_seleccion_activa()
    clip = leer_portapapeles_seguro()
    estado_bruma = _leer_estado_bruma()
    titulo_seguro = ctx["titulo"] or "Sin titulo"
    encabezado = (
        "[MODO COPILOT - CONTEXTO ACTIVO]\n"
        f"Ventana activa: {titulo_seguro} (entorno: {ctx['entorno']})\n"
    )
    if estado_bruma:
        encabezado += f"Estado Bruma:\n{estado_bruma}\n"

    regla_final = (
        " Escribe solo la respuesta final en espanol en 2 o 3 oraciones cortas, "
        "sin razonamiento interno, sin viñetas ni encabezados."
    )

    if clip:
        prompt = (
            f"{encabezado}"
            f"Codigo o texto activo:\n```\n{clip}\n```\n"
            "Detecta el bug o punto clave y da la correccion o mejora directa."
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
        self.cooldown_seg = cooldown_seg
        self._activo = False
        self._ultimo_disparo = 0.0

    def iniciar_hotkey_global(self):
        if self._activo:
            return
        self._activo = True

        def _disparar():
            try:
                prompt, ctx = construir_prompt_copilot()
                if callable(self.on_hotkey_callback):
                    self.on_hotkey_callback(prompt, ctx)
            except Exception as exc:
                if callable(self.logger):
                    self.logger(f"Error construyendo prompt Copilot: {exc}")

        def _loop_hotkey():
            reg_b = user32.RegisterHotKey(None, HOTKEY_ID_B, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_B)
            reg_m = user32.RegisterHotKey(None, HOTKEY_ID_M, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_M)
            if callable(self.logger):
                activos = [k for k, ok in [("Ctrl+Alt+B", reg_b), ("Ctrl+Alt+M", reg_m)] if ok]
                self.logger("Hotkeys Copilot registradas: " + (", ".join(activos) if activos else "NINGUNA"))
            if not (reg_b or reg_m):
                return
            msg = wintypes.MSG()
            try:
                while self._activo:
                    res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                    if res in (0, -1):
                        break
                    if msg.message == WM_HOTKEY and msg.wParam in (HOTKEY_ID_B, HOTKEY_ID_M):
                        ahora = time.monotonic()
                        while user32.PeekMessageW(ctypes.byref(msg), None, WM_HOTKEY, WM_HOTKEY, PM_REMOVE):
                            pass
                        if (ahora - self._ultimo_disparo) >= self.cooldown_seg:
                            self._ultimo_disparo = ahora
                            threading.Thread(target=_disparar, daemon=True).start()
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
            finally:
                for reg, hk_id in [(reg_b, HOTKEY_ID_B), (reg_m, HOTKEY_ID_M)]:
                    if reg:
                        user32.UnregisterHotKey(None, hk_id)

        threading.Thread(target=_loop_hotkey, daemon=True).start()

    def detener(self):
        self._activo = False