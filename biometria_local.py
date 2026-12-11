import json
import time
from datetime import datetime
from pathlib import Path

RUTA_ESTADO = Path(r"D:\Mascota\estado_usuario.json")
_ultimo_aviso_sedentarismo = 0.0
_fecha_meta_notificada = ""
COOLDOWN_SEGUNDOS = 3600


def _calcular_antiguedad_minutos(datos: dict) -> int | None:
    ts_str = datos.get("ultima_actualizacion") or datos.get("ultima_sincronizacion")
    if ts_str:
        try:
            dt = datetime.fromisoformat(str(ts_str))
            diff = (datetime.now() - dt).total_seconds()
            if diff >= 0:
                return int(diff // 60)
        except Exception:
            pass
    if RUTA_ESTADO.exists():
        return int(max(0.0, time.time() - RUTA_ESTADO.stat().st_mtime) // 60)
    return None


def _formatear_antiguedad(minutos: int | None) -> str:
    if minutos is None:
        return "marca de tiempo desconocida"
    if minutos < 2:
        return "hace menos de 2 min"
    if minutos < 60:
        return f"hace {minutos} min"
    horas = minutos // 60
    mins = minutos % 60
    return f"hace {horas}h {mins}m"


def obtener_contexto_biometrico() -> str:
    if not RUTA_ESTADO.exists():
        return ""
    try:
        datos = json.loads(RUTA_ESTADO.read_text(encoding="utf-8"))
        pasos = datos.get("pasos", 0)
        meta = datos.get("objetivo", 5000)
        porcentaje = datos.get("porcentaje_meta", round((pasos / meta) * 100, 1) if meta else 0)
        quieto = datos.get("minutos_sin_caminar", 0)
        bpm = datos.get("bpm") or datos.get("frecuencia_cardiaca")
        presion = datos.get("presion_arterial")
        if not presion:
            sis = datos.get("presion_sistolica")
            dia = datos.get("presion_diastolica")
            if sis and dia:
                presion = f"{sis}/{dia}"
        spo2 = datos.get("spo2")
        hrv = datos.get("hrv")
        temp = datos.get("temperatura")
        sueno = datos.get("horas_sueno")

        mins_ant = _calcular_antiguedad_minutos(datos)
        etiqueta_tiempo = _formatear_antiguedad(mins_ant)

        partes = [f"{pasos}/{meta} pasos ({porcentaje}%)", f"{quieto} min inactivo"]
        if bpm:
            partes.append(f"pulso {bpm} bpm")
        if presion:
            partes.append(f"presión {presion} mmHg")
        if spo2:
            partes.append(f"SpO2 {spo2}%")
        if hrv:
            partes.append(f"HRV {hrv}")
        if temp:
            partes.append(f"temp {temp} °C")
        if sueno:
            partes.append(f"sueño {sueno} h")

        return f"[Telemetría T82 ({etiqueta_tiempo}): " + ", ".join(partes) + ".]"
    except Exception:
        return ""


def evaluar_alerta_proactiva() -> str:
    global _ultimo_aviso_sedentarismo, _fecha_meta_notificada
    if not RUTA_ESTADO.exists():
        return ""
    try:
        datos = json.loads(RUTA_ESTADO.read_text(encoding="utf-8"))
        mins_ant = _calcular_antiguedad_minutos(datos)
        if mins_ant is None or mins_ant > 45:
            return ""

        quieto = int(datos.get("minutos_sin_caminar", 0))
        pasos = int(datos.get("pasos", 0))
        meta = int(datos.get("objetivo", 5000))
        bpm = datos.get("bpm") or datos.get("frecuencia_cardiaca")
        ahora = time.time()
        hoy_str = datetime.now().strftime("%Y-%m-%d")

        if pasos >= meta and _fecha_meta_notificada != hoy_str:
            _fecha_meta_notificada = hoy_str
            return (
                f"Objetivo diario cumplido en el T82: llevas {pasos} pasos de {meta}. "
                "Buen ritmo, Hildebrando."
            )

        if quieto >= 60 and (ahora - _ultimo_aviso_sedentarismo) >= COOLDOWN_SEGUNDOS:
            _ultimo_aviso_sedentarismo = ahora
            extra_pulso = f" Pulso en {bpm} bpm." if bpm else ""
            return (
                f"Llevas {quieto} minutos inactivo frente al equipo y vas en {pasos} de {meta} pasos.{extra_pulso} "
                "Levántate dos minutos, hidrátate y reactiva circulación."
            )
    except Exception:
        pass
    return ""
