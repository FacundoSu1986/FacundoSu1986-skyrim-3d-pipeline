# -*- coding: utf-8 -*-
"""Las observaciones de nieve de verificar_plugin.py, sobre bytes escritos."""
import os
import struct
import tempfile
import unittest

from _paths import preparar_path

preparar_path()

import escritor_plugin as ep  # noqa: E402
import nif_sintetico as ns  # noqa: E402
import verificar_plugin as vp  # noqa: E402

STAT, MATO = 0x01000801, 0x01000802


def _dnam(nieve=1, mato=MATO, angulo=90.0):
    return struct.pack("<fIB3x", angulo, mato, nieve)


def _data(nieve=1):
    return struct.pack("<11fI", *([1.0] * 11 + [1])) + (
        b"" if nieve is None else struct.pack("<I", nieve))


class NieveTests(unittest.TestCase):

    def _juzgar(self, dnam, data=None, nif=None):
        grupos = [ep.grupo("STAT", [ep.record(
            "STAT", STAT, [ep.sub("EDID", b"a\x00"),
                           ep.sub("MODL", b"Roca\\r.nif\x00"),
                           ep.sub("DNAM", dnam)])])]
        if data is not None:
            grupos.append(ep.grupo("MATO", [ep.record(
                "MATO", MATO, [ep.sub("EDID", b"b\x00"),
                               ep.sub("DATA", data)])]))
        datos = ep.tes4(["Skyrim.esm"], len(grupos) * 2, 0x803) \
            + b"".join(grupos)
        with tempfile.TemporaryDirectory() as tmp:
            ruta = os.path.join(tmp, "a.esl")
            with open(ruta, "wb") as fh:
                fh.write(datos)
            if nif is not None:
                os.makedirs(os.path.join(tmp, "meshes", "roca"))
                with open(os.path.join(tmp, "meshes", "roca", "r.nif"),
                          "wb") as fh:
                    fh.write(nif)
            return vp.juzgar(vp.leer(ruta))

    def _notas(self, dnam, data=None):
        fallas, notas = self._juzgar(dnam, data)
        self.assertEqual(fallas, [])
        return " | ".join(notas)

    def test_la_raiz_de_la_malla_es_un_BSFadeNode(self):
        """El cierre de NordicMonument.esp: MATO de un master y raiz NiNode."""
        for raiz, mato, falla in (("NiNode", 0x00108A84, True),
                                  ("NiNode", MATO, True),
                                  ("BSFadeNode", 0x00108A84, False),
                                  ("NiNode", 0, False)):
            with self.subTest(raiz=raiz, mato=mato):
                fallas = self._juzgar(_dnam(mato=mato),
                                      nif=ns.construir(raiz)[0])[0]
                self.assertEqual([x[:16] for x in fallas],
                                 ["REGLA nieve raiz"] if falla else [])

    def test_una_malla_rota_no_corta_la_lectura(self):
        self.assertEqual(self._juzgar(_dnam(), nif=b"x\n")[0], [])

    def test_de_acuerdo_no_avisa(self):
        for v in (0, 1):
            with self.subTest(v=v):
                n = self._notas(_dnam(v), _data(v))
                self.assertIn("angulo 90", n)
                self.assertNotIn("no coincide", n)

    def test_en_desacuerdo_avisa_en_los_dos_sentidos(self):
        for s, m in ((0, 1), (1, 0), (1, None)):
            with self.subTest(stat=s, mato=m):
                self.assertIn("no coincide", self._notas(_dnam(s), _data(m)))

    def test_material_de_un_master(self):
        self.assertIn("es de un master", self._notas(_dnam(mato=0x1234)))

    def test_material_inexistente(self):
        self.assertIn("no existe", self._notas(_dnam()))

    def test_material_que_no_es_mato(self):
        self.assertIn("no un MATO", self._notas(_dnam(mato=STAT)))

    def test_nieve_sin_material(self):
        self.assertIn("ningun material", self._notas(_dnam(mato=0)))

    def test_sin_material_ni_nieve_no_dice_nada(self):
        n = self._notas(_dnam(0, mato=0))
        self.assertNotIn("material", n)

    def test_angulo_fuera_de_rango(self):
        self.assertIn("fuera del 30-120", self._notas(_dnam(angulo=0.0),
                                                       _data()))


if __name__ == "__main__":
    unittest.main()
