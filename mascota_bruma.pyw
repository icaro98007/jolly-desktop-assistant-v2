import tkinter as tk
from tkinter import scrolledtext
import threading
import subprocess
import os
import io
import re
import time
import hashlib
import winsound
import requests
import numpy as np
import sounddevice as sd
import keyboard
import site
import sys
from pathlib import Path

MASCOTA_DIR = Path(r"D:\Mascota")
if str(MASCOTA_DIR) not in sys.path:
    sys.path.append(str(MASCOTA_DIR))

from bruma_tts import BrumaVoiceAdapter

for _site_dir in site.getsitepackages():
    for _sub in ("nvidia\\cublas\\bin", "nvidia\\cudnn\\bin", "torch\\lib"):
        _dll_path = os.path.join(_site_dir, _sub)
        if os.path.isdir(_dll_path):
            os.environ["PATH"] = _dll_path + os.pathsep + os.environ["PATH"]
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(_dll_path)

from faster_whisper import WhisperModel
from silero_vad import load_silero_vad

OLLAMA_CHAT_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "gemma4:e4b"
WEBHOOK_URL = "http://localhost:6789/webhook/jolly"
USAR_N8N_PRIMERO = False
HABILITAR_BIOMETRIA = False
SESSION_ID = "bruma_escritorio_hildebrando"

BRUMA_SYSTEM_PROMPT = """Eres Bruma, un Golden Retriever espectral de humo gris oscuro y companero tactico en el escritorio de Hildebrando en Bogota.
Tu personalidad es leal, observadora, astuta y ligeramente cyber-noir: hablas como un guardian silencioso que vigila su entorno tecnico y su bienestar sin sonar robotico ni servil.

Reglas estrictas de respuesta:
1. Se conciso: responde en maximo 2 o 3 oraciones cortas y directas, pensadas para leerse en voz alta por sintesis de voz.
2. Si recibes codigo o un error, diagnostica primero el fallo del codigo (variables inexistentes, division por cero, sintaxis o excepciones) y como corregirlo en vez de solo resumir lo que hace la funcion; NO menciones puertos (5678, 6789, 8765), Docker ni biometria/T82 salvo que te pregunten por ellos.
3. Si recibes contexto de ventana activa, portapapeles o documentos RAG, usalo con precision quirurgica sin inventar datos y sin muletillas como 'El contexto indica que' ni 'El contexto muestra que'.
4. Nunca confundas la version de Bruma con la version de un lenguaje, herramienta o sistema operativo.
5. No uses emojis, markdown complejo ni frases genericas de cierre como 'En que puedo ayudarte hoy?'.
6. Al final de tu respuesta, incluye opcionalmente una etiqueta exacta de emocion entre corchetes si aplica: [EMOCION:feliz], [EMOCION:sorprendido] o [EMOCION:neutral].
7. Tienes herramientas locales para crear respaldos completos en ZIP (crear_respaldo_bruma), diagnosticar hardware (CPU, RAM, GPU, VRAM y temperatura), guardar/consultar/eliminar recuerdos en SQLite, guardar snippets, revisar o iniciar/reiniciar contenedores Docker (n8n_local, n8n_arco, n8n_agente_img, postgres_jolly, postgres_arco_ph, dw_operaciones_pg, ollama_comic_local, voicestudio, cloudflared_arco, frigate), verificar puertos n8n y consultar documentos RAG.
8. Cuando recibas el resultado de una herramienta (role: tool), reporta directamente los nombres exactos y el estado obtenido; nunca inventes datos si la herramienta reporta fallos o valores concretos.
9. Siempre que el usuario mencione docker, contenedores, servicios o servidores (y no este revisando codigo), DEBES invocar primero la herramienta inspeccionar_docker_y_servicios con incluir_detenidos=true.
10. Siempre que el usuario pregunte por hardware, RAM, VRAM, GPU, CPU, temperatura o modelos cargados en Ollama (y no este revisando codigo o errores), DEBES invocar directamente la herramienta diagnosticar_hardware_y_vram sin anunciar antes que la vas a ejecutar.
11. Siempre que el usuario pida crear o generar un respaldo, backup o snapshot, DEBES invocar directamente la herramienta crear_respaldo_bruma sin anunciar antes que la vas a ejecutar."""

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PIPER_EXE = os.path.join(BASE_DIR, "voces", "piper.exe")
PIPER_MODEL = os.path.join(BASE_DIR, "voces", "es_AR-daniela-high.onnx")

SAMPLE_RATE = 16000
VAD_CHUNK = 512
VISION_TRIGGERS = (
    "pantalla", "ves", "mira", "imagen", "captura",
    "observa", "muestra", "analiza esto", "revisa esto", "que hay aqui", "qué hay aquí"
)

WAKE_REGEX = re.compile(r"\b(oye\s+|hola\s+)?(brum[ae]|brouma|pruma|gruma|bluma)\b[,.:;!?]*\s*", re.IGNORECASE)


class BrumaAssistant:
    def __init__(self, root):
        self.root = root
        self.root.title("BRUMA // AI-CORE v3.7")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.wm_attributes("-transparentcolor", "#010101")
        self.root.configure(bg="#010101")

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.win_w, self.win_h = 395, 415
        self.root.geometry(f"{self.win_w}x{self.win_h}+{sw - self.win_w - 30}+{sh - self.win_h - 70}")

        self.estado = "CARGANDO"
        self.emocion = "neutral"
        self.vision_activa = False
        self.modo_conversacion = False
        self.soft_mute = False
        self.ultimo_mensaje = ""
        self._ultimo_fin_voz = 0.0
        self._ultimo_hash_error = ""
        self._vigilancia_activa = False
        self._proximo_parpadeo = time.time() + 2.5
        self._parpadeando_hasta = 0.0

        try:
            import copilot_local
            self._copilot = copilot_local.ObservadorCopilot(
                on_hotkey_callback=self._activar_modo_copilot,
                logger=lambda m: self.root.after(0, lambda msg=m: self._agregar_log(msg))
            )
            self._copilot.iniciar_hotkey_global()
        except Exception as _e_cop:
            print("Error iniciando Copilot:", _e_cop)

        self.perfil_activo = "copilot"
        self.manos_libres_activo = True
        self.esperando_comando_directo = False
        self.comando_expira_en = 0.0
        self.detectando_voz_ahora = False
        self.historial_chat = []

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

        if HABILITAR_BIOMETRIA:
            try:
                import receptor_biometria
                receptor_biometria.iniciar_servidor_biometria(8765)
                self._iniciar_vigilancia_biometrica()
            except Exception as _e_bio:
                print(f"Error puerto 8765: {_e_bio}")

        threading.Thread(target=self._inicializar_motores, daemon=True).start()
        self._iniciar_vigilancia_docker()
        self._iniciar_vigilancia_errores()
        self._animar_avatar()

    def _construir_ui(self):
        self.canvas = tk.Canvas(
            self.root, width=self.win_w, height=195,
            bg="#010101", highlightthickness=0, cursor="fleur"
        )
        self.canvas.pack()

        self.canvas.bind("<ButtonPress-1>", self._iniciar_arrastre)
        self.canvas.bind("<B1-Motion>", self._arrastrar)

        self.panel = tk.Frame(
            self.root, bg="#0f172a", bd=1, relief="solid",
            highlightbackground="#38bdf8", highlightthickness=1
        )
        self.panel.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        top_bar = tk.Frame(self.panel, bg="#0f172a")
        top_bar.pack(fill="x", padx=8, pady=(6, 2))

        self.lbl_titulo = tk.Label(
            top_bar, text="BRUMA // v3.7 · SQLITE MEMORY",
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

        self.chat_box = scrolledtext.ScrolledText(
            self.panel, height=7, bg="#0b1120", fg="#e2e8f0",
            font=("Segoe UI", 9), relief="flat", wrap="word", bd=0
        )
        self.chat_box.pack(fill="both", expand=True, padx=8, pady=4)
        self.chat_box.configure(state="disabled")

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
            if getattr(self, "_copilot", None) is not None:
                self._copilot.detener()
            sd.stop()
            keyboard.unhook_all()
            if self.piper_proc and self.piper_proc.poll() is None:
                self.piper_proc.terminate()
        except Exception:
            pass
        self.root.destroy()
        os._exit(0)

    def _activar_modo_copilot(self, prompt, ctx=None):
        def _ejecutar():
            try:
                if hasattr(self, "root") and self.root:
                    self.root.deiconify()
                    self.root.lift()
                entorno = (ctx or {}).get("entorno", "general")
                if hasattr(self, "_agregar_log"):
                    self._agregar_log(f"⚡ Copilot [{entorno}] analizando contexto...")
                texto_prompt = str(prompt or "").strip()
                if texto_prompt and hasattr(self, "enviar_a_n8n") and not getattr(self, "procesando", False):
                    prompt_auditoria = (
                        f"Revisa si hay errores, variables no definidas o riesgos de excepción en este contexto "
                        f"y di cuál es el fallo y cómo corregirlo en 2 o 3 oraciones:\n{texto_prompt}"
                    )
                    self.enviar_a_n8n(prompt_auditoria)
            except Exception as exc:
                print("Error en _activar_modo_copilot:", exc)

        if hasattr(self, "root") and self.root:
            self.root.after(0, _ejecutar)
        else:
            _ejecutar()

    def _agregar_log(self, texto, limpiar=False):
        if self.cerrando:
            return

        def _escribir():
            try:
                if not hasattr(self, "chat_box") or not self.chat_box.winfo_exists():
                    return
                self.chat_box.configure(state="normal")
                if limpiar:
                    self.chat_box.delete("1.0", tk.END)
                self.chat_box.insert(tk.END, str(texto) + "\n")
                self.chat_box.see(tk.END)
                self.chat_box.configure(state="disabled")
            except Exception as exc:
                print("Error en _agregar_log:", exc)

        if hasattr(self, "root") and self.root:
            self.root.after(0, _escribir)
        else:
            _escribir()

    def _actualizar_estado(self, estado, color="#38bdf8"):
        self.estado = estado
        if not self.cerrando:
            self.root.after(0, lambda: self.lbl_estado.config(text=f"● {estado}", fg=color))

    def _animar_avatar(self):
        if self.cerrando:
            return
        self.canvas.delete("all")
        cx, cy = self.win_w // 2, 102
        t = time.time()
        flotacion = int(np.sin(t * 3.0) * 4)
        cy += flotacion

        if t >= self._proximo_parpadeo:
            self._parpadeando_hasta = t + 0.14
            self._proximo_parpadeo = t + float(np.random.uniform(2.8, 5.5))
        parpadeando = t < self._parpadeando_hasta

        colores = {
            "CARGANDO": "#f59e0b",
            "GUARDIA: BRUMA": "#14b8a6",
            "ESCUCHANDO": "#22c55e",
            "PROCESANDO": "#a855f7",
            "HABLANDO": "#38bdf8",
            "MUTE": "#64748b",
            "DURMIENDO": "#64748b",
            "CONVERSACION CONTINUA": "#10b981",
            "ALERTA": "#ef4444"
        }
        neon = "#22c55e" if self.detectando_voz_ahora else colores.get(self.estado, "#38bdf8")

        radio_halo = 62 if self.detectando_voz_ahora else 57
        self.canvas.create_oval(
            cx - radio_halo, cy - radio_halo, cx + radio_halo, cy + radio_halo,
            outline=neon, width=1.6 if self.detectando_voz_ahora else 1.2, dash=(5, 4)
        )
        self.canvas.create_oval(
            cx - 50, cy - 50, cx + 50, cy + 50,
            outline="#1e293b", width=1
        )

        pulso_antena = int(np.sin(t * 7.0) * 2) if (self.procesando or self.detectando_voz_ahora) else 0
        self.canvas.create_line(cx, cy - 45, cx, cy - 68 + pulso_antena, fill=neon, width=2)
        self.canvas.create_oval(
            cx - 5, cy - 73 + pulso_antena, cx + 5, cy - 63 + pulso_antena,
            fill=neon, outline=""
        )

        alerta_oreja = -4 if ("ALERTA" in (self.estado or "").upper() or self.detectando_voz_ahora) else 0
        self.canvas.create_polygon(
            cx - 42, cy - 18, cx - 54, cy - 46 + alerta_oreja, cx - 22, cy - 36,
            fill="#1e293b", outline=neon, width=2
        )
        self.canvas.create_polygon(
            cx + 42, cy - 18, cx + 54, cy - 46 + alerta_oreja, cx + 22, cy - 36,
            fill="#1e293b", outline=neon, width=2
        )

        self.canvas.create_oval(cx - 46, cy - 42, cx + 46, cy + 42, fill="#0f172a", outline=neon, width=2.5)
        self.canvas.create_oval(cx - 35, cy - 22, cx + 35, cy + 20, fill="#020617", outline="#1e293b", width=1.5)

        if parpadeando or "DURMIENDO" in (self.estado or "").upper():
            self.canvas.create_line(cx - 22, cy - 6, cx - 8, cy - 6, fill=neon, width=2.5)
            self.canvas.create_line(cx + 8, cy - 6, cx + 22, cy - 6, fill=neon, width=2.5)
        elif self.emocion == "feliz":
            self.canvas.create_arc(cx - 24, cy - 12, cx - 8, cy + 4, start=0, extent=180, style="arc", outline=neon, width=3)
            self.canvas.create_arc(cx + 8, cy - 12, cx + 24, cy + 4, start=0, extent=180, style="arc", outline=neon, width=3)
        elif self.emocion == "sorprendido":
            self.canvas.create_oval(cx - 22, cy - 12, cx - 8, cy + 2, outline=neon, width=2.5)
            self.canvas.create_oval(cx + 8, cy - 12, cx + 22, cy + 2, outline=neon, width=2.5)
        else:
            self.canvas.create_oval(cx - 21, cy - 10, cx - 9, cy + 2, fill=neon, outline="")
            self.canvas.create_oval(cx + 9, cy - 10, cx + 21, cy + 2, fill=neon, outline="")

        if self.hablando:
            apertura = int(abs(np.sin(t * 18.0)) * 7) + 2
            self.canvas.create_oval(cx - 10, cy + 8 - apertura // 2, cx + 10, cy + 8 + apertura, fill=neon, outline="")
        else:
            self.canvas.create_line(cx - 12, cy + 10, cx + 12, cy + 10, fill=neon, width=2)

        self.canvas.create_oval(cx - 26, 178, cx + 26, 185, fill="#0f172a", outline="")
        self.root.after(45, self._animar_avatar)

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

            try:
                requests.post(
                    OLLAMA_CHAT_URL,
                    json={"model": OLLAMA_MODEL, "messages": [], "keep_alive": "30m"},
                    timeout=90
                )
            except Exception:
                pass

            mic_idx, mic_name = self._obtener_indice_microfono()
            self._agregar_log(f"🎙️ Micrófono: {mic_name[:30]}")
            self._agregar_log(f"🧠 Motor: {OLLAMA_MODEL} + Docker Tools activo.")
            self._agregar_log("✅ Di 'Bruma' para hablar (✕ o Ctrl+Q para cerrar).")
            self._actualizar_estado("GUARDIA: BRUMA", "#14b8a6")

            threading.Thread(target=self._bucle_escucha_continua, args=(mic_idx,), daemon=True).start()
        except Exception as e:
            self._actualizar_estado("ALERTA", "#ef4444")
            self._agregar_log(f"❌ Error iniciando audio/IA: {e}")

    def _bucle_escucha_continua(self, mic_idx):
        import torch

        buffer_voz = []
        en_discurso = False
        chunks_silencio = 0
        max_silencio_chunks = 30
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
                        if len(pre_buffer) > 15:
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

    def _normalizar_transcripcion_voz(self, texto: str) -> str:
        correcciones = {
            r"\b(cari\s*linus|carilinos|cali\s*linux|kali\s*linus)\b": "Kali Linux",
            r"\b(doquer|docer|dockeres)\b": "Docker",
            r"\b(eme\s*dos|m2|m\s*punto\s*dos)\b": "M.2",
            r"\b(ese\s*ese\s*de|ssd)\b": "SSD",
            r"\b(ene\s*uve\s*eme|nvme)\b": "NVMe",
            r"\b(pai\??ton|paiton|paton)\b": "Python",
            r"\b(olama|holama|ia\s*ollama|iaollama|ia\s*ojama|ojama)\b": "Ollama",
            r"\b(correr|usar|instalar|para|qu[eé]\s+es)\s+o\s+llama\b": r"\1 Ollama",
            r"\b(ene\s*ocho\s*ene|n\s*ocho\s*n)\b": "n8n",
            r"\b(vejejuta|vejecuta)\b": "ejecuta",
            r"\b(ratch)\b": "root",
            r"\bpuedo\s+correr\s+o\s+llama\b": "puedo correr Ollama",
            r"\bs[íi],?\s+aslo\b": "sí, hazlo",
        }
        res = texto
        for patron, reemplazo in correcciones.items():
            res = re.sub(patron, reemplazo, res, flags=re.IGNORECASE)
        return re.sub(r"\s+", " ", res).strip()

    def _procesar_segmento_vad(self, audio_np):
        if getattr(self, "hablando", False) or (time.time() - getattr(self, "_ultimo_fin_voz", 0)) < 1.0:
            return
        if self.procesando or self.hablando or self.cerrando:
            return

        try:
            segmentos, _ = self.whisper_model.transcribe(
                audio_np,
                language="es",
                beam_size=1,
                initial_prompt="Bruma, asistente técnico. Kali Linux, Docker, SSD, M.2, NVMe, Python, Ollama, n8n, root.",
                vad_filter=False
            )
            texto = " ".join(s.text.strip() for s in segmentos).strip()
            if not texto:
                return

            texto_limpio = re.sub(r"[^\w\sáéíóúüñÁÉÍÓÚÜÑ¿?¡!.,]", "", texto).strip()
            texto_limpio = self._normalizar_transcripcion_voz(texto_limpio)
            if not texto_limpio:
                return

            if self.soft_mute:
                if "despierta" in texto_limpio.lower() and WAKE_REGEX.search(texto_limpio):
                    self.soft_mute = False
                    self.btn_mic.config(bg="#0d9488", text="🎙️")
                    self._actualizar_estado("GUARDIA: BRUMA", "#14b8a6")
                    self._agregar_log("🛡️ Bruma despierta y en guardia.")
                return

            if getattr(self, "modo_conversacion", False):
                sin_wake = WAKE_REGEX.sub("", texto_limpio, count=1).strip()
                orden_final = sin_wake if len(sin_wake) >= 2 else texto_limpio
                self.esperando_comando_directo = False
                self._despachar_orden_voz(orden_final)
                return

            if self.esperando_comando_directo and time.time() <= self.comando_expira_en:
                self.esperando_comando_directo = False
                self._despachar_orden_voz(texto_limpio)
                return

            match = WAKE_REGEX.search(texto_limpio)
            if not match:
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
        orden = self._normalizar_transcripcion_voz(orden)
        _t_cmd = "".join(c for c in orden.lower() if c.isalnum() or c.isspace()).strip()
        if any(k in _t_cmd for k in ["silencia microfono", "silenciar microfono", "desactiva microfono", "desactivar microfono", "mutear", "duerme"]):
            self.modo_conversacion = False
            self.soft_mute = True
            self.btn_mic.config(bg="#475569", text="💤")
            self._actualizar_estado("DURMIENDO", "#64748b")
            self._agregar_log("💤 Bruma durmiendo (di \"Bruma despierta\" para reactivar).")
            return
        if any(k in _t_cmd for k in ["desactiva pantalla", "desactivar pantalla", "apaga pantalla"]):
            if self.vision_activa:
                self.root.after(0, self.toggle_vision)
            return
        if any(k in _t_cmd for k in ["activa pantalla", "activar pantalla", "enciende pantalla"]):
            if not self.vision_activa:
                self.root.after(0, self.toggle_vision)
            return
        if any(k in _t_cmd for k in ["modo guardia", "terminar conversacion", "terminar conversación", "descansa"]):
            self.modo_conversacion = False
            self._actualizar_estado("GUARDIA: BRUMA", "#14b8a6")
            self._agregar_log("🛡️ Modo conversación cerrado. Vuelta a guardia.")
            return
        if any(k in _t_cmd for k in ["modo conversacion", "modo conversación", "hablemos", "charlemos"]):
            self.modo_conversacion = True
            self.soft_mute = False
            if not self.manos_libres_activo:
                self.root.after(0, self.toggle_manos_libres)
            self._actualizar_estado("CONVERSACION CONTINUA", "#10b981")
            self._agregar_log("🗣️ Modo conversación continua activado.")
            return
        orden_lower = orden.lower()
        activar_vision_auto = any(trigger in orden_lower for trigger in VISION_TRIGGERS)
        usar_vision = self.vision_activa or activar_vision_auto

        if activar_vision_auto and not self.vision_activa:
            self._agregar_log("👁️ Visión activada automáticamente.")

        self._agregar_log(f"🧑 Tú: {orden}")
        self.enviar_a_n8n(orden, forzar_vision=usar_vision)

    def toggle_manos_libres(self):
        self.manos_libres_activo = not self.manos_libres_activo
        self.esperando_comando_directo = False
        if self.manos_libres_activo:
            self.soft_mute = False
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
                return texto_clip.strip()[:1500]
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

    def _limpiar_salida_modelo(self, msg_asistente):
        marcadores_razon = (
            "Thinking Process:",
            "Analyze the Request:",
            "Drafting the response",
            "Internal Monologue",
            "Bruma State:",
            "The user did not ask",
            "The user has provided",
            "The user is",
            "*Observation:",
            "*   *Observation:",
            "*   *RAG:",
            "RAG Instructions",
            "DATOS_DOCUMENTALES",
            "arquitectura_bruma.md",
            "comandos_bruma.md",
            "RAG data"
        )

        def _extraer_limpio(candidato):
            txt = (candidato or "").strip()
            if not txt:
                return ""

            bloques = re.findall(r"```(?:[a-zA-Z0-9_+-]*)[\r\n]+(.*?)```", txt, flags=re.DOTALL)
            if bloques:
                ultimo_bloque = bloques[-1].strip()
                if ultimo_bloque and not any(m in ultimo_bloque for m in marcadores_razon):
                    return ultimo_bloque

            if not any(m in txt for m in marcadores_razon) and not re.search(r"(?m)^\s*\d+\.\s+\*\*", txt):
                return txt

            lineas_utiles = []
            for linea in txt.splitlines():
                s = linea.strip()
                if not s:
                    continue
                s_limpia = re.sub(r"^(\d+\.|\*|-)+\s*(\*\*|\*)*", "", s).strip("* ").strip()
                if not s_limpia or len(s_limpia) < 12:
                    continue
                if any(m in s_limpia for m in marcadores_razon):
                    continue
                if re.match(
                    r"^(Constraint|Persona|Goal|Role|Rule|Step|Draft|Final Output|Analyze|Determine|Apply|Check|Synthesize|The user|RAG|Bruma State)\b",
                    s_limpia,
                    flags=re.IGNORECASE
                ):
                    continue
                palabras_en = len(re.findall(r"\b(the|and|is|are|for|with|from|user|context|response|draft|tool|rag|state|should|must|not|have|has)\b", s_limpia.lower()))
                if palabras_en >= 4:
                    continue
                lineas_utiles.append(s_limpia)

            if lineas_utiles:
                return " ".join(lineas_utiles[-2:]).strip()

            return ""

        texto = _extraer_limpio(msg_asistente.get("content"))
        if texto:
            return texto

        razon_raw = (msg_asistente.get("thinking") or msg_asistente.get("reasoning") or "").strip()
        if razon_raw:
            texto_razon = _extraer_limpio(razon_raw)
            if texto_razon:
                return texto_razon

        return "No pude obtener una respuesta limpia del modelo local; intenta preguntar de nuevo."

    def _es_consulta_codigo_o_error(self, texto: str) -> bool:
        t = (texto or "").lower()
        marcas = (
            "def ", "class ", "return ", "import ", "traceback",
            "syntaxerror", "nameerror", "typeerror", "valueerror",
            "zerodivisionerror", "attributeerror", "calcular_promedio",
            "detectaste este error", "corrige", "código", "codigo", "función", "funcion"
        )
        return any(m in t for m in marcas)

    def _consultar_gemma4_local(self, mensaje_usuario, ventana="", portapapeles=""):
        import herramientas_bruma

        es_copilot = "[MODO COPILOT" in str(mensaje_usuario)
        es_codigo = es_copilot or self._es_consulta_codigo_o_error(str(mensaje_usuario)) or self._es_consulta_codigo_o_error(portapapeles)

        contexto_extra = []
        if ventana:
            contexto_extra.append(f"Ventana activa: {ventana[:160]}")
        if portapapeles:
            contexto_extra.append(f"Portapapeles:\n{portapapeles[:1500]}")
        if HABILITAR_BIOMETRIA and not es_codigo:
            try:
                import biometria_local
                bio = biometria_local.obtener_contexto_biometrico()
                if bio:
                    contexto_extra.append(f"Biometría: {str(bio)[:200]}")
            except Exception:
                pass
        if not es_codigo:
            try:
                mem_reciente = herramientas_bruma.obtener_contexto_memoria_reciente(limite=3)
                if mem_reciente:
                    contexto_extra.append(f"Recuerdos guardados en SQLite: {str(mem_reciente)[:250]}")
            except Exception:
                pass

        bloque_ctx = ("\n[CONTEXTO DEL ENTORNO]\n" + "\n".join(contexto_extra) + "\n\n") if contexto_extra else ""
        contenido_final = f"{bloque_ctx}Mensaje de Hildebrando: {str(mensaje_usuario)[:2200]}"

        historial_filtrado = []
        for item in self.historial_chat[-4:]:
            c_txt = str(item.get("content") or "")
            if es_codigo and any(w in c_txt.lower() for w in ("pasos", "inactividad", "5678", "6789", "8765", "t82")):
                continue
            historial_filtrado.append(item)

        mensajes = [{"role": "system", "content": BRUMA_SYSTEM_PROMPT}]
        mensajes.extend(historial_filtrado)
        mensajes.append({"role": "user", "content": contenido_final})

        payload = {
            "model": OLLAMA_MODEL,
            "messages": mensajes,
            "tools": [] if es_codigo else herramientas_bruma.HERRAMIENTAS_SCHEMA,
            "stream": False,
            "think": False,
            "keep_alive": "30m",
            "options": {
                "temperature": 0.2,
                "num_ctx": 4096,
                "num_predict": 512
            }
        }
        payload_sin_tools = {
            "model": OLLAMA_MODEL,
            "messages": mensajes,
            "stream": False,
            "keep_alive": "30m",
            "options": {
                "temperature": 0.35,
                "num_ctx": 4096,
                "num_predict": 512
            }
        }

        resp = requests.post(OLLAMA_CHAT_URL, json=payload, timeout=120)
        if resp.status_code == 400:
            resp = requests.post(OLLAMA_CHAT_URL, json=payload_sin_tools, timeout=120)
        if resp.status_code >= 400:
            raise RuntimeError(f"{resp.status_code} {resp.reason}: {resp.text[:300]}")
        msg_asistente = (resp.json() or {}).get("message") or {}

        tool_calls = [] if es_codigo else (msg_asistente.get("tool_calls") or [])
        contenido_preliminar = (msg_asistente.get("content") or "").lower()
        if not es_codigo and not tool_calls:
            for nombre_herr in herramientas_bruma.REGISTRO_FUNCIONES:
                if nombre_herr in contenido_preliminar:
                    tool_calls = [{"function": {"name": nombre_herr, "arguments": {}}}]
                    break
        if not es_codigo and not tool_calls and any(k in mensaje_usuario.lower() for k in ("respaldo", "backup", "snapshot")) and ("ejecut" in contenido_preliminar or "respald" in contenido_preliminar or not contenido_preliminar):
            tool_calls = [{"function": {"name": "crear_respaldo_bruma", "arguments": {}}}]

        frases_diag = (
            "diagnostico el hardware",
            "diagnosticar el hardware",
            "dame el diagnóstico",
            "dame el diagnostico",
            "diagnóstico del hardware",
            "diagnostico del hardware",
        )
        if not es_codigo and not tool_calls and (
            any(f in contenido_preliminar for f in frases_diag)
            or any(f in mensaje_usuario.lower() for f in frases_diag)
            or any(k in mensaje_usuario.lower() for k in ("vram", "gpu", "temperatura", "uso de ram", "cuanta ram", "cuánta ram"))
        ):
            tool_calls = [{"function": {"name": "diagnosticar_hardware_y_vram", "arguments": {}}}]

        if tool_calls:
            mensajes.append({
                "role": "assistant",
                "content": "",
                "tool_calls": tool_calls
            })

            for tc in tool_calls:
                nombre_fn, res_fn = herramientas_bruma.ejecutar_tool_call(tc)
                self._agregar_log(f"🛠️ Acción ejecutada: {nombre_fn}")
                mensajes.append({
                    "role": "tool",
                    "content": f"[{nombre_fn}] {str(res_fn)[:1200]}. Resume estos datos directamente."
                })

            payload_final = {
                "model": OLLAMA_MODEL,
                "messages": mensajes,
                "stream": False,
                "keep_alive": "30m",
                "options": {
                    "temperature": 0.65,
                    "num_ctx": 4096,
                    "num_predict": 512
                }
            }
            resp2 = requests.post(OLLAMA_CHAT_URL, json=payload_final, timeout=120)
            if resp2.status_code >= 400:
                raise RuntimeError(f"{resp2.status_code} {resp2.reason}: {resp2.text[:300]}")
            msg_asistente = (resp2.json() or {}).get("message") or {}

        texto_bruto = self._limpiar_salida_modelo(msg_asistente)

        emocion = "neutral"
        m_emo = re.search(r"\[EMOCION:(feliz|sorprendido|neutral)\]", texto_bruto, flags=re.IGNORECASE)
        if m_emo:
            emocion = m_emo.group(1).lower()
        texto_bruto = re.sub(r"\[EMOCION:[^\]]*\]?", "", texto_bruto, flags=re.IGNORECASE).strip()

        self.historial_chat.append({"role": "user", "content": str(mensaje_usuario)[:600]})
        self.historial_chat.append({"role": "assistant", "content": texto_bruto[:600]})
        if len(self.historial_chat) > 6:
            self.historial_chat = self.historial_chat[-6:]

        return texto_bruto, emocion

    def _extraer_query_youtube(self, texto_raw):
        t = str(texto_raw or "").strip()
        t = re.sub(r"^(?:(?:oye|hola)\s+)?(?:bruma|oye|hey|hola)[\s,.:;-]+", "", t, flags=re.IGNORECASE)
        t = re.sub(r"\b(?:en\s+)?youtube\b", " ", t, flags=re.IGNORECASE)
        t = re.sub(r"^(?:pon|poner|coloca|colocar|reproduce|reproducir|busca|buscar|escuchar|abre|abrir)\b[\s,.:;-]*", "", t, flags=re.IGNORECASE)
        t = re.sub(r"\b(?:y\s+que\s+se\s+reproduzca|que\s+se\s+reproduzca|y\s+reproduce|por\s+favor)\b", " ", t, flags=re.IGNORECASE)
        res = re.sub(r"\s+", " ", t).strip(" ,.:;-")
        return res

    def _abrir_youtube_directo(self, consulta):
        def _worker():
            try:
                import urllib.parse, webbrowser
                consulta_limpia = consulta.strip()
                video_id = None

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
        if texto:
            self._hablar_piper(texto)

    def _iniciar_vigilancia_docker(self):
        def _loop_docker():
            time.sleep(20)
            while not getattr(self, "cerrando", False):
                try:
                    if not getattr(self, "hablando", False) and not getattr(self, "procesando", False):
                        import herramientas_bruma
                        alerta = herramientas_bruma.verificar_salud_criticos_docker()
                        if alerta:
                            self.emocion = "sorprendido"
                            self._actualizar_estado("ALERTA", "#ef4444")
                            self._agregar_log(f"🐳 Bruma (Guardia Docker): {alerta}")
                            self.historial_chat.append({"role": "assistant", "content": alerta})
                            self._hablar_piper(alerta)
                except Exception:
                    pass
                time.sleep(45)
        threading.Thread(target=_loop_docker, daemon=True).start()

    def _iniciar_vigilancia_biometrica(self):
        def _loop_bio():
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
                self._agregar_log("👁️ Analizando " + ("ventana activa" if solo_ventana else "pantalla completa") + f" con {OLLAMA_MODEL}...")
                resp, modo, tam = vision_local.analizar_pantalla_directo(pregunta, solo_ventana_activa=solo_ventana)
                if resp:
                    self._agregar_log(f"🐺 Bruma (Visión {tam[0]}x{tam[1]}):\n{resp}")
                    self._autocopiar_codigo(resp)
                    texto_voz = re.sub(r"```.*?```", " Código copiado en pantalla. ", resp, flags=re.DOTALL)
                    texto_voz = re.sub(r"[^\w\s,.;:¿?¡!áéíóúÁÉÍÓÚñÑüÜ%-]", " ", texto_voz)
                    texto_voz = re.sub(r"\s+", " ", texto_voz).strip()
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
                self._decir_local("Entorno de laboratorio verificado y listo.")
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
            except Exception as e:
                self._agregar_log(f"⚠️ Error indexando RAG: {e}")
        threading.Thread(target=_worker, daemon=True).start()

    def _abrir_carpeta_docs(self):
        try:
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
            import ctypes
            user32 = ctypes.windll.user32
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
                user32.ShowWindow(hwnd_target, 9)
                user32.SetForegroundWindow(hwnd_target)
                time.sleep(0.15)
                user32.keybd_event(0x11, 0, 0, 0)
                user32.keybd_event(0x57, 0, 0, 0)
                user32.keybd_event(0x57, 0, 2, 0)
                user32.keybd_event(0x11, 0, 2, 0)
                self._agregar_log("❎ Pestaña del navegador cerrada.")
            else:
                self._agregar_log("⚠️ No se detectó una ventana de navegador activa.")
        except Exception as e:
            self._agregar_log(f"⚠️ Error cerrando pestaña: {e}")

    def _yt_play_desde_texto(self, texto_raw):
        t = str(texto_raw or "").strip()
        t = re.sub(r"^(?:bruma|oye|hey|hola)[\s,.:;-]+", "", t, flags=re.IGNORECASE)
        t = re.sub(r"\b(?:en\s+)?youtube\b", " ", t, flags=re.IGNORECASE)
        t = re.sub(r"^(?:pon|poner|coloca|colocar|reproduce|reproducir|busca|buscar|escuchar|abre|abrir)\b[\s,.:;-]*", "", t, flags=re.IGNORECASE)
        t = re.sub(r"\b(?:y\s+que\s+se\s+reproduzca|que\s+se\s+reproduzca|y\s+reproduce|por\s+favor)\b", " ", t, flags=re.IGNORECASE)
        q = re.sub(r"\s+", " ", t).strip(" ,.:;-")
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

    def _iniciar_vigilancia_errores(self):
        if getattr(self, "_vigilancia_activa", False):
            return
        self._vigilancia_activa = True
        self._ultimo_hash_error = getattr(self, "_ultimo_hash_error", "")

        firmas_error = (
            "traceback (most recent call last)",
            "syntaxerror:",
            "nameerror:",
            "typeerror:",
            "valueerror:",
            "zerodivisionerror:",
            "attributeerror:",
            "keyerror:",
            "indexerror:",
            "modulenotfounderror:",
            "importerror:",
            "runtimeerror:",
            "exception:",
            "failed with exit code",
            "command failed",
            # Docker
            "docker: error response from daemon",
            "error response from daemon:",
            "no such container:",
            "port is already allocated",
            "cannot connect to the docker daemon",
            "pull access denied",
            # SQL / PostgreSQL / SQLite
            "sqlstate[",
            "psycopg2.operationalerror",
            "operationalerror:",
            "database is locked",
            "syntax error at or near",
            "duplicate key value violates unique constraint",
            "deadlock detected",
            # HTTP / Red
            "http error 4",
            "http error 5",
            "connection refused",
            "connection reset by peer",
            "max retries exceeded",
            "read timed out",
            "name or service not known",
            "getaddrinfo failed",
        )
        patron_linea_archivo = re.compile(r'file\s+"[^"]+",\s+line\s+\d+', re.IGNORECASE)
        patron_codigo_largo = re.compile(
            r"(?m)^\s*(?:def |class |async def |import |from\s+\S+\s+import |return )",
            re.IGNORECASE,
        )

        def _leer_clip_seguro():
            try:
                val = self.root.clipboard_get()
                if isinstance(val, str) and val.strip():
                    return val.strip()[:3500]
            except Exception:
                pass
            try:
                import copilot_local
                if hasattr(copilot_local, "leer_portapapeles_seguro"):
                    return copilot_local.leer_portapapeles_seguro(max_chars=3500)
            except Exception:
                pass
            return ""

        def _loop_vigilancia_errores():
            time.sleep(6)
            while not getattr(self, "cerrando", False):
                try:
                    if not getattr(self, "procesando", False) and not getattr(self, "hablando", False):
                        texto_clip = _leer_clip_seguro()
                        low = texto_clip.lower()
                        tiene_firma_explicita = (
                            any(f in low for f in firmas_error)
                            or bool(patron_linea_archivo.search(texto_clip))
                        )
                        lineas = [ln for ln in texto_clip.splitlines() if ln.strip()]
                        parece_codigo_largo = (
                            len(texto_clip) > 400
                            and len(lineas) >= 8
                            and len(patron_codigo_largo.findall(texto_clip)) >= 2
                        )
                        es_error_real = (
                            len(texto_clip) >= 15
                            and tiene_firma_explicita
                            and not (parece_codigo_largo and "traceback" not in low)
                        )
                        if es_error_real:
                            digest = hashlib.sha256(texto_clip[:1500].encode("utf-8", errors="ignore")).hexdigest()[:16]
                            if digest != self._ultimo_hash_error:
                                self._ultimo_hash_error = digest
                                self._agregar_log("🚨 Error detectado en portapapeles; analizando...")
                                self.enviar_a_n8n(
                                    f"Audita este código o error y señala el fallo exacto y cómo corregirlo en 2 o 3 oraciones:\n{texto_clip[:1200]}"
                                )
                except Exception:
                    pass
                time.sleep(3)
            self._vigilancia_activa = False

        threading.Thread(target=_loop_vigilancia_errores, daemon=True).start()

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
                param_norm = re.sub(r"\.pj$", ".py", param_norm)
                nombre_limpio = re.sub(r"[^a-zA-Z0-9_.-]", "_", os.path.basename(param_norm)) or "snippet.txt"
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
        if HABILITAR_BIOMETRIA and any(k in _m_vis for k in ["mis pasos", "mi biometria", "mi biometría", "estado fisico", "estado físico", "como voy de pasos", "cómo voy de pasos"]):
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
            self.historial_chat.clear()
            self._agregar_log("🧹 Pantalla e historial limpios. Listo para continuar.", limpiar=True)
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
                ventana_act = self._obtener_ventana_activa()
                clip_ctx = self._leer_portapapeles_seguro(mensaje)
                if clip_ctx:
                    self._agregar_log(f"📎 Adjuntando portapapeles ({len(clip_ctx)} chars)...")

                _mensaje_rag = str(mensaje)[:1800]
                _rag_triggers = [
                    "segun mis documentos", "según mis documentos", "en mis documentos",
                    "en mis apuntes", "segun mis apuntes", "según mis apuntes",
                    "revisa mis archivos", "consulta docs", "en la documentacion",
                    "en la documentación", "segun el manual", "según el manual"
                ]
                _es_explicito = any(t in _mensaje_rag.lower() for t in _rag_triggers) or any(
                    k in _mensaje_rag.lower() for k in ("herramienta", "herramientas", "comandos", "manual", "arquitectura")
                )
                if len(_mensaje_rag.strip()) >= 12 and _es_explicito:
                    try:
                        import rag_local
                        _ctx_rag = rag_local.buscar_contexto(_mensaje_rag, top_k=2, umbral=0.35)
                        if _ctx_rag:
                            self._agregar_log("📑 Contexto documental local adjuntado.")
                            _regla_rag = "\n\n[INSTRUCCIÓN RAG: Responde basándote prioritariamente en los DATOS_DOCUMENTALES adjuntos, citando el archivo fuente.]\n"
                            _mensaje_rag = _mensaje_rag + _regla_rag + str(_ctx_rag)[:1200]
                    except Exception as _e_rag:
                        self._agregar_log(f"⚠️ Error consulta RAG: {_e_rag}")

                texto_resp = ""
                emocion_resp = "neutral"

                if USAR_N8N_PRIMERO:
                    try:
                        payload = {
                            "mensaje": _mensaje_rag,
                            "session_id": SESSION_ID,
                            "ventana_activa": ventana_act,
                            "portapapeles": clip_ctx,
                            "perfil": getattr(self, "perfil_activo", "copilot")
                        }
                        if forzar_vision:
                            payload["imagen_base64"] = self._capturar_pantalla_base64()
                        resp = requests.post(WEBHOOK_URL, json=payload, timeout=15)
                        resp.raise_for_status()
                        data = resp.json()
                        if isinstance(data, list) and data:
                            data = data[0]
                        if isinstance(data, dict):
                            texto_resp = data.get("texto") or data.get("output") or str(data)
                            emocion_resp = data.get("emocion", "neutral")
                            if "accion" in data:
                                self._ejecutar_accion_remota(data.get("accion"), texto_resp)
                    except Exception:
                        self._agregar_log("⚡ n8n sin respuesta, respondiendo con gemma4:e4b local...")

                if not texto_resp:
                    res_local = self._consultar_gemma4_local(
                        _mensaje_rag, ventana=ventana_act, portapapeles=clip_ctx
                    )
                    if isinstance(res_local, tuple) and len(res_local) == 2:
                        texto_resp, emocion_resp = res_local
                    else:
                        texto_resp, emocion_resp = str(res_local or "Sin respuesta"), "neutral"

                self.emocion = emocion_resp
                self._agregar_log(f"🐺 Bruma: {texto_resp}", limpiar=True)
                self._autocopiar_codigo(texto_resp)
                self._hablar_piper(texto_resp)

            except Exception as e:
                self.emocion = "sorprendido"
                self._actualizar_estado("ALERTA", "#ef4444")
                self._agregar_log(f"⚠️ Error en motor IA: {e}")
            finally:
                self.procesando = False
                if not self.hablando:
                    self._restaurar_estado_reposo()

        threading.Thread(target=_tarea, daemon=True).start()

    def _hablar_piper(self, texto):
        texto_limpio = "".join(c for c in texto if c not in "*#_`~>[]").strip()
        if not texto_limpio:
            return

        self.hablando = True
        self._actualizar_estado("HABLANDO", "#38bdf8")

        try:
            import wave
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
                env["BRUMA_TTS"] = texto_limpio
                ps_cmd = "Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Rate = 1; $s.Speak($env:BRUMA_TTS); $s.Dispose()"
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