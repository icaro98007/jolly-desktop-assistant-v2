import tkinter as tk
from tkinter import scrolledtext
import threading
import subprocess
import os
import io
import re
import time
import base64
import winsound
import requests
import numpy as np
import sounddevice as sd
import keyboard
import mss
from PIL import Image
import site

# Registrar rutas DLL de CUDA 12 (cublas64_12.dll / cudnn) antes de importar faster_whisper
for _site_dir in site.getsitepackages():
    for _sub in ("nvidia\\cublas\\bin", "nvidia\\cudnn\\bin", "torch\\lib"):
        _dll_path = os.path.join(_site_dir, _sub)
        if os.path.isdir(_dll_path):
            os.environ["PATH"] = _dll_path + os.pathsep + os.environ["PATH"]
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(_dll_path)

from faster_whisper import WhisperModel
from silero_vad import load_silero_vad

# ==========================================
# CONFIGURACIÓN DE BRUMA // AI-CORE v3.0
# ==========================================
WEBHOOK_URL = "http://localhost:6789/webhook/jolly"
SESSION_ID = "bruma_escritorio_hildebrando"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PIPER_EXE = os.path.join(BASE_DIR, "voces", "piper.exe")
PIPER_MODEL = os.path.join(BASE_DIR, "voces", "es_ES-davefx-medium.onnx")

SAMPLE_RATE = 16000
VAD_CHUNK = 512  # 32 ms a 16 kHz
VISION_TRIGGERS = (
    "pantalla", "ves", "mira", "imagen", "captura",
    "observa", "muestra", "analiza esto", "revisa esto", "que hay aqui", "qué hay aquí"
)

# Patrón flexible para captar "Bruma" incluso con variaciones leves de pronunciación
WAKE_REGEX = re.compile(r"\b(oye\s+|hola\s+)?(brum[ae]|brouma|pruma|gruma|bluma)\b[,.:;!?]*\s*", re.IGNORECASE)


class BrumaAssistant:
    def __init__(self, root):
        self.root = root
        self.root.title("BRUMA // AI-CORE v3.0")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.wm_attributes("-transparentcolor", "#010101")
        self.root.configure(bg="#010101")

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.win_w, self.win_h = 395, 415
        self.root.geometry(f"{self.win_w}x{self.win_h}+{sw - self.win_w - 30}+{sh - self.win_h - 70}")

        # Estados
        self.estado = "CARGANDO"
        self.emocion = "neutral"
        self.vision_activa = False
        self.perfil_activo = "copilot"
        self.manos_libres_activo = True
        self.esperando_comando_directo = False
        self.comando_expira_en = 0.0
        self.detectando_voz_ahora = False

        # Control de audio y procesos
        self.grabando_manual = False
        self.audio_manual_chunks = []
        self.hablando = False
        self.procesando = False
        self.piper_proc = None
        self.cerrando = False

        self.whisper_model = None
        self.vad_model = None

        self._construir_ui()
        self._registrar_atajos()

        threading.Thread(target=self._inicializar_motores, daemon=True).start()
        self._animar_avatar()

    # ==========================================
    # INTERFAZ CYBER-PET (TKINTER)
    # ==========================================
    def _construir_ui(self):
        self.canvas = tk.Canvas(
            self.root, width=self.win_w, height=195,
            bg="#010101", highlightthickness=0, cursor="fleur"
        )
        self.canvas.pack()

        # Clic izquierdo solo arrastra la ventana (no cierra)
        self.canvas.bind("<ButtonPress-1>", self._iniciar_arrastre)
        self.canvas.bind("<B1-Motion>", self._arrastrar)

        self.panel = tk.Frame(
            self.root, bg="#0f172a", bd=1, relief="solid",
            highlightbackground="#38bdf8", highlightthickness=1
        )
        self.panel.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        # Barra superior con botón explícito de cierre [✕]
        top_bar = tk.Frame(self.panel, bg="#0f172a")
        top_bar.pack(fill="x", padx=8, pady=(6, 2))

        self.lbl_titulo = tk.Label(
            top_bar, text="BRUMA // v3.0",
            fg="#38bdf8", bg="#0f172a", font=("Consolas", 9, "bold")
        )
        self.lbl_titulo.pack(side="left")

        self.btn_cerrar = tk.Button(
            top_bar, text="✕", command=self.cerrar_aplicacion,
            bg="#1e293b", fg="#cbd5e1", activebackground="#ef4444",
            activeforeground="white", relief="flat", font=("Consolas", 9, "bold"),
            cursor="hand2", padx=6
        )
        self.btn_cerrar.pack(side="right", padx=(6, 0))

        self.lbl_estado = tk.Label(
            top_bar, text="● CARGANDO IA",
            fg="#f59e0b", bg="#0f172a", font=("Consolas", 8, "bold")
        )
        self.lbl_estado.pack(side="right")

        # Área de chat
        self.chat_box = scrolledtext.ScrolledText(
            self.panel, height=7, bg="#0b1120", fg="#e2e8f0",
            font=("Segoe UI", 9), relief="flat", wrap="word", bd=0
        )
        self.chat_box.pack(fill="both", expand=True, padx=8, pady=4)
        self.chat_box.configure(state="disabled")

        # Barra inferior
        bottom_bar = tk.Frame(self.panel, bg="#0f172a")
        bottom_bar.pack(fill="x", padx=8, pady=(2, 8))

        self.entry = tk.Entry(
            bottom_bar, bg="#1e293b", fg="#f8fafc", insertbackground="#38bdf8",
            font=("Segoe UI", 9), relief="flat"
        )
        self.entry.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 6))
        self.entry.bind("<Return>", self._enviar_desde_input)

        self.btn_enviar = tk.Button(
            bottom_bar, text="➤", command=self._enviar_desde_input,
            bg="#0284c7", fg="white", relief="flat", width=3, cursor="hand2"
        )
        self.btn_enviar.pack(side="left", padx=2)

        self.btn_mic = tk.Button(
            bottom_bar, text="🎙️", command=self.toggle_manos_libres,
            bg="#0d9488", fg="white", relief="flat", width=3, cursor="hand2"
        )
        self.btn_mic.pack(side="left", padx=2)

        self.btn_vision = tk.Button(
            bottom_bar, text="👁️", command=self.toggle_vision,
            bg="#334155", fg="#94a3b8", relief="flat", width=3, cursor="hand2"
        )
        self.btn_vision.pack(side="left", padx=2)

    def _iniciar_arrastre(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def _arrastrar(self, event):
        x = self.root.winfo_x() + event.x - self._drag_x
        y = self.root.winfo_y() + event.y - self._drag_y
        self.root.geometry(f"+{x}+{y}")

    def _registrar_atajos(self):
        keyboard.add_hotkey("f2", self.toggle_grabacion_manual)
        keyboard.add_hotkey("f3", self.toggle_vision)
        keyboard.add_hotkey("f4", self.toggle_manos_libres)
        keyboard.add_hotkey("esc", self.detener_voz)
        keyboard.add_hotkey("ctrl+q", self.cerrar_aplicacion)

    def cerrar_aplicacion(self):
        self.cerrando = True
        self.hablando = False
        self.grabando_manual = False
        try:
            sd.stop()
            keyboard.unhook_all()
            if self.piper_proc and self.piper_proc.poll() is None:
                self.piper_proc.terminate()
        except Exception:
            pass
        self.root.destroy()
        os._exit(0)

    def _agregar_log(self, texto, limpiar=False):
        def _ui():
            if self.cerrando:
                return
            self.chat_box.configure(state="normal")
            if limpiar:
                self.chat_box.delete("1.0", tk.END)
            self.chat_box.insert(tk.END, texto + "\n")
            self.chat_box.see(tk.END)
            self.chat_box.configure(state="disabled")
        self.root.after(0, _ui)

    def _actualizar_estado(self, estado, color="#38bdf8"):
        self.estado = estado
        if not self.cerrando:
            self.root.after(0, lambda: self.lbl_estado.config(text=f"● {estado}", fg=color))

    # ==========================================
    # ANIMACIÓN DEL AVATAR CYBER-PET
    # ==========================================
    def _animar_avatar(self):
        if self.cerrando:
            return
        self.canvas.delete("all")
        cx, cy = self.win_w // 2, 102
        t = time.time()
        flotacion = int(np.sin(t * 3.0) * 4)
        cy += flotacion

        colores = {
            "CARGANDO": "#f59e0b",
            "GUARDIA: BRUMA": "#14b8a6",
            "ESCUCHANDO": "#22c55e",
            "PROCESANDO": "#a855f7",
            "HABLANDO": "#38bdf8",
            "MUTE": "#64748b",
            "ALERTA": "#ef4444"
        }
        neon = "#22c55e" if self.detectando_voz_ahora else colores.get(self.estado, "#38bdf8")

        radio_halo = 61 if self.detectando_voz_ahora else 56
        self.canvas.create_oval(
            cx - radio_halo, cy - radio_halo, cx + radio_halo, cy + radio_halo,
            outline=neon, width=1.5 if self.detectando_voz_ahora else 1, dash=(4, 4)
        )

        # Antena
        self.canvas.create_line(cx, cy - 45, cx, cy - 68, fill=neon, width=2)
        self.canvas.create_oval(cx - 5, cy - 73, cx + 5, cy - 63, fill=neon, outline="")

        # Orejas cyber-lobo
        self.canvas.create_polygon(cx - 42, cy - 18, cx - 54, cy - 46, cx - 22, cy - 36, fill="#1e293b", outline=neon, width=2)
        self.canvas.create_polygon(cx + 42, cy - 18, cx + 54, cy - 46, cx + 22, cy - 36, fill="#1e293b", outline=neon, width=2)

        # Cabeza y visor
        self.canvas.create_oval(cx - 46, cy - 42, cx + 46, cy + 42, fill="#0f172a", outline=neon, width=2.5)
        self.canvas.create_oval(cx - 35, cy - 22, cx + 35, cy + 20, fill="#020617", outline="#1e293b", width=1.5)

        # Ojos
        if self.emocion == "feliz":
            self.canvas.create_arc(cx - 24, cy - 12, cx - 8, cy + 4, start=0, extent=180, style="arc", outline=neon, width=3)
            self.canvas.create_arc(cx + 8, cy - 12, cx + 24, cy + 4, start=0, extent=180, style="arc", outline=neon, width=3)
        elif self.emocion == "sorprendido":
            self.canvas.create_oval(cx - 22, cy - 12, cx - 8, cy + 2, outline=neon, width=2.5)
            self.canvas.create_oval(cx + 8, cy - 12, cx + 22, cy + 2, outline=neon, width=2.5)
        else:
            self.canvas.create_oval(cx - 21, cy - 10, cx - 9, cy + 2, fill=neon, outline="")
            self.canvas.create_oval(cx + 9, cy - 10, cx + 21, cy + 2, fill=neon, outline="")

        # Boca
        if self.hablando:
            apertura = int(abs(np.sin(t * 18.0)) * 7) + 2
            self.canvas.create_oval(cx - 10, cy + 8 - apertura // 2, cx + 10, cy + 8 + apertura, fill=neon, outline="")
        else:
            self.canvas.create_line(cx - 12, cy + 10, cx + 12, cy + 10, fill=neon, width=2)

        self.canvas.create_oval(cx - 26, 178, cx + 26, 185, fill="#0f172a", outline="")
        self.root.after(45, self._animar_avatar)

    # ==========================================
    # INICIALIZACIÓN DE MOTORES LOCALES
    # ==========================================
    def _obtener_indice_microfono(self):
        try:
            default_in = sd.default.device[0]
            if default_in is not None and default_in >= 0:
                info = sd.query_devices(default_in)
                if info["max_input_channels"] > 0:
                    return default_in, info["name"]
            for idx, dev in enumerate(sd.query_devices()):
                if dev["max_input_channels"] > 0:
                    return idx, dev["name"]
        except Exception:
            pass
        return None, "Predeterminado"

    def _inicializar_motores(self):
        try:
            self._agregar_log("⚙️ Cargando Silero VAD y Whisper GPU...", limpiar=True)
            self.vad_model = load_silero_vad(onnx=True)
            self.whisper_model = WhisperModel("small", device="cuda", compute_type="float16")

            mic_idx, mic_name = self._obtener_indice_microfono()
            self._agregar_log(f"🎙️ Micrófono: {mic_name[:30]}")
            self._agregar_log("✅ Di 'Bruma' para hablar (✕ o Ctrl+Q para cerrar).")
            self._actualizar_estado("GUARDIA: BRUMA", "#14b8a6")

            threading.Thread(target=self._bucle_escucha_continua, args=(mic_idx,), daemon=True).start()
        except Exception as e:
            self._actualizar_estado("ALERTA", "#ef4444")
            self._agregar_log(f"❌ Error iniciando audio/IA: {e}")

    # ==========================================
    # FASE 4: ESCUCHA CONTINUA (WAKE WORD + VAD)
    # ==========================================
    def _bucle_escucha_continua(self, mic_idx):
        import torch

        buffer_voz = []
        en_discurso = False
        chunks_silencio = 0
        max_silencio_chunks = 30  # ~0.95 segundos de silencio para respuesta más ágil
        pre_buffer = []

        def callback_audio(indata, frames, time_info, status):
            nonlocal buffer_voz, en_discurso, chunks_silencio, pre_buffer

            if self.cerrando or not self.manos_libres_activo or self.grabando_manual or self.hablando or self.procesando:
                en_discurso = False
                self.detectando_voz_ahora = False
                buffer_voz.clear()
                pre_buffer.clear()
                return

            try:
                audio_f32 = indata[:, 0].copy()
                tensor_audio = torch.from_numpy(audio_f32)
                prob_voz = self.vad_model(tensor_audio, SAMPLE_RATE).item()

                if prob_voz > 0.45:
                    self.detectando_voz_ahora = True
                    if not en_discurso:
                        en_discurso = True
                        buffer_voz.extend(pre_buffer)
                        pre_buffer.clear()
                    buffer_voz.append(audio_f32)
                    chunks_silencio = 0
                else:
                    self.detectando_voz_ahora = False
                    if en_discurso:
                        buffer_voz.append(audio_f32)
                        chunks_silencio += 1
                        if chunks_silencio >= max_silencio_chunks:
                            en_discurso = False
                            chunks_silencio = 0
                            audio_completo = np.concatenate(buffer_voz)
                            buffer_voz.clear()
                            if len(audio_completo) > int(SAMPLE_RATE * 0.35):
                                threading.Thread(
                                    target=self._procesar_segmento_vad,
                                    args=(audio_completo,),
                                    daemon=True
                                ).start()
                    else:
                        pre_buffer.append(audio_f32)
                        if len(pre_buffer) > 15:  # ~480 ms pre-roll para no cortar la 'B' inicial
                            pre_buffer.pop(0)
            except Exception as err:
                print(f"Error callback VAD: {err}")

        try:
            with sd.InputStream(
                device=mic_idx,
                samplerate=SAMPLE_RATE,
                channels=1,
                blocksize=VAD_CHUNK,
                dtype="float32",
                callback=callback_audio
            ):
                while not self.cerrando:
                    if self.esperando_comando_directo and time.time() > self.comando_expira_en:
                        self.esperando_comando_directo = False
                        if self.manos_libres_activo and not self.procesando and not self.hablando:
                            self._actualizar_estado("GUARDIA: BRUMA", "#14b8a6")
                    time.sleep(0.1)
        except Exception as e:
            self._agregar_log(f"❌ Error abriendo micrófono: {e}")
            self._actualizar_estado("ALERTA", "#ef4444")

    def _procesar_segmento_vad(self, audio_np):
        if self.procesando or self.hablando or self.cerrando:
            return

        try:
            # initial_prompt guía a Whisper para reconocer correctamente el nombre "Bruma"
            segmentos, _ = self.whisper_model.transcribe(
                audio_np,
                language="es",
                beam_size=1,
                initial_prompt="Bruma, asistente técnico.",
                vad_filter=False
            )
            texto = " ".join(s.text.strip() for s in segmentos).strip()
            if not texto:
                return

            texto_limpio = re.sub(r"[^\w\sáéíóúüñÁÉÍÓÚÜÑ¿?¡!.,]", "", texto).strip()
            if not texto_limpio:
                return

            # Caso 0: Modo conversacion continua activo
            if getattr(self, 'modo_conversacion', False):
                sin_wake = WAKE_REGEX.sub('', texto_limpio, count=1).strip()
                orden_final = sin_wake if len(sin_wake) >= 2 else texto_limpio
                self.esperando_comando_directo = False
                self._despachar_orden_voz(orden_final)
                return

            # Caso A: Ya dijiste "Bruma" y está esperando tu pregunta/orden
            if self.esperando_comando_directo and time.time() <= self.comando_expira_en:
                self.esperando_comando_directo = False
                self._despachar_orden_voz(texto_limpio)
                return

            # Caso B: Buscar "Bruma" en la frase transcrita
            match = WAKE_REGEX.search(texto_limpio)
            if not match:
                # Feedback discreto para saber qué captó si no incluyó la palabra clave
                self._agregar_log(f"👂 (Oído sin clave): {texto_limpio}")
                return

            resto = WAKE_REGEX.sub("", texto_limpio, count=1).strip()

            if len(resto) < 2:
                self.esperando_comando_directo = True
                self.comando_expira_en = time.time() + 8.0
                self._actualizar_estado("ESCUCHANDO", "#22c55e")
                self._agregar_log("🎙️ Te escucho...")
                try:
                    winsound.Beep(880, 110)
                except Exception:
                    pass
            else:
                self._despachar_orden_voz(resto)

        except Exception as e:
            self._agregar_log(f"⚠️ Error Whisper: {e}")

    def _despachar_orden_voz(self, orden):
        _t_cmd = ''.join(c for c in orden.lower() if c.isalnum() or c.isspace()).strip()
        if any(k in _t_cmd for k in ['silencia microfono', 'silenciar microfono', 'desactiva microfono', 'desactivar microfono', 'mutear', 'duerme']):
            self.modo_conversacion = False
            self.soft_mute = True
            self.btn_mic.config(bg='#475569', text='💤')
            self._actualizar_estado('DURMIENDO', '#64748b')
            self._agregar_log('💤 Bruma durmiendo (di "Bruma despierta" para reactivar).')
            return
        if any(k in _t_cmd for k in ['desactiva pantalla', 'desactivar pantalla', 'apaga pantalla']):
            if self.vision_activa:
                self.root.after(0, self.toggle_vision)
            return
        if any(k in _t_cmd for k in ['activa pantalla', 'activar pantalla', 'enciende pantalla']):
            if not self.vision_activa:
                self.root.after(0, self.toggle_vision)
            return
        if any(k in _t_cmd for k in ['modo guardia', 'terminar conversacion', 'terminar conversación', 'descansa']):
            self.modo_conversacion = False
            self._actualizar_estado('GUARDIA: BRUMA', '#14b8a6')
            self._agregar_log('🛡️ Modo conversación cerrado. Vuelta a guardia.')
            return
        if any(k in _t_cmd for k in ['modo conversacion', 'modo conversación', 'hablemos', 'charlemos']):
            self.modo_conversacion = True
            if not self.manos_libres_activo:
                self.root.after(0, self.toggle_manos_libres)
            self._actualizar_estado('CONVERSACION CONTINUA', '#10b981')
            self._agregar_log('🗣️ Modo conversación continua activado.')
            return
        orden_lower = orden.lower()
        activar_vision_auto = any(trigger in orden_lower for trigger in VISION_TRIGGERS)
        usar_vision = self.vision_activa or activar_vision_auto

        if activar_vision_auto and not self.vision_activa:
            self._agregar_log("👁️ Visión activada automáticamente.")

        self._agregar_log(f"🧑 Tú: {orden}")
        self.enviar_a_n8n(orden, forzar_vision=usar_vision)

    # ==========================================
    # CONTROLES MANUALES (F2, F3, F4, ESC)
    # ==========================================
    def toggle_manos_libres(self):
        self.manos_libres_activo = not self.manos_libres_activo
        self.esperando_comando_directo = False
        if self.manos_libres_activo:
            self.btn_mic.config(bg="#0d9488", text="🎙️")
            self._actualizar_estado("GUARDIA: BRUMA", "#14b8a6")
            self._agregar_log("🎙️ Escucha continua activada ('Bruma').")
        else:
            self.btn_mic.config(bg="#475569", text="🔇")
            self._actualizar_estado("MUTE", "#64748b")
            self._agregar_log("🔇 Micrófono continuo silenciado.")

    def toggle_vision(self):
        self.vision_activa = not self.vision_activa
        if self.vision_activa:
            self.btn_vision.config(bg="#0284c7", fg="white")
            self._agregar_log("👁️ Modo Visión fijado para la próxima consulta.")
        else:
            self.btn_vision.config(bg="#334155", fg="#94a3b8")
            self._agregar_log("👁️ Modo Visión desactivado.")

    def toggle_grabacion_manual(self):
        if not self.grabando_manual:
            self.grabando_manual = True
            self.audio_manual_chunks = []
            self._actualizar_estado("ESCUCHANDO", "#22c55e")
            threading.Thread(target=self._grabar_manual_hilo, daemon=True).start()
        else:
            self.grabando_manual = False

    def _grabar_manual_hilo(self):
        def cb(indata, frames, time_info, status):
            if self.grabando_manual:
                self.audio_manual_chunks.append(indata[:, 0].copy())

        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=cb):
            while self.grabando_manual and not self.cerrando:
                time.sleep(0.05)

        if self.audio_manual_chunks and self.whisper_model:
            audio_np = np.concatenate(self.audio_manual_chunks)
            segmentos, _ = self.whisper_model.transcribe(audio_np, language="es", beam_size=2)
            texto = " ".join(s.text.strip() for s in segmentos).strip()
            if texto:
                self._despachar_orden_voz(texto)
            else:
                self._restaurar_estado_reposo()

    def _enviar_desde_input(self, event=None):
        texto = self.entry.get().strip()
        if not texto or self.procesando:
            return
        self.entry.delete(0, tk.END)
        self._agregar_log(f"🧑 Tú: {texto}")
        usar_vision = self.vision_activa or any(t in texto.lower() for t in VISION_TRIGGERS)
        self.enviar_a_n8n(texto, forzar_vision=usar_vision)

    # ==========================================
    # CAPTURA DE PANTALLA Y COMUNICACIÓN CON n8n
    # ==========================================
    def _capturar_pantalla_base64(self):
        with mss.mss() as sct:
            monitor = sct.monitors[1]
            raw = sct.grab(monitor)
            img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
            img.thumbnail((1280, 720), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=80)
            return base64.b64encode(buf.getvalue()).decode("utf-8")

    def _obtener_ventana_activa(self):
        try:
            import ctypes
            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                return buf.value.strip()
        except Exception:
            pass
        return ""

    def _leer_portapapeles_seguro(self, mensaje):
        triggers = [
            "esto", "este error", "este codigo", "este código", "lo que copie",
            "lo que copié", "portapapeles", "clipboard", "analiza", "revisa",
            "depura", "explica este", "corrige"
        ]
        msg_low = mensaje.lower()
        if not any(t in msg_low for t in triggers):
            return ""
        try:
            texto_clip = self.root.clipboard_get()
            if isinstance(texto_clip, str) and texto_clip.strip():
                return texto_clip.strip()[:4000]
        except Exception:
            pass
        return ""

    def _autocopiar_codigo(self, texto_resp):
        try:
            bloques = re.findall(r"```(?:[a-zA-Z0-9_+-]*)[\r\n]+(.*?)```", texto_resp, flags=re.DOTALL)
            if bloques:
                codigo = bloques[0].strip()
                if codigo:
                    def _set_clip():
                        self.root.clipboard_clear()
                        self.root.clipboard_append(codigo)
                        self.root.update()
                    self.root.after(0, _set_clip)
                    self._agregar_log("📋 Código copiado al portapapeles (Ctrl+V listo).")
        except Exception:
            pass

    def enviar_a_n8n(self, mensaje, forzar_vision=False):
        def _tarea():
            self.procesando = True
            self._actualizar_estado("PROCESANDO", "#a855f7")
            try:
                clip_ctx = self._leer_portapapeles_seguro(mensaje)
                if clip_ctx:
                    self._agregar_log(f"📎 Adjuntando portapapeles ({len(clip_ctx)} chars)...")
                payload = {
                    "mensaje": mensaje,
                    "session_id": SESSION_ID,
                    "ventana_activa": self._obtener_ventana_activa(),
                    "portapapeles": clip_ctx,
                    "perfil": getattr(self, "perfil_activo", "copilot")
                }
                if forzar_vision:
                    payload["imagen_base64"] = self._capturar_pantalla_base64()
                    if False: # vision persistente
                        self.vision_activa = False
                        self.root.after(0, lambda: self.btn_vision.config(bg="#334155", fg="#94a3b8"))

                resp = requests.post(WEBHOOK_URL, json=payload, timeout=90)
                resp.raise_for_status()
                data = resp.json()

                if isinstance(data, list) and data:
                    data = data[0]

                texto_resp = data.get("texto") or data.get("output") or str(data)
                self.emocion = data.get("emocion", "neutral")

                self._agregar_log(f"🐺 Bruma: {texto_resp}", limpiar=True)
                self._autocopiar_codigo(texto_resp)
                self._hablar_piper(texto_resp)

            except Exception as e:
                self.emocion = "sorprendido"
                self._actualizar_estado("ALERTA", "#ef4444")
                self._agregar_log(f"⚠️ Error de conexión con n8n: {e}")
            finally:
                self.procesando = False
                if not self.hablando:
                    self._restaurar_estado_reposo()

        threading.Thread(target=_tarea, daemon=True).start()

    # ==========================================
    # SÍNTESIS DE VOZ OFFLINE (PIPER TTS)
    # ==========================================
    def _hablar_piper(self, texto):
        texto_limpio = "".join(c for c in texto if c not in "*#_`~>[]").strip()
        if not texto_limpio:
            return

        self.hablando = True
        self._actualizar_estado("HABLANDO", "#38bdf8")

        try:
            import io, wave, winsound
            if os.path.exists(PIPER_EXE) and os.path.exists(PIPER_MODEL):
                self.piper_proc = subprocess.Popen(
                    [PIPER_EXE, "--model", PIPER_MODEL, "--output_raw"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                raw_audio, _ = self.piper_proc.communicate(input=texto_limpio.encode("utf-8"))

                if raw_audio and self.hablando and not self.cerrando:
                    buf = io.BytesIO()
                    with wave.open(buf, "wb") as wf:
                        wf.setnchannels(1)
                        wf.setsampwidth(2)
                        wf.setframerate(22050)
                        wf.writeframes(raw_audio)
                    winsound.PlaySound(buf.getvalue(), winsound.SND_MEMORY)
            else:
                env = os.environ.copy()
                env['BRUMA_TTS'] = texto_limpio
                ps_cmd = 'Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Rate = 1; $s.Speak($env:BRUMA_TTS); $s.Dispose()'
                self.piper_proc = subprocess.Popen(
                    ["powershell", "-NoProfile", "-Command", ps_cmd],
                    env=env,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                self.piper_proc.wait()
        except Exception as e:
            self._agregar_log(f"⚠️ Error TTS: {e}")
        finally:
            time.sleep(0.25)
            self.hablando = False
            self.piper_proc = None
            self._restaurar_estado_reposo()


    def detener_voz(self):
        self.hablando = False
        try:
            import winsound
            winsound.PlaySound(None, 0)
            sd.stop()
            if self.piper_proc and self.piper_proc.poll() is None:
                self.piper_proc.terminate()
        except Exception:
            pass
        self._restaurar_estado_reposo()

    def _restaurar_estado_reposo(self):
        if self.cerrando:
            return
        if getattr(self, "soft_mute", False):
            self._actualizar_estado("DURMIENDO", "#64748b")
        elif getattr(self, "modo_conversacion", False):
            self._actualizar_estado("CONVERSACION CONTINUA", "#10b981")
        elif self.manos_libres_activo:
            self._actualizar_estado("GUARDIA: BRUMA", "#14b8a6")
        else:
            self._actualizar_estado("MUTE", "#64748b")


if __name__ == "__main__":
    root = tk.Tk()
    app = BrumaAssistant(root)
    root.mainloop()