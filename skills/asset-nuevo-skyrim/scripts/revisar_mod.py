# -*- coding: utf-8 -*-
"""Revisa un mod entero con un solo comando y dice que arreglar.

    python revisar_mod.py <carpeta del mod | mod.zip> [--detalle]
    python revisar_mod.py --autotest

Exit: 0 sin fallas, 1 hay algo que arreglar (o no hubo nada que revisar),
2 argumentos que no sirven. Python puro: no abre Blender ni el juego, y no
modifica el mod.

Mira que hay en el paquete y corre lo que corresponde:
    plugin (.esp .esl .esm)  verificar_plugin.py, el rango de FormIDs de un ESL
                             (esl.py) y los .nif que nombra
    malla (.nif)             que se lea, que sea de SE, las cajas de colision
                             (colision_caja.py) y las texturas que nombra
    textura (.dds)           que sea un DDS, potencia de dos, mipmaps
    script (.pex)            que ninguna cadena cierre el juego al cargarlo
    fomod/                   verificar_fomod.py
    el paquete               donde esta cada cosa y archivos de trabajo

ARREGLA es lo que reprueba. REVISA no reprueba: puede estar bien, y el script
no tiene como saberlo -- una textura que no esta en el mod puede ser del juego.

Lo que se imprime esta dicho para quien hace el mod: que pasa, que hacer y
donde (mensajes_usuario.py). --detalle agrega el texto tecnico de cada
control, que es el que sirve para arreglar un script o preguntarle a otro.

De donde sale lo que este archivo agrega a los otros controles: la version BS
100 la tienen 22.393 de las 22.394 mallas vanilla; 0 de 32.241 texturas tienen
un lado que no sea potencia de dos (census/hallazgos_texturas.md, 4). Las
texturas sin mipmaps existen en el vanilla (192), por eso es REVISA. El tope de
las cadenas de un .pex sale de un cierre real; la mas larga de los 14.302
scripts oficiales mide 2.037 bytes (references/trampas.md, 30).
"""
import os
import re
import struct
import sys
import tempfile
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import colision_caja  # noqa: E402
import esl  # noqa: E402
import mensajes_usuario  # noqa: E402
import nif_nodos  # noqa: E402
import verificar_fomod  # noqa: E402
import verificar_plugin  # noqa: E402

MAX_LISTA = 8
BS_SE = 100
# El juego copia cada cadena de un .pex en 4096 bytes y le agrega un cero
TOPE_CADENA = 4095
MAGIA_PEX = b"\xfa\x57\xc0\xde"
PLUGINS = (".esp", ".esl", ".esm")
MODELOS = ("MODL", "MOD2", "MOD3", "MOD4", "MOD5")
DE_TRABAJO = (".blend", ".blend1", ".bak", ".psd", ".xcf", ".kra", ".obj",
              ".fbx", ".glb", ".gltf", ".max", ".tmp", ".py")
IMAGENES = (".png", ".tga", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff")

# Observaciones que solo dicen "esto se miro": van con --detalle. Es una lista
# de lo que se ESCONDE, asi que una observacion nueva se ve hasta que alguien
# decida lo contrario.
RUTINA = re.compile(
    r"record\(s\) propio\(s\)|comprobada\(s\)|, el de su tipo \(|"
    r"buscados en el paquete|: material direccional |"
    r"es un baston: Prn |es de un master y no se puede verificar|"
    r"de layout comprobado\(s\)|pasan la REGLA 8: |"
    r"lleva OFST \(\d+ entradas, todas dentro")


def _cortar(cosas):
    resto = len(cosas) - MAX_LISTA
    return ", ".join(cosas[:MAX_LISTA]) + (
        " y %d mas" % resto if resto > 0 else "")


class Informe(object):
    def __init__(self):
        self.arregla, self.revisa, self.detalle = [], [], []
        self.cuenta = {}
        self.ajenas = {}          # {ruta que el mod no trae: quien la usa}

    def falla(self, donde, texto):
        self.arregla.append((donde, texto))

    def aviso(self, donde, texto):
        self.revisa.append((donde, texto))

    def nota(self, donde, texto):
        texto = re.sub(r"^OBS ", "", texto)
        (self.detalle if RUTINA.search(texto)
         else self.revisa).append((donde, texto))

    def sumar(self, que):
        self.cuenta[que] = self.cuenta.get(que, 0) + 1


def _norm(ruta):
    return ruta.replace("\\", "/").strip("/").lower()


def _desde(ruta, carpeta):
    """`ruta` a partir de su ultima `carpeta`/, o None. Con un FOMOD las
    mallas estan en 00 Base/meshes/...: lo que importa es de ahi en mas."""
    partes = _norm(ruta).split("/")
    for i in range(len(partes) - 2, -1, -1):
        if partes[i] == carpeta:
            return "/".join(partes[i:])
    return None


class Paquete(object):
    def __init__(self, raiz):
        self.raiz = raiz
        self.archivos = sorted(
            os.path.relpath(os.path.join(b, f), raiz).replace(os.sep, "/")
            for b, _d, fs in os.walk(raiz) for f in fs)
        self.juego = set()        # rutas como las ve el juego
        for a in self.archivos:
            for c in ("meshes", "textures"):
                r = _desde(a, c)
                if r:
                    self.juego.add(r)
        self.carpetas = set(r.rsplit("/", 1)[0] for r in self.juego)

    def con(self, *ext):
        return [a for a in self.archivos if a.lower().endswith(ext)]

    def abs(self, rel):
        return os.path.join(self.raiz, *rel.split("/"))


def _faltantes(inf, donde, rutas, que, pkg):
    """Lo que un archivo nombra y el mod no trae. Si el mod SI trae otros
    archivos de esa misma carpeta, lo mas probable es que falte."""
    faltan = sorted(set(r for r in rutas if r not in pkg.juego))
    propias = [r for r in faltan if r.rsplit("/", 1)[0] in pkg.carpetas]
    ajenas = [r for r in faltan if r not in propias]
    if propias:
        inf.aviso(donde, "nombra %s que no estan en el mod, y el mod si trae "
                  "otros archivos de esa carpeta (¿nombre mal escrito?): %s"
                  % (que, _cortar(propias)))
    for r in ajenas:
        inf.ajenas.setdefault(r, donde)


def _avisar_ajenas(inf):
    """Un solo aviso para todo el mod: uno por malla tapa lo demas."""
    if not inf.ajenas:
        return
    todas = sorted(inf.ajenas)
    inf.aviso("el paquete", "usa %d archivo(s) que el mod no trae. Si son del "
              "juego o de un requisito, esta bien: %s"
              % (len(todas), _cortar(todas)))
    for r in todas:
        inf.detalle.append((inf.ajenas[r], "usa %s, que el mod no trae" % r))


# --------------------------------------------------------------------------
def modelos_del_plugin(d):
    """Las rutas .nif que nombran los records, como estan escritas."""
    out = []
    for tag, off, _g in esl.recorrer_con_grupos(d)[0]:
        if tag == b"TES4":
            continue
        for tipo, b in verificar_plugin.subrecords(d, off):
            # El MODL de un ARMA puede ser una raza: 4 bytes, no una ruta
            if tipo in MODELOS and b.lower().endswith(b".nif\x00"):
                out.append(b[:-1].decode("cp1252", "replace"))
    return out


def _meshes_de(pkg, rel):
    """La carpeta meshes/ que le toca al plugin: la de al lado o, si no hay,
    la unica del paquete (un FOMOD con el plugin en otra carpeta)."""
    todas = set()
    for a in pkg.con(".nif"):
        partes = a.split("/")
        bajas = [p.lower() for p in partes[:-1]]
        if "meshes" in bajas:
            i = len(bajas) - 1 - bajas[::-1].index("meshes")
            todas.add("/".join(partes[:i + 1]))
    base = rel.rsplit("/", 1)[0].lower() + "/" if "/" in rel else ""
    for m in sorted(todas):
        if m.lower() == base + "meshes":
            return pkg.abs(m)
    return pkg.abs(todas.pop()) if len(todas) == 1 else None


def revisar_plugin(pkg, rel, inf):
    inf.sumar("plugin")
    ruta = pkg.abs(rel)
    info = verificar_plugin.leer(ruta, meshes=_meshes_de(pkg, rel))
    fallas, notas = verificar_plugin.juzgar(info)
    for x in fallas:
        inf.falla(rel, x)
    for x in notas:
        inf.nota(rel, x)
    if info["error"]:
        return
    with open(ruta, "rb") as fh:
        d = fh.read()
    if (rel.lower().endswith(".esl")
            or struct.unpack_from("<I", d, 8)[0] & esl.BANDERA_ESL):
        nuevos, _over = esl.clasificar(esl.recorrer_formids(d)[0],
                                       len(esl.masters(d)))
        piso = esl.piso_para(esl.version_hedr(d))
        altos = [f for f in nuevos if f & 0xFFFFFF > esl.TECHO_ESL]
        bajos = [f for f in nuevos if f & 0xFFFFFF < piso]
        if altos:
            inf.falla(rel, "es un ESL y tiene %d FormID por encima de 0xFFF "
                      "(el primero, %08X): el objeto sale corrupto. Compacta "
                      "los FormID en xEdit (trampa 20)."
                      % (len(altos), altos[0]))
        if bajos:
            inf.aviso(rel, "es un ESL y tiene %d FormID por debajo de 0x%03X, "
                      "el piso de su cabecera (el primero, %08X)."
                      % (len(bajos), piso, bajos[0]))
    try:
        modelos = modelos_del_plugin(d)
    except (ValueError, struct.error, zlib.error) as e:
        inf.falla(rel, "tiene un record que no se puede leer: %s" % e)
        return
    con = sorted(set(m for m in modelos if _norm(m).startswith("meshes/")))
    if con:
        inf.aviso(rel, "nombra mallas con meshes\\ adelante; en el plugin la "
                  "ruta va sin eso (12.618 de 12.618 vanilla): %s"
                  % _cortar(con))
    _faltantes(inf, rel, ["meshes/" + _norm(m) for m in modelos
                          if m not in con], "mallas", pkg)


def texturas_del_nif(nif):
    """Las rutas de cada BSShaderTextureSet: u32 cantidad y, por ranura, una
    cadena con largo u32."""
    out = []
    for tipo, off, tam in nif["bloques"]:
        if tipo != "BSShaderTextureSet":
            continue
        b = nif["datos"][off:off + tam]
        n, = struct.unpack_from("<I", b, 0)
        p = 4
        for _ in range(n):
            largo, = struct.unpack_from("<I", b, p)
            if p + 4 + largo > len(b):
                raise ValueError("un BSShaderTextureSet no cierra")
            out.append(b[p + 4:p + 4 + largo].decode("cp1252", "replace")
                       .rstrip("\x00"))
            p += 4 + largo
    return [t for t in out if t]


def revisar_nif(pkg, rel, inf):
    inf.sumar("malla")
    try:
        nif = nif_nodos.leer(pkg.abs(rel))
        texturas = texturas_del_nif(nif)
        cajas = colision_caja.cajas(nif)
    except Exception as e:       # un binario roto falla de cualquier manera
        inf.falla(rel, "no se pudo leer: %s: %s" % (type(e).__name__, e))
        return
    if nif["bs"] != BS_SE:
        inf.falla(rel, "no es un NIF de Skyrim SE: su version BS es %d y va "
                  "100 (83 es Skyrim LE). Exportalo de nuevo para SE "
                  "(trampa 13)." % nif["bs"])
    for c in cajas:
        fallas, notas = colision_caja.juzgar(c)
        for x in fallas:
            inf.falla(rel, x)
        for x in notas:
            inf.detalle.append((rel, re.sub(r"^OBS ", "", x)))
    absolutas = sorted(set(t for t in texturas
                           if re.match(r"[A-Za-z]:|[\\/]{2}", t)))
    if absolutas:
        inf.falla(rel, "nombra texturas de TU disco, que nadie mas tiene: %s. "
                  "La ruta va desde textures\\" % ", ".join(absolutas))
    resto = [_norm(t) for t in texturas if t not in absolutas]
    # Con el prefijo o sin el, la textura es la misma: lo que se busca es
    # desde textures/
    _faltantes(inf, rel, [t if t.startswith("textures/") else "textures/" + t
                          for t in resto], "texturas", pkg)


def revisar_dds(pkg, rel, inf):
    inf.sumar("textura")
    with open(pkg.abs(rel), "rb") as fh:
        cab = fh.read(128)
    if len(cab) < 128 or cab[:4] != b"DDS ":
        que = " Es un PNG con otro nombre." if cab[:4] == b"\x89PNG" else ""
        inf.falla(rel, "no es un DDS.%s Convertilo con texconv; renombrarlo "
                  "no alcanza." % que)
        return
    alto, ancho = struct.unpack_from("<2I", cab, 12)
    if any(x < 1 or x & (x - 1) for x in (alto, ancho)):
        inf.falla(rel, "mide %dx%d y cada lado tiene que ser potencia de dos "
                  "(512, 1024, 2048...)." % (ancho, alto))
    if struct.unpack_from("<I", cab, 28)[0] <= 1 and max(alto, ancho) > 4:
        inf.aviso(rel, "no tiene mipmaps: de lejos va a titilar. Es normal "
                  "solo en texturas de interfaz.")


def cadenas_del_pex(d):
    """Las cadenas de un .pex, en bytes: las tres de la cabecera (fuente,
    usuario, equipo) y la tabla. Big-endian, cada una con su largo u16."""
    if d[:4] != MAGIA_PEX:
        raise ValueError("no es un .pex de Skyrim")
    p, out = 16, []              # magia, version, juego y fecha

    def cadena():
        largo, = struct.unpack_from(">H", d, p)
        if p + 2 + largo > len(d):
            raise ValueError("la tabla de cadenas no cierra")
        out.append(d[p + 2:p + 2 + largo])
        return p + 2 + largo

    for _ in range(3):
        p = cadena()
    n, = struct.unpack_from(">H", d, p)
    p += 2
    for _ in range(n):
        p = cadena()
    return out


def revisar_pex(pkg, rel, inf):
    inf.sumar("script")
    with open(pkg.abs(rel), "rb") as fh:
        d = fh.read()
    try:
        cadenas = cadenas_del_pex(d)
    except (ValueError, struct.error) as e:
        inf.falla(rel, "no se pudo leer: %s" % e)
        return
    for c in cadenas:
        if len(c) > TOPE_CADENA:
            inf.falla(rel, "tiene una cadena de %d bytes y el juego copia cada "
                      "una en 4096 sin mirar si entra: se cierra al cargar el "
                      "script. Suele ser la documentacion entre llaves "
                      "(trampa 30). Empieza con: %s"
                      % (len(c), " ".join(c[:50].decode("utf-8", "replace")
                                          .split())))


def revisar_paquete(pkg, inf, con_fomod):
    if con_fomod:
        try:
            fallas, notas = verificar_fomod.juzgar(
                *verificar_fomod.abrir(pkg.raiz))
        except (OSError, ValueError) as e:
            fallas, notas = ["no se pudo leer: %s" % e], []
        inf.sumar("FOMOD")
        for x in fallas:
            inf.falla("fomod/ModuleConfig.xml", x)
        for x in notas:
            inf.nota("fomod/ModuleConfig.xml", x)
    for ext, carpeta in ((".nif", "meshes"), (".dds", "textures")):
        afuera = [a for a in pkg.con(ext) if not _desde(a, carpeta)
                  and "fomod" not in _norm(a).split("/")]
        if afuera:
            inf.aviso("el paquete", "hay %s fuera de %s/, donde el juego no "
                      "los busca: %s" % (ext, carpeta, _cortar(afuera)))
    if not con_fomod:
        hondos = [a for a in pkg.con(*PLUGINS) if "/" in a]
        if hondos:
            inf.aviso("el paquete", "el plugin no esta en la raiz: %s. El "
                      "juego lo busca directamente en Data."
                      % ", ".join(hondos))
    sobra = [a for a in pkg.archivos if a.lower().endswith(DE_TRABAJO)
             or (a.lower().endswith(IMAGENES) and _desde(a, "textures"))]
    if sobra:
        inf.aviso("el paquete", "trae archivos de trabajo que el juego no usa: "
                  "%s" % _cortar(sobra))
    bsa = pkg.con(".bsa")
    if bsa:
        inf.aviso("el paquete", "NO se miro adentro de %s: para revisarlo, "
                  "extraelo." % ", ".join(bsa))


def revisar(raiz):
    """Informe de la carpeta `raiz`."""
    pkg, inf = Paquete(raiz), Informe()
    con_fomod = any(("/" + a.lower()).endswith("/fomod/moduleconfig.xml")
                    for a in pkg.archivos)
    revisar_paquete(pkg, inf, con_fomod)
    for a in pkg.con(*PLUGINS):
        revisar_plugin(pkg, a, inf)
    for a in pkg.con(".nif"):
        revisar_nif(pkg, a, inf)
    for a in pkg.con(".dds"):
        revisar_dds(pkg, a, inf)
    for a in pkg.con(".pex"):
        revisar_pex(pkg, a, inf)
    _avisar_ajenas(inf)
    if not any(inf.cuenta.get(k) for k in ("plugin", "malla", "textura",
                                           "script")):
        inf.falla("el paquete", "no hay ningun plugin, malla, textura ni "
                  "script suelto: no se reviso nada. ¿Es la carpeta correcta?")
    return inf


# --------------------------------------------------------------------------
def agrupar(cosas):
    """[(problema, arreglo, [lugares])]: el mismo problema en veinte archivos
    se dice una vez."""
    grupos, orden = {}, []
    for donde, texto in cosas:
        clave = mensajes_usuario.traducir(texto)
        if clave not in grupos:
            grupos[clave] = []
            orden.append(clave)
        n = mensajes_usuario.registro(texto)
        lugar = "%s (objeto %s en xEdit)" % (donde, n) if n else donde
        if lugar not in grupos[clave]:
            grupos[clave].append(lugar)
    return [(p, a, grupos[(p, a)]) for p, a in orden]


def _imprimir_grupos(titulo, cosas):
    grupos = agrupar(cosas)
    if not grupos:
        return
    print("\n%s (%d)" % (titulo, len(grupos)))
    for k, (problema, arreglo, lugares) in enumerate(grupos, 1):
        print("\n %2d. %s" % (k, problema))
        if arreglo:
            print("     Qué hacer: %s" % arreglo)
        if lugares != ["el paquete"]:
            print("     Dónde: %s" % _cortar(lugares))


def imprimir(nombre, inf, detalle):
    plural = {"plugin": "plugins", "malla": "mallas", "textura": "texturas",
              "script": "scripts", "FOMOD": "instalador FOMOD"}
    print("== %s: %s" % (nombre, ", ".join(
        "%d %s" % (n, k if n == 1 and k != "FOMOD" else plural[k])
        for k, n in inf.cuenta.items()) or "nada para revisar"))
    _imprimir_grupos("ARREGLÁ ESTO", inf.arregla)
    _imprimir_grupos("REVISÁ ESTO (puede estar bien)", inf.revisa)
    if detalle:
        print("\nDETALLE TÉCNICO")
        for que, cosas in (("FALLA", inf.arregla), ("AVISO", inf.revisa),
                           ("ok", inf.detalle)):
            for donde, texto in cosas:
                print("  [%s] %s: %s" % (que, donde, texto))
    if inf.arregla:
        print("\nRESULTADO: el mod todavía NO está listo. Arreglá lo de arriba "
              "y volvé a correr esto.")
    else:
        print("\nRESULTADO: los archivos están bien. Ahora probalo en el "
              "juego: cómo se ve no lo puede revisar ningún programa.")


def correr(ruta, detalle=False):
    if os.path.isdir(ruta):
        inf = revisar(ruta)
    elif os.path.isfile(ruta) and zipfile.is_zipfile(ruta):
        with tempfile.TemporaryDirectory() as tmp:
            try:
                with zipfile.ZipFile(ruta) as z:
                    z.extractall(tmp)
            except (OSError, RuntimeError, NotImplementedError,
                    zipfile.BadZipFile) as e:
                print("== %s\nNo se pudo abrir el .zip: puede estar dañado o "
                      "tener contraseña. (%s)" % (ruta, e))
                return 1
            inf = revisar(tmp)
    else:
        print("== %s\nNo existe, o no es una carpeta ni un .zip. Si es un "
              ".7z o un .rar, extraelo y pasale la carpeta." % ruta)
        return 1
    imprimir(os.path.basename(os.path.normpath(ruta)), inf, detalle)
    return 1 if inf.arregla else 0


# --------------------------------------------------------------------------
def _dds(ancho=1024, alto=1024, mips=11):
    return (b"DDS " + struct.pack("<7I", 124, 0, alto, ancho, 0, 0, mips)
            ).ljust(128, b"\x00")


def _pex(*cadenas):
    """La cabecera y la tabla de cadenas de un .pex; el resto no se lee."""
    def c(b):
        return struct.pack(">H", len(b)) + b
    return (MAGIA_PEX + struct.pack(">BBHQ", 3, 2, 1, 0) + c(b"a.psc") + c(b"")
            + c(b"") + struct.pack(">H", len(cadenas))
            + b"".join(c(x) for x in cadenas))


def autotest():
    """Lo que no necesita un NIF ni un plugin; eso esta en los tests del
    repo, con archivos construidos byte a byte."""
    malos, corridos = [], [0]

    def caso(nombre, archivos, arregla, revisa):
        """Fragmentos que tienen que aparecer; None = la lista va vacia."""
        corridos[0] += 1
        with tempfile.TemporaryDirectory() as tmp:
            for r, b in archivos.items():
                p = os.path.join(tmp, *r.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as fh:
                    fh.write(b)
            inf = revisar(tmp)
        for marca, lista in ((arregla, inf.arregla), (revisa, inf.revisa)):
            if (lista != []) if marca is None else not any(
                    marca in t for _d, t in lista):
                malos.append("%s: %r" % (nombre, lista))

    t = "textures/a/x.dds"
    caso("textura sana", {t: _dds()}, None, None)
    caso("vacio", {"leeme.txt": b""}, "no se reviso nada", None)
    caso("PNG renombrado", {t: b"\x89PNG".ljust(200)}, "Es un PNG", None)
    caso("DDS cortado", {t: _dds()[:60]}, "no es un DDS", None)
    caso("no potencia de dos", {t: _dds(1000)}, "potencia de dos", None)
    caso("lado cero", {t: _dds(0)}, "potencia de dos", None)
    caso("sin mipmaps", {t: _dds(mips=1)}, None, "mipmaps")
    caso("fuera de textures", {"x.dds": _dds()}, None, "fuera de textures/")
    caso("archivo de trabajo", {t: _dds(), "a.blend": b""}, None, "trabajo")
    caso("PNG en textures", {t: _dds(), "textures/a/x.png": b""}, None,
         "trabajo")
    caso("bsa", {t: _dds(), "a.bsa": b""}, None, "NO se miro")
    s = "scripts/a.pex"
    caso("script sano, justo en el tope", {s: _pex(b"a", b"x" * 4095)}, None,
         None)
    caso("cadena un byte mas larga", {s: _pex(b"a", b"x" * 4096)},
         "cadena de 4096 bytes", None)
    # 2.100 letras con tilde son 4.200 bytes: se cuentan bytes
    caso("cadena con tildes", {s: _pex(("á" * 2100).encode("utf-8"))},
         "cadena de 4200 bytes", None)
    caso("script cortado", {s: _pex(b"abcdef")[:-3]}, "no se pudo leer", None)
    caso("script de otro juego", {s: _pex()[3::-1] + _pex()[4:]},
         "no es un .pex de Skyrim", None)
    caso("NIF roto", {"meshes/a.nif": b"nada"}, "no se pudo leer", None)
    caso("plugin roto", {"a.esp": b"nada"}, "no se pudo leer", None)
    caso("fomod sano", {"fomod/ModuleConfig.xml":
                        verificar_fomod.SANO.encode("utf-8"),
                        "00 Base/" + t: _dds()}, None, None)
    caso("fomod de ElementTree",
         {"fomod/ModuleConfig.xml": verificar_fomod.SANO.replace(
             verificar_fomod.CABECERA,
             "<?xml version='1.0' encoding='utf-8'?>").encode("utf-8"),
          "00 Base/" + t: _dds()}, "REGLA cabecera", None)
    print("autotest: %d casos, %d fallas" % (corridos[0], len(malos)))
    for x in malos:
        print("  FALLA %s" % x)
    return 1 if malos else 0


def main(argv):
    # Una consola de Windows que no tiene un caracter (el nombre de un archivo
    # en japones) no puede cortar la revision a la mitad.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if argv == ["--autotest"]:
        return autotest()
    detalle = "--detalle" in argv
    rutas = [a for a in argv if a != "--detalle"]
    if len(rutas) == 1 and not rutas[0].startswith("--"):
        return correr(rutas[0], detalle)
    print("uso: revisar_mod.py <carpeta del mod | mod.zip> [--detalle] | "
          "--autotest")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
