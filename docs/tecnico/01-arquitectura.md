# 1. Arquitectura

El cálculo está separado de la entrada, las salidas y la interfaz. Cada capa usa solo las de abajo:

```
cli.py ─────────────► io/ (proyecto, importación) ─► connections/ ─► kernel/ ─► core/
   │                                                     ▲              ▲
   └──► report/  drawing/  geometry3d/ ──────────────────┘              │
                                                    units.py, i18n/ ────┘
```

## Paquetes (`src/openconex/`)

| Paquete | Contenido |
|---|---|
| `units.py` | Magnitudes (`Kind`), sistemas de unidades (`UnitSystem`, `PRESETS`), conversión con pint, lectura de fracciones (`3/4 in`) y formato. |
| `core/` | Datos sin cálculo: `checks.py` (`CheckResult`, `TraceStep`, `Status`), `materials.py` (aceros, pernos, electrodos), `bolting.py` (Tablas J3.1, J3.3, J3.4 y 14-2), `model.py` (perfiles I, HSS, pernos, soldaduras), `loads.py` (casos, combinaciones, ASCE 7-22), `shapes.py` (base de datos AISC en SQLite; `ShapeDatabase` se puede compartir entre hilos porque cada consulta se hace bajo un candado, y `aisc_shapes()` devuelve una única instancia). |
| `kernel/` | Verificaciones reutilizables por cualquier conexión: `bolts` (§J3), `welds` (§J2), `elements` (§J4), `prying` (Manual Parte 9), `bolt_group` y `weld_group` (método elástico y centro instantáneo), `local` (§J10, con el pandeo lateral del alma de §J10.4), `hss` (paredes de HSS, Cap. K), `hss_section` (propiedades y resistencias de sección de HSS) y `hss_flange` (bridas de HSS de la DG24 §7.3 y tracciones de pernos en dos ejes), `bolt_normal` (tracción de filas de pernos con eje neutro elástico o pivote), `yield_line` (placa con atiezadores), `anchors` (ACI 318-19 Cap. 17), `design` (`Calc`, φ/Ω). |
| `connections/base_plate/` | Placa base: `plate` (modelos de presiones de la DG1), `transfer` (corte, llave, soldaduras), `seismic` (DG1 Cap. 5 y 6), `pedestal` (pedestal como columna corta, ACI 318-19), `interference` (revisor en planta), `check` (verificación completa por combinación), `optimize` (optimización local y global compartida por la CLI y la GUI). |
| `connections/shear/` | Conexiones de corte de extremo de viga: una biblioteca por tipo (`double_angle`, `double_angle_axial`, `single_plate`, `single_plate_axial`, `extended_single_plate`, `end_plate`, `seated`, `stiffened_seat`, `coped_beam`) y `check` (`ShearConnection`, `check_shear_connection`, `check_shear_envelope`), la interfaz común que usan el proyecto, el comando, la memoria y la interfaz gráfica. |
| `connections/moment/` | Conexiones de momento (F6): `fr_moment` (placas de ala apernadas o soldadas y alas soldadas, placa del alma y columna bajo las fuerzas de ala; `check_moment_connection`, `check_moment_envelope`) y `end_plate` (placas de extremo de AISC Design Guides 16 y 4: líneas de fluencia, pernos con efecto palanca, demás estados límite y lado de la columna con placas de continuidad), `column_stiffening` (rigidizadores transversales y dobles placas, AISC Design Guide 13) `panel_zone` (zona de panel con la doble placa, §J10.6) y `seismic` (opción sísmica AISC 358-22: RBS, WUF-W, BFP, BUEEP y BSEEP; `seismic_checks` se agrega una vez a `check_moment_envelope` con la combinación `AISC 358`). |
| `connections/splice/` | Empalmes (F7): `splice` (`BeamSplice`, `ColumnSplice`, `check_beam_splice`, `check_column_splice`, `check_splice_envelope`): cubreplacas de ala y del alma, rellenos (§J5.2) y aplastamiento de extremos fresados (§J7); `welded` (`WeldedBeamSplice`, `WeldedColumnSplice`, `check_welded_beam_splice`, `check_welded_column_splice`, `check_welded_splice_envelope`): empalmes CJP, PJP, con cubreplacas soldadas y con placa de tope, en el proyecto con `splice.joint` (`io/splice_project.py` arma el modelo apernado o soldado y `report/splice.py` elige el cálculo); `angle` (`AngleSplice`, `check_angle_splice`, `check_angle_splice_envelope`): empalmes apernados de angulares L y 2L (seis configuraciones), en el proyecto con `angle_splice` (`io/angle_splice_project.py`, `report/angle_splice.py`, `drawing/angle_splice.py`, `geometry3d/angle_splice.py`, `gui/angle_splice.py`); `hss` (`HSSSplice`, `check_hss_splice`, `check_hss_splice_envelope`): empalmes de HSS redondos y rectangulares (bridas, soldadura directa, placa intermedia, placa pasante y cubreplacas laterales con pernos pasantes o ciegos), en el proyecto con `hss_splice` (`io/hss_splice_project.py`, `report/hss_splice.py`, `drawing/hss_splice.py`, `geometry3d/hss_splice.py`, `gui/hss_splice.py`). |
| `connections/truss/` | Apoyo apernado de armadura en columna HSS o W (F8; `WColumnSide`: placa de armadura al ala): `support` (`TrussSupport`, `check_truss_support`, `check_truss_support_envelope`, `detailing_checks`): fuerzas por barra reducidas al plano de pernos, pernos con eje neutro elástico, placas con líneas de fluencia entre atiezadores, paredes de la HSS (Cap. K), atiezadores y soldaduras de las barras; solo en el motor. |
| `connections/bracing/` | Arriostres verticales con cartela en la unión viga-columna (F10): `brace` (extremo del arriostre HSS, con o sin placa empernada, L o 2L, sección de Whitmore, refuerzo de la sección neta, geometría de la cartela), `ufm` (método de la fuerza uniforme y casos especiales 1 a 3), `seismic` (OCBF y SCBF de AISC 341-22: `SeismicFrame`, `capacity_forces`, `check_seismic_bracing`, `seismic_detailing`) y `corner` (`BeamColumnBrace`, `check_bracing`, `check_bracing_envelope`, `detailing_checks`: bordes de la cartela, viga, columna al ala o al alma y la unión de la viga con las conexiones de corte o de momento); solo en el motor. |
| `connections/column_on_beam/` | Columna W o HSS apoyada sobre una viga W (F9): `support` (`ColumnOnBeam`, `check_column_on_beam`, `check_column_on_beam_envelope`, `detailing_checks`): placa base apernada al ala (A-1), con rigidizadores de apoyo (A-2), columna soldada al ala (A-3) y viga entre dos columnas (A-4); soldadura de la columna, pernos con palanca en placa y ala, §J10 en el alma, rigidizadores y torsión informativa de la viga; `hss_beam` (`ColumnOnHSSBeam`, `check_column_on_hss_beam`): la columna sobre una viga HSS rectangular (B-1, Cap. K); solo en el motor. |
| `io/` | `project` (archivo `.ocnx` con pydantic; `Project` valida por pasos: casos, combinaciones, el único bloque de conexión y la validación de esa familia, `_validate_<familia>`; `require_<familia>()` devuelve el bloque o da `ValueError` si el proyecto tiene otro), `migrations` (actualiza archivos de versiones anteriores del formato antes de validarlos), `shear_project` (bloque `shear_connection` y su conversión a `ShearConnection`), `moment_project` y `splice_project` (bloques `moment_connection` y `splice`), `csi` (tablas de SAP2000/ETABS), `csi_projects` (proyectos de placa base a partir de la importación), `csi_beams` y `csi_shear_projects` (extremos de viga de SAP2000 y proyectos de conexión de corte). |
| `report/` | `builder` (estructura de la memoria de placa base; `build_report` elige la memoria de la familia del proyecto con `families.family_of`), `shear` (memoria de una conexión de corte), `figures` (planta/elevación desde DXF e isométrico desde 3D), `html` (Jinja2 + MathML), `docx` (python-docx), `pdf` (Qt WebEngine). La memoria consume `Report.figures`; cada futuro tipo de conexión debe aportar sus figuras desde su propio dibujo/modelo. |
| `drawing/` | Plano DXF (ezdxf) y vistas independientes para las figuras de la memoria; `shear` dibuja la elevación de las conexiones de corte desde `shear_layout`, que también usa el modelo 3D. |
| `geometry3d/` | Sólidos OpenCASCADE, exportación STEP/STL y vista isométrica con líneas ocultas. |
| `i18n/` | Textos de la memoria y los planos en `es.toml` y `en.toml`, y la ayuda de la interfaz en `help.es.toml`. |
| `help.py`, `help_base.py`, `help_core.py` | Ayuda de la interfaz: `help_core` lee `i18n/help.es.toml` (`help_catalog`, `help_items`, `render_page`); `help` y `help_base` exponen las entradas de corte y de placa base (`HELP_ITEMS`, `help_text` para los tooltips) y generan las referencias de `docs/usuario/10` y `11` (`tools/render_help.py`). |
| `gui/` | Interfaz PySide6: `app` (ventana principal: ribbon, abrir y guardar, galería, ventanas de las otras familias, lote y arranque), `base_plate` (`BasePlateEditor`: formulario, editor en planta, unidades, bibliotecas, importación de apoyos, cálculo, optimización y salidas de la placa base, que `MainWindow` hereda), `shear`, `moment` y `splice` (ventanas de corte, de momento y de empalmes), `start` (galería de inicio) y diálogos. `ribbon` (`Ribbon`, `RibbonPage`, `RibbonGroup` y `RibbonButton`: barra de pestañas instalada con `setMenuWidget` en lugar de la barra de menús; los botones muestran las mismas `QAction` de la ventana, que se registran en ella para que los atajos funcionen con la pestaña oculta o el ribbon plegado; `add_result_views` y `add_view_page` arman los grupos *Ver resultados* y la pestaña *Vista 3D* con las `view_actions` de `Viewer3D`) e `icons` (iconos SVG propios de 24 × 24 en dos colores, el contorno toma el color del texto de la paleta y se dibujan con `QSvgRenderer`, sin plugins de imagen). `connection_window.ConnectionWindow` es la base de las ventanas de corte, momento y empalme: ribbon (las subclases cambian `_new_actions` y `_help_entries`), abrir y guardar, cálculo y memoria por el registro de familias, pestañas de resultados, exportaciones, grupo *Proyecto* (datos, idioma, unidades y métodos) y conversión del formulario al cambiar de unidades. Cada ventana define `family_key`, `template` y `noun` y arma su formulario en `_build_body`; implementa `_fill`, `project_from_form` y `_unit_fields` (cada campo de cantidad con su magnitud). `session` reúne lo común a las tres ventanas: `ProjectSessionMixin` (cambios sin guardar con el marcador `[*]` del título y la pregunta *Guardar / Descartar / Cancelar* al cerrar, abrir o crear; arrastrar y soltar; geometría de la ventana) y las preferencias en `QSettings` (INI de usuario: proyectos recientes, última carpeta y preset de unidades). Las preferencias nunca entran en el proyecto. `watch_changes` conecta las señales de los widgets editables del formulario; lo que cambia el proyecto sin pasar por un widget con señal (arrastre en el lienzo, bibliotecas, combos dentro de las tablas) llama a `_mark_modified` explícitamente. Las pruebas aíslan `QSettings` en una carpeta temporal y responden «Descartar» (`tests/conftest.py`). |
| `families.py` | Registro de familias de conexiones (`FAMILIES`, `family_of`): para cada bloque del proyecto, su comando, memoria, plano, piezas 3D, etiqueta del lote y ventana. El comando, `build_report`, el lote, las exportaciones y la interfaz pasan por él ([agregar una familia](13-agregar-familia.md)). |
| `cli.py` | Comando `openconex`. `baseplate`, `shear`, `moment` y `splice` comparten `_load` y `_write_outputs`. |
| `data/shapes/` | `aisc_v16.sql`, base de datos de perfiles en SQL (no GPL; ver `NOTICE.md`). |

## Flujo de un cálculo (`openconex baseplate`)

1. `io.project.load_project` lee el `.ocnx` y lo valida con pydantic: tipos, campos obligatorios, nombres de casos únicos, combinaciones que citan casos existentes.
2. `Project.base_plate_model()` convierte cada cantidad a unidades internas (N, mm, MPa) y arma el `BasePlate`; `Project.case_forces()` arma las `Forces` de cada caso.
3. `Project.load_combinations()` genera las combinaciones ASCE 7-22 y agrega las propias.
4. `check_envelope` combina las fuerzas de cada combinación (`core.loads.combine`) y llama a `check_base_plate`, que devuelve una lista de `CheckResult`.
5. `report.builder` elige, para cada tipo de verificación, el resultado con mayor relación (`governing`) y arma la memoria.
6. `report.html`, `report.docx`, `drawing` y `geometry3d` escriben las salidas.

## Flujo de una conexión de momento (`openconex moment`)

Igual que el de corte: `io/moment_project.py` valida y convierte `moment_connection` en un `MomentConnection`, `check_moment_envelope` combina `V2` y `M3` (y `P`, que solo usa la placa de extremo) de cada combinación, `report/moment.py` arma la memoria y `drawing/moment.py` y `geometry3d/moment.py` el plano y el modelo. La ventana es `gui/moment.py`.

## Flujo de un empalme (`openconex splice`)

`io/splice_project.py` valida y convierte `splice` en un `BeamSplice` o un `ColumnSplice`, `check_splice_envelope` combina `P`, `V2`, `M3` y (en columnas) `V3` y `M2` de cada combinación, `report/splice.py` arma la memoria y `drawing/splice.py` (`splice_layout`, compartido con `geometry3d/splice.py`) el plano y el modelo. La ventana es `gui/splice.py`.

## Flujo de una conexión de corte (`openconex shear`)

1. `load_project` valida el bloque `shear_connection`: los campos que necesita cada tipo (`io.shear_project.REQUIRED`), materiales y pernos conocidos, y casos con solo `V` y `P`.
2. `Project.shear_model()` arma un `ShearConnection`: el elemento de la biblioteca (`DoubleAngle`, `SinglePlate`…), la viga y el apoyo como `IShape`, el destaje (`CopedBeam`) y los datos para la tracción.
3. `check_shear_envelope` combina las fuerzas de cada combinación y llama a `check_shear_connection`. Con `P` < 0 (tracción) usa la variante axial de la placa simple o del doble ángulo; la compresión, o la tracción en otro tipo, devuelven un resultado `shear_connection.*` que no cumple. Si hay destaje, agrega las verificaciones de `coped_beam`.
4. `report.shear.build_shear_report` arma la memoria con el mismo `Report` que la placa base; `drawing.shear` y `geometry3d.shear` escriben el plano y el modelo.

## Flujo del visor 3D (`gui.viewer3d`)

1. Cada ventana conecta todos los campos de su formulario (`session.watch_changes`) a `Viewer3D.schedule_update`, que reinicia un temporizador de 300 ms (`AUTO_DELAY_MS`).
2. Al vencer, si la pestaña está visible, `update_model` lee el proyecto del formulario en el hilo de la interfaz (`snapshot`: `project_from_form` en corte, momento y empalmes, `_viewer_project` en placa base, sin diálogos). Si la pestaña está oculta, el modelo queda pendiente y se genera al mostrarla.
3. La clave de caché es el JSON del proyecto sin casos, combinaciones ni generador. Si coincide con el modelo en pantalla no se hace nada; si está entre los ocho últimos (`CACHE_SIZE`), se muestra al instante.
4. Si no, un único `_MeshWorker` en `QThreadPool` llama a `parts_3d` y a `geometry3d.mesh.tessellate_parts(max_edge=None, edges=True)`: triángulos de OpenCASCADE (deflexión 0,35 mm y 0,3 rad) y aristas vivas (`feature_edges`, ángulo entre caras > 35°). Los cambios que llegan mientras trabaja se agrupan en una sola actualización posterior, que vuelve a leer el formulario.
5. El canvas OpenGL dibuja esos triángulos con z-buffer y, en una segunda pasada, las aristas (`GL_LINES`, con `glPolygonOffset` en las caras). El canvas `QPainter` de respaldo recibe la malla subdividida a 40 mm (`subdivide_meshes`) que necesita el algoritmo del pintor; las normales se calculan una vez por modelo, no en cada cuadro.
6. Las conexiones de corte (eje y vertical) se giran con `geometry3d.mesh.y_up_to_z_up`, (x, y, z) → (x, −z, y), una rotación sin reflexión; las vistas estándar se reflejan en el giro (`180° − yaw`) para mirar desde el lado de la placa. Los desplazamientos de **Separar** (`EXPLODE_BY_TYPE`) están en los ejes del modelo y se aplican antes del giro.
7. La lista de piezas conserva las ocultas y la seleccionada; la cámara solo se reencuadra si el modelo nuevo no cabe en la vista o es mucho más pequeño (`geometry3d.mesh.keeps_framing`).

Las miniaturas de la galería (`render_parts`) siguen usando el canvas `QPainter` con su propia convención de ejes.

## Flujo de una importación (`openconex supports`)

1. `io.csi.read_tables` lee cada hoja del Excel como tabla (título, campos, unidades, filas).
2. `io.csi.import_supports` arma los `Support`: nodo, coordenadas, columna y fuerzas por caso de salida, en los ejes locales de la columna.
3. `io.csi_projects.base_plate_projects` copia la plantilla, pone la columna y las cargas, y agrupa por nodo o por sección.

`openconex beams` sigue el mismo flujo para las conexiones de corte: `io.csi_beams.import_beam_ends` lee los extremos de viga articulados, su apoyo y sus fuerzas de `Element Forces - Frames`, e `io.csi_shear_projects.shear_projects` crea los proyectos desde una plantilla de corte.

## Dependencias

Todas son compatibles con GPL-3.0 (lo comprueba `tools/check_licenses.py` en la integración continua): pint, pydantic, Jinja2, latex2mathml, python-docx, ezdxf y openpyxl; opcionales PySide6 (PDF) y cadquery-ocp-novtk (3D).
