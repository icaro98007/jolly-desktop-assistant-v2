from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import re
from datetime import datetime
from pathlib import Path

PUERTO = 8765
ARCHIVO_LOG = Path("telemetria_t82.jsonl")
ARCHIVO_ESTADO = Path("estado_usuario.json")

# Memoria temporal para detectar sedentarismo real
ultimo_conteo_pasos = None
ultimo_cambio_pasos = datetime.now()

def extraer_metricas(texto_completo: str) -> dict:
    metricas = {}
    pasos = re.search(r'Pasos actuales:\s*(\d+)', texto_completo, re.IGNORECASE)
    if pasos:
        metricas["pasos"] = int(pasos.group(1))

    objetivo = re.search(r'Objetivo de hoy:\s*(\d+)', texto_completo, re.IGNORECASE)
    if objetivo:
        metricas["objetivo"] = int(objetivo.group(1))

    bpm = re.search(r'(\d{2,3})\s*(?:bpm|lpm)|card[ií]ac[ao]:\s*(\d{2,3})', texto_completo, re.IGNORECASE)
    if bpm:
        metricas["bpm"] = int(bpm.group(1) or bpm.group(2))

    return metricas

def actualizar_estado(metricas: dict, texto_raw: str):
    global ultimo_conteo_pasos, ultimo_cambio_pasos
    ahora = datetime.now()

    pasos_actuales = metricas.get("pasos")
    if pasos_actuales is not None:
        if ultimo_conteo_pasos is None or pasos_actuales != ultimo_conteo_pasos:
            ultimo_conteo_pasos = pasos_actuales
            ultimo_cambio_pasos = ahora

    minutos_quieto = round((ahora - ultimo_cambio_pasos).total_seconds() / 60, 1)
    objetivo = metricas.get("objetivo", 5000)
    porcentaje = round((pasos_actuales / objetivo) * 100, 1) if pasos_actuales is not None else 0

    estado = {
        "ultima_sincronizacion": ahora.isoformat(),
        "pasos": pasos_actuales,
        "objetivo": objetivo,
        "porcentaje_meta": porcentaje,
        "minutos_sin_caminar": minutos_quieto,
        "bpm": metricas.get("bpm"),
        "raw": texto_raw
    }

    # 1. Sobrescribe el estado vivo para lectura inmediata de la mascota
    ARCHIVO_ESTADO.write_text(json.dumps(estado, indent=2, ensure_ascii=False), encoding="utf-8")

    # 2. Añade al historial histórico
    with ARCHIVO_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(estado, ensure_ascii=False) + "\n")

    return estado

class ReceptorRelojHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8', errors='replace')
        timestamp = datetime.now().strftime("%H:%M:%S")

        try:
            datos = json.loads(body, strict=False)
            titulo = str(datos.get("titulo", "")).strip()
            texto = str(datos.get("texto", "")).replace("\n", " ").strip()

            if "H Band" not in titulo and "H Band" not in texto:
                self.send_response(200)
                self.end_headers()
                return

            metricas = extraer_metricas(f"{titulo} | {texto}")
            if metricas:
                estado = actualizar_estado(metricas, texto)
                print(f"[{timestamp}] Pasos: {estado['pasos']}/{estado['objetivo']} ({estado['porcentaje_meta']}%) | Quieto: {estado['minutos_sin_caminar']} min")
            else:
                print(f"[{timestamp}] H Band (sin métricas numéricas): {texto}")

        except Exception as e:
            print(f"[{timestamp}] Error procesando paquete: {e}")

        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(b'{"status": "ok"}')

    def log_message(self, format, *args):
        return

if __name__ == "__main__":
    servidor = HTTPServer(("0.0.0.0", PUERTO), ReceptorRelojHandler)
    print(f"=== Puente Biométrico T82 -> Mascota activo en puerto {PUERTO} ===")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")