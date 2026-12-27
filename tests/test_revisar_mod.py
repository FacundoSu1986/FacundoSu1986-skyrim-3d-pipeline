# -*- coding: utf-8 -*-
"""revisar_mod.py sobre mods armados byte a byte: el sano no reprueba, y cada
rotura, una por vez, si."""
import contextlib
import io
import os
import struct
import tempfile
import unittest
import zipfile

from _paths import preparar_path

preparar_path()

import nif_sintetico as ns  # noqa: E402
import plugin_sintetico as ps  # noqa: E402
import revisar_mod as rm  # noqa: E402

NIF = "meshes/Weapons/Prueba/arma.nif"
HOJA = "meshes/prueba/hoja.nif"
TEX = "textures/prueba/hoja.dds"


def _material(*rutas):
    return ns.construir_con_material(rutas=rutas)[0]


def _mod():
    """Un hacha con su plugin, su NIF, otra malla con textura y su DDS."""
    return {"MiMod.esp": ps.construir_weap()[0],
            NIF: ns.construir_arma("WeaponBack")[0],
            HOJA: _material("textures\\prueba\\hoja.dds"),
            TEX: rm._dds()}


class RevisarModTests(unittest.TestCase):

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = t.name

    def _escribir(self, archivos):
        raiz = os.path.join(self.tmp, "mod")
        for r, b in archivos.items():
            p = os.path.join(raiz, *r.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as fh:
                fh.write(b)
        return raiz

    def _inf(self, archivos):
        return rm.revisar(self._escribir(archivos))

    def _reprueba(self, archivos, marca):
        inf = self._inf(archivos)
        self.assertEqual(len(inf.arregla), 1, inf.arregla)
        self.assertIn(marca, inf.arregla[0][1])

    def _correr(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as s:
            codigo = rm.main(list(args))
        return codigo, s.getvalue()

    def test_el_mod_sano_no_dice_nada(self):
        inf = self._inf(_mod())
        self.assertEqual((inf.arregla, inf.revisa), ([], []))
        self.assertEqual(inf.cuenta, {"plugin": 1, "malla": 2, "textura": 1})
        self.assertTrue(inf.detalle, "lo de rutina va al detalle")

    def test_el_mismo_mod_en_zip_y_en_fomod(self):
        ruta = os.path.join(self.tmp, "m.zip")
        with zipfile.ZipFile(ruta, "w") as z:
            for r, b in _mod().items():
                z.writestr("00 Base/" + r, b)
            z.writestr("fomod/ModuleConfig.xml", rm.verificar_fomod.SANO)
        codigo, salida = self._correr(ruta)
        self.assertEqual(codigo, 0, salida)
        self.assertNotIn("REVISÁ", salida)
        self.assertIn("probalo en el juego", salida)

    def test_prn_equivocado(self):
        self._reprueba(dict(_mod(), **{NIF: ns.construir_arma("SHIELD")[0]}),
                       "Prn")

    def test_formversion(self):
        d = bytearray(_mod()["MiMod.esp"])
        d[20:22] = struct.pack("<H", 0)
        self._reprueba(dict(_mod(), **{"MiMod.esp": bytes(d)}), "formVersion")

    def test_esl_fuera_de_rango(self):
        d = _mod()["MiMod.esp"].replace(struct.pack("<I", 0x01000800),
                                        struct.pack("<I", 0x01001800))
        m = _mod()
        del m["MiMod.esp"]
        self._reprueba(dict(m, **{"MiMod.esl": d}), "0xFFF")
        # El mismo plugin sin ser ESL no tiene ese tope
        with tempfile.TemporaryDirectory() as self.tmp:
            self.assertEqual(
                self._inf(dict(m, **{"MiMod.esp": d})).arregla, [])

    def test_nif_de_le(self):
        d = bytearray(_mod()[HOJA])
        i = len(ns.CABECERA) + 4 + 1 + 4 + 4
        self.assertEqual(struct.unpack_from("<I", d, i)[0], 100)
        d[i:i + 4] = struct.pack("<I", 83)
        self._reprueba(dict(_mod(), **{HOJA: bytes(d)}), "Skyrim LE")

    def test_colision_sin_inercia(self):
        nif = ns.construir_con_colision((1.0, 1.0, 1.0), 0.1, 9.0,
                                        (0.0, 0.0, 0.0))[0]
        self._reprueba(dict(_mod(), **{"meshes/prueba/caja.nif": nif}),
                       "inercia")

    def test_textura_en_el_disco_del_autor(self):
        self._reprueba(dict(_mod(), **{HOJA: _material(
            "C:\\Users\\yo\\hoja.dds")}), "TU disco")

    def test_textura_que_falta_segun_la_carpeta(self):
        for ruta, marca in (("textures\\prueba\\hoja_n.dds", "mal escrito"),
                            ("textures\\weapons\\iron\\a.dds", "del juego")):
            with self.subTest(ruta=ruta):
                inf = self._inf(dict(_mod(), **{HOJA: _material(ruta)}))
                self.assertEqual(inf.arregla, [])
                self.assertEqual(len(inf.revisa), 1, inf.revisa)
                self.assertIn(marca, inf.revisa[0][1])

    def test_script_con_una_cadena_que_no_entra(self):
        """La explicacion entre llaves de un .psc se compila como una cadena
        mas: con 4212 bytes el juego se cerraba antes del menu."""
        s = "scripts/a.pex"
        inf = self._inf(dict(_mod(), **{s: rm._pex(b"a", b"x" * 4095)}))
        self.assertEqual((inf.arregla, inf.revisa), ([], []))
        self.assertEqual(inf.cuenta["script"], 1)
        # Tambien en la carpeta de un FOMOD
        for ruta in (s, "10 Opcion/Scripts/b.pex"):
            with self.subTest(ruta=ruta), \
                    tempfile.TemporaryDirectory() as self.tmp:
                self._reprueba(dict(_mod(), **{ruta: rm._pex(
                    b"a", "Los vigías".encode("utf-8") + b"x" * 4201)}),
                    "cadena de 4212 bytes")

    def test_cadenas_del_pex(self):
        self.assertEqual(rm.cadenas_del_pex(rm._pex(b"uno", b"", b"dos")),
                         [b"a.psc", b"", b"", b"uno", b"", b"dos"])

    def test_malla_del_plugin_que_falta(self):
        m = _mod()
        del m[NIF]
        self.assertTrue(any("weapons/prueba/arma.nif" in t
                            for _d, t in self._inf(m).revisa))

    def test_un_record_corrupto_no_corta_la_revision(self):
        """Un subrecord que declara mas bytes de los que hay:
        tiene que ser una falla y no un traceback."""
        d = _mod()["MiMod.esp"]
        i = d.index(b"MODL", d.index(b"STAT", d.index(b"STAT") + 4))
        d = d[:i + 4] + struct.pack("<H", 9999) + d[i + 6:]
        inf = self._inf(dict(_mod(), **{"MiMod.esp": d}))
        self.assertTrue(any("no se puede leer" in t or "no se pudo leer" in t
                            for _d, t in inf.arregla), inf.arregla)
        self.assertEqual(inf.cuenta["malla"], 2)

    def test_las_ajenas_van_en_un_solo_aviso(self):
        m = _mod()
        for k in range(20):
            m["meshes/prueba/h%d.nif" % k] = _material(
                "textures\\juego\\t%02d.dds" % k)
        inf = self._inf(m)
        self.assertEqual(len(inf.revisa), 1, inf.revisa)
        self.assertIn("20 archivo(s)", inf.revisa[0][1])
        self.assertIn("y 12 mas", inf.revisa[0][1])

    def test_la_salida_habla_para_la_persona(self):
        """Lo tecnico sale solo con --detalle, y el mismo problema en dos
        archivos se dice una vez."""
        m = dict(_mod(), **{NIF: ns.construir_arma("SHIELD")[0],
                            TEX: rm._dds(mips=1),
                            "textures/prueba/b.dds": rm._dds(mips=1)})
        raiz = self._escribir(m)
        codigo, salida = self._correr(raiz)
        self.assertEqual(codigo, 1)
        self.assertNotIn("REGLA", salida)
        self.assertIn("(objeto 01000800 en xEdit)", salida)
        self.assertEqual(salida.count("titilar"), 1)
        self.assertIn("textures/prueba/b.dds, textures/prueba/hoja.dds",
                      salida)
        self.assertIn("REGLA WEAP Prn", self._correr(raiz, "--detalle")[1])

    def test_no_modifica_el_mod(self):
        raiz = self._escribir(_mod())
        self._correr(raiz)
        for r, b in _mod().items():
            with open(os.path.join(raiz, *r.split("/")), "rb") as fh:
                self.assertEqual(fh.read(), b, r)
        self.assertEqual(sum(len(f) for _b, _d, f in os.walk(raiz)), 4)

    def test_codigos_de_salida(self):
        self.assertEqual(self._correr()[0], 2)
        self.assertEqual(self._correr("--otra")[0], 2)
        self.assertEqual(self._correr(os.path.join(self.tmp, "no"))[0], 1)
        vacia = os.path.join(self.tmp, "vacia")
        os.makedirs(vacia)
        codigo, salida = self._correr(vacia)
        self.assertEqual(codigo, 1)
        self.assertIn("NO está listo", salida)

    def test_autotest(self):
        codigo, salida = self._correr("--autotest")
        self.assertEqual(codigo, 0, salida)


if __name__ == "__main__":
    unittest.main()
