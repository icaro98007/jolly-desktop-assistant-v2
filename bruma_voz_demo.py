from __future__ import annotations

import winsound
from pathlib import Path
from bruma_tts import BrumaVoiceAdapter


def reproducir_wav(ruta_wav: Path) -> None:
    """Reproduce un archivo .wav en Windows esperando a que termine."""
    winsound.PlaySound(str(ruta_wav), winsound.SND_FILENAME)


def hablar_y_limpiar(tts: BrumaVoiceAdapter, texto: str) -> None:
    if not texto or not texto.strip():
        return

    wav_path = tts.synthesize_to_temp(text=texto, fmt="wav")
    try:
        reproducir_wav(wav_path)
    finally:
        wav_path.unlink(missing_ok=True)


if __name__ == "__main__":
    adaptador = BrumaVoiceAdapter()
    hablar_y_limpiar(adaptador, "Hola, esta es una prueba de reproducción y limpieza automática.")
    print("Listo: audio reproducido y temporal eliminado.")