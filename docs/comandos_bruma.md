# Manual de Comandos Locales - Bruma v3.7 (`gemma4:e4b`)

## 1. Visión Multimodal y Análisis de Pantalla (`gemma4:e4b` + `vision_local.py`)
- **Analizar ventana enfocada (VS Code, terminal, navegador):** "mira mi pantalla", "mira la ventana", "analiza ventana", "revisa este error", "analiza este código", "lee la terminal", "dime qué ves".
- **Analizar escritorio completo:** Incluir en la frase "toda la pantalla", "pantalla completa" o "escritorio completo" (ejemplo: "Bruma, analiza toda la pantalla").
- **Auditoría:** La última captura procesada se guarda automáticamente en `D:\Mascota\ultima_captura.jpg`.

## 2. Las 10 Herramientas Nativas de Bruma (`herramientas_bruma.py`)
1. **`diagnosticar_hardware_y_vram`:** Consulta en tiempo real uso de CPU, RAM, GPU NVIDIA (uso %, VRAM usada/total y temperatura °C) y modelos residentes en Ollama (`/api/ps`). Ejemplos: *"Bruma, cuánta VRAM y RAM estoy usando"*, *"revisa la temperatura de la GPU"*.
2. **`consultar_biometria_t82`:** Lee la telemetría más reciente recibida en el puerto `8765` desde el wearable T82 (`estado_usuario.json`): pasos diarios, meta de 5,000 pasos, minutos inactivo, pulso bpm, presión arterial, SpO2, HRV y antigüedad exacta de la sincronización. Ejemplos: *"Bruma, cómo van mis pasos y mi pulso"*, *"revisa mi telemetría del T82"*.
3. **`guardar_recuerdo`:** Guarda datos importantes, puertos, tareas o preferencias en `D:\Mascota\bruma_memoria.db` bajo categorías (`infraestructura`, `proyecto`, `tarea`, `preferencia`, `general`). Ejemplo: *"Bruma, guarda un recuerdo: el webhook de producción corre en el puerto 5678"*.
4. **`consultar_recuerdos`:** Busca o lista las notas guardadas en `bruma_memoria.db` mostrando su ID numérico (`#1`, `#2`, etc.). Ejemplo: *"Bruma, revisa mis recuerdos guardados"*.
5. **`eliminar_recuerdo`:** Borra permanentemente un recuerdo obsoleto de `bruma_memoria.db` indicando su ID numérico. Ejemplo: *"Bruma, elimina el recuerdo 1"*.
6. **`guardar_snippet`:** Guarda código, consultas SQL o scripts directamente en `D:\Mascota\snippets`. Ejemplo: *"Bruma, guarda este script como diagnostico.py"*.
7. **`inspeccionar_docker_y_servicios`:** Lista contenedores Docker activos y detenidos (`docker ps -a`) y verifica puertos locales (`n8n-5678`, `n8n-6789`, `Ollama-11434`). Ejemplo: *"Bruma, revisa el estado de Docker y mis servicios"*.
8. **`gestionar_contenedor_docker`:** Inicia (`start`) o reinicia (`restart`) contenedores autorizados (`n8n_local`, `n8n_arco`, `n8n_agente_img`, `postgres_jolly`, `postgres_arco_ph`, `dw_operaciones_pg`, `ollama_comic_local`, `voicestudio`, `cloudflared_arco`, `frigate`). Ejemplo: *"Bruma, reinicia el contenedor n8n_local"*.
9. **`abrir_aplicacion_o_ruta`:** Abre aplicaciones o rutas locales autorizadas (`vscode`, `terminal`, `n8n_principal`, `n8n_secundario`, `comfyui`, `carpeta_mascota`, `carpeta_snippets`, `carpeta_docs`). Ejemplo: *"Bruma, abre n8n principal"*.
10. **`consultar_documentos_rag`:** Busca fragmentos relevantes en `D:\Mascota\rag_bruma.db` usando embeddings en batch de `nomic-embed-text`. Ejemplo: *"Bruma, busca en mis documentos los comandos de visión"*.

## 3. Memoria Documental Privada - RAG (`rag_local.py` y `rag_bruma.db`)
- **Indexar archivos nuevos o modificados:** "indexa documentos", "actualiza documentos", "indexar docs", "lee los documentos" (procesa `D:\Mascota\docs` por lotes con hash SHA-256).
- **Listar archivos indexados:** "lista documentos", "listar documentos", "documentos indexados", "lista docs".
- **Abrir carpeta de documentos:** "abre carpeta de documentos", "abre docs", "carpeta de documentos".
- **Consulta explícita (umbral 0.35):** Incluir "según mis documentos", "en mis apuntes", "revisa mis archivos" o "según el manual".
- **Consulta automática (umbral 0.58):** Se activa de forma silenciosa en preguntas técnicas de más de 12 caracteres cuando hay alta coincidencia documental.

## 4. Telemetría, Biometría T82 y Guardia Docker Automática
- **Guardia Docker en segundo plano:** Monitorea cada 45 segundos los contenedores críticos (`n8n_local`, `postgres_jolly`, `ollama_comic_local`) y alerta solo si un contenedor activo cae o falla con código distinto de `0`.
- **Alertas biométricas proactivas (`biometria_local.py`):** Avisa al alcanzar la meta diaria de 5,000 pasos o si detecta más de 60 minutos de inactividad con datos recientes (menos de 45 min).
- **Levantar entorno de trabajo:** "prepara el laboratorio", "enciende el laboratorio", "inicia entorno".

## 5. Multimedia, Interfaz y Sesión
- **Reproducir música o videos:** "pon [canción/artista]", "reproduce [tema]", "busca en youtube [tema]".
- **Control multimedia y navegador:** "pausa", "pausar", "play", "continúa", "reanuda", "cierra pestaña".
- **Limpiar chat:** "limpia pantalla", "limpiar pantalla", "limpia chat", "borra pantalla".
- **Portapapeles inteligente:** Mencionar "portapapeles", "lo que copié" o "este código" inyecta el texto copiado en la consulta; los bloques de código devueltos por Bruma se copian automáticamente al portapapeles.

11. **crear_respaldo_bruma:** Genera un archivo ZIP con marca de tiempo en D:\Mascota\backups respaldando scripts, SQLite, JSON, docs y snippets (conserva los 5 más recientes). Ejemplo: *"Bruma, crea un respaldo del sistema con etiqueta estable"*.
