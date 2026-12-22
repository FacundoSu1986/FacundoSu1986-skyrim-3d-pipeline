# -*- coding: utf-8 -*-
"""Lee un instalador FOMOD y reprueba lo que Vortex rechaza y otros no.

    python verificar_fomod.py <carpeta del mod | mod.zip | ModuleConfig.xml>
    python verificar_fomod.py --autotest

Exit: 0 pasa, 1 falla (o no se pudo leer), 2 argumentos que no sirven.

POR QUE EXISTE. Vortex valida el ModuleConfig.xml contra un esquema antes de
instalar; un XML que cualquier editor abre bien puede salir "Invalid fomod".
El caso que engana: `ElementTree.write(..., xml_declaration=True)` de Python
escribe <?xml version='1.0' encoding='utf-8'?> con comillas SIMPLES. Vortex
pasa el texto a UTF-16 y borra el `encoding` de la cabecera antes de validar,
pero solo si va con comillas DOBLES. Con simples queda "soy utf-8" sobre bytes
UTF-16 y el XML entero es ilegible.

DE DONDE SALEN LAS REGLAS. Del codigo de Nexus-Mods/fomod-installer (commit
af3c835): `XmlScriptType.cs` (texto, version, validacion), `Parser.cs`,
`XmlScriptInstaller.cs` (archivos) y `Schemas/XmlScript5.0.xsd`, que es lo que
transcribe TIPOS. No se probo en la aplicacion Vortex, ni se midio que hace
Mod Organizer 2.
"""
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

XSI = "{http://www.w3.org/2001/XMLSchema-instance}"
CABECERA = '<?xml version="1.0" encoding="UTF-8"?>'
ESQUEMA = ('xsi:noNamespaceSchemaLocation='
           '"http://qconsulting.ca/fo3/ModConfig5.0.xsd"')

# Las dos expresiones de XmlScriptType.cs, tal cual
QUITA_ENCODING = re.compile(r'^([^>]*)encoding="[^"]+"')
VERSION = re.compile(r'xsi:noNamespaceSchemaLocation="[^"]*'
                     r'((XmlScript)|(ModConfig))(.*?).xsd', re.S)
DECLARACION = re.compile(r"^<\?xml[^>]*?encoding\s*=\s*[\"']([^\"']+)[\"']")

_BOOL = ("true", "false")
_ORDEN = ("Ascending", "Descending", "Explicit")
_ENTERO = re.compile(r"[+-]?\d+$")
_HEX = re.compile(r"([0-9a-fA-F]{2})*$")
_VERSIONES = "gameDependency fommDependency foseDependency skseDependency " \
             "nvseDependency f4seDependency".split()

# tipo -> (orden de los hijos, {hijo: tipo}, {atributo: (obligatorio, valor)})
# El orden es una expresion regular sobre "hijo hijo hijo ". None = solo texto;
# "" = vacio, y ahi el esquema no acepta ni un espacio.
TIPOS = {
    "config": (
        "moduleName (moduleImage )?(moduleDependencies )?"
        "(requiredInstallFiles )?(installSteps )?(conditionalFileInstalls )?",
        {"moduleName": "titulo", "moduleImage": "cabecera",
         "moduleDependencies": "dependencias",
         "requiredInstallFiles": "archivos", "installSteps": "pasos",
         "conditionalFileInstalls": "condicionales"}, {}),
    "titulo": (None, {}, {
        "position": (False, ("Left", "Right", "RightOfImage")),
        "colour": (False, _HEX)}),
    "cabecera": ("", {}, {
        "path": (False, None), "showImage": (False, _BOOL),
        "showFade": (False, _BOOL), "height": (False, _ENTERO)}),
    "dependencias": (
        "((fileDependency|flagDependency|dependencies|%s) )*"
        % "|".join(_VERSIONES),
        dict([("fileDependency", "dep_archivo"), ("flagDependency", "dep_flag"),
              ("dependencies", "dependencias")]
             + [(v, "dep_version") for v in _VERSIONES]),
        {"operator": (False, ("And", "Or"))}),
    "dep_archivo": ("", {}, {
        "file": (True, None),
        "state": (True, ("Missing", "Inactive", "Active"))}),
    "dep_flag": ("", {}, {"flag": (True, None), "value": (True, None)}),
    "dep_version": ("", {}, {"version": (True, None)}),
    "archivos": ("((file|folder) )*", {"file": "archivo", "folder": "archivo"},
                 {}),
    "archivo": ("", {}, {
        "source": (True, None), "destination": (False, None),
        "alwaysInstall": (False, _BOOL), "installIfUsable": (False, _BOOL),
        "priority": (False, _ENTERO)}),
    "pasos": ("(installStep )+", {"installStep": "paso"},
              {"order": (False, _ORDEN)}),
    "paso": ("(visible )?optionalFileGroups ",
             {"visible": "dependencias", "optionalFileGroups": "grupos"},
             {"name": (True, None)}),
    "grupos": ("(group )+", {"group": "grupo"}, {"order": (False, _ORDEN)}),
    "grupo": ("plugins ", {"plugins": "opciones"}, {
        "name": (True, None),
        "type": (True, ("SelectAtLeastOne", "SelectAtMostOne",
                        "SelectExactlyOne", "SelectAll", "SelectAny"))}),
    "opciones": ("(plugin )+", {"plugin": "opcion"},
                 {"order": (False, _ORDEN)}),
    "opcion": (
        "description (image )?"
        "(files (conditionFlags )?|conditionFlags (files )?)?typeDescriptor ",
        {"description": "texto", "image": "imagen", "files": "archivos",
         "conditionFlags": "flags", "typeDescriptor": "descriptor"},
        {"name": (True, None)}),
    "texto": (None, {}, {}),
    "imagen": ("", {}, {"path": (True, None)}),
    "flags": ("(flag )+", {"flag": "flag"}, {}),
    "flag": (None, {}, {"name": (True, None)}),
    "descriptor": ("(dependencyType|type) ",
                   {"dependencyType": "tipo_dep", "type": "tipo"}, {}),
    "tipo": ("", {}, {"name": (True, (
        "Required", "Optional", "Recommended", "NotUsable",
        "CouldBeUsable"))}),
    "tipo_dep": ("defaultType patterns ",
                 {"defaultType": "tipo", "patterns": "patrones_tipo"}, {}),
    "patrones_tipo": ("(pattern )+", {"pattern": "patron_tipo"}, {}),
    "patron_tipo": ("dependencies type ",
                    {"dependencies": "dependencias", "type": "tipo"}, {}),
    "condicionales": ("patterns ", {"patterns": "patrones_arch"}, {}),
    "patrones_arch": ("(pattern )+", {"pattern": "patron_arch"}, {}),
    "patron_arch": ("dependencies files ",
                    {"dependencies": "dependencias", "files": "archivos"}, {}),
}


# --------------------------------------------------------------------------
# El texto, como lo lee Vortex
def _decodificar(crudo):
    """(texto, codificacion real). Como StreamReader de .NET: manda el BOM y,
    sin BOM, UTF-8. La cabecera del XML no se mira."""
    for bom, cod in ((b"\xef\xbb\xbf", "utf-8"), (b"\xff\xfe", "utf-16-le"),
                     (b"\xfe\xff", "utf-16-be")):
        if crudo.startswith(bom):
            return crudo[len(bom):].decode(cod, "replace"), cod
    return crudo.decode("utf-8", "replace"), "utf-8"


def leer_xml(crudo, notas):
    """(raiz o None, fallas) del texto, antes de mirar la estructura."""
    texto, real = _decodificar(crudo)
    if "\x00" in texto:
        return None, ["REGLA codificacion: el archivo es UTF-16 sin BOM (o "
                      "tiene bytes nulos) y Vortex lo lee como UTF-8. Guardalo "
                      "como UTF-8."]
    fallas = []
    if "\ufffd" in texto:
        fallas.append("REGLA codificacion: hay bytes que no son %s (¿guardado "
                      "como ANSI / windows-1252?). Las tildes y las eñes salen "
                      "rotas. Guardalo como UTF-8." % real.upper())
    queda = DECLARACION.match(QUITA_ENCODING.sub(r"\1", texto, count=1))
    if queda and queda.group(1).lower() != "utf-16":
        fallas.append(
            "REGLA cabecera: la primera linea declara el encoding %r con "
            "comillas simples o con espacios alrededor del =. Vortex solo lo "
            "saca si es encoding=\"...\" pegado y con comillas dobles, y si "
            "no, el XML entero le queda ilegible. Pone, tal cual: %s"
            % (queda.group(1), CABECERA))
    dice = DECLARACION.match(texto)
    if dice and dice.group(1).lower()[:6] != real[:6]:
        notas.append("OBS la cabecera dice %s y el archivo es %s. Vortex lo "
                     "tolera; otros lectores no tienen por que."
                     % (dice.group(1), real))
    v = VERSION.search(texto)
    if not v or v.group(4) != "5.0":
        fallas.append(
            "REGLA esquema: %s. El <config> lleva xmlns:xsi="
            "\"http://www.w3.org/2001/XMLSchema-instance\" y %s"
            % ("declara la version %r y este control solo sabe juzgar la 5.0"
               % v.group(4) if v else "no se encontro "
               "xsi:noNamespaceSchemaLocation=\"...\" con comillas dobles, y "
               "sin eso Vortex valida contra el esquema 1.0, que no conoce "
               "installSteps", ESQUEMA))
    try:
        # Como texto: la cabecera ya se juzgo, y expat ignora su encoding.
        return ET.fromstring(texto), fallas
    except ET.ParseError as e:
        pista = ""
        if re.match(r"\s*(<!--.*?-->\s*)*<\?xml", texto, re.S) \
                and not texto.startswith("<?xml"):
            pista = (" Hay algo antes de <?xml: tiene que ser lo primero del "
                     "archivo, sin lineas en blanco ni comentarios.")
        elif re.search(r"&(?!#?\w+;)", texto):
            pista = " Hay un & suelto: se escribe &amp;"
        return None, fallas + ["REGLA XML: mal formado: %s.%s" % (e, pista)]


# --------------------------------------------------------------------------
# La estructura, contra el esquema 5.0
def _estructura(el, tipo, donde, fallas):
    modelo, hijos, atributos = TIPOS[tipo]
    aca = donde + "/" + el.tag
    if el.get("name"):
        aca += "[%s]" % el.get("name")
    for a, valor in el.attrib.items():
        if a.startswith(XSI):
            continue
        if a not in atributos:
            fallas.append("REGLA esquema: %s tiene el atributo %r, que no "
                          "existe." % (aca, a))
            continue
        ok = atributos[a][1]
        if isinstance(ok, tuple):
            if valor not in ok:
                fallas.append("REGLA esquema: %s tiene %s=%r y tiene que ser "
                              "uno de: %s (importan las mayusculas)."
                              % (aca, a, valor, ", ".join(ok)))
        elif ok is not None and not ok.match(valor.strip()):
            fallas.append("REGLA esquema: %s tiene %s=%r, que no es un valor "
                          "valido." % (aca, a, valor))
    for a, (obligatorio, _ok) in atributos.items():
        if obligatorio and a not in el.attrib:
            fallas.append("REGLA esquema: a %s le falta el atributo %r."
                          % (aca, a))
    tags = [h.tag for h in el]
    if modelo is None:
        if tags:
            fallas.append("REGLA esquema: %s lleva solo texto y tiene adentro "
                          "<%s>." % (aca, tags[0]))
        return
    suelto = (el.text or "") + "".join(h.tail or "" for h in el)
    if suelto.strip() or (modelo == "" and suelto and not tags):
        fallas.append("REGLA esquema: %s tiene texto suelto (%r) y no lo "
                      "admite." % (aca, suelto.strip()[:40]))
    if not re.match("(?:%s)$" % modelo, "".join(t + " " for t in tags)):
        orden = re.sub(r"\s+", " ", modelo.replace(" )", ") ")).strip()
        fallas.append("REGLA esquema: en %s hay <%s>, y el contenido, en ORDEN, "
                      "tiene que ser: %s"
                      % (aca, "> <".join(tags) or "nada", orden or "vacio"))
    for h in el:
        if h.tag in hijos:
            _estructura(h, hijos[h.tag], aca, fallas)


def _notas_orden(raiz, notas):
    sin = [e.tag for e in raiz.iter()
           if e.tag in ("installSteps", "optionalFileGroups", "plugins")
           and "order" not in e.attrib and len(e) > 1]
    if sin:
        notas.append("OBS %d lista(s) sin order=\"Explicit\" (%s): el esquema "
                     "las ordena ALFABETICAMENTE, no como las escribiste."
                     % (len(sin), ", ".join(sorted(set(sin)))))


# --------------------------------------------------------------------------
# Los archivos que el instalador promete
def _norm(ruta):
    return "/".join(p for p in ruta.replace("\\", "/").split("/")
                    if p not in ("", ".")).lower()


def _archivos(raiz, contenido, fallas, notas):
    """`contenido`: rutas del paquete relativas a la carpeta que tiene fomod/."""
    hay = set(_norm(c) for c in contenido)
    vistos = 0
    for el in raiz.iter():
        if el.tag in ("file", "folder") and el.get("source") is not None:
            vistos += 1
            crudo = el.get("source")
            src = _norm(crudo)
            es_archivo = src in hay
            es_carpeta = any(c.startswith(src + "/") for c in hay)
            if not src:
                notas.append("OBS <%s source=\"\"> apunta a la raiz del "
                             "paquete, con fomod/ incluida: mejor una "
                             "subcarpeta." % el.tag)
            elif el.tag == "folder" and not es_carpeta:
                fallas.append(
                    "REGLA archivos: <folder source=%r> %s. Vortex no copia "
                    "nada de ahi y no avisa."
                    % (crudo, "es un archivo: va <file>" if es_archivo else
                       "no existe en el paquete, o esta vacia"))
            elif el.tag == "file" and not es_archivo:
                fallas.append(
                    "REGLA archivos: <file source=%r> %s."
                    % (crudo, "es una carpeta: va <folder>" if es_carpeta
                       else "no existe en el paquete"))
            dst = el.get("destination")
            if el.tag == "file" and dst == "":
                notas.append("OBS <file source=%r destination=\"\">: escribi "
                             "la ruta completa con el nombre del archivo."
                             % crudo)
            if _norm(dst if dst is not None else crudo).split("/")[0] \
                    == "data":
                notas.append("OBS <%s source=%r> va a parar a Data\\: el "
                             "destino ya es relativo a Data, asi que "
                             "terminaria en Data\\Data." % (el.tag, crudo))
        elif el.tag in ("image", "moduleImage") and el.get("path"):
            if _norm(el.get("path")) not in hay:
                notas.append("OBS la imagen %r no existe en el paquete."
                             % el.get("path"))
    notas.append("OBS %d <file>/<folder> buscados en el paquete" % vistos)


def juzgar(crudo, contenido=None):
    """(fallas, notas). Sin `contenido` no se buscan los archivos."""
    notas = []
    raiz, fallas = leer_xml(crudo, notas)
    if raiz is None:
        return fallas, notas
    if raiz.tag != "config":
        extra = (" Un xmlns=\"...\" le cambia el nombre a todos los elementos: "
                 "sacalo." if raiz.tag.startswith("{") else "")
        return fallas + ["REGLA esquema: la raiz es <%s> y tiene que ser "
                         "<config>.%s" % (raiz.tag, extra)], notas
    _estructura(raiz, "config", "", fallas)
    _notas_orden(raiz, notas)
    if contenido is None:
        notas.append("OBS se leyo el XML suelto: NO se comprobo que los "
                     "archivos existan. Pasale la carpeta del mod o el .zip.")
    else:
        _archivos(raiz, contenido, fallas, notas)
    return fallas, notas


# --------------------------------------------------------------------------
def abrir(ruta):
    """(bytes del ModuleConfig, contenido o None). ValueError si no se puede."""
    es_zip = os.path.isfile(ruta) and zipfile.is_zipfile(ruta)
    if os.path.isfile(ruta) and not es_zip:
        if not ruta.lower().endswith(".xml"):
            raise ValueError("no es una carpeta, un .zip ni un .xml (un .7z o "
                             ".rar hay que extraerlo antes)")
        with open(ruta, "rb") as fh:
            return fh.read(), None
    if es_zip:
        with zipfile.ZipFile(ruta) as z:
            todo = [n.replace("\\", "/") for n in z.namelist()
                    if not n.endswith("/")]
            cual, base = _config(todo)
            with z.open(cual) as fh:
                crudo = fh.read()
    elif os.path.isdir(ruta):
        todo = [os.path.relpath(os.path.join(b, f), ruta).replace(os.sep, "/")
                for b, _d, fs in os.walk(ruta) for f in fs]
        cual, base = _config(todo)
        with open(os.path.join(ruta, cual), "rb") as fh:
            crudo = fh.read()
    else:
        raise ValueError("no existe")
    return crudo, [t[len(base):] for t in todo
                   if t.startswith(base)]


def _config(todo):
    son = [t for t in todo
           if ("/" + t.lower()).endswith("/fomod/moduleconfig.xml")]
    if len(son) != 1:
        raise ValueError("se esperaba un fomod/ModuleConfig.xml y hay %d"
                         % len(son))
    return son[0], son[0][:-len("fomod/ModuleConfig.xml")]


def revisar(ruta):
    print("== %s" % ruta)
    try:
        fallas, notas = juzgar(*abrir(ruta))
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        fallas, notas = ["no se pudo leer: %s" % e], []
    for x in notas:
        print("   %s" % x)
    for x in fallas:
        print("   FALLA %s" % x)
    if not fallas:
        print("   ok")
    return 1 if fallas else 0


# --------------------------------------------------------------------------
SANO = CABECERA + """
<config xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" """ + ESQUEMA \
    + """>
<moduleName>Peñasco</moduleName>
<installSteps order="Explicit"><installStep name="Texturas">
<optionalFileGroups order="Explicit"><group name="g" type="SelectExactlyOne">
<plugins order="Explicit"><plugin name="2K"><description>d</description>
<files><folder source="00 Base" destination="" priority="0"/></files>
<typeDescriptor><type name="Optional"/></typeDescriptor></plugin></plugins>
</group></optionalFileGroups></installStep></installSteps></config>"""


def autotest():
    contenido = ["fomod/ModuleConfig.xml", "00 Base/meshes/a.nif"]
    malos = []
    corridos = [0]

    def caso(nombre, crudo, marca):
        """marca None = no tiene que reprobar."""
        corridos[0] += 1
        if isinstance(crudo, str):
            crudo = crudo.encode("utf-8")
        f = juzgar(crudo, contenido)[0]
        if (f != []) if marca is None else not any(marca in x for x in f):
            malos.append("%s: %r" % (nombre, f))

    def cambio(nombre, viejo, nuevo, marca):
        if viejo not in SANO:
            malos.append("%s: el caso no cambia nada" % nombre)
        caso(nombre, SANO.replace(viejo, nuevo), marca)

    caso("sano", SANO, None)
    caso("BOM UTF-8", SANO.encode("utf-8-sig"), None)
    caso("UTF-16 con BOM", SANO.encode("utf-16"), None)
    caso("UTF-16 sin BOM", SANO.encode("utf-16-le"), "codificacion")
    caso("windows-1252", SANO.encode("cp1252"), "codificacion")
    cambio("sin cabecera", CABECERA + "\n", "", None)
    cambio("comillas simples (ElementTree)", CABECERA,
           "<?xml version='1.0' encoding='utf-8'?>", "cabecera")
    cambio("encoding con espacios", 'encoding="', 'encoding = "', "cabecera")
    caso("linea antes", "\n" + SANO, "lo primero")
    caso("comentario antes", "<!-- x -->" + SANO, "lo primero")
    cambio("& suelto", ">d<", ">a & b<", "&amp;")
    cambio("sin esquema", ESQUEMA, "", "esquema 1.0")
    cambio("esquema con comillas simples", ESQUEMA, ESQUEMA.replace('"', "'"),
           "esquema 1.0")
    cambio("otra version", "ModConfig5.0", "ModConfig4.0", "solo sabe")
    cambio("xmlns", "<config ", '<config xmlns="x" ', "sacalo")
    cambio("raiz", "config", "Config", "la raiz es")
    cambio("enum en minuscula", 'type name="Optional"', 'type name="optional"',
           "mayusculas")
    cambio("grupo inventado", "SelectExactlyOne", "SelectOne", "mayusculas")
    cambio("True de Python", 'priority="0"', 'alwaysInstall="True"',
           "mayusculas")
    cambio("priority no entera", 'priority="0"', 'priority="alta"',
           "no es un valor")
    cambio("atributo inventado", 'priority="0"', 'prioridad="0"',
           "no existe")
    cambio("sin source", 'source="00 Base"', "", "falta el atributo")
    cambio("sin typeDescriptor",
           '<typeDescriptor><type name="Optional"/></typeDescriptor>', "",
           "en ORDEN")
    cambio("image antes de description", "<description>",
           '<image path="a"/><description>', "en ORDEN")
    cambio("texto suelto", "<files>", "<files>hola", "texto suelto")
    cambio("carpeta inexistente", "00 Base", "01 Base", "no avisa")
    cambio("otra mayuscula en la ruta", "00 Base", "00 BASE", None)
    cambio("barra de Windows", 'source="00 Base"', 'source="00 Base\\meshes"',
           None)
    cambio("file por folder", "<folder", "<file", "va <folder>")
    cambio("folder por file", 'source="00 Base"',
           'source="00 Base/meshes/a.nif"', "va <file>")
    print("autotest: %d casos, %d fallas" % (corridos[0], len(malos)))
    for x in malos:
        print("  FALLA %s" % x)
    return 1 if malos else 0


def main(argv):
    if argv == ["--autotest"]:
        return autotest()
    if argv and not any(a.startswith("--") for a in argv):
        return max(revisar(a) for a in argv)
    print("uso: verificar_fomod.py <carpeta del mod | mod.zip | "
          "ModuleConfig.xml> [...] | --autotest")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
