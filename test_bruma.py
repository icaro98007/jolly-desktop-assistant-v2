import re
import unittest
from pathlib import Path
import importlib.util
import sys
from unittest.mock import patch, MagicMock

MASCOTA_DIR = Path(__file__).resolve().parent
RUTA_MASCOTA = MASCOTA_DIR / "mascota_bruma.pyw"
RUTA_COPILOT = MASCOTA_DIR / "copilot_local.py"


def cargar_modulo(nombre_mod: str, ruta_archivo: Path):
    if str(MASCOTA_DIR) not in sys.path:
        sys.path.insert(0, str(MASCOTA_DIR))
    spec = importlib.util.spec_from_file_location(nombre_mod, str(ruta_archivo))
    modulo = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(modulo)
    return modulo


class TestBrumaLogica(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = cargar_modulo("mascota_bruma_mod", RUTA_MASCOTA)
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


class TestCopilotLocal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cop = cargar_modulo("copilot_local_mod", RUTA_COPILOT)

    def test_obtener_ventana_activa_clasifica_entornos(self):
        casos = [
            (101, "mascota_bruma.pyw - Visual Studio Code", "vscode"),
            (102, "Windows PowerShell", "terminal"),
            (103, "n8n - Workflow Editor - Google Chrome", "ia_local"),
            (104, "Documentación Python - Mozilla Firefox", "navegador"),
            (105, "Bloc de notas", "general"),
        ]
        for hwnd, titulo, entorno_esperado in casos:
            with self.subTest(titulo=titulo):
                def _fake_get_text(h, buf, max_len):
                    buf.value = titulo
                    return len(titulo)

                with patch.object(self.cop.user32, "GetForegroundWindow", return_value=hwnd), \
                     patch.object(self.cop.user32, "GetWindowTextLengthW", return_value=len(titulo)), \
                     patch.object(self.cop.user32, "GetWindowTextW", side_effect=_fake_get_text):
                    ctx = self.cop.obtener_ventana_activa()
                    self.assertEqual(ctx["hwnd"], hwnd)
                    self.assertEqual(ctx["titulo"], titulo)
                    self.assertEqual(ctx["entorno"], entorno_esperado)

    def test_leer_portapapeles_seguro_trunca_y_maneja_fallo(self):
        with patch.object(self.cop.user32, "OpenClipboard", return_value=False):
            self.assertEqual(self.cop.leer_portapapeles_seguro(), "")

        texto_largo = "x" * 120
        with patch.object(self.cop.user32, "OpenClipboard", return_value=True), \
             patch.object(self.cop.user32, "CloseClipboard", return_value=True), \
             patch.object(self.cop.user32, "GetClipboardData", return_value=12345), \
             patch.object(self.cop.kernel32, "GlobalLock", return_value=67890), \
             patch.object(self.cop.kernel32, "GlobalUnlock", return_value=True), \
             patch.object(self.cop.ctypes, "wstring_at", return_value=texto_largo):
            res = self.cop.leer_portapapeles_seguro(max_chars=50)
            self.assertTrue(res.startswith("x" * 50))
            self.assertIn("...[truncado]", res)

    def test_construir_prompt_copilot_seleccion_nueva_y_terminal(self):
        ctx_vscode = {"hwnd": 201, "titulo": "app.py - Visual Studio Code", "entorno": "vscode"}
        estados_clip = iter(["clip_anterior", "def sumar(a, b):\n    return a + b"])

        with patch.object(self.cop, "obtener_ventana_activa", return_value=ctx_vscode), \
             patch.object(self.cop, "_copiar_seleccion_activa") as mock_copiar, \
             patch.object(self.cop, "leer_portapapeles_seguro", side_effect=lambda: next(estados_clip)), \
             patch.object(self.cop, "_leer_estado_bruma", return_value="estado_ok"):
            prompt_vs, ctx_vs = self.cop.construir_prompt_copilot(hotkey_id=self.cop.HOTKEY_ID_B)
            mock_copiar.assert_called_once()
            self.assertTrue(ctx_vs["seleccion_capturada"])
            self.assertEqual(ctx_vs["hotkey"], "Ctrl+Alt+B")
            self.assertIn("def sumar(a, b):", prompt_vs)
            self.assertIn("estado_ok", prompt_vs)

        # En terminal no debe invocar _copiar_seleccion_activa ni reportar selección nueva si no cambió
        ctx_term = {"hwnd": 202, "titulo": "Windows PowerShell", "entorno": "terminal"}
        with patch.object(self.cop, "obtener_ventana_activa", return_value=ctx_term), \
             patch.object(self.cop, "_copiar_seleccion_activa") as mock_copiar_term, \
             patch.object(self.cop, "leer_portapapeles_seguro", return_value="ultimo_error_previo"), \
             patch.object(self.cop, "_leer_estado_bruma", return_value=""):
            prompt_t, ctx_t = self.cop.construir_prompt_copilot(hotkey_id=self.cop.HOTKEY_ID_M)
            mock_copiar_term.assert_not_called()
            self.assertFalse(ctx_t["seleccion_capturada"])
            self.assertEqual(ctx_t["hotkey"], "Ctrl+Alt+M")
            self.assertIn("ultimo_error_previo", prompt_t)


if __name__ == "__main__":
    unittest.main(verbosity=2)