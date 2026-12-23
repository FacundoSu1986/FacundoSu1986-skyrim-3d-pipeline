# -*- coding: utf-8 -*-
"""Todo mensaje que un control puede dar tiene su version para la persona.

Dos pasos que se necesitan: (1) se juntan mensajes REALES corriendo los
autotests de los controles y los casos de abajo, y cada uno se tiene que
traducir; (2) se leen del codigo las plantillas de mensaje, y cada una tiene
que haber salido en (1). Asi, un mensaje nuevo pone rojo el (2) hasta que
alguien arma su caso, y entonces el (1) hasta que lo traduce.
"""
import ast
import contextlib
import io
import os
import re
import struct
import unittest

from _paths import preparar_path

preparar_path()

import colision_caja as cc  # noqa: E402
import mensajes_usuario as mu  # noqa: E402
import revisar_mod as rm  # noqa: E402
import test_nieve_direccional as tn  # noqa: E402
import test_revisar_mod as tr  # noqa: E402
import verificar_fomod as vf  # noqa: E402
import verificar_plugin as vp  # noqa: E402

# Palabras de quien mantiene los controles, no de quien hace un mod
JERGA = re.compile(r"\b(REGLA|OBS|FormID|formVersion|vanilla|master|records?|"
                   r"override|bhk\w*|NaN|Havok|semieje|DNAM|WNAM|MODL|TES4|"
                   r"esquema|atributo|trampa)\b(?!s for ESL)")


def _espiar(modulo, correr):
    """Los mensajes de `modulo.juzgar` mientras corre `correr`."""
    vistos, real = [], modulo.juzgar

    def juzgar(*a, **k):
        fallas, notas = real(*a, **k)
        vistos.extend(fallas + notas)
        return fallas, notas

    modulo.juzgar = juzgar
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            correr()
    finally:
        modulo.juzgar = real
    return vistos


def _correr_casos(*clases):
    """Los tests de otras clases, como fuente de mods rotos."""
    suite = unittest.TestSuite(
        unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in clases)
    suite.run(unittest.TestResult())


def _plugin_extra():
    """Lo que el autotest de verificar_plugin.py no arma."""
    r = {"tipo": "WEAP", "form_id": 0x01000800, "version": 44}
    w = {"DATA": 10, "DNAM": 100, "WNAM": None, "anim": 6, "MODL": "x.nif",
         "nif": "x.nif", "prn": None, "nif_error": "ValueError: x"}
    base = {"n_masters": 1, "error": None}
    vp.juzgar(dict(base, records=[dict(r, weap=w)]))
    vp.juzgar(dict(base, records=[dict(r, version=0)] * 30))
    vp.juzgar(dict(base, records=[dict(r, tipo="STAT", nieve={
        "angulo": 90.0, "mato": 0x800, "nieve": True, "nif": "a.nif",
        "raiz": "NiNode"})]))
    vp.juzgar(dict(base, records=[
        dict(r, tipo="STAT", layout=[("DNAM", bytes(8))]),
        dict(r, tipo="STAT", version=39, layout=[("DNAM", bytes(8))])]))
    vp.juzgar(vp.leer("no existe.esp"))
    vp.juzgar(dict(base, localizado=False, records=[
        {"tipo": "MISC", "form_id": 0x800, "version": 44, "full": b"Axe\0"}]))


def mensajes():
    """{modulo: [mensajes]}. El Informe se espia aparte: ahi caen los de
    revisar_mod.py y los de los otros controles vistos desde un mod entero."""
    todos = {vp: [], vf: [], cc: [], rm: []}
    todos[vp] = _espiar(vp, lambda: (vp.autotest(), _plugin_extra(),
                                     _correr_casos(tn.NieveTests)))
    raros = [
        vf.SANO.replace("<description>d", "<description><b/>d"),
        vf.SANO.replace('destination=""', 'destination="Data/x"'),
        vf.SANO.replace('source="00 Base"', 'source=""'),
        vf.SANO.replace("<folder", "<file"),
        vf.SANO.replace('<folder source="00 Base"', '<file source="nada"'),
        vf.SANO.replace("<installSteps", '<moduleImage path="n.png"/>'
                                         "<installSteps"),
        vf.SANO.replace("UTF-8", "UTF-16"),
        vf.SANO.replace("</plugins>", '<plugin name="b"/></plugins>')
               .replace(' order="Explicit"', ""),
        vf.SANO[:-9]]
    todos[vf] = _espiar(vf, lambda: (
        vf.autotest(), vf.juzgar(vf.SANO.encode("utf-8")),
        [vf.juzgar(x.encode("utf-8"), ["00 Base/a.nif"]) for x in raros]))
    todos[cc] = _espiar(cc, cc.autotest) + cc.juzgar({"error": "bhkX"})[0]

    vistos, real = [], rm.revisar

    def revisar(raiz):
        inf = real(raiz)
        vistos.extend(t for _d, t in inf.arregla + inf.revisa)
        return inf

    class Extra(tr.RevisarModTests):
        def runTest(self):
            m = tr._mod()
            hondo = dict(("x/" + k, v) for k, v in m.items())
            self._inf(hondo)
            d = m["MiMod.esp"]
            bajo = d.replace(struct.pack("<I", 0x01000801),
                             struct.pack("<I", 0x01000000))
            con = d.replace(b"Weapons\\Prueba", b"meshes\\Prueb\\a")
            # Un MISC sin FULL: verificar_plugin.py no lo abre, revisar_mod.py si
            misc = d.replace(b"STAT", b"MISC").replace(
                b"MODL\x18\x00", b"MODL\xff\x7f", 1)
            self._inf({"m.esp": misc})
            self._inf({"a.esl": bajo, "b.esp": con, "c.esp": d[:-3],
                       "fomod/ModuleConfig.xml": b"x",
                       "y/fomod/ModuleConfig.xml": b"x"})

    rm.revisar = revisar
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            rm.autotest()
            _correr_casos(tr.RevisarModTests)
            Extra().run(unittest.TestResult())
    finally:
        rm.revisar = real
    todos[rm] = vistos
    return todos


def plantillas(modulo):
    """El comienzo literal, hasta el primer %, de cada mensaje del codigo."""
    with open(modulo.__file__, encoding="utf-8") as fh:
        arbol = ast.parse(fh.read())
    fuera = set()
    for n in ast.walk(arbol):
        if isinstance(n, ast.FunctionDef) and n.name == "autotest":
            fuera.update(id(x) for x in ast.walk(n))
    out = set()
    for n in ast.walk(arbol):
        if id(n) in fuera:
            continue
        if modulo is rm:
            # inf.falla(donde, TEXTO) / inf.aviso(donde, TEXTO)
            if not (isinstance(n, ast.Call)
                    and getattr(n.func, "attr", "") in ("falla", "aviso")):
                continue
            t = n.args[1]
            t = t.left if isinstance(t, ast.BinOp) else t
        else:
            t = n
        if isinstance(t, ast.Constant) and isinstance(t.value, str) \
                and (modulo is rm or re.match(r"REGLA (?!\d)|OBS ", t.value)):
            out.add(t.value)
    return out


def _regex(plantilla):
    """La plantilla con % como expresion: %s, %d, %08X... son comodines."""
    partes = re.split(r"%[-0-9.]*[a-zA-Z]", plantilla.replace("%%", "\0"))
    return re.compile(".*?".join(re.escape(p) for p in partes)
                      .replace("\0", "%"), re.S)


class MensajesTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.vistos = mensajes()
        cls.todos = sorted(set(sum(cls.vistos.values(), [])))

    def test_cada_plantilla_del_codigo_salio_alguna_vez(self):
        for modulo in (vp, vf, cc, rm):
            nombre = os.path.basename(modulo.__file__)
            hay = plantillas(modulo)
            self.assertGreater(len(hay), 2, nombre)
            for p in sorted(hay):
                with self.subTest(control=nombre, mensaje=p[:70]):
                    patron = _regex(p)
                    self.assertTrue(
                        any(patron.match(t) for t in self.vistos[modulo]),
                        "ningun caso produce este mensaje: agrega uno")

    def test_cada_mensaje_tiene_su_traduccion(self):
        self.assertGreater(len(self.todos), 100)
        for t in self.todos:
            limpio = re.sub(r"^OBS ", "", t)
            if rm.RUTINA.search(limpio) or "formula de caja" in t:
                continue
            with self.subTest(mensaje=t[:90]):
                problema, arreglo = mu.traducir(limpio)
                self.assertNotEqual(problema, limpio, "sin traducir")
                self.assertTrue(arreglo.strip(), "no dice que hacer")
                self.assertIsNone(JERGA.search(problema + " " + arreglo),
                                  problema + " | " + arreglo)

    def test_no_hay_traducciones_de_mas(self):
        """Una fila que no agarra ningun mensaje real esta muerta: o cambio el
        mensaje o la tapa una de arriba."""
        usadas = set()
        for t in self.todos:
            t = re.sub(r"^OBS ", "", t)
            usadas.add(next((p.pattern for p, _q in mu.TABLA if p.search(t)),
                            None))
        sobran = [p.pattern for p, _q in mu.TABLA if p.pattern not in usadas]
        self.assertEqual(sobran, [])

    def test_uno_desconocido_se_muestra_crudo(self):
        self.assertEqual(mu.traducir("REGLA nueva: x"), ("REGLA nueva: x", ""))

    def test_el_lugar_del_xml_usa_los_nombres_de_la_persona(self):
        self.assertEqual(
            mu._lugar("/config/installSteps/installStep[Texturas 2K/4K]"
                      "/optionalFileGroups/group[g]/plugins"),
            "<plugins> (en Texturas 2K/4K > g)")
        self.assertEqual(mu._lugar("/config"), "<config>")
        self.assertEqual(mu._lugar("/config/x[a]/plugin[2K]"),
                         "<plugin> (en a > 2K)")


if __name__ == "__main__":
    unittest.main()
