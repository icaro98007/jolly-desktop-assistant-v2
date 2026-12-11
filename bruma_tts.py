from __future__ import annotations

import sys
import tempfile
from pathlib import Path

VOICESTUDIO_DIR = Path.home() / "voicestudio"
if str(VOICESTUDIO_DIR) not in sys.path:
    sys.path.append(str(VOICESTUDIO_DIR))

from voicestudio_client import VoiceStudioClient


class BrumaVoiceAdapter:
    """Adaptador TTS de Bruma respaldado por VoiceStudio local."""

    def __init__(self, voice: str = "default", model: str = "omnivoice") -> None:
        self.voice = voice
        self.model = model
        self.client = VoiceStudioClient()

    def synthesize_to_temp(self, text: str, fmt: str = "wav") -> Path:
        """Genera un archivo temporal de audio listo para reproducir en Bruma."""
        clean_text = text.strip()
        if not clean_text:
            raise ValueError("El texto a sintetizar está vacío.")

        tmp_file = tempfile.NamedTemporaryFile(
            prefix="bruma_", suffix=f".{fmt}", delete=False
        )
        temp_path = Path(tmp_file.name)
        tmp_file.close()

        try:
            return self.client.speak(
                text=clean_text,
                output_path=temp_path,
                voice=self.voice,
                model=self.model,
                response_format=fmt,  # type: ignore[arg-type]
            )
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise


if __name__ == "__main__":
    tts = BrumaVoiceAdapter()
    ruta = tts.synthesize_to_temp("Prueba de voz de Bruma.")
    print("OK:", ruta)