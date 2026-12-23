# 4. Comandos

Todo se usa con el comando `openconex`. `openconex --help` y `openconex <comando> --help` muestran la ayuda; `openconex --version` muestra la versión.

## `openconex baseplate`: calcular una placa base

```bash
openconex baseplate proyecto.ocnx [opciones]
```

Calcula todas las combinaciones del proyecto, imprime la verificación que gobierna de cada tipo y escribe las salidas pedidas. Devuelve 0 si todo cumple y 1 si algo no cumple.

| Opción | Efecto |
|---|---|
| `-o`, `--output RUTA` | Ruta de las salidas, sin extensión (por defecto, la del proyecto). |
| `--lang es\|en` | Idioma de la memoria y los planos (por defecto, `info.language`). |
| `--units SISTEMA` | Sistema de unidades de las salidas: `SI_kN_m`, `SI_N_mm`, `MKS` o `US` (por defecto, `info.units`). |
| `--optimize [local\|global]` | Optimiza la placa expuesta antes de comprobar y generar las salidas. Sin valor, `local`. |
| `--save RUTA` | Con `--optimize`, guarda el proyecto optimizado (`.ocnx`). |
| `--html` | Memoria HTML. |
| `--docx` | Memoria Word. |
| `--pdf` | Memoria PDF (requiere el extra `pdf`). |
| `--dxf` | Plano DXF. |
| `--step` | Modelo 3D STEP (requiere el extra `3d`). |
| `--stl` | Modelo 3D STL (requiere el extra `3d`). |

`--optimize local` reduce N, B y tp desde la placa actual en pasos de 1 in y 0,25 in respectivamente, con los anclajes fijos, manteniendo todas las combinaciones y el revisor de interferencias en cumplimiento.

`--optimize global` además explora otras disposiciones de anclajes: diámetros estándar desde el actual hasta 2 in y 2, 3 o 4 barras por fila. Para cada disposición busca la placa más liviana (N, B en pasos de 1 in, tp en pasos de 1/8 in, mínimo 3/8 in), con los anclajes a la misma distancia del borde que en la placa inicial (o la mínima de la Tabla J3.4 y la arandela, si es mayor). El objetivo es el peso de acero de la placa y los anclajes. Una solución solo se acepta si todas las verificaciones de todas las combinaciones cumplen, y el resultado nunca pesa más que el inicial ni que el de la optimización local. La búsqueda es determinista: el mismo proyecto da siempre el mismo resultado.

Ambos modos imprimen la traza de la búsqueda (una línea por disposición: N, B, tp, peso, ratio y verificación que gobierna) y escriben los valores elegidos (`N`, `B`, `tp`, `f`, `rod_spacing`, `rod_diameter`, `rods_per_side`) en el proyecto antes de calcular. La interfaz usa el mismo motor.

```bash
openconex baseplate proyecto.ocnx --optimize global --save proyecto-optimizado.ocnx --html
```

## `openconex shear`: calcular una conexión de corte

```bash
openconex shear proyecto.ocnx [opciones]
```

Calcula un proyecto con `shear_connection` (ver [El archivo de proyecto](03-proyecto.md#conexión-de-corte-shear_connection)) en todas sus combinaciones, imprime la verificación que gobierna de cada tipo y escribe las salidas pedidas. Devuelve 0 si todo cumple, 1 si algo no cumple y 2 si el proyecto es de placa base.

| Opción | Efecto |
|---|---|
| `-o`, `--output RUTA` | Ruta de las salidas, sin extensión. |
| `--lang es\|en` | Idioma de la memoria y el plano. |
| `--units SISTEMA` | Sistema de unidades de las salidas. |
| `--html`, `--docx`, `--pdf` | Memoria de cálculo (PDF con el extra `pdf`). |
| `--dxf` | Plano DXF en elevación. |
| `--step`, `--stl` | Modelo 3D (requiere el extra `3d`). |

```bash
openconex shear examples/shear_single_plate.ocnx --html --dxf
```

Para el ejemplo de placa simple con destaje superior (II.A-18), que incluye la lista de materiales y el cuadro de soldaduras en el DXF:

```bash
openconex shear examples/shear_single_plate_coped.ocnx --html --dxf
```

`openconex baseplate` rechaza los proyectos de conexión de corte (código 2) y viceversa.

## `openconex supports`: apoyos de SAP2000 / ETABS

```bash
openconex supports modelo.xlsx [opciones]
```

Lee las tablas exportadas a Excel y lista cada apoyo con su columna y las reacciones que gobiernan. Con `--create`, escribe además los proyectos de placa base. Detalles en [Importar desde SAP2000 / ETABS](05-importar-sap2000.md).

| Opción | Efecto |
|---|---|
| `--units SISTEMA` | Unidades del listado (por defecto `SI_kN_m`). |
| `--all-cases` | Incluye en el listado los casos de carga sin mayorar (por defecto, solo combinaciones y envolventes). |
| `--create CARPETA` | Escribe los proyectos `.ocnx` en la carpeta. |
| `--template ARCHIVO` | Proyecto plantilla con placa, concreto, anclajes y opciones (obligatorio con `--create`). |
| `--loads cases\|combinations` | `cases` (por defecto): casos de carga, y OpenConex genera las combinaciones. `combinations`: las combinaciones del programa, ya mayoradas. |
| `--include REGEX` | Solo los casos o combinaciones cuyo nombre coincide con la expresión regular, por ejemplo `"^CU"`. |
| `--envelopes` | Con `--loads combinations`, usa también las envolventes Max/Min. |
| `--group joint\|column` | `joint` (por defecto): un proyecto por apoyo. `column`: un proyecto por sección de columna. |
| `--method LRFD\|ASD` | Método de las combinaciones importadas (por defecto, el primero de la plantilla). |

## `openconex moment`: calcular una conexión de momento

```bash
openconex moment proyecto.ocnx [opciones]
```

Calcula un proyecto con `moment_connection` en todas sus combinaciones e imprime la verificación que gobierna de cada tipo. Devuelve 0 si todo cumple, 1 si algo no cumple y 2 si el proyecto es de otro tipo. Las opciones son las mismas que en `openconex shear`:

| Opción | Efecto |
|---|---|
| `-o`, `--output RUTA` | Ruta de las salidas, sin extensión. |
| `--lang es\|en` | Idioma de la memoria y el plano. |
| `--units SISTEMA` | Sistema de unidades de las salidas. |
| `--html`, `--docx`, `--pdf` | Memoria de cálculo (PDF con el extra `pdf`). |
| `--dxf` | Plano DXF en elevación. |
| `--step`, `--stl` | Modelo 3D (requiere el extra `3d`). |

```bash
openconex moment examples/moment_bolted_flange_plate.ocnx --html --dxf
```

## `openconex splice`: calcular un empalme

```bash
openconex splice proyecto.ocnx [opciones]
```

Calcula un proyecto con `splice` (empalme de viga o de columna) en todas sus combinaciones e imprime la verificación que gobierna de cada tipo. Devuelve 0 si todo cumple, 1 si algo no cumple y 2 si el proyecto es de otro tipo. Opciones: `-o`/`--output`, `--lang`, `--units`, `--html`, `--docx`, `--pdf`, `--dxf` (elevación y planta) y `--step`/`--stl`, como en `openconex moment`.

```bash
openconex splice examples/splice_beam_bolted.ocnx --html --dxf
openconex splice examples/splice_column_fillers.ocnx --html --dxf --step
```

## `openconex angle-splice`: calcular un empalme de angulares

```bash
openconex angle-splice proyecto.ocnx [opciones]
```

Calcula un proyecto con `angle_splice` (empalme apernado de un angular L o de un doble angular 2L) en todas sus combinaciones e imprime la verificación que gobierna de cada tipo y el detallado. Devuelve 0 si todo cumple, 1 si algo no cumple y 2 si el proyecto es de otro tipo. Opciones: `-o`/`--output`, `--lang`, `--units`, `--html`, `--docx`, `--pdf`, `--dxf` (elevación de las alas verticales y planta de las horizontales) y `--step`/`--stl`, como en `openconex moment`.

```bash
openconex angle-splice examples/angle_splice_2l_chord.ocnx --html --dxf --step
```

## `openconex hss-splice`: calcular un empalme de HSS

```bash
openconex hss-splice proyecto.ocnx [opciones]
```

Calcula un proyecto con `hss_splice` (empalme de tubos HSS redondos, rectangulares o cuadrados) en todas sus combinaciones e imprime la verificación que gobierna de cada tipo y el detallado. Devuelve 0 si todo cumple, 1 si algo no cumple y 2 si el proyecto es de otro tipo. Opciones: `-o`/`--output`, `--lang`, `--units`, `--html`, `--docx`, `--pdf`, `--dxf` (elevación y corte en la junta) y `--step`/`--stl`, como en `openconex moment`.

```bash
openconex hss-splice examples/hss_splice_round_flange.ocnx --html --dxf --step
```


## `openconex truss`: calcular un apoyo de armadura

```bash
openconex truss proyecto.ocnx [opciones]
```

Calcula un proyecto con `truss_support` (armadura apernada al costado de una columna HSS rectangular o W) en todas sus combinaciones e imprime la verificación que gobierna de cada tipo y el detallado. Devuelve 0 si todo cumple, 1 si algo no cumple y 2 si el proyecto es de otro tipo. Opciones: `-o`/`--output`, `--lang`, `--units`, `--html`, `--docx`, `--pdf`, `--dxf` (elevación y cara de la placa de armadura) y `--step`/`--stl`, como en `openconex moment`.

```bash
openconex truss examples/truss_support_hss.ocnx --html --dxf --step
```

## `openconex column-on-beam`: calcular una columna sobre viga

```bash
openconex column-on-beam proyecto.ocnx [opciones]
```

Calcula un proyecto con `column_on_beam` (columna W o HSS sobre una viga W o HSS rectangular) en todas sus combinaciones e imprime la verificación que gobierna de cada tipo y el detallado. Devuelve 0 si todo cumple, 1 si algo no cumple y 2 si el proyecto es de otro tipo. Opciones: `-o`/`--output`, `--lang`, `--units`, `--html`, `--docx`, `--pdf`, `--dxf` (elevación a lo largo de la viga y corte de la viga en la columna) y `--step`/`--stl`, como en `openconex moment`.

```bash
openconex column-on-beam examples/column_on_beam_bolted.ocnx --html --dxf --step
```
## `openconex beams`: extremos de viga de SAP2000

```bash
openconex beams modelo.xlsx [opciones]
```

Lee las tablas exportadas de SAP2000 y lista los extremos de viga articulados (con M3 liberado), con su apoyo (columna o viga principal), si la conexión va al ala o al alma, y el corte máximo. Con `--create`, escribe un proyecto de conexión de corte por extremo a partir de una plantilla. Detalles en [Importar desde SAP2000 / ETABS](05-importar-sap2000.md#5-reacciones-de-vigas-para-conexiones-de-corte).

| Opción | Efecto |
|---|---|
| `--units SISTEMA` | Unidades del listado (por defecto `SI_kN_m`). |
| `--all-cases` | Incluye en el listado los casos de carga sin mayorar. |
| `--all-ends` | Usa todos los extremos de viga, no solo los articulados. |
| `--create CARPETA` | Escribe los proyectos `.ocnx` en la carpeta. |
| `--template ARCHIVO` | Proyecto plantilla de conexión de corte (tipo, placa o ángulos, pernos, soldaduras y opciones); obligatorio con `--create`. |
| `--loads cases\|combinations` | Igual que en `openconex supports`. |
| `--include REGEX` | Solo los casos o combinaciones cuyo nombre coincide. |
| `--envelopes` | Con `--loads combinations`, usa también las envolventes Max/Min. |
| `--group end\|section` | `end` (por defecto): un proyecto por extremo de viga. `section`: un proyecto por sección de viga, sección de apoyo y elemento (ala o alma). |
| `--method LRFD\|ASD` | Método de las combinaciones importadas. |

```bash
openconex beams modelo.xlsx --create corte --template examples/shear_single_plate.ocnx
```

## `openconex convert`: convertir unidades

```bash
openconex convert "3/4 in" thickness --to mm
```
```bash
openconex convert "250 kN*m" moment --system US
```

El primer argumento es la cantidad con su unidad y el segundo la magnitud (`length`, `thickness`, `force`, `moment`, `stress`, `area`, `force_per_length`, `section_modulus`, `moment_of_inertia`, `dimensionless`).

| Opción | Efecto |
|---|---|
| `--to UNIDAD` | Unidad de destino. |
| `--system SISTEMA` | Sistema de destino (en lugar de `--to`). |
| `--precision N` | Cifras significativas (por defecto 4). |

## `openconex units`: unidades disponibles

```bash
openconex units
```

Lista las unidades que admite cada magnitud.
