# -*- coding: utf-8 -*-
"""verificar_fomod.py: la plantilla publicada valida y el caso de Python no."""
import contextlib
import io
import os
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

from _paths import preparar_path, RAIZ

preparar_path()

import verificar_fomod as vf  # noqa: E402

DOC = os.path.join(RAIZ, "skills", "asset-nuevo-skyrim", "references",
                   "fomod.md")
XSI = "http://www.w3.org/2001/XMLSchema-instance"


def _plantilla():
    with open(DOC, encoding="utf-8") as fh:
        return re.search(r"```xml\n(.*?)```", fh.read(), re.S).group(1)


def _correr(*args):
    with contextlib.redirect_stdout(io.StringIO()) as s:
        codigo = vf.main(list(args))
    return codigo, s.getvalue()


class PlantillaTests(unittest.TestCase):

    def test_la_plantilla_de_la_referencia_pasa_con_sus_archivos(self):
        fallas, _ = vf.juzgar(_plantilla().encode("utf-8"), [
            "00 Base/MiMod.esp", "01 Texturas 2K/textures/a.dds",
            "02 Texturas 4K/textures/a.dds"])
        self.assertEqual(fallas, [])

    def test_y_sin_una_carpeta_no(self):
        fallas, _ = vf.juzgar(_plantilla().encode("utf-8"), [
            "00 Base/MiMod.esp", "01 Texturas 2K/textures/a.dds"])
        self.assertEqual(len(fallas), 1)
        self.assertIn("02 Texturas 4K", fallas[0])


class ElementTreeTests(unittest.TestCase):
    """La salida REAL de la biblioteca, no una cadena que la imita."""

    def setUp(self):
        ET.register_namespace("xsi", XSI)
        self.raiz = ET.fromstring(_plantilla())

    def test_la_cabecera_que_escribe_python_reprueba(self):
        b = io.BytesIO()
        ET.ElementTree(self.raiz).write(b, encoding="utf-8",
                                        xml_declaration=True)
        fallas, _ = vf.juzgar(b.getvalue())
        self.assertEqual(len(fallas), 1, fallas)
        self.assertIn("REGLA cabecera", fallas[0])

    def test_con_la_cabecera_de_la_referencia_pasa(self):
        texto = vf.CABECERA + "\n" + ET.tostring(self.raiz,
                                                 encoding="unicode")
        self.assertEqual(vf.juzgar(texto.encode("utf-8"))[0], [])


class PaqueteTests(unittest.TestCase):

    def _zip(self, archivos):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ruta = os.path.join(tmp.name, "m.zip")
        with zipfile.ZipFile(ruta, "w") as z:
            for n, datos in archivos.items():
                z.writestr(n, datos)
        return ruta, tmp.name

    def test_zip_y_carpeta_con_el_mod_un_nivel_adentro(self):
        ruta, carpeta = self._zip({"MiMod/Fomod/moduleconfig.xml": vf.SANO,
                                   "MiMod/00 Base/a.esp": "x"})
        self.assertEqual(_correr(ruta)[0], 0)
        with zipfile.ZipFile(ruta) as z:
            z.extractall(os.path.join(carpeta, "x"))
        self.assertEqual(_correr(os.path.join(carpeta, "x"))[0], 0)

    def test_sin_moduleconfig_no_es_exito(self):
        ruta, _ = self._zip({"a.esp": "x"})
        codigo, salida = _correr(ruta)
        self.assertEqual(codigo, 1)
        self.assertIn("no se pudo leer", salida)

    def test_sin_argumentos(self):
        self.assertEqual(_correr()[0], 2)

    def test_autotest(self):
        codigo, salida = _correr("--autotest")
        self.assertEqual(codigo, 0, salida)


if __name__ == "__main__":
    unittest.main()
