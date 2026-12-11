from pathlib import Path

ruta = Path(r"D:\Mascota\mascota_bruma.pyw")
lineas = ruta.read_text(encoding="utf-8").splitlines()

if not any("def _activar_modo_copilot(" in l for l in lineas):
idx = next(i for i, l in enumerate(lineas) if l.startswith("    def _agregar_log("))
bloque = [
    "    def _activar_modo_copilot(self, prompt, ctx=None):",
    "        def _ejecutar():",
    "            try:",
    "                if hasattr(self, 'root') and self.root: self.root.deiconify()",
    "                if hasattr(self, 'root') and self.root: self.root.lift()",
    "                entorno = (ctx or {}).get('entorno', 'general')",
    "                if hasattr(self, '_agregar_log'): self._agregar_log('Copilot [' + str(entorno) + '] analizando contexto...')",
    "            except Exception as exc:",
    "                print('Error en _activar_modo_copilot:', exc)",
    "        if hasattr(self, 'root') and self.root: self.root.after(0, _ejecutar)",
    "        else: _ejecutar()",
    "",
]
lineas = lineas[:idx] + bloque + lineas[idx:]
ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
print("Insertado en linea", idx + 1)
else:
print("Ya existe _activar_modo_copilot")
