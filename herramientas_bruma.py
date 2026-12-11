import os
import re
import json
import socket
import sqlite3
import subprocess
import webbrowser
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(r"D:\Mascota")
SNIPPETS_DIR = BASE_DIR / "snippets"
DOCS_DIR = BASE_DIR / "docs"
MEMORIA_DB = BASE_DIR / "bruma_memoria.db"

CONTENEDORES_PERMITIDOS = [
    "voicestudio", "ollama_comic_local", "dw_operaciones_pg",
    "n8n_arco", "cloudflared_arco", "postgres_arco_ph",
    "n8n_local", "n8n_agente_img", "postgres_jolly", "frigate"
]

CONTENEDORES_CRITICOS = ["n8n_local", "postgres_jolly", "ollama_comic_local"]
_ESTADO_PREVIO_DOCKER = {}
_ALERTADOS_ACTIVOS = set()


def _init_db_memoria():
    with sqlite3.connect(MEMORIA_DB) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS recuerdos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                categoria TEXT NOT NULL DEFAULT 'general',
                contenido TEXT NOT NULL,
                fecha_creacion TEXT NOT NULL
            )
        """)
        conn.commit()


_init_db_memoria()


HERRAMIENTAS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "diagnosticar_hardware_y_vram", "description": "Mide CPU, RAM, GPU/VRAM/temperatura y modelos cargados en Ollama.", "parameters": {"type": "object", "properties": {}, "required": []}}}, {"type": "function", "function": {"name": "guardar_recuerdo",
            "description": "Guarda un dato importante, preferencia, puerto, tarea pendiente o nota persistente en la base de datos SQLite de Bruma para recordarlo en futuras sesiones.",
            "parameters": {
                "type": "object",
                "properties": {
                    "contenido": {
                        "type": "string",
                        "description": "El hecho o nota exacta que se debe recordar."
                    },
                    "categoria": {
                        "type": "string",
                        "enum": ["infraestructura", "proyecto", "tarea", "preferencia", "general"],
                        "description": "Categoría del recuerdo."
                    }
                },
                "required": ["contenido"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_recuerdos",
            "description": "Busca recuerdos, notas guardadas, puertos o pendientes almacenados previamente en la memoria SQLite de Bruma con su ID numérico.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filtro": {
                        "type": "string",
                        "description": "Palabra clave a buscar (ej. 'puerto', 'n8n', 'pendiente'). Dejar vacío para traer los últimos recuerdos."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "eliminar_recuerdo",
            "description": "Elimina permanentemente un recuerdo viejo o innecesario de la base de datos SQLite de Bruma usando su ID numérico.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id_recuerdo": {
                        "type": "integer",
                        "description": "Número de ID exacto del recuerdo a eliminar (obtenido previamente con consultar_recuerdos)."
                    }
                },
                "required": ["id_recuerdo"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "guardar_snippet",
            "description": "Guarda un fragmento de código, script o nota técnica en D:\\Mascota\\snippets.",
            "parameters": {
                "type": "object",
                "properties": {
                    "nombre_archivo": {
                        "type": "string",
                        "description": "Nombre del archivo con extensión, por ejemplo: script_red.py o consulta.sql"
                    },
                    "contenido": {
                        "type": "string",
                        "description": "Contenido completo del código o texto a guardar."
                    }
                },
                "required": ["nombre_archivo", "contenido"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "inspeccionar_docker_y_servicios",
            "description": "Consulta el estado de los contenedores Docker activos o detenidos y verifica si n8n (puertos 5678 y 6789) u Ollama responden en local.",
            "parameters": {
                "type": "object",
                "properties": {
                    "incluir_detenidos": {
                        "type": "boolean",
                        "description": "True para listar también contenedores detenidos (docker ps -a), False solo activos."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "gestionar_contenedor_docker",
            "description": "Inicia (start) o reinicia (restart) un contenedor Docker local existente por su nombre.",
            "parameters": {
                "type": "object",
                "properties": {
                    "nombre_contenedor": {
                        "type": "string",
                        "description": "Nombre exacto del contenedor Docker a iniciar o reiniciar (ej. n8n_local, n8n_arco, n8n_agente_img, postgres_jolly, voicestudio, frigate)."
                    },
                    "accion": {
                        "type": "string",
                        "enum": ["start", "restart"],
                        "description": "Acción segura a ejecutar: 'start' para arrancar un contenedor detenido, 'restart' para reiniciarlo."
                    }
                },
                "required": ["nombre_contenedor", "accion"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "abrir_aplicacion_o_ruta",
            "description": "Abre una aplicación permitida o carpeta local del entorno de trabajo.",
            "parameters": {
                "type": "object",
                "properties": {
                    "objetivo": {
                        "type": "string",
                        "enum": ["vscode", "terminal", "n8n_principal", "n8n_secundario", "carpeta_mascota", "carpeta_snippets", "carpeta_docs", "comfyui"],
                        "description": "Identificador exacto de la aplicación o ruta permitida a abrir."
                    }
                },
                "required": ["objetivo"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_documentos_rag",
            "description": "Busca información técnica o apuntes dentro de la base documental local indexada de Bruma.",
            "parameters": {
                "type": "object",
                "properties": {
                    "consulta": {
                        "type": "string",
                        "description": "Términos o pregunta concreta a buscar en los documentos locales."
                    }
                },
                "required": ["consulta"]
            }
        }
    }
]


def diagnosticar_hardware_y_vram() -> str:
    try:
        import entorno_local
        return entorno_local.obtener_estado_sistema()
    except Exception as e:
        return f"Error leyendo telemetría de hardware: {e}"


def guardar_recuerdo(contenido: str, categoria: str = "general") -> str:
    texto = str(contenido or "").strip()
    if not texto:
        return "No se guardó ningún recuerdo porque el texto estaba vacío."
    cat = str(categoria or "general").strip().lower()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M")
    with sqlite3.connect(MEMORIA_DB) as conn:
        cur = conn.execute(
            "INSERT INTO recuerdos (categoria, contenido, fecha_creacion) VALUES (?, ?, ?)",
            (cat, texto, ahora)
        )
        nuevo_id = cur.lastrowid
        conn.commit()
    return f"Recuerdo #{nuevo_id} guardado en memoria persistente [{cat}]: '{texto}'."


def consultar_recuerdos(filtro: str = "") -> str:
    q = str(filtro or "").strip()
    with sqlite3.connect(MEMORIA_DB) as conn:
        if q:
            cur = conn.execute(
                "SELECT id, categoria, contenido, fecha_creacion FROM recuerdos WHERE contenido LIKE ? OR categoria LIKE ? ORDER BY id DESC LIMIT 10",
                (f"%{q}%", f"%{q}%")
            )
        else:
            cur = conn.execute(
                "SELECT id, categoria, contenido, fecha_creacion FROM recuerdos ORDER BY id DESC LIMIT 10"
            )
        filas = cur.fetchall()

    if not filas:
        return f"No hay recuerdos guardados en SQLite{' que coincidan con ' + q if q else ''}."
    lineas = [f"#{r[0]} [{r[1]} | {r[3]}]: {r[2]}" for r in filas]
    return "MEMORIA PERSISTENTE BRUMA:\n" + "\n".join(lineas)


def eliminar_recuerdo(id_recuerdo: int) -> str:
    try:
        rec_id = int(id_recuerdo)
    except (TypeError, ValueError):
        return f"ID de recuerdo inválido: '{id_recuerdo}'. Debe ser un número entero."

    with sqlite3.connect(MEMORIA_DB) as conn:
        cur = conn.execute("SELECT contenido FROM recuerdos WHERE id = ?", (rec_id,))
        fila = cur.fetchone()
        if not fila:
            return f"No existe ningún recuerdo con ID #{rec_id} en bruma_memoria.db."
        contenido_previo = fila[0]
        conn.execute("DELETE FROM recuerdos WHERE id = ?", (rec_id,))
        conn.commit()

    return f"Recuerdo #{rec_id} eliminado permanentemente ('{contenido_previo[:80]}')."


def obtener_contexto_memoria_reciente(limite: int = 5) -> str:
    try:
        with sqlite3.connect(MEMORIA_DB) as conn:
            cur = conn.execute(
                "SELECT id, categoria, contenido FROM recuerdos ORDER BY id DESC LIMIT ?",
                (limite,)
            )
            filas = cur.fetchall()
        if not filas:
            return ""
        return " | ".join(f"[#{r[0]} {r[1]}: {r[2]}]" for r in filas)
    except Exception:
        return ""


def verificar_salud_criticos_docker() -> str | None:
    try:
        proc = subprocess.run(
            ["docker", "ps", "-a", "--format", "{{.Names}}|{{.Status}}"],
            capture_output=True, text=True, timeout=6, creationflags=subprocess.CREATE_NO_WINDOW
        )
        if proc.returncode != 0:
            return None

        estados_actuales = {}
        for linea in proc.stdout.splitlines():
            if "|" in linea:
                nombre, status = linea.split("|", 1)
                estados_actuales[nombre.strip()] = status.strip()

        caidos_nuevos = []
        for critico in CONTENEDORES_CRITICOS:
            status = estados_actuales.get(critico)
            if not status:
                continue

            esta_arriba = status.lower().startswith("up")
            estaba_arriba = _ESTADO_PREVIO_DOCKER.get(critico)

            if esta_arriba:
                _ESTADO_PREVIO_DOCKER[critico] = True
                _ALERTADOS_ACTIVOS.discard(critico)
            else:
                _ESTADO_PREVIO_DOCKER[critico] = False
                es_fallo_exit = "exited (0)" not in status.lower()
                if (estaba_arriba is True or (estaba_arriba is None and es_fallo_exit)) and critico not in _ALERTADOS_ACTIVOS:
                    _ALERTADOS_ACTIVOS.add(critico)
                    caidos_nuevos.append(f"{critico} ({status})")

        if caidos_nuevos:
            lista = ", ".join(caidos_nuevos)
            return f"Alerta de infraestructura: el contenedor critico {lista} se ha detenido. Quieres que lo reinicie?"
        return None
    except Exception:
        return None


def guardar_snippet(nombre_archivo: str, contenido: str) -> str:
    SNIPPETS_DIR.mkdir(parents=True, exist_ok=True)
    nombre_limpio = re.sub(r"[^a-zA-Z0-9_.-]", "_", os.path.basename(nombre_archivo.strip())) or "snippet.txt"
    ruta = SNIPPETS_DIR / nombre_limpio
    ruta.write_text(contenido, encoding="utf-8")
    return f"Snippet guardado correctamente en {ruta} ({len(contenido)} caracteres)."


def inspeccionar_docker_y_servicios(incluir_detenidos: bool = False) -> str:
    resultado = []
    try:
        cmd = ["docker", "ps", "--format", "{{.Names}} | {{.Status}} | {{.Ports}}"]
        if incluir_detenidos:
            cmd.insert(2, "-a")
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=6, creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode == 0:
            salida = proc.stdout.strip() or "Sin contenedores en ejecución."
            resultado.append(f"DOCKER:\n{salida}")
        else:
            resultado.append(f"DOCKER: Error o daemon detenido ({proc.stderr.strip()[:120]})")
    except Exception as e:
        resultado.append(f"DOCKER: No disponible ({e})")

    servicios = [("n8n-5678", 5678), ("n8n-6789", 6789), ("Ollama-11434", 11434)]
    activos = []
    for nombre, puerto in servicios:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.4)
            estado = "ACTIVO" if s.connect_ex(("127.0.0.1", puerto)) == 0 else "CERRADO"
            activos.append(f"{nombre}: {estado}")
    resultado.append("PUERTOS LOCALES: " + " | ".join(activos))

    return "\n".join(resultado)


def gestionar_contenedor_docker(nombre_contenedor: str, accion: str) -> str:
    accion_limpia = str(accion or "").strip().lower()
    if accion_limpia not in ("start", "restart"):
        return f"Acción denegada: '{accion}'. Solo se permite 'start' o 'restart'."

    nombre_limpio = str(nombre_contenedor or "").strip()
    if not re.match(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$", nombre_limpio):
        return f"Nombre de contenedor inválido: '{nombre_contenedor}'."

    if CONTENEDORES_PERMITIDOS and nombre_limpio not in CONTENEDORES_PERMITIDOS:
        return f"Contenedor '{nombre_limpio}' fuera de la lista blanca permitida ({', '.join(CONTENEDORES_PERMITIDOS)})."

    try:
        check = subprocess.run(
            ["docker", "ps", "-a", "--format", "{{.Names}}"],
            capture_output=True, text=True, timeout=6, creationflags=subprocess.CREATE_NO_WINDOW
        )
        if check.returncode != 0:
            return f"Docker no disponible o daemon apagado: {check.stderr.strip()[:120]}"

        existentes = [line.strip() for line in check.stdout.splitlines() if line.strip()]
        coincidencia = next((c for c in existentes if c.lower() == nombre_limpio.lower()), None)
        if not coincidencia:
            disponibles = ", ".join(existentes) if existentes else "ninguno"
            return f"No existe ningún contenedor llamado '{nombre_limpio}'. Contenedores disponibles: {disponibles}."

        proc = subprocess.run(
            ["docker", accion_limpia, coincidencia],
            capture_output=True, text=True, timeout=25, creationflags=subprocess.CREATE_NO_WINDOW
        )
        if proc.returncode == 0:
            _ALERTADOS_ACTIVOS.discard(coincidencia)
            _ESTADO_PREVIO_DOCKER[coincidencia] = True
            verbo = "iniciado" if accion_limpia == "start" else "reiniciado"
            return f"Contenedor '{coincidencia}' {verbo} correctamente."
        return f"Error al ejecutar docker {accion_limpia} {coincidencia}: {proc.stderr.strip()[:160]}"
    except Exception as e:
        return f"Error gestionando contenedor Docker: {e}"


def abrir_aplicacion_o_ruta(objetivo: str) -> str:
    acciones = {
        "vscode": lambda: subprocess.Popen(["code"], shell=True, creationflags=subprocess.CREATE_NO_WINDOW),
        "terminal": lambda: subprocess.Popen(["wt.exe"], creationflags=subprocess.CREATE_NO_WINDOW),
        "n8n_principal": lambda: webbrowser.open("http://localhost:5678"),
        "n8n_secundario": lambda: webbrowser.open("http://localhost:6789"),
        "comfyui": lambda: webbrowser.open("http://127.0.0.1:8188"),
        "carpeta_mascota": lambda: os.startfile(str(BASE_DIR)),
        "carpeta_snippets": lambda: (SNIPPETS_DIR.mkdir(parents=True, exist_ok=True), os.startfile(str(SNIPPETS_DIR))),
        "carpeta_docs": lambda: (DOCS_DIR.mkdir(parents=True, exist_ok=True), os.startfile(str(DOCS_DIR))),
    }
    fn = acciones.get(objetivo)
    if not fn:
        return f"Objetivo '{objetivo}' no permitido en la lista blanca."
    try:
        fn()
        return f"Acción ejecutada: {objetivo} abierto."
    except Exception as e:
        return f"Error abriendo {objetivo}: {e}"


def consultar_documentos_rag(consulta: str) -> str:
    try:
        import rag_local
        ctx = rag_local.buscar_contexto(consulta, top_k=3, umbral=0.35)
        return ctx if ctx else "No se encontraron fragmentos relevantes en rag_bruma.db para esa consulta."
    except Exception as e:
        return f"Error consultando RAG local: {e}"


REGISTRO_FUNCIONES = {
    "diagnosticar_hardware_y_vram": diagnosticar_hardware_y_vram,
    "guardar_recuerdo": guardar_recuerdo,
    "consultar_recuerdos": consultar_recuerdos,
    "eliminar_recuerdo": eliminar_recuerdo,
    "guardar_snippet": guardar_snippet,
    "inspeccionar_docker_y_servicios": inspeccionar_docker_y_servicios,
    "gestionar_contenedor_docker": gestionar_contenedor_docker,
    "abrir_aplicacion_o_ruta": abrir_aplicacion_o_ruta,
    "consultar_documentos_rag": consultar_documentos_rag,
}


def ejecutar_tool_call(tool_call: dict) -> tuple[str, str]:
    fn_info = tool_call.get("function", {})
    nombre = fn_info.get("name", "")
    args = fn_info.get("arguments", {})

    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = {}

    func = REGISTRO_FUNCIONES.get(nombre)
    if not func:
        return nombre, f"Herramienta desconocida: {nombre}"

    try:
        salida = func(**args)
        return nombre, str(salida)
    except Exception as e:
        return nombre, f"Error ejecutando {nombre}: {e}"



def consultar_biometria_t82() -> str:
    try:
        import biometria_local
        ctx = biometria_local.obtener_contexto_biometrico()
        return ctx if ctx else "No hay datos biométricos registrados aún en estado_usuario.json."
    except Exception as e:
        return f"Error leyendo telemetría T82: {e}"


REGISTRO_FUNCIONES["consultar_biometria_t82"] = consultar_biometria_t82
HERRAMIENTAS_SCHEMA.insert(1, {
    "type": "function",
    "function": {
        "name": "consultar_biometria_t82",
        "description": "Consulta la telemetría biométrica más reciente del reloj T82 (pasos diarios, meta de 5000 pasos, minutos inactivo, pulso bpm, presión arterial, SpO2, HRV y antigüedad de la lectura).",
        "parameters": {"type": "object", "properties": {}, "required": []}
    }
})


def crear_respaldo_bruma(etiqueta: str = "") -> str:
    try:
        import re
        import zipfile
        from datetime import datetime
        from pathlib import Path

        base_dir = Path(r"D:\Mascota")
        backup_dir = base_dir / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        sufijo = ""
        if etiqueta and str(etiqueta).strip():
            limpia = re.sub(r"[^a-zA-Z0-9_-]", "_", str(etiqueta).strip())[:30]
            sufijo = f"_{limpia}"

        zip_path = backup_dir / f"bruma_snapshot_{ts}{sufijo}.zip"
        extensiones_validas = {".py", ".pyw", ".db", ".json", ".md", ".txt", ".bat", ".ps1"}
        archivos_incluidos = 0

        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in base_dir.iterdir():
                if item.is_file() and item.suffix.lower() in extensiones_validas:
                    zf.write(item, arcname=item.name)
                    archivos_incluidos += 1
            for sub in ("docs", "snippets"):
                sub_path = base_dir / sub
                if sub_path.exists() and sub_path.is_dir():
                    for sub_item in sub_path.rglob("*"):
                        if sub_item.is_file():
                            zf.write(sub_item, arcname=str(sub_item.relative_to(base_dir)))
                            archivos_incluidos += 1

        zips_existentes = sorted(
            backup_dir.glob("bruma_snapshot_*.zip"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for antiguo in zips_existentes[5:]:
            try:
                antiguo.unlink()
            except Exception:
                pass

        tam_kb = round(zip_path.stat().st_size / 1024, 1)
        return f"Respaldo creado en {zip_path.name} ({archivos_incluidos} archivos, {tam_kb} KB). Se conservan los 5 respaldos más recientes."
    except Exception as e:
        return f"Error creando respaldo local: {e}"


REGISTRO_FUNCIONES["crear_respaldo_bruma"] = crear_respaldo_bruma
HERRAMIENTAS_SCHEMA.append({
    "type": "function",
    "function": {
        "name": "crear_respaldo_bruma",
        "description": "Crea un snapshot comprimido en ZIP dentro de D:\\Mascota\\backups con todos los scripts Python, bases de datos SQLite (bruma_memoria.db, rag_bruma.db), telemetría, docs y snippets, manteniendo los 5 más recientes.",
        "parameters": {
            "type": "object",
            "properties": {
                "etiqueta": {
                    "type": "string",
                    "description": "Etiqueta opcional corta para identificar el respaldo (ej. 'pre_cambio' o 'estable')."
                }
            },
            "required": []
        }
    }
})
