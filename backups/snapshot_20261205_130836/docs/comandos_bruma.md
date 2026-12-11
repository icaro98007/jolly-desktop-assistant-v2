# Manual de Comandos Locales - Bruma v3.0

## 1. Visión y Análisis de Pantalla (`qwen2.5vl:7b`)
- **Analizar ventana enfocada (VS Code, terminal, navegador):** "mira mi pantalla", "mira la ventana", "analiza ventana", "revisa este error", "analiza este código", "lee la terminal", "dime qué ves".
- **Analizar escritorio completo:** Incluir en la frase "toda la pantalla", "pantalla completa" o "escritorio completo" (ejemplo: "Bruma, analiza toda la pantalla").
- **Auditoría:** La última captura procesada se guarda automáticamente en `D:\\Mascota\ultima_captura.jpg`.

## 2. Memoria Documental Privada - RAG (`rag_local.py` y `rag_bruma.db`)
- **Indexar archivos nuevos o modificados:** "indexa documentos", "actualiza documentos", "indexar docs", "lee los documentos" (procesa `D:\\Mascota\docs`).
- **Listar archivos indexados:** "lista documentos", "listar documentos", "documentos indexados", "lista docs".
- **Abrir carpeta de documentos:** "abre carpeta de documentos", "abre docs", "carpeta de documentos".
- **Consulta explícita (umbral 0.35):** Incluir "según mis documentos", "en mis apuntes", "revisa mis archivos" o "según el manual".
- **Consulta automática (umbral 0.58):** Se activa de forma silenciosa en preguntas técnicas de más de 12 caracteres cuando hay alta coincidencia documental.

## 3. Telemetría y Entorno de Laboratorio (`entorno_local.py`)
- **Diagnóstico de hardware y servicios:** "estado del sistema", "telemetría", "estado de la gpu", "estado de docker" (reporta CPU, RAM, RTX 5060 Ti, VRAM, modelos cargados en Ollama y contenedores Docker activos).
- **Levantar entorno de trabajo:** "prepara el laboratorio", "enciende el laboratorio", "inicia entorno" (verifica y arranca Docker, `n8n_local`, `postgres_jolly` y `ollama`).

## 4. Multimedia y Control de Windows (`user32.dll` + `yt-dlp`)
- **Reproducir música o videos:** "pon [canción/artista]", "reproduce [tema]", "busca en youtube [tema]".
- **Pausar o reanudar reproducción:** "pausa", "pausar", "play", "continúa", "reanuda".
- **Cerrar pestaña activa del navegador:** "cierra pestaña", "cerrar pestaña", "cierra la pestaña".

## 5. Control de Interfaz y Sesión
- **Limpiar chat y desbloquear vista:** "limpia pantalla", "limpiar pantalla", "limpia chat", "borra pantalla", "limpia consola".
- **Portapapeles inteligente:** Mencionar "portapapeles", "lo que copié" o "este código" inyecta el contenido copiado en la consulta; los bloques de código devueltos por Bruma se copian automáticamente al portapapeles.

