import re
import unittest
from pathlib import Path
import importlib.util
import sys
from unittest.mock import patch, MagicMock

MASCOTA_DIR = Path(__file__).resolve().parent
RUTA_MASCOTA = MASCOTA_DIR / "mascota_bruma.pyw"


def cargar_modulo_bruma():
    if str(MASCOTA_DIR) not in sys.path:
        sys.path.insert(0, str(MASCOTA_DIR))
    spec = importlib.util.spec_from_file_location("mascota_bruma_mod", str(RUTA_MASCOTA))
    modulo = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(modulo)
    return modulo


class TestBrumaLogica(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = cargar_modulo_bruma()
        cls.bruma = cls.mod.BrumaAssistant.__new__(cls.mod.BrumaAssistant)
        cls.bruma.cerrando = False
        cls.bruma.procesando = False
        cls.bruma.hablando = False

    def test_normalizacion_transcripcion_voz(self):
        casos = [
            ("instala cari linus y doquer", "instala Kali Linux y Docker"),
            ("usa pai?ton con olama y ene ocho ene", "usa Python con Ollama y n8n"),
            ("revisa el disco eme dos y ese ese de y ene uve eme", "revisa el disco M.2 y SSD y NVMe"),
            ("vejejuta como ratch en el servidor", "ejecuta como root en el servidor"),
            ("  espacios   dobles   y   limpieza  ", "espacios dobles y limpieza"),
        ]
        for entrada, esperado in casos:
            with self.subTest(entrada=entrada):
                salida = self.bruma._normalizar_transcripcion_voz(entrada)
                self.assertEqual(salida, esperado)

    def test_limpieza_salida_modelo(self):
        msg_razonamiento = {
            "content": "",
            "thinking": (
                "Thinking Process:\n"
                "Analyze the Request: The user wants to know why total_items failed.\n"
                "1. **Drafting the response**: First explain loop.\n"
                "La variable total_items no está definida y debes validar len(valores) > 0 antes de dividir."
            ),
        }
        limpio = self.bruma._limpiar_salida_modelo(msg_razonamiento)
        self.assertNotIn("Thinking Process", limpio)
        self.assertNotIn("Analyze the Request", limpio)
        self.assertIn("total_items", limpio)

        msg_codigo = {
            "content": "```python\ndef calcular_promedio(valores):\n    return sum(valores) / len(valores) if valores else 0.0\n```"
        }
        self.assertIn("def calcular_promedio", self.bruma._limpiar_salida_modelo(msg_codigo))

    def test_deteccion_consulta_codigo_y_firmas_error(self):
        self.assertTrue(
            self.bruma._es_consulta_codigo_o_error(
                "def calcular_promedio(valores): return total / total_items"
            )
        )
        self.assertTrue(
            self.bruma._es_consulta_codigo_o_error(
                "Traceback (most recent call last): NameError: name 'total_items' is not defined"
            )
        )
        self.assertFalse(
            self.bruma._es_consulta_codigo_o_error(
                "revisa el estado de los contenedores y la memoria ram"
            )
        )

        firmas_error = (
            "traceback (most recent call last)",
            "syntaxerror:",
            "nameerror:",
            "typeerror:",
            "valueerror:",
            "zerodivisionerror:",
            "attributeerror:",
            "keyerror:",
            "indexerror:",
            "modulenotfounderror:",
            "importerror:",
            "runtimeerror:",
            "exception:",
            "failed with exit code",
            "command failed",
            # Docker
            "docker: error response from daemon",
            "error response from daemon:",
            "no such container:",
            "port is already allocated",
            "cannot connect to the docker daemon",
            "pull access denied",
            # SQL / PostgreSQL / SQLite
            "sqlstate[",
            "psycopg2.operationalerror",
            "operationalerror:",
            "database is locked",
            "syntax error at or near",
            "duplicate key value violates unique constraint",
            "deadlock detected",
            # HTTP / Red
            "http error 4",
            "http error 5",
            "connection refused",
            "connection reset by peer",
            "max retries exceeded",
            "read timed out",
            "name or service not known",
            "getaddrinfo failed",
        )
        patron_linea_archivo = re.compile(r'file\s+"[^"]+",\s+line\s+\d+', re.IGNORECASE)
        patron_codigo_largo = re.compile(
            r"(?m)^\s*(?:def |class |async def |import |from\s+\S+\s+import |return )",
            re.IGNORECASE,
        )

        def es_error_portapapeles(texto: str) -> bool:
            txt = (texto or "").strip()
            low = txt.lower()
            tiene_firma = any(f in low for f in firmas_error) or bool(patron_linea_archivo.search(txt))
            lineas = [ln for ln in txt.splitlines() if ln.strip()]
            parece_codigo_largo = (
                len(txt) > 400
                and len(lineas) >= 8
                and len(patron_codigo_largo.findall(txt)) >= 2
            )
            return len(txt) >= 15 and tiene_firma and not (parece_codigo_largo and "traceback" not in low)

        casos_positivos = [
            "ZeroDivisionError: division by zero in calcular_promedio",
            'File "app.py", line 42, in <module>',
            # Docker
            "docker: Error response from daemon: driver failed programming external connectivity on endpoint n8n_local",
            "Error response from daemon: No such container: postgres_jolly",
            "Bind for 0.0.0.0:5678 failed: port is already allocated",
            # SQL / PostgreSQL / SQLite
            "psycopg2.OperationalError: connection to server at 127.0.0.1, port 5432 failed: Connection refused",
            "sqlite3.OperationalError: database is locked",
            'ERROR: syntax error at or near "FROM" (SQLSTATE[42601])',
            'ERROR: duplicate key value violates unique constraint "users_email_key"',
            # HTTP / Red
            "urllib.error.HTTPError: HTTP Error 502: Bad Gateway",
            "requests.exceptions.HTTPError: 401 Client Error: HTTP Error 401: Unauthorized",
            "requests.exceptions.ConnectionError: Max retries exceeded with url: /api/chat",
            "requests.exceptions.ReadTimeout: HTTPSConnectionPool(host='api.local', port=443): Read timed out.",
        ]
        for muestra in casos_positivos:
            with self.subTest(muestra=muestra):
                self.assertTrue(es_error_portapapeles(muestra))

        casos_negativos = [
            "hola bruma como estas hoy",
            "docker ps -a",
            "SELECT id, nombre FROM usuarios WHERE activo = 1;",
            "HTTP 200 OK - servicio saludable",
        ]
        for muestra in casos_negativos:
            with self.subTest(muestra=muestra):
                self.assertFalse(es_error_portapapeles(muestra))

    def test_extraccion_emociones(self):
        casos = [
            ("Todo listo y funcionando. [EMOCION:feliz]", "Todo listo y funcionando.", "feliz"),
            ("Atención: el contenedor se detuvo. [EMOCION:sorprendido]", "Atención: el contenedor se detuvo.", "sorprendido"),
            ("Respuesta directa sin cambios. [EMOCION:NEUTRAL]", "Respuesta directa sin cambios.", "neutral"),
            ("Respuesta limpia sin etiqueta.", "Respuesta limpia sin etiqueta.", "neutral"),
        ]
        for bruto, texto_esperado, emo_esperada in casos:
            with self.subTest(bruto=bruto):
                m_emo = re.search(r"\[EMOCION:(feliz|sorprendido|neutral)\]", bruto, flags=re.IGNORECASE)
                emo = m_emo.group(1).lower() if m_emo else "neutral"
                limpio = re.sub(r"\[EMOCION:[^\]]*\]?", "", bruto, flags=re.IGNORECASE).strip()
                self.assertEqual(limpio, texto_esperado)
                self.assertEqual(emo, emo_esperada)

    def test_extraer_query_youtube(self):
        casos = [
            ("Bruma, pon synthwave en YouTube por favor", "synthwave"),
            ("oye bruma reproduce lo-fi beats y que se reproduzca", "lo-fi beats"),
            ("busca tutorial docker en youtube", "tutorial docker"),
            ("youtube", ""),
        ]
        for entrada, esperado in casos:
            with self.subTest(entrada=entrada):
                self.assertEqual(self.bruma._extraer_query_youtube(entrada), esperado)

    def test_yt_play_desde_texto_usa_busqueda_y_abre_url(self):
        logs = []
        self.bruma._agregar_log = lambda msg, limpiar=False: logs.append(str(msg))

        fake_ydl = MagicMock()
        fake_ydl.extract_info.return_value = {
            "entries": [{"id": "dQw4w9WgXcQ", "title": "Test Track"}]
        }
        fake_ydl_ctx = MagicMock()
        fake_ydl_ctx.__enter__.return_value = fake_ydl
        fake_ydl_ctx.__exit__.return_value = False

        fake_yt_dlp_mod = MagicMock()
        fake_yt_dlp_mod.YoutubeDL.return_value = fake_ydl_ctx

        with patch.dict(sys.modules, {"yt_dlp": fake_yt_dlp_mod}), \
             patch("webbrowser.open") as mock_open, \
             patch("threading.Thread") as mock_thread:
            def _run_immediate(target=None, args=(), kwargs=None, daemon=None):
                t = MagicMock()
                t.start = lambda: target(*args, **(kwargs or {})) if target else None
                return t
            mock_thread.side_effect = _run_immediate

            self.bruma._yt_play_desde_texto("Bruma, pon synthwave en YouTube")
            mock_open.assert_called_once_with("https://www.youtube.com/watch?v=dQw4w9WgXcQ&autoplay=1")
            self.assertTrue(any("Test Track" in line for line in logs))


if __name__ == "__main__":
    unittest.main(verbosity=2)