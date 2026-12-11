import json
import time
from pathlib import Path

RUTA_ESTADO = Path(r"D:\Mascota\estado_usuario.json")
_ultimo_aviso_sedentarismo = 0
COOLDOWN_SEGUNDOS = 3600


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

        partes = [f"{pasos}/{meta} pasos hoy ({porcentaje}%)", f"{quieto} min sin caminar"]
        if bpm:
            partes.append(f"pulso {bpm} bpm")
        if presion:
            partes.append(f"presión {presion} mmHg")
        if spo2:
            partes.append(f"SpO2 {spo2}%")
        if hrv:
            partes.append(f"HRV {hrv}")
        if temp:
            partes.append(f"temperatura {temp} °C")
        if sueno:
            partes.append(f"sueño {sueno} h")

        return "[Telemetría del usuario: " + ", ".join(partes) + ".]"
    except Exception:
        return ""


def evaluar_alerta_proactiva() -> str:
    global _ultimo_aviso_sedentarismo
    if not RUTA_ESTADO.exists():
        return ""
    try:
        if (time.time() - RUTA_ESTADO.stat().st_mtime) > 2700:
            return ""

        datos = json.loads(RUTA_ESTADO.read_text(encoding="utf-8"))
        quieto = int(datos.get("minutos_sin_caminar", 0))
        pasos = int(datos.get("pasos", 0))
        meta = int(datos.get("objetivo", 5000))
        ahora = time.time()

        if quieto >= 60 and (ahora - _ultimo_aviso_sedentarismo) >= COOLDOWN_SEGUNDOS:
            _ultimo_aviso_sedentarismo = ahora
            return (
                f"Llevas {quieto} minutos sin caminar y vas en {pasos} de {meta} pasos hoy. "
                "Tómate dos minutos para estirarte y tomar agua antes de seguir."
            )
    except Exception:
        pass
    return ""
