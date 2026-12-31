# 3. El archivo de proyecto `.ocnx`

Un proyecto es un archivo JSON con los bloques `info`, `materials` (opcional), `bolts` (opcional), `electrodes` (opcional), `sections` (opcional), `base_plate`, `shear_connection`, `moment_connection`, `splice`, `angle_splice`, `hss_splice`, `truss_support` o `column_on_beam` (uno de los ocho), `cases` y `combinations`. Las cantidades se escriben como texto con su unidad (`"25 mm"`, `"3/4 in"`, `"1-1/2 in"`, `"120 kN*m"`). Un número sin unidad se interpreta en el sistema de `info.units`. Los campos opcionales pueden omitirse.

`format_version` indica la versión del formato con que se guardó el archivo. OpenConex abre archivos de cualquier versión anterior (los actualiza al leerlos, sin cambiar sus resultados) y los guarda en la versión actual. Un archivo de una versión más nueva que el programa se rechaza con un mensaje que pide actualizar OpenConex.

Ejemplos completos en `examples/`:

| Archivo | Muestra |
|---|---|
| `examples/base_plate_dg1_4_7_11.ocnx` | columna del catálogo AISC, combinaciones ASCE 7-22 (DG1 Ejemplo 4.7-11) |
| `examples/base_plate_custom_combinations.ocnx` | combinaciones propias en lugar de las del código |
| `examples/base_plate_generic_w.ocnx` | columna W definida por dimensiones |
| `examples/base_plate_custom_material.ocnx` | material propio para la columna y la placa |
| `examples/base_plate_triangular.ocnx` | distribución triangular de presiones (DG1 B.2-1) |
| `examples/base_plate_effective_area.ocnx` | área efectiva en compresión (DG1 B.3-1) |
| `examples/base_plate_rod_bending.ocnx` | flexión de placa por los anclajes (DG1 4.7-3) |
| `examples/base_plate_anchor_reinforcement.ocnx` | refuerzo de anclaje (DG1 4.7-15) |
| `examples/base_plate_weak_base.ocnx` | base sísmica débil (DG1 6.4-1) |
| `examples/base_plate_embedded_base.ocnx` | base empotrada tipo I (DG1 5.3-1) |
| `examples/base_plate_embedded_type2.ocnx` | base empotrada tipo II: cimiento bajo la placa embebida diseñado para carga vertical |
| `examples/base_plate_pedestal.ocnx` | pedestal rectangular diseñado como columna corta (ACI 318-19) |
| `examples/base_plate_pedestal_round.ocnx` | pedestal circular diseñado como columna corta (ACI 318-19) |
| `examples/base_plate_hss_square.ocnx` | columna HSS cuadrada |
| `examples/base_plate_hss_round.ocnx` | columna HSS circular |
| `examples/base_plate_shear_lug.ocnx` | llave de corte (DG1 Ejemplo 4.7-5) |
| `examples/base_plate_template_sap2000.ocnx` | plantilla para importar de SAP2000 / ETABS |
| `examples/moment_bolted_flange_plate.ocnx` | conexión de momento: placas de ala apernadas (AISC II.B-1) |
| `examples/moment_welded_flange_plate.ocnx` | conexión de momento: placas de ala soldadas (AISC II.B-2) |
| `examples/moment_end_plate_extended.ocnx` | placa de extremo extendida de cuatro pernos 4E (AISC DG16, Ej. 4.2.1) |
| `examples/moment_end_plate_flush.ocnx` | placa de extremo enrasada de cuatro pernos (AISC DG16, Ej. 3.2.2) |
| `examples/moment_end_plate_8es.ocnx` | placa de extremo 8ES con placas de continuidad (AISC DG4, Ej. 4.4) |
| `examples/moment_column_web.ocnx` | alas soldadas a placas de conexión en el alma de la columna (AISC DG13, Ap. D) |
| `examples/moment_welded_flange_stiffened.ocnx` | alas soldadas con rigidizadores de altura parcial, doble placa y zona de panel (AISC DG13, Ej. 6-3) |
| `examples/splice_beam_bolted.ocnx` | empalme de viga W21X62 con cubreplacas apernadas exteriores e interiores |
| `examples/splice_column_fillers.ocnx` | empalme de columna W14X90 sobre W14X132 con rellenos, extremos fresados y cubreplacas del alma |
| `examples/splice_beam_welded_cjp.ocnx` | empalme de viga W21X62 soldado con penetración completa y agujeros de acceso |
| `examples/splice_beam_welded_plates.ocnx` | empalme de viga W21X62 con cubreplacas de ala soldadas y alma apernada |
| `examples/splice_column_pjp.ocnx` | empalme de columna W14X90 sobre W14X132 soldado con penetración parcial en alas y alma |
| `examples/splice_column_shop_welded.ocnx` | empalme de columna con cubreplacas soldadas en taller a la inferior y apernadas a la superior |
| `examples/splice_column_butt_plate.ocnx` | columna W12X65 sobre W14X90 con placa de tope y tres atiezadores por ala |
| `examples/angle_splice_l_both_legs.ocnx` | empalme de una diagonal L4X4X1/2 con cubreplacas en ambas alas |
| `examples/hss_splice_round_flange.ocnx` | brida circular empernada en HSS6.625X0.375 (datos de la AISC DG24, Ej. 7.3) |
| `examples/hss_splice_four_sides.ocnx` | brida cuadrada con pernos en cuatro lados en HSS6X6X3/8 (datos de la AISC DG24, Ej. 7.4) |
| `examples/hss_splice_through_plate.ocnx` | placa pasante ranurada en HSS6.000X0.250 (datos de la AISC DG24, Ej. 7.2) |
| `examples/hss_splice_side_plates.ocnx` | columna HSS8X8X1/2 con cubreplacas laterales en las caras ±z, viento con momento y torsión |
| `examples/truss_support_hss.ocnx` | apoyo de armadura de techo en una columna HSS12X12X1/2 con placa de columna y atiezadores |
| `examples/truss_support_w.ocnx` | la misma armadura apernada al ala de una columna W14X132 |
| `examples/column_on_beam_bolted.ocnx` | columna W10X49 apernada sobre una viga W18X50 (A-1) |
| `examples/column_on_beam_through.ocnx` | viga W18X50 entre dos columnas HSS8X8X1/2 con atiezadores (A-4) |
| `examples/column_on_beam_hss.ocnx` | columna HSS6X6X1/2 soldada sobre una viga HSS12X8X1/2 (B-1) |
| `examples/angle_splice_2l_chord.ocnx` | empalme de un cordón 2L6X6X3/8 con cubreplacas por angular (el empalme de cordón de `tests/splice/test_angle.py`) |
| `examples/moment_seismic_rbs.ocnx` | opción sísmica: sección reducida de viga (RBS), pórtico especial (AISC 358-22 Cap. 5) |
| `examples/moment_seismic_wuf_w.ocnx` | opción sísmica: ala soldada sin refuerzo y alma soldada (WUF-W, AISC 358-22 Cap. 8) |
| `examples/moment_seismic_bfp.ocnx` | opción sísmica: placas de ala apernadas (BFP, AISC 358-22 Cap. 7) |
| `examples/moment_seismic_bueep.ocnx` | opción sísmica: placa de extremo extendida 4E sin rigidizar (BUEEP, AISC 358-22 Cap. 6) |
| `examples/moment_seismic_bseep_8es.ocnx` | opción sísmica: placa de extremo extendida 8ES rigidizada (BSEEP, AISC 358-22 Cap. 6) |
| `examples/shear_single_plate.ocnx` | conexión de corte: placa simple convencional (AISC II.A-17A) |
| `examples/shear_extended_single_plate_axial.ocnx` | conexión de corte: placa simple extendida con tracción axial (AISC II.A-19B) |
| `examples/shear_double_angle_coped.ocnx` | conexión de corte: doble ángulo apernado en viga destajada (AISC II.A-4) |
| `examples/shear_seated_ii_a_12a.ocnx` | conexión de corte: asiento no rigidizado apernado (AISC II.A-12A) |
| `examples/shear_seated_hss.ocnx` | conexión de corte: asiento no rigidizado soldado a una columna HSS10X10X1/2 |
| `examples/shear_stiffened_seat_hss.ocnx` | conexión de corte: asiento rigidizado soldado a una columna HSS10X10X1/2 comprimida (Manual tabla 10-15) |
| `examples/shear_skewed_bent_plate.ocnx` | conexión de corte: doble placa doblada en esviaje (AISC II.A-10) |

## Datos generales (`info`)

| Campo | Por defecto | Significado |
|---|---|---|
| `name` | `""` | Nombre del proyecto o de la conexión; aparece en la memoria y el cajetín. |
| `number` | `""` | Número de proyecto o de plano. |
| `client` | `""` | Cliente. |
| `engineer` | `""` | Responsable del cálculo. |
| `revision` | `"0"` | Revisión. |
| `date` | `""` | Fecha (texto libre). |
| `language` | `"es"` | Idioma de la memoria y los planos: `es` o `en`. |
| `units` | `"SI_kN_m"` | Sistema de unidades de las salidas y de los números sin unidad. Puede ser `SI_kN_m`, `SI_N_mm`, `MKS` o `US`, o un objeto con la unidad de cada magnitud (ver [Unidades](07-unidades-materiales.md)). |

## Materiales propios (`materials`)

La librería integrada contiene los aceros típicos de AISC 360-22. Para usar un acero que no esté en ella, defínalo en `materials`; después puede referenciarlo desde `column_grade`, `plate_grade`, el `grade` de una sección genérica o `shear_lug.grade`:

```json
"materials": [
  {"name": "Acero del proyecto", "Fy": "355 MPa", "Fu": "490 MPa", "E": "200 GPa"}
]
```

| Campo | Por defecto | Significado |
|---|---|---|
| `name` | (obligatorio) | Nombre único del material; no puede coincidir con uno de la librería integrada. |
| `Fy` | (obligatorio) | Límite de fluencia mínimo especificado. |
| `Fu` | (obligatorio) | Resistencia última mínima especificada; debe ser mayor o igual que `Fy`. |
| `E` | `"29000 ksi"` | Módulo de elasticidad. |

Los materiales propios se usan en todo el cálculo: secciones de columna, placa base y llave de corte. Las barras de anclaje y los electrodos se definen en los bloques `bolts` y `electrodes`.

## Pernos y electrodos propios (`bolts`, `electrodes`)

La librería integrada contiene los grados de perno y anclaje de AISC 360-22 Tabla J3.2 y los electrodos E70XX/E80XX. Para añadir un grado propio:

```json
"bolts": [
  {"name": "Perno del proyecto", "Fnt": "100 ksi", "Fnv_N": "60 ksi",
   "Fnv_X": "75 ksi", "Fu": "125 ksi", "Fy": "100 ksi"}
],
"electrodes": [
  {"name": "E90XX", "FEXX": "90 ksi"}
]
```

Después se referencian desde `rod_grade`, `base_plate.electrode` y `shear_lug.electrode`. Los nombres no pueden coincidir con los de la librería integrada.

## Perfiles por sus medidas

Donde un campo pide la designación de un perfil AISC se puede escribir también una con las medidas de la sección, en mm o, si termina en `in`, en pulgadas:

| Designación | Sección | Medidas, en su orden |
|---|---|---|
| `PL600X200X20X12` | I armada de tres placas, alas iguales | altura, ancho de ala, espesor de ala, espesor de alma |
| `RHS200X100X8`, `SHS150X8` | tubo rectangular y cuadrado | altura y ancho (o lado), espesor de diseño |
| `CHS168.3X8` | tubo redondo | diámetro exterior, espesor de diseño |
| `L100X75X8mm`, `2L100X75X8mm` | ángulo y ángulo doble (la unidad es obligatoria) | alas, espesor |
| `U200X75X11X8` | canal de alas paralelas | altura, ancho de ala, espesor de ala, espesor de alma |
| `T200X200X16X10` | T | altura, ancho de ala, espesor de ala, espesor de alma |

Las propiedades se calculan sin filetes (en los tubos, con esquinas de radio exterior 2t). En un tubo A500 el espesor de diseño es 0,93 veces el nominal. La I armada no usa las reglas que AISC reserva a los perfiles laminados: φ_v = 1,00 en el corte del alma (§G2.1(a)) y los límites de esbeltez de las alas de las Tablas B4.1a y B4.1b; en la opción sísmica toma R_y y R_t de placas. Las soldaduras entre las alas y el alma no se verifican. La I de alas distintas (`PI…`) y el cajón de placas (`BOX…`) se reconocen, pero estas conexiones no los admiten.

## Secciones propias (`sections`)

El bloque opcional `sections` guarda las secciones genéricas creadas desde la interfaz para que sigan disponibles al reabrir el proyecto. Cada elemento usa el mismo formato que una columna genérica (`type`, `name`, `d`, `bf`, `tf`, `tw`, `k_des`, `grade` para W; `type`, `shape`, `d`, `bf`, `t`, `grade` para HSS):

```json
"sections": [
  {"type": "W", "name": "COL-1", "d": "14 in", "bf": "10 in",
   "tf": "0.5 in", "tw": "0.3 in", "k_des": "1 in", "grade": "ASTM A992"}
]
```

La columna activa puede ser una etiqueta del catálogo AISC, una sección del bloque `sections` o un objeto de sección escrito directamente en `base_plate.column`.

## Placa base (`base_plate`)

La placa es rectangular. `N` va en la dirección del momento del eje fuerte (a lo largo del peralte de la columna) y `B` en la dirección perpendicular. Los anclajes forman dos filas paralelas a `B`, a ±`f` del eje de la columna.

```
            B
   ┌─────────────────┐
   │  o     o     o  │   ← fila de anclajes (rods_per_side), a +f
   │      ┌───┐      │
 N │      │col│      │   → momento del eje fuerte (M) a lo largo de N
   │      └───┘      │
   │  o     o     o  │   ← fila a −f
   └─────────────────┘
      └─rod_spacing─┘
```

| Campo | Por defecto | Significado |
|---|---|---|
| `connection_type` | `"exposed"` | Tipo de conexión: `exposed` (placa base expuesta) o `embedded` (base empotrada Tipo I o II, según `embedded_base.type`). Si se omite, se deduce de `embedded_base`. |
| `column` | (obligatorio) | Columna: etiqueta del catálogo AISC (`"W12X96"`) o sección genérica (ver más abajo). |
| `column_grade` | `"ASTM A992"` | Acero de la columna cuando `column` es una etiqueta del catálogo. |
| `N` | (obligatorio en `exposed`) | Largo de la placa, en la dirección del eje fuerte. |
| `B` | (obligatorio en `exposed`) | Ancho de la placa. |
| `tp` | (obligatorio en `exposed`) | Espesor de la placa. |
| `plate_grade` | `"ASTM A572 Gr. 50"` | Acero de la placa. |
| `electrode` | `"E70XX"` | Electrodo de la soldadura de ala; nombre de la librería integrada o de `electrodes`. |
| `pressure_model` | `"rectangular"` | Distribución de presiones: `rectangular` (DG1 §4.3) o `triangular` (DG1 Apéndice B.2). |
| `bearing_area_model` | `"plate"` | Área para el aplastamiento: `plate` (B × N) o `effective` (área efectiva bajo la columna, DG1 Apéndice B.3). |
| `fc` | (obligatorio) | Resistencia del concreto f'c (positiva). En los anclajes (ACI 318-19 §17.3.1) se usa como máximo 10 000 psi (69 MPa). |
| `A2_over_A1` | `1.0` | Relación entre el área de apoyo del concreto y el área de la placa, A2/A1 (1 a 4; un valor menor que 1 se rechaza). Aumenta la resistencia al aplastamiento según √(A2/A1) ≤ 2. |
| `bearing_area` | ninguno | Área de apoyo de la tuerca o placa embebida para la extracción del anclaje; si se omite, se usa la tuerca hexagonal pesada. |
| `pedestal_N`, `pedestal_B` | sin pedestal | Dimensiones del pedestal (en un pedestal circular, `pedestal_N` es el diámetro y `pedestal_B` se omite o es igual). Se usan en los planos y el modelo 3D y, si no se da `edges`, para deducir las distancias de los anclajes a los bordes (arrancamiento en tracción y corte, desprendimiento lateral). También limitan `A2_over_A1`: la verificación avisa si supera el valor que permite el pedestal. Sin pedestal ni `edges`, el concreto se toma ilimitado, como en una zapata. |
| `grout` | `"1.5 in"` | Espesor del mortero de nivelación. Se usa en los planos y en el brazo de la llave de corte. |
| `rod_diameter` | (obligatorio en `exposed`) | Diámetro de las barras de anclaje. |
| `rod_grade` | `"ASTM F1554 Gr. 36"` | Material de las barras. |
| `rods_per_side` | `2` | Barras en cada fila. |
| `f` | (obligatorio en `exposed`) | Distancia del eje de la columna a cada fila de anclajes. |

En la placa expuesta, `N`, `B`, `tp` y `f` deben ser positivos, `rods_per_side` al menos 1 y `rod_spacing`, `hef` y `grout` no negativos; el programa rechaza el proyecto en lugar de calcular con valores sin sentido físico.

| `rod_spacing` | `0` | Distancia entre las barras extremas de una fila. Con 0 o una sola barra por fila, el eje débil no tiene anclajes que trabajen a tracción. |
| `rod_bending_lever` | ninguno | Distancia desde el anclaje hasta el alma o ala que sirve de apoyo para la flexión de la placa por los anclajes (DG1 Ejemplos 4.7-3 y 4.7-7). Si se omite, no se hace esa verificación. |
| `reinforcement` | ninguno | Refuerzo de anclaje en tracción (ver más abajo). |
| `weak_base` | ninguno | Base sísmica débil con anclajes dúctiles (ver más abajo). |
| `embedded_base` | ninguno | Base empotrada tipo I o tipo II (DG1 Capítulo 5, ver más abajo). |
| `hef` | `0` | Empotramiento efectivo de los anclajes. Con 0 no se verifican el arrancamiento del concreto ni el empotramiento mínimo con llave de corte. |
| `pedestal_rebars` | `[]` | Barras longitudinales del pedestal: revisor de interferencias y armadura del pedestal (ver más abajo). |
| `pedestal` | ninguno | Diseño del pedestal como columna corta según ACI 318-19 (ver más abajo). |
| `edges` | `{}` | Distancias de los anclajes extremos a los bordes del concreto: `left`, `right` (en la dirección de B), `bottom` (desde la fila traccionada, en la dirección de N) y `top`. Si se da alguna, se usan estas y no las del pedestal; las omitidas se toman como lejanas. |
| `washer_thickness` | ninguno | Espesor de arandelas de placa soldadas a la placa base. Con arandelas soldadas, el corte se reparte entre todas las barras y se verifica la barra a tracción, corte y flexión. |
| `flange_weld` | ninguno | Tamaño de la soldadura de filete en las alas de la columna; si se da, se verifica para el momento. |
| `grout_pad` | `true` | Hay mortero bajo la placa; reduce la resistencia a corte del acero del anclaje (ACI 318-19 §17.7.1.2.1). |
| `friction_mu` | `0.4` | Coeficiente de fricción para el corte transmitido por fricción, entre 0 y 0,7. El 0,4 es el valor de la DG1 §4.3.5; con un valor mayor la memoria muestra el aviso `base_plate.friction_mu_note` para que se justifique. |
| `cracked` | `true` | Concreto fisurado (ACI 318-19 §17.6.2.5). |
| `seismic` | `false` | Opción sísmica: factor 0,75 en las resistencias del concreto en tracción: arrancamiento, extracción y desprendimiento lateral (ACI 318-19 §17.10.5.4). |
| `shear_lug` | ninguna | Llave de corte (ver más abajo). |

### Modelos de presión y área efectiva

- `pressure_model: "triangular"` usa la distribución lineal de presiones del Apéndice B.2 de la DG1. Se aplica a cada eje con compresión (`P > 0`); en el eje débil se intercambian las dimensiones de la placa y la columna. Las combinaciones con levantamiento siguen usando el modelo rectangular.
- `bearing_area_model: "effective"` usa el área efectiva bajo el perfil I (Apéndice B.3) para la capacidad de aplastamiento en compresión concéntrica. No se admite en HSS, con el modelo triangular, con momento ni con levantamiento.
- El HSS rectangular o cuadrado con momento usa el modelo rectangular con líneas de fluencia a 0,95 de las dimensiones exteriores; está validado contra el Ejemplo 2 del artículo del Steel Tube Institute (2024). El HSS circular con momento se rechaza porque no hay un ejemplo publicado que lo valide.
- Los valores por defecto son `rectangular` y `plate`, por lo que los proyectos existentes no cambian.

### Columna del catálogo

`"column": "W14X90"` toma las dimensiones de la base de datos de perfiles AISC v16, incluida en el programa. Admite perfiles W, M, S, HP, HSS y PIPE. Para HSS y PIPE, seleccione el grado `ASTM A500 Gr. C (rectangular)` o `ASTM A500 Gr. C (round)` en `column_grade`; el grado por defecto `ASTM A992` es solo para perfiles I.

### Columna W genérica

```json
"column": {"type": "W", "name": "COL-1", "d": "450 mm", "bf": "300 mm",
           "tf": "9.65 mm", "tw": "6.35 mm", "k_des": "20 mm", "grade": "ASTM A572 Gr. 50"}
```

`type` (`"W"`), `name`, `d`, `bf`, `tf`, `tw`, `k_des` (por defecto 0) y `grade` (obligatorio). El material debe ser un nombre de la librería integrada o de `materials`.

### Columna HSS genérica

```json
"column": {"type": "HSS", "shape": "rectangular", "d": "12 in", "bf": "8 in", "t": "0.5 in",
           "grade": "ASTM A500 Gr. C (rectangular)"}
```

| Campo | Significado |
|---|---|
| `type` | `"HSS"`. |
| `name` | Nombre para la memoria (opcional). |
| `shape` | `rectangular` (por defecto), `square` o `round`. |
| `d` | Peralte exterior, o diámetro exterior si es `round`. |
| `bf` | Ancho exterior; obligatorio en `rectangular`, se omite en `square` y no se admite en `round`. |
| `t` | Espesor de pared. |
| `grade` | Acero; obligatorio. Nombre de la librería integrada o de `materials`. |

Las líneas de fluencia de la placa en compresión están a 0,95 de las dimensiones exteriores para HSS rectangular o cuadrada, y a 0,8 del diámetro para HSS circular (DG1 §4.3.3). El HSS rectangular o cuadrado con momento está validado contra el Ejemplo 2 del Steel Tube Institute (2024); el HSS circular con momento se rechaza.

### Refuerzo de anclaje (`reinforcement`)

Cuando el arrancamiento del concreto en tracción no alcanza, se puede definir un refuerzo desarrollado a ambos lados de la superficie de falla: gancho arriba y barra recta abajo (ACI 318-19 §17.5.2.1, DG1 4.7-15):

```json
"reinforcement": {
  "bars": "4 #6",
  "area": "1.76 in**2",
  "fy": "60 ksi",
  "db": "0.75 in",
  "clear_cover": "2 in",
  "anchor_to_bar": "2.83 in",
  "le": "15.2 in",
  "hook_spacing": "8 in",
  "side_cover": "6 in"
}
```

| Campo | Por defecto | Significado |
|---|---|---|
| `bars` | `""` | Etiqueta para la memoria. |
| `area` | (obligatorio) | Área total de refuerzo. |
| `fy` | (obligatorio) | Fluencia del refuerzo. |
| `db` | (obligatorio) | Diámetro de la barra. |
| `clear_cover` | `"2 in"` | Recubrimiento libre; se usa en el empotramiento y en el desarrollo recto. |
| `anchor_to_bar` | (obligatorio) | Distancia horizontal del anclaje a la barra. |
| `le` | (obligatorio) | Longitud de desarrollo recta disponible bajo el plano de falla. |
| `hook_spacing` | (vacío) | Separación centro a centro entre barras con gancho. Con s ≥ 6 db, ψr = 1.0. |
| `side_cover` | (vacío) | Recubrimiento lateral normal al plano del gancho. Con 6 db o más, ψo = 1.0. |
| `tied` | `false` | Estribos alrededor de los ganchos con A_th ≥ 0.4 A_hs: ψr = 1.0 aunque s < 6 db. |
| `in_core` | `false` | Gancho que termina dentro del núcleo del pedestal: ψo = 1.0 si `side_cover` ≥ 2.5 in. |

ACI 318-19 Tabla 25.4.3.2: sin estas condiciones ψr = 1.6 y ψo = 1.25, y l_dh es el doble. Un campo vacío cuenta como condición no cumplida. Las reducciones se aplican solo a barras No. 11 o menores. En el ejemplo 4.7-15 de la DG1 las barras están a más de 6 db y con recubrimiento lateral de al menos 6 db, por eso usa ψr = ψo = 1.0.

Si se define refuerzo, la verificación de arrancamiento del concreto se sustituye por las comprobaciones de capacidad, desarrollo del gancho, desarrollo recto y empotramiento del refuerzo.

### Base sísmica débil (`weak_base`)

Base con barras de anclaje de sección reducida (upset-thread) que fluyen antes que los estados no dúctiles (DG1 §6.4, ejemplo 6.4-1):

```json
"weak_base": {
  "reduced_diameter": "0.75 in",
  "stretch_length": "8 in",
  "Rt": 1.2
}
```

| Campo | Por defecto | Significado |
|---|---|---|
| `reduced_diameter` | (obligatorio) | Diámetro de la sección reducida. |
| `stretch_length` | (obligatorio) | Longitud de estiramiento disponible. |
| `Rt` | `1.2` | Factor de sobrerresistencia del acero. |

La verificación es LRFD, requiere el modelo de presión rectangular, no admite momento débil y exige un grado de barra con `Fy` definido (por ejemplo F1554). La capacidad de los estados no dúctiles se comprueba con `n Rt T_red`.

### Base empotrada (`embedded_base`)

En los dos tipos de la DG1 Capítulo 5 la columna se empotra en el cimiento y el momento se resiste por apoyo horizontal del concreto sobre las alas; no hay placa base expuesta. Se eligen con `type` según el cimiento bajo la placa embebida (DG1 §5.2):

- **Tipo I** (`"type": "I"`, por defecto): el cimiento bajo la placa embebida no se diseña para cargas verticales (o no hay placa embebida). Las placas de apoyo frontal se apoyan en la cara superior del cimiento y transmiten la compresión axial (ejemplo 5.3-1).
- **Tipo II** (`"type": "II"`): el cimiento bajo la placa embebida sí se diseña para cargas verticales. La placa embebida es obligatoria y transmite toda la carga axial; no hay placas de cara. El detalle de una placa base expuesta con un bloque de concreto vertido encima (*blockout*) no es un Tipo II: la DG1 normalmente desprecia la flexión del bloque y lo trata en el Apéndice C.

```json
"connection_type": "embedded",
"embedded_base": {
  "type": "I",
  "embedment": "22 in",
  "foundation_width": "60 in",
  "face_plate_thickness": "1 in",
  "face_plate_weld": "5/16 in",
  "beta1": 0.85,
  "base_plate_width": "30 in",
  "base_plate_thickness": "1 in",
  "rebar_top": {"area": "1.0 in**2", "fy": "60 ksi", "depth": "5 in"},
  "rebar_bottom": {"area": "0.8 in**2", "fy": "60 ksi", "depth": "18 in"},
  "damage_limit": false
}
```

| Campo | Por defecto | Significado |
|---|---|---|
| `type` | `"I"` | `I`: cimiento bajo la placa embebida no diseñado para carga vertical; `II`: diseñado para carga vertical. |
| `embedment` | (obligatorio) | Profundidad de empotramiento de la columna en el concreto. |
| `foundation_width` | (obligatorio) | Ancho del cimiento en la dirección del momento. |
| `face_plate_thickness` | obligatorio en Tipo I | Espesor de las placas de apoyo frontal. No se usa en el Tipo II. |
| `face_plate_weld` | ninguno | Tamaño del filete de las placas de cara a la columna (Tipo I). Si se omite, no se verifica y se supone CJP o un detalle que desarrolla la placa. |
| `beta1` | `0.85` | Factor del bloque de compresión del concreto, β1. |
| `base_plate_width` | ninguno (obligatorio en Tipo II) | Ancho B de la placa embebida del fondo (cuadrada). Si se define, `b_j = (b_f + B)/2`. |
| `base_plate_thickness` | ninguno | Espesor de la placa embebida; obligatorio junto con `base_plate_width`. |
| `rebar_top` | ninguno | Refuerzo horizontal superior: `area`, `fy` y `depth`. |
| `rebar_bottom` | ninguno | Refuerzo horizontal inferior: `area`, `fy` y `depth`. |
| `damage_limit` | `false` | Aplica el factor adicional 0,8 sobre `M_HB` para limitar el daño. |

Cada capa de refuerzo horizontal se define con:

| Campo | Significado |
|---|---|
| `area` | Área total de la capa. |
| `fy` | Fluencia del refuerzo. |
| `depth` | Profundidad bajo la cara superior del cimiento. |

En la base empotrada no son necesarios `N`, `B`, `tp`, `rod_diameter` ni `f`: la verificación ejecuta solo los estados de la base empotrada.

Alcance implementado:

- **Tipo I:** momento por apoyo horizontal (Ec. 5-6), aplastamiento y espesor de las placas de cara, espesor sísmico mínimo `máx(0,75 t_w, 3/8 in)`, soldadura de las placas de cara si se da `face_plate_weld`, y, con placa embebida, su aplastamiento y flexión por la carga axial. Con levantamiento neto exige placa embebida y verifica su flexión, el arrancamiento del concreto (h_ef = `embedment`) y la extracción.
- **Tipo II** (versión conservadora): momento por apoyo horizontal (Ec. 5-6) con `b_j` de la placa embebida; el momento por apoyo vertical M_VB se toma igual a cero, porque la DG1 no da un método definitivo y advierte que con refuerzo horizontal soldado puede ser casi nulo. La placa embebida se verifica a aplastamiento y flexión con la compresión, y a flexión, arrancamiento y extracción con el levantamiento. Sin refuerzo horizontal, la traza informa la fuerza de arrancamiento F_t de la Ec. 5-9 (escenario 1), sin usarla.
- Solo LRFD, perfiles I y eje fuerte. No admite momento débil, llave de corte, base débil ni combinaciones ASD.

### Pedestal diseñado como columna (`pedestal`)

Con este bloque el pedestal se verifica como columna corta con estribos según ACI 318-19. Necesita `pedestal_N`, `pedestal_B` (o solo `pedestal_N` si es circular) y las barras longitudinales en `pedestal_rebars`:

```json
"pedestal_N": "36 in",
"pedestal_B": "36 in",
"pedestal": {
  "shape": "rectangular",
  "height": "4 ft",
  "fy": "60 ksi",
  "tie_diameter": "0.5 in",
  "tie_spacing": "12 in"
}
```

| Campo | Por defecto | Significado |
|---|---|---|
| `shape` | `"rectangular"` | `rectangular` o `round`. Otras formas se rechazan con un mensaje: deben verificarse aparte. En `round`, `pedestal_N` es el diámetro. |
| `height` | (obligatorio) | Altura desde la zapata hasta la cara superior del pedestal. El momento de diseño en la base es `M + V·height`. |
| `fy` | `"60 ksi"` | Fluencia de las barras longitudinales. |
| `tie_diameter` | ninguno | Diámetro de los estribos; sin estribos, V_s = 0 y V_c usa la Ec. (c) de la Tabla 22.5.5.1. |
| `tie_spacing` | ninguno | Separación de los estribos; obligatoria junto con `tie_diameter`. |
| `tie_fy` | `"60 ksi"` | Fluencia de los estribos (se limita a 60 ksi en corte). |
| `tie_legs` | `2` | Ramas del estribo que cruzan cada plano de corte. |
| `min_ratio` | `0.01` | Cuantía longitudinal mínima ρ_g (ACI 318-19 §10.6.1.1). |
| `lightweight` | `1.0` | Factor λ del concreto. |

Verificaciones (solo combinaciones LRFD): esbeltez del pedestal (h/b ≤ 3), cuantías mínima y máxima, resistencia axial, flexocompresión por compatibilidad de deformaciones (con momento en ambos ejes, contorno lineal), corte en cada dirección con carga y separación de estribos. En el pedestal circular, las distancias al borde de los anclajes son las del rectángulo inscrito en el círculo y `A2_over_A1` se limita con el rectángulo semejante inscrito.

### Barras del pedestal (`pedestal_rebars`)

Posiciones en planta de las barras longitudinales del pedestal, respecto al eje de la columna. `x` va en la dirección de `N` y `y` en la de `B`:

```json
"pedestal_rebars": [
  {"x": "-7 in", "y": "7 in", "diameter": "0.75 in"},
  {"x": "7 in", "y": "-7 in", "diameter": "0.75 in"}
]
```

| Campo | Significado |
|---|---|
| `x` | Posición en la dirección de `N`. |
| `y` | Posición en la dirección de `B`. |
| `diameter` | Diámetro de la barra. |

El revisor comprueba que las barras de anclaje no choquen con estas barras. Si la lista está vacía, no se ejecuta esa comprobación. Con el bloque `pedestal`, estas barras son además la armadura longitudinal del pedestal; se dibujan en el plano y en el modelo 3D.

### Llave de corte (`shear_lug`)

Una placa soldada bajo la placa base que transmite el corte al concreto por aplastamiento.

```json
"shear_lug": {"width": "200 mm", "embedment": "75 mm", "thickness": "25 mm", "weld": "8 mm",
              "direction": "strong", "grade": "ASTM A572 Gr. 50", "ca1": "400 mm", "ca2": [null, "300 mm"]}
```

| Campo | Por defecto | Significado |
|---|---|---|
| `width` | (obligatorio) | Ancho b_sl, perpendicular al corte. |
| `embedment` | (obligatorio) | Profundidad h_sl dentro del concreto, bajo el mortero. Al aplastamiento apoya solo hasta 2 t_sl (ACI 318-19 §17.11.2.1.1). |
| `thickness` | (obligatorio) | Espesor de la llave. |
| `weld` | (obligatorio) | Tamaño de las soldaduras de filete, una en cada cara. |
| `direction` | `"strong"` | `strong`: resiste el corte en la dirección de N (V). `weak`: en la dirección de B (V_weak). `both`: llave en cruz, resiste ambos. |
| `grade` | `"ASTM A572 Gr. 50"` | Acero de la llave. |
| `electrode` | `"E70XX"` | Electrodo de la soldadura de la llave. |
| `ca1` | sin verificar | Distancia al borde del concreto en la dirección del corte; si se da, se verifica el arrancamiento del concreto hacia ese borde. |
| `ca2` | `[null, null]` | Distancias a los bordes a cada lado de la llave (`null`: lejano). |

La componente del corte que no toma la llave sigue yendo a fricción o a los anclajes. Ver la [documentación técnica](../tecnico/03-placa-base.md#llave-de-corte).

## Conexión de corte (`shear_connection`)

Conexión del extremo de una viga a una columna o a una viga principal (Manual AISC Partes 9, 10 y 12). Un proyecto tiene `shear_connection` **o** `base_plate`, nunca los dos. Se calcula con `openconex shear` o en la ventana de conexiones de corte de la interfaz.

```json
"shear_connection": {
  "type": "single_plate",
  "beam": "W16X50",
  "support": "W14X90",
  "support_element": "flange",
  "bolt": {"diameter": "3/4 in"},
  "rows": 4, "spacing": "3 in", "length": "11.5 in", "thickness": "1/4 in",
  "lev": "1.25 in", "leh": "1.5 in", "a": "3 in", "weld": "3/16 in"
}
```

| Campo | Por defecto | Significado |
|---|---|---|
| `type` | (obligatorio) | `double_angle`, `single_plate`, `extended_single_plate`, `end_plate`, `seated`, `stiffened_seat` o `skewed_bent_plate`. |
| `beam` | (obligatorio) | Viga: etiqueta W del catálogo AISC o sección W genérica (como la columna W genérica). |
| `beam_grade` | `ASTM A992` | Acero de la viga del catálogo. |
| `support` | (obligatorio) | Columna o viga principal: etiqueta del catálogo o sección W genérica. Los asientos soldados (`seated` con `support_weld`, `stiffened_seat` con placa) aceptan también una columna HSS rectangular o cuadrada del catálogo (`HSS10X10X1/2`). |
| `support_grade` | `ASTM A992` | Acero del apoyo del catálogo (en una HSS, `ASTM A992` se toma como A500 Gr. C). |
| `support_element` | `flange` | Parte del apoyo a la que se une: `flange` (ala) o `web` (alma); define el espesor del apoyo. En un asiento sobre columna HSS: `flange` es la cara de ancho B y `web` la de ancho H. |
| `grade` | `ASTM A572 Gr. 50` | Acero de la placa, los ángulos o el rigidizador. |
| `electrode` | `E70XX` | Electrodo de las soldaduras. |
| `bolt` | ¾ in A325-N, agujero estándar | Pernos: `diameter`, `grade`, `threads` (`N` incluidas, `X` excluidas) y `hole` (`STD`, `OVS`, `SSL`, `LSL`). |
| `deformation_considered` | `true` | Aplastamiento con deformación en servicio considerada (2,4 d t F_u); `false` usa 3,0 d t F_u. |
| `cope` | — | Destaje de la viga (ver abajo). |
| `rows` | — | Pernos por línea vertical; en la placa de extremo, filas de dos pernos. |
| `lines` | `1` | Placa extendida: líneas verticales de pernos (1 o 2). |
| `spacing` | — | Separación vertical entre pernos. |
| `gage` | — | Placa extendida: separación entre líneas. Doble ángulo con tracción: gramil entre las alas salientes. |
| `length` | — | Largo de la placa, los ángulos, el asiento o el rigidizador. |
| `thickness` | — | Espesor de la placa, los ángulos, el asiento o el rigidizador. |
| `lev` | — | Distancia vertical del perno extremo al borde. |
| `leh` | — | Distancia horizontal al borde de la placa; en el doble ángulo, en el ala sobre el alma de la viga. |
| `leh_support` | — | Doble ángulo: distancia horizontal al borde en las alas salientes. |
| `a` | — | Placa simple: distancia de la soldadura a la (primera) línea de pernos. |
| `weld` | — | Soldadura de la placa, la placa de extremo o el rigidizador. |
| `support_weld` | — | Doble ángulo: soldaduras al apoyo (soldaduras B). Asiento: soldadura del ala vertical. |
| `beam_weld` | — | Doble ángulo: soldaduras al alma de la viga (soldaduras A). |
| `beam_leg` | — | Doble ángulo: ancho del ala sobre el alma de la viga (con `beam_weld`). |
| `outstanding_leg` | — | Doble ángulo: ancho de las alas salientes (soldaduras B y tracción). |
| `beam_leh` | - | Distancia del extremo de la viga a los pernos, para el desgarro del alma con tracción. |
| `offset` | - | Doble ángulo: desplazamiento entre los ejes de dos vigas que comparten la fila de pernos del apoyo (II.A-9). |
| `skew` | - | Placa doblada: esviaje tal como se escribe en el plano (por ejemplo, `6:12`); informativo. |
| `row_distance` | - | Placa doblada: distancia entre las dos filas verticales de pernos. |
| `load_offset` | - | Placa doblada: distancia de la línea de carga a la fila de pernos de la placa B. |
| `share_a` | - | Placa doblada: fracción de carga de la placa A; si se omite, se deduce de `load_offset/row_distance`. |
| `share_b` | - | Placa doblada: fracción de carga de la placa B; alternativa a `share_a`. |
| `plate_a_width` | - | Placa doblada: ancho de la placa A (plano y 3D). |
| `plate_b_width` | - | Placa doblada: ancho de la placa B (plano y 3D). |
| `plate_a_leg` | - | Placa doblada: ala soldada de la placa A a lo largo del alma de la viga. |
| `plate_b_leg` | - | Placa doblada: ala soldada de la placa B a lo largo del alma de la viga. |
| `bend_radius` | - | Placa doblada: radio interior de doblez. |
| `weld_return` | - | Placa doblada: longitud de los retornos superior e inferior de la soldadura en C. |
| `weld_offset` | - | Placa doblada: distancia de la soldadura vertical a la línea de carga. |
| `leg` | — | Asiento: ala horizontal. |
| `vertical_leg` | — | Asiento soldado: ala vertical. |
| `bolts` | `4` | Asiento apernado: pernos del ala vertical. Con `spacing` (paso de las filas de dos pernos), las filas inferiores comprueban el desgarre hacia la fila de arriba. |
| `bearing_length` | — | Asiento: longitud de apoyo usada en la flexión del ala (por defecto, la mínima requerida). |
| `width` | — | Asiento rigidizado: ancho W del rigidizador. |
| `two_sided` | `false` | Asiento rigidizado: asientos a ambos lados del alma del apoyo. |
| `stiffener` | `plate` | Asiento rigidizado: `plate` (placa soldada al apoyo) o `angles` (par de ángulos apernados, Manual Tabla 10-7). Con `angles`, `width` y `thickness` son el ala saliente y el espesor de cada ángulo, `length` su largo, `rows` los pernos de cada ángulo, `spacing` su paso, `lev` el extremo superior de los ángulos al primer perno, `vertical_leg` el ala contra el apoyo y `gage` la distancia del talón a la fila de pernos. |
| `column_compression` | 0 | Asiento soldado a una columna HSS: compresión axial de la columna en el asiento; reduce la pared con Q_f (AISC 360-22 §K1.3). |
| `column_moment` | 0 | Asiento soldado a una columna HSS: momento de la columna que comprime la cara del asiento (Q_f). |
| `beam_bolts` | W/2 | Asiento rigidizado en el alma de una columna: distancia de la cara del alma a los pernos de la viga en el asiento (criterio de punzonado del Manual). |
| `seat_plate_width` | W + 1 in | Asiento rigidizado: ancho de la placa de asiento. |
| `seat_plate_thickness` | `3/8 in` | Asiento rigidizado: espesor de la placa de asiento. |
| `seat_plate_weld` | `5/16 in` | Asiento rigidizado: soldadura de la placa de asiento al rigidizador. |
| `top_angle_leg` | `4 in` | Asiento: ala del ángulo superior de estabilidad. |
| `top_angle_thickness` | `1/4 in` | Asiento: espesor del ángulo superior. |
| `top_angle_length` | `4 in` | Asiento: largo del ángulo superior a lo largo de la viga. |
| `top_angle_bolts` | `2` | Asiento apernado: pernos por ala del ángulo superior. |
| `top_angle_weld` | `3/16 in` | Asiento soldado: soldadura del ángulo superior al apoyo. |
| `beam_area` | — | Área bruta de una viga genérica, para las verificaciones de la viga con tracción. |

Campos que necesita cada tipo:

| `type` | Campos obligatorios |
|---|---|
| `double_angle` | `rows`, `spacing`, `length`, `thickness`, `lev`; `leh` o `beam_weld` + `beam_leg`; `leh_support` o `support_weld` + `outstanding_leg` |
| `single_plate` | `rows`, `spacing`, `length`, `thickness`, `lev`, `leh`, `a`, `weld` |
| `extended_single_plate` | los de `single_plate`; con `lines: 2`, también `gage` |
| `end_plate` | `rows`, `spacing`, `length`, `thickness`, `lev`, `leh`, `weld` |
| `seated` | `length`, `thickness`, `leg`; con `support_weld`, también `vertical_leg` |
| `stiffened_seat` | `width`, `length`, `thickness`; con `stiffener: plate`, también `weld`; con `stiffener: angles`, también `rows`, `spacing`, `lev`, `vertical_leg`, `gage` |
| `skewed_bent_plate` | `rows`, `spacing`, `length`, `thickness`, `lev`, `leh`, `weld`, `weld_return`, `weld_offset`, y `share_a` o (`row_distance` + `load_offset`) |

### Destaje de la viga (`cope`)

| Campo | Por defecto | Significado |
|---|---|---|
| `c` | (obligatorio) | Largo del destaje. |
| `dc` | (obligatorio) | Profundidad del destaje del ala superior. |
| `dc_bottom` | `0` | Profundidad del destaje del ala inferior. |
| `setback` | `0.5 in` | Holgura entre el apoyo y el extremo de la viga; la reacción actúa a e = c + holgura. |
| `lev` | - | Del borde del destaje al primer perno; con `leh` activa el bloque de corte del alma. |
| `leh` | - | Del extremo de la viga a la línea de pernos (sin descontar la tolerancia de ¼ in, que se resta sola). |
| `doubler` | - | Placa doble de refuerzo (AISC II.A-6 C): `thickness`, `depth`, `gap`, `weld`. |
| `stiffener` | - | Rigidizador longitudinal (AISC II.A-6 D): `width`, `thickness`, `weld`, `length`. |

El refuerzo solo se admite en un destaje superior (`dc_bottom = 0`). La placa doble se coloca a `gap` de la línea del destaje; el rigidizador se suelda a lo largo de esa línea. La memoria incluye las comprobaciones de flexión, corte, esbeltez y soldadura.

### Cargas de una conexión de corte

Cada caso lleva solo `V` (reacción vertical) y `P` (fuerza axial, **tracción negativa**, como en la placa base). `M`, `V_weak` y `M_weak` no se admiten. La tracción se verifica en la placa simple, la placa simple extendida y el doble ángulo apernado. La compresión (`P` > 0) se verifica en la placa simple y la placa extendida: la placa se comprueba a pandeo como voladizo desde la soldadura (K = 1,2, L = `a`) en lugar de la tracción. En los demás tipos aparecen como verificaciones que no cumplen (`shear_connection.axial_unsupported`, `shear_connection.axial_compression`).

## Conexión de momento (`moment_connection`)

Conexión de momento totalmente restringida de una viga al ala de una columna (Manual AISC Partes 9 a 12, ejemplos II.B-1 a II.B-3) o placa de extremo de momento enrasada o extendida (AISC Design Guide 16). Se calcula con `openconex moment` o en la ventana de conexiones de momento de la interfaz. Cada caso de carga lleva `V` (corte del extremo de la viga), `M` (momento del extremo de la viga) y, opcional, `P` (axial de la viga, positiva en compresión). La placa de extremo reparte `P` entre las filas de pernos; los demás tipos suman |P|/2 a la fuerza de cada ala (Manual Parte 12), salvo en la zona de panel.

| Campo | Por defecto | Significado |
|---|---|---|
| `type` | (obligatorio) | `bolted_flange_plate` (placas de ala apernadas), `welded_flange_plate` (placas de ala soldadas), `welded_flange` (alas soldadas con penetración completa) o `end_plate` (placa de extremo de momento). |
| `beam` | (obligatorio) | Viga: etiqueta W del catálogo o W genérica. |
| `beam_grade` | `ASTM A992` | Acero de la viga del catálogo. |
| `column` | (obligatorio) | Columna: etiqueta W del catálogo o W genérica; la conexión va a su ala. |
| `column_grade` | `ASTM A992` | Acero de la columna del catálogo. |
| `grade` | `ASTM A572 Gr. 50` | Acero de las placas. |
| `electrode` | `E70XX` | Electrodo. |
| `web` | — | Placa del alma (ver abajo); obligatoria salvo en `end_plate`. |
| `end_plate` | — | `end_plate`: la placa de extremo (ver abajo). |
| `top` | — | Placa de ala. Apernadas: ambas placas (salvo que se dé `bottom`). Soldadas: la superior (de tracción). |
| `bottom` | — | Soldadas: la placa inferior (de compresión). Apernadas: opcional. |
| `bolt` | — | Apernadas: pernos de ala (`diameter`, `grade`, `threads`, `hole`). |
| `rows` | `0` | Apernadas: pernos en cada una de las dos líneas. |
| `spacing` | — | Apernadas: separación de los pernos de ala. |
| `gage` | — | Apernadas: gramil entre las dos líneas. |
| `plate_lev` | — | Apernadas: del extremo de la placa al primer perno. |
| `beam_lev` | — | Apernadas: del extremo de la viga al primer perno (sin descontar la tolerancia). |
| `underrun` | `0.25 in` | Tolerancia de longitud de la viga. |
| `deformation_considered` | `true` | Aplastamiento con deformación en servicio considerada. |
| `column_near_end` | `false` | Fuerza de ala cerca del extremo de la columna: aplica todas las reducciones de extremo de §J10, sin mirar la distancia. |
| `column_end_distance` | — | Distancia del extremo de la columna a la cara exterior del ala de la viga que se verifica. Con ella no se usa `column_near_end`, y cada estado límite se reduce solo dentro de su propio límite: flexión del ala, 10t_f; fluencia del alma, d_c; aplastamiento y pandeo del alma, d_c/2. Dé la distancia al ala más cercana al extremo; si una placa de tope rigidiza la columna a esa altura, dé la distancia a la otra ala (el programa no verifica la placa de tope). |
| `two_sided` | `false` | Vigas a ambos lados de la columna (pandeo del alma, §J10.5). |
| `support` | `flange` | Cara de la columna: `flange` (ala, eje fuerte) o `web` (alma, eje débil; solo `welded_flange`, con `top` y `bottom` como placas de conexión, o `bolted_flange_plate`; sin zona de panel ni rigidizadores). |
| `plate_extension` | `3/4 in` | Alma de la columna: prolongación de las placas más allá de las puntas de las alas. |
| `panel_zone` | `false` | Verifica la zona de panel de la columna (§J10.6) con `column_V` y `column_P` de los casos. La demanda es la fuerza de ala (de las dos vigas con `two_sided`) menos el corte de piso. |
| `seismic` | — | Opción sísmica precalificada (AISC 358-22): ver [más abajo](#opción-sísmica-precalificada-seismic). |
| `access_hole` | — | `welded_flange`: agujero de acceso del alma de la viga en las soldaduras CJP de ala (`length` desde el pie de la preparación, `height`, `radius`, por defecto `3/8 in`); se verifica contra AISC 360-22 §J1.6. En WUF-W, AISC 358 §8.7 exige además la geometría de AWS D1.8 §6.11.1.2, que el programa no verifica. |
| `panel_zone_inelastic` | `false` | El análisis de estabilidad considera la deformación de la zona de panel (Ec. J10-11 y J10-12). |
| `doubler_plate` | — | Espesor total de las dobles placas del alma en la zona de panel (acero `grade`): suma 0,60 F_y d_c t_d a la resistencia. |
| `continuity_plate` | — | Espesor de los rigidizadores transversales (placas de continuidad) de la columna, un par a la altura de cada ala de la viga, del acero `grade`. Con ellos las verificaciones locales de la columna pasan a no aplicables y se verifican los rigidizadores (AISC DG13); en placas de extremo, el ala de la columna se verifica rigidizada (DG4). |
| `continuity_plate_width` | (b_fc − t_wc)/2 | Ancho b_s de cada rigidizador. |
| `continuity_plate_clip` | `3/4 in` | Recorte de esquina de los rigidizadores. |
| `continuity_plate_full_depth` | `true` | Rigidizadores de altura completa; con `false`, de altura parcial. |
| `continuity_plate_length` | — | Largo de los rigidizadores; si no se da, la altura libre del alma (completa) o su mitad (parcial). |
| `continuity_plate_weld` | — | Filete doble de los rigidizadores a las alas de la columna; sin él, penetración completa. |
| `continuity_plate_web_weld` | — | Filete doble de los rigidizadores al alma; sin él no se verifica esa soldadura. |
| `doubler_weld` | — | Filete de la doble placa a las alas de la columna (bisel igual al espesor); sin él, penetración completa. |

Placa del alma (`web`): `bolt`, `rows`, `spacing`, `length`, `thickness`, `lev` (del borde de la placa al perno inferior), `leh` (de la línea de pernos al borde) y `weld` (filete a cada lado, en la columna).

Placa de ala (`top`, `bottom`): `width`, `thickness`, `weld_to_column` (filete a cada lado, en la columna; en las placas apernadas al ala de la columna puede omitirse: penetración completa, CJP), `unbraced_length` (longitud para la compresión: la separación entre pernos o la longitud libre hasta las soldaduras), y en las placas soldadas `weld_to_beam`, `weld_length` (largo de cada soldadura longitudinal) y `transverse_weld` (soldadura también en el extremo de la placa).

### Placa de extremo de momento (`end_plate`)

Placa soldada al extremo de la viga y apernada al ala de la columna, con dos pernos por fila (AISC Design Guide 16). El acero de la placa es `grade`.

| Campo | Por defecto | Significado |
|---|---|---|
| `layout` | (obligatorio) | Configuración: `flush_2`, `flush_4`, `flush_4_stiffened_between`, `flush_4_stiffened_inside` (enrasadas, DG16 Tablas 3-2 a 3-5) o `extended_4` (4E), `extended_4_stiffened` (4ES), `extended_1_2`, `extended_1_3`, `extended_1_3_stiffened` (extendidas, Tablas 4-2 a 4-6) o `extended_8_stiffened` (8ES, AISC Design Guide 4, Tabla 3.3: dos filas exteriores separadas `pb`). |
| `bolt` | `3/4 in` A325 | Pernos (`diameter`, `grade`, `threads`, `hole`). |
| `width` | (obligatorio) | Ancho b_p de la placa (la Guía limita el ancho efectivo a b_f + 1 in). |
| `thickness` | (obligatorio) | Espesor t_p. |
| `gage` | (obligatorio) | Gramil g entre las dos líneas de pernos. |
| `pf` | (obligatorio) | p_f (enrasadas) o p_f,i (extendidas): de la primera fila interior a la cara interior del ala de tracción. |
| `pb` | — | Separación entre filas interiores (y entre las exteriores en `extended_8_stiffened`); obligatoria con dos o más filas interiores (`flush_4*`, `extended_1_2`, `extended_1_3*`, `extended_8_stiffened`). |
| `pf_o` | — | Extendidas: de la fila exterior a la cara exterior del ala de tracción. |
| `pext` | — | Extendidas: extensión de la placa más allá de la cara exterior del ala. |
| `ps_o`, `stiffener_thickness` | — | `flush_4_stiffened_between`: de la fila exterior al rigidizador y espesor t_s del rigidizador (p_s,i = p_b − p_s,o − t_s). |
| `stiffener_thickness` | t_w de la viga | `extended_4_stiffened`, `extended_8_stiffened`, `extended_1_3_stiffened`: espesor t_s del rigidizador de la extensión (acero `grade`). |
| `stiffener_length` | h_st/tan 30° | Largo L_st del rigidizador de la extensión a lo largo del ala (h_st = `pext`). |
| `stiffener_plate_weld`, `stiffener_flange_weld` | — (CJP) | Filete a cada lado del rigidizador de la extensión, a la placa de extremo y al ala de la viga. Omitidos: soldadura de penetración completa. |
| `ps` | — | `flush_4_stiffened_inside`: de la fila al rigidizador. |
| `snug_tight` | `false` | Pernos con apriete ajustado (solo A325): T_b es el 75 %, 50 %, 37,5 % o 25 % de la pretensión de la Tabla J3.1 según el diámetro (≤ 5/8, 3/4, 7/8, ≥ 1 in). |
| `pretension` | — | Pretensión T_b propia en lugar de la Tabla J3.1 (pernos métricos: si no se da, 0,7 P_t). |
| `web_weld` | — | Filete a cada lado del alma; sin él, penetración completa (no se verifica). |
| `flange_weld` | — | Filete en las alas; sin él, penetración completa que desarrolla el ala. |
| `weld_reinforcement` | — | Soldadura de penetración completa en las alas: lado del filete de refuerzo, para N = t_f + 2w en el alma de la columna (DG4 paso 16). Con `flange_weld`, N = t_f + 0,707 w. |
| `symmetric` | `true` | Misma disposición de pernos en ambas alas (momento reversible); con `false`, dos pernos en el ala de compresión, como en los modelos de fuerzas de la Guía. |

Las dimensiones probadas en los ensayos están en las Tablas 3-6 y 4-7 de la Guía; fuera de ese rango el mecanismo puede cambiar (el programa no las limita).

### Opción sísmica precalificada (`seismic`)

Bloque opcional de `moment_connection` para pórticos especiales (SMF) e intermedios (IMF) con conexiones precalificadas de AISC 358-22 (diseño por capacidad, solo LRFD). Además de las verificaciones de cada combinación con los momentos del análisis, se agregan una vez, en la combinación `AISC 358`, las verificaciones con el momento probable de la rótula M_pr = C_pr R_y F_y Z_e y el momento en la cara de la columna M_f = M_pr + V_h S_h ([catálogo](../tecnico/04-verificaciones.md#conexiones-sísmicas-precalificadas-connectionsmomentseismicpy)). Cada conexión exige un tipo de conexión de momento al ala de la columna (`support: flange`):

| `connection` | `type` que exige | Notas |
|---|---|---|
| `rbs` | `welded_flange` | Sección reducida de viga (Cap. 5); necesita `rbs_a`, `rbs_b` y `rbs_c`. |
| `wuf_w` | `welded_flange` | Ala soldada sin refuerzo y alma soldada (Cap. 8); C_pr = 1,4 y rótula en la cara de la columna. Con `web`, la placa simple debe tener al menos el espesor del alma de la viga y su soldadura a la columna debe resistir 0,6 R_y F_yp h_p t_p. |
| `bfp` | `bolted_flange_plate` | Placas de ala apernadas (Cap. 7); necesita `bfp_s1`. Usa las placas, los pernos y las distancias de la conexión. Las placas deben ser `ASTM A36` o `ASTM A572 Gr. 50` y los pernos A490 o F2280 con `threads: X`; si no, el proyecto da error. Las placas de ala van a la columna con penetración completa (§7.4.2): omita `weld_to_column`; con un filete la verificación `seismic.bfp_flange_plate_weld` no cumple. |
| `bueep` | `end_plate` con `layout: extended_4` | Placa de extremo extendida sin rigidizar 4E (Cap. 6). |
| `bseep` | `end_plate` con `extended_4_stiffened` o `extended_8_stiffened` | Placa de extremo extendida rigidizada 4ES u 8ES (Cap. 6); necesita `stiffener_thickness`. La altura del rigidizador es `pext`. |

| Campo | Por defecto | Significado |
|---|---|---|
| `connection` | (obligatorio) | Conexión precalificada (tabla anterior). |
| `system` | `smf` | `smf` (pórtico especial, AISC 341 §E3) o `imf` (intermedio, §E2): cambia la relación luz/peralte mínima, la esbeltez (muy dúctil o moderadamente dúctil) y, solo en SMF, la relación columna-viga y el espesor de la zona de panel. |
| `span` | (obligatorio) | Luz libre L_cf de la viga entre caras de columnas. |
| `gravity_load` | — | Carga gravitacional mayorada uniforme w_u sobre la viga (1,2D + f₁L + 0,15S), fuerza por longitud: V_gravedad = w_u L_h/2, y el corte de la viga suma w_u S_h. |
| `gravity_shear` | — | Corte gravitacional mayorado adicional en la rótula (se suma al de `gravity_load`). |
| `column_axial` | — | Compresión mayorada P_r de las columnas en el nudo (relación columna-viga, esbeltez del alma y zona de panel). |
| `column_above` | `true` | La columna continúa sobre el nudo (`false` en la cubierta: un solo momento de columna en la relación). |
| `column_height_above`, `column_height_below` | — | SMF: distancia del eje de la viga al punto de inflexión de la columna superior e inferior (en general, media altura de piso). Con las dos (o solo la inferior sin `column_above`), los momentos de las columnas de la relación columna-viga se proyectan al eje de la viga con M*_pc h/(h − d/2), como en el Seismic Design Manual; sin ellas no se proyectan (del lado de la seguridad). |
| `column_shear` | — | SMF: corte de piso V_c en la columna fuera de la zona de panel, cuando las vigas alcanzan M_pr; se resta de la demanda de la zona de panel (AISC 341 §E3.6e.1, Comentario Ec. C-E3-11). Sin él, V_c = 0. |
| `Ry_beam`, `Rt_beam`, `Ry_column`, `Ry_plate` | — | R_y y R_t de la viga, R_y de la columna y R_y de las placas del acero `grade` (placas de ala de `bfp`, placa simple de `wuf_w`, placas de continuidad); sin ellos, la Tabla A3.2 de AISC 341-22 (filas de perfiles para la viga y la columna, de placas para las placas). Son obligatorios con aceros propios y con aceros que la tabla no lista, como A572 Gr. 42 en perfiles o A992 en placas. |
| `slab` | `true` | `bfp`: hay losa estructural de concreto; con `false` la columna se limita a W14 en lugar de W36 (§7.3.2). |
| `rbs_a`, `rbs_b`, `rbs_c` | — | `rbs`: distancia a de la cara de la columna al inicio del corte, largo b del corte y profundidad c en su centro (en cada borde del ala). |
| `bfp_s1` | — | `bfp`: distancia S₁ de la cara de la columna a la fila de pernos más cercana (también es la longitud libre de la placa en compresión). |
| `stiffener_thickness` | — | `bseep`: espesor t_s del rigidizador de la placa de extremo (acero `grade`). |

Con `two_sided` se suman los momentos de las dos vigas en la zona de panel y en la relación columna-viga: una con V_h = 2M_pr/L_h + V_gravedad y la otra, que flecta en sentido contrario, con 2M_pr/L_h − V_gravedad. En SMF la zona de panel se verifica para ΣM_f/d* − V_c (`column_shear`, 0 si falta) y φ_v = 1,0 (AISC 341 §E3.6e.1). En IMF no se agrega: se verifica con las combinaciones del proyecto si `panel_zone` es `true`. Los ejemplos `moment_seismic_*.ocnx` muestran las cinco conexiones. Los resultados se validaron contra los ejemplos 4.3.6 (RBS) y 4.3.7 (BFP) del Seismic Design Manual y 6.3-2 (4ES) y 6.3-3 (8ES) de la Design Guide 39; los proyectos están en `tests/reference/aisc358/` y las diferencias, en [limitaciones](08-limitaciones.md).
## Empalme (`splice`)

Empalme de viga o de columna, apernado con cubreplacas (Manual AISC Partes 7, 9 y 14) o soldado (AISC 360-22 Capítulos J y M; ver [uniones soldadas](#uniones-soldadas-joint)). Se calcula con `openconex splice` o en la ventana de empalmes de la interfaz. Los casos de carga llevan las fuerzas en la sección del empalme: `P` (axial, positiva en compresión), `V` (corte en el plano del alma), `M` (momento del eje fuerte) y, solo en columnas, `V_weak` (corte paralelo a las alas) y `M_weak` (momento del eje débil, la mitad en cada ala: método elástico en los pernos de ala y tensión de pico en las cubreplacas).

| Campo | Por defecto | Significado |
|---|---|---|
| `type` | (obligatorio) | `beam` (empalme de viga) o `column` (empalme de columna). |
| `joint` | `bolted` | Cómo se unen los perfiles: `bolted` (cubreplacas apernadas); en vigas `cjp` o `plates`; en columnas `pjp`, `cjp`, `shop_welded` o `butt_plate` (ver abajo). |
| `beam` | — | Viga: etiqueta W del catálogo o W genérica; obligatoria con `beam`. |
| `beam_grade` | `ASTM A992` | Acero de la viga del catálogo. |
| `upper` | — | Columna superior; obligatoria con `column`. |
| `lower` | — | Columna inferior; obligatoria con `column`. Los rellenos completan la mitad de la diferencia de peralte, del lado de la columna menos peraltada. |
| `column_grade` | `ASTM A992` | Acero de las columnas del catálogo. |
| `grade` | `ASTM A572 Gr. 50` | Acero de las cubreplacas, de la placa de tope y de sus atiezadores. |
| `electrode` | `E70XX` | Electrodo de las uniones soldadas. |
| `flange` | — | Cubreplacas de ala apernadas (ver abajo), iguales en las dos alas y a ambos lados del empalme. Obligatorias con `bolted` y `shop_welded`. |
| `web` | — | Cubreplacas del alma (ver abajo). Obligatorias en vigas `bolted` y `plates`; en columnas, solo si hay corte `V` y el alma no va soldada. |
| `gap` | 1/2 in (viga), 0 (columna) | Separación entre los extremos de los perfiles. |
| `finished_ends` | `true` | Columnas: extremos fresados para apoyo directo; la compresión se transmite por aplastamiento y las cubreplacas solo toman tracción. |
| `filler_developed` | `false` | Columnas: rellenos extendidos y desarrollados (§J5.2): sin reducción del corte de los pernos ni límite de 3/4 in. |
| `deformation_considered` | `true` | Aplastamiento con deformación en servicio considerada. |

Cubreplacas de ala (`flange`): `bolt` (`diameter`, `grade`, `threads`, `hole`), `rows` (pernos en cada una de las dos líneas, a cada lado), `spacing`, `gage`, `width` y `thickness` (cubreplaca exterior), `lev_member` (del extremo del perfil al primer perno), `lev_plate` (del último perno al extremo de la placa) e, solo en vigas, `inner_width` e `inner_thickness` (dos cubreplacas interiores, una a cada lado del alma, centradas en las líneas de pernos; los pernos pasan a doble corte).

Cubreplacas del alma (`web`): dos placas, una a cada cara del alma, con pernos en doble corte. `bolt`, `rows` (pernos por línea vertical), `spacing` (separación vertical), `columns` (líneas verticales a cada lado, 1 a 4) y `column_spacing` (obligatoria con dos o más), `height` (altura de las placas; los pernos se centran en ella), `thickness` (de cada placa), `lev_member` (del extremo del perfil a la primera línea) y `leh_plate` (de la última línea al extremo de la placa).

### Uniones soldadas (`joint`)

| `joint` | Miembro | Campos que pide | Qué se verifica |
|---|---|---|---|
| `bolted` | viga o columna | `flange` (y `web` en vigas) | El empalme apernado descrito arriba. |
| `cjp` | viga | `access_hole` | Alas y alma con penetración completa: metal base de las alas a tracción y del alma a corte (Tabla J2.5) y tamaño mínimo de los agujeros de acceso (§J1.6). |
| `plates` | viga | `flange_plate`, `plate_weld`, `web` | Cubreplacas de ala soldadas con filete (Ec. J2-6, §J2.2b), a tracción (U de la Tabla D3.1) y a compresión sobre la separación; metal base a lo largo de las soldaduras; alma apernada. |
| `pjp` | columna | `flange_throat` (y `web_throat`) | Penetración parcial en las alas y, si se da `web_throat`, en el alma (Tabla J2.5, gargantas mínimas de la Tabla J2.3); aplastamiento con extremos fresados (§J7). |
| `cjp` | columna | — | Penetración completa en alas y alma: metal base del perfil menor. |
| `shop_welded` | columna | `flange`, `plate_weld` | Cubreplacas soldadas en taller a la columna inferior (que debe ser la de mayor peralte) y apernadas en obra a la superior, con rellenos (§J5.2). |
| `butt_plate` | columna | `butt_plate` | Placa de tope entre columnas de distinto peralte: flexión y corte de la placa sobre el desfase de las alas, aplastamiento, filetes de cada columna y, con atiezadores, su detalle según la Design Guide 39. |

| Campo | Por defecto | Significado |
|---|---|---|
| `access_hole` | — | Vigas `cjp`: agujeros de acceso de la soldadura, `length` (desde el pie de la preparación) y `height`. |
| `flange_plate` | — | Vigas `plates`: cubreplaca de cada ala, `width` y `thickness`, soldada a la cara exterior del ala. |
| `plate_weld` | — | Vigas `plates` y columnas `shop_welded`: filetes de las cubreplacas de ala a cada lado del empalme, `size`, `length` (de cada una de las dos soldaduras longitudinales), `transverse` (`false`; también una soldadura transversal en el extremo de la placa) y `setback` (`0`; del extremo del perfil al inicio de las soldaduras). |
| `flange_throat` | — | Columnas `pjp`: garganta efectiva E de las soldaduras de ala. |
| `web_throat` | — | Columnas `pjp`: garganta efectiva de la soldadura del alma; sin ella el alma no se suelda y el corte `V` necesita `web`. |
| `butt_plate` | — | Columnas `butt_plate`: `thickness`, `width` (a través de las alas), `depth` (a lo largo del alma), `weld_upper` y `weld_lower` (filetes de cada columna en todo su contorno) y, opcional, `stiffeners`. |

Atiezadores de la placa de tope (`butt_plate.stiffeners`), en la columna de menor peralte, soldados a su ala y a la placa: `thickness`, `count` (`2`; por ala, entre 2 y 8, repartidos en el ancho del ala), `plate_weld` y `member_weld` (filetes a cada lado; vacíos: penetración completa), `height` (vacío: hasta la cara exterior del ala del perfil mayor) y `length` (vacío: height/tan 30°). Su acero es `grade`.

Ejemplos: [`splice_beam_welded_cjp.ocnx`](../../examples/splice_beam_welded_cjp.ocnx), [`splice_beam_welded_plates.ocnx`](../../examples/splice_beam_welded_plates.ocnx), [`splice_column_pjp.ocnx`](../../examples/splice_column_pjp.ocnx), [`splice_column_shop_welded.ocnx`](../../examples/splice_column_shop_welded.ocnx) y [`splice_column_butt_plate.ocnx`](../../examples/splice_column_butt_plate.ocnx).

## Empalme de angulares (`angle_splice`)

Empalme apernado de un angular (L) o de dos angulares espalda con espalda (2L), típico de cordones, diagonales y arriostramientos de armaduras (AISC 360-22 Capítulos D, H y J; Manual AISC Partes 7 y 9). Se calcula con `openconex angle-splice` o en la ventana de empalmes de angulares de la interfaz. Cada angular tiene un **ala vertical** (`v`, la de los dorsos en un 2L) y un **ala horizontal** (`h`, la saliente). Los dos tramos (`member_a` y `member_b`) pueden tener distinto espesor.

| `kind` | Configuración | Alas que pide |
|---|---|---|
| `one_leg` | L-1: cubreplaca en la cara exterior de un ala; la placa toma además el momento por la excentricidad (§H1) y el angular usa U de la Tabla D3.1 | `v` o `h` (una sola) |
| `both_legs` | L-2: cubreplaca en la cara exterior de cada ala; U = 1,0 | `v` y `h` |
| `nested` | L-3: ángulo de empalme en el rincón interior | `v`, `h` y `splice_angle` |
| `double_plates` | 2L-1: por cada angular, una cubreplaca contra el dorso del ala vertical (dentro de la separación) y otra bajo el ala horizontal; pernos a corte simple | `v`, `h` y `back_gap` |
| `double_central` | 2L-2: una placa entre las alas verticales con pernos a doble corte y rellenos (§J5.2); cubreplacas opcionales bajo las alas horizontales | `v` (y `h`), `back_gap` |
| `double_nested` | 2L-3: un ángulo de empalme en el rincón interior de cada angular | `v`, `h`, `splice_angle` y `back_gap` |

| Campo | Por defecto | Significado |
|---|---|---|
| `kind` | (obligatorio) | Configuración (tabla de arriba). |
| `member_a` | (obligatorio) | Un angular del tramo A, etiqueta del catálogo AISC (`L6X6X3/8`); en un 2L, uno de sus dos angulares. La primera ala de la etiqueta es la vertical. |
| `member_b` | igual que `member_a` | Un angular del tramo B. |
| `member_grade` | `ASTM A36` | Acero de los angulares. |
| `grade` | `ASTM A572 Gr. 50` | Acero de las cubreplacas y de los ángulos de empalme. |
| `v`, `h` | — | Pernos del ala y su cubreplaca (ver abajo), iguales a ambos lados de la junta. |
| `splice_angle` | — | `nested` y `double_nested`: etiqueta del catálogo del ángulo de empalme. |
| `back_gap` | — | 2L: separación entre los dorsos de las alas verticales. |
| `joint_gap` | 1/4 in | Separación entre los extremos de los tramos. |
| `filler_developed` | `false` | Rellenos extendidos y desarrollados (§J5.2): sin reducción del corte de los pernos. |
| `deformation_considered` | `true` | Aplastamiento con deformación en servicio considerada. |
| `slip_critical` | `false` | Pernos pretensados en una unión de deslizamiento crítico: agrega las verificaciones de deslizamiento (§J3.9). |
| `slip_class` | `A` | Superficie de contacto (`A` o `B`). |

Pernos de un ala (`v`, `h`): `bolt` (`diameter`, `grade`, `threads`, `hole`), `rows` (pernos por línea a cada lado de la junta), `spacing`, `gage` (del talón, el dorso de la otra ala, a la primera línea), `lines` (`1`; líneas de gramil, hasta 3) y `gage2` (entre líneas, obligatorio con dos o más), `lev_member` (del extremo del tramo al primer perno), `lev_plate` (del último perno al extremo de la placa), `width` y `thickness` (cubreplaca; no se usan con ángulo de empalme) y `edge` (del borde de la placa más cercano al talón a la primera línea; vacío: placa centrada en las líneas).

Los casos de carga llevan las fuerzas del miembro en la junta: `P` (axial, positiva en compresión: la tracción se escribe negativa), `V` y `M` en el plano de las alas verticales y `V_weak` y `M_weak` en el plano de las horizontales, para el miembro completo (los dos angulares de un 2L). Se verifican los pernos de cada ala a cada lado, la fluencia y la rotura de los angulares (Tabla D3.1), los bloques de corte, las cubreplacas o ángulos de empalme a tracción y a compresión sobre la junta, los rellenos y el detallado (§J3.4 a §J3.6, gramil fuera del filete k_des).

Ejemplos: [`angle_splice_l_both_legs.ocnx`](../../examples/angle_splice_l_both_legs.ocnx) y [`angle_splice_2l_chord.ocnx`](../../examples/angle_splice_2l_chord.ocnx).

## Empalme de HSS (`hss_splice`)

Empalme de dos tubos HSS redondos, rectangulares o cuadrados, de viga o de columna (AISC 360-22 Capítulos D a K; AISC Design Guide 24, 2.ª ed.). Se calcula con `openconex hss-splice` o en la ventana de empalmes de HSS de la interfaz. El tubo A es el inferior (columna) o el izquierdo (viga); los dos tubos pueden tener distinto tamaño, pero deben ser ambos redondos o ambos rectangulares. Ejes: y a lo largo del ancho B y z a lo largo del alto H.

| `kind` | Configuración | Bloque que pide |
|---|---|---|
| `round_flange` | R-1: bridas circulares soldadas a los tubos y empernadas, pernos en un círculo (DG24 §7.3.1) | `flange` con `count` |
| `flange_two_sides` | C-1: bridas rectangulares con pernos en dos lados (DG24 §7.3.3) | `flange` con `rows_y` o `rows_z` |
| `flange_four_sides` | C-2: bridas rectangulares con pernos en cuatro lados (DG24 §7.3.2) | `flange` con `rows_y`, `rows_z`, `pitch_y` y `pitch_z` |
| `groove` | W-1: soldadura directa de ranura CJP o PJP | `groove` |
| `butt_plate` | P-1: placa intermedia soldada con filete a cada tubo (cambio de sección) | `butt` |
| `through_plate` | K-1: placa (o dos en cruz) ranurada en ambos tubos y soldada a sus paredes | `through` |
| `side_plates` | S-1: cubreplacas laterales empernadas a las paredes (solo rectangulares) | `side` |

| Campo | Por defecto | Significado |
|---|---|---|
| `kind` | (obligatorio) | Configuración (tabla de arriba). |
| `tube_a` | (obligatorio) | Etiqueta HSS del catálogo AISC (`HSS6.625X0.375`, `HSS8X4X1/4`). |
| `tube_b` | igual que `tube_a` | Segundo tubo. |
| `tube_grade` | `ASTM A500 Gr. C (round)` o `(rectangular)` | Acero de los tubos. |
| `grade` | `ASTM A572 Gr. 50` | Acero de las placas y atiezadores. |
| `electrode` | `E70XX` | Electrodo de las soldaduras. |
| `finished_ends` | `true` | Compresión por contacto (tubo sobre placa, o tubo sobre tubo en PJP); las soldaduras solo toman la tracción. |
| `deformation_considered` | `true` | Aplastamiento con deformación en servicio considerada. |

Bridas (`flange`): `bolt`, `b` (de la cara del tubo A a la línea de pernos), `width` (ancho a lo largo de y; diámetro si es circular), `depth` (alto a lo largo de z, rectangulares), `thickness` y `thickness_b` (placa del tubo B; vacío: igual), `weld` y `weld_b` (filete de cada tubo en todo su contorno), `count` (pernos del círculo), `rows_y` (pernos en cada línea z = ±(H/2 + b)) con `pitch_y`, `rows_z` (pernos en cada línea y = ±(B/2 + b)) con `pitch_z`, `slip_critical` y `slip_class`, y `stiffeners` opcional.

Soldadura directa (`groove`): `weld` (`cjp` o `pjp`), `throat` (garganta efectiva, obligatoria en PJP) y `transition` (`true`; diferencia de espesores de más de 1/8 in achaflanada, AWS D1.1).

Placa intermedia (`butt`): `thickness`, `width`, `depth` (rectangulares), `weld`, `weld_b` y `stiffeners` opcional (en el tubo menor).

Placa pasante (`through`): `thickness`, `width`, `cross_width` (segunda placa en cruz a lo largo de z; vacío: sin cruz), `weld` (filete de las cuatro líneas de cada placa en cada tubo), `weld_length`, `gap` (separación libre entre los extremos) y `slot_clearance` (`1/16 in`).

Cubreplacas laterales (`side`): `bolt`, `gap` (`0`), `plates_z` (placas en las caras ±z, a través del ancho B) y/o `plates_y` (caras ±y, a través del alto H), cada una con `thickness`, `width`, `rows` (filas en cada tubo, al menos 2), `spacing`, `lev_member`, `lev_plate`, `lines` (`2`) y `gage`; y `blind` opcional para pernos ciegos con los datos del fabricante: `shear` (resistencia nominal a corte por plano), `hole`, `name`, `phi` (`0,75`), `omega` (`2,00`), `min_spacing` y `min_edge`. V_weak va a las placas ±z y V a las ±y: el corte sin placas en su plano no cumple. Con pernos pasantes en las cuatro caras, las filas de los dos pares deben quedar a distinta altura.

Atiezadores (`stiffeners`, se detallan como los de placa de extremo de la Design Guide 39): `thickness`, `plate_weld` y `member_weld` (filetes a cada lado; vacíos: CJP), `height` (vacío: hasta el borde de la placa), `length` (vacío: height/tan 30°), `between` (`true`; entre pernos consecutivos), `walls` (`false`; en línea con las paredes, rectangulares), `every` (brida circular: uno cada tantas separaciones) y `count` (placa intermedia: por cara o en total).

Los casos de carga llevan `P` (compresión positiva: la tracción va negativa), `V` y `M` en el plano del alto H, `V_weak` y `M_weak` en el plano del ancho B y `T` (torsión). Las verificaciones están en la [referencia técnica](../tecnico/04-verificaciones.md#empalmes-de-hss-connectionssplicehsspy).

Ejemplos: [`hss_splice_round_flange.ocnx`](../../examples/hss_splice_round_flange.ocnx), [`hss_splice_four_sides.ocnx`](../../examples/hss_splice_four_sides.ocnx), [`hss_splice_through_plate.ocnx`](../../examples/hss_splice_through_plate.ocnx) y [`hss_splice_side_plates.ocnx`](../../examples/hss_splice_side_plates.ocnx).

## Apoyo de armadura (`truss_support`)

Apoyo apernado de una armadura al costado de una columna (Manual AISC 16.ª ed., Parte 13; AISC 360-22 Capítulos J y K; AISC Design Guide 24 para las paredes de la HSS). Las barras de la armadura se sueldan a la **placa de armadura**, que se aperna a una **placa de columna** soldada a la cara de una HSS rectangular o cuadrada (con atiezadores opcionales entre las filas de pernos) o directamente al **ala** de una columna W. Se calcula con `openconex truss` o en la ventana de apoyos de armadura de la interfaz. Ejes: x normal a las placas, de la columna hacia la armadura; z hacia arriba a lo largo de la columna; y a través de las placas; origen en el centroide de los pernos.

| Campo | Por defecto | Significado |
|---|---|---|
| `column` | (obligatorio) | Etiqueta del catálogo AISC: HSS rectangular o cuadrada (`HSS12X12X1/2`) o W (`W14X132`). |
| `column_grade` | `ASTM A500 Gr. C (rectangular)` o `ASTM A992` | Acero de la columna. |
| `near_end` | `false` | Columna W: termina en la junta, a menos de d de los pernos (Ec. J10-3 y J10-5). |
| `grade` | `ASTM A572 Gr. 50` | Acero de las placas y atiezadores. |
| `electrode` | `E70XX` | Electrodo. |
| `bolt` | 3/4 in A325 | Pernos (`diameter`, `grade`, `threads`, `hole`). |
| `rows`, `columns` | (obligatorio), `2` | Filas (al menos 2) y columnas de pernos. |
| `pitch`, `gage` | (obligatorio) | Separación entre filas y gramil entre columnas. |
| `slip_critical` | `false` | Unión de deslizamiento crítico (clase A, pretensión de la Tabla J3.1). |
| `column_plate` | (obligatorio en HSS) | Placa de columna: `width`, `thickness`, `top` y `bottom` (del centroide de los pernos al borde superior e inferior). No va con columna W. |
| `truss_plate` | (obligatorio) | Placa de armadura, con los mismos campos. |
| `column_c` | (obligatorio en HSS) | HSS: de la línea de pernos a la pared lateral (panel de líneas de fluencia). W: de los pernos a la cara del alma; vacío: g/2 − t_w/2. |
| `truss_c` | (obligatorio) | De la línea de pernos a la línea de apoyo en la placa de armadura (soldadura de las barras). |
| `stiffener` | sin atiezadores | HSS: atiezadores entre filas, soldados a la placa de columna y a las paredes: `thickness`, `plate_leg` y `wall_leg` (largos de soldadura) y `weld` (filete). |
| `corner_weld_length` | (obligatorio en HSS) | Largo de cada soldadura acampanada de la placa de columna a las esquinas de la HSS. |
| `process` | `SMAW` | Proceso de las soldaduras acampanadas (Tabla J2.2). |
| `members` | (obligatorio) | Barras soldadas a la placa de armadura (tabla de abajo). |
| `member_forces` | `[]` | Fuerzas de los extremos de las barras por caso (tabla de abajo). |
| `deformation_considered` | `true` | Aplastamiento con deformación en servicio considerada. |

Cada barra (`members`) lleva `name` (único), `role` (`top_chord`, `bottom_chord`, `diagonal` o `vertical`), `angle` (θ en grados desde la horizontal, positivo hacia arriba, apuntando hacia la armadura), `z` (altura del punto de trabajo sobre el centroide de los pernos; negativa debajo), `x` (`0`; distancia del punto de trabajo al plano de los pernos), `section` (etiqueta AISC, da el área) o `area`, `grade` (`ASTM A36`), `weld` (filete), `weld_length` (largo total de soldadura), `weld_modulus` (módulo de las líneas de soldadura por unidad de garganta, en longitud², para M) y `U` (`1`; factor de corte diferido de la Tabla D3.1).

Cada fila de `member_forces` lleva `case` (un caso de `cases`), `member` (una barra) y las fuerzas que el extremo de la barra aplica a la junta en ejes de la barra: `N` (axial, **positiva en tracción**), `V` (corte en el plano de la armadura), `V_out` (corte fuera del plano), `T` (torsión), `M` (flexión en el plano) y `M_out` (flexión fuera del plano). Se combinan con los mismos factores que los casos. Los casos (`cases`) dan solo la fuerza de la columna en la junta: `P` (compresión positiva) y `M`, que corrigen Q_f de las paredes de la HSS (§K1.3); `V`, `V_weak` y `M_weak` no se admiten.

Las verificaciones están en la [referencia técnica](../tecnico/04-verificaciones.md#apoyo-de-armadura-connectionstrusssupportpy).

Ejemplos: [`truss_support_hss.ocnx`](../../examples/truss_support_hss.ocnx) (armadura de techo en una HSS12X12X1/2 con atiezadores, casos de gravedad y succión) y [`truss_support_w.ocnx`](../../examples/truss_support_w.ocnx) (la misma armadura en el ala de una W14X132).

## Columna sobre viga (`column_on_beam`)

Columna W o HSS (rectangular, cuadrada o redonda) apoyada sobre el ala superior de una viga W (configuraciones A-1 a A-4) o sobre la cara superior de una viga HSS rectangular o cuadrada (B-1) (AISC 360-22 Capítulos J y K; Manual AISC 16.ª ed., Partes 7, 9 y 14; Design Guides 9, 13 y 24). Se calcula con `openconex column-on-beam` o en la ventana de columnas sobre viga de la interfaz. El tipo de viga sale de la etiqueta de `beam`. Ejes: x a lo largo de la viga, y a través de ella, z hacia arriba; origen en la cara superior de la viga, en el plano del alma (W) o en el eje del tubo (HSS).

| Configuración | Viga | Qué se da |
|---|---|---|
| A-1 | W | `plate` y `bolts`: columna soldada a una placa base apernada a través del ala |
| A-2 | W | A-1 con `stiffeners` (atiezadores de apoyo a ambos lados del alma) |
| A-3 | W | sin `plate` ni `bolts`: columna soldada directamente al ala |
| A-4 | W | `through: true` con `plate` y `bolts`: otra columna abajo, mismo detalle en las dos alas |
| B-1 | HSS | columna soldada a la cara del tubo, o a una `plate` (con `weld`) soldada al tubo |

| Campo | Por defecto | Significado |
|---|---|---|
| `beam` | (obligatorio) | Etiqueta del catálogo AISC: W o HSS rectangular o cuadrada. |
| `beam_grade` | `ASTM A992` o `ASTM A500 Gr. C (rectangular)` | Acero de la viga. |
| `column` | (obligatorio) | Etiqueta AISC: W o HSS (rectangular, cuadrada o redonda). |
| `column_grade` | `ASTM A992` o `ASTM A500 Gr. C` | Acero de la columna. |
| `web_along_beam` | `true` | El alto d de la columna corre a lo largo de la viga; `false` la gira 90°. |
| `eccentricity` | `0` | Viga W: desplazamiento del eje de la columna respecto del alma, a través de la viga (con signo). |
| `milled` | `false` | Extremo de la columna fresado (§J1.4): la compresión pasa por contacto y la soldadura toma solo la tracción. |
| `grade` | `ASTM A572 Gr. 50` | Acero de las placas y atiezadores. |
| `electrode` | `E70XX` | Electrodo. |
| `weld` | filete | Soldadura de la columna: `kind` (`fillet` o `cjp`; la CJP iguala al metal base y no se verifica) y `size` (filete, obligatorio con `fillet`). |
| `plate` | sin placa | `length` (a lo largo de la viga), `width` y `thickness`; en viga HSS también `weld` (filete de la placa al tubo). |
| `bolts` | sin pernos | Viga W, con `plate`: `bolt`, `rows` (`2`, a lo largo de la viga), `columns` (`2`, a través, al menos 2), `pitch`, `gage` y `slip_critical` (`false`). Centrados en el eje de la columna; las filas quedan fuera de su huella. |
| `stiffeners` | sin atiezadores | Viga W: `thickness`, `width` (de cada atiezador desde el alma), `pairs` (`2`: bajo cada cara de la columna que cruza la viga; `1`: bajo su eje), `clip` (`0`), `weld` (filete al alma; vacío: no se verifica) y `full_depth` (`true`). |
| `through` | `false` | Viga W: columna inferior (A-4). |
| `lower_column` | igual que `column` | Columna inferior (A-4). |
| `end_distance` | en el tramo | Del eje de la columna al extremo de la viga. |
| `flanges_braced_at_load` | `false` | Viga W: alas arriostradas lateralmente en la columna (no se verifica §J10.4). |
| `unbraced_length` | — | Viga W: largo no arriostrado l de las alas (§J10.4); obligatorio si las alas no están arriostradas (salvo en A-4). |
| `loaded_flange_restrained` | `true` | Viga W: ala cargada restringida al giro (Ec. J10-6; si no, J10-7). |
| `torsion_span`, `torsion_position` | — | Viga W: distancia entre las restricciones torsionales a ambos lados y de una de ellas a la columna (vacío: al centro); obligatorias si hay torsión en la viga. |
| `beam_forces` | `[]` | Por caso (`case`): `M` de la viga en la columna (C_r de §J10.4; Q_f en viga HSS) y `N` (fuerza axial de la viga HSS, tracción positiva). |
| `lower_forces` | `[]` | A-4, por caso: fuerzas del extremo superior de la columna inferior, con los mismos campos que los casos (`P`, `V`, `V_weak`, `M`, `M_weak`, `T`); sin filas, las de la columna superior. |
| `deformation_considered` | `true` | Aplastamiento con deformación en servicio considerada. |

Los casos de carga dan las fuerzas del extremo de la columna en la cara superior de la placa (o del ala o del tubo si se suelda directo), en ejes de la viga: `P` (compresión positiva), `V` a lo largo de la viga, `V_weak` a través de ella, `M` en el plano de la viga, `M_weak` alrededor del eje de la viga y `T` (torsión alrededor del eje de la columna). `beam_forces` y `lower_forces` se combinan con los mismos factores que los casos. Las verificaciones están en la [referencia técnica](../tecnico/04-verificaciones.md#columna-sobre-viga-connectionscolumn_on_beamsupportpy).

Ejemplos: [`column_on_beam_bolted.ocnx`](../../examples/column_on_beam_bolted.ocnx) (A-1, W10X49 sobre W18X50, con viento), [`column_on_beam_through.ocnx`](../../examples/column_on_beam_through.ocnx) (A-4 con atiezadores, HSS8X8X1/2 arriba y abajo de una W18X50, LRFD y ASD) y [`column_on_beam_hss.ocnx`](../../examples/column_on_beam_hss.ocnx) (B-1, HSS6X6X1/2 sobre HSS12X8X1/2).

## Casos de carga (`cases`)

Cada caso es un conjunto de fuerzas sin mayorar en la base de la columna (o en el extremo de la viga, para una conexión de corte):

| Campo | Por defecto | Significado |
|---|---|---|
| `name` | (obligatorio) | Nombre único del caso. |
| `type` | (obligatorio) | Tipo de carga ASCE 7-22: `D` muerta, `L` viva, `Lr` viva de techo, `S` nieve, `R` lluvia, `W` viento, `WT` tornado, `E` sismo horizontal. |
| `P` | `0` | Carga axial; **positiva en compresión**. |
| `V` | `0` | Corte en la dirección de N (eje fuerte). |
| `M` | `0` | Momento del eje fuerte. |
| `V_weak` | `0` | Corte en la dirección de B (eje débil). En empalmes de columna, corte paralelo a las alas. |
| `M_weak` | `0` | Momento del eje débil; si no es cero, la placa se verifica a flexión biaxial. |
| `T` | `0` | Torsión alrededor del eje del miembro; solo en empalmes de HSS (`hss_splice`) y en columnas sobre viga (`column_on_beam`). |
| `column_V` | `0` | Conexiones de momento con `panel_zone`: corte de piso de la columna sobre el nudo, que descuenta la fuerza de ala en la zona de panel. |
| `column_P` | `0` | Conexiones de momento con `panel_zone`: carga axial de la columna (§J10.6). |

Los signos de `V` y `M` se conservan al combinar los casos; las verificaciones usan valores absolutos.

## Combinaciones (`combinations`)

| Campo | Por defecto | Significado |
|---|---|---|
| `methods` | `["LRFD"]` | Métodos con los que se generan las combinaciones ASCE 7-22: `LRFD`, `ASD` o ambos. |
| `include_code` | `true` | Genera las combinaciones de ASCE 7-22 §2.3 (LRFD) y §2.4 (ASD) a partir de los tipos de los casos. |
| `live_factor` | `1.0` | Factor de L en las combinaciones LRFD 3, 4 y 6 de ASCE 7-22 §2.3.1 y en las sísmicas (1,0, o 0,5 donde la norma lo permite). |
| `SDS` | ninguno | Parámetro S_DS. **Obligatorio si hay casos `E` y `include_code` es `true`**: sin él, el proyecto da error en lugar de omitir el sismo. Las combinaciones sísmicas incluyen el sismo vertical E_v = 0,2 S_DS D (ASCE 7-22 §2.3.6 y §2.4.5); use `0` para no considerar E_v. |
| `rho` | `1.0` | Factor de redundancia ρ aplicado a E. |
| `omega0` | ninguno | Factor de sobrerresistencia Ω0; con `SDS`, agrega las combinaciones con E_mh = Ω0 E (en ASD con aumento de 1,2 de las resistencias admisibles). |
| `custom` | `[]` | Combinaciones propias (ver abajo). |

Cada sismo `E` se combina con los dos signos (`+SX`, `-SX`). Las combinaciones generadas se llaman `LRFD-1`, `LRFD-2`, …, `ASD-1`, … y la memoria indica la sección de ASCE 7-22 de cada una.

### Combinaciones propias (`custom`)

```json
"custom": [
  {"name": "C-1", "method": "LRFD", "factors": {"D": 1.2, "L": 1.6}, "source": "Criterio del proyecto"},
  {"name": "C-2", "method": "ASD", "factors": {"D": 0.6, "W": -0.6}}
]
```

| Campo | Por defecto | Significado |
|---|---|---|
| `name` | (obligatorio) | Nombre único. |
| `method` | `"LRFD"` | `LRFD` o `ASD`; decide qué verificaciones se aplican. |
| `factors` | (obligatorio) | Factor de cada caso, por su `name`; un factor negativo invierte el signo. Todos los casos citados deben existir. |
| `seismic` | `false` | Marca la combinación como sísmica. |
| `overstrength` | `false` | El sismo está amplificado por Ω0. |
| `allowable_increase` | `1.0` | Aumento de las resistencias admisibles en ASD (1,2 en las combinaciones con E_m). |
| `source` | `""` | Origen de la combinación, que se muestra en la memoria. |

Con `"include_code": false` se usan solo las combinaciones propias.
