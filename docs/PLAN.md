# OpenConex — Plan de desarrollo

Aplicación libre (GPL-3.0) para el diseño de conexiones metálicas según AISC

Versión 2.1 · 2026-10-30

## 0. Decisiones fijadas

| Tema | Decisión |
|---|---|
| Nombre | **OpenConex** (ver §0.1) |
| Alcance | Conexiones metálicas: placas base, viga–columna, viga–viga, empalmes (y arriostramientos en fase posterior) |
| Plataforma | Escritorio multiplataforma: Windows, macOS y Linux con el mismo nivel de soporte |
| Licencia | GPL-3.0 (ver §2.3 por la compatibilidad con Osdag) |
| Normas | AISC 360-22 · AISC Steel Construction Manual 16ª ed. · Design Guides (§4) · ACI 318-19 Cap. 17 · ASCE 7-22 |
| Sísmico (opcional en el MVP) | AISC 341-22 · AISC 358-22 · ACI 318-19 §17.10 · ASCE 7-22 §12.4.3 |
| Unidades | SI, MKS e imperiales; cada magnitud se configura por separado (§6) |
| Idioma | Interfaz y memoria en español e inglés, elegidos por separado |
| Entrada de lotes | ETABS, SAP2000, Excel, CSV |
| Salidas | Memoria (PDF/DOCX/HTML), planos DXF, modelo 3D (STEP/IFC), resumen de lote (Excel) |

### 0.1 Nombre e identidad

| Elemento | Valor |
|---|---|
| Nombre comercial | OpenConex |
| Paquete Python / PyPI | `openconex` (libre en PyPI al 2026-10-30) |
| Importación | `import openconex` |
| Línea de comandos | `openconex` (p. ej. `openconex run proyecto.ocnx --report pdf --dxf`) |
| Extensión de proyecto | `.ocnx` (JSON). Se evita `.ocx`, que Windows usa para controles ActiveX |
| Repositorio GitHub | `github.com/marcel1983/openconex` (creado); organización `openconex` opcional más adelante |
| Identificador de la aplicación | `org.openconex.OpenConex` (Flatpak, macOS bundle ID, Windows AppUserModelID) |
| Dominios | `openconex.org` (principal), `.com`, `.io`, `.dev`, `.app`: todos libres al 2026-10-30 según RDAP |
| Marca | Buscar en EUIPO, WIPO Global Brand Database, USPTO y la oficina nacional; valorar registrarla |

Nombres descartados: **openXsteel** (choca con la marca Xsteel de Tekla/Trimble), **SteelJoint** (se confunde con Dlubal "Steel Joints"), **Junctura** (dominios ocupados), **SteelNode** (.com y .io ocupados).

---

## 1. Programas existentes

### 1.1 Comerciales (conexiones en general, AISC)

| Programa | Tipos de conexión | Método | Lotes | Planos |
|---|---|---|---|---|
| IDEA StatiCa Connection | Cualquier geometría | CBFEM (elementos finitos de componentes) | Sí (API, BIM) | Exporta a Tekla/Advance; no genera DXF de fabricación propio |
| RISAConnection | Corte, momento, arriostramientos, empalmes, bases | Manual AISC | Desde RISA-3D | Croquis |
| RAM Connection (Bentley) | Corte, momento, arriostramientos, empalmes, bases, sísmico AISC 341/358 | Manual AISC | Desde RAM/STAAD | Croquis DXF |
| Qnect (Bentley) | Corte, momento, arriostramientos | Manual AISC | Automático sobre modelos Tekla/Revit | En el modelo BIM |
| Tekla Tedds / Tekla Structural Designer | Bases, algunas de corte | Manual AISC | Limitado | No |
| SkyCiv Connection / Base Plate | Corte, momento, empalmes, bases | Manual AISC / DG1 | API | No |
| ASDIP STEEL, ENERCALC | Bases, corte, algunas de momento | Manual AISC | No | Croquis |
| Dlubal RFEM 6 Steel Joints | Conexiones en el modelo | Elementos finitos | Desde el modelo | No |
| Hilti PROFIS Engineering | Placas base y anclajes | CBFEM + DG1 | Limitado | No |

Lo que el mercado cubre mal: lotes importados de ETABS/SAP con agrupación en tipos, memoria con cada ecuación y su cláusula, planos DXF de fabricación, y todo eso en software libre.

### 1.2 Osdag (https://github.com/osdag-admin/Osdag) — revisión del código

**Qué es:** software libre del IIT Bombay (proyecto FOSSEE) para diseño de conexiones y miembros de acero según la norma india **IS 800:2007**. Interfaz PyQt5, modelo 3D con pythonOCC (OpenCASCADE) y memoria en LaTeX. Revisé el último commit de la rama principal (9 ene 2025).

**Conexiones que implementa** (`src/osdag/design_type/connection/`):
- Corte: placa simple (*fin plate*), ángulo doble (*cleat angle*), placa de extremo de corte, ángulo de asiento (*seated angle*).
- Momento viga–columna: placa de extremo (*end plate*).
- Empalmes: viga con cubreplacas apernadas y soldadas, viga con placa de extremo, columna con cubreplacas apernadas y soldadas, columna con placa de extremo.
- Placa base: articulada, con cartelas, para perfiles tubulares.
- Conexiones de armaduras.

**Hallazgos técnicos:**

| Aspecto | Situación | Impacto para nosotros |
|---|---|---|
| Norma | Las clases heredan directamente de `IS800_2007` (p. ej. `class BasePlateConnection(MomentConnection, IS800_2007, IS_5624_1993, …)`) | La norma está fusionada con la jerarquía de clases; cambiarla a AISC es reescribir casi todo |
| Separación cálculo/interfaz | Los módulos mezclan cálculo, validación de la interfaz, claves de diccionario de entrada, mensajes de log y llamadas a PyQt5/OCC (14 de 18 módulos importan PyQt5 u OCC) | El cálculo no se puede usar sin interfaz ni en lotes |
| Tamaño | `base_plate_connection.py`: 8 686 líneas, 70 métodos; un solo método `bp_analyses` de ≈ 2 000 líneas. 47 000 líneas en conexiones | Difícil de mantener y de verificar |
| Unidades | Fijas en mm, N, kN | No sirve el requisito de unidades configurables |
| Pruebas | Sin suite de pruebas unitarias (solo scripts sueltos como `Module_test.py`) | No hay red de seguridad para modificar |
| DXF | No genera DXF; el 2D es SVG experimental a partir del modelo 3D | Hay que construirlo de todos modos |
| Base de perfiles | SQL con perfiles indios (IS 808) | Hay que reemplazarla por perfiles AISC |
| Memoria | LaTeX (pylatex + TeX Live incluido) | Pesado de empaquetar; nosotros usamos HTML → PDF |
| Interfaz | PyQt5 (Qt 5, sin soporte desde mayo 2025) | Habría que migrar a Qt 6 |
| 3D | pythonOCC, que se instala con conda, no con pip | Empaquetado multiplataforma complicado |
| Licencia | El README y el encabezado dicen LGPL-3.0, pero el texto del archivo `LICENSE` es el de la GPL "versión 3" | Compatible con nuestro proyecto (§2.3) |
| Marca | "Osdag" y su logo son marcas registradas del IIT Bombay | Un derivado no puede llamarse Osdag |

### 1.3 Otras piezas libres reutilizables
- **ezdxf** (MIT): DXF.
- **OCP / build123d** (Apache-2.0): OpenCASCADE con paquetes pip para todas las plataformas, sustituto de pythonOCC.
- **ifcopenshell** (LGPL-3.0): exportación IFC.
- **pint**, **shapely**, **numpy/scipy**, **pydantic**, **PySide6**.
- **efficalc / handcalcs** (MIT): ideas para el formato de memoria.
- **civilpy** (licencia por verificar): solo para comparar resultados de ACI 17.

---

## 2. Estrategia: ¿fork de Osdag o proyecto propio?

### 2.1 Recomendación: proyecto propio que reutiliza piezas de Osdag
Hacer un fork de Osdag y "agregar AISC" en realidad es reescribir el cálculo de cada conexión, la interfaz (por el acoplamiento), las unidades y la memoria. Además arrastraría PyQt5, pythonOCC y LaTeX. Lo que de verdad aporta Osdag es:

| Pieza de Osdag | Cómo se reutiliza |
|---|---|
| `cad/items/` (perno, tuerca, arandela, placa, perfil I, tubos, ángulo, soldaduras de filete y ranura, rigidizadores, mortero, concreto, anclaje) | Portar a OCP/build123d (misma API de OpenCASCADE) para el visor 3D y la exportación STEP |
| `cad/*Cad/` (ensamblado 3D de cada conexión) | Referencia para la geometría y el posicionamiento de las piezas |
| Catálogo de tipologías y reglas de detallado (distancias a bordes, separación de pernos, tamaños de soldadura) | Referencia de casos que el programa debe cubrir; las reglas se reescriben con AISC J3.4–J3.6 y J2 |
| Flujo de la interfaz (entrada → preferencias de diseño → salida → 3D) | Inspiración de experiencia de usuario |
| Casos de uso y validación de su equipo | Referencia; no son válidos para AISC |

No se reutiliza el cálculo, que es IS 800 y está acoplado a la interfaz.

### 2.2 Alternativa a futuro
Diseñar el motor con normas intercambiables (§3) permitiría, más adelante, añadir IS 800 o Eurocódigo 3, e incluso proponer colaboración al equipo de Osdag.

### 2.3 Licencia
- El código derivado de Osdag (geometría 3D portada) mantiene su aviso de copyright original y se marca como tal en el encabezado.
- La licencia de Osdag dice "GPL versión 3" sin "o posterior". Si se incorpora su código, el proyecto completo se distribuye como **GPL-3.0-only**. Nuestro código propio puede marcarse como `GPL-3.0-or-later`, que es compatible.
- Antes de portar código conviene escribir al equipo de Osdag para aclarar la discrepancia LGPL/GPL y avisar del uso.
- No se usa el nombre ni el logo de Osdag.
- Se mantienen las reglas del plan anterior: revisión automática de licencias de dependencias con `pip-licenses`, DCO para contribuciones, salidas del usuario no sujetas a la GPL, términos de la AISC Shapes Database por confirmar.

---

## 3. Arquitectura

Principio: **un núcleo común de conexiones** (pernos, soldaduras, elementos conectados) sobre el que cada tipo de conexión es un módulo pequeño que combina verificaciones. Sin dependencia de la interfaz.

```
openconex/
├── core/
│   ├── model/          # Member, Plate, Angle, Tee, BoltGroup, WeldGroup, Stiffener, Pedestal…
│   ├── loads.py        # casos, combinaciones, fuerzas en el nudo (P, V2, V3, T, M2, M3)
│   ├── materials.py    # A36, A572, A992, A500, A1085, F3125 (A325/A490), F1554, E70XX, f'c
│   ├── shapes/         # catálogo AISC v16: W, M, S, HP, C, MC, L, WT, HSS, Pipe
│   └── units.py
├── kernel/                # verificaciones comunes a todas las conexiones
│   ├── bolts.py        # J3: tracción, corte, aplastamiento/desgarro, deslizamiento, interacción
│   ├── bolt_group.py   # análisis elástico y centro instantáneo de rotación (Manual Parte 7)
│   ├── welds.py        # J2: filete, ranura PJP/CJP, resistencia direccional
│   ├── weld_group.py   # análisis elástico y centro instantáneo de rotación (Manual Parte 8)
│   ├── elements.py     # J4: fluencia/rotura en tracción y corte, bloque de corte, pandeo de placas
│   ├── prying.py       # acción de palanca (Manual Parte 9)
│   ├── coped_beam.py   # vigas con destaje (Manual Parte 9)
│   ├── flange_web.py   # J10: flexión local del ala, fluencia y aplastamiento del alma, pandeo, zona de panel
│   └── stiffeners.py   # rigidizadores y placas de refuerzo (J10.8, DG13)
├── connections/           # cada tipo = un módulo: geometría + lista de verificaciones + reglas de detallado
│   ├── base_plate/     # placas base (DG1)
│   ├── shear/          # viga–columna y viga–viga de corte
│   ├── moment/         # viga–columna de momento
│   ├── splice/         # empalmes de viga y columna
│   └── bracing/        # fase posterior
├── codes/              # aisc360_22, aisc341_22, aisc358_22, aci318_19, asce7_22, dg1, dg4/16, dg13
├── solver/             # presiones en placa base, distribución de fuerzas en placas de extremo
├── optimize/           # búsqueda de la conexión mínima que cumple
├── io/                 # proyecto .ocnx (JSON), Excel/CSV, tablas de ETABS/SAP, API de CSI (opcional)
├── report/             # memoria a partir de la traza (ES/EN)
├── drawing/            # DXF parametrizado por tipo de conexión
├── geometry3d/         # modelo 3D con OCP (piezas portadas de Osdag), STEP/IFC
├── i18n/
├── cli/
└── gui/                # PySide6
```

- **Traza de cálculo:** cada verificación devuelve `CheckResult(id, demanda, capacidad, ratio, cláusula, traza, combo)`. Memoria, interfaz y lote solo la muestran.
- **Interfaz de conexión común:** todos los tipos implementan `geometry()`, `checks()`, `detailing_rules()`, `drawing()`, `model3d()` y `optimize()`. La interfaz, los lotes, la memoria y los planos funcionan igual para todas las conexiones.
- **Normas intercambiables:** `codes/` define factores φ/Ω y ecuaciones; el núcleo los recibe, no los hereda.

---

## 4. Catálogo de conexiones y referencias

### Placas base (Manual Parte 14, DG1 3ª ed., ACI 318-19 Cap. 17)
Todo lo del plan anterior: compresión, momento en uno y dos ejes, tracción, corte por fricción, por anclajes o por llave de corte, anclajes ACI 17 completos, soldadura y opción sísmica.

### Viga–columna y viga–viga de corte (Manual Parte 10)
| Conexión | Notas |
|---|---|
| Placa simple (*shear tab*), convencional y extendida | Verificación de la placa, del ala o alma de apoyo, pernos con excentricidad |
| Ángulo doble apernado/soldado | Tablas 10-1 a 10-3 reproducidas por cálculo |
| Placa de extremo de corte | |
| Ángulo simple | |
| Ángulo de asiento sin rigidizar y rigidizado | |
| Conexión en T (*tee*) | |
| Viga con destaje superior, inferior o doble | Bloque de corte y pandeo local del destaje |
| Al alma de columna, al ala de columna, a viga principal (viga–viga) | |

### Viga–columna de momento (Manual Parte 12, DG4, DG16, DG13)
| Conexión | Notas |
|---|---|
| Placas de ala apernadas (*flange-plated*) | |
| Alas soldadas directamente (CJP) | Geometría del agujero de acceso (§J1.6), axial de la viga en la fuerza de ala (Manual Parte 12) y tamaños de filete (§J2.2b) desde 2026-12, para las conexiones soldadas de OpenFEMConex |
| Placa de extremo extendida y al ras, 4E, 4ES, 8ES (DG4/DG16) | Rigidizadores de la placa, acción de palanca |
| Verificación de la columna | Flexión local del ala, alma, zona de panel, rigidizadores, placas de refuerzo (DG13) |
| Sísmicas precalificadas (AISC 358-22, opción) | RBS, BUEEP/BSEEP, BFP, WUF-W |

### Empalmes (Manual Parte 14 para columnas, Partes 12 y 9 para vigas)
| Conexión | Notas |
|---|---|
| Empalme de viga con cubreplacas de ala y alma apernadas | |
| Empalme de viga soldado (CJP o con cubreplacas) | |
| Empalme de viga con placa de extremo | |
| Empalme de columna con cubreplacas apernadas o soldadas, con o sin placa separadora | Cambio de perfil, apoyo directo |
| Empalme de columna con placa de extremo | |
| Requisitos sísmicos de empalmes de columna (AISC 341 D2.5) | Opción |

### Arriostramientos (fase posterior, Manual Parte 13)
Cartela con Whitmore, método de la fuerza uniforme (UFM), riostras HSS y de ángulos.

---

## 5. Lotes e importación
- **Plantilla Excel/CSV:** una hoja por tipo de conexión con las piezas conectadas, más una hoja de fuerzas por combinación.
- **ETABS/SAP2000 por tablas** (funciona en los tres sistemas):

| Tabla | Uso |
|---|---|
| `Joint Reactions` | Placas base |
| `Element Forces – Frames` (en los extremos I/J) | Viga–columna, viga–viga |
| Fuerzas en la estación del empalme | Empalmes |
| Conectividad, secciones, ejes locales, *releases* | Asignar la tipología automáticamente: articulado → corte, continuo → momento |
| Definición de combinaciones | Marcar las sísmicas |

- **Transformación de ejes** de global o local del elemento a los ejes de la conexión, con vista previa.
- **Agrupación** de conexiones iguales en tipos (BP-1, SC-3, MC-2…), con optimización y uniformidad por tipo.
- **API de CSI en vivo:** fase posterior, solo Windows.

**Estado (2026-10-31):** F4 parcial. `openconex.io.csi` lee las tablas exportadas a Excel por SAP2000 v27 y ETABS 23.2: nodos con apoyo, reacciones por caso, combinación o envolvente (Max/Min), tipo de cada caso (D, L, Lr, S, W, E), columna conectada a cada apoyo con su sección y dimensiones, y giro de sus ejes locales. Las reacciones se pasan a los ejes locales de la columna. El comando `openconex supports archivo.xlsx` lista los apoyos y las reacciones que gobiernan, y con `--create carpeta --template plantilla.ocnx` escribe un proyecto de placa base por apoyo, con la columna importada y las cargas: los casos de carga (OpenConex genera las combinaciones ASCE 7-22) o las combinaciones del programa (ya factorizadas, con filtro por nombre y marca sísmica deducida de los patrones Quake). La placa base se verifica a flexión biaxial (DG1 §4.3.7): cada eje por separado y la interacción de la Ec. 4-69, validada contra el Ejemplo 4.7-14; el proyecto guarda V y M de ambos ejes (`V_weak`, `M_weak`). Con `--group column` se crea un proyecto por sección de columna con los casos de todos sus apoyos (prefijados con el nodo y combinados nodo por nodo); `--group joint` (por defecto) crea uno por apoyo. La placa base admite una llave de corte (DG1 §4.5, Ejemplo 4.7-5; ACI 318-19 §17.11) en una dirección o en cruz. ETABS 23.2 está soportado mediante tablas de objetos y unión por `UniqueName`. La interfaz gráfica `openconex-gui` permite abrir/guardar, editar todos los bloques de la placa base (expuesta, base débil, base empotrada Tipo I, llave de corte, refuerzo de anclaje y opciones avanzadas), editar los casos y las opciones de combinaciones, elegir secciones del catálogo o crear secciones W/HSS, elegir materiales de columna, placa, anclaje y llave de corte, crear aceros, pernos y electrodos propios, cambiar de unidades por preset o por magnitud con conversión del formulario, importar apoyos de SAP2000/ETABS o de una tabla Excel/CSV y crear proyectos por apoyo o por sección, calcular y reportar una carpeta completa por lotes, exportar el resumen del lote a Excel, editar gráficamente la planta y la elevación, ver figuras, explorar el modelo 3D interactivo y exportar.

## 6. Unidades e idiomas
Sin cambios respecto a la versión 1.2: cada magnitud se configura por separado, internamente todo se guarda en SI, las ecuaciones empíricas se evalúan en sus unidades originales, y la invariancia de unidades se prueba automáticamente. Interfaz y memoria en ES/EN por separado, con glosario controlado.

## 7. Salidas
- **Memoria:** HTML → PDF (Qt WebEngine) y DOCX, con ecuaciones y cláusulas, figura de la conexión y tabla resumen.
- **DXF:** generadores parametrizados por tipo de conexión. Vistas en planta, elevación y cortes, cotas de gramil y separación de pernos, símbolos de soldadura AWS A2.4, lista de materiales y cajetín. Capas estándar.
- **3D:** visor en la aplicación (OCP, pyvista) y exportación STEP. IFC en fase posterior para BIM.
- **Opción futura:** obtener las líneas de las vistas del DXF a partir del modelo 3D (eliminación de líneas ocultas de OpenCASCADE) y añadir las cotas paramétricas encima. Así 3D y 2D nunca discrepan.

## 8. Pila tecnológica
Python 3.12+, PySide6 (Qt 6), pydantic, pint, shapely, numpy/scipy, OCP/build123d (3D, en lugar de pythonOCC), ezdxf, Jinja2 + Qt WebEngine, python-docx, openpyxl/pandas, platformdirs, pytest/hypothesis/pytest-qt, PyInstaller. CI en Windows, macOS y Linux. Paquetes MSI/MSIX, `.dmg`, AppImage/Flatpak y pip (sin cambios respecto a la versión 1.2).

---

**Documentación (2026-10-31):** manual de usuario en `docs/usuario/` y documentación técnica en `docs/tecnico/`. Se actualizan en el mismo pull request que cada cambio; `tests/test_docs.py` comprueba que verificaciones, comandos, campos del proyecto, ejemplos y materiales estén documentados.

**Estado interfaz (2026-12-11): campos completos en corte y momento.** Las ventanas de corte y momento armaban el proyecto solo con el formulario, así que al guardar se perdían los campos sin control: materiales de viga, apoyo y columna, `offset` del doble ángulo, `beam_leh` de la placa extendida, `deformation_considered` y `underrun` de momento, largo y filetes del rigidizador de la placa de extremo, y material, roscas y agujero de los pernos del alma. Ahora tienen campo o se conservan (también el rigidizador de ángulos apernados del asiento rigidizado y `beam_bolts`), y `tests/outputs/test_gui_fields_preserved.py` comprueba que cada ejemplo de corte y momento sale igual del formulario. Las familias que siguen solo en el motor (empalmes soldados, de angulares y de HSS, apoyo de armadura y columna sobre viga) no tienen ventana: primero hay que integrarlas al proyecto, al comando, a la memoria, al plano y al 3D.

**Estado interfaz (2026-11-25): ribbon.** La barra de menús de las cuatro ventanas (placa base, corte, momento y empalme) se reemplazó por un ribbon de siete pestañas (Inicio, Conexiones, Cálculo, Vista 3D, Exportar, Configuración y Ayuda) con iconos SVG propios (`gui/ribbon.py`, `gui/icons.py`). Los botones usan las mismas acciones, atajos y textos de ayuda que los menús; los controles del visor 3D pasaron a la pestaña Vista 3D y la galería puede abrirse directamente en una familia. No cambia ningún cálculo ni resultado.

**Auditoría de límites (2026-12-04).** Se revisaron los límites de aplicabilidad y las entradas extremas de todas las familias. Correcciones: en los anclajes (ACI 318-19) A_Nc ≤ n A_Nco y A_Vc ≤ n A_Vco (§17.6.2.1.1, §17.7.2.1.1), f'c ≤ 10 000 psi (§17.3.1) y √f'c ≤ 100 psi en el gancho (§25.4.1.4), y factor sísmico 0,75 en el desprendimiento lateral (§17.10.5.4(d)); la placa base rechaza f'c, N, B, t_p o f no positivos, menos de una barra por fila, h_ef, mortero o separación negativos, A2/A1 < 1 y μ ≤ 0 (antes daban división por cero o resultados sin sentido); la placa simple convencional verifica n ≤ 12 y a ≤ 3½ in y rechaza un solo perno; y una verificación con capacidad nula y demanda negativa ya no se da por cumplida. Ningún ejemplo cambia de resultado, salvo las dos verificaciones nuevas de la placa simple.

Segunda parte, cotejada con DG1 3.ª ed., AISC 360-22, Manual 16.ª ed. y ACI 318-25: el gancho del refuerzo de anclaje aplica ψr y ψo de ACI 318-19 Tabla 25.4.3.2 (nuevos campos `hook_spacing`, `side_cover`, `tied` e `in_core`; sin datos se usan 1,6 y 1,25); la distancia mínima al borde suma C2 de la Tabla J3.5 para agujeros sobredimensionados y ranurados; f de la viga destajada se limita a 3 (Manual Ec. 9-20b); μ > 0,7 se rechaza; h_ef = 0 con barras traccionadas o en corte da «concreto no verificado» (NG), ASD muestra el concreto como no verificado, y `rod_spacing` = 0 con barras traccionadas da NG; las dimensiones de corte, momento y empalme deben ser positivas; un diámetro métrico da un mensaje claro; y la barra de anclaje usa F_y del grado. Ningún ejemplo cambia de valor.

**Estado F8 (2026-11-07):** paquetes portables `--onedir` para Windows x64, macOS ARM64 y Linux x86_64, con GUI y CLI separadas, licencias de terceros, checksums y prueba de humo sobre el ZIP extraído (GUI, assets, CLI, PDF y STEP). En Linux el ZIP guarda symlinks y deduplica las bibliotecas repetidas: 438 MiB frente a 1.071 MiB en 0.4.2. Validación (2026-11-07): matriz de trazabilidad de 186 verificaciones (`docs/verificacion/matriz-verificacion.csv`) y cálculo independiente, sin importar `openconex`, de todas las familias principales: asientos, doble ángulo, placa simple, placa base, anclajes, placa extendida y viga destajada (`docs/verificacion/calculos/`); borrador del informe en `docs/verificacion/informe-0.6.0.md`. Pendiente: comparación con software comercial, revisión manual de DXF/STEP/PDF en programas independientes y revisión por un ingeniero independiente.

**Estado F8 (2026-11-23): distribución.** El workflow de release comprueba que la etiqueta coincide con `__version__` (`tools/check_release_version.py`) antes de construir nada; construye y prueba el wheel y el sdist en un entorno limpio (también en cada PR, trabajo `package` del CI); genera instaladores nativos desde el mismo paquete portable que pasó la prueba de humo (`packaging/build_installer.py`): MSI con WiX 5 para Windows (instalación, ejecución y desinstalación sin restos comprobadas en el runner), `.dmg` para macOS y AppImage para Linux; firma de forma opcional con Authenticode, Developer ID más notarización y GPG cuando existen los secretos; y publica en PyPI y TestPyPI con Trusted Publishing, activable con la variable `PYPI_PUBLISH`. El README de PyPI reescribe los enlaces relativos a GitHub. Pendiente de los certificados y cuentas del mantenedor (pasos en `docs/tecnico/10-release.md`, sección 5): registrar los *trusted publishers* de PyPI y TestPyPI, primera subida a TestPyPI y a PyPI, certificados de firma de Windows y macOS y clave GPG; probar los instaladores firmados en máquinas limpias. Fuera de esta etapa: MSIX y Flatpak.

**Estado F6 (2026-11-23): opción sísmica AISC 358.** `connections/moment/seismic.py` agrega a las conexiones de momento el diseño por capacidad de AISC 358-22 con AISC 341-22 para pórticos especiales e intermedios: sección reducida de viga (RBS, Cap. 5), placas de extremo extendidas 4E (BUEEP) y 4ES/8ES (BSEEP, Cap. 6), placas de ala apernadas (BFP, Cap. 7) y ala soldada sin refuerzo y alma soldada (WUF-W, Cap. 8). Calcula M_pr, S_h, V_u y M_f, verifica los límites de precalificación de cada capítulo, la esbeltez (Tabla D1.1), el corte de la viga, la relación columna-viga, la zona de panel, las placas de continuidad y los pasos de diseño de cada conexión, y repite los estados límite de la columna con M_f. Integrada en el proyecto (bloque `seismic`, formato 13), el comando, la memoria, la ventana, el 3D (corte circular de la RBS) y el plano (nota). Probada con cálculos a mano independientes. Los límites, los factores y las ecuaciones se cotejaron con el texto de AISC 358-22 y AISC 341-22, y se corrigieron las diferencias: C_pr = 1,4 en WUF-W, límites de RBS, BFP y Tabla 6.1, Tablas A3.2 y D1.1b, zona de panel y placas de continuidad (ver `docs/tecnico/07-validacion.md`). Con esto la F6 queda implementada. **Validación (2026-11-24):** los ejemplos 4.3.6 (RBS) y 4.3.7 (BFP) del Seismic Design Manual y 6.3-2 (4ES) y 6.3-3 (8ES) de la Design Guide 39 están transcritos en `tests/reference/aisc358/` y comparados en `tests/moment/test_seismic_manual.py`; la comparación corrigió Y_p de la placa de extremo (Tablas 6.2 a 6.4 con b_p,ef), φ_v de secciones armadas, la zona de panel (V_c y las dos vigas) y la relación columna-viga (proyección al eje de la viga). Quedan sin ejemplo WUF-W y la 4E.

**Estado visor 3D (2026-11-23):** el 3D de las tres ventanas sigue al formulario: se regenera 300 ms después del último cambio, en un solo hilo de mallado que agrupa los cambios hechos mientras trabaja, con caché de los ocho últimos modelos y sin quitar de la pantalla el modelo anterior. OpenGL recibe la malla de OpenCASCADE sin subdividir (unas 20 veces menos triángulos) y dibuja las aristas vivas (fase 3 parcial de `docs/tecnico/12-propuesta-render-3d.md`; faltan el plano de corte y la transparencia). Corregido en la geometría: la vista de corte ya no se refleja, los pernos y el ángulo superior del asiento, el inicio de la viga en la placa extendida y la viga en esviaje que atravesaba el apoyo.

**Estado F7 (2026-11-23): empalmes apernados.** `connections/splice/splice.py` verifica el empalme de viga con cubreplacas de ala (exterior y, opcionalmente, interiores en doble corte) y del alma, y el empalme de columna con cubreplacas de ala, rellenos (§J5.2: reducción 1 − 0,4(t − 0,25) ≥ 0,85 o rellenos desarrollados, límite de 3/4 in), extremos fresados con aplastamiento (§J7) y cubreplacas del alma opcionales. Las alas toman el momento y su parte de la carga axial; el alma, el corte por centro instantáneo con la excentricidad desde el eje del empalme. Integrados en el proyecto (`splice`, formato 14), el comando `openconex splice`, la memoria, el plano DXF (elevación y planta), el modelo 3D, la ventana de la interfaz, la galería de inicio y el cálculo por lotes. Validados contra un cálculo independiente (`docs/verificacion/calculos/empalmes.py`); falta compararlos con un ejemplo publicado. Pendiente para cerrar la F7: empalmes soldados (CJP o con cubreplacas soldadas), empalmes con placa de extremo, placa de apoyo entre columnas cuyas alas no se tocan, reparto del momento al alma en vigas y requisitos sísmicos (AISC 341 §D2.5).

**Estado F9 (2026-12-22): columna sobre viga en el proyecto y la interfaz.** Nuevo bloque `column_on_beam` (formato 19) para vigas W (A-1 a A-4: placa base apernada, atiezadores de apoyo, columna soldada directo y viga entre dos columnas) y HSS rectangulares (B-1, con placa de apoyo opcional); el campo `T` de los casos se admite también aquí. Las fuerzas de la viga (`beam_forces`) y de la columna inferior (`lower_forces`) van por caso en el bloque. Comando `openconex column-on-beam`, memoria, plano DXF (elevación y corte de la viga), 3D, ventana propia (**Conexiones > Columna sobre viga**) y una familia nueva en la galería con cuatro tarjetas. Tres ejemplos nuevos (`column_on_beam_bolted`, `column_on_beam_through`, `column_on_beam_hss`) en las instantáneas. Con esto, todas las familias del motor salvo los arriostres (F10) tienen interfaz; la columna inclinada sigue solo en OpenFEMConex.

**Estado F8 (2026-12-22): apoyo de armadura en el proyecto y la interfaz.** Nuevo bloque `truss_support` (formato 18) para columnas HSS rectangulares (placa de columna, atiezadores opcionales y soldaduras de esquina) y W (placa de armadura al ala), con las barras de la armadura y sus fuerzas de extremo por caso (`member_forces`, combinadas con los factores de cada combinación); los casos de carga dan P y M de la columna. Comando `openconex truss`, memoria, plano DXF (elevación y cara de la placa de armadura), 3D, ventana propia (**Conexiones > Apoyo de armadura**) y una familia nueva en la galería (**Apoyos de armadura**, en HSS o en W). Dos ejemplos nuevos (`truss_support_hss`, `truss_support_w`) en las instantáneas. La columna sobre viga llegó después (F9, arriba).

**Estado F7d (2026-12-22): empalmes de HSS en el proyecto y la interfaz.** Nuevo bloque `hss_splice` (formato 17) con las siete configuraciones del motor y el campo de torsión `T` en los casos de carga (solo para empalmes de HSS); comando `openconex hss-splice`, memoria, plano DXF (elevación y corte en la junta), 3D, ventana propia (**Conexiones > Empalme de HSS**) y dos tarjetas en la galería de **Empalmes**. Cuatro ejemplos nuevos (`hss_splice_round_flange`, `hss_splice_four_sides` y `hss_splice_through_plate` con los datos de la DG24, y `hss_splice_side_plates`) en las instantáneas. El apoyo de armadura llegó después (F8, arriba).

**Estado F7c (2026-12-22): empalmes de angulares en el proyecto y la interfaz.** Nuevo bloque `angle_splice` (formato 16) con las seis configuraciones del motor, comando `openconex angle-splice`, memoria, plano DXF (elevación de las alas verticales y planta de las horizontales), 3D, ventana propia (**Conexiones > Empalme de angulares**) y dos tarjetas en la galería de **Empalmes**. Dos ejemplos nuevos (`angle_splice_l_both_legs`, `angle_splice_2l_chord`) en las instantáneas. El bloque de HSS llegó después (F7d, arriba).

**Estado F7b (2026-12-11): empalmes soldados en el proyecto y la interfaz.** El bloque `splice` admite `joint` (`bolted`, `cjp`, `plates`, `pjp`, `shop_welded`, `butt_plate`) con `electrode`, `access_hole`, `flange_plate`, `plate_weld`, `flange_throat`, `web_throat` y `butt_plate` (formato 15; `flange` pasa a ser opcional). Los empalmes soldados se calculan con `openconex splice`, tienen memoria, plano DXF, 3D y la ventana de empalmes elige la unión y muestra los grupos que pide. Cinco ejemplos nuevos (`splice_beam_welded_cjp`, `splice_beam_welded_plates`, `splice_column_pjp`, `splice_column_shop_welded`, `splice_column_butt_plate`) en las instantáneas. Siguen solo en el motor los empalmes de angulares y de HSS, el apoyo de armadura y la columna sobre viga.

**Estado F7b (2026-12-04): empalmes soldados y momento débil en columnas.** `connections/splice/welded.py` agrega, solo en el motor, el empalme de viga CJP (metal base de alas y alma, agujeros de acceso §J1.6), el de viga con cubreplacas de ala soldadas con filete (Ec. J2-6, límites de §J2.2b, U de la Tabla D3.1 y metal base) y alma apernada, el de columna PJP o CJP (Tabla J2.5, gargantas mínimas de la Tabla J2.3, aplastamiento con extremos fresados) y el de columna soldada en taller a la inferior y apernada en obra a la superior. Los empalmes de columna apernados toman ahora `M_weak` (la mitad en cada ala: método elástico en los pernos y tensión de pico en las cubreplacas), también en el proyecto. Validados contra el cálculo independiente (`docs/verificacion/calculos/empalmes.py`) y las Tablas J2.3, J2.4 y D3.1; falta un ejemplo publicado. Pendiente: bloque de empalmes soldados en el proyecto `.ocnx`, la interfaz y la memoria de OpenConex (hoy los usa OpenFEMConex), empalme con placa de extremo y AISC 341 §D2.5.

**Estado F7c (2026-12-06): empalmes apernados de angulares.** `connections/splice/angle.py` agrega, solo en el motor, el empalme apernado de un angular (L) o de dos angulares espalda con espalda (2L) con seis configuraciones: cubreplaca en un ala (excéntrica, §H1), cubreplacas en ambas alas, ángulo de empalme interior, cubreplacas por angular en un 2L, placa central a doble corte con rellenos y ángulos de empalme interiores en un 2L. Tramos de distinto espesor, cargas N, V_y, V_z, M_y y M_z con reparto elástico entre alas, pernos con aplastamiento y desgarro, rotura del miembro con U de la Tabla D3.1, bloques de corte, cubreplacas a tracción y compresión, rellenos (§J5.2) y detallado. Validado con el empalme de cuerda de una nave real (cálculo manual y modelo de elementos finitos de otro programa) y el AISC Design Example D.2; el modelo de elementos finitos va en OpenFEMConex. El bloque en el proyecto llegó en 2026-12-22 (arriba).

**Estado F7d (2026-12-06): empalmes de HSS.** `connections/splice/hss.py` agrega, solo en el motor, los empalmes de HSS redondos, rectangulares y cuadrados de viga o de columna con seis configuraciones: brida circular empernada, bridas rectangulares con pernos en dos o en cuatro lados (DG24 §7.3), soldadura directa CJP o PJP, placa intermedia soldada (cambio de sección) y placa pasante ranurada, sencilla o en cruz. Todas toman N en tracción y compresión, V y M en las dos direcciones y torsión. Nuevos módulos del núcleo: `kernel/hss_section.py` (propiedades y resistencias de sección de HSS, §D a §H) y `kernel/hss_flange.py` (bridas de la DG24 y tracciones de pernos con eje neutro en dos ejes). Validado con la DG24, ejemplos 7.2, 7.3 y 7.4; el modelo de elementos finitos va en OpenFEMConex. El bloque en el proyecto llegó en 2026-12-22 (F7d, arriba). Pendiente: K-1 con cubreplacas apernadas. **Cubreplacas laterales (2026-12-07):** la séptima configuración, S-1 (`SidePlateJoint`), une tubos rectangulares con cubreplacas en las caras ±z, ±y o las cuatro, con pernos pasantes (§J3) o pernos ciegos con los datos del fabricante; reparto elástico de N, M, V y torsión entre las placas, rellenos (§J5.2) y verificación de la placa, los pernos, la pared y la sección neta del tubo. Sin ejemplo publicado del empalme completo: se valida con cálculo manual y equilibrio (`tests/splice/test_hss_side_plates.py`).

**Estado F7e (2026-12-07): atiezadores en empalmes.** `kernel/stiffener.py` agrega las reglas del rigidizador de DG39 (§3.7.4, §3.7.5, §4.2.5: espesor, esbeltez, largo, soldaduras que lo desarrollan) y el parámetro de líneas de fluencia del panel de placa alrededor de un perno con cartelas a los lados. Los empalmes HSS admiten cartelas opcionales (`SpliceStiffeners`) en las bridas R-1, C-1 y C-2 (entre pernos o en la prolongación de las paredes) y en la placa intermedia P-1 sobre el desfase; la brida rigidizada usa la placa en T de la Parte 9 con el Y del panel (interpretación del programa, sin ejemplo publicado). La placa de extremo 4ES, 8ES y 1/3 rigidizada verifica ahora su rigidizador también fuera del caso sísmico (en conexiones viga-columna y en empalmes), validado con DG39 Ej. 5.3-2; nuevos campos del proyecto `stiffener_length`, `stiffener_plate_weld` y `stiffener_flange_weld`. **Placa de tope de columnas W (2026-12-07):** `WeldedColumnSplice(joint="butt_plate")` agrega la placa de tope entre columnas W de distinto peralte (las alas no se tocan): flexión de la placa en voladizo sobre el desfase entre las líneas de centro de las alas, corte, soldaduras de cada columna a la placa, aplastamiento con extremos fresados (1,8 F_y), tamaño de la placa y atiezadores opcionales sobre la columna menor (reglas de DG39 y franja entre cartelas con líneas de fluencia, nunca por debajo del voladizo simple). Interpretación del programa sin ejemplo publicado: se valida con cálculo manual (`tests/splice/test_butt_plate.py`).

**Estado F8 (2026-12-06): apoyo apernado de armadura en columna HSS.** `connections/truss/support.py` agrega, solo en el motor, el apoyo de una armadura (cuerdas y montante de ángulos dobles, diagonal HSS u otra sección, todo paramétrico) soldada a una placa apernada a otra placa soldada a la cara de una columna HSS con atiezadores triangulares entre filas de pernos. Nuevos módulos del núcleo: `kernel/hss.py` (Cap. K y §K2.3 → §J10 en las paredes laterales, Q_f, plastificación por pernos en tracción), `kernel/bolt_normal.py` (eje neutro elástico del grupo de pernos, Manual Parte 7) y `kernel/yield_line.py` (placa con atiezadores). Validado con la DG24 en el núcleo; el apoyo no tiene ejemplo publicado. Columna W (2026-12-06): `WColumnSide`, la placa de armadura se aperna al ala (T-stub de la Parte 9 hasta la cara del alma, fluencia local y aplastamiento del alma, §J10.2 y §J10.3). La interfaz, la memoria, el modelo de elementos finitos y la curva de rigidez están en OpenFEMConex. Pendiente: bloque en el proyecto `.ocnx`.

**Estado F9 (2026-12-07): columna sobre viga.** `connections/column_on_beam/support.py` agrega, solo en el motor, la columna W o HSS (rectangular, cuadrada o redonda) apoyada sobre el ala superior de una viga W: placa base apernada al ala (A-1), con rigidizadores de apoyo a ambos lados del alma (A-2), columna soldada directamente al ala (A-3) y viga entre una columna arriba y otra abajo (A-4). Cargas N, V_x, V_y, M_x, M_y y T de la columna; columna girada 90° y excéntrica respecto al alma. Pernos con eje neutro elástico y palanca en la placa y en el ala, soldadura de la columna sobre su contorno, extremo fresado (§J1.4), placa en voladizo fuera del ala, §J10.1 a §J10.5 en la viga, rigidizadores como columna con franja de alma (§J10.8, §J4.4) y torsión de la viga informativa (analogía de flexión de alas, DG9). Nuevo en el núcleo: `local.web_sidesway_buckling` (§J10.4). Sin ejemplo publicado del apoyo completo: se valida con cálculos manuales. La interfaz, la memoria, el modelo de elementos finitos y la curva M-θ van en OpenFEMConex. Pendiente: columna inclinada (F4 de OpenFEMConex), interacción con el corte y el momento de la viga, bloque en el proyecto `.ocnx`.

**Estado F9b (2026-12-07): columna sobre viga HSS (B-1).** `connections/column_on_beam/hss_beam.py` agrega la columna W o HSS soldada directamente a la cara superior de una viga HSS rectangular o cuadrada, o a una placa soldada al tubo: unión en T con la huella de la columna como rama (Ec. K4-6 a K4-8 de la 360-22; la cara, el punzonamiento y la rama con las ecuaciones de la 360-16, que son los modelos de la Tabla C-K1.1 del Comentario, porque la 360-22 sacó la unión T rectangular con carga axial de la Tabla K3.2; paredes con §J10.2/§J10.3), interacción Ec. K4-9, largo eficaz de soldadura de §K5, soldadura de la placa con biseles abocinados en las esquinas, límites de las Tablas K3.2A y K4.2A, distancia al extremo (Ec. K1-7) y la sección de la viga en la unión con torsión (§H3.2). Columna W y redonda como ramas equivalentes (CIDECT DG3). Sin ejemplo publicado: cálculos manuales con las fórmulas de las tablas. Viga HSS redonda y pernos pasantes fuera del alcance.

**Estado F10 (2026-12-22): arriostres en la unión viga-columna.** `connections/bracing/` agrega, solo en el motor, los arriostres verticales con cartela en la esquina de la viga y la columna: uno o dos arriostres a un lado, HSS ranurado y soldado, L o 2L empernados; cartela soldada a la viga y unida a la columna (ala o alma) con placa simple, extendida, ángulos dobles o soldadura; método de la fuerza uniforme con los casos especiales 1 a 3. El extremo del arriostre viene de OpenFEMConex, que lo usará desde aquí. El doble ángulo apernado admite ahora compresión (`beam_bolt_line`). Validado con AISC Design Guide 29, ejemplos 5.1 a 5.7. `seismic.py` agrega el diseño de OCBF y SCBF (AISC 341-22 §F1 y §F2): fuerzas de capacidad, ancho-espesor, esbeltez, sección neta, holguras 2t y 8t, soldaduras de la cartela y unión de la viga. Después se agregaron la cartela empernada al ala de la viga con ángulos dobles (`GussetAngles`) y el HSS con una placa soldada en su ranura y empernada a la cartela (`LapPlate`). La parte sísmica se contrastó con los ejemplos 5.2.4, 5.3.9 y 5.3.10 del Seismic Design Manual y 6.1a de la Design Guide 29. La sección neta de los HSS redondos se refuerza con dos barras, contrastadas con los ejemplos 5.3.7 y 5.3.9 del mismo Manual. Pendiente: caso especial 4, placa de extremo común y bloque en el proyecto `.ocnx`; la interfaz, la memoria y el modelo de elementos finitos van en OpenFEMConex.

**Estado F10b (2026-12-23): arriostres en chevron.** `connections/bracing/chevron.py` agrega, solo en el motor, la V, la V invertida y la X de dos pisos con una cartela para los dos arriostres, soldada a la viga o empernada con ángulos dobles: efecto chevron con tensiones uniformes o concentradas, sección de la cartela entre los arriostres y su borde libre, atiezadores en los extremos de la cartela y la viga como barra con la fuerza desbalanceada. Nuevo en el núcleo: `w_member` (Capítulos E a H para perfiles W). Validado con la DG29 (5.9), el Seismic Design Manual (5.3.4 y 5.3.7), Sabelli y Saxey (2021) y McManus y Puckett (2025). `chevron_seismic.py` agrega el diseño sísmico (OCBF y SCBF de AISC 341-22): los dos análisis de capacidad, la viga con la fuerza desbalanceada y su arriostramiento lateral, contrastado con el Seismic Design Manual (5.3.2 a 5.3.7). Admite también los arriostres de perfil W (F10c), con y sin sismo. Faltan cartelas separadas y la placa de refuerzo del alma.

**Estado F10c (2026-12-23): arriostres de perfil W.** `connections/bracing/wbrace.py` agrega, solo en el motor, el arriostre W con el alma en el plano de la cartela: unión por el alma con dos T o cuatro ángulos, unión por las alas con cuatro ángulos y, si hace falta, placas en el alma, empernadas a la cartela y empernadas o soldadas al arriostre. Validado con la DG29 (5.5) y cálculos a mano; la unión por las alas no tiene ejemplo publicado completo. El diseño sísmico (AISC 341-22 §F1 y §F2) admite los arriostres W, con placas de refuerzo en las alas si van empernados; comprobado con cálculos a mano. La interfaz, la memoria y el modelo de elementos finitos van en OpenFEMConex.

**Estado F10d (2026-12-23): placa embebida en concreto.** `connections/embedded_plate/` agrega, solo en el motor, la viga de acero que llega a un muro o una columna de concreto con una placa simple (convencional o extendida) soldada a una placa embebida con pernos de cabeza (ACI 318-19 Cap. 17): reparto de la tracción con dos momentos y fuerza axial, torsión del grupo, corte hacia el borde y paralelo a él, tolerancia de colocación, refuerzo de anclaje en tracción y en corte, flexión de la placa y del muro o la columna. En el núcleo, `anchors` admite pernos de cabeza soldados. Validado con ACI 349.2R-07, el ejemplo 10 de ACI 355.3R-11 y los ensayos de Smithaniuk (2022). `check_stud_forces` verifica los pernos y el concreto con las fuerzas de un modelo de elementos finitos. Incluye el diseño sísmico de §17.10 (umbral del 20 %, 0,75 en el concreto, perno dúctil, fluencia de la placa simple y fuerzas amplificadas), validado con el ejemplo 12 de ACI 355.3R-11.

**Estado F11 (2026-12-23): nudos de armadura HSS.** `connections/truss/hss_joint.py` y `kernel/hss_truss.py` agregan, solo en el motor, los nudos soldados de tubo a tubo en T, Y, X, K y N, con separación o traslape, cordón rectangular o redondo, momentos en T, Y y X, reparto entre K, Y y X en cada combinación, límites de aplicación y soldaduras (§K5). Validado con la Design Guide 24, 2.ª ed. (ejemplos 3.4, 3.5, 9.1 a 9.5 y 10.1 a 10.4). Corregida la distancia al extremo de la Ec. K1-7 en la columna sobre viga HSS. Faltan los nudos KT y las placas de refuerzo del cordón; la interfaz y el modelo de elementos finitos van en OpenFEMConex.

**Estado F12 (2026-12-23): nudos de armadura con cartela.** `connections/truss/gusset_joint.py` agrega, solo en el motor, los nudos en K, N, KT y T con una cartela unida a un cordón continuo de dos ángulos (soldado o empernado), T o HSS rectangular: fuerzas por equilibrio con las excentricidades, cartela junto al cordón y entre las barras, plano parcial de corte junto a las diagonales comprimidas, unión al cordón, cara del HSS con momento en el plano y sección del cordón. Los arriostres L y 2L ahora pueden ir soldados a la cartela (`Brace.fillets`). Validado por partes con la DG29 (5.9), la DG24 (7.2 y 8.1) y cálculos a mano; no hay un nudo completo publicado. El cordón empalmado en el nudo y los apoyos van en F14; la interfaz y el modelo de elementos finitos van en OpenFEMConex.

**Estado F13 (2026-12-23): viga continua sobre columna.** `connections/beam_on_column/support.py` agrega, solo en el motor, la viga W o armada que pasa sobre una columna W (alma a lo largo o a través de la viga) o HSS (rectangular, cuadrada o redonda): placa superior empernada (VC-1), con rigidizadores (VC-2), unión soldada (VC-3) y extremo de viga (VC-4). La sujeción lateral del apoyo es obligatoria: riostra al ala inferior o rigidizadores de altura completa, con la fuerza y la rigidez del Apéndice 6; sin ella la conexión no cumple. Cargas por equilibrio a partir del corte y el momento de la viga a cada lado, con succión. Validado con la DG24, ejemplo 6.1 (LRFD y ASD). La interfaz, la memoria y el modelo de elementos finitos van en OpenFEMConex. Segunda parte: viga inclinada hasta 15° (VC-5, `slope` y `from_vertical`). Tercera parte: viga de peralte variable (VC-7) y acartelada (VC-8), `variable_depth.py`. Pendiente: bloque en el proyecto `.ocnx`.

**Estado F14 (2026-12-24): cordón empalmado y apoyos de armadura.** Agrega, solo en el motor, lo que faltaba de los nudos con cartela. `connections/truss/chord_splice.py`: cordón 2L o T cortado en el nudo, con tramos distintos o con pendiente (cumbrera), y placa opcional en las alas; la sección en el corte sigue el método del proyecto NCHRP 12-84 con las resistencias de AISC. `connections/truss/seat.py`: apoyo sobre asiento, fijo o deslizante, en columna, viga o concreto con anclajes; la reacción sale por equilibrio y su excentricidad va al cordón. `connections/truss/column_gusset.py`: cartela contra una columna W, soldada, con placa simple, ángulos o placa de extremo. Validado por partes, sin ejemplo publicado del nudo completo. La interfaz y el modelo de elementos finitos van en OpenFEMConex. Pendiente: comparar con los ejemplos II.C-1 y II.C-2 de los *Design Examples*, y el bloque en el proyecto `.ocnx`. Corrección posterior: la envolvente del asiento con combinaciones solo ASD no cumple si los anclajes tienen carga (antes, «no aplica»).

**Estado F15 (2026-12-30): momento a columnas HSS.** `connections/moment/hss_column.py` agrega, solo en el motor, la viga W unida a una columna HSS cuadrada o rectangular: soldada directa, diafragma externo (franjas de la DG24 o, a elección, la ecuación de CIDECT para tubo hueco), placa pasante y WT, con la placa del alma, la zona de panel y vigas en las dos caras. Validado con la DG24, 2.ª ed. (ejemplos 6.2 a 6.5) y contrastado con dos ensayos. El diafragma interno y los requisitos de marco ordinario (OMF, AISC 341-22 §E1.6) se agregaron después, con cálculo a mano. Faltan las columnas redondas y las rellenas de concreto; la interfaz y el modelo de elementos finitos van en OpenFEMConex.

**Estado F5b (2026-12-10): asientos rigidizados apernados.** `connections/shear/stiffened_seat.py` admite `stiffener="angles"`: el rigidizador de dos ángulos apernados de la Figura 10-11(a) y la Tabla 10-7 del Manual (aplastamiento de las alas salientes, transferencia de corte en los agujeros con el desgarre del perno superior y, en un alma de apoyo, tracción con palanca por la excentricidad 0,8 W, Caso II de la Parte 7). Los asientos rigidizados a un lado del alma de una columna verifican el criterio simplificado de punzonado del Manual (Sputo y Ellifritt). El asiento no rigidizado agrega el desgarre entre filas de pernos con `spacing`. Validado con la Tabla 10-7 (aplastamiento y corte de pernos). Campos nuevos del proyecto: `stiffener` y `beam_bolts`. El plano, el 3D y la ventana todavía dibujan el rigidizador de ángulos como la placa; el modelo de elementos finitos y la curva M-θ de los asientos van en OpenFEMConex.

**Estado F5c (2026-12-13): asientos soldados sobre columnas HSS.** `connections/shear/hss_seat.py` agrega el apoyo en la cara de una columna HSS rectangular o cuadrada (Manual 16.ª ed., pág. 10-97): ancho plano útil B − 3t para el asiento y sus soldaduras, rotura por cortante de la pared en las soldaduras del asiento no rigidizado (ec. 10-5 con cuatro planos), resistencia de la pared bajo el asiento rigidizado con los valores de la tabla 10-15 sin interpolar (fuera de la tabla, no cumple) y reducción proporcional de la soldadura cuando la pared es más delgada que 3,09 D/F_u. Interpretaciones del programa, indicadas en la traza: escala por F_y/50 ksi (nunca hacia arriba) y Q_f de §K1.3 con la compresión (`column_compression`) y el momento (`column_moment`) de la columna. Solo asientos soldados y rigidizador de placa; los apernados, los asientos a ambos lados y las HSS redondas se rechazan. Sin ejemplo resuelto publicado: validado con valores de la tabla 10-15 y sus espesores mínimos. El plano y el 3D de OpenConex todavía dibujan la columna HSS como un perfil I; el modelo de elementos finitos va en OpenFEMConex.

**Estado F5d (2026-12-31): placa, placa pasante y ángulos en columnas HSS.** `connections/shear/hss_face.py` agrega, solo en el motor, la placa simple en la cara de una columna HSS rectangular o cuadrada, la placa pasante y uno o dos ángulos soldados a la cara o a las esquinas del tubo. Validado con la DG24, 2.ª ed. (ejemplos 5.1 a 5.3) y la Tabla 10-12a del Manual. La fuerza axial solo se calcula en las placas. Faltan las columnas redondas y el bloque del proyecto `.ocnx`; la interfaz y el modelo de elementos finitos van en OpenFEMConex.

**Estado F10e (2026-12-31): arriostres a columnas HSS.** `connections/bracing/hss_corner.py` agrega, solo en el motor, la cartela soldada a la cara de una columna HSS cuadrada o rectangular, o pasante, con uno o dos arriostres y la viga unida con placa simple o pasante. La pared se verifica como en los nudos de armadura con cartela (`hss_wall.py`, compartido). Validado con la DG24, 2.ª ed. (ejemplo 8.1). Faltan las columnas redondas y los pórticos SCBF; la interfaz y el modelo de elementos finitos van en OpenFEMConex.

**Estado placa base (2026-11-23): ampliación.** El pedestal se diseña como columna corta (`pedestal`, ACI 318-19: flexocompresión por compatibilidad de deformaciones, axial, corte, cuantías, estribos y esbeltez), rectangular o circular; validado contra ACI E702.2 y el ejemplo circular de StructurePoint (issue #57). La base empotrada Tipo I verifica la soldadura de las placas de cara, la placa embebida (aplastamiento y flexión) y el levantamiento (arrancamiento y extracción); el Tipo II de la DG1 §5.2.2 (cimiento bajo la placa embebida diseñado para carga vertical) se calcula de extremo a extremo en su versión conservadora, con M_VB = 0 y la carga axial por la placa embebida (issue #60). La optimización global (`--optimize global` y **Cálculo > Global**) explora diámetro y número de anclajes además de N, B y tp, con traza y el mismo motor en la CLI y la GUI (issue #62). Formato de proyecto 13.

**Estado F6 (2026-11-12): fase 2, placas de extremo.** `connections/moment/end_plate.py` verifica las placas de extremo de momento de AISC Design Guide 16: las nueve configuraciones enrasadas y extendidas (con o sin rigidizador), líneas de fluencia, rotura de pernos con y sin efecto palanca según el Apéndice B, carga axial como momento equivalente, corte de la extensión, corte en los pernos de compresión, soldaduras del alma y de las alas, y el alma de la columna (§J10). Validadas contra los nueve ejemplos de la Guía con los dos procedimientos de diseño; los dos casos en que la Guía publica un valor distinto del de su diagrama están documentados en `docs/tecnico/07-validacion.md`. Integradas en el proyecto (`type: end_plate`, formato 12), el comando, la memoria, el plano, el 3D y la ventana. Con AISC Design Guide 4 (2ª ed.) se agregaron el lado de la columna (flexión del ala con las Tablas 3.4 y 3.5, placas de continuidad, alma con las Ec. 3.24 a 3.31), el desgarro de los pernos de compresión y la configuración 8ES, validados contra los ejemplos 4E A, 4E B y 8ES. Con AISC Design Guide 13 se agregaron los rigidizadores transversales y las dobles placas para todas las conexiones de momento (área, ancho, espesor, largo, corte, soldaduras, pandeo y soldadura de la doble placa) y la zona de panel en el proyecto (`panel_zone`, `column_V`, `column_P`), validados contra el Ejemplo 6-3. Las conexiones al alma de la columna (`support: web`) siguen el Apéndice D de la DG13 (alas soldadas a placas de conexión o placas de ala apernadas; placas soldadas a las alas de la columna). Pendiente para cerrar la F6: la opción sísmica (AISC 358), que necesita la norma y el Seismic Design Manual para validarla.

**Estado F6 (2026-11-12): fase 1.** `connections/moment/fr_moment.py` verifica las conexiones de momento totalmente restringidas al ala de la columna: placas de ala apernadas (II.B-1), placas de ala soldadas (II.B-2) y alas soldadas con penetración completa (II.B-3), con placa simple en el alma y la columna bajo las fuerzas de ala (§J10). Validadas contra II.B-1 y II.B-2 en LRFD y ASD. Integradas en el proyecto (`moment_connection`, formato 11), el comando `openconex moment`, la memoria, el plano DXF, el modelo 3D, la ventana de la interfaz y el cálculo por lotes. Pendiente para cerrar la F6: placas de extremo de momento (DG4/DG16), conexiones al alma de la columna, rigidizadores y dobles placas de la columna (DG13) con la zona de panel en el proyecto, y la opción sísmica (AISC 358).

**Estado F5 (2026-11-12): cerrada.** Últimos cambios: compresión axial en la placa simple y la placa extendida (§J4.4, K = 1,2, comentarios de II.A-19B); ejemplo y prueba de II.A-19B corregidos a la geometría publicada; corte del alma de la viga sin destaje (II.A-1B, II.A-17B); importación de reacciones de vigas de SAP2000 (`openconex beams`). Resumen: `connections/shear/double_angle.py` verifica el doble ángulo apernado (transferencia de corte en los agujeros de ambos lados, fluencia y rotura por corte de los ángulos, bloque de corte) y está validado contra el AISC Design Example II.A-1A en LRFD y ASD; con `support_weld` los ángulos se sueldan al apoyo (II.A-2A) y con `beam_weld` al alma de la viga (II.A-3); `double_angle_axial.py` agrega la tracción axial (II.A-1B); con `offset` se comprueba la fila de pernos compartida por dos vigas desplazadas (II.A-9). `connections/shear/single_plate.py` verifica la placa simple convencional (centro instantáneo con e = a/2, placa, soldadura 5t_p/8, límites dimensionales y espesor del apoyo), validada contra II.A-17A, y con tracción axial según el Manual Parte 12 (`single_plate_axial.py`, II.A-17B). `connections/shear/coped_beam.py` verifica el extremo de viga destajado (flexión con pandeo local o lateral-torsional, corte y bloque de corte del alma), validado contra II.A-4, II.A-6 y II.A-7. `connections/shear/extended_single_plate.py` verifica la placa simple extendida (II.A-19A), y `extended_single_plate_axial.py` agrega la tracción axial (II.A-19B) con pernos, placa, bloque de corte e interacción; `cope_reinforcement.py` añade la placa doble y el rigidizador longitudinal del destaje (II.A-6 C y D) al cálculo, al proyecto y a la memoria; `connections/shear/end_plate.py` verifica la placa de extremo de corte (II.A-11A); `connections/shear/seated.py` el asiento no rigidizado apernado o soldado (II.A-12A, II.A-13) y `stiffened_seat.py` el asiento rigidizado (II.A-14, II.A-15). `connections/shear/bent_plate.py` verifica la conexión sesgada de doble placa doblada (II.A-10) con reparto A/B por estática, pernos, placa, bloque de corte y soldadura en C; el plano en planta, el 3D de las placas dobladas y la GUI de esta tipología se añadieron en la fase 2. Integración: el bloque `shear_connection` del `.ocnx` (formato 10), `connections/shear/check.py` como interfaz común, el comando `openconex shear`, la memoria HTML/DOCX/PDF, el plano DXF en elevación o planta con lista de materiales y cuadro de soldaduras AWS A2.4, el modelo 3D, la ventana de la interfaz con conversión automática de unidades y el cálculo por lotes. La placa simple con viga destajada está validada contra II.A-18. El ángulo superior de los asientos y la placa de asiento del asiento rigidizado se modelan, se incluyen en la lista de materiales y se comprueban como detalles estándar del Manual (L4×4×1/4 y PL 3/8×W×(W+1), respectivamente). Fuera del alcance de la F5, en la lista de pendientes: validar el reparto de carga de II.A-10 con un FE de contacto y pretensión (mientras tanto, revisar la placa B con `share_b` ≥ 0,66); compresión axial en el doble ángulo, la placa de extremo y los asientos (sin ejemplo publicado con el que validarla; se informa como no verificada); flexión de la viga (diseño del miembro, no de la conexión); reacciones de vigas desde ETABS y en la interfaz; prueba con una exportación real de SAP2000; editor gráfico 2D de la ventana de corte.

## 9. Hoja de ruta

**Estado (2026-10-30):** F0 terminada. F1 (núcleo de verificaciones) implementada en `src/openconex/kernel/`: pernos (§J3), soldaduras (§J2), elementos (§J4), efecto palanca (Manual Parte 9), grupos de pernos y de soldaduras por los métodos elástico y del centro instantáneo, y fuerzas concentradas (§J10). Grupos de pernos excéntricos validados contra la Tabla 7-6 del Manual (ángulos 0° a 60°, s = 3 y 6 in, n = 2 a 12, y C'); y contra las Tablas 7-7 y 7-8 (dos filas verticales con gramil de 3 y 5½ in; ángulos 0°, 30° y 60°; s = 3 y 6 in; n = 1 a 12; ex = 2 a 36 in; y C'): 1 776 valores dentro del 1 %, sin cambios en el cálculo. Grupos de soldaduras validados contra las Tablas 8-4 (ángulos 0°, 45° y 75°) y 8-5 (0° y 60°), k = 0 a 2,0 y a = 0 a 3,0: 496 valores dentro del 0,6 %; y contra las Tablas 8-7 (caja; 0° y 60°), 8-8 (C con la carga hacia el lado abierto; 0° y 60°) y 8-9 (C con la carga del lado del alma; 60°), a = 0 a 3,0: otros 1 760 valores dentro del 0,6 %. Y contra las Tablas 8-6 (caja; 15° y 60°), 8-10 (L con la carga del lado del ala; 0° y 60°) y 8-11 (L con la carga del lado del alma; 60°): otros 1 760 valores dentro del 1 %. En total, 4 016 valores de las Tablas 8-4 a 8-11. El método ICR aplica el coeficiente C1 de la Tabla 8-3 para electrodos distintos de E70.

**F2 (placas base)** implementada en `src/openconex/connections/base_plate/` y `src/openconex/kernel/anchors.py` (ACI 318-19 Cap. 17): compresión, flexión rectangular y triangular, levantamiento, flexión biaxial, corte (fricción, llave de corte, anclajes con flexión), tracción, soldaduras, base débil sísmica y base empotrada, con verificación completa por combinación. Los 20 ejemplos de la DG1 son pruebas de aceptación (369 valores publicados comparados). La presión triangular se aplica a ambos ejes con compresión; el área efectiva queda limitada a compresión concéntrica de perfiles I; el HSS rectangular o cuadrado con momento está validado contra el Ejemplo 2 del Steel Tube Institute (2024) y el HSS circular con momento se rechaza.

**F3 (salidas)** implementada para placas base: archivo de proyecto `.ocnx` (JSON), memoria de cálculo ES/EN en HTML (ecuaciones MathML), DOCX y PDF (Qt WebEngine, extra `pdf`), plano DXF R2013 (planta, elevación, lista de materiales, notas y cajetín) y modelo 3D STEP/STL (OpenCASCADE, extra `3d`), todo desde `openconex baseplate`. La memoria PDF se genera con Qt WebEngine en lugar de WeasyPrint, como estaba previsto.

| Fase | Contenido | Duración (1 desarrollador) |
|---|---|---|
| F0 | Repositorio, CI multiplataforma, licencias, modelos, unidades, catálogo AISC, traza y estructura de las verificaciones | 4 sem |
| F1 | **Núcleo de conexiones:** pernos, grupos de pernos (elástico y centro instantáneo), soldaduras y grupos, elementos J4, acción de palanca, J10 | 8 sem |
| F2 | **Placas base** completas, con opción sísmica | 8 sem |
| F3 | Memoria ES/EN, DXF y visor 3D genéricos (sobre la interfaz común de conexión), con placa base como primer caso | 6 sem |
| F4 | Interfaz: individual y por lotes; importación de Excel, CSV, ETABS y SAP | 7 sem |
| — | **Versión 1.0: placas base completas sobre la plataforma final** | **≈ 33 sem (≈ 8 meses)** |
| F5 | **Corte viga–columna y viga–viga** (Parte 10, destajes) | 8 sem |
| F6 | **Momento viga–columna** (Parte 12, DG4/16, DG13), con AISC 358 como opción sísmica | 10 sem |
| F7 | **Empalmes** de viga y columna | 6 sem |
| F8 | Validación cruzada, manual de verificación, instaladores | 4 sem |
| — | **Versión 2.0: todos los tipos pedidos** | **≈ 61 sem (≈ 14 meses)** |
| Posterior | Arriostramientos, perfiles tubulares (DG24), IFC, API de CSI en vivo, placa flexible por elementos finitos | — |

Con dos desarrolladores (uno en el motor y las conexiones, otro en interfaz, memoria, DXF y 3D) la versión 2.0 baja a unos 9–10 meses.

**Por qué el núcleo va primero:** las placas base usan pernos, soldaduras y elementos que después reutilizan todas las demás conexiones. Programarlo bien una vez acelera F5–F7.

## 10. Validación
- Ejemplos resueltos de AISC (Companion to the Manual, ejemplos de diseño v16), DG1, DG4/DG16 y DG13 como pruebas automáticas, usando solo datos numéricos.
- Tablas del Manual (pernos con excentricidad, Tabla 7-6 a 7-14; soldaduras, Tabla 8-4 a 8-11; Parte 10) recalculadas y comparadas, con tolerancia ≤ 1 %.
- Invariancia de unidades.
- Comparación con RAM Connection, RISAConnection o SkyCiv en 20 casos por tipo.
- Pruebas de regresión en CI y [manual de verificación ES/EN](verificacion/README.md), con la matriz `verificacion/casos.csv` para la comparación cruzada.

## 11. Riesgos

| Riesgo | Mitigación |
|---|---|
| El alcance crece demasiado | Versión 1.0 solo con placas base sobre la plataforma completa; cada familia de conexiones es una versión aparte |
| Centro instantáneo de rotación (grupos de pernos y soldaduras) | Algoritmo iterativo validado contra las tablas del Manual |
| Variedad de tipologías y reglas de detallado | Interfaz común de conexión y reglas de detallado declarativas |
| Precalificadas sísmicas (AISC 358) | Opción en F6, con límites de precalificación verificados explícitamente |
| Licencia de Osdag ambigua | Consultar al equipo; distribuir como GPL-3.0-only si se incorpora su código |
| Portar el 3D de pythonOCC a OCP | API casi idéntica; empezar por las piezas sencillas |
| AISC Shapes Database y ejemplos del Manual | **Decisión:** el catálogo se incluye como SQL de texto (`data/shapes/aisc_v16.sql`, generado con `tools/build_shapes_db.py`) con aviso de atribución (`NOTICE.md`) y fuera de la GPL. Pedir permiso a AISC; si lo niega, se retira y se genera en la instalación. En las pruebas, solo datos numéricos |
| Compatibilidad del DXF y firma de instaladores | Ver versión 1.2 del plan |

## 12. Próximos pasos
1. **Reservar la identidad:**
   - ~~Crear el repositorio en GitHub~~ (hecho: `marcel1983/openconex`); opcionalmente crear la organización `openconex` y transferirlo.
   - Registrar `openconex.org` (y opcionalmente `.com`).
   - Publicar un paquete mínimo `openconex` 0.0.1 en PyPI para reservar el nombre.
   - Buscar la marca en EUIPO, WIPO, USPTO y la oficina nacional.
2. F0: estructura `openconex/`, `LICENSE`, encabezados SPDX, CI, `units.py`, modelos y catálogo de perfiles.
3. Escribir al equipo de Osdag sobre la licencia y el uso del código 3D.
4. Transcribir los ejemplos de AISC y DG1 como pruebas antes de implementar el núcleo.
