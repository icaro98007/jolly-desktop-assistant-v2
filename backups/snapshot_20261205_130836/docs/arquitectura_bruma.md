# Arquitectura Local de Bruma v3.7
- Directorio raíz activo: `D:\Mascota` (ejecutable principal `mascota_bruma.pyw`).
- Motor cognitivo y multimodal: `gemma4:e4b` en Ollama local (`http://127.0.0.1:11434`) con `think: false` y `keep_alive: 30m`.
- Audio local: `faster-whisper` (CUDA 12) + `silero-vad` para escucha continua y `piper` TTS para voz.
- Memoria episódica persistente: SQLite local (`D:\Mascota\bruma_memoria.db`) con herramientas `guardar_recuerdo`, `consultar_recuerdos` y `eliminar_recuerdo`.
- Base documental vectorial (RAG): SQLite local (`D:\Mascota\rag_bruma.db`) con embeddings en batch de `nomic-embed-text` sobre `D:\Mascota\docs`.
- Telemetría biométrica: `receptor_biometria.py` escuchando en `127.0.0.1:8765` para datos del wearable T82.
- Guardia de infraestructura: monitor en segundo plano cada 45 segundos sobre contenedores Docker críticos (`n8n_local`, `postgres_jolly`, `ollama_comic_local`).
- Privacidad: procesamiento 100% local sin envío de documentos ni datos personales a APIs externas (cumplimiento Ley 1581 de 2012).
