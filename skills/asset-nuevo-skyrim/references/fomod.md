# Empaquetar: cuándo hace falta un FOMOD y cómo no romperlo en Vortex

`[PROVIDER]` Todo lo de acá sale de leer el código del instalador de Vortex
([`Nexus-Mods/fomod-installer`](https://github.com/Nexus-Mods/fomod-installer),
commit `af3c835`) y de correr sus funciones de validación, extraídas de ahí,
sobre archivos rotos a propósito. No se probó dentro de la aplicación, ni se
midió qué hace Mod Organizer 2.

## Primero: ¿hace falta?

**Si el usuario no tiene nada para elegir, no.** Un `.zip` con `meshes/`,
`textures/` y el `.esp` en la raíz se instala con un clic y no tiene un XML que
se pueda romper. El FOMOD es para opciones de verdad: texturas 2K o 4K, un
parche para otro mod.

## La estructura

```
MiMod.zip
├── fomod/
│   ├── info.xml            (opcional: nombre, autor, versión)
│   └── ModuleConfig.xml
├── 00 Base/                ← lo que va siempre
│   ├── MiMod.esp
│   ├── meshes/…
│   └── textures/…
├── 01 Texturas 2K/textures/…
└── 02 Texturas 4K/textures/…
```

`destination` es relativo a `Data`: vacío en una `<folder>` significa "adentro
de `Data`". No escribas `Data\` ahí.

## La plantilla

Copiala y cambiá nombres y carpetas. Un test del repo la pasa por
`verificar_fomod.py`, así que lo que está acá valida.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<config xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="http://qconsulting.ca/fo3/ModConfig5.0.xsd">
  <moduleName>Mi mod</moduleName>
  <requiredInstallFiles>
    <folder source="00 Base" destination=""/>
  </requiredInstallFiles>
  <installSteps order="Explicit">
    <installStep name="Texturas">
      <optionalFileGroups order="Explicit">
        <group name="Resolución" type="SelectExactlyOne">
          <plugins order="Explicit">
            <plugin name="2K">
              <description>Para la mayoría de las placas.</description>
              <files>
                <folder source="01 Texturas 2K" destination=""/>
              </files>
              <typeDescriptor>
                <type name="Recommended"/>
              </typeDescriptor>
            </plugin>
            <plugin name="4K">
              <description>Usa más memoria de video.</description>
              <files>
                <folder source="02 Texturas 4K" destination=""/>
              </files>
              <typeDescriptor>
                <type name="Optional"/>
              </typeDescriptor>
            </plugin>
          </plugins>
        </group>
      </optionalFileGroups>
    </installStep>
  </installSteps>
</config>
```

## Si lo genera un script

**No uses la cabecera que escribe Python.** Escribila vos:

```python
import xml.etree.ElementTree as ET
ET.register_namespace("xsi", "http://www.w3.org/2001/XMLSchema-instance")
with open("fomod/ModuleConfig.xml", "w", encoding="utf-8") as fh:
    fh.write('<?xml version="1.0" encoding="UTF-8"?>\n')
    fh.write(ET.tostring(raiz, encoding="unicode"))
```

Sin el `register_namespace`, `xsi:` sale como `ns0:` y Vortex no encuentra la
versión del esquema.

## Qué rompe y qué se ve

"Ignorar" es el botón que ofrece Vortex cuando la validación falla: la segunda
columna dice si alcanza para instalar.

| Error | ¿Se salva con "Ignorar"? |
|---|---|
| `encoding='utf-8'` con comillas simples, o `encoding = "…"` con espacios. Vortex dice `Xml_InvalidCharacter, 1, 39` | sí, pero cada usuario ve el error |
| `noNamespaceSchemaLocation` con comillas simples o con otro prefijo | sí, ídem |
| Sin `noNamespaceSchemaLocation`: valida contra el esquema 1.0 | no |
| `xmlns="…"` en `<config>`: pasa la validación y falla después | no llega a ofrecerlo |
| Línea en blanco o comentario antes de `<?xml` | no |
| UTF-16 sin BOM | no |
| Elementos fuera de orden (`image` va después de `description`; `typeDescriptor`, al final) | no |
| Falta `typeDescriptor` | no |
| `SelectOne`, `optional`, `True`: los valores son una lista cerrada y distinguen mayúsculas | no |
| `&` suelto en un nombre o una descripción: va `&amp;` | no |

Y lo que valida perfecto y está mal igual:

| Error | Qué pasa |
|---|---|
| `<folder source>` que no existe | no copia nada y **no avisa** |
| `<file source>` que no existe | un aviso, y el archivo falta |
| Guardado como ANSI (windows-1252) | tildes y eñes rotas en pantalla |
| Sin `order="Explicit"` | las opciones salen en orden **alfabético** |

## Verificar

```bash
python scripts/verificar_fomod.py "MiMod.zip"
```

Acepta el `.zip`, la carpeta o el XML suelto (con el XML solo no puede buscar
los archivos, y lo dice). Un `.7z` hay que extraerlo antes. Pasalo sobre **el
paquete que vas a subir**, no sobre la carpeta de trabajo. Después instalalo
una vez en Vortex y otra en Mod Organizer 2, eligiendo cada opción.
