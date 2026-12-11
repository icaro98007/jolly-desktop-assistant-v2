import json
import os
import re
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

RUTA_ESTADO = Path(r"D:\Mascota\estado_usuario.json")
RUTA_DEBUG = Path(r"D:\Mascota\ultimo_raw_t82.txt")


def _escribir_atomico(ruta: Path, datos: dict):
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, ruta)


def _es_ruido_pantalla_bloqueo(texto: str) -> bool:
    t = texto.lower()
    indicadores_ruido = ("com.android.systemui", "aodservice", "pantalla de bloqueo", "keyguard_icononly")
    indicadores_salud = ("paso", "step", "bpm", "spo2", "mmhg", "hrv", "objetivo")
    return any(r in t for r in indicadores_ruido) and not any(s in t for s in indicadores_salud)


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
        bpm_val = int(m_bpm.group(1))
        if 35 <= bpm_val <= 220:
            extraidos["bpm"] = bpm_val
            extraidos["frecuencia_cardiaca"] = bpm_val

    m_pres = re.search(r"(\d{2,3}/\d{2,3})\s*mmHg", texto, re.IGNORECASE)
    if m_pres:
        extraidos["presion_arterial"] = m_pres.group(1)

    m_spo2 = re.search(r"(?:spo2|ox[ií]geno)[^\d]{0,15}(\d{2,3})\s*%|(\d{2,3})\s*%", texto, re.IGNORECASE)
    if m_spo2:
        val_spo2 = int(next(g for g in m_spo2.groups() if g is not None))
        if 70 <= val_spo2 <= 100:
            extraidos["spo2"] = val_spo2

    m_hrv = re.search(r"HRV[\s\S]{0,40}?(\d{2,3})", texto, re.IGNORECASE)
    if m_hrv:
        extraidos["hrv"] = int(m_hrv.group(1))

    m_temp = re.search(r"(\d{2}\.\d)\s*°?C", texto, re.IGNORECASE)
    if m_temp:
        temp_val = float(m_temp.group(1))
        if 34.0 <= temp_val <= 42.0:
            extraidos["temperatura"] = temp_val

    return extraidos


class HandlerBiometria(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        estado = json.loads(RUTA_ESTADO.read_text(encoding="utf-8")) if RUTA_ESTADO.exists() else {}
        self.wfile.write(json.dumps({"status": "activo", "puerto": 8765, "datos": estado}, ensure_ascii=False).encode("utf-8"))

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            RUTA_DEBUG.write_text(raw, encoding="utf-8")

            if _es_ruido_pantalla_bloqueo(raw):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ignorado_pantalla_bloqueo"}).encode("utf-8"))
                return

            entrante = {}
            try:
                parsed = json.loads(raw) if raw else {}
                if isinstance(parsed, dict):
                    entrante = parsed.get("body", parsed) if isinstance(parsed.get("body"), dict) else parsed
                else:
                    entrante = {"raw": str(parsed)}
            except Exception:
                entrante = {"raw": raw}

            hoy_str = datetime.now().strftime("%Y-%m-%d")
            actual = {"pasos": 0, "objetivo": 5000, "minutos_sin_caminar": 0, "fecha_registro": hoy_str}
            if RUTA_ESTADO.exists():
                try:
                    previo = json.loads(RUTA_ESTADO.read_text(encoding="utf-8"))
                    if previo.get("fecha_registro") and previo.get("fecha_registro") != hoy_str:
                        previo["pasos"] = 0
                        previo["porcentaje_meta"] = 0.0
                    actual.update(previo)
                except Exception:
                    pass

            actual["fecha_registro"] = hoy_str
            texto_bruto = json.dumps(entrante, ensure_ascii=False) if "raw" not in entrante else str(entrante["raw"])
            metricas_nuevas = _extraer_desde_raw(texto_bruto)
            actual.update(metricas_nuevas)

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

            if metricas_nuevas or any(k in entrante for k in ("pasos", "bpm", "spo2", "presion_arterial")):
                actual["ultima_actualizacion"] = datetime.now().isoformat()

            _escribir_atomico(RUTA_ESTADO, actual)

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "datos": actual}, ensure_ascii=False).encode("utf-8"))
        except Exception as e:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(str(e).encode("utf-8"))

    def log_message(self, format, *args):
        pass


def iniciar_servidor_biometria(puerto=8765):
    def _run():
        try:
            server = HTTPServer(("0.0.0.0", puerto), HandlerBiometria)
            server.serve_forever()
        except OSError:
            pass
    threading.Thread(target=_run, daemon=True).start()


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8765), HandlerBiometria).serve_forever()
