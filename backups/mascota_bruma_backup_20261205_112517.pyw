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
import sys
from pathlib import Path

MASCOTA_DIR = Path(r"D:\mascota")
if str(MASCOTA_DIR) not in sys.path:
    sys.path.append(str(MASCOTA_DIR))

from bruma_tts import BrumaVoiceAdapter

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
PIPER_MODEL = os.path.join(BASE_DIR, "voces", "es_AR-daniela-high.onnx")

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

        try:
            import receptor_biometria
            receptor_biometria.iniciar_servidor_biometria(8765)
            self._iniciar_vigilancia_biometrica()
        except Exception as _e_bio:
            print(f"Error puerto 8765: {_e_bio}")
        try:
            import receptor_biometria
            receptor_biometria.iniciar_servidor_biometria(8765)
            self._iniciar_vigilancia_biometrica()
        except Exception as _e_bio:
            print(f"Error puerto 8765: {_e_bio}")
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
        if getattr(self, "hablando", False) or (time.time() - getattr(self, "_ultimo_fin_voz", 0)) < 1.0:
            return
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
                self.comando_expira_en = time.time() + 20.0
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
        try:
            import vision_local
            b64, modo, tam = vision_local.capturar_optimizado_base64(solo_ventana_activa=True)
            self._agregar_log(f"👁️ Captura ({modo} {tam[0]}x{tam[1]}).")
            return b64
        except Exception as e:
            self._agregar_log(f"⚠️ Error captura visión: {e}")
            return None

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

    def _extraer_query_youtube(self, texto_raw):
        t = str(texto_raw or "").strip()
        # Quitar únicamente la palabra clave inicial y la palabra youtube/en youtube
        t = re.sub(r'^(?:bruma|oye|hey|hola)[\s,.:;-]+', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\b(?:en\s+)?youtube\b', ' ', t, flags=re.IGNORECASE)
        t = re.sub(r'^(?:pon|poner|coloca|colocar|reproduce|reproducir|busca|buscar|escuchar|abre|abrir)\b[\s,.:;-]*', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\b(?:y\s+que\s+se\s+reproduzca|que\s+se\s+reproduzca|y\s+reproduce|por\s+favor)\b', ' ', t, flags=re.IGNORECASE)
        res = re.sub(r'\s+', ' ', t).strip(' ,.:;-')
        return res

    def _abrir_youtube_directo(self, consulta):
        def _worker():
            try:
                import urllib.parse, webbrowser, shutil
                consulta_limpia = consulta.strip()
                video_id = None

                # Método 1 (Fiable): yt-dlp en modo búsqueda rápida (sin descargar)
                try:
                    import yt_dlp
                    ydl_opts = {
                        "quiet": True,
                        "no_warnings": True,
                        "extract_flat": True,
                        "default_search": "ytsearch1"
                    }
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        info = ydl.extract_info(f"ytsearch1:{consulta_limpia}", download=False)
                        entries = info.get("entries") if isinstance(info, dict) else None
                        if entries and len(entries) > 0 and entries[0].get("id"):
                            video_id = entries[0]["id"]
                except Exception:
                    pass

                # Método 2 (Respaldo): Scraping filtrado solo sobre videoRenderer reales
                if not video_id:
                    q = urllib.parse.quote_plus(consulta_limpia)
                    search_url = f"https://www.youtube.com/results?search_query={q}"
                    headers = {
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                        "Accept-Language": "es-CO,es;q=0.9"
                    }
                    r = requests.get(search_url, headers=headers, cookies={"CONSENT": "YES+cb"}, timeout=8)
                    ids = re.findall(r'"videoRenderer":\{"videoId":"([a-zA-Z0-9_-]{11})"', r.text)
                    if ids:
                        video_id = ids[0]

                if video_id:
                    video_url = f"https://www.youtube.com/watch?v={video_id}&autoplay=1"
                    webbrowser.open(video_url)
                    self._agregar_log(f"▶️ Reproduciendo en YouTube: {consulta_limpia}")
                else:
                    q = urllib.parse.quote_plus(consulta_limpia)
                    webbrowser.open(f"https://www.youtube.com/results?search_query={q}")
                    self._agregar_log(f"🌐 Abriendo búsqueda en YouTube: {consulta_limpia}")
            except Exception as e:
                self._agregar_log(f"⚠️ Error abriendo YouTube: {e}")
        threading.Thread(target=_worker, daemon=True).start()

    def _decir_local(self, texto):
        # Reservado para respuestas asíncronas sin bloquear reportes locales
        pass

    def _iniciar_vigilancia_biometrica(self):
        def _loop_bio():
            import time
            while not getattr(self, "cerrando", False):
                time.sleep(60)
                try:
                    if getattr(self, "hablando", False):
                        continue
                    import biometria_local
                    alerta = biometria_local.evaluar_alerta_proactiva()
                    if alerta:
                        self._agregar_log(f"⌚ Bruma (Bienestar): {alerta}")
                        self._hablar_piper(alerta)
                        self.hablando = False
                        self._ultimo_fin_voz = time.time()
                        self._restaurar_estado_reposo()
                except Exception:
                    pass
        threading.Thread(target=_loop_bio, daemon=True).start()

    def _analizar_vision_local(self, pregunta, solo_ventana=True):
        def _worker():
            try:
                import vision_local
                self._actualizar_estado("ANALIZANDO VISIÓN", "#a855f7")
                self._agregar_log("👁️ Analizando " + ("ventana activa" if solo_ventana else "pantalla completa") + " con gemma4:e4b...")
                resp, modo, tam = vision_local.analizar_pantalla_directo(pregunta, solo_ventana_activa=solo_ventana)
                if resp:
                    self._agregar_log(f"🐺 Bruma (Visión {tam[0]}x{tam[1]}):\n{resp}")
                    if hasattr(self, "_autocopiar_codigo"):
                        self._autocopiar_codigo(resp)
                    texto_voz = re.sub(r'```.*?```', ' Código copiado en pantalla. ', resp, flags=re.DOTALL)
                    texto_voz = re.sub(r'[^\w\s,.;:¿?¡!áéíóúÁÉÍÓÚñÑüÜ%-]', ' ', texto_voz)
                    texto_voz = re.sub(r'\s+', ' ', texto_voz).strip()
                    if texto_voz:
                        self._hablar_piper(texto_voz[:450])
                else:
                    self._agregar_log("⚠️ El modelo de visión no devolvió respuesta.")
            except Exception as e:
                self._agregar_log(f"⚠️ Error en visión local: {e}")
            finally:
                self.hablando = False
                self._ultimo_fin_voz = time.time()
                self._restaurar_estado_reposo()
        threading.Thread(target=_worker, daemon=True).start()


    def _mostrar_estado_sistema(self):
        def _worker():
            try:
                import entorno_local
                self._agregar_log("🔍 Consultando telemetría local...")
                reporte = entorno_local.obtener_estado_sistema()
                self._agregar_log(reporte)
                self._decir_local(reporte)
            except Exception as e:
                self._agregar_log(f"⚠️ Error consultando estado del sistema: {e}")
        threading.Thread(target=_worker, daemon=True).start()

    def _preparar_laboratorio(self):
        def _worker():
            try:
                import entorno_local
                entorno_local.preparar_entorno_laboratorio(log_callback=self._agregar_log)
                self._decir_local('Entorno de laboratorio verificado y listo.')
            except Exception as e:
                self._agregar_log(f"⚠️ Error preparando laboratorio: {e}")
        threading.Thread(target=_worker, daemon=True).start()

    def _listar_docs_rag(self):
        def _worker():
            try:
                import rag_local
                resumen = rag_local.listar_documentos()
                self._agregar_log(resumen)
            except Exception as e:
                self._agregar_log(f"⚠️ Error listando documentos RAG: {e}")
        threading.Thread(target=_worker, daemon=True).start()

    def _indexar_docs_rag(self):
        def _worker():
            try:
                import rag_local
                self._agregar_log("📚 Indexando documentos locales en rag_bruma.db...")
                res = rag_local.indexar_documentos()
                self._agregar_log(
                    f"✅ RAG actualizado: {res['indexados']} nuevos/modificados, "
                    f"{res['sin_cambios']} sin cambios, {res['eliminados']} eliminados "
                    f"({res['chunks_nuevos']} fragmentos)."
                )
                self._decir_local(f"Documentos indexados. {res['indexados']} archivos nuevos y {res['chunks_nuevos']} fragmentos guardados.")
            except Exception as e:
                self._agregar_log(f"⚠️ Error indexando RAG: {e}")
        threading.Thread(target=_worker, daemon=True).start()

    def _abrir_carpeta_docs(self):
        try:
            import os
            docs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs")
            os.makedirs(docs_dir, exist_ok=True)
            os.startfile(docs_dir)
            self._agregar_log(f"📂 Abriendo carpeta documental: {docs_dir}")
        except Exception as e:
            self._agregar_log(f"⚠️ Error abriendo docs: {e}")

    def _media_play_pause(self):
        try:
            import ctypes
            VK_MEDIA_PLAY_PAUSE = 0xB3
            KEYEVENTF_EXTENDEDKEY = 0x0001
            KEYEVENTF_KEYUP = 0x0002
            ctypes.windll.user32.keybd_event(VK_MEDIA_PLAY_PAUSE, 0, KEYEVENTF_EXTENDEDKEY, 0)
            ctypes.windll.user32.keybd_event(VK_MEDIA_PLAY_PAUSE, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
            self._agregar_log("⏯️ Play / Pausa multimedia ejecutado.")
        except Exception as e:
            self._agregar_log(f"⚠️ Error control multimedia: {e}")

    def _cerrar_pestana_navegador(self):
        try:
            import ctypes, time
            user32 = ctypes.windll.user32
            # Buscar ventana de navegador abierta (Chrome, Edge, Brave, Firefox)
            hwnd_target = None
            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
            def _enum_cb(hwnd, lparam):
                nonlocal hwnd_target
                if user32.IsWindowVisible(hwnd):
                    length = user32.GetWindowTextLengthW(hwnd)
                    if length > 0:
                        buff = ctypes.create_unicode_buffer(length + 1)
                        user32.GetWindowTextW(hwnd, buff, length + 1)
                        titulo = buff.value.lower()
                        if any(b in titulo for b in ["youtube", "chrome", "edge", "brave", "firefox", "opera"]):
                            hwnd_target = hwnd
                            return False
                return True
            user32.EnumWindows(WNDENUMPROC(_enum_cb), 0)
            if hwnd_target:
                user32.ShowWindow(hwnd_target, 9) # SW_RESTORE
                user32.SetForegroundWindow(hwnd_target)
                time.sleep(0.15)
                # Enviar Ctrl + W
                user32.keybd_event(0x11, 0, 0, 0) # Ctrl down
                user32.keybd_event(0x57, 0, 0, 0) # W down
                user32.keybd_event(0x57, 0, 2, 0) # W up
                user32.keybd_event(0x11, 0, 2, 0) # Ctrl up
                self._agregar_log("❎ Pestaña del navegador cerrada.")
            else:
                self._agregar_log("⚠️ No se detectó una ventana de navegador activa.")
        except Exception as e:
            self._agregar_log(f"⚠️ Error cerrando pestaña: {e}")

    def _yt_play_desde_texto(self, texto_raw):
        t = str(texto_raw or "").strip()
        t = re.sub(r'^(?:bruma|oye|hey|hola)[\s,.:;-]+', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\b(?:en\s+)?youtube\b', ' ', t, flags=re.IGNORECASE)
        t = re.sub(r'^(?:pon|poner|coloca|colocar|reproduce|reproducir|busca|buscar|escuchar|abre|abrir)\b[\s,.:;-]*', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\b(?:y\s+que\s+se\s+reproduzca|que\s+se\s+reproduzca|y\s+reproduce|por\s+favor)\b', ' ', t, flags=re.IGNORECASE)
        q = re.sub(r'\s+', ' ', t).strip(' ,.:;-')
        if not q:
            q = "Journey Separate Ways"
        self._agregar_log(f"🔎 Buscando en YouTube: {q}...")

        def _worker():
            try:
                import webbrowser, yt_dlp
                class _Silent:
                    def debug(self, m): pass
                    def warning(self, m): pass
                    def error(self, m): pass
                opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "logger": _Silent()}
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(f"ytsearch1:{q}", download=False)
                    entries = list(info.get("entries") or [])
                    if entries and entries[0].get("id"):
                        vid = entries[0]["id"]
                        titulo = entries[0].get("title") or q
                        webbrowser.open(f"https://www.youtube.com/watch?v={vid}&autoplay=1")
                        self._agregar_log(f"▶️ Reproduciendo: {titulo}")
                        return
                import urllib.parse
                webbrowser.open(f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(q)}")
            except Exception as e:
                self._agregar_log(f"⚠️ Error YouTube: {e}")

        threading.Thread(target=_worker, daemon=True).start()

    def _ejecutar_accion_remota(self, accion_obj, texto_resp=""):
        if not accion_obj or not isinstance(accion_obj, dict):
            return
        tipo = str(accion_obj.get("tipo", "")).strip().lower()
        param = str(accion_obj.get("parametro", "")).strip()

        try:
            if tipo == "reproducir_youtube":
                if param:
                    self._abrir_youtube_directo(param)
                return

            if tipo == "abrir_url":
                if "youtube.com" in param.lower() or "youtu.be" in param.lower():
                    q_real = self._extraer_query_youtube(getattr(self, "ultimo_mensaje", ""))
                    self._yt_play_desde_texto(getattr(self, "ultimo_mensaje", "") or param)
                    return
                if param.startswith(("http://", "https://")):
                    import webbrowser
                    webbrowser.open(param)
                    self._agregar_log(f"🌐 Abriendo URL: {param}")
                else:
                    self._agregar_log("⚠️ Acción bloqueada: URL no válida.")

            elif tipo == "guardar_snippet":
                snippets_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "snippets")
                os.makedirs(snippets_dir, exist_ok=True)
                param_norm = param.lower().replace("raya al piso", "_").replace("guion bajo", "_").replace("guión bajo", "_").replace(" ", "_")
                param_norm = re.sub(r'\.pj$', '.py', param_norm)
                nombre_limpio = re.sub(r'[^a-zA-Z0-9_.-]', '_', os.path.basename(param_norm)) or "snippet.txt"
                contenido = str(accion_obj.get("contenido", "")).strip()
                if not contenido:
                    bloques = re.findall(r"```(?:[a-zA-Z0-9_+-]*)[\r\n]+(.*?)```", texto_resp, flags=re.DOTALL)
                    contenido = bloques[0].strip() if bloques else texto_resp
                ruta_final = os.path.join(snippets_dir, nombre_limpio)
                with open(ruta_final, "w", encoding="utf-8") as f:
                    f.write(contenido)
                self._agregar_log(f"💾 Snippet guardado: snippets\\{nombre_limpio}")

            elif tipo == "abrir_carpeta":
                base_dir = os.path.dirname(os.path.abspath(__file__))
                permitidas = {
                    "raiz": base_dir,
                    "snippets": os.path.join(base_dir, "snippets"),
                    "backups": os.path.join(base_dir, "backups")
                }
                ruta = permitidas.get(param.lower())
                if ruta:
                    os.makedirs(ruta, exist_ok=True)
                    os.startfile(ruta)
                    self._agregar_log(f"📂 Abriendo carpeta: {param}")
                else:
                    self._agregar_log("⚠️ Carpeta fuera de la lista blanca.")
        except Exception as e:
            self._agregar_log(f"⚠️ Error ejecutando acción local: {e}")

    def enviar_a_n8n(self, mensaje, forzar_vision=False):
        _m_vis = str(mensaje).lower().strip()
        if any(k in _m_vis for k in ["mis pasos", "mi biometria", "mi biometría", "estado fisico", "estado físico", "como voy de pasos", "cómo voy de pasos"]):
            try:
                import biometria_local
                ctx_bio = biometria_local.obtener_contexto_biometrico()
                msg_bio = ctx_bio if ctx_bio else "Aún no hay datos recientes en estado_usuario.json."
                self._agregar_log(f"⌚ {msg_bio}")
            except Exception as e:
                self._agregar_log(f"⚠️ Error leyendo biometría: {e}")
            return
        
        _vis_triggers = [
            "mira mi pantalla", "mira la pantalla", "revisa mi pantalla", "revisa la pantalla",
            "analiza pantalla", "analiza la pantalla", "analiza mi pantalla", "analiza ventana",
            "mira la ventana", "revisa este error", "analiza este error", "que ves en pantalla",
            "qué ves en pantalla", "analiza este codigo", "analiza este código", "lee la terminal",
            "dime que ves", "dime qué ves", "toda la pantalla"
        ]
        if any(k in _m_vis for k in _vis_triggers):
            _toda = any(w in _m_vis for w in ["toda la pantalla", "pantalla completa", "escritorio completo"])
            self._analizar_vision_local(str(mensaje), solo_ventana=(not _toda))
            return
        self.ultimo_mensaje = mensaje
        _m_low = str(mensaje).lower().strip()
        if any(k in _m_low for k in ["limpia pantalla", "limpiar pantalla", "limpia chat", "limpiar chat", "borra pantalla", "borrar pantalla", "limpia ventana", "limpia consola"]):
            self.detener_voz()
            self._agregar_log("🧹 Pantalla limpia. Listo para continuar.", limpiar=True)
            self._restaurar_estado_reposo()
            return
        
        if any(k in _m_low for k in ["estado del sistema", "estado de la pc", "revisa recursos", "uso de gpu", "uso de ram", "estado del equipo"]):
            self._mostrar_estado_sistema()
            self._restaurar_estado_reposo()
            return
        if any(k in _m_low for k in ["prepara entorno", "preparar entorno", "entorno de laboratorio", "inicia laboratorio", "iniciar laboratorio", "modo trabajo"]):
            self._preparar_laboratorio()
            self._restaurar_estado_reposo()
            return
        
        if any(k in _m_low for k in ["lista documentos", "listar documentos", "que documentos tienes", "qué documentos tienes", "documentos indexados", "lista docs"]):
            self._listar_docs_rag()
            self._restaurar_estado_reposo()
            return
        if any(k in _m_low for k in ["indexa documentos", "indexar documentos", "actualiza documentos", "actualizar documentos", "indexa docs", "indexar docs", "actualiza memoria documental"]):
            self._indexar_docs_rag()
            self._restaurar_estado_reposo()
            return
        if any(k in _m_low for k in ["abre docs", "abrir docs", "abre documentos", "abrir documentos", "carpeta docs"]):
            self._abrir_carpeta_docs()
            self._restaurar_estado_reposo()
            return
        
        if any(k in _m_low for k in ["pausa", "pausar", "reanuda", "reanudar", "detener musica", "detener música", "play"]):
            if "youtube" not in _m_low:
                self._media_play_pause()
                self._restaurar_estado_reposo()
                return
        if any(k in _m_low for k in ["cierra pestaña", "cerrar pestaña", "cierra la pestaña", "cerrar la pestaña", "cierra pestana", "cerrar pestana"]):
            self._cerrar_pestana_navegador()
            self._restaurar_estado_reposo()
            return
        if "youtube" in str(mensaje).lower():
            self._yt_play_desde_texto(mensaje)
            self._restaurar_estado_reposo()
            return
        def _tarea():
            self.procesando = True
            self._actualizar_estado("PROCESANDO", "#a855f7")
            try:
                clip_ctx = self._leer_portapapeles_seguro(mensaje)
                if clip_ctx:
                    self._agregar_log(f"📎 Adjuntando portapapeles ({len(clip_ctx)} chars)...")
                _mensaje_rag = str(mensaje)
                _rag_triggers = ["segun mis documentos", "según mis documentos", "en mis documentos", "en mis apuntes", "segun mis apuntes", "según mis apuntes", "revisa mis archivos", "consulta docs", "en la documentacion", "en la documentación", "segun el manual", "según el manual"]
                _es_explicito = any(t in _mensaje_rag.lower() for t in _rag_triggers)
                if _es_explicito and len(_mensaje_rag.strip()) >= 12:
                    try:
                        import rag_local
                        _umbral = 0.35 if _es_explicito else 0.58
                        _ctx_rag = rag_local.buscar_contexto(_mensaje_rag, top_k=3, umbral=_umbral)
                        if _ctx_rag:
                            self._agregar_log("📑 Contexto documental local adjuntado" + (" (automático)." if not _es_explicito else "."))
                            _regla_rag = "\n\n[INSTRUCCIÓN RAG: Responde basándote prioritariamente en los DATOS_DOCUMENTALES adjuntos, citando el archivo fuente. Si el dato no está en los fragmentos, indícalo claramente sin inventar.]\n"
                            if "mensaje_completo" in locals():
                                mensaje_completo = mensaje_completo + _regla_rag + _ctx_rag
                            else:
                                _mensaje_rag = _mensaje_rag + _regla_rag + _ctx_rag
                    except Exception as _e_rag:
                        self._agregar_log(f"⚠️ Error consulta RAG: {_e_rag}")
                payload = {
                    "mensaje": _mensaje_rag,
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
                if "accion" in data:
                    self._ejecutar_accion_remota(data.get("accion"), texto_resp)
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
        wav_path: Path | None = None

        # Voz femenina directa con Piper (Daniela)
        # 2. Respaldo offline con Piper / System.Speech
        try:
            import io, wave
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
            self._ultimo_fin_voz = time.time()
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
        self._ultimo_fin_voz = time.time()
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