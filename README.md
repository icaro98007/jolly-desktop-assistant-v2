# 🐺 BRUMA // AI-CORE v3.7 — Asistente Cyber-Noir de Escritorio 100 % Local

Asistente de escritorio en Python orientado a diagnóstico técnico local, auditoría de código/errores, control por voz (`Silero VAD` + `faster-whisper`), síntesis de voz local (`Piper TTS`), consulta documental RAG y gestión de contenedores Docker.

---

## 🛠️ Stack Tecnológico

| Componente | Tecnología | Función |
| :--- | :--- | :--- |
| **Frontend / Agente Local** | Python 3.10+, Tkinter | Ventana flotante con avatar vectorial, captura de audio y chat |
| **STT (Oído)** | `faster-whisper` (CUDA) + `silero-vad` | Detección de actividad de voz y transcripción local en GPU |
| **TTS (Voz)** | Piper TTS (`.onnx`) | Síntesis de voz neuronal local sin latencia de red |
| **Motor LLM / Visión** | Ollama (`gemma4:e4b` y modelos locales) | Respuestas, auditoría de código/errores y análisis visual |
| **Memoria y RAG** | SQLite (`sqlite3`) + RAG local | Recuerdos persistentes, snippets e indexación documental |
| **Orquestación / Entorno** | Docker / n8n local (opcional) | Inspección y control de contenedores y flujos locales |

---

## 📂 Estructura del Proyecto (`D:\Mascota`)

```text
Mascota/
├── mascota_bruma.pyw          # Aplicación principal de escritorio (GUI, VAD, Whisper, Piper, Copilot)
├── copilot_local.py           # Observador de contexto y atajo global Ctrl + Alt + B
├── herramientas_bruma.py      # Herramientas locales (hardware/VRAM, Docker, SQLite, respaldos)
├── rag_local.py               # Búsqueda e indexación documental local
├── vision_local.py            # Captura y análisis visual de ventana/pantalla
├── entorno_local.py           # Telemetría y preparación de entorno de laboratorio
├── bruma_tts.py               # Adaptador de voz
├── voces/                     # Binario piper.exe y modelos .onnx (excluidos de Git por peso)
└── .gitignore                 # Exclusión de *.onnx, cachés, entornos y archivos sensibles

🚀 Instalación y Ejecución
1. Requisitos Previos
Python 3.10+ y GPU NVIDIA con soporte CUDA.

Ollama activo en http://127.0.0.1:11434 con el modelo gemma4:e4b:

Bash
ollama pull gemma4:e4b
Piper TTS (piper.exe y modelo .onnx) en voces/.

2. Instalar Dependencias
Bash
pip install -r requirements.txt
3. Compilar y Ejecutar Bruma
PowerShell
python -m py_compile D:\Mascota\mascota_bruma.pyw
cd D:\Mascota
python.exe mascota_bruma.pyw
⌨️ Atajos y Controles
Atajo / Comando	Acción
Ctrl + Alt + B	Analizar código o contexto activo en modo Copilot
F2	Iniciar o detener grabación manual de voz
F3	Activar / desactivar Modo Visión para la próxima consulta
F4	Activar / silenciar escucha continua (GUARDIA: BRUMA)
Esc	Detener inmediatamente la reproducción de voz
Ctrl + Q	Cerrar Bruma de forma limpia
🔒 Privacidad y Repositorio
Todo el procesamiento de audio, transcripción, inferencia LLM y memoria local se ejecuta en el equipo. Los modelos .onnx de voz (mayores a 100 MB) se mantienen fuera del control de versiones mediante .gitignore.


### Pasos para aplicar el nuevo `README.md` y subirlo

<Steps>
  <Step subtitle="1 min" title="Guardar el nuevo README.md en la raíz del repo">
    Reemplaza el contenido de `README.md` con el bloque anterior y revisa que no haya quedado ningún fragmento pegado de la web al final.
    *Verification:* Ejecuta `git diff README.md` en PowerShell para confirmar los cambios.
  </Step>
  <Step subtitle="1 min" title="Hacer commit y push">
    Agrega `README.md` y súbelo a tu rama remota:
    ```powershell
    git add README.md
    git commit -m "docs: actualizar README a Bruma v3.7 y arquitectura actual"
    git push
    ```
    *Verification:* `git push` finaliza sin errores y el nuevo `README.md` queda visible en GitHub.
  </Step>
</Steps>

<ElicitationsGroup message="¿Qué quieres hacer con el README y el repositorio?">
  <Elicitation label="Ajustar lista de archivos del repo" query="Ajustemos la estructura de carpetas del README para que coincida exactamente con los archivos que tengo en D:\Mascota."/>
  <Elicitation label="Revisar .gitignore antes del push" query="Revisemos mi .gitignore para asegurarme de no subir archivos sensibles ni grandes."/>
  <Elicitation label="Ya quedó listo el README" query="Ya quedó actualizado el README y listo para subir a GitHub."/>
</ElicitationsGroup>
