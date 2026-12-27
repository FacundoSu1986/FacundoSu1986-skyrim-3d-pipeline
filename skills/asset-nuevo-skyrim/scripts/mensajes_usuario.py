# -*- coding: utf-8 -*-
"""Los mensajes de los controles, dichos para quien hace el mod.

No es un comando: lo usa revisar_mod.py. Los controles (verificar_plugin.py,
verificar_fomod.py, colision_caja.py) hablan con quien los mantiene: dicen que
campo esta mal y cuantos archivos vanilla lo cumplen. El que hace un mod
necesita otra cosa: que va a ver en el juego y que hacer.

`traducir(texto)` da (problema, arreglo). Si no conoce el mensaje da
(texto, ""): uno sin traducir se muestra crudo, nunca se pierde. Que no falte
ninguno lo exige tests/test_mensajes_usuario.py.
"""
import re

PLANTILLA = "Compará con la plantilla de references/fomod.md."
REHACER_PLUGIN = ("Volvé a generar el plugin, o abrilo y guardalo de nuevo en "
                  "el Creation Kit de Skyrim SE.")
REEXPORTAR = "Volvé a exportar la malla."
CORRUPTO = ("El plugin está dañado o incompleto y no se puede leer entero. El "
            "juego puede cerrarse, y programas como Synthesis se cortan con "
            "un error.")


def _lugar(ruta):
    """/config/installSteps/installStep[Texturas]/...  ->  <plugin> (Texturas
    > 2K): la etiqueta y los nombres que la persona escribio."""
    tag = re.sub(r"\[.*", "", re.split(r"/(?=[^\]]*(?:\[|$))", ruta)[-1])
    nombres = re.findall(r"\[(.*?)\](?=/|$)", ruta)
    return "<%s>%s" % (tag, " (en %s)" % " > ".join(nombres)
                       if nombres else "")


def _orden(m):
    van = []
    for t in re.findall(r"[A-Za-z]+", m.group("modelo")):
        if t not in van:
            van.append(t)
    hay = re.findall(r"<([^>]+)>", m.group("hay"))
    return ("Dentro de %s las etiquetas están desordenadas, sobra alguna o "
            "falta una obligatoria. Vortex rechaza el instalador."
            % _lugar(m.group("aca")),
            "Este es el orden (no todas son obligatorias): %s. Ahora hay: %s. "
            "%s" % (", ".join(van), ", ".join(hay) or "nada", PLANTILLA))


def _en(problema, arreglo):
    """Lo mismo, con {donde} = el lugar del XML."""
    def f(m):
        d = dict(m.groupdict(), donde=_lugar(m.group("aca")))
        return problema.format(**d), arreglo.format(**d)
    return f


# (expresion, problema, arreglo) o (expresion, funcion). Gana la primera.
_TABLA = [
    # --- plugin -----------------------------------------------------------
    (r"^\.\.\. (?P<n>\d+) records en total con",
     "El problema de arriba se repite: son {n} objetos en total, y acá se "
     "nombran solo los primeros.", "El arreglo es el mismo para todos."),
    (r"^REGLA formVersion",
     "Este objeto está guardado con un formato que no es el de Skyrim SE. "
     "Puede aparecer con peso 0 y daño 0, o cerrar el juego al arrancar.",
     REHACER_PLUGIN + " Si lo copiaste de un objeto original del juego y ya lo "
     "viste andar bien, puede ser una falsa alarma."),
    (r"^REGLA layout",
     "Este objeto mezcla datos de dos versiones del juego: Skyrim puede "
     "cerrarse al arrancar, antes del menú.",
     "Si lo copiaste de un objeto original, copiá también el número de "
     "versión (\"Form Version\" en xEdit). O volvé a crearlo en el Creation Kit "
     "de Skyrim SE."),
    (r"^REGLA indice de mod",
     "Este objeto depende de otro mod que no figura en la lista de requisitos "
     "del plugin.",
     "Abrí el plugin en xEdit y agregá el archivo que falta con \"Add "
     "Masters\", o volvé a generar el plugin."),
    (r"^REGLA WEAP D(ATA|NAM)",
     "Los datos de esta arma están mal armados: el daño, el peso o la "
     "velocidad pueden salir mal en el juego.",
     "Volvé a crearla copiando un arma original del mismo tipo."),
    (r"^REGLA WEAP WNAM",
     "Esta arma no se va a ver en primera persona: el modelo que tiene "
     "asignado no existe o no es el que corresponde.",
     "En el Creation Kit, elegí un modelo en \"1st Person Model Object\"."),
    (r"sin WNAM",
     "Esta arma no tiene modelo para primera persona: en la mano no se va a "
     "ver.",
     "Si el jugador la va a usar, elegí uno en \"1st Person Model Object\" del "
     "Creation Kit."),
    (r"^REGLA WEAP Prn: .* no se pudo leer",
     "La malla de esta arma está dañada y no se puede leer.", REEXPORTAR),
    (r"^REGLA WEAP Prn: .*con Prn (?P<tiene>\S+); se esperaba (?P<va>\w+)",
     "El arma guardada va a colgar en el lugar equivocado del cuerpo: su malla "
     "dice \"{tiene}\" y para este tipo de arma va \"{va}\".",
     "En NifSkope, cambiá el texto \"Prn\" de la malla a \"{va}\", o volvé a "
     "exportarla usando como modelo un arma del mismo tipo."),
    (r"^REGLA WEAP Prn: .*sin Prn; se esperaba (?P<va>\w+)",
     "La malla no dice de qué parte del cuerpo cuelga el arma guardada.",
     "Volvé a exportarla usando como modelo un arma del mismo tipo: le falta "
     "el texto \"Prn\" con el valor \"{va}\"."),
    (r"Prn no verificado",
     "No se pudo comprobar dónde cuelga el arma guardada, porque su malla no "
     "está en el mod.",
     "Si la malla es del juego, está bien. Si es tuya, falta o la ruta está "
     "mal escrita."),
    (r"^REGLA referencia persistente",
     "Este objeto colocado en el mundo puede no aparecer: está guardado en el "
     "grupo equivocado.",
     "Volvé a colocarlo con el Creation Kit, o a generar el plugin."),
    (r"^REGLA WRLD OFST",
     "El plugin trae una tabla interna copiada de otro archivo, que en este no "
     "sirve.",
     "Abrilo en xEdit y borrá el campo \"OFST\" de ese mundo."),
    (r"es un override con \d+ RNAM",
     "Tu plugin cambia un mundo del juego y arrastra una lista copiada del "
     "original que puede tapar cambios de los DLC.",
     "Si no la necesitás, borrá los campos \"RNAM\" de ese mundo en xEdit."),
    (r"^REGLA nieve raiz: .* es un (?P<r>\w+), no un",
     "El juego se va a cerrar cuando aparezca este objeto: usa un material de "
     "nieve (o musgo, ceniza) y su malla no está armada para llevarlo.",
     "En NifSkope, convertí el primer nodo de la malla, que ahora es un {r}, "
     "a BSFadeNode (clic derecho, Block, Convert). O sacale el material al "
     "objeto en el Creation Kit."),
    (r"^REGLA FULL",
     "El nombre se va a ver mal en el juego, con símbolos raros: se copió un "
     "número interno en vez del texto.",
     "Escribí el nombre a mano en xEdit o en el Creation Kit."),
    (r"override con FULL de 4 bytes",
     "Este nombre tiene apenas tres letras y podría ser un número interno "
     "copiado por error.",
     "Mirá en xEdit que el nombre se lea bien."),
    (r"tiene Considered Snow y ningun material",
     "Está marcado como nieve pero no tiene un material de nieve asignado: no "
     "va a juntar nieve.",
     "Elegile un material en el Creation Kit, o sacale la marca \"Considered "
     "Snow\"."),
    (r"el angulo (?P<a>\S+) esta fuera del 30-120",
     "El ángulo de la nieve es {a} y lo normal es entre 30 y 120: puede "
     "cubrir de más o no verse.",
     "Probá con 90, que es el valor por defecto en xEdit."),
    (r"su material es de un master",
     "Usa un material que se deposita arriba (nieve, musgo, ceniza) y que "
     "viene de otro archivo, así que no se pudo comprobar.",
     "Si es nieve, mirá en xEdit que el material diga \"Is Snow\" y el objeto "
     "\"Considered Snow\"."),
    (r"su material no existe en este plugin",
     "El material de nieve, musgo o ceniza que usa no existe: no se va a ver.",
     "Elegile otro en el Creation Kit."),
    (r"su material es un \w+ y no un MATO",
     "Lo que tiene asignado como material de nieve, musgo o ceniza es otra "
     "cosa: no se va a ver.",
     "Elegile un \"Material Object\" en el Creation Kit."),
    (r"no coincide con el Is Snow",
     "El objeto y su material no se ponen de acuerdo en si es nieve: puede "
     "verse distinta de la nieve de al lado.",
     "Si es nieve, marcá \"Considered Snow\" en el objeto e \"Is Snow\" en el "
     "material. Si es musgo o ceniza, ninguno de los dos."),
    (r"no empieza con un TES4",
     "Este archivo no es un plugin de Skyrim, aunque tenga la extensión.",
     "Fijate si es el archivo correcto o si se descargó mal."),
    (r"no se pudo leer: no se pudo abrir",
     "No se pudo abrir el archivo.",
     "Cerrá el programa que lo esté usando y probá de nuevo."),
    (r"no se pudo leer: (el recorrido no embaldosa|\w{4} [0-9A-F]{8} ileg)"
     r"|tiene un record que no se puede leer",
     CORRUPTO, "Volvé a generarlo o a descargarlo."),
    (r"es un ESL y tiene (?P<n>\d+) FormID por encima",
     "El plugin es liviano (ESL) y {n} de sus objetos usan números que no "
     "entran en ese formato: van a salir rotos en el juego.",
     "En xEdit: clic derecho sobre el plugin, \"Compact FormIDs for ESL\". "
     "Hacelo antes de publicar: rompe las partidas que ya usan el mod."),
    (r"es un ESL y tiene (?P<n>\d+) FormID por debajo",
     "El plugin es liviano (ESL) y {n} de sus objetos usan números más bajos "
     "de lo normal para su versión.",
     "En xEdit: clic derecho sobre el plugin, \"Compact FormIDs for ESL\", "
     "antes de publicar."),
    (r"nombra mallas con meshes\\ adelante.*?: (?P<l>.*)",
     "El plugin nombra mallas con \"meshes\\\" adelante, y ahí no va: puede "
     "que el juego no las encuentre.",
     "Sacale \"meshes\\\" a estas rutas: {l}"),

    # --- mallas -----------------------------------------------------------
    (r"^REGLA radio",
     "La caja de choque tiene un valor que quedó de otra malla: el objeto "
     "puede apoyarse o chocar mal.",
     "Volvé a exportar con exportar_nif.py, que lo calcula solo."),
    (r"^REGLA inercia: masa \S+ > 0",
     "Al soltar este objeto puede salir volando, y al equiparlo puede ser "
     "invisible: a su física le falta un dato.",
     "Volvé a exportar con exportar_nif.py, que lo completa solo."),
    (r"^REGLA inercia: masa",
     "La física de este objeto se contradice: dice que no se mueve y a la vez "
     "trae datos de movimiento.",
     "Volvé a exportar con exportar_nif.py usando un modelo de la misma "
     "clase."),
    (r"la caja tiene un semieje",
     "La caja de choque es plana: el objeto puede atravesar el piso.",
     "Dale espesor a la caja de colisión y volvé a exportar."),
    (r"no se pudo leer: bhk",
     "La parte de la malla que maneja los choques está dañada.", REEXPORTAR),
    (r"no es un NIF de Skyrim SE",
     "Esta malla no es de Skyrim SE: puede verse mal o cerrar el juego.",
     "Volvé a exportarla eligiendo Skyrim SE. Si es de Skyrim LE, también "
     "podés convertirla con Cathedral Assets Optimizer."),
    (r"nombra texturas de TU disco.*?: (?P<l>.*)\. La ruta",
     "La malla busca texturas en una carpeta de tu computadora: a los demás "
     "les va a salir violeta o sin textura.",
     "Poné las texturas en la carpeta textures\\ del mod y cambiá estas "
     "rutas: {l}"),
    (r"nombra (?P<q>mallas|texturas) que no estan en el mod.*?\): (?P<l>.*)",
     "Faltan {q}: el mod trae otras de la misma carpeta, pero estas no. Puede "
     "ser un nombre mal escrito.",
     "Agregalas o corregí el nombre: {l}"),
    (r"usa \d+ archivo\(s\) que el mod no trae.*?: (?P<l>.*)",
     "El mod usa archivos que no trae.",
     "Si son del juego o de un requisito, está bien. Si son tuyos, faltan: "
     "{l}"),

    # --- texturas ---------------------------------------------------------
    (r"no es un DDS\. Es un PNG",
     "Es un PNG al que le cambiaron el nombre: el juego no lo puede leer.",
     "Convertilo a DDS de verdad (texconv, Paint.NET o GIMP). Cambiarle la "
     "extensión no alcanza."),
    (r"no es un DDS",
     "No es una textura DDS válida: el juego no la puede leer.",
     "Volvé a exportarla como DDS (texconv, Paint.NET o GIMP)."),
    (r"mide (?P<m>\d+x\d+) y cada lado",
     "La textura mide {m}, un tamaño que ninguna textura del juego usa: puede "
     "no verse.",
     "Cambiá cada lado a uno de estos: 256, 512, 1024, 2048 o 4096."),
    (r"no tiene mipmaps",
     "A esta textura le faltan las versiones chicas (mipmaps): de lejos va a "
     "titilar.",
     "Volvé a exportarla con \"generar mipmaps\" activado. Si es del menú o la "
     "interfaz, dejala así."),

    # --- instalador FOMOD -------------------------------------------------
    (r"^REGLA codificacion: el archivo es UTF-16",
     "El instalador está guardado con una codificación que Vortex no puede "
     "leer.",
     "Abrí fomod/ModuleConfig.xml en el Bloc de notas y guardalo con "
     "codificación UTF-8."),
    (r"^REGLA codificacion",
     "En el instalador, las tildes y las eñes van a salir con símbolos raros.",
     "Abrí fomod/ModuleConfig.xml en el Bloc de notas, corregí las letras "
     "rotas y guardalo con codificación UTF-8."),
    (r"^REGLA cabecera",
     "Vortex va a decir \"Invalid fomod\" por cómo está escrita la primera "
     "línea del instalador.",
     "Reemplazá la primera línea de fomod/ModuleConfig.xml por esta, con "
     "comillas dobles: <?xml version=\"1.0\" encoding=\"UTF-8\"?>"),
    (r"^REGLA esquema: declara la version '(?P<v>.*?)'",
     "El instalador usa la versión {v} del formato y este programa solo sabe "
     "revisar la 5.0.",
     "Pasalo a la 5.0. " + PLANTILLA),
    (r"^REGLA esquema: no se encontro",
     "Al instalador le falta decir qué versión del formato usa, y Vortex lo va "
     "a rechazar.",
     "Copiá la línea <config ...> completa de la plantilla de "
     "references/fomod.md."),
    (r"^REGLA esquema: la raiz",
     "El instalador no empieza con la etiqueta <config> como corresponde y "
     "Vortex no lo va a poder leer.",
     "Copiá la línea <config ...> completa de la plantilla de "
     "references/fomod.md."),
    (r"^REGLA esquema: (?P<aca>/.*) tiene el atributo '(?P<a>.*)', que no",
     _en("En {donde} hay un dato que no existe en este formato: \"{a}\". "
         "Vortex rechaza el instalador.",
         "Borralo o corregí el nombre. " + PLANTILLA)),
    (r"^REGLA esquema: (?P<aca>/.*) tiene (?P<a>\w+)=(?P<v>.*) y tiene que ser "
     r"uno de: (?P<l>.*) \(importan",
     _en("En {donde}, \"{a}\" dice {v} y ese valor no existe. Vortex rechaza "
         "el instalador.",
         "Poné uno de estos, respetando mayúsculas y minúsculas: {l}.")),
    (r"^REGLA esquema: (?P<aca>/.*) tiene (?P<a>\w+)=(?P<v>.*), que no es un",
     _en("En {donde}, \"{a}\" dice {v} y ahí va un número. Vortex rechaza el "
         "instalador.", "Corregí el valor. " + PLANTILLA)),
    (r"^REGLA esquema: a (?P<aca>/.*) le falta el atributo '(?P<a>.*)'",
     _en("En {donde} falta \"{a}\", que es obligatorio. Vortex rechaza el "
         "instalador.", "Agregalo. " + PLANTILLA)),
    (r"^REGLA esquema: (?P<aca>/.*) lleva solo texto y tiene adentro "
     r"<(?P<t>.*)>",
     _en("{donde} solo puede llevar texto y tiene adentro otra etiqueta, "
         "<{t}>. Vortex rechaza el instalador.",
         "Dejá solo el texto; si querés mostrar un <, escribí &lt;")),
    (r"^REGLA esquema: (?P<aca>/.*) tiene texto suelto \((?P<v>.*)\) y no",
     _en("En {donde} hay texto donde no va: {v}. Vortex rechaza el "
         "instalador.", "Borralo. " + PLANTILLA)),
    (r"(?s)^REGLA esquema: en (?P<aca>/.*) hay (?P<hay><.*>), y el contenido, "
     r"en ORDEN, tiene que ser: (?P<modelo>.*)", _orden),
    (r"^REGLA XML.*lo primero del archivo",
     "Vortex no va a poder leer el instalador: hay algo antes de la primera "
     "línea.",
     "Borrá las líneas en blanco o los comentarios que estén antes de <?xml "
     "en fomod/ModuleConfig.xml."),
    (r"^REGLA XML.*Hay un & suelto",
     "Vortex no va a poder leer el instalador: hay un \"&\" en un texto y ese "
     "símbolo no se puede usar así.",
     "En fomod/ModuleConfig.xml, cambiá cada & por &amp; o por \"y\"."),
    (r"^REGLA XML: .*line (?P<n>\d+)",
     "Vortex no va a poder leer el instalador: hay una etiqueta sin cerrar o "
     "un símbolo mal puesto cerca de la línea {n}.",
     "Revisá esa parte de fomod/ModuleConfig.xml. " + PLANTILLA),
    (r"^REGLA archivos: <folder source=(?P<s>.*)> (?P<x>es un arch)",
     "El instalador trata a {s} como carpeta y es un archivo: no se va a "
     "instalar, y Vortex no avisa.",
     "Cambiá <folder ...> por <file ...> en esa línea."),
    (r"^REGLA archivos: <folder source=(?P<s>.*)>",
     "El instalador nombra la carpeta {s}, que no existe o está vacía: esa "
     "parte no se va a instalar, y Vortex no avisa.",
     "Corregí el nombre o agregá la carpeta."),
    (r"^REGLA archivos: <file source=(?P<s>.*)> es una carp",
     "El instalador trata a {s} como archivo y es una carpeta: no se va a "
     "instalar.",
     "Cambiá <file ...> por <folder ...> en esa línea."),
    (r"^REGLA archivos: <file source=(?P<s>.*)>",
     "El instalador nombra el archivo {s}, que no existe: no se va a "
     "instalar.",
     "Corregí el nombre o agregá el archivo."),
    (r"la cabecera dice (?P<a>\S+) y el archivo es (?P<b>\S+)\.",
     "El instalador dice estar guardado en {a} y está en {b}. En Vortex anda; "
     "en otros gestores puede fallar.",
     "Abrilo en el Bloc de notas y guardalo en UTF-8, con esta primera línea: "
     "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"),
    (r"lista\(s\) sin order=",
     "Las opciones del instalador van a salir en orden alfabético, no en el "
     "que las escribiste.",
     "Si te importa el orden, agregá order=\"Explicit\" en installSteps, "
     "optionalFileGroups y plugins."),
    (r"apunta a la raiz del paquete",
     "El instalador copia el paquete entero, incluida la carpeta fomod.",
     "Poné los archivos del mod en una subcarpeta, como \"00 Base\", y nombrá "
     "esa."),
    (r"<file source=(?P<s>.*) destination=\"\">",
     "El instalador no dice dónde va el archivo {s}.",
     "Escribí el destino completo, con el nombre del archivo."),
    (r"va a parar a Data",
     "Una parte del mod se va a instalar en Data\\Data, donde el juego no la "
     "busca.",
     "Sacá \"Data\\\" del destino en fomod/ModuleConfig.xml."),
    (r"la imagen (?P<s>.*) no existe",
     "Al instalador le falta la imagen {s}.",
     "Agregala o borrá esa línea. El mod se instala igual."),
    (r"se leyo el XML suelto",
     "No se comprobó que existan los archivos del instalador.",
     "Revisá la carpeta entera del mod o el .zip."),
    (r"se esperaba un fomod/ModuleConfig.xml y hay (?P<n>\d+)",
     "Hay {n} instaladores en el mismo paquete y tiene que haber uno solo.",
     "Borrá los que sobran, o revisá cada mod por separado."),

    # --- scripts ----------------------------------------------------------
    (r"tiene una cadena de (?P<n>\d+) bytes.*Empieza con: (?P<l>.*)",
     "Un script tiene un texto demasiado largo ({n} bytes; entran 4095) y el "
     "juego se cierra al cargarlo.",
     "Buscá en el .psc el texto que empieza con \"{l}\". Si es la "
     "explicación entre llaves {{ }}, pasala a comentarios con punto y coma. "
     "Después compilá de nuevo."),

    # --- el paquete -------------------------------------------------------
    (r"hay (?P<e>\.\w+) fuera de (?P<c>\w+)/.*?: (?P<l>.*)",
     "Hay archivos {e} fuera de la carpeta {c}, donde el juego no los busca.",
     "Movelos adentro de {c}: {l}"),
    (r"el plugin no esta en la raiz: (?P<l>.*)\. El juego",
     "El plugin está adentro de una carpeta y el juego lo busca en la entrada "
     "del mod.",
     "Dejalo junto a las carpetas meshes y textures, sin otra carpeta "
     "alrededor: {l}"),
    (r"trae archivos de trabajo.*?: (?P<l>.*)",
     "Quedaron archivos de trabajo que el juego no usa y agrandan la "
     "descarga.",
     "Sacalos antes de publicar: {l}"),
    (r"NO se miro adentro de (?P<l>.*): para",
     "No se revisó lo que hay dentro de {l}.",
     "Si querés revisarlo, extraelo a una carpeta y corré esto sobre ella."),
    (r"no hay ningun plugin, malla, textura ni script",
     "Acá no hay ningún plugin, malla, textura ni script: no se revisó nada.",
     "Fijate que sea la carpeta del mod, la que tiene adentro meshes, "
     "textures, scripts o el .esp."),
    # Va al final: cualquier otro archivo que no se deje leer
    (r"^no se pudo leer",
     "El archivo está dañado y no se puede leer.",
     "Volvé a exportarlo o a descargarlo."),
]
TABLA = [(re.compile(f[0]), f[1:]) for f in _TABLA]


def traducir(texto):
    """(problema, arreglo) para la persona, o (texto, "") si no se conoce."""
    for patron, que in TABLA:
        m = patron.search(texto)
        if not m:
            continue
        if callable(que[0]):
            return que[0](m)
        return tuple(x.format(**m.groupdict()) for x in que)
    return texto, ""


_REGISTRO = re.compile(r"\b[A-Z_]{4} ([0-9A-F]{8})\b|el primero, "
                       r"([0-9A-F]{8})")


def registro(texto):
    """El numero del objeto en xEdit que nombra un mensaje, o ""."""
    m = _REGISTRO.search(texto)
    return (m.group(1) or m.group(2)) if m else ""
