import json
import re
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

RUTA_ESTADO = Path(r"D:\Mascota\estado_usuario.json")
RUTA_DEBUG = Path(r"D:\Mascota\ultimo_raw_t82.txt")

def _extraer_desde_raw(texto: str) -> dict:
    extraidos = {}
    if not texto:
        return extraidos
    m_pasos = re.search(
        r"(?:step|paso)[^\n\]]*\]:\s*([\d.,]+)|([\d.,]{1,7})\s*paso|pasos?[\s:\]\r\n]+([\d.,]{1,7})|([\d.,]{1,7})[\s\r\n]+(?:pasos?|objetivo)",
        texto,
        re.IGNORECASE,
    )
    if m_pasos:
        val_pasos = next(g for g in m_pasos.groups() if g is not None)
        extraidos["pasos"] = int(re.sub(r"[.,]", "", val_pasos))
    m_bpm = re.search(r"(\d{2,3})\s*bpm", texto, re.IGNORECASE)
    if m_bpm:
        extraidos["bpm"] = int(m_bpm.group(1))
        extraidos["frecuencia_cardiaca"] = int(m_bpm.group(1))
    m_pres = re.search(r"(\d{2,3}/\d{2,3})\s*mmHg", texto, re.IGNORECASE)
    if m_pres:
        extraidos["presion_arterial"] = m_pres.group(1)
    m_spo2 = re.search(r"(\d{2,3})\s*%", texto)
    if m_spo2:
        extraidos["spo2"] = int(m_spo2.group(1))
    m_hrv = re.search(r"HRV[\s\S]{0,40}?(\d{2,3})", texto, re.IGNORECASE)
    if m_hrv:
        extraidos["hrv"] = int(m_hrv.group(1))
    m_temp = re.search(r"(\d{2}\.\d)\s*°?C", texto, re.IGNORECASE)
    if m_temp:
        extraidos["temperatura"] = float(m_temp.group(1))
    return extraidos

class HandlerBiometria(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            RUTA_DEBUG.write_text(raw, encoding="utf-8")

            entrante = {}
            try:
                parsed = json.loads(raw) if raw else {}
                if isinstance(parsed, dict):
                    entrante = parsed.get("body", parsed) if isinstance(parsed.get("body"), dict) else parsed
                else:
                    entrante = {"raw": str(parsed)}
            except Exception:
                entrante = {"raw": raw}

            actual = {"pasos": 0, "objetivo": 5000, "minutos_sin_caminar": 0}
            if RUTA_ESTADO.exists():
                try:
                    actual.update(json.loads(RUTA_ESTADO.read_text(encoding="utf-8")))
                except Exception:
                    pass

            texto_bruto = json.dumps(entrante, ensure_ascii=False) if "raw" not in entrante else str(entrante["raw"])
            actual.update(_extraer_desde_raw(texto_bruto))

            for k, v in entrante.items():
                if k != "raw" and v is not None and v != "":
                    try:
                        actual[k] = float(v) if "." in str(v) else int(v)
                    except ValueError:
                        actual[k] = v

            if actual.get("bpm") is not None:
                actual["frecuencia_cardiaca"] = actual["bpm"]
            if actual.get("objetivo", 0) > 0:
                actual["porcentaje_meta"] = round((actual.get("pasos", 0) / actual["objetivo"]) * 100, 1)
            actual["ultima_actualizacion"] = datetime.now().isoformat()

            RUTA_ESTADO.write_text(json.dumps(actual, indent=2, ensure_ascii=False), encoding="utf-8")

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "datos": actual}).encode("utf-8"))
        except Exception as e:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(str(e).encode("utf-8"))

    def log_message(self, format, *args):
        pass

def iniciar_servidor_biometria(puerto=8765):
    def _run():
        server = HTTPServer(("0.0.0.0", puerto), HandlerBiometria)
        server.serve_forever()
    threading.Thread(target=_run, daemon=True).start()

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8765), HandlerBiometria).serve_forever()


