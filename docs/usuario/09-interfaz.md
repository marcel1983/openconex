# 9. Interfaz gráfica

> **Estado: edición completa, geometría, visor 3D, importación y cálculo por lotes (F4.1).** La interfaz permite editar todos los bloques de una placa base: expuesta, base débil, base empotrada Tipo I, llave de corte, refuerzo de anclaje, opciones avanzadas y combinaciones. También incluye un editor gráfico de planta y elevación, un visor 3D interactivo, importa apoyos de SAP2000/ETABS o de una tabla Excel/CSV, crea un proyecto por apoyo o por sección de columna, calcula una carpeta completa con sus reportes y exporta el resumen del lote a Excel.

## Instalación

La interfaz usa PySide6; el visor 3D usa OpenCASCADE:

```bash
pip install -e ".[gui,3d]"
```

Sin el extra `3d`, el resto de la interfaz funciona y la pestaña 3D muestra un aviso.

## Abrir

```bash
openconex-gui
```

o directamente con un proyecto:

```bash
openconex-gui examples/base_plate_dg1_4_7_11.ocnx
```

## Pantalla de inicio

Al abrir OpenConex sin un proyecto, aparece una galería visual:

- **Placa base**: expuesta, empotrada Tipo I o base débil sísmica.
- **Corte viga-columna**: doble ángulo, placa simple, placa extendida, placa de extremo, asiento, asiento rigidizado o placa doblada en esviaje.
- **Corte viga-viga**: los mismos tipos, con la viga de apoyo en lugar de la columna.
- **Empalmes**: empalme de viga o de columna con cubreplacas apernadas, empalme de un angular (L) o de un doble angular (2L) y empalme de HSS redondo o rectangular.
- **Apoyos de armadura**: armadura apernada a una placa soldada a una columna HSS, o directamente al ala de una columna W.
- **Columna sobre viga**: columna apernada o soldada sobre una viga W, viga W entre dos columnas, o columna sobre una viga HSS.
- **Momento viga-columna**: se muestra como *Próximamente* (las conexiones de momento se crean con **Conexiones > Momento** en el ribbon).

Cada tarjeta tiene una imagen y una descripción. Las tarjetas de **placa base** y de **corte** —salvo **placa doblada en esviaje**— usan una ilustración 3D generada con el mismo motor de dibujo del visor: **placa simple**, **placa extendida**, **doble ángulo**, **placa de extremo**, **asiento** y **asiento rigidizado**. Las ilustraciones de corte separan la viga del apoyo para que se vea la placa, el asiento o los ángulos. Las tarjetas de **corte viga-columna** añaden una columna corta de contexto; las de **corte viga-viga** muestran el alma del apoyo. **Placa doblada en esviaje** mantiene el isométrico SVG porque el modelo 3D actual no representa con claridad el apoyo en esviaje. Las tarjetas de las familias disponibles también muestran una ilustración 3D representativa. Al elegir una tarjeta, se abre el editor correspondiente con un proyecto inicial válido y valores habituales.

La comparación entre los isométricos SVG y las ilustraciones 3D está en `docs/verificacion/miniaturas/comparacion.html`. **Inicio > Nueva** (`Ctrl+N`) o **Conexiones > Galería** vuelve a abrir la galería; **Conexiones > Placa base** la abre directamente en los tipos de placa base; **Abrir proyecto** carga un `.ocnx` existente. Debajo de las familias, **Proyectos recientes** muestra los cinco últimos proyectos abiertos o guardados; un clic los abre.

## Ribbon

Los comandos están en un **ribbon** de pestañas, como en las aplicaciones de oficina. Cada pestaña agrupa botones por tarea; los de uso diario están repetidos en **Inicio**.

| Pestaña | Grupos y botones |
|---|---|
| **Inicio** | *Proyecto*: Nueva (`Ctrl+N`), Abrir (`Ctrl+O`), Recientes, Guardar (`Ctrl+S`), Guardar como, Salir. *Importar*: SAP2000 / ETABS, Excel / CSV. *Calcular*: Calcular (`F5`), Optimizar N, B, tp, Optimización global, Calcular lote. *Memoria*: PDF, Word, HTML. |
| **Conexiones** | *Nueva conexión*: Galería. *Familias*: Placa base (abre la galería en los tipos de placa base), Corte, Momento, Empalme, Empalme de angulares, Empalme de HSS, Apoyo de armadura, Columna sobre viga. *Bibliotecas*: Secciones, Materiales. |
| **Cálculo** | *Ejecutar*: Calcular (`F5`), Lote. *Optimizar*: N, B, tp y Global (solo placa expuesta). *Ver resultados*: lleva al frente las pestañas Resumen, Verificaciones, Figuras, Geometría y 3D. |
| **Vista 3D** | *Modelo*: Actualizar, Ajustar vista. *Vistas*: Iso, Frente, Planta, Lado. *Opciones*: Separar, Corte, Transparente, Automático. Cada botón lleva al frente la pestaña 3D. |
| **Exportar** | *Memoria de cálculo*: PDF, Word, HTML. *Planos y modelos*: Plano DXF, STEP, STL. Se activan después de calcular. |
| **Configuración** | *Sistema de unidades*: SI (kN, m), SI (N, mm), MKS (tf, m), US (kip, in). *Unidades por magnitud*: Por magnitud. |
| **Ayuda** | Guía rápida (`F1`), Referencia de campos, Comandos del ribbon, Verificaciones, Acerca de. |

- `Ctrl+F1` o un doble clic en una pestaña pliega el ribbon a la fila de pestañas para dejar más espacio al formulario; un clic en una pestaña lo vuelve a abrir.
- Los atajos funcionan aunque su pestaña no esté visible o el ribbon esté plegado.
- Cada botón tiene el mismo tooltip que su comando (qué es, cómo se usa y efecto en el cálculo).
- Las ventanas de corte, momento y empalme tienen el mismo ribbon, sin los comandos que no les corresponden (importar, optimizar, lote y unidades por magnitud son de la placa base).

## Cambios sin guardar, recientes y preferencias

- **Cambios sin guardar.** Al editar un campo, una tabla, la geometría en el lienzo o al crear una sección o un material, el título de la ventana muestra `*`. Al cerrar la ventana, abrir otro proyecto del mismo tipo o crear uno nuevo, OpenConex pregunta **Guardar / Descartar / Cancelar**. **Cancelar** deja la ventana como estaba. Si no hay cambios, no pregunta.
- **Inicio > Recientes** lista los ocho últimos proyectos abiertos o guardados en cualquiera de las tres ventanas; los archivos que ya no existen no aparecen. **Borrar la lista** la vacía. En la ventana principal, un proyecto de corte o de momento se abre en su propia ventana.
- **Carpetas.** Los diálogos de abrir, guardar y exportar empiezan en la carpeta del proyecto actual o en la última usada.
- **Unidades.** La ventana principal recuerda el último preset elegido en **Configuración** y lo usa al abrirse. Al abrir un proyecto mandan las unidades del proyecto.
- **Tamaño y posición** de cada ventana se recuerdan al cerrarla.

Estas preferencias se guardan en un archivo `OpenConex.ini` de la carpeta de configuración del usuario (en Windows, `%APPDATA%\OpenConex`); no forman parte del proyecto ni cambian los resultados.

## Arrastrar y soltar

- Un `.ocnx` soltado sobre cualquier ventana se abre como con **Inicio > Abrir**.
- En la ventana principal, con un proyecto abierto como plantilla:
  - un `.xlsx` exportado por SAP2000/ETABS (hojas que empiezan con `TABLE:`) abre **Importar SAP2000 / ETABS**;
  - cualquier otro `.xlsx` o un `.csv` abre **Importar Excel / CSV**.

  El diálogo se abre con el archivo y, como salida, la carpeta del archivo; ambos se pueden cambiar antes de importar.

## Flujo de trabajo

1. Elegir una tarjeta en la **pantalla de inicio** o **Inicio > Abrir** para cargar un `.ocnx`.
2. Elegir el **tipo de conexión**:
   - **Placa base expuesta**, con sus dimensiones, anclajes y bloques opcionales.
   - **Base empotrada Tipo I**, con el empotramiento, el pedestal, las placas de cara (y su soldadura opcional), la placa embebida y el refuerzo horizontal.
   - **Base empotrada Tipo II (cimiento con carga vertical)**, con los mismos campos que el Tipo I salvo las placas de cara, que se desactivan; la placa embebida es obligatoria.
3. Elegir la **columna** en el desplegable. El campo es editable: se puede escribir una etiqueta AISC (`W12X96`) y el autocompletado filtra el catálogo.
4. Elegir los materiales en los desplegables:
   - **Grado de columna** y **Acero de la placa**: aceros de AISC o materiales propios del proyecto.
   - **Grado de anclaje**: grados de pernos y barras de anclaje de AISC 360-22.
5. Editar las dimensiones y los datos del concreto. Cada valor muestra su unidad a la derecha; las unidades se cambian desde **Unidades**.
6. Completar, si hace falta:
   - **Opciones de cálculo**;
   - **Llave de corte**;
   - **Refuerzo de anclaje**;
   - **Base débil sísmica**;
   - **Barras del pedestal**;
   - **Diseño del pedestal como columna (ACI 318-19)**: forma, altura, acero y estribos.
7. Añadir, modificar o eliminar casos de carga en la tabla.
8. Revisar **Combinaciones**: métodos LRFD/ASD, generación ASCE 7-22, `SDS`, `ρ` y `Ω0`.
9. Pulsar **Calcular** o `F5`.
10. Revisar:
    - la pestaña **Resumen**, con demanda, capacidad, relación y estado;
    - la pestaña **Verificaciones**, con la traza y la cláusula;
    - la pestaña **Figuras**, con planta, elevación e isométrico.
11. **Inicio > Guardar** o **Guardar como** para conservar los cambios.
12. **Exportar** para generar HTML, DOCX, PDF, DXF, STEP o STL.

El botón **Optimizar** reduce N, B y tp con el mismo criterio que `openconex baseplate --optimize`. **Cálculo > Global** (o **Inicio > Optimización global**) usa el mismo motor que `openconex baseplate --optimize global`: prueba diámetros y número de anclajes, muestra la traza de la búsqueda (disposición, N, B, tp, peso, ratio y verificación que gobierna) y aplica la mejor solución al pulsar **Aplicar**. Ambos se desactivan en las bases empotradas.

## Geometría

La pestaña **Geometría** muestra la planta y la elevación de la placa y permite cambiar las dimensiones arrastrando:

- los **bordes de la placa** para ajustar `N` y `B`;
- los **anclajes exteriores** para ajustar `f` y la separación entre barras;
- los **bordes del pedestal**, si está definido, para ajustar `pedestal_N` y `pedestal_B`;
- en elevación, los hitos de **espesor de placa**, **mortero** y **empotramiento `hef`**.

Los cambios se reflejan inmediatamente en el formulario y en las etiquetas de unidad. **Deshacer** (`Ctrl+Z`) y **Rehacer** (`Ctrl+Y`) revierten los cambios gráficos. Los controles impiden reducir la placa por debajo de la columna, cruzar los anclajes o dejar espesores no positivos; la validación completa se ejecuta al calcular o guardar.

La columna se elige en el desplegable **Columna**; su huella en planta se actualiza con la sección seleccionada.

## Visor 3D

La pestaña **3D** muestra el modelo de sólidos generado con OpenCASCADE. Los botones de cámara y de actualización están en la pestaña **Vista 3D** del ribbon:

- **Arrastrar** con el botón izquierdo para girar.
- **Rueda** para acercar o alejar.
- **Arrastrar con el botón central o derecho** para desplazar la vista.
- **Doble clic** o **Ajustar vista** para volver a la vista isométrica.
- **Iso**, **Frente**, **Planta** y **Lado** colocan la cámara en una vista estándar.
- **Separar**, en las conexiones de corte, separa la viga del apoyo para ver la placa, los ángulos o el asiento. Es solo una vista de inspección: no modifica el proyecto ni la exportación.
- **Corte** corta el modelo con un plano para ver el interior de la conexión. Al activarlo aparecen en la barra del visor el eje del plano (X, Y o Z vertical), un deslizador para moverlo de un extremo al otro del modelo e **Invertir**, que muestra el otro lado. La cámara conserva el encuadre del modelo completo mientras se mueve el plano. El corte queda abierto (sin tapa) y solo afecta a la vista: no cambia el proyecto, la exportación STEP o STL ni las figuras de la memoria.
- **Transparente** dibuja translúcidas todas las piezas menos la seleccionada en la lista **Piezas**, que queda opaca: sirve para ver pernos, rigidizadores o placas detrás de otras piezas.
- La lista **Piezas** permite ocultar o mostrar cada sólido y resaltar una pieza al seleccionarla. Las piezas ocultas y la seleccionada se conservan cuando el modelo se actualiza.
- **Automático** (marcado por defecto) regenera el modelo poco después de cada cambio del formulario; **Actualizar** lo regenera en el momento aunque nada haya cambiado.

### Actualización automática

El 3D sigue al formulario, no al último cálculo: al cambiar un espesor, un perfil, el número de pernos o el tipo de conexión, el modelo se regenera unos 0,3 s después del último cambio, sin pulsar **Calcular** ni **Actualizar**. Funciona igual en las ventanas de placa base, corte y momento.

- El modelo se genera en segundo plano; el anterior sigue en pantalla hasta que el nuevo está listo, así que no hay parpadeo.
- Si se escribe varias veces seguidas, se genera un solo modelo con el último valor. Mientras se genera, los cambios nuevos se agrupan en una única actualización posterior.
- Los últimos ocho modelos quedan en memoria: deshacer un cambio muestra el modelo anterior al instante (la barra indica «desde la caché»). Los cambios de cargas y combinaciones no regeneran el 3D.
- Si el formulario tiene un dato no válido, el 3D conserva el último modelo correcto y la barra de la pestaña indica qué dato falta o está mal.
- Si la pestaña 3D no está a la vista, el modelo se regenera al abrirla. La cámara (giro, zoom y desplazamiento) se mantiene; solo se reencuadra si el modelo nuevo ya no cabe en la vista o se vuelve mucho más pequeño.

### Representación

El visor usa OpenGL con búfer de profundidad: las caras posteriores quedan ocultas por píxel, sin los dientes de sierra que aparecían cuando el ala de una viga tapaba un ángulo. El render se hace en un búfer con antialiasing y se compone sobre la ventana. Las aristas vivas de cada sólido se dibujan como líneas oscuras, de modo que se distinguen las piezas que se tocan (un ángulo sobre el alma, una tuerca sobre la arandela) y las alas de un ángulo; no se dibuja la triangulación ni las facetas de los cilindros. Los elementos de la conexión se resaltan en naranja y la placa base también; la viga, el apoyo y la columna quedan en gris azulado.

Las conexiones de corte se modelan con el eje y vertical; el visor las gira para que la vertical sea z, sin reflejarlas: las placas y los ángulos aparecen del lado real del alma y el esviaje de la placa doblada en su sentido real, igual que en el plano. Por eso la vista isométrica de corte mira la conexión desde el lado de la placa.

Si OpenGL no está disponible (escritorio remoto, máquina virtual o controlador antiguo), el visor cambia automáticamente a la vista simplificada con `QPainter` y lo indica en la barra de estado. También se puede forzar con la variable de entorno `OPENCONEX_SOFTWARE_3D=1`. La vista simplificada no dibuja las aristas.

Las piezas son las mismas que exporta STEP/STL (`geometry3d.base_plate`, `geometry3d.shear` y `geometry3d.moment`). Funciona con placa expuesta, base empotrada, conexiones de corte y conexiones de momento.

## Tipos de conexión

### Placa base expuesta

Muestra los campos de la placa, el pedestal, el mortero y los anclajes. Admite los bloques opcionales de llave de corte, refuerzo de anclaje y base débil.

### Base empotrada Tipo I

Sustituye el formulario expuesto por los datos de la DG1 Capítulo 5:

- empotramiento de la columna;
- ancho del pedestal;
- espesor de la placa frontal;
- `β1`;
- placa embebida opcional (ancho y espesor, ambos o ninguno);
- límite de daño;
- refuerzo horizontal superior e inferior, cada uno con área, `fy` y profundidad.

El motor exige LRFD, perfiles I y ausencia de momento débil, llave de corte o base débil. La interfaz desactiva los bloques incompatibles y muestra el error del proyecto si alguna combinación no cumple.

## Opciones de cálculo

- **Modelo de presión:** rectangular (DG1 §4.3) o triangular (DG1 Ap. B.2).
- **Área de apoyo:** placa completa o área efectiva (DG1 Ap. B.3).
- **Brazo de flexión de placa:** distancia del anclaje al alma o ala.
- **Área de apoyo del anclaje:** área de la tuerca o placa embebida para la extracción.
- **Arandela soldada:** espesor de la arandela; activa el reparto del corte entre todas las barras.
- **Soldadura de ala:** tamaño de la soldadura de filete de la columna y electrodo.
- **Coeficiente de fricción** placa-concreto.
- **Bordes del concreto:** izquierdo, derecho, inferior y superior; si se omiten, se deducen del pedestal.
- **Barras del pedestal:** tabla de posición `x`, `y` y diámetro para el revisor de interferencias.

Los campos opcionales muestran la palabra «opcional» y se pueden dejar vacíos.

## Bloques especiales

### Llave de corte

Se activa con la casilla del grupo. Incluye ancho `b_sl`, empotramiento `h_sl`, espesor, soldadura, dirección (fuerte, débil o cruz), acero, electrodo y distancias `c_a1`/`c_a2` opcionales.

### Refuerzo de anclaje

Se activa con la casilla del grupo. Incluye la etiqueta de barras, área total, `fy`, diámetro, recubrimiento, distancia anclaje-barra y desarrollo disponible.

### Base débil sísmica

Se activa con la casilla del grupo. Incluye el diámetro reducido, la longitud de estiramiento y `Rt`. Requiere LRFD, presión rectangular y ausencia de momento débil.

## Combinaciones

- **Métodos:** LRFD y/o ASD.
- **Generar combinaciones ASCE 7-22:** activa o desactiva las combinaciones del código.
- **Factor de carga viva**, **`SDS`**, **`ρ`** y **`Ω0`**.
- **Combinaciones propias:** tabla editable con nombre, método, factores, marca sísmica, sobre-resistencia, incremento ASD y fuente. **Añadir**, **Duplicar** y **Eliminar** gestionan las filas.
  - Factores por caso con el formato `D=1.2; L=1.6`.
  - Los nombres de caso deben existir en la tabla de casos.
  - El incremento ASD debe ser mayor o igual que 1.

Si hay casos sísmicos y se generan combinaciones del código, `SDS` es obligatorio. Use `SDS = 0` para omitir el efecto vertical `Ev`.

Las verificaciones de concreto de ACI 318 se ejecutan solo con combinaciones **LRFD**. En **ASD** los anclajes se revisan como pernos según AISC 360-22 §J3.

## Importar SAP2000 / ETABS

**Inicio > Importar > SAP2000 / ETABS** crea proyectos de placa base a partir de la exportación de tablas a Excel. El proyecto abierto actúa como plantilla: aporta la placa, el concreto, los anclajes y las opciones; la columna y las cargas se toman del modelo.

Opciones del diálogo:

- **Archivo CSI:** exportación `.xlsx` de SAP2000 o ETABS.
- **Salida:** carpeta donde se escriben los `.ocnx`.
- **Agrupación:** un proyecto por apoyo o uno por sección de columna.
- **Cargas:** casos de carga (OpenConex genera las combinaciones) o combinaciones del programa ya factorizadas.
- **Incluir:** expresión regular opcional para filtrar casos o combinaciones.
- **Envolventes:** incluye Max/Min cuando se importan combinaciones.
- **Método:** LRFD, ASD o el de la plantilla.

Los proyectos creados se pueden abrir uno a uno para revisar, calcular y exportar. Los avisos de la importación (apoyos sin columna, secciones no admitidas, casos omitidos) se muestran al terminar.

## Importar Excel / CSV

**Inicio > Importar > Excel / CSV** crea proyectos de placa base desde una tabla propia. La primera fila es la cabecera y cada fila es un caso de un apoyo:

| Columna | Uso |
|---|---|
| `support` | Nombre del apoyo o proyecto (obligatorio). |
| `case` | Nombre del caso de carga (obligatorio). |
| `type` | Tipo ASCE 7-22: `D`, `L`, `Lr`, `S`, `R`, `W`, `WT` o `E`; por defecto `D`. |
| `column` | Etiqueta AISC o sección propia; si se omite, se usa la columna de la plantilla. |
| `P` | Fuerza axial, compresión positiva. |
| `V` | Corte en el eje fuerte. |
| `M` | Momento en el eje fuerte. |
| `V_weak` | Corte en el eje débil. |
| `M_weak` | Momento en el eje débil. |

Los números sin unidad usan el sistema elegido en el diálogo; también se puede escribir la unidad en la celda (`"25 kN"`). El proyecto abierto actúa como plantilla (placa, concreto, anclajes y opciones) y se genera un `.ocnx` por apoyo. Las combinaciones se generan con ASCE 7-22; si hay casos sísmicos, la plantilla debe tener `SDS`.

## Ayuda y tooltips

Cada campo de las ventanas de placa base y conexión de corte tiene un **tooltip** con tres datos: qué es, cómo se usa y cómo afecta al cálculo. En las ventanas de momento y de empalme tienen tooltip los datos del proyecto, el idioma, las unidades, los métodos, los casos de carga y **Calcular**. La pestaña **Ayuda** del ribbon de la ventana principal y de la de corte incluye:

- **Guía rápida** (`F1`): flujo de trabajo.
- **Referencia de campos**: lista buscable de todos los campos.
- **Comandos del ribbon**: qué hace cada botón.
- **Verificaciones**: cómo leer demanda, capacidad, relación y estado.
- **Acerca de**: versión y licencia.

La misma información está en [Referencia de la conexión de corte](10-referencia-conexion-corte.md) y [Referencia de la placa base](11-referencia-placa-base.md), generadas desde la fuente de ayuda del programa (`src/openconex/i18n/help.es.toml`). Por ahora la ayuda está solo en español; una traducción sería otro archivo `help.<idioma>.toml` con las mismas claves. La referencia de placa base incluye además los diálogos auxiliares (importación, unidades, bibliotecas y lote).

## Ventanas de conexión

Las conexiones de corte, de momento y los empalmes se editan en ventanas propias que funcionan igual:

- El mismo ribbon que la ventana principal: **Inicio** (nuevo, abrir, recientes, guardar, guardar como, calcular con `F5` y memoria), **Conexiones** (nuevo proyecto de la familia y, si la ventana se abrió desde la principal, la galería, las otras familias y las bibliotecas), **Cálculo**, **Vista 3D**, **Exportar** (HTML, Word, PDF, DXF, STEP o STL; se activan después de calcular), **Configuración** (presets de unidades, equivalentes al campo **Unidades**) y **Ayuda** (en momento y empalme: **Verificaciones** y **Acerca de**).
- El grupo **Proyecto**: nombre, número, cliente, ingeniero, revisión, fecha, idioma, unidades y métodos LRFD/ASD.
- Al cambiar **Unidades**, los valores del formulario y de los casos se convierten al sistema nuevo, así que un número escrito sin unidad conserva su magnitud.
- Si el proyecto usa un sistema de unidades propio (no un preset), **Unidades** muestra `(del proyecto)` y al guardar se conserva ese sistema. Elegir un preset convierte los valores y reemplaza el sistema propio.
- Si se abre un proyecto de otro tipo, la ventana avisa qué es (por ejemplo, «Ese proyecto es la placa base») y dónde abrirlo.
- Las pestañas **Resumen**, **Verificaciones**, **Figuras** y **3D**. El 3D se actualiza poco después de cada cambio.

## Conexiones de corte

**Conexiones > Corte** abre una ventana propia para las conexiones de extremo de viga. Al abrir un `.ocnx` con `shear_connection` desde la ventana principal, se abre también en esa ventana.

1. Elegir el **tipo**: doble ángulo, placa simple, placa extendida, placa de extremo, asiento o asiento rigidizado. Solo se muestran los campos de ese tipo; los obligatorios llevan `*`.
2. Elegir la **viga** y el **apoyo** (catálogo W, editable) y si la conexión va al **ala** o al **alma** del apoyo.
3. Escribir los materiales de la viga, del apoyo y de la placa o ángulo, el electrodo, los pernos y la geometría. En el doble ángulo, **Desplazamiento entre ejes de vigas** activa la verificación de la fila de pernos compartida por dos vigas desplazadas (II.A-9); en la placa extendida, **Extremo de la viga a los pernos** da la distancia al borde de la viga para el desgarro con tracción. En el asiento rigidizado, **Tipo de rigidizador del asiento** elige la placa soldada o los dos ángulos apernados de la Tabla 10-7; con ángulos aparecen los pernos (filas, paso, `l_ev`, ala vertical y gramil) en lugar de la soldadura. **Cara del alma a los pernos de la viga B** entra en el criterio de punzonado del alma de la columna (vacío: W/2). Con un asiento soldado sobre una columna HSS (escriba la etiqueta HSS en **Apoyo**), **Columna HSS: compresión en la conexión** y **Columna HSS: momento que comprime la cara cargada** dan la carga de la columna para Q_f. Las cantidades se escriben con su unidad (`3 in`, `75 mm`); un número sin unidad usa las unidades del proyecto.
4. Marcar **Destaje de la viga** si la viga está destajada. Dentro del mismo grupo se puede activar la **placa doble** o el **rigidizador longitudinal** y editar sus dimensiones y soldadura.
5. Completar los casos de carga con `V` y `P` (tracción negativa) y los métodos LRFD/ASD.
6. **Calcular** (`F5`): pestañas **Resumen**, **Verificaciones**, **Figuras** (elevación e isométrico) y **3D**.
7. **Inicio > Guardar** y **Exportar** a HTML, Word, PDF, DXF, STEP o STL.

Al guardar desde la ventana se conservan también los datos del archivo que el formulario no muestra (la placa de asiento y el ángulo superior de los asientos).

Antes de calcular se revisa la geometría de los pernos. Cada fila debe quedar dentro de la placa, el ángulo o la placa de extremo, con las distancias al borde `l_ev` y `l_eh` de la Tabla J3.4 y una separación mínima de `2⅔d`. Si el grupo no cabe, **Calcular** muestra **Datos no válidos** con el campo y el valor necesario, y no genera figuras ni resultados. Por ejemplo, cuatro filas a 3 in con `l_ev = 1.25 in` necesitan 11.5 in de largo; un ángulo de 8.5 in se rechaza y pide aumentar el largo o reducir filas/separación.

El cálculo por lotes también admite proyectos de conexión de corte; en el resumen, la columna muestra la viga.

## Conexiones de momento

**Conexiones > Momento** abre una ventana propia para las conexiones de momento viga–columna; al abrir un `.ocnx` con `moment_connection` se abre también en ella. Se elige el tipo (placas de ala apernadas, placas de ala soldadas, alas soldadas o placa de extremo de momento), la viga, la columna, sus materiales, si se considera la deformación en los agujeros y la cara de la columna (ala o alma; con el alma, las alas soldadas usan las placas de ala como placas de conexión), y se completan la placa del alma, las placas de ala y, si son apernadas, los pernos de ala (con la holgura de ancho de la placa, `underrun`). Con alas soldadas, el grupo **Agujero de acceso (AISC 360-22 §J1.6)**, que se activa con su casilla, da el largo, el alto y el radio del agujero del alma de la viga. Con placa de extremo se oculta la placa del alma y aparece el grupo **Placa de extremo (AISC DG16)**: configuración, pernos, dimensiones (las que no usa la configuración se dejan vacías), pretensión, soldaduras (vacías: penetración completa), largo y filetes del rigidizador de la extensión (DG39; vacíos: h_st/tan 30° y penetración completa) y refuerzo de la soldadura de penetración completa, apriete ajustado y simetría. El grupo **Rigidización de la columna (AISC DG13)** define los rigidizadores (espesor, ancho, recorte, largo, soldaduras y altura completa o parcial), la doble placa y su soldadura, y activa la zona de panel. El grupo **Opción sísmica precalificada (AISC 358-22)**, que se activa con su casilla, elige la conexión (RBS, WUF-W, BFP, BUEEP o BSEEP), el sistema (SMF o IMF), la luz libre, las cargas gravitacionales, la compresión de la columna, las dimensiones propias de cada conexión, si hay losa estructural de concreto (BFP) y, si se quieren cambiar, R_y y R_t (vacíos: AISC 341 Tabla A3.2); el tipo de conexión de momento debe ser el que exige la conexión elegida. Los pernos del alma, de ala y de la placa de extremo conservan el material, las roscas y el agujero del archivo. Los casos llevan `V`, `M` y `P` (compresión positiva; la mitad se suma a la fuerza de cada ala) y, para la zona de panel, `V_c` (corte de piso de la columna) y `P_c` (carga axial de la columna). Una viga o columna genérica del archivo (por ejemplo, una viga armada) se conserva mientras no se cambie su nombre en la lista. **Calcular** (`F5`) muestra el resumen, las verificaciones, las figuras (elevación e isométrico) y el 3D, y **Exportar** genera HTML, Word, PDF, DXF, STEP o STL. Las cantidades se escriben con su unidad (un número sin unidad usa las del proyecto). Al cambiar **Unidades**, todos los valores del formulario y de los casos se convierten al sistema nuevo, así que un número escrito sin unidad conserva su magnitud. Esta ventana no tiene editor gráfico. El cálculo por lotes también admite estos proyectos.

## Empalmes

**Conexiones > Empalme** abre una ventana propia para los empalmes de viga y de columna; al abrir un `.ocnx` con `splice` se abre también en ella, y la galería de inicio la abre con un empalme de viga o de columna de partida. Se elige el tipo, la **unión** (en vigas: cubreplacas apernadas, penetración completa o cubreplacas de ala soldadas; en columnas: cubreplacas apernadas, penetración parcial o completa, cubreplacas soldadas en taller o placa de tope), la viga (o las columnas superior e inferior), los materiales, el electrodo, la separación entre extremos y, en columnas, si los extremos están fresados y si los rellenos se desarrollan. El grupo **Cubreplacas de ala** define los pernos, el gramil, la cubreplaca exterior, las distancias a los extremos y, si se completan, las cubreplacas interiores. El grupo **Cubreplacas del alma** se activa con su casilla (obligatorio en vigas apernadas y con cubreplacas soldadas; no aparece en la viga con penetración completa). Según la unión aparecen también **Agujero de acceso de la soldadura** (viga CJP), **Cubreplacas de ala soldadas** y **Soldaduras de filete de las cubreplacas de ala** (viga con cubreplacas soldadas y columna con cubreplacas soldadas en taller), **Soldaduras de penetración parcial** (gargantas de alas y alma) y **Placa de tope entre columnas**, con el subgrupo opcional de atiezadores. Los casos llevan `V`, `M`, `P` (compresión positiva) y, en columnas, `V débil`. Al cambiar **Unidades**, los valores del formulario y de los casos se convierten al sistema nuevo, como en la ventana de momento. **Calcular** (`F5`) muestra el resumen, las verificaciones, las figuras y el 3D, y **Exportar** genera HTML, Word, PDF, DXF, STEP o STL. El cálculo por lotes también admite estos proyectos.

## Empalmes de angulares

**Conexiones > Empalme de angulares** abre una ventana propia para los empalmes apernados de un angular (L) o de dos angulares espalda con espalda (2L); al abrir un `.ocnx` con `angle_splice` se abre también en ella, y la galería de inicio la abre desde **Empalmes** con un empalme de angular o de doble angular de partida. Se elige la **configuración** (las seis de [`angle_splice`](03-proyecto.md#empalme-de-angulares-angle_splice)), los angulares de los tramos A y B (del catálogo; tramo B vacío: igual que A), los materiales, el ángulo de empalme (solo en las configuraciones con ángulo interior), la separación entre dorsos (solo 2L), la separación entre extremos, los rellenos desarrollados, la deformación del agujero y, si la unión es de deslizamiento crítico, la clase de superficie. Los grupos **Ala vertical** y **Ala horizontal** definen los pernos (diámetro, material, pernos por línea, líneas de gramil y gramiles), las distancias a los extremos y la cubreplaca (ancho, espesor y borde; se ocultan con ángulo de empalme). Las configuraciones que empalman las dos alas activan los dos grupos; en la de un solo ala se activa uno con su casilla, y en la placa central del 2L el ala horizontal es opcional. Los casos llevan `P` (compresión positiva: la tracción va negativa), `V`, `M`, `V débil` y `M débil`. **Calcular** (`F5`) muestra el resumen, las verificaciones, las figuras y el 3D, y **Exportar** genera HTML, Word, PDF, DXF, STEP o STL.

## Empalmes de HSS

**Conexiones > Empalme de HSS** abre una ventana propia para los empalmes de tubos HSS redondos, rectangulares o cuadrados; al abrir un `.ocnx` con `hss_splice` se abre también en ella, y la galería de inicio la abre desde **Empalmes** con una brida circular o una brida cuadrada de partida. Se elige la **configuración** (las siete de [`hss_splice`](03-proyecto.md#empalme-de-hss-hss_splice)), los tubos A y B (del catálogo; tubo B vacío: igual que A), los materiales, el electrodo, si los extremos están fresados y la deformación del agujero. Según la configuración aparece un solo grupo: **Bridas apernadas** (pernos, disposición, placas, filetes, deslizamiento crítico y el subgrupo opcional de atiezadores), **Soldadura directa**, **Placa intermedia** (con atiezadores opcionales), **Placa pasante ranurada** o **Cubreplacas laterales** (pernos, separación y los subgrupos de las caras ±z, de las caras ±y y de pernos ciegos, cada uno con su casilla). Los casos llevan `P` (compresión positiva), `V`, `M`, `V débil`, `M débil` y `T` (torsión). **Calcular** (`F5`) muestra el resumen, las verificaciones, las figuras y el 3D, y **Exportar** genera HTML, Word, PDF, DXF, STEP o STL.

## Apoyos de armadura

**Conexiones > Apoyo de armadura** abre una ventana propia para los apoyos de armadura en columna; al abrir un `.ocnx` con `truss_support` se abre también en ella, y la galería de inicio la abre desde **Apoyos de armadura** con un apoyo en columna HSS o en el ala de una columna W de partida. El grupo **Apoyo** define la columna (del catálogo: HSS rectangular o W), los materiales, el electrodo, los pernos (diámetro, material, filas, columnas, separación y gramil), las distancias de los pernos a la línea de apoyo de cada placa, el deslizamiento crítico y la deformación del agujero; con columna W aparece **La columna W termina en la junta**, y con HSS el largo de las soldaduras de esquina y su proceso. Los grupos **Placa de columna** (solo HSS), **Placa de armadura** y **Atiezadores** (solo HSS, con su casilla) definen las placas. La tabla **Barras** lleva una fila por barra (nombre, función, θ, z, x, sección o área, material, filete, largo y módulo de la soldadura, U), y la tabla **Fuerzas de los extremos de las barras** una fila por caso y barra (N de tracción positiva, V, V fuera del plano, T, M y M fuera del plano). Los casos llevan solo la fuerza de la columna en la junta: `P` (compresión positiva) y `M`. **Calcular** (`F5`) muestra el resumen, las verificaciones, las figuras y el 3D, y **Exportar** genera HTML, Word, PDF, DXF, STEP o STL.

## Columna sobre viga

**Conexiones > Columna sobre viga** abre una ventana propia para las columnas apoyadas sobre una viga; al abrir un `.ocnx` con `column_on_beam` se abre también en ella, y la galería de inicio la abre desde **Columna sobre viga** con una columna apernada o soldada sobre una viga W, una viga W entre dos columnas o una columna sobre una viga HSS de partida. El grupo **Columna y viga** define la viga (W o HSS rectangular, del catálogo), la columna (W o HSS), sus materiales, si la columna está girada 90°, la excentricidad (viga W), el extremo fresado, el material de las placas, el electrodo y la soldadura de la columna (filete o CJP). **Placa** se activa con su casilla (sin placa, la columna se suelda directo); en viga W aparece con ella el grupo **Pernos**, y en viga HSS el filete de la placa al tubo. Con viga W aparecen también **Atiezadores de apoyo**, **Columna inferior** (A-4, con su tabla de fuerzas por caso) y los datos de la viga en la columna (alas arriostradas, largo no arriostrado, ala restringida y restricciones torsionales); con viga HSS, solo la distancia al extremo. La tabla **Fuerzas de la viga en la columna** lleva M (y N en viga HSS) por caso. Los casos llevan `P` (compresión positiva), `V` a lo largo de la viga, `V débil` a través, `M`, `M débil` y `T`. **Calcular** (`F5`) muestra el resumen, las verificaciones, las figuras y el 3D, y **Exportar** genera HTML, Word, PDF, DXF, STEP o STL.

## Cálculo por lotes

**Cálculo > Lote** (o **Inicio > Calcular lote**) calcula una carpeta completa de proyectos `.ocnx` sin abrirlos uno a uno.

- **Proyectos:** carpeta de entrada; se puede incluir subcarpetas.
- **Salida:** carpeta de los reportes; si se deja vacía, se usa la de entrada.
- **Salidas:** HTML, Word, PDF, DXF, STEP y/o STL; el resumen en pantalla siempre se genera.
- **Progreso y cancelación:** el lote se puede cancelar; el proyecto en curso termina y no se empieza el siguiente.
- **Resumen:** tabla con proyecto, estado (OK/NG/ERROR), relación gobernante, verificación, combinación y error.
- **Exportar Excel…:** guarda el mismo resumen en un libro `.xlsx`, con archivo, columna y salidas generadas.

Cada proyecto se calcula con sus propios datos; el formulario abierto no se modifica. Un proyecto con error no detiene el resto del lote.

## Unidades

La pestaña **Configuración** ofrece los presets `SI (kN, m)`, `SI (N, mm)`, `MKS (tf, m)` y `US (kip, in)`, y **Por magnitud** para elegir la unidad de longitud, espesor, fuerza, momento, tensión, área, fuerza por longitud, módulo de sección e inercia.

Al cambiar de unidades:

- se convierten los valores del formulario, los bloques especiales, la tabla de barras del pedestal y la tabla de casos;
- se actualizan las etiquetas de unidad junto a cada campo y en las cabeceras de las tablas;
- se convierten las dimensiones de las secciones personalizadas;
- se invalida el resultado anterior hasta volver a calcular.

Los números se pueden escribir con su unidad (`"3/4 in"`, `"25 mm"`, `"120 kN*m"`); si se omite, se usa el preset activo.

## Biblioteca de secciones

**Conexiones > Secciones** abre el catálogo AISC incluido (perfiles W, M, S y HP) con búsqueda por etiqueta y filtro por tipo. La tabla muestra las dimensiones en las unidades activas. **Usar sección** la lleva al formulario principal.

**Nueva sección…** crea una sección genérica:

- tipo W, HSS rectangular, HSS cuadrada o HSS redonda;
- nombre propio;
- dimensiones y material.

Las secciones creadas se guardan en el bloque `sections` del proyecto y aparecen en el desplegable de columna, también al volver a abrir el archivo. El motor admite secciones W genéricas y HSS genéricas; las etiquetas del catálogo se limitan a W, M, S y HP.

## Biblioteca de materiales

**Conexiones > Materiales** muestra tres pestañas:

- **Columnas y placas**: aceros de AISC 360-22 y materiales propios del proyecto. **Nuevo material…** crea un acero con nombre, Fy, Fu y E; queda disponible para columnas, placas y llaves de corte.
- **Pernos y anclajes**: grados de AISC 360-22 Tabla J3.2 y grados propios del proyecto. **Nuevo perno…** crea un grado con Fnt, Fnv, Fu y Fy.
- **Soldadura**: electrodos E70XX/E80XX y electrodos propios. **Nuevo electrodo…** crea un electrodo con su FEXX.

## Alcance actual

- Edición de los datos generales y de todos los bloques de la placa base.
- Editor gráfico de planta y elevación con deshacer/rehacer.
- Visor 3D interactivo con rotación, zoom, ocultación y resaltado de piezas.
- Selección de secciones del catálogo y creación de secciones W/HSS genéricas.
- Selección de materiales de columna, placa, anclaje y llave de corte; creación de aceros, pernos y electrodos propios.
- Cambio de unidades por preset o por magnitud, con conversión del formulario y de los bloques especiales.
- Edición de casos de carga, opciones de combinaciones y combinaciones propias.
- Importación de SAP2000/ETABS y Excel/CSV, con creación de proyectos por apoyo o por sección.
- Cálculo y reporte por lotes de una carpeta de proyectos.
- Cálculo individual, resumen, traza y figuras.
- Aviso de cambios sin guardar, proyectos recientes, preferencias entre sesiones y arrastrar y soltar archivos.
- Exportación a los formatos disponibles.
- Ventana de conexiones de corte: edición (incluido el refuerzo del destaje), cálculo, figuras, 3D y exportación.

## Limitaciones

- Las ventanas de corte, momento y empalme convierten las unidades al cambiar el preset, pero no tienen editor gráfico 2D.
- La huella de la columna se selecciona con el desplegable de sección; no se edita arrastrando en el lienzo.
- El visor 3D requiere el extra `3d` (OpenCASCADE); sin él, la pestaña muestra un aviso.
- La interfaz no sustituye la revisión del profesional responsable.
