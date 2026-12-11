import os
import subprocess
import webbrowser
import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def obtener_estado_sistema():
    lineas = ["📊 Estado del Sistema Local:"]

    # 1. CPU y RAM
    try:
        import psutil
        cpu_pct = psutil.cpu_percent(interval=0.3)
        mem = psutil.virtual_memory()
        ram_usada = mem.used / (1024 ** 3)
        ram_total = mem.total / (1024 ** 3)
        lineas.append(f"• CPU: {cpu_pct:.0f}% | RAM: {ram_usada:.1f}/{ram_total:.1f} GB ({mem.percent:.0f}%)")
    except Exception as e:
        lineas.append(f"• CPU/RAM: No disponible ({e})")

    # 2. GPU / VRAM (NVIDIA)
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu", "--format=csv,noheader,nounits"],
            encoding="utf-8",
            timeout=4,
            creationflags=subprocess.CREATE_NO_WINDOW
        ).strip()
        if out:
            gpu_name, gpu_util, vram_u, vram_t, temp = [x.strip() for x in out.split(",")]
            lineas.append(f"• GPU ({gpu_name}): {gpu_util}% | VRAM: {vram_u}/{vram_t} MB | {temp}°C")
    except Exception:
        lineas.append("• GPU: nvidia-smi no disponible")

    # 3. Ollama (modelos cargados en VRAM)
    try:
        r = requests.get("http://localhost:11434/api/ps", timeout=2)
        if r.status_code == 200:
            modelos = [m.get("name") for m in r.json().get("models", [])]
            if modelos:
                lineas.append(f"• Ollama en VRAM: {', '.join(modelos)}")
            else:
                lineas.append("• Ollama: Activo (sin modelos cargados en VRAM ahora)")
    except Exception:
        lineas.append("• Ollama: Sin respuesta en localhost:11434")

    # 4. Docker contenedores activos
    try:
        out_dk = subprocess.check_output(
            ["docker", "ps", "--format", "{{.Names}} ({{.Status}})"],
            encoding="utf-8",
            timeout=4,
            creationflags=subprocess.CREATE_NO_WINDOW
        ).strip()
        if out_dk:
            contenedores = [c.strip() for c in out_dk.splitlines() if c.strip()]
            lineas.append(f"• Docker ({len(contenedores)} activos): " + ", ".join(contenedores))
        else:
            lineas.append("• Docker: Activo, sin contenedores en ejecución")
    except Exception:
        lineas.append("• Docker: Daemon detenido o no accesible")

    return "\n".join(lineas)


def preparar_entorno_laboratorio(log_callback=None):
    def _log(msg):
        if log_callback:
            log_callback(msg)

    _log("🚀 Iniciando entorno de laboratorio...")

    # 1. Verificar Docker y arrancar contenedores detenidos si existen
    try:
        detenidos = subprocess.check_output(
            ["docker", "ps", "-a", "--filter", "status=exited", "--format", "{{.Names}}"],
            encoding="utf-8",
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW
        ).strip().splitlines()
        detenidos = [c.strip() for c in detenidos if c.strip()]
        if detenidos:
            _log(f"🐳 Levantando contenedores detenidos: {', '.join(detenidos)}...")
            subprocess.run(
                ["docker", "start"] + detenidos,
                timeout=15,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            _log("✅ Contenedores Docker iniciados.")
        else:
            _log("🐳 Docker verificado (todos los contenedores activos).")
    except Exception as e:
        _log(f"⚠️ Docker no respondió: {e}")

    # 2. Abrir VS Code en el proyecto si no está abierto
    try:
        import psutil
        vscode_abierto = any("code.exe" in (p.info.get("name") or "").lower() for p in psutil.process_iter(["name"]))
        if not vscode_abierto:
            subprocess.Popen(["cmd", "/c", "code", BASE_DIR], creationflags=subprocess.CREATE_NO_WINDOW)
            _log("💻 Abriendo VS Code en C:\\Users\\user\\Mascota...")
        else:
            _log("💻 VS Code ya estaba abierto.")
    except Exception as e:
        _log(f"⚠️ No se pudo abrir VS Code: {e}")

    # 3. Abrir panel local de n8n
    try:
        r = requests.get("http://localhost:5678", timeout=2)
        if r.status_code < 500:
            webbrowser.open("http://localhost:5678")
            _log("🌐 n8n abierto en http://localhost:5678")
    except Exception:
        _log("ℹ️ n8n aún está iniciando o no responde en :5678")

    _log("🏁 Entorno de laboratorio listo.")
