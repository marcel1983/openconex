# 4. Catálogo de verificaciones

Cada verificación tiene un identificador estable (`id`), que aparece en la traza y en los archivos de resultados. Su título en español e inglés está en `i18n/*.toml` bajo `check.<id>`. Esta lista debe contener todos los identificadores; la prueba `tests/test_docs.py` lo comprueba.

Columna **Placa base**: ✔ la usa `check_base_plate`; — solo existe en la biblioteca (para las conexiones en desarrollo o para uso directo desde Python).

## Placa base (`connections/base_plate`)

| `id` | Verificación | Norma | Placa base |
|---|---|---|---|
| `base_plate.a2_over_a1` | A2/A1 admisible por el tamaño del pedestal | AISC 360-22 §J8 | ✔ con pedestal |
| `base_plate.rod_spacing_missing` | Más de una barra por fila con `rod_spacing` = 0 y barras traccionadas: no cumple (las barras coincidirían) | DG1 §4.3.4 | ✔ con tracción |
| `base_plate.bearing` | Aplastamiento del concreto bajo la placa (P ≤ φP_p, o q ≤ q_max) | AISC 360-22 §J8; DG1 §4.3 | ✔ |
| `base_plate.thickness_compression` | Espesor de placa en la interfaz de compresión | DG1 Ec. 4-15, 4-47 a 4-52 | ✔ |
| `base_plate.thickness_tension` | Espesor de placa en la interfaz de tracción | DG1 Ec. 4-61, 4-62 | ✔ |
| `base_plate.bearing_weak` | Aplastamiento, eje débil (o momento débil sin anclajes fuera del eje) | DG1 §4.3 | ✔ |
| `base_plate.thickness_compression_weak` | Espesor en compresión, eje débil | DG1 Ec. 4-47 a 4-52 | ✔ |
| `base_plate.thickness_tension_weak` | Espesor en tracción, eje débil | DG1 Ec. 4-62 | ✔ |
| `base_plate.biaxial` | Interacción de flexión biaxial (M/M_cap)² + (M2/M2_cap)² ≤ 1 | DG1 §4.3.7, Ec. 4-69 | ✔ |
| `base_plate.weak_base_area` | Sección reducida de la barra dúctil | DG1 §6.4.2 | ✔ |
| `base_plate.weak_base_stretch` | Longitud de estiramiento de la barra dúctil | DG1 §6.4.2 | ✔ |
| `base_plate.anchor_column_clearance` | Separación de los anclajes a la columna | DG1 §4.2 | ✔ con placa expuesta |
| `base_plate.anchor_plate_edge` | Distancia de los anclajes al borde de la placa | AISC 360-22 §J3.5 | ✔ con placa expuesta |
| `base_plate.anchor_lug_clearance` | Separación de los anclajes a la llave de corte | DG1 §4.5 | ✔ con `shear_lug` |
| `base_plate.anchor_rebar_clearance` | Separación de los anclajes a las barras del pedestal | AISC 360-22 §J3.4 | ✔ con `pedestal_rebars` |
| `base_plate.friction` | Corte por fricción | DG1 §4.3.5, Ec. 4-30 | ✔ |
| `base_plate.friction_mu_note` | Aviso: μ mayor que el 0,4 de la DG1 (no verificado) | DG1 §4.3.5 | — |
| `base_plate.rod_combined` | Barra con tracción, corte y flexión (arandelas soldadas) | AISC 360-22 §J3.8; DG1 Ej. 4.7-6 | ✔ |
| `base_plate.lug_shear_yielding` | Llave de corte: fluencia por corte | AISC 360-22 §J4.2(a) | ✔ |
| `base_plate.lug_shear_rupture` | Llave de corte: rotura por corte | AISC 360-22 §J4.2(b) | ✔ |
| `base_plate.lug_flexural_yielding` | Llave de corte: fluencia por flexión | AISC 360-22 §J4.5 | ✔ |
| `base_plate.lug_flexural_rupture` | Llave de corte: rotura por flexión | AISC 360-22 §J4.5 | ✔ |
| `base_plate.lug_weld` | Llave de corte: soldadura a la placa | AISC 360-22 §J2.4; DG1 Ej. 4.7-5 | ✔ |
| `base_plate.lug_plate_bending` | Llave de corte: flexión local de la placa base | AISC 360-22 §J4.5; DG1 Ej. 4.7-5 | ✔ |
| `base_plate.lug_anchor_embedment` | Empotramiento de anclajes con llave (h_ef ≥ 2,5 h_sl) | ACI 318-19 §17.11.1 | ✔ |
| `base_plate.plate_bending_rods` | Flexión de la placa por los anclajes en tracción | DG1 Ej. 4.7-3, 4.7-7 | ✔ con `rod_bending_lever` |
| `base_plate.embedded_moment` | Momento resistente de la base empotrada | DG1 §5.2 | ✔ con `embedded_base` |
| `base_plate.face_plate_bearing` | Aplastamiento del concreto en las placas de cara | DG1 §5.3 | ✔ Tipo I |
| `base_plate.face_plate_thickness` | Espesor de las placas de cara | DG1 §5.3 | ✔ Tipo I |
| `base_plate.face_plate_seismic` | Espesor sísmico mínimo de las placas de cara, máx(0,75 t_w, 3/8 in) | AISC 341-22 §F3.5b.4 | ✔ Tipo I |
| `base_plate.face_plate_weld` | Soldadura de filete de las placas de cara, L = 2(d − 2t_f) + 2(b_f − t_w), demanda P | AISC 360-22 §J2.4, Ec. J2-4 | ✔ Tipo I con `face_plate_weld` |
| `base_plate.embedded_plate_bearing` | Aplastamiento bajo la placa embebida, P ≤ φP_p | AISC 360-22 §J8 | ✔ con placa embebida (obligatoria en el Tipo II) |
| `base_plate.embedded_plate_thickness` | Espesor de la placa embebida, t ≥ l √(2|P|/(φF_y B²)) | DG1 Ec. 4-15 | ✔ con placa embebida (obligatoria en el Tipo II) |
| `base_plate.embedded_uplift_breakout` | Arrancamiento del concreto por levantamiento, h_ef = empotramiento, cabeza = placa embebida | ACI 318-19 §17.6.2 | ✔ con P < 0 |
| `base_plate.embedded_uplift_pullout` | Extracción de la placa embebida, N_p = 8 A_brg f'c | ACI 318-19 §17.6.3 | ✔ con P < 0 |
| `base_plate.pedestal_slenderness` | Pedestal: h/b_min ≤ 3 | ACI 318-19 §2.3 | ✔ con `pedestal` |
| `base_plate.pedestal_reinforcement_min` | Pedestal: ρ_g ≥ `min_ratio` | ACI 318-19 §10.6.1.1 | ✔ con `pedestal` |
| `base_plate.pedestal_reinforcement_max` | Pedestal: ρ_g ≤ 0,08 | ACI 318-19 §10.6.1.1 | ✔ con `pedestal` |
| `base_plate.pedestal_axial` | Pedestal: P_u ≤ 0,65(0,80 P_o) o tracción ≤ 0,90 f_y A_st | ACI 318-19 §22.4 | ✔ con `pedestal` |
| `base_plate.pedestal_flexure` | Pedestal: M_u + V_u h ≤ φM_n(P_u) por compatibilidad de deformaciones; biaxial con contorno lineal | ACI 318-19 §22.2, §22.4, Tabla 21.2.2 | ✔ con `pedestal` |
| `base_plate.pedestal_shear` | Pedestal: corte en la dirección N, φ(V_c + V_s) | ACI 318-19 §22.5 | ✔ con `pedestal` y V |
| `base_plate.pedestal_shear_weak` | Pedestal: corte en la dirección B | ACI 318-19 §22.5 | ✔ con `pedestal` y V débil |
| `base_plate.pedestal_tie_spacing` | Pedestal: s ≤ mín(16 d_b, 48 d_estribo, b_min) | ACI 318-19 §25.7.2.1 | ✔ con estribos |

## Doble ángulo apernado (`connections/shear/double_angle.py`)

Primera conexión de corte de la F5 (Manual AISC Parte 10). Integrada en el proyecto (`shear_connection`), el comando `openconex shear`, la memoria, el DXF, el modelo 3D y la GUI; validada contra II.A-1A/1B, II.A-2A y II.A-3.

| `id` | Verificación | Norma |
|---|---|---|
| `double_angle.bolts_beam` | Transferencia de corte en los agujeros, lado de la viga: Σ mín(2 r_n,perno, 2 r_n,ángulo, r_n,alma) | §J3.7 (nota), §J3.11 |
| `double_angle.bolts_support` | Transferencia de corte en los agujeros, lado del apoyo: Σ mín(2 r_n,perno, 2 r_n,ángulo, 2 r_n,apoyo) | §J3.7 (nota), §J3.11 |
| `double_angle.bolts_support_shared` | Fila de pernos compartida por dos vigas desplazadas: doble cortante y aplastamiento en el alma del apoyo para 2R | §J3.7, §J3.11; Manual II.A-9 |
| `double_angle.angle_shear_yielding` | Fluencia por corte de los ángulos, A_gv = 2 l t | §J4.2(a) |
| `double_angle.angle_shear_rupture` | Rotura por corte de los ángulos, A_nv = 2 (l − n(d_h + 1/16 in)) t | §J4.2(b), §B4.3b |
| `double_angle.block_shear_beam` | Bloque de corte de los ángulos, lado de la viga (U_bs = 1) | §J4.3 |
| `double_angle.block_shear_support` | Bloque de corte de los ángulos, lado del apoyo (U_bs = 1) | §J4.3 |
| `double_angle.weld_support` | Con `support_weld` > 0 (ángulos soldados al apoyo, "soldaduras B"): dos líneas de soldadura excéntricas, e = ancho del ala soldada, por el centro instantáneo con el C1 de la Tabla 8-3. Reemplaza `bolts_support` y `block_shear_support` | §J2.4; Manual Tabla 10-2 |
| `double_angle.weld_max_size` | w ≤ t − 1/16 in (t ≥ ¼ in) | §J2.2b |
| `double_angle.support_thickness` | t_min = 3,09 D/F_u del apoyo | Manual Ec. 9-6 |
| `double_angle.hss_flat_width` | Cara de una columna HSS: 2 b + t_w + 2 w ≤ B − 3t; con un solo ángulo, t_w/2 + b + w ≤ (B − 3t)/2 con el alma al centro de la cara | Manual págs. 10-95 a 10-99; 360-22 §B4.1b(d) |
| `double_angle.hss_corner_reach` | Soldadura en bisel acampanado a las esquinas del tubo: 2 b + t_w ≥ B | Manual Parte 10 (ángulos dobles a HSS) |
| `double_angle.weld_beam` | Con `beam_weld` > 0 (ángulos soldados al alma, "soldaduras A"): soldadura en C por ángulo (línea vertical en la punta y dos retornos de `beam_leg` − ½ in), cargada en el talón, por el centro instantáneo. Reemplaza `bolts_beam` y `block_shear_beam`; con los dos lados soldados los ángulos no tienen agujeros | §J2.4; Manual Tabla 10-3 |
| `double_angle.beam_web_thickness` | t_w ≥ 6,19 D/F_u | Manual Ec. 9-3 |

### Ángulos soldados a una columna HSS

Con `hss` los ángulos van soldados a la cara de una columna HSS rectangular o cuadrada (nunca empernados a la pared). Hay dos soldaduras: filetes sobre la cara plana (`support_weld`, con e = ancho del ala) o, en un tubo angosto, bisel acampanado entre la punta de los ángulos y las esquinas (`flare_process`). La segunda se calcula como un filete con la misma garganta efectiva de la Tabla J2.2 (R = 2t) y con la excentricidad de los pernos de la viga, como el ejemplo 5.2 de la DG24; si la garganta es más fuerte que la pared (GMAW o FCAW-G), cuenta hasta la rotura por cortante de la pared, 0.6 F<sub>u</sub> t.

Con `single` la conexión tiene un solo ángulo, empernado al alma (corte simple) y soldado al apoyo en la punta y en el borde inferior (Manual, Tabla 10-12): e = b + t_w/2 en la soldadura. La excentricidad de los pernos solo cuenta si están a más de 3 in del apoyo (Manual, pág. 10-59), con el centro instantáneo. Los ángulos soldados no tienen procedimiento para carga axial: con ella el resultado no cumple.

### Doble ángulo con carga axial (`connections/shear/double_angle_axial.py`)

`check_double_angle_axial(da, V, N, gage=..., outstanding_leg=..., beam=...)` agrega la tracción axial N al doble ángulo apernado. Con N = 0 equivale a `check_double_angle`. Usa además `bolts_beam` (con las distancias de desgarro a lo largo de la fuerza: l_ev/cos θ en el perno de borde y l_eh/cos β en los demás y en el alma, esta menos la tolerancia de longitud), `bolts_support` (solo corte), `angle_shear_yielding`, `angle_shear_rupture`, `block_shear_beam` y `block_shear_support`.

| `id` | Verificación | Norma |
|---|---|---|
| `double_angle.bolts_tension` | n · F'_nt A_b · Q: tracción con corte y efecto palanca de los ángulos, p = l/n | §J3.8; Manual Parte 9 |
| `double_angle.angle_tension_yielding` | Fluencia por tracción de los ángulos | §J4.1(a) |
| `double_angle.angle_tension_rupture` | Rotura por tracción, A_e = A_n (U = 1) | §J4.1(b) |
| `double_angle.block_shear_axial` | Bloque de corte axial en el lado de la viga, mínimo entre forma L y U | §J4.3 |
| `double_angle.block_shear_interaction` | (V/R_v)² + (N/R_t)² ≤ 1 | como Manual Ec. 12-1 |
| `double_angle.compression` | Con compresión (`beam_bolt_line` > 0): pandeo de los dos ángulos entre el apoyo y los pernos de la viga, K = 1,2. Reemplaza la tracción de los ángulos, los pernos y la viga | §J4.4; Coment. Tabla C-A-7.1(d) |
| `double_angle.beam_shear_yielding` | Con `beam`: fluencia por corte del alma, d t_w | §J4.2(a) |
| `double_angle.beam_tension_yielding` | Con `beam`: fluencia por tracción de la viga | §J4.1(a) |
| `double_angle.beam_tension_rupture` | Con `beam`: rotura por tracción, U = (d − 2t_f) t_w / A_g | §J4.1(b), §D3 |
| `double_angle.beam_block_shear` | Con `beam`: bloque de corte axial del alma (forma U) | §J4.3 |

## Conexión sesgada de doble placa doblada (`connections/shear/bent_plate.py`)

Manual AISC Parte 10, ejemplo II.A-10. Dos placas dobladas soldadas al alma de la viga y apernadas al alma del apoyo; el reparto de la reacción entre las placas A y B se hace por estática simple. Integrada en el proyecto, el comando `openconex shear` y la memoria; el DXF, el 3D y la GUI quedan para la fase 2.

| `id` | Verificación | Norma |
|---|---|---|
| `skewed_bent_plate.plate_a.bolts` | Pernos de la placa A: corte simple, aplastamiento y desgarro en la placa y aplastamiento en el alma del apoyo | §J3.7, §J3.11 |
| `skewed_bent_plate.plate_a.shear_yielding` | Fluencia por corte de la placa A, A_gv = l t | §J4.2(a) |
| `skewed_bent_plate.plate_a.shear_rupture` | Rotura por corte de la placa A, A_nv = (l − n d_h) t | §J4.2(b), §B4.3b |
| `skewed_bent_plate.plate_a.block_shear` | Bloque de corte de la placa A con U_bs = 1 | §J4.3 |
| `skewed_bent_plate.plate_a.weld` | Soldadura en C de la placa A al alma de la viga, centro instantáneo; C de la Tabla 8-8 | §J2.4(c); Manual Parte 8 |
| `skewed_bent_plate.plate_b.bolts` | Pernos de la placa B: corte simple, aplastamiento y desgarro en la placa y aplastamiento en el alma del apoyo | §J3.7, §J3.11 |
| `skewed_bent_plate.plate_b.shear_yielding` | Fluencia por corte de la placa B, A_gv = l t | §J4.2(a) |
| `skewed_bent_plate.plate_b.shear_rupture` | Rotura por corte de la placa B, A_nv = (l − n d_h) t | §J4.2(b), §B4.3b |
| `skewed_bent_plate.plate_b.block_shear` | Bloque de corte de la placa B con U_bs = 1 | §J4.3 |
| `skewed_bent_plate.plate_b.weld` | Soldadura en C de la placa B al alma de la viga, centro instantáneo; C de la Tabla 8-8 | §J2.4(c); Manual Parte 8 |
| `skewed_bent_plate.beam_web_thickness` | t_w ≥ 6,19 D/F_u del alma de la viga | Manual Ec. 9-3 |
| `skewed_bent_plate.plate_thickness` | t_p ≥ w + 1/16 in para el tamaño máximo de soldadura | §J2.2b |

## Placa simple convencional (`connections/shear/single_plate.py`)

Manual AISC Parte 10, configuración convencional, con pernos en una fila. Integrada en el proyecto, el comando `openconex shear`, la memoria, el DXF, el modelo 3D y la GUI; validada contra II.A-17A y II.A-17B.

| `id` | Verificación | Norma |
|---|---|---|
| `single_plate.bolts` | Transferencia de corte en los agujeros: (C/n) Σ mín(r_n,perno, r_n,placa, r_n,alma), C del centro instantáneo con e = a/2 | §J3.7 (nota), §J3.11; Manual Tabla 10-9 |
| `single_plate.shear_yielding` | Fluencia por corte de la placa | §J4.2(a) |
| `single_plate.shear_rupture` | Rotura por corte de la placa | §J4.2(b), §B4.3b |
| `single_plate.block_shear` | Bloque de corte de la placa (U_bs = 1) | §J4.3 |
| `single_plate.max_rows` | n ≤ 12 pernos en la fila vertical (con n < 2 el cálculo se detiene) | Manual Parte 10 |
| `single_plate.max_a` | a ≤ 3½ in; si no, use la placa extendida | Manual Parte 10 |
| `single_plate.max_thickness` | mín(t_p, t_w) ≤ d/2 + 1/16 in | Manual Parte 10 |
| `single_plate.leh` | l_eh ≥ 2d | Manual Parte 10 |
| `single_plate.lev` | l_ev según la Tabla J3.4 | §J3.5 |
| `single_plate.weld_size` | w ≥ 5t_p/8 | Manual Parte 10 |
| `single_plate.support_thickness` | t_min = 3,09 D/F_u del apoyo | Manual Ec. 9-6 |

### Placa sobre una columna HSS y placa pasante (`connections/shear/hss_face.py`)

Con `hss` la placa va soldada a la cara de una columna HSS rectangular o cuadrada. Se mantienen los estados límite de la placa simple y se agregan los de la pared. Con `through` la placa cruza el tubo por dos ranuras y se suelda a las dos caras: los filetes se verifican por resistencia, en lugar de `weld_size` y `support_thickness`, y la pared puede ser esbelta. H es la dimensión del tubo en la dirección de la placa y e la distancia de la pared a los pernos.

| id | Estado límite | Referencia |
|---|---|---|
| `single_plate.hss_wall_slenderness` | Placa en la cara: (B − 3t)/t ≤ 1,40 √(E/F_y) | Manual pág. 10-96; 360-22 Tabla B4.1a |
| `single_plate.hss_flat_width` | t_p + 2w ≤ B − 3t | 360-22 §B4.1b(d) |
| `single_plate.hss_wall_punching` | Placa en la cara: R e ≤ φ F_u t l²/5, φ = 0,75 (Ω = 2,00) | Manual Ec. 10-10 |
| `single_plate.hss_wall_plastification` | Con fuerza axial: líneas de fluencia de la cara con la placa longitudinal, φ = 1,00 (Ω = 1,50), y Q_f de la columna; la placa pasante reparte la fuerza entre las dos caras | DG24, 2.ª ed., Tabla 8-2; 360-22 §K1.3 |
| `single_plate.hss_wall_interaction` | Con fuerza axial: suma de las razones de punzonamiento y plastificación ≤ 1 | criterio del programa |
| `single_plate.through_weld` | Placa pasante: filetes de la cara del lado de la viga con V_f = R (H + e)/H, y la mitad de la fuerza axial | Manual Fig. 10-49; 360-22 §J2.4 |
| `single_plate.through_weld_min_size` | Placa pasante: filete mínimo | 360-22 Tabla J2.4 |
| `single_plate.hss_wall_shear_yielding` | Placa pasante: fluencia por corte de la pared en dos planos, 2 l t, con V_f | §J4.2(a); DG24, ejemplo 5.3 |
| `single_plate.hss_wall_shear_rupture` | Placa pasante: rotura por corte de la pared en dos planos, con V_f | §J4.2(b); DG24, ejemplo 5.3 |

La excentricidad de los pernos es a/2 también en la placa pasante, porque el Manual (pág. 10-98) admite para ella las tablas de la placa simple. El ejemplo 5.3 de la DG24 usa a completa, que da 8 % menos.

### Placa simple con carga axial (`connections/shear/single_plate_axial.py`)

`check_single_plate_axial(sp, V, N, ...)` sigue el método del Manual Parte 12: la placa es un voladizo desde la soldadura con M = V·a. Con N = 0 equivale a `check_single_plate`. Usa además `single_plate.bolts`, `shear_yielding`, `shear_rupture`, `block_shear`, `weld_size` y `support_thickness`.

| `id` | Verificación | Norma |
|---|---|---|
| `single_plate.tension_yielding` | Fluencia por tracción de la placa | §J4.1(a) |
| `single_plate.compression` | Con `P` > 0 (compresión): pandeo de la placa como voladizo desde la soldadura, K = 1,2, L = a, r = t/√12; reemplaza la tracción y los bloques de corte axiales, y su capacidad entra en la interacción de fluencia | §J4.4; Comentario Tabla C-A-7.1(d); II.A-19B (comentarios) |
| `single_plate.tension_rupture` | Rotura por tracción, A_e = A_n | §J4.1(b) |
| `single_plate.flexural_yielding` | M_n = mín(F_y Z, 1,5 F_y S) | §F11.1 |
| `single_plate.flexural_ltb` | Pandeo lateral-torsional con L_b = a y C_b = 1,84 | §F11.2 |
| `single_plate.flexural_rupture` | M_n = F_u Z_net | §J4.5; Manual Ec. 9-8 |
| `single_plate.interaction_yielding` | Interacción N, M, V con resistencias de fluencia | Manual Ec. 12-2, 12-3 |
| `single_plate.interaction_rupture` | Interacción N, M, V con resistencias de rotura | Manual Ec. 12-2, 12-3 |
| `single_plate.block_shear_axial` | Bloque de corte en dirección axial, mínimo entre forma L y U | §J4.3 |
| `single_plate.block_shear_interaction` | (V/R_v)² + (N/R_t)² ≤ 1 en el bloque de corte | Manual Ec. 12-1 |
| `single_plate.support_shear_rupture` | Rotura por corte del apoyo en dos planos, A_nv = 2 l t | §J4.2(b) |

En los pernos, C se calcula con el centro instantáneo para la resultante a θ = atan(N/V) y e = a; el desgarro usa la peor distancia al borde (l_ev o l_eh de la placa, y l_eh de la viga menos la tolerancia de longitud, ¼ in por defecto).

## Viga con destaje (`connections/shear/coped_beam.py`)

Extremo de viga destajado (Manual AISC Parte 9). La reacción actúa a e = c + holgura (½ in por defecto). Las propiedades de la T que deja un destaje superior se calculan sin filetes, como en la Tabla 9-2.

| `id` | Verificación | Norma |
|---|---|---|
| `coped_beam.flexure` | R_n = M_n/e. Destaje superior: fluencia y pandeo local del alma con f, k y k_1. Destaje en ambas alas: pandeo lateral-torsional del alma como barra rectangular, L_b = c y C_b de la Ec. 9-21 | Manual Ec. 9-9 a 9-21; §F11 |
| `coped_beam.shear_yielding` | Fluencia por corte del alma reducida, h_c t_w | §J4.2(a) |
| `coped_beam.shear_rupture` | Rotura por corte, descontando los agujeros si los hay | §J4.2(b) |
| `coped_beam.block_shear` | Bloque de corte del alma apernada; l_eh menos la tolerancia de longitud (¼ in); U_bs = 1 con una línea y 0,5 con dos | §J4.3 |

### Refuerzo del destaje (`connections/shear/cope_reinforcement.py`)

Con placa doble o rigidizador longitudinal se sustituye la comprobación de flexión de la sección sin reforzar por la de la sección reforzada (Manual Parte 9, ejemplo II.A-6 C y D). Las propiedades se calculan como la T del destaje más la placa, sin filetes.

| `id` | Verificación | Norma |
|---|---|---|
| `coped_beam.doubler_flexure` | R_n = M_n/e con S_net y Z_net de la sección con placa doble; M_n por la Ec. 9-7 | Manual Ec. 9-7, 9-9 |
| `coped_beam.doubler_shear_yielding` | Fluencia por corte del alma más la placa | §J4.2(a) |
| `coped_beam.doubler_shear_rupture` | Rotura por corte del alma más la placa | §J4.2(b) |
| `coped_beam.doubler_compact` | d_p/t_p ≤ 1,12√(E/F_y) | Tabla B4.1b |
| `coped_beam.doubler_weld` | Flujo de corte RQ/I en dos soldaduras | §J2.4; Manual Ec. 9-6 |
| `coped_beam.stiffener_flexure` | R_n = M_n/e con la sección reforzada; M_n por §F4 con R_pc = 1,0 | §F4; Manual Ec. 9-9 |
| `coped_beam.stiffener_compact` | b/t del rigidizador ≤ 0,38√(E/F_y) | Tabla B4.1b, caso 11 |
| `coped_beam.stiffener_web_compact` | h_c/t_w ≤ 5,70√(E/F_y) | Tabla B4.1b, caso 16 |
| `coped_beam.stiffener_weld` | Flujo de corte y transferencia de fuerza en dos soldaduras | §J2.4 |
| `coped_beam.stiffener_web_shear` | Rotura por corte del alma en la longitud del rigidizador | §J4.2(b) |

## Placa simple extendida (`connections/shear/extended_single_plate.py`)

Placa soldada al apoyo (por ejemplo, al alma de una columna) con una o dos líneas de pernos lejos de la soldadura (Manual AISC Parte 10). Momento M = R·a en la primera línea de pernos. No se verifica el desgarro del alma de la viga, que se supone protegido por el ala superior.

| `id` | Verificación | Norma |
|---|---|---|
| `extended_plate.bolts` | C · mín(corte del perno, aplastamiento en alma y placa, desgarro del perno de borde de la placa); C por el centro instantáneo con e desde el apoyo al centroide | §J3.7, §J3.11; Manual Parte 7 |
| `extended_plate.max_thickness` | t_p ≤ t_max = 6 M_max/(F_y l²), M_max = F_nv A_b C'/0,90 | Manual Ec. 10-6, 10-7 |
| `extended_plate.shear_yielding` | Fluencia por corte de la placa | §J4.2(a) |
| `extended_plate.shear_rupture` | Rotura por corte en la línea de agujeros | §J4.2(b) |
| `extended_plate.block_shear` | Bloque de corte (U_bs = 0,5 con dos líneas) | §J4.3 |
| `extended_plate.flexural_yielding` | M_n = mín(F_y Z, 1,5 F_y S) | §F11.1 |
| `extended_plate.flexural_ltb` | Pandeo lateral-torsional con L_b = a y C_b = 1,84 | §F11.2 |
| `extended_plate.interaction` | (V/V_c)² + (M/M_c)² ≤ 1 | Manual Parte 10 |
| `extended_plate.flexural_rupture` | M_n = F_u Z_net en la primera línea | Manual Ec. 9-8 |
| `extended_plate.weld_size` | w ≥ 5t_p/8 | Manual Parte 10 |
| `extended_plate.support_thickness` | t_min = 3,09 D/F_u | Manual Ec. 9-6 |

### Placa simple extendida con carga axial (`extended_single_plate_axial.py`)

La placa extendida con tracción axial añade los estados límite de la placa y del bloque de corte en la dirección axial (Manual Parte 12, ejemplo II.A-19B). El grupo de pernos usa el centro instantáneo con el ángulo del resultado. No se comprueban la viga ni la línea de fluencia del alma de la columna.

| `id` | Verificación | Norma |
|---|---|---|
| `extended_plate.tension_yielding` | Fluencia por tracción de la placa, A_g = l t | §J4.1(a) |
| `extended_plate.compression` | Con `P` > 0 (compresión): pandeo de la placa, K = 1,2, L = a, r = t/√12; reemplaza la tracción y los bloques de corte axiales, y su capacidad entra en la interacción de fluencia | §J4.4; Comentario Tabla C-A-7.1(d); II.A-19B (comentarios) |
| `extended_plate.tension_rupture` | Rotura por tracción, A_n = (l − n d_h') t, U = 1 | §J4.1(b) |
| `extended_plate.interaction_yielding` | Interacción axial, flexión y corte (fluencia), Ec. 12-2 o 12-3 | Manual Parte 12 |
| `extended_plate.interaction_rupture` | Interacción axial, flexión y corte (rotura) | Manual Parte 12 |
| `extended_plate.block_shear_axial` | Bloque de corte axial, mínimo de las formas L y U | §J4.3 |
| `extended_plate.block_shear_interaction` | (V/R_v)² + (N/R_t)² ≤ 1 | Manual Ec. 12-1 |
| `extended_plate.support_shear_rupture` | Rotura por corte del apoyo en dos planos | §J4.2(b) |

## Placa de extremo de corte (`connections/shear/end_plate.py`)

Placa soldada al extremo del alma de la viga y apernada al apoyo con dos pernos por fila (Manual AISC Parte 10).

| `id` | Verificación | Norma |
|---|---|---|
| `end_plate.bolts` | Σ por fila mín(2 r_n,perno, 2 r_n,placa, 2 r_n,apoyo); el perno superior es el de borde | §J3.7 (nota), §J3.11 |
| `end_plate.shear_yielding` | Fluencia por corte, A_gv = 2 l t | §J4.2(a) |
| `end_plate.shear_rupture` | Rotura por corte, A_nv = 2 (l − n d_h') t | §J4.2(b) |
| `end_plate.block_shear` | Bloque de corte en las dos líneas (U_bs = 1) | §J4.3 |
| `end_plate.weld` | Dos soldaduras al alma, longitud efectiva l − 2w | §J2.4 |
| `end_plate.beam_web_thickness` | t_w ≥ 6,19 D/F_u | Manual Ec. 9-3 |

## Asiento no rigidizado apernado (`connections/shear/seated.py`)

La viga apoya en el ala horizontal de un ángulo apernado al apoyo (Manual AISC Parte 10). La holgura incluye la tolerancia de longitud (¾ in por defecto). El ángulo superior es el detalle estándar de estabilidad L4×4×1/4 con dos pernos de 3/4 in por ala (o soldadura de 3/16 in); se comprueban sus dimensiones mínimas, no su resistencia, porque no toma parte de la reacción.

| `id` | Verificación | Norma |
|---|---|---|
| `seated.bearing_length` | l_b,min = máx(fluencia local del alma, aplastamiento local del alma, k_des) ≤ ala − holgura | Manual Ec. 10-1 a 10-3; §J10.2, §J10.3 |
| `seated.shear_yielding` | Fluencia por corte del ala, 0,60 F_y L t | §J4.2(a) |
| `seated.flexural_yielding` | R_n = (F_y L t²/4)/e_c, e_c = holgura + l_b/2 − t − 3/8 in | Manual Parte 10 |
| `seated.bolts` | n · mín(corte del perno, aplastamiento en el ángulo y en el apoyo); con `spacing`, las filas inferiores también con el desgarre hacia la fila de arriba, 1,2 (s − d_h) t F_u (el ángulo baja y sus agujeros apoyan hacia el talón, así que la fila superior no tiene borde libre) | §J3.7, §J3.11 |
| `seated.weld` | Con `support_weld` > 0 (asiento soldado): R_n = 2 r_w l_v²/√(l_v² + 20,25 e²), e = holgura + (ala − holgura)/2. Reemplaza `seated.bolts` | Manual Tabla 10-6 |
| `seated.top_angle_leg` | Ala del ángulo superior ≥ 4 in | Manual Parte 10, detalle estándar |
| `seated.top_angle_thickness` | Espesor ≥ 1/4 in | Manual Parte 10, detalle estándar |
| `seated.top_angle_length` | Largo ≥ 4 in | Manual Parte 10, detalle estándar |
| `seated.top_angle_bolts` | Pernos por ala ≥ 2 (asiento apernado) | Manual Parte 10, detalle estándar |
| `seated.top_angle_weld` | Soldadura ≥ 3/16 in (asiento soldado) | Manual Parte 10, detalle estándar |

La Tabla 10-5 entra con `l_b,req` redondeado al siguiente 1/16 in. El programa usa por defecto la `l_b,min` exacta (nunca menor que `k_des`) y permite fijar `bearing_length` para reproducir el valor tabulado. En II.A-12A, `k_des = 1,03 in` se redondea a 1 1/16 in; con el ángulo A36, la flexión da 90,0/59,9 kip frente a 95,5/63,6 kip con la longitud exacta.

## Asiento rigidizado soldado o apernado (`connections/shear/stiffened_seat.py`)

Placa de asiento sobre un rigidizador vertical de ancho W y largo l, soldados al apoyo (Manual AISC Parte 10). La placa de asiento es el detalle estándar de 3/8 in de espesor, 1 in más ancha que el rigidizador y soldada con filete de 5/16 in; el ángulo superior es el mismo detalle de estabilidad L4×4×1/4 del asiento no rigidizado.

| `id` | Verificación | Norma |
|---|---|---|
| `stiffened_seat.width` | W ≥ W_min = (R − R_a)/R_b + holgura + tolerancia, por fluencia (R_1, R_2) y aplastamiento local del alma (R_3, R_4 o R_5, R_6 según l_b/d) | Manual Tabla 9-4; §J10.2, §J10.3 |
| `stiffened_seat.weld` | R_n = 2 r_w · 1,2 l²/√(l² + 16 e²), e = 0,8 W | Manual Tabla 10-8 |
| `stiffened_seat.stiffener_thickness` | t ≥ máx(1,5 w, F_y,viga t_w / F_y,rigidizador); 1,5 w vale para placas de 50 ksi y electrodos E70 | Manual Parte 10 |
| `stiffened_seat.support_thickness` | t ≥ 3,09 D/F_u, o 6,19 D/F_u con asientos a ambos lados del alma | Manual Ec. 9-6, 9-7 |
| `stiffened_seat.seat_plate_bearing` | Aplastamiento de la placa de asiento sobre el rigidizador, φ 1,8 F_y W t | §J7.1 |
| `stiffened_seat.seat_plate_width` | Ancho de la placa ≥ W + 1 in | Manual Parte 10, detalle de II.A-14 |
| `seated.hss_flat_width` | Asiento soldado a una columna HSS: L + 2 w (ángulo y soldaduras de sus extremos) ≤ cara plana B − 3t | Manual pág. 10-97; 360-22 §B4.1b(d) |
| `seated.hss_wall_rupture` | Asiento soldado a una columna HSS: t_min = R/(4 · φ 0,60 F_u l) ≤ t_des, dos planos por cordón (talón y pie) y l = ala vertical | Manual ec. 10-5a/b; §J4.2 |
| `stiffened_seat.hss_flat_width` | Asiento rigidizado soldado a una columna HSS: t_s + 2 · 0,2 l (soldadura de la placa de asiento a cada lado del rigidizador) ≤ B − 3t | Manual pág. 10-97 y tabla 10-15; 360-22 §B4.1b(d) |
| `stiffened_seat.hss_wall` | Pared HSS bajo el asiento rigidizado: φR_n o R_n/Ω = k · t_des²/W · mín(1, F_y/50 ksi) · Q_f, k = valor de la tabla 10-15 sin interpolar (l redondeada hacia abajo; entre dos anchos B, el menor); fuera de la tabla o en una celda "–", capacidad 0. La escala por F_y y Q_f (ec. K1-4, con β = (t_s + 0,4 l)/B y la compresión de la columna) son interpretaciones del programa. En HSS, `stiffened_seat.support_thickness` se reemplaza por la reducción proporcional de la soldadura cuando t_des < 3,09 D/F_u | Manual tabla 10-15; 360-22 §K1.3 |
| `stiffened_seat.seat_plate_thickness` | Espesor ≥ 3/8 in | Manual Parte 10, detalle de II.A-14 |
| `stiffened_seat.seat_plate_weld` | Soldadura ≥ 5/16 in | Manual Parte 10, detalle de II.A-14 |
| `stiffened_seat.seat_plate_weld_length` | Largo de soldadura (W) ≥ 0,2 l | Manual Parte 10, detalle de II.A-14 |
| `seated.top_angle_*` | Mínimos del ángulo superior de estabilidad, iguales que en el asiento no rigidizado | Manual Parte 10, detalle estándar |
| `stiffened_seat.column_web_punching` | Solo con el asiento a un lado del alma de una columna: el criterio simplificado del Manual (Sputo y Ellifritt, 1991) para que el punzonado del alma no rija. Demanda B (cara del alma a los pernos de la viga en el asiento, por defecto W/2) y capacidad máx(W/2, 2 1/2 in) si la columna está en la lista (W14×43 a 873, W12×40 a 336, W10×33 a 112, W8×24 a 67, W6×20 y 25, W5×16 y 19), el caso no es uno de los que el Manual remite al artículo (W = 8 o 9 in con 3 1/2 in < B ≤ W/2; W = 7 in con 3 in < B ≤ W/2 en W14×43) y el ángulo superior es de 1/4 in; si no, capacidad 0 (pide un análisis detallado) | Manual Parte 10, asientos rigidizados al alma de columna |

Con `stiffener: angles` el rigidizador es un par de ángulos espalda con espalda apernados al apoyo por su ala vertical (Manual Figura 10-11(a) y Tabla 10-7). Se mantienen `stiffened_seat.width`, los mínimos de la placa de asiento y del ángulo superior, y el criterio de punzonado; las verificaciones de soldadura y de espesor del rigidizador soldado se reemplazan por:

| `id` | Verificación | Norma |
|---|---|---|
| `stiffened_seat.angle_bearing` | Aplastamiento de las dos alas salientes, φ 1,8 F_y A_pb con A_pb = 2 t (W − 3/4 in) (3/4 in = holgura + tolerancia, como la Tabla 10-7) | §J7; Manual Tabla 10-7 |
| `stiffened_seat.bolts` | Transferencia de corte en los agujeros (Nota de §J3.7): 2 filas · Σ mín(corte del perno, aplastamiento o desgarre en el ángulo, aplastamiento en el apoyo). El ángulo baja contra los pernos: el perno superior desgarra hacia el extremo superior del ángulo, 1,2 (l_ev − d_h/2) t F_u, y los demás hacia el perno de arriba, 1,2 (s − d_h) t F_u | §J3.7, §J3.11; Manual Tabla 10-7 |
| `stiffened_seat.bolt_tension` | Solo en un alma de apoyo, donde el Manual sí considera la excentricidad: momento R · 0,8 W normal al plano de los pernos con el eje neutro en el centro del grupo (Caso II), r_t = R e/(n′ d_m) en los pernos de arriba, con la interacción de §J3.8 (F′_nt) y la palanca del ala del ángulo (b = gramil − t, a = ala − gramil, p = paso) | Manual Parte 7 (Caso II), Parte 9 (palanca), Parte 10; §J3.8 |
| `stiffened_seat.seat_plate_thickness` | Espesor ≥ 3/8 in | Nota de la Tabla 10-7 |
| `stiffened_seat.seat_plate_width` | Ancho ≥ 2 t + 1 in, para que sobresalga de las alas salientes | Nota de la Tabla 10-7 |

## Conexión de corte: resultados comunes (`connections/shear/check.py`)

| `id` | Verificación | Norma |
|---|---|---|
| `shear_connection.beam_shear_yielding` | Fluencia por corte del alma de la viga sin destaje, 0,60 F_y d t_w; con destaje la verifica `coped_beam.shear_yielding` sobre el alma reducida | §J4.2(a); II.A-1B, II.A-17B |
| `shear_connection.axial_compression` | Compresión axial en un tipo sin procedimiento de compresión (todos salvo la placa simple, la placa extendida y, con `beam_bolt_line`, el doble ángulo apernado): se informa con capacidad 0 (no cumple) | — |
| `shear_connection.axial_unsupported` | Tracción axial en un tipo sin procedimiento axial (placa extendida, placa de extremo, asientos, doble ángulo soldado): capacidad 0 | — |

## Conexiones de momento (`connections/moment/fr_moment.py`)

Conexiones de momento totalmente restringidas al ala de una columna (F6, Manual AISC Partes 9 a 12): placas de ala apernadas (II.B-1), placas de ala soldadas (II.B-2) y alas soldadas directamente con soldadura de penetración completa (II.B-3). La fuerza de ala es P_f = M/d_m (Manual Ec. 11-1); con alas soldadas, d_m = d − t_f. Con axial P en la viga se suma |P|/2 a la fuerza de las dos alas (Manual Parte 12, el signo desfavorable en cada una), salvo en la zona de panel, que toma solo el par del momento. Las verificaciones de detalle (agujeros de acceso y tamaños de filete, `detailing_checks`) no dependen de las cargas y se calculan una vez, sin combinación. Integradas en el proyecto (`moment_connection`), el comando `openconex moment`, la memoria, el plano, el 3D y la interfaz.

| `id` | Verificación | Norma |
|---|---|---|
| `moment.beam_flexural_rupture` | Rotura de la viga en los agujeros del ala de tracción, M_n = F_u A_fn S_x / A_fg; aplicable si F_u A_fn < Y_t F_y A_fg | §F13.1, Ec. F13-1 |
| `moment.web_bolts` | Placa del alma: Σ mín(corte, aplastamiento y desgarro en placa y alma); el perno inferior es el de borde | §J3.7, §J3.11 |
| `moment.web_plate_shear_yielding` | Fluencia por corte de la placa del alma | §J4.2(a) |
| `moment.web_plate_shear_rupture` | Rotura por corte de la placa del alma | §J4.2(b) |
| `moment.web_plate_block_shear` | Bloque de corte de la placa del alma (U_bs = 1) | §J4.3 |
| `moment.web_weld` | Dos soldaduras de la placa del alma a la columna, en corte directo | §J2.4; Manual Ec. 8-2 |
| `moment.web_support_rupture` | Rotura por corte del ala de la columna en las soldaduras, 2 l t_f | §J4.2(b) |
| `moment.flange_bolts` | Placas de ala apernadas: 2 Σ mín(corte, placa, ala de la viga) para P_f = M/d | §J3.7, §J3.11; Manual Ec. 11-1 |
| `moment.flange_plate_tension_yielding` | Fluencia por tracción de la placa de ala, P_f = M/(d + t_p) o M/(d + (t_sup + t_inf)/2) | §J4.1(a) |
| `moment.flange_plate_tension_rupture` | Rotura por tracción de la placa de ala apernada, A_n = (b − 2 d_h') t_p | §J4.1(b) |
| `moment.flange_plate_block_shear` | Bloque de corte de la placa de ala: mínimo de los casos 1, 2 y 3 del ejemplo II.B-1 | §J4.3 |
| `moment.beam_flange_block_shear` | Bloque de corte del ala de la viga (l_ev menos la tolerancia de longitud) | §J4.3 |
| `moment.flange_plate_weld` | Soldadura de filete de la placa de ala apernada a la columna (la más débil de las dos placas), k_ds = 1,5; con CJP no se verifica | §J2.4, Ec. J2-5; Manual Ec. 8-2 |
| `moment.flange_plate_compression` | Compresión de la placa de ala, K = 0,65 y L entre pernos o hasta la soldadura | §J4.4; Comentario Tabla C-A-7.1 |
| `moment.top_plate_weld_to_beam` | Soldaduras longitudinales y transversal de la placa superior al ala, P_f = M/d | §J2.4(b), Ec. J2-6 |
| `moment.weld_base_metal` | Espesor mínimo de ala y placa para la soldadura, 3,09 D/F_u | Manual Ec. 9-6 |
| `moment.top_plate_weld_to_column` | Soldadura de la placa superior a la columna, k_ds = 1,5 | §J2.4, Ec. J2-5 |
| `moment.bottom_plate_weld_to_beam` | Soldaduras longitudinales de la placa inferior al ala | §J2.4; Manual Ec. 8-2 |
| `moment.beam_flange_rupture_at_welds` | Rotura por corte del ala de la viga junto a las soldaduras de la placa inferior | §J4.2(b) |
| `moment.bottom_plate_weld_to_column` | Soldadura de la placa inferior a la columna, k_ds = 1,5 | §J2.4, Ec. J2-5 |
| `moment.column_flange_local_bending` | Flexión local del ala de la columna bajo la fuerza de ala | §J10.1 |
| `moment.column_web_local_yielding` | Fluencia local del alma de la columna, l_b = espesor de la placa o del ala | §J10.2 |
| `moment.column_web_crippling` | Aplastamiento local del alma de la columna | §J10.3 |
| `moment.column_web_compression_buckling` | Pandeo del alma de la columna, con vigas a ambos lados (en placas de extremo, siempre en el ala de compresión, DG4 Ec. 3.26) | §J10.5 |
| `moment.column_panel_zone` | Corte de la zona de panel, con el corte de la columna dado | §J10.6 |
| `moment.access_hole_length` | Agujero de acceso (alas CJP): largo desde el pie de la preparación ≥ máx(1,5 t_w, 1 1/2 in) | §J1.6(b) |
| `moment.access_hole_height` | Altura del agujero de acceso ≥ máx(t_w, 3/4 in), sin exigir más de 2 in | §J1.6(c) |
| `moment.access_hole_radius` | Radio mínimo de los arcos del agujero de acceso, 3/8 in | §J1.6(f) |
| `moment.web_weld_min_size` | Tamaño mínimo del filete de la placa del alma a la columna, por la parte más delgada | §J2.2b, Tabla J2.4 |
| `moment.flange_plate_weld_min_size` | Placas de ala apernadas: tamaño mínimo del filete a la columna | §J2.2b, Tabla J2.4 |
| `moment.top_plate_weld_to_beam_min_size` | Placa superior soldada: tamaño mínimo de los filetes longitudinales al ala de la viga | §J2.2b, Tabla J2.4 |
| `moment.top_plate_weld_to_beam_max_size` | Placa superior soldada: tamaño máximo a lo largo del borde de la pieza más angosta (placa o ala), t o t − 1/16 in | §J2.2b(b) |
| `moment.top_plate_weld_to_beam_min_length` | Placa superior soldada: largo de cada filete longitudinal ≥ 4w | §J2.2b(c) |
| `moment.top_plate_weld_to_column_min_size` | Placa superior soldada: tamaño mínimo del filete a la columna | §J2.2b, Tabla J2.4 |
| `moment.bottom_plate_weld_to_beam_min_size` | Placa inferior soldada: tamaño mínimo de los filetes longitudinales al ala de la viga | §J2.2b, Tabla J2.4 |
| `moment.bottom_plate_weld_to_beam_max_size` | Placa inferior soldada: tamaño máximo a lo largo del borde de la pieza más angosta (placa o ala), t o t − 1/16 in | §J2.2b(b) |
| `moment.bottom_plate_weld_to_beam_min_length` | Placa inferior soldada: largo de cada filete longitudinal ≥ 4w | §J2.2b(c) |
| `moment.bottom_plate_weld_to_column_min_size` | Placa inferior soldada: tamaño mínimo del filete a la columna | §J2.2b, Tabla J2.4 |

### Conexiones al alma de la columna (`support: web`)

Viga de momento al alma de la columna (eje débil), con alas soldadas directamente a placas de conexión (`welded_flange`) o con placas de ala apernadas (`bolted_flange_plate`), según AISC Design Guide 13, Apéndice D (Manual LRFD Parte 10 y Ferrell, 1998). Las placas encajan entre las alas de la columna y se sueldan a ellas; sus soldaduras se diseñan solo a corte y la fuerza no pasa por el alma. No se aplican las verificaciones de la columna del eje fuerte (§J10, zona de panel, rigidizadores). La placa simple del alma se suelda al alma de la columna (`moment.web_support_rupture` con t_wc). Las reglas de detalle se comprueban contra los valores de la guía; las resistencias usan AISC 360-22 sin ejemplo publicado.

| `id` | Verificación | Norma |
|---|---|---|
| `moment.web_connection_plate_yielding_top`, `moment.web_connection_plate_yielding_bottom` | Alas soldadas: fluencia por tracción de la placa de conexión en el ancho libre d_c − 2t_fc | §J4.1(a); DG13 Ap. D |
| `moment.web_connection_plate_thickness_top`, `moment.web_connection_plate_thickness_bottom` | Alas soldadas: t ≥ t_f + 1/4 in (placa superior) y t_f + 3/8 in (inferior) por tolerancias | DG13 Ap. D (Ferrell, 1998) |
| `moment.web_connection_weld_top`, `moment.web_connection_weld_bottom` | Cuatro filetes de la placa a las alas de la columna, a corte, en l_w = (b_fc − t_wc)/2 − clip − 2w | §J2.4; DG13 Ap. D |
| `moment.web_connection_plate_extension` | Prolongación de las placas ≥ 3/4 in más allá de las puntas de las alas de la columna | DG13 Ap. D (Driscoll et al., 1983) |
| `moment.web_connection_fit` | Ancho del ala de la viga o de la placa ≤ d_c − 2t_fc | DG13 Ap. D |

Con placas de ala apernadas se mantienen las verificaciones de pernos, placa y bloque de corte de II.B-1, y la soldadura de la placa a la columna se reemplaza por `moment.web_connection_weld_top`.

### Placas de extremo de momento (`connections/moment/end_plate.py`)

Placas de extremo enrasadas y extendidas según AISC Design Guide 16 (Murray y Shoemaker, 2002, revisión 2016; `type: end_plate`) y, del lado de la columna y para la 8ES, AISC Design Guide 4, 2ª ed. (Murray y Sumner, 2004). Diez configuraciones (`layout`): `flush_2`, `flush_4`, `flush_4_stiffened_between`, `flush_4_stiffened_inside` (DG16 Tablas 3-2 a 3-5), `extended_4`, `extended_4_stiffened`, `extended_1_2`, `extended_1_3`, `extended_1_3_stiffened` (DG16 Tablas 4-2 a 4-6) y `extended_8_stiffened` (8ES, DG4 Tabla 3.3, con h_1 a h_4 medidos al centro del ala de compresión; solo placa gruesa: con placa delgada la rotura de pernos se informa con capacidad 0, DG4 §3.3). La resistencia sigue el diagrama de revisión del Apéndice B con la errata de 2016: placa gruesa si φM_np ≤ φ_b M_pl/1,11 (rotura de pernos sin palanca), si no placa delgada (rotura con palanca, M_q). Las distancias d_n van al centro del ala de compresión y h_n a su cara exterior. La carga axial se convierte en M_u = |M| − P(h − t_f)/2 (P positiva en compresión; §2.5.3, punto 11). La fuerza de ala para las demás verificaciones es F_fu = M_u/(d − t_f). En ASD se usa Ω = 1,67 (fluencia) y 2,00 (pernos) en lugar de mayorar el momento por 1,5 como la Guía; ambos dan el mismo resultado.

| `id` | Verificación | Norma |
|---|---|---|
| `moment.end_plate_yielding` | Fluencia de la placa: φ_b F_py t_p² Y / γ_r, con Y de la tabla de la configuración y γ_r = 1,25 (enrasada) o 1,0 (extendida); s = ½√(b_p g), p_f ≤ s | DG16 Tablas 3-2 a 4-6, §2.5.3 |
| `moment.end_plate_bolt_rupture` | Rotura de pernos: φM_np = φ 2P_t Σd_n (placa gruesa) o φM_q con Q_max,i y Q_max,o (Ec. 2-11 a 2-19), T_b de la Tabla J3.1 (fracción de la Tabla 2-1 con apriete ajustado) | DG16 Apéndice B |
| `moment.end_plate_shear_yielding` | Placas extendidas sin rigidizador (DG4 paso 8): fluencia por corte de la extensión, F_fu/2 ≤ φ 0,6 F_y b_p t_p | §J4.2(a); DG16 §2.6 |
| `moment.end_plate_shear_rupture` | Placas extendidas sin rigidizador (DG4 paso 9): rotura por corte en los pernos exteriores, A_n = (b_p − 2(d_h + 1/16 in)) t_p | §J4.2(b); DG16 §2.6 |
| `moment.end_plate_bolt_shear` | Corte en los pernos del ala en compresión (todos los de tracción si `symmetric`, si no dos): Σ mín(corte, aplastamiento o desgarro en la placa, aplastamiento en el ala de la columna). El desgarro usa la distancia libre al agujero vecino y, en la fila exterior, también al borde de la placa (el corte puede cambiar de sentido) | §J3.7, §J3.11; DG16 §2.5.3 punto 5; DG4 Ec. 3.17 a 3.19 |
| `moment.end_plate_web_weld_shear` | Soldadura del alma para el corte, en la longitud mín(d/2 − t_f, d − 2t_f − p_f − (n_i − 1)p_b − 2d_b) | §J2.4; DG16 §2.5.3 punto 10 |
| `moment.end_plate_web_weld_tension` | Soldadura del alma junto a los pernos de tracción para desarrollar la fluencia del alma, φF_y t_w ≤ 2 × 1,5 r_w | §J2.4, Ec. J2-5; DG16 §2.5.3 punto 9 |
| `moment.end_plate_flange_weld` | Filete de las alas (si se da `flange_weld`): máx(F_fu, 0,6 F_y b_f t_f) ≤ 1,5 r_w (2b_f − t_w); sin él, penetración completa | §J2.4, Ec. J2-5; DG16 §2.5.3 punto 8 |
| `moment.end_plate_stiffener_thickness` | 4ES, 8ES y 1/3 rigidizada: t_s ≥ t_bw F_yb/F_ys del rigidizador de la extensión (sin `stiffener_thickness`, t_s = t_bw) | DG39 §3.7.4, Ec. 3-36 |
| `moment.end_plate_stiffener_length` | L_st ≥ h_st/tan 30°, h_st = p_ext (sin `stiffener_length`, L_st = h_st/tan 30°) | DG39 §4.2.5, Ec. 4-4 |
| `moment.end_plate_stiffener_slenderness` | Con `stiffener_slenderness` (empalmes): h_st/t_s ≤ 0,56√(E/F_ys) | DG39 §3.7.4, Ec. 3-37 |
| `moment.end_plate_stiffener_weld_plate` | Filetes del rigidizador a la placa (si se dan): desarrollan F_ys t_s por unidad de longitud (ASD F_ys t_s/1,5), k_ds = 1,5 | DG39 §3.7.5; §J2.4 |
| `moment.end_plate_stiffener_weld_flange` | Filetes del rigidizador al ala (si se dan): desarrollan 0,60 F_ys t_s (ASD 0,40 F_ys t_s), k_ds = 1,0 | DG39 §3.7.5; §J2.4 |

Lado de la columna (DG4, pasos 14 a 20), con la fuerza de ala F_fu y N = t_fb + 2 × `weld_reinforcement` (penetración completa) o t_fb + 0,707 w (filete):

| `id` | Verificación | Norma |
|---|---|---|
| `moment.column_flange_bending` | Configuraciones 4E, 4ES y 8ES: espesor requerido del ala, t_fc,req = √(1,11 φM_np / (φ_b F_yc Y_c)) ≤ t_fc, con Y_c sin rigidizar o, con `continuity_plate`, rigidizado (p_so = p_si = (c − t_s)/2) | DG4 Ec. 3.20; Tablas 3.4 y 3.5 |
| `moment.column_flange_strength` | Configuraciones 4E, 4ES y 8ES, ala sin rigidizar: F_fu ≤ φ_b F_yc Y_c t_fc² / (d − t_fb) | DG4 Ec. 3.21, 3.22 |

`moment.column_web_local_yielding` usa la Ec. 3.24 de la DG4, R_n = [C_t(6k_c + 2t_p) + N] F_yc t_wc con φ = 1,0 y C_t = 0,5 cerca del extremo de la columna. `moment.column_web_compression_buckling` se verifica siempre en el ala de compresión (DG4 Ec. 3.26 y 3.27, igual que §J10.5) y `moment.column_web_crippling` es §J10.3 con l_b = N (DG4 Ec. 3.29 a 3.31). `moment.column_panel_zone`, como en las demás conexiones de momento. Las configuraciones enrasadas y multifila 1/2 y 1/3 no tienen líneas de fluencia del ala de la columna en las guías: en ellas no se verifica la flexión del ala de la columna. Con `continuity_plate`, las verificaciones locales de la columna pasan a no aplicables y los rigidizadores se verifican como en la sección siguiente.

### Rigidización de la columna (`connections/moment/column_stiffening.py` y `panel_zone.py`)

Rigidizadores transversales (placas de continuidad, un par en cada ala de la viga) y dobles placas del alma según AISC Design Guide 13 (Carter, 1999, rev. 2003), para viento y sismo bajo, en todas las conexiones de momento. R_ust = P_uf − φR_n,mín, donde φR_n,mín es la menor resistencia de los estados límite locales de la columna sin rigidizar (flexión del ala, fluencia, aplastamiento y pandeo del alma; en placas de extremo, los de la DG4). La pareja de rigidizadores toma R_ust en cada extremo; con altura completa y vigas a ambos lados, las dos fuerzas se suman (Ec. 4.3-5). La guía usa φ = 0,9 para el corte de los rigidizadores y del alma (LRFD 1993) y se mantiene (Ω = 1,67 en ASD). b y t son el ancho y el espesor del ala de la viga o de la placa de ala.

| `id` | Verificación | Norma |
|---|---|---|
| `moment.continuity_plates` | Área de los rigidizadores: R_ust ≤ φ F_y · 2(b_s − clip) t_s | DG13 Ec. 4.2-1, 4.3-1; §J10.8 |
| `moment.continuity_plate_width` | b_s ≥ b/3 − t_wc/2 | DG13 Ec. 4.3-2; §J10.8 |
| `moment.continuity_plate_thickness` | t_s ≥ máx(t/2, b_s √F_y / 95), F_y en ksi | DG13 Ec. 4.3-3; §J10.8 |
| `moment.continuity_plate_length` | Altura parcial: l ≥ (d_c − 2t_fc)/2 | DG13 §4.3.3; §J10.8 |
| `moment.continuity_plate_shear` | Corte de los rigidizadores hacia la zona de panel: R_ust (o R_ust,1 + R_ust,2) ≤ φ 0,6 F_y (l − n·clip) 2t_s | DG13 Ec. 4.3-4, 4.3-5 |
| `moment.continuity_plate_flange_weld` | Con `continuity_plate_weld`: filetes dobles a las alas que desarrollan el rigidizador, φF_y t_s ≤ 2 × 1,5 r_w | DG13 Ec. 4.3-6; §J2.4, Ec. J2-5 |
| `moment.continuity_plate_web_weld` | Con `continuity_plate_web_weld`: filetes dobles al alma, R ≤ 4 r_w (l − n·clip) | DG13 Ec. 4.3-9, 4.3-10 |
| `moment.continuity_plate_web_shear` | Alma de la columna (o doble placa, la de menor F_y t) bajo la reacción de los rigidizadores: R ≤ φ 0,6 F_y t · mín[4(l − n·clip), 2d_c] | DG13 Ec. 4.4-2, 4.4-3 |
| `moment.doubler_plate_buckling` | Con `doubler_plate`: t_d ≥ h √F_y / 418, h = d_c − 2t_fc (como en el Ejemplo 6-3) | DG13 Ec. 4.4-5 |
| `moment.doubler_plate_weld` | Con `doubler_weld` y `panel_zone`: filete de la doble placa a las alas, w ≥ máx(1,70 F_y t_eff/F_EXX, √2 t_eff), t_eff = V_udp/(φ 0,6 F_y d_c), V_udp = V_u − φR_v,cw | DG13 Ec. 4.2-2, 4.4-1, 4.4-7 |

`moment.column_panel_zone` suma la doble placa a la resistencia del alma, R_v = 0,60 d_c (F_y t_w + F_yd t_d) (§J10.6 y Comentario), con la demanda V_u = P_uf (2 P_uf con `two_sided`) − V_c y la carga axial P_c de los casos (`column_V`, `column_P`).

### Conexiones sísmicas precalificadas (`connections/moment/seismic.py`)

Opción `seismic` de una conexión de momento (AISC 358-22 con AISC 341-22, solo LRFD). Las verificaciones se evalúan una vez, en la combinación `AISC 358`, con el momento probable en la rótula y no con los momentos del análisis:

- C_pr = mín((F_y + F_u)/(2F_y), 1,2) (Ec. 2.4-2), y C_pr = 1,4 en WUF-W (§8.6, paso 1); M_pr = C_pr R_y F_y Z_e (Ec. 2.4-1), con Z_e = Z_RBS = Z_b − 2c t_bf (d − t_bf) en RBS (Ec. 5.7-4) y Z_b en las demás.
- S_h: a + b/2 (RBS, Ec. 5.7-5), 0 (WUF-W), S₁ + s(n/2 − 1) (BFP, Ec. 7.5-5), mín(d/2, 3b_bf) (4E, Ec. 6.7-1) y L_st + t_p con L_st = h_st/tan 30° (4ES, 8ES, Ec. 6.7-2).
- L_h = L_cf − 2S_h; V_h = 2M_pr/L_h + V_gravedad (Ec. 2.4-3), con V_gravedad de 1,2D + f₁L + 0,15S; M_f = M_pr + V_h S_h (Ec. 2.4-4).
- Corte requerido de la viga y de la conexión: V_u = V_h + w_u S_h (§2.5).
- φ_d = 1,00 (estados límite dúctiles) y φ_n = 0,90 (no dúctiles), §2.4.1.
- R_y y R_t de la Tabla A3.2 de AISC 341-22, con filas separadas para perfiles laminados y para placas, o dados en el proyecto. Los aceros que la tabla no lista (por ejemplo A572 Gr. 42 en perfiles, A992 o A913 en placas) necesitan `Ry_*` en el proyecto.

Los límites y las ecuaciones se cotejaron con el texto de AISC 358-22 y AISC 341-22 y se validaron contra los ejemplos 4.3.6 y 4.3.7 del Seismic Design Manual y 6.3-2 y 6.3-3 de la Design Guide 39 (ver [validación](07-validacion.md#aisc-358-22-opción-sísmica)).

| `id` | Verificación | Norma |
|---|---|---|
| `seismic.beam_depth` | Peralte nominal de la viga ≤ W44 (RBS) o W36 (WUF-W, BFP), de la designación del catálogo o d | AISC 358 §5.3.1, §7.3.1, §8.3.1 |
| `seismic.beam_weight` | Peso de la viga ≤ 408 lb/ft (RBS) o 150 lb/ft (WUF-W, BFP) | ídem |
| `seismic.beam_flange_thickness` | t_bf ≤ 2-1/8 in (RBS) o 1 in (WUF-W, BFP) | ídem |
| `seismic.span_depth` | L_cf/d ≥ 7 SMF y 5 IMF (RBS, WUF-W, placas de extremo); 9 SMF y 7 IMF (BFP) | §5.3.1, §6.3.1, §7.3.1, §8.3.1 |
| `seismic.column_depth` | Peralte nominal de la columna ≤ W40 (RBS), W36 (WUF-W, placas de extremo, BFP con losa estructural de concreto) o W14 (BFP con `slab: false`) | §5.3.2, §6.3.2, §7.3.2, §8.3.2 |
| `seismic.beam_flange_slenderness` | b_f/2t_f ≤ 0,30√(E/R_yF_y) (SMF, muy dúctil) o 0,38√(E/R_yF_y) (IMF, moderadamente dúctil); en RBS, b_f en los extremos de los dos tercios centrales del corte | AISC 341 Tabla D1.1b, caso 7; AISC 358 §5.3.1 |
| `seismic.beam_web_slenderness` | h/t_w ≤ 2,5√(E/R_yF_y)(1 − C_a)^2,3 (SMF) o 5,4√(E/R_yF_y)(1 − C_a)^2,3 (IMF), C_a = 0 | AISC 341 Tabla D1.1b, caso 11 |
| `seismic.column_flange_slenderness` | Como la viga, con R_y de la columna | AISC 341 Tabla D1.1b, caso 7 |
| `seismic.column_web_slenderness` | Como la viga, con C_a = P_r/(R_y F_y A_g) y P_r = `column_axial` | AISC 341 Tabla D1.1b, caso 11 |
| `seismic.beam_shear` | V_u ≤ φ_v 0,6 F_y d t_w C_v1 (φ_v = 1,0 y C_v1 = 1 en perfiles laminados del catálogo con h/t_w ≤ 2,24√(E/F_y); 0,90 en secciones armadas), V_u = V_h + w_u S_h | AISC 360 §G2.1; AISC 358 §2.5 |
| `seismic.column_beam_ratio` | SMF: ΣM*_pc > ΣM*_be. M*_pc = Z_c (F_yc − P_r/A_g) en cada columna (2, o 1 sin columna superior), proyectado al eje de la viga con h/(h − d/2) si se dan `column_height_above` y `column_height_below`. ΣM*_be = M_pr + V_h (S_h + d_c/2), y con `two_sided` 2M_pr + (V_h + V_h,mín)(S_h + d_c/2), V_h,mín = 2M_pr/L_h − V_gravedad | AISC 341 §E3.4a, Ec. E3-1 a E3-3 |
| `seismic.panel_zone_thickness` | SMF: t_w ≥ (d_z + w_z)/90, d_z = d − 2t_f, w_z = d_c − 2t_fc | AISC 341 §E3.6e.2, Ec. E3-6 |
| `seismic.doubler_thickness` | SMF con `doubler_plate`: la doble placa con el mismo límite y al menos 1/4 in | AISC 341 §E3.6e.2, §E3.6e.3 |
| `seismic.continuity_plates` | Sin placas de continuidad (RBS, WUF-W, BFP): t_fc ≥ t_lim = b_bf/6; en BFP, ancho de la placa de ala | AISC 341 §E3.6f.1(b), Ec. E3-7 |
| `seismic.continuity_plate_thickness` | Con placas: t ≥ 0,50 t_bf (un lado) o 0,75 t_bf (dos lados); en BFP, t_p | AISC 341 §E3.6f.2(b) |
| `seismic.continuity_plate_width` | Con placas: b_s ≥ (b_bf − t_cw)/2, hasta los bordes del ala de la viga | AISC 341 §E3.6f.2(a) |
| `seismic.continuity_plate_slenderness` | Con placas: b_s/t ≤ 0,56√(E/(R_y F_y)), con R_y de placas del acero `grade` | AISC 341 §E3.6f.2(b)(3), Ec. E3-9 |
| `seismic.rbs_a` | 0,5 b_bf ≤ a ≤ 0,75 b_bf | AISC 358 §5.7, Ec. 5.7-1 |
| `seismic.rbs_b` | 0,65 d ≤ b ≤ 0,85 d | Ec. 5.7-2 |
| `seismic.rbs_c` | 0,1 b_bf ≤ c ≤ 0,25 b_bf | Ec. 5.7-3 |
| `seismic.rbs_moment_at_face` | M_f ≤ φ_d M_pe, M_pe = R_y F_y Z_b | Ec. 5.7-6, 5.7-7 |
| `seismic.wuf_w_plate_thickness` | WUF-W con `web`: espesor de la placa simple ≥ t_bw | §8.5(1) |
| `seismic.wuf_w_plate_weld` | WUF-W con soldadura de filete de la placa simple a la columna: 2φr_w h_p ≥ 0,6 R_y F_yp h_p t_p (h_p = `length`, R_y de placas) | §8.5(2); AISC 360 §J2.4 |
| `seismic.bfp_flange_plate_weld` | Placas de ala con soldadura de penetración completa (CJP) a la columna: penetración ≥ t_p. Un filete no cumple, sea cual sea su resistencia | §7.4.2 |
| `seismic.bfp_beam_flange_rupture` | R_t F_ub Z_b,net ≥ R_y F_yb Z_b, Z_b,net = Z_b − 2(d_hole + 1/16 in) t_f (d − t_f) con los agujeros de las dos alas | §7.5, Ec. 7.5-1 |
| `seismic.bfp_bolt_diameter` | d_b ≤ 1-1/8 in | §7.4.4 |
| `seismic.bfp_bolts` | F_pr = M_f/(d + t_p) ≤ n φ_n r_n, r_n = mín(1,0F_nv A_b, 2,4F_ub d_b t_bf, 2,4F_up d_b t_p), n = 2 × `rows` | Ec. 7.5-3, 7.5-6, 7.5-7 |
| `seismic.bfp_plate_yielding` | F_pr ≤ φ_d F_yp b_fp t_p | Ec. 7.5-8 |
| `seismic.bfp_plate_rupture` | F_pr ≤ φ_n F_up A_n, A_n = mín((b_fp − 2(d_h + 1/16)) t_p, 0,85A_g) | Ec. 7.5-9; AISC 360 §J4.1(b) |
| `seismic.bfp_block_shear` | F_pr ≤ φ_n R_n, el menor del ala de la viga y de la placa (§J4.3, U_bs = 1) | Ec. 7.5-10 |
| `seismic.bfp_plate_compression` | F_pr ≤ φ_n P_n de la placa con KL = 0,65 S₁ (§J4.4) | Ec. 7.5-11 |
| `seismic.end_plate_tbf`, `seismic.end_plate_bbf`, `seismic.end_plate_d`, `seismic.end_plate_tp`, `seismic.end_plate_bp`, `seismic.end_plate_g`, `seismic.end_plate_pf`, `seismic.end_plate_pb` | Límites paramétricos de 4E, 4ES y 8ES (t_bf, b_bf, d, t_p, b_p, g, p_f,i y p_f,o, p_b) | §6.3, Tabla 6.1 |
| `seismic.end_plate_bolt_rupture` | M_f ≤ φ_n M_np = φ_n 2P_t Σh_i (sin efecto palanca), P_t = F_nt A_b | §6.7.1, Ec. 6.7-3, 6.7-4 |
| `seismic.end_plate_yielding` | M_f ≤ φ_d F_yp t_p² Y_p / 1,11, con Y_p de las Tablas 6.2 (4E), 6.3 (4ES) y 6.4 (8ES) de AISC 358-22, casos d_e ≤ s y d_e > s, h_i medidas al centro del ala en compresión y b_p,ef = mín(b_p, b_bf + 1 in) | §6.7.1, Ec. 6.7-5 |
| `seismic.end_plate_shear_yielding` | 4E: F_fu/2 ≤ φ_d 0,6 F_yp b_p,ef t_p, F_fu = M_f/(d − t_bf) | Ec. 6.7-6, 6.7-7 |
| `seismic.end_plate_shear_rupture` | 4E: F_fu/2 ≤ φ_n 0,6 F_up A_n, A_n = [b_p,ef − 2(d_b + 1/8 in)] t_p | Ec. 6.7-8 |
| `seismic.end_plate_stiffener_thickness` | 4ES, 8ES: t_s ≥ t_bw F_yb/F_ys | Ec. 6.7-9 |
| `seismic.end_plate_stiffener_slenderness` | 4ES, 8ES: h_st/t_s ≤ 0,56√(E/F_ys), h_st = `pext` | Ec. 6.7-10 |
| `seismic.end_plate_compression_bolts` | V_u ≤ φ_n n_b F_nv A_b, n_b = 4 (4E, 4ES) u 8 (8ES) | Ec. 6.7-11 |
| `seismic.end_plate_bearing` | V_u ≤ φ_n Σ r_ni, r_ni = mín(1,2 l_c t F_u, 2,4 d_b t F_u) en cada perno del ala en compresión, el menor de la placa y del ala de la columna; l_c es la menor distancia libre a los agujeros vecinos (el corte puede cambiar de sentido) y, en la placa, al borde de la extensión | Ec. 6.7-12; AISC 360 §J3.11 |
| `seismic.end_plate_column_flange` | t_fc ≥ √(1,11 M_f/(φ_d F_yc Y_c)), con Y_c sin rigidizar o rigidizado (Tablas 6.5 y 6.6, DG4 Tablas 3.4 y 3.5) | §6.7.2, Ec. 6.7-13 |

En la misma combinación `AISC 358` se repiten las verificaciones de la columna de las conexiones de momento (§J10, rigidizadores, doble placa y `moment.column_panel_zone`), como pide AISC 341 §E3.6f.1(a):

- Fuerza de ala para los estados límite locales: P_f = 0,85 M_f/d* en RBS y WUF-W (alma soldada a la columna), M_f/(d + t_p) en BFP y M_f/(d − t_bf) en placas de extremo; d* = d − t_bf.
- Zona de panel, solo en SMF (§E3.6e.1 y Comentario, Ec. C-E3-11): ΣM_f/d* sin el factor 0,85, menos V_c = `column_shear`, y φ_v = 1,00 sobre R_n de AISC 360 §J10.6. Con `two_sided`, ΣM_f = M_f + M_f,mín, con M_f,mín = M_pr + V_h,mín S_h de la viga que flecta en sentido contrario. En BFP, d* = d + t_p (AISC 358 §7.5, paso 17). En IMF, AISC 341 §E2.6e no agrega requisitos y la zona de panel se verifica solo con las combinaciones del proyecto.
- En placas de extremo, la fluencia local del alma usa R_n = [C_t(6k_c + 2t_p) + t_bf + 2w] F_yc t_cw, que es la Ec. 6.7-17 con l_b = t_bf + 2w + 2t_p (igual que la Ec. 3.24 de la DG4). El aplastamiento del alma (Ec. 6.7-18) usa el mismo l_b, y la resistencia del ala sin rigidizar (Ec. 6.7-15), φ_d = 1,00.

No se verifican: el arriostramiento lateral de la viga, la zona protegida, los agujeros de acceso de la soldadura, las soldaduras de demanda crítica ni el resto de los detalles de la placa simple de WUF-W (Fig. 8.3) y de RBS (§5.5), que son requisitos de detalle de AISC 358 y AISC 341. En BFP la validación del proyecto exige placas A36 o A572 Gr. 50 (§7.4.1) y pernos A490 o F2280 con la rosca excluida (§7.4.4).

## Momento a columnas HSS (`connections/moment/hss_column.py`)

Viga W a la cara de una columna HSS cuadrada o rectangular. Solo en el motor (`HSSMomentConnection`, `HSSMomentForces`, `ColumnForces`, `check_hss_moment`, `check_hss_moment_envelope`, `hss_moment_detailing`, `omf_checks`); no hay bloque en el proyecto `.ocnx`. Cinco detalles (`HSSDetail`): soldada directa, diafragma externo, placa pasante, WT y diafragma interno. AISC 360-22 no trae ecuaciones propias para estas uniones: §K2.3 envía al Capítulo J con los anchos efectivos de §K1, y la Guía de Diseño 24 (2.ª ed., Capítulo 6) describe cada recorrido de la fuerza.

- **Fuerza de ala:** M/d_m + |P|/2, con d_m = d − t_f (soldada directa y placa a tope), d (pernos y filetes al ala) y d + t_p (placas y WT).
- **Vigas en las dos caras** (`two_sided`): la placa y la viga se revisan con el mayor momento. Al tubo entra la diferencia; con el mismo signo los momentos se equilibran.
- **Cerca del extremo de la columna** (`end_distance` menor que B√(1 − β)): las resistencias de la pared bajan 50 % (§K1.4).
- **Soldada directa:** suele ser parcialmente restringida. Su rigidez no sale de estas verificaciones, sino de la curva M-θ de OpenFEMConex.
- **Diafragma externo:** AISC no tiene ecuación. Por defecto se revisan las franjas como placas del Capítulo J. La ecuación de CIDECT es opcional, para tubo hueco (el coeficiente 3,74 es de columnas rellenas de concreto) y con el menor lado del tubo si es rectangular.
- **Diafragma interno** (`internal_diaphragm`): una placa dentro del tubo frente a cada ala, soldada a la cara cargada y a las paredes laterales. Se revisa como el rigidizador transversal de §J10.8. La DG24 no lo trata: hay que cortar el tubo para soldarlo y, en el ensayo de la UAM, esa soldadura se rompió de forma frágil. Criterios del programa: la placa toma toda la fuerza del ala (§J10.8 permite descontar la resistencia de la pared, pero la cara solo la alcanza con una deformación que la placa impide), en el ancho plano B − 3t o b_f + 5t si es menor, y los filetes no llevan aumento direccional.
- **Marcos ordinarios, OMF** (`omf_checks`, AISC 341-22 §E1.6): si la conexión es totalmente restringida (FR), todos los estados límite con 1,1 R_y M_p/α_s y el corte de la Ec. E1-1, con la viga en sus resistencias esperadas (§A3.2); en las dos caras, los momentos se suman en el tubo. La fluencia del ala de la viga no cuenta, porque es la que da la demanda, y la zona de panel se queda con las fuerzas del análisis (nota de §E1.6b). Si es parcialmente restringida (PR), M_n,PR ≥ 0,5 M_p y el corte con M_n,PR. No hay opción para marcos intermedios ni especiales.
- **Criterios del programa**, sin regla en AISC ni en la DG24: el área de corte de la zona de panel, la soldadura del diafragma externo al tubo, el corte horizontal en la soldadura de la placa pasante y φ = 0,75 con la ecuación de CIDECT. La WT no incluye efecto palanca, como la DG24.

Los resultados llevan el id `hss_moment.<clave>`. Ninguno de estos detalles está precalificado en AISC 358-22.

| id | Verificación | Cláusula |
|---|---|---|
| `hss_moment.web_bolts`, `hss_moment.web_plate_shear_yielding`, `hss_moment.web_plate_shear_rupture`, `hss_moment.web_plate_block_shear`, `hss_moment.web_weld` | Placa simple del alma en corte directo, como en las conexiones a columnas W | §J3.7, §J3.11, §J4.2, §J4.3, §J2.4 |
| `hss_moment.web_support_rupture` | Rotura por corte de la pared en los dos filetes de la placa del alma | §J4.2(b) |
| `hss_moment.web_wall_punching` | Con `web_eccentricity`: V e ≤ φ F_u t l²/5 | Manual Ec. 10-10 |
| `hss_moment.beam_flexural_rupture` | Rotura por flexión de la viga en los agujeros del ala | §F13.1 |
| `hss_moment.flange_bolts`, `hss_moment.flange_plate_block_shear`, `hss_moment.beam_flange_block_shear` | Placa o alma de WT empernada al ala: pernos y bloques de corte de la placa y del ala | §J3.7, §J3.11, §J4.3 |
| `hss_moment.flange_plate_tension_yielding`, `hss_moment.flange_plate_tension_rupture`, `hss_moment.flange_plate_compression` | Placa junto al ala, en el ancho de Whitmore si va empernada; K = 0,65 en compresión | §J4.1, §J4.4; Manual Parte 9 |
| `hss_moment.top_plate_weld_to_beam`, `hss_moment.bottom_plate_weld_to_beam`, `hss_moment.weld_base_metal`, `hss_moment.beam_flange_rupture_at_welds` | Placa con filetes al ala de la viga | §J2.4, §J4.2(b); Manual Ec. 9-6 |
| `hss_moment.flange_yielding` | Soldada directa: F_yb t_f B_e con φ = 0,90 de §J4.1 (la DG24 usa 0,95) | Ec. K1-1, §J4.1(a) |
| `hss_moment.wall_plastification` | Soldada directa, β ≤ 0,85: F_y t² [2(t_f/B)/(1 − β) + 4/√(1 − β)] Q_f | DG24 Tabla 8-2 y ejemplo 6.3; §K1.3 |
| `hss_moment.wall_punching` | Soldada directa: 0,6 F_y t (2t_f + 2B_ep), si el ala es más angosta que B − 2t | Ec. K1-2, §J4.2(a) |
| `hss_moment.sidewall_yielding`, `hss_moment.sidewall_crippling`, `hss_moment.sidewall_buckling` | Soldada directa y WT: las dos paredes laterales. El pandeo, con vigas en las dos caras | §J10.2, §J10.3, §J10.5, §K1.3 |
| `hss_moment.flange_weld` | Filetes del ala con l_e = 2B_e y sin aumento direccional; sin tamaño: CJP | Ec. K5-1 y K5-4 |
| `hss_moment.diaphragm_yielding`, `hss_moment.diaphragm_rupture`, `hss_moment.diaphragm_compression` | Diafragma externo: dos franjas de ancho w_s; en compresión, la mitad de la fuerza en cada una | §J4.1, §J4.4; DG24 §6.2 |
| `hss_moment.diaphragm_cidect` | Con `diaphragm_method = "cidect"`, en lugar de las tres anteriores: 3,17 (t/b)^(2/3) (t_d/b)^(2/3) ((t + h_d)/b)^(1/3) b² F_u de una columna hueca, con φ = 0,75 (Ω = 2,00) elegido por el programa | CIDECT DG9, Tabla 8.3 (no es AISC) |
| `hss_moment.beam_flange_yielding` | Diafragma interno y placa a tope: F_yb b t_f del ala | §J4.1(a) |
| `hss_moment.internal_yielding`, `hss_moment.internal_rupture`, `hss_moment.internal_compression` | Diafragma interno: toda la fuerza del ala en el ancho mín(B − 3t, b_f + 5t); K = 0,65 y largo H − 3t en compresión | §J10.8, §J4.1, §J4.4 |
| `hss_moment.internal_front_weld` | Diafragma interno: filetes a la cara cargada, en ese mismo ancho | §J10.8, §J2.4 |
| `hss_moment.internal_shear_yielding`, `hss_moment.internal_shear_rupture` | Diafragma interno: corte de la placa en 2(H − 3t) con la diferencia de las fuerzas de ala | §J10.8, §J4.2 |
| `hss_moment.internal_width`, `hss_moment.internal_thickness` | Diafragma interno: ancho ≥ 2b_f/3; espesor ≥ t_f/2 y ≥ (B − 3t)/32 | §J10.8(a) y (b) |
| `hss_moment.omf_pr_strength` | OMF con conexión PR: M_n,PR del estado límite más débil ≥ 0,5 M_p | AISC 341-22 §E1.6c(c) |
| `hss_moment.column_weld` | Diafragma: filetes en las dos paredes laterales (2H por fuera, 2(H − 3t) por dentro) con la diferencia de las fuerzas de ala. Placa pasante: P y M de la columna y esa diferencia, por el método elástico. WT: dos soldaduras acampanadas | §J2.4, Tablas J2.2 y J2.5; DG24 ejemplos 6.4 y 6.5 |
| `hss_moment.column_wall_rupture` | Diafragma: corte de las paredes laterales en los filetes. WT: tracción de las dos paredes | §J4.1(b), §J4.2(b) |
| `hss_moment.column_wall_thickness` | Placa pasante: 3,09 D/F_u por la parte usada de la soldadura | Manual Ec. 9-6 |
| `hss_moment.stem_yielding`, `hss_moment.stem_rupture`, `hss_moment.stem_block_shear`, `hss_moment.stem_compression` | Alma de la WT, con el menor entre su largo, el ancho de Whitmore y el ala de la viga | §J4.1, §J4.3, §J4.4 |
| `hss_moment.tee_flange_bending`, `hss_moment.tee_stem_yielding` | WT frente a las dos paredes del tubo, cerca de su extremo: flexión del ala en un largo de hasta 20 t_f y fluencia local del alma con l_b = 2t | §J10.1, Ec. J10-3; DG24 ejemplo 6.5 |
| `hss_moment.panel_zone` | 0,60 F_y · 2t(H − 3t), con la reducción por carga axial, contra la diferencia de las fuerzas de ala menos V_c | §J10.6 con el área de §G4 (criterio del programa) |
| `hss_moment.web_wall_slenderness`, `hss_moment.web_plate_fit`, `hss_moment.web_weld_min_size` | Placa del alma: (B − 3t)/t ≤ 1,40√(E/F_y), cabe en la parte plana y filete mínimo | Manual Parte 10; Tabla B4.1a; Tabla J2.4 |
| `hss_moment.flange_width`, `hss_moment.flange_weld_min_size` | Soldada directa: b_f ≤ B y filete mínimo | DG24 §6.4 y Tabla 8-2A; Tabla J2.4 |
| `hss_moment.tee_fit`, `hss_moment.through_plate_fit`, `hss_moment.column_weld_min_size` | WT con largo ≥ B; placa pasante con ancho ≥ B + 2w; filete mínimo a la columna | DG24 §6.3 y ejemplo 6.4; Tabla J2.4 |
| `hss_moment.diaphragm_slenderness` | w_s/t_p ≤ 0,45√(E/F_y) | Tabla B4.1a, caso 3; DG24 §6.2 |
| `hss_moment.cidect_wall`, `hss_moment.cidect_strip`, `hss_moment.cidect_thickness`, `hss_moment.cidect_angle`, `hss_moment.cidect_slenderness` | Rango de la ecuación: 17 ≤ b/t ≤ 67; 0,07 ≤ h_d/b ≤ 0,4; 0,75 ≤ t_d/t ≤ 2; θ ≤ 30°; (b/2 + h_d)/t_d ≤ 240/√F_y | CIDECT DG9, Tabla 8.3 (no es AISC) |
| `hss_moment.limit_yield_stress`, `hss_moment.limit_ductility`, `hss_moment.limit_wall_slenderness` | F_y ≤ 52 ksi; F_y/F_u ≤ 0,8 (se acepta A500 Gr. C); B/t y H/t ≤ 35 en la soldada directa y la WT | §K1.3; DG24 Tabla 8-2A |
| `hss_moment.bolt_min_spacing`, `hss_moment.bolt_max_spacing`, `hss_moment.bolt_min_edge`, `hss_moment.bolt_max_edge` | Pernos del ala: separación y distancias al borde | §J3.4 a §J3.6 |

## Empalmes (`connections/splice/splice.py`)

Empalmes apernados de viga y de columna con cubreplacas (F7, AISC 360-22 Capítulos J y F13; Manual AISC Partes 7, 9 y 14). Integrados en el proyecto (`splice`), el comando `openconex splice`, la memoria, el plano, el 3D, la interfaz y el cálculo por lotes.

**Empalme de viga** (`type: beam`): dos tramos del mismo perfil con una separación `gap`, una cubreplaca exterior en cada ala (y opcionalmente dos interiores, pernos en doble corte) y dos cubreplacas en el alma. Las alas toman el momento como un par de fuerzas T, C = M/d ∓ P A_f/A, con P positiva en compresión: la carga axial se reparte entre alas y alma según sus áreas (A sin filetes). Las cubreplacas del alma toman V y P_w = P A_w/A aplicados en el eje del empalme; el grupo de pernos de un lado es excéntrico (centro instantáneo, Manual Parte 7) con e medida desde el eje del empalme.

**Empalme de columna** (`type: column`): columna superior e inferior con una cubreplaca exterior en cada ala y rellenos de espesor (d_inf − d_sup)/2 del lado de la columna menos peraltada. Con extremos fresados (`finished_ends`, §M2.6) la compresión pasa por aplastamiento (§J7) y las cubreplacas solo toman la tracción T = M/d − P A_f/A, o M/d + |P|/2 con tracción neta (todas las fuerzas en las alas). El corte débil `V_weak` lo toman los pernos de ala (resultante con la fuerza de ala) y el corte fuerte `V`, cubreplacas del alma opcionales (obligatorias si hay `V`). El momento débil `M_weak` se reparte entre las dos alas: cada grupo de pernos de ala toma M_weak/2 en su plano (método elástico, Manual Parte 7; la demanda es n f_máx, con f_máx la resultante del perno más cargado) y cada cubreplaca de ala la tensión de pico, T + 6 (M_weak/2)/b_p como fuerza equivalente. Sin extremos fresados, las cubreplacas y los pernos toman también la compresión.

| `id` | Verificación | Norma |
|---|---|---|
| `splice.flange_bolts` | Viga: pernos de ala de un lado, 2 Σ mín(corte, aplastamiento o desgarro en el ala, en las cubreplacas). Tracción: el ala desgarra hacia su extremo y las placas hacia el suyo; compresión: las placas hacia el empalme. Gobierna la peor de las dos | §J3.7, §J3.11 |
| `splice.upper_flange_bolts` | Columna superior: igual que la anterior con T, V_weak/2 y M_weak/2 en el plano del ala (método elástico); el corte se reduce por los rellenos (§J5.2) si están de este lado | §J3.7, §J3.11, §J5.2 |
| `splice.lower_flange_bolts` | Columna inferior: igual que la anterior | §J3.7, §J3.11, §J5.2 |
| `splice.flange_plate_tension_yielding` | Fluencia por tracción de las cubreplacas de ala (exterior más interiores) | §J4.1(a) |
| `splice.flange_plate_tension_rupture` | Rotura por tracción de las cubreplacas, A_e = A_n ≤ 0,85 A_g | §J4.1(b) |
| `splice.flange_plate_block_shear` | Bloque de corte de la cubreplaca exterior con su parte de la fuerza: mínimo de los bloques hacia los bordes, entre las líneas y de una sola línea | §J4.3 |
| `splice.inner_plate_block_shear` | Bloque de corte de cada cubreplaca interior (una línea de pernos, centrada en la placa) | §J4.3 |
| `splice.flange_plate_compression` | Compresión de las cubreplacas, K = 0,65, L = separación + 2 l_e del perfil, r de la placa más delgada; no aplica con extremos fresados | §J4.4; Comentario Tabla C-A-7.1 |
| `splice.beam_flange_block_shear` | Bloque de corte del ala de la viga, mínimo de los bloques hacia las puntas y entre las líneas | §J4.3 |
| `splice.upper_flange_block_shear` | Bloque de corte del ala de la columna superior | §J4.3 |
| `splice.lower_flange_block_shear` | Bloque de corte del ala de la columna inferior | §J4.3 |
| `splice.beam_flexural_rupture` | Rotura de la viga en los agujeros del ala, M_n = F_u A_fn S_x / A_fg; aplicable si F_u A_fn < Y_t F_y A_fg | §F13.1, Ec. F13-1 |
| `splice.flange_min_spacing` | Separación mínima de los pernos de ala, 2⅔ d | §J3.4 |
| `splice.flange_min_edge` | Distancia mínima al borde de los pernos de ala (la menor de las del perfil, la placa y los bordes laterales) | §J3.5, Tabla J3.4 |
| `splice.flange_max_spacing` | Separación máxima de los pernos de ala | §J3.6 |
| `splice.flange_max_edge` | Distancia máxima al borde de los pernos de ala | §J3.6 |
| `splice.web_bolts` | Pernos del alma de un lado por centro instantáneo con la resultante de V y P_w; r_n = mín(doble corte, aplastamiento en el alma, aplastamiento y desgarro vertical en las dos placas) | Manual Parte 7; §J3.7, §J3.11 |
| `splice.web_plate_shear_yielding` | Fluencia por corte de las dos cubreplacas del alma | §J4.2(a) |
| `splice.web_plate_shear_rupture` | Rotura por corte de las dos cubreplacas del alma | §J4.2(b) |
| `splice.web_plate_block_shear` | Bloque de corte de las cubreplacas del alma: plano vertical por la línea más alejada y tracción hasta el extremo (U_bs = 0,5 con dos o más líneas) | §J4.3 |
| `splice.web_plate_flexural_yielding` | Flexión de las cubreplacas del alma en la primera línea de pernos, M = V (g/2 + l_e), Z = 2 t h²/4 | §J4.5 |
| `splice.web_plate_flexural_rupture` | Igual, con Z_net = Z − 2 t (d_h + 1/16) Σ\|y_i\| | §J4.5 |
| `splice.web_plate_tension_yielding` | Fluencia por tracción de las cubreplacas del alma con P_w de tracción | §J4.1(a) |
| `splice.web_plate_tension_rupture` | Rotura por tracción de las cubreplacas del alma, A_e ≤ 0,85 A_g | §J4.1(b) |
| `splice.web_plate_fit` | Altura de las cubreplacas del alma dentro de la distancia T = d − 2 k_des | Manual Parte 9 |
| `splice.web_min_spacing` | Separación mínima de los pernos del alma | §J3.4 |
| `splice.web_min_edge` | Distancia mínima al borde de los pernos del alma | §J3.5, Tabla J3.4 |
| `splice.web_max_spacing` | Separación máxima de los pernos del alma | §J3.6 |
| `splice.web_max_edge` | Distancia máxima al borde de los pernos del alma | §J3.6 |
| `splice.column_flange_bearing` | Aplastamiento del ala superior sobre la inferior, R_n = 1,8 F_y A_pb con A_pb = mín(b_f) × espesor de contacto; capacidad nula si las alas no se tocan (hace falta una placa de apoyo, no implementada) | §J7(a), Ec. J7-1 |
| `splice.column_web_bearing` | Aplastamiento del alma con P_w | §J7(a), Ec. J7-1 |
| `splice.filler_thickness` | Rellenos no desarrollados de más de 1/4 in: espesor ≤ 3/4 in | §J5.2(b) |

## Empalmes soldados (`connections/splice/welded.py`)

Empalmes soldados de viga y de columna (F7b, AISC 360-22 Capítulos J y M). En el motor (`WeldedBeamSplice`, `WeldedColumnSplice`, `check_welded_beam_splice`, `check_welded_column_splice`, `check_welded_splice_envelope`) y en el proyecto (`splice.joint`, ver `docs/usuario/03-proyecto.md`), el comando `openconex splice`, la memoria, el plano, el 3D y la ventana de empalmes; `report.splice.check_splice_project` elige el cálculo apernado o soldado y agrega `butt_plate_detailing` una vez. Las fuerzas de ala son las del empalme apernado (T, C = M/d ∓ P A_f/A; en columnas, M/d + |P|/2 con tracción neta). Reutilizan las verificaciones del empalme apernado para los pernos, las cubreplacas apernadas, el alma apernada, el aplastamiento con extremos fresados (`splice.column_flange_bearing`, `splice.column_web_bearing`), los rellenos (`splice.filler_thickness`) y la disposición de pernos.

- **Viga CJP** (`joint="cjp"`): alas y alma con soldadura de penetración completa. Su resistencia es la del metal base (Tabla J2.5).
- **Viga con cubreplacas soldadas** (`joint="plates"`): una cubreplaca sobre cada ala con dos soldaduras de filete longitudinales y, opcionalmente, una transversal en el extremo, a cada lado del empalme; el alma lleva cubreplacas apernadas.
- **Columna PJP o CJP** (`joint="pjp"` o `"cjp"`): la columna superior soldada directamente a la inferior. Con extremos fresados (§J1.4(a)) la compresión va por aplastamiento y las soldaduras de ala toman la tracción más el momento débil como fuerza de pico, T + 3 M_weak/b_f; sin extremos fresados toman también la compresión.
- **Columna soldada en taller y apernada en obra** (`joint="shop_welded"`): las cubreplacas de ala van soldadas a la columna inferior (que debe ser la más peraltada) y apernadas a la superior, con rellenos del lado superior.

| `id` | Verificación | Norma |
|---|---|---|
| `splice.cjp_flange` | CJP de las alas: fluencia por tracción del ala más delgada, A = mín(b_f) mín(t_f), con la mayor fuerza de ala (en columnas, T + 3 M_weak/b_f y la resultante con V_weak/2) | §J2.4, Tabla J2.5; §J4.1(a) |
| `splice.cjp_web_shear` | CJP del alma: fluencia por corte del alma más delgada en la longitud soldada (viga: d − 2t_f − 2 × altura del agujero de acceso; columna: mín(d − 2t_f)) | §J2.4, Tabla J2.5; §J4.2(a) |
| `splice.access_hole_length` | Longitud del agujero de acceso ≥ máx(1,5 t_w; 1½ in) | §J1.6 |
| `splice.access_hole_height` | Altura del agujero de acceso ≥ máx(t_w; ¾ in), sin pasar de 2 in | §J1.6 |
| `splice.flange_weld` | Viga: soldaduras de una cubreplaca de un lado, R_n = máx(R_nwl + R_nwt; 0,85 R_nwl + 1,5 R_nwt) con dos longitudinales y la transversal opcional, para la mayor fuerza de ala | §J2.4(b), Ec. J2-6 |
| `splice.flange_weld_min_size` | Tamaño mínimo según la parte más delgada (cubreplaca o ala) | §J2.2b, Tabla J2.4 |
| `splice.flange_weld_max_size` | Tamaño máximo en el borde de la cubreplaca | §J2.2b(b) |
| `splice.flange_weld_min_length` | Longitud mínima 4w | §J2.2b(c) |
| `splice.flange_weld_length_vs_width` | Sin soldadura transversal: longitud de cada soldadura longitudinal ≥ ancho de la cubreplaca | §J2.2b(e) |
| `splice.flange_weld_base_metal` | Rotura por corte del metal base a lo largo de las dos soldaduras longitudinales, el menor de F_u t de la cubreplaca y del ala | §J4.2(b) |
| `splice.lower_flange_weld` | Columna soldada en taller: soldaduras de una cubreplaca a la columna inferior con F_w = √((T + M_f/b_p)² + V_f²), M_f = M_weak/2 y V_f = V_weak/2 (sin extremos fresados, con la compresión) | §J2.4(b), Ec. J2-6 |
| `splice.lower_flange_weld_min_size` | Igual que `splice.flange_weld_min_size`, con el ala de la columna inferior | §J2.2b, Tabla J2.4 |
| `splice.lower_flange_weld_max_size` | Igual que `splice.flange_weld_max_size` | §J2.2b(b) |
| `splice.lower_flange_weld_min_length` | Igual que `splice.flange_weld_min_length` | §J2.2b(c) |
| `splice.lower_flange_weld_length_vs_width` | Igual que `splice.flange_weld_length_vs_width` | §J2.2b(e) |
| `splice.lower_flange_weld_base_metal` | Igual que `splice.flange_weld_base_metal`, con el ala de la columna inferior | §J4.2(b) |
| `splice.flange_pjp` | PJP de las alas: R_n = 0,60 F_EXX E mín(b_f) con la fuerza de pico T + 3 M_weak/b_f (resultante con V_weak/2). φ = 0,80 (Ω = 1,88) en tracción normal al eje; φ = 0,75 si hay corte débil | §J2.4, Tabla J2.5 |
| `splice.flange_pjp_base_metal` | Metal base del ala en la PJP: fluencia por tracción de mín(b_f) mín(t_f) con la misma fuerza | §J2.4, Tabla J2.5; §J4.1(a) |
| `splice.flange_pjp_min_throat` | Garganta efectiva E ≥ mínimo de la Tabla J2.3 según el ala más delgada | §J2.1b, Tabla J2.3 |
| `splice.web_pjp` | PJP del alma a corte, R_n = 0,60 F_EXX E_w mín(d − 2t_f), φ = 0,75; solo si se suelda el alma | §J2.4, Tabla J2.5 |
| `splice.web_pjp_min_throat` | Garganta efectiva del alma ≥ mínimo de la Tabla J2.3 según el alma más delgada | §J2.1b, Tabla J2.3 |
| `splice.butt_plate_flexure` | Placa de tope de columnas W: franja en voladizo sobre el desfase e entre los ejes de las alas, q e ≤ φ F_y t_p²/4 con q = (máx(T, C) + 3 M_weak/b_f)/b_f del perfil menor; con atiezadores, la franja entre ellos con líneas de fluencia (interpretación del programa, nunca menos que el voladizo). No rige si las alas quedan alineadas | §J4.5 |
| `splice.butt_plate_shear` | Corte de la placa de tope por unidad de ancho, q ≤ φ 0,60 F_y t_p | §J4.2(a) |
| `splice.butt_plate_bearing` | Aplastamiento del ala del perfil menor sobre la placa (extremos cepillados), R_n = 1,8 F_y b_f t_f | §J7(a), Ec. J7-1 |
| `splice.butt_weld_upper_flange`, `splice.butt_weld_lower_flange` | Filetes de cada columna a la placa en las alas (2 b_f − t_w): tracción del ala T + 3 M_weak/b_f (también C sin extremos cepillados) y V_weak/2, con k_ds | §J2.4 |
| `splice.butt_weld_upper_web`, `splice.butt_weld_lower_web` | Filetes del alma (2 (d − 2 t_f)): corte V y la tracción del alma con P de tracción | §J2.4 |
| `splice.butt_weld_upper_min`, `splice.butt_weld_lower_min` | Tamaño mínimo de los filetes de cada columna a la placa | §J2.2b, Tabla J2.4 |
| `splice.butt_plate_width`, `splice.butt_plate_depth` | Tamaño de la placa: lugar para las dos columnas, sus filetes y los atiezadores | §J2.2b |
| `splice.butt_stiffener_thickness`, `splice.butt_stiffener_slenderness`, `splice.butt_stiffener_length`, `splice.butt_stiffener_weld_plate`, `splice.butt_stiffener_weld_member` | Atiezadores de la placa de tope con las reglas de la Guía de Diseño 39 (t_s ≥ t_f F_y/F_ys con el ala del perfil menor, esbeltez, L_st ≥ h_st/tan 30°, soldaduras que desarrollan el atiezador) | DG39 §3.7.4, §3.7.5, §4.2.5 |
| `splice.butt_stiffener_flange_shear` | El ala del perfil menor toma el corte del atiezador en los dos planos junto a su soldadura | §J4.2 |
| `splice.butt_stiffener_reach` | El atiezador llega sobre el ala del perfil mayor: h_st ≥ e − t_f,s/2 + t_f,l/2 | DG39 §4.2.5 |

En las cubreplacas soldadas, la tracción usa A_e = U A_g con U de la Tabla D3.1, caso 4 (1,0 si l ≥ 2w o hay soldadura transversal; 0,87 si l ≥ 1,5w; 0,75 si l ≥ w), y la compresión (`splice.flange_plate_compression`) K = 0,65 con L = separación + 2 × distancia libre hasta el inicio de la soldadura (`setback`). En la columna soldada en taller, la cubreplaca se verifica del lado apernado con `splice.flange_plate_tension_yielding`, `splice.flange_plate_tension_rupture` y `splice.flange_plate_block_shear` con T + 6 (M_weak/2)/b_p. En la placa de tope de columnas (`joint="butt_plate"`, `ButtPlate`, `ButtStiffeners`, `butt_ribs`, `butt_plate_detailing`) las dos columnas van soldadas con filetes alrededor de toda la sección a una placa entre ellas; el perfil menor se apoya en la placa y su fuerza de ala cruza el desfase hasta el ala del mayor. Los atiezadores opcionales van en el perfil menor, en las caras exteriores de sus alas (al menos dos por ala, los extremos en las puntas), con alto por defecto hasta la cara exterior del ala del perfil mayor. Sin ejemplo publicado: se valida con cálculo manual (`tests/splice/test_butt_plate.py`). No se verifican: los requisitos de secciones pesadas (§J1.5, alas de más de 2 in) ni la tenacidad del metal de aporte, que van como notas de instalación.

## Empalmes de angulares (`connections/splice/angle.py`)

Empalmes apernados de un angular (L) o de dos angulares espalda con espalda (2L), típicos de cuerdas de armadura, diagonales y arriostres (F7c, AISC 360-22 Capítulos D, H y J; Manual 16.ª ed., Partes 7 y 9). Solo en el motor (`Angle`, `SpliceAngle`, `LegSplice`, `AngleSplice` (con `slip_critical` y `slip_class` para uniones de deslizamiento crítico), `AngleForces`, `check_angle_splice`, `check_angle_splice_envelope`, `detailing_checks`, `leg_forces`); en el proyecto, bloque `angle_splice` (`io/angle_splice_project.py`), comando `openconex angle-splice` y su ventana; también se usan desde OpenFEMConex. Cada angular tiene un ala vertical (`v`, la que queda espalda con espalda en un 2L) y un ala horizontal (`h`). Los dos tramos (`member_a`, `member_b`) pueden tener distinto espesor. Configuraciones (`AngleSpliceKind`):

- **L-1** (`one_leg`): una cubreplaca en la cara exterior de una sola ala. La cubreplaca toma N con la excentricidad e entre el centroide del angular y su plano medio (interacción §H1); el angular usa U de la Tabla D3.1 (el mayor de los casos 2 y 8).
- **L-2** (`both_legs`): una cubreplaca en la cara exterior de cada ala; U = 1,0 (caso 1).
- **L-3** (`nested`): un ángulo de empalme en la esquina interior, apernado por las dos alas; los rellenos compensan la diferencia de espesor entre tramos.
- **2L-1** (`double_plates`): por cada angular, una cubreplaca contra la espalda del ala vertical (dentro de la separación) y otra bajo el ala horizontal; pernos a corte simple. Las dos cubreplacas verticales deben caber en la separación.
- **2L-2** (`double_central`): una placa entre las alas verticales con pernos a doble corte por los dos angulares (rellenos para completar la separación, §J5.2) y, opcionalmente, cubreplacas bajo las alas horizontales.
- **2L-3** (`double_nested`): un ángulo de empalme en la esquina interior de cada angular.

Reparto de fuerzas (`leg_forces`, elástico sobre la sección del miembro en la junta): σ = N/A + a z + b y con a y b de M_y = ∫σ z dA y M_z = ∫σ y dA (incluye el producto de inercia del angular sencillo); la fuerza de cada ala es ∫σ dA y su momento en el plano, la parte de flexión de esa ala. Con M = 0 la carga axial se reparte según las áreas de las alas (área de línea media, el cuadrado del talón mitad a cada ala). V_z va a las alas verticales y V_y a las horizontales; en un 2L, mitad por angular. El grupo de pernos de cada ala y cada lado toma la fuerza del ala, el corte y el momento en el plano más el corte por la distancia desde la junta al centroide del grupo (método elástico, Manual Parte 7) y se compara con la suma de las resistencias de los pernos (corte, aplastamiento y desgarro en el angular y en el elemento de empalme; en tracción el angular empuja hacia su extremo y la cubreplaca hacia el suyo; en compresión la cubreplaca empuja hacia la junta). Con una sola ala empalmada, esa ala toma N completa y la cubreplaca, además, el momento fuera de su plano M = N e + M (e = x̄ + t_p/2). Los elementos de empalme se verifican con la mayor fuerza de los dos lados.

| `id` | Verificación | Norma |
|---|---|---|
| `angle_splice.v_bolts_a`, `angle_splice.v_bolts_b`, `angle_splice.h_bolts_a`, `angle_splice.h_bolts_b` | Pernos de un ala en un tramo: n f_max (elástico) frente a Σ mín(n_s F_nv A_b × factor de rellenos, aplastamiento y desgarro en el angular y en el elemento). En 2L-2 los pernos del ala vertical van a doble corte y toman las dos alas | §J3.6, §J3.7, §J3.11, §J5.2; Manual Parte 7 |
| `angle_splice.v_slip_a`, `angle_splice.v_slip_b`, `angle_splice.h_slip_a`, `angle_splice.h_slip_b` | Con `slip_critical`: deslizamiento del grupo de un ala en un tramo, n f_max (elástico) frente a n φR_n con T_b de la Tabla J3.1 (dos planos en 2L-2; h_f con rellenos) | §J3.9, Ec. J3-4 |
| `angle_splice.member_a_tension_yielding`, `angle_splice.member_b_tension_yielding` | Fluencia por tracción del miembro en la zona del empalme, F_y A_g (A_g del catálogo si se da) | §D2(a), Ec. D2-1 |
| `angle_splice.member_a_tension_rupture`, `angle_splice.member_b_tension_rupture` | Rotura en la sección neta: A_n = A_g − n (d_h + 1/16) t con un agujero por línea en cada ala empalmada, A_e = U A_n; U = 1,0 con las dos alas, o máx(1 − x̄/l; 0,80 con 4 o más pernos por línea, 0,60 con 3) con una | §D2(b), §D3, Tabla D3.1 casos 1, 2 y 8 |
| `angle_splice.v_block_shear_a`, `angle_splice.v_block_shear_b`, `angle_splice.h_block_shear_a`, `angle_splice.h_block_shear_b` | Bloque de corte del ala del angular: planos de corte por las líneas desde el extremo del tramo, tracción hasta la punta del ala (el talón no es borde libre); un bloque que toma k de las n líneas resiste k/n de la fuerza del ala | §J4.3, Ec. J4-5 |
| `angle_splice.v_element_tension_yielding`, `angle_splice.h_element_tension_yielding` | Fluencia por tracción de la cubreplaca | §J4.1(a) |
| `angle_splice.v_element_tension_rupture`, `angle_splice.h_element_tension_rupture` | Rotura por tracción, A_e = mín(A_n; 0,85 A_g) | §J4.1(b) |
| `angle_splice.v_element_block_shear`, `angle_splice.h_element_block_shear` | Bloque de corte de la cubreplaca o del ala del ángulo de empalme, desde su extremo, hacia sus bordes libres (mismo criterio k/n) | §J4.3 |
| `angle_splice.v_element_compression`, `angle_splice.h_element_compression` | Compresión de la cubreplaca en la junta, K = 0,65, L = separación + 2 l_e,m, r = t/√12 | §J4.4; Comentario Tabla C-A-7.1 |
| `angle_splice.v_element_interaction`, `angle_splice.h_element_interaction` | L-1: cubreplaca con fuerza axial y flexión fuera de su plano, P_r/P_c + 8/9 M_r/M_c (o P_r/2P_c + M_r/M_c), M_c = φ F_y w t²/4 | §H1.1, Ec. H1-1a y H1-1b |
| `angle_splice.nested_tension_yielding` | Ángulo de empalme: fluencia por tracción con la suma de las fuerzas de las dos alas | §J4.1(a) |
| `angle_splice.nested_tension_rupture` | Ángulo de empalme: rotura, A_n con los agujeros de las dos alas, A_e = mín(A_n; 0,85 A_g) | §J4.1(b) |
| `angle_splice.nested_compression` | Ángulo de empalme en compresión, K = 0,65 y r mínimo (eje principal) | §J4.4 |
| `angle_splice.gap_fit` | 2L-1: 2 t_p ≤ separación; 2L-2: t_p ≤ separación | geometría |
| `angle_splice.filler_thickness` | Rellenos no desarrollados de más de 1/4 in: espesor ≤ 3/4 in | §J5.2(b) |
| `angle_splice.v_gage_fillet`, `angle_splice.h_gage_fillet` | Primera línea de pernos fuera del filete: gramil ≥ k_des + d_h/2 (si se da k_des) | Manual Parte 1 (gramiles) |
| `angle_splice.v_min_spacing`, `angle_splice.h_min_spacing`, `angle_splice.v_max_spacing`, `angle_splice.h_max_spacing` | Separación mínima y máxima de los pernos (paso, entre líneas y a través de la junta) | §J3.4, §J3.6 |
| `angle_splice.v_min_edge`, `angle_splice.h_min_edge`, `angle_splice.v_max_edge`, `angle_splice.h_max_edge` | Distancia mínima y máxima al borde: extremo del tramo, extremo de la cubreplaca, punta del ala y bordes de la cubreplaca | §J3.5, §J3.6 |

No se verifican: el miembro a compresión ni a flexión (diseño del miembro), la torsión, el corte perpendicular al ala en L-1 (se toma nulo), la holgura de llave dentro de la separación del 2L ni el tresbolillo (las líneas se suponen alineadas).

## Empalmes de HSS (`connections/splice/hss.py`)

Empalmes de dos tramos de HSS redondo, rectangular o cuadrado, de viga o de columna (F7d, AISC 360-22 Capítulos D, E, F, G, H, J y K; AISC Design Guide 24, 2.ª ed.). Solo en el motor (`HSSSplice`, `HSSSpliceKind`, `FlangeJoint`, `GrooveJoint`, `ButtPlateJoint`, `ThroughPlateJoint`, `SplicePlate`, `TubeWeld`, `SpliceStiffeners`, `Rib`, `HSSForces`, `bolt_positions`, `stiffener_layout`, `check_hss_splice`, `check_hss_splice_envelope`, `detailing_checks`); en el proyecto, bloque `hss_splice` (`io/hss_splice_project.py`), comando `openconex hss-splice` y su ventana; también se usa desde OpenFEMConex. Los dos tramos (`tube_a`, inferior o izquierdo, y `tube_b`) pueden tener distinto tamaño y espesor; el espesor `t` del `HSSShape` es el de diseño. Toda configuración toma N en tracción y en compresión, V_y, V_z, la torsión T, M_y y M_z (`HSSForces`; x a lo largo del miembro, y según el ancho B, z según la altura H; M_y tracciona +z y M_z tracciona +y). Configuraciones (`HSSSpliceKind`):

- **R-1** (`round_flange`): bridas circulares soldadas a los tubos y apernadas entre sí, pernos equiespaciados en un círculo (DG24 §7.3.1).
- **C-1** (`flange_two_sides`) y **C-2** (`flange_four_sides`): bridas rectangulares con pernos en dos o en cuatro lados (DG24 §7.3.3 y §7.3.2). `rows_y` pernos en cada línea z = ±(H_a/2 + b) y `rows_z` en cada línea y = ±(B_a/2 + b).
- **W-1** (`groove`): soldadura directa CJP o PJP con respaldo.
- **P-1** (`butt_plate`): una placa entre los tubos, cada tubo soldado con filete a ella (cambio de sección en columnas).
- **K-1** (`through_plate`): una placa ranurada en los dos tubos (o dos en cruz, `cross_width`) soldada con filetes a sus paredes; la placa cruza la separación entre extremos.

Bridas: la tracción de cada perno sale del método elástico con las placas en contacto donde se aprietan (Manual Parte 7 extendido a dos ejes, `kernel/hss_flange.bolt_tensions`: pernos como resortes solo a tracción y celdas de contacto solo a compresión, plano de deformaciones); la compresión pasa por contacto. Palanca según DG24: en la brida circular, plastificación de la placa con P_eq = n T_max (Ec. 7-9, F_u, φ = 0,75) y tracción del perno k_p T_max con k_p = 1 − 1/f_3 + 1/(f_3 ln(r_1/r_2)) (Ec. 7-10); en las rectangulares, el modelo de la Parte 9 con la longitud tributaria de Thornton p = 2(B + H + πb)/n, b' = b − d_b/2 y F_u en cuatro lados, o p = ancho de la placa a lo largo de la línea / pernos de la línea, b' = b − d_b/2 + t y F_y en dos lados. DG24 desarrolla estos métodos para tracción axial; con momento se aplican al perno más cargado, fuera del rango validado de la guía (lo confirma el modelo de elementos finitos de OpenFEMConex). El corte y la torsión van a los pernos por el método elástico. Las soldaduras tubo-placa toman la tensión elástica de línea N/L + M c/I con V/L y T r/J (k_ds solo en tubos redondos, como DG24 Ej. 7.3; en rectangulares L_w = 2(B + H), como Ej. 7.4); con `finished_ends` el tubo apoya en la placa y la soldadura solo toma la tracción.

Soldadura directa: la CJP desarrolla el metal base y gobiernan las verificaciones de sección de los tubos; la PJP toma la fuerza de pared por unidad de longitud σ_max t con el corte V/L_alma y T/(2A_0) sobre la garganta efectiva. Placa intermedia: si las paredes no coinciden, la placa lleva la fuerza de pared del tubo menor como voladizo sobre el desfase entre ejes de pared. Placa pasante: las placas toman N, los momentos (más V g/2 al final de la separación), V y T; sus soldaduras son un grupo de líneas (cuatro por placa y tubo, en la cara exterior de cada pared) con el método elástico; el tubo se verifica a rotura en la sección ranurada con U de la Tabla D3.1 (caso 5: [1 + (x̄/l)^3,2]^−10 con x̄ = R sen θ/θ − t_p/2, R = D/2, como DG24 Ej. 7.2; caso 6: 1 − x̄/l con x̄ del centroide de media sección; U = 1,0 con dos placas en cruz) y la fuerza equivalente σ_max A_g.

Cartelas (`SpliceStiffeners`, opcionales en `FlangeJoint` y `ButtPlateJoint`; `stiffener_layout` da su posición): placas soldadas a cada tubo y a su placa en el plano del eje del tubo. En las bridas, `between` pone una entre pernos consecutivos (redondas: una cada `every` huecos) y `walls` (rectangulares) las pone en la prolongación de las paredes laterales; en la placa intermedia van `count` por cara (o en total, redondas) sobre el tubo menor, a lo largo del desfase. Se detallan como el rigidizador de placa de extremo de DG39 (§3.7.4, §3.7.5, §4.2.5), que se desarrolla a sí mismo: espesor, esbeltez, largo, soldaduras y corte de la pared (`kernel/stiffener.py`, validado con DG39 Ej. 5.3-2). Con cartelas, la brida no usa los métodos de DG24 (que son para placa sin rigidizar): cada perno tiene un panel apoyado en la cara del tubo y en las cartelas a cada lado (o, sin cartela, abierto hasta la mitad de la distancia al perno vecino, a la longitud tributaria de DG24 o al borde), y su parámetro de líneas de fluencia Y es el menor de los mecanismos de `panel_yield_parameter` (franja en T, Y = (c_1 + c_2)/b'; dos cartelas, Y = 2(c_1 + c_2)/b' + 2h(1/c_1 + 1/c_2); una cartela; abanico alrededor del perno, 4π, recortado por el borde libre). Y reemplaza a p/b' en la placa en T de la Parte 9 del Manual: t_c = √(4T_c/(φ_b F_u Y)), Q = mín[1, (t/t_c)²] (α' = 0, sin el beneficio de la palanca), y cada perno se compara con Q T_c. Es una interpretación del programa: no hay ejemplo publicado de brida HSS rigidizada, y el modelo de elementos finitos de OpenFEMConex la confirma. En la placa intermedia con cartelas a separación libre s, la franja entre cartelas tiene resistencia m_n e ψ con e ψ = mín_x e[(s + 2x)/e + 4e/x]/(s − x) ≥ 1 (empotrada en la pared mayor y en las cartelas).

Cubreplacas laterales (S-1, `SidePlateJoint`, solo tubos rectangulares y cuadrados): una placa en cada cara de un par (±z, a lo ancho de B, y/o ±y, a lo alto de H) solapa ambos tubos, con `rows` filas y `lines` líneas de pernos en cada tubo. Los pernos pasantes (§J3, apriete ajustado) cruzan el tubo y unen las placas de caras opuestas: cada cara tiene su propio plano de corte. Los pernos ciegos (`BlindBolt`) usan la resistencia nominal al corte, φ, Ω, el agujero y los mínimos de separación y borde que da el fabricante; el aplastamiento y el desgarro en la placa y en la pared siguen §J3.11 con el diámetro del perno. N, M_y y M_z se reparten elásticamente sobre la sección de las placas (cada placa recibe una fuerza P y su momento en el plano), V_y va a las placas ±z, V_z a las ±y y la torsión como flujo de corte de Bredt (o como par de un solo par de placas). Sin el par que corresponde, el corte de esa dirección no tiene camino y la verificación falla. Con `finished_ends` y sin separación la compresión pasa por contacto y no reduce la tracción de las placas (conservador). Si los tubos difieren, rellenos de la mitad de la diferencia van sobre el tubo menor (§J5.2). Es una aplicación de las reglas de §J3, §J4 y §D3 al empalme: no hay ejemplo publicado del empalme completo.

La sección de ambos tubos en la junta se verifica con resistencias de sección (pandeo local, sin pandeo del miembro): axial (§D2; §E7 con áreas efectivas, L_c = 0), flexión (§F7.1 a §F7.3 y §F8), corte (§G4 con k_v = 5 y §G5 sin el término de longitud), torsión (§H3.1 sin el término de longitud) e interacción de §H1.1, o la Ec. H3-6 cuando T_r > 0,2 T_c (`kernel/hss_section.py`; propiedades por la línea media con esquinas de radio exterior 2t, como las tablas del Manual).

| `id` | Verificación | Norma |
|---|---|---|
| `hss_splice.tube_a_section`, `hss_splice.tube_b_section` | Sección de cada tubo en la junta con N, V, T y M (resistencias de sección, interacción H1-1 o H3-6) | §D2, §E7, §F7, §F8, §G4, §G5, §H1.1, §H3 |
| `hss_splice.bolts_shear` | Corte del perno más cargado (elástico con V_y, V_z y T) frente a φF_nv A_b | §J3.7; Manual Parte 7 |
| `hss_splice.bolts_tension` | R-1: tracción con palanca k_p T_max frente a F'_nt A_b reducida por el corte | DG24 §7.3.1, Ec. 7-10; §J3.7, §J3.8 |
| `hss_splice.round_plate_a`, `hss_splice.round_plate_b` | R-1: plastificación de la brida, n T_max frente a 0,5 F_up t_p² π f_3 (φ = 0,75, Ω = 2,00) | DG24 §7.3.1, Ec. 7-9 a 7-16 |
| `hss_splice.prying_a`, `hss_splice.prying_b` | C-1 y C-2: tracción del perno más cargado de cada línea frente a Q T_c (T_c con el corte, §J3.8) | DG24 §7.3.2, §7.3.3; Manual Parte 9, Ec. 9-23 a 9-40 |
| `hss_splice.prying_limit_a`, `hss_splice.prying_limit_b` | α' ≤ 1,5 (relación de palanca hasta 50 %) | DG24 §7.3.2 |
| `hss_splice.tributary_a`, `hss_splice.tributary_b` | C-2: p ≤ p_max = 4√(b'(a + b)) | DG24 Ec. 7-18 |
| `hss_splice.slip` | Con `slip_critical`: corte del perno más cargado frente a φR_n con k_sc por su tracción | §J3.9, §J3.10 |
| `hss_splice.bolts_bearing_a`, `hss_splice.bolts_bearing_b` | Aplastamiento y desgarro en cada brida con el corte del perno más cargado | §J3.11 |
| `hss_splice.weld_a`, `hss_splice.weld_b` | Soldadura de cada tubo a su placa (bridas y placa intermedia): tensión elástica de línea | §J2.4; Manual Parte 8 |
| `hss_splice.weld_a_develops_wall`, `hss_splice.weld_b_develops_wall` | R-1: la soldadura desarrolla φF_y A_g de la pared (k_ds = 1,5) | DG24 §7.3.1 |
| `hss_splice.weld_a_min_size`, `hss_splice.weld_b_min_size` | Tamaño mínimo del filete | §J2.2b, Tabla J2.4 |
| `hss_splice.bolts_min_spacing`, `hss_splice.bolts_max_spacing`, `hss_splice.bolts_min_edge` | Separación mínima y máxima de los pernos y distancia mínima al borde de la brida | §J3.4, §J3.5, §J3.6 |
| `hss_splice.nut_clearance_a`, `hss_splice.nut_clearance_b` | b ≥ w + mitad de la tuerca entre vértices (tuerca hexagonal pesada) | Manual Tabla 7-15; ASME B18.2.6 |
| `hss_splice.bolts_within_corners` | C-1 y C-2: ningún perno más allá de las esquinas del tubo menor | DG24 §7.3.2, §7.3.3 |
| `hss_splice.pjp_weld` | W-1 PJP: σ_max t y el corte frente a 0,60 F_EXX E (φ = 0,80 sin corte, 0,75 con corte) | §J2.4, Tabla J2.5 |
| `hss_splice.pjp_min_throat` | W-1 PJP: garganta efectiva mínima | §J2.1b, Tabla J2.3 |
| `hss_splice.groove_alignment` | W-1: desfase de paredes ≤ mín(0,1 t; 1/8 in) | AWS D1.1 (alineación) |
| `hss_splice.groove_transition` | W-1: diferencia de espesores de más de 1/8 in sin transición 1:2,5 | AWS D1.1 |
| `hss_splice.butt_plate_flexure`, `hss_splice.butt_plate_shear` | P-1 con paredes desfasadas: q e frente a φF_y t_p²/4 y q frente a φ0,6 F_y t_p, q = máx\|σ\| t del tubo menor | §J4.5, §J4.2(a) (franja en voladizo) |
| `hss_splice.butt_plate_size` | P-1: placa ≥ tubo mayor + 2w en cada dirección | geometría |
| `hss_splice.stiffened_panel_a`, `hss_splice.stiffened_panel_b` | R-1, C-1 y C-2 con cartelas: tracción de cada perno frente a Q T_c, con t_c = √(4T_c/(φ_b F_u Y)) y Q = mín[1, (t/t_c)²]; Y es el parámetro de líneas de fluencia del panel del perno (interpretación del programa) | Manual Parte 9, Ec. 9-30; DG39 §3.4 |
| `hss_splice.stiffener_thickness_a`, `hss_splice.stiffener_thickness_b` | Cartelas: t_s ≥ t F_y/F_ys de la pared del tubo | DG39 §3.7.4, Ec. 3-36 (por analogía) |
| `hss_splice.stiffener_slenderness_a`, `hss_splice.stiffener_slenderness_b` | Cartelas: h_st/t_s ≤ 0,56√(E/F_ys), siempre (el momento se invierte) | DG39 §3.7.4, Ec. 3-37 |
| `hss_splice.stiffener_length_a`, `hss_splice.stiffener_length_b` | Cartelas: L_st ≥ h_st/tan 30° | DG39 §4.2.5, Ec. 4-4 |
| `hss_splice.stiffener_wall_shear_a`, `hss_splice.stiffener_wall_shear_b` | Pared del tubo junto a la cartela: 0,60 F_ys t_s ≤ φ 2 × 0,60 F_y t (dos planos) | §J4.2(a) (por unidad de longitud) |
| `hss_splice.stiffener_weld_plate_a`, `hss_splice.stiffener_weld_plate_b` | Filetes de la cartela a la placa: desarrollan F_ys t_s (k_ds = 1,5) | DG39 §3.7.5; §J2.4 |
| `hss_splice.stiffener_weld_member_a`, `hss_splice.stiffener_weld_member_b` | Filetes de la cartela al tubo: desarrollan 0,60 F_ys t_s (k_ds = 1,0) | DG39 §3.7.5; §J2.4 |
| `hss_splice.stiffener_nut_clearance_a`, `hss_splice.stiffener_nut_clearance_b` | Distancia del perno a la cara de la cartela ≥ w + mitad de la tuerca entre vértices | Manual Tabla 7-15; ASME B18.2.6 |
| `hss_splice.through_plate_interaction` | K-1: placas en la separación con N y M (+ V g/2), compresión con K = 0,65 en la separación | §J4.1, §J4.4, §J4.5, §H1.1 |
| `hss_splice.through_plate_shear` | K-1: V/V_c + T/T_c de las placas (corte 0,6 F_y A, torsión de Saint-Venant) | §J4.2(a) |
| `hss_splice.through_plate_weld_a`, `hss_splice.through_plate_weld_b` | K-1: grupo de líneas de filete en cada tubo, método elástico | §J2.4; Manual Parte 8 |
| `hss_splice.tube_a_base_metal`, `hss_splice.tube_b_base_metal` | K-1: metal base del tubo por línea de soldadura, φ0,6 F_u t | §J4.2(b); DG24 §7.2 |
| `hss_splice.through_plate_a_base_metal`, `hss_splice.through_plate_b_base_metal` | K-1: metal base de la placa, φ0,6 F_u t_p/2 por línea | §J4.2(b) |
| `hss_splice.tube_a_net_rupture`, `hss_splice.tube_b_net_rupture` | K-1: rotura del tubo en la sección ranurada, σ_max A_g frente a φF_u U A_n | §D2(b), §D3, Tabla D3.1 casos 5 y 6 |
| `hss_splice.through_plate_weld_a_min_size`, `hss_splice.through_plate_weld_b_min_size`, `hss_splice.through_plate_weld_a_min_length`, `hss_splice.through_plate_weld_b_min_length` | K-1: tamaño y longitud mínimos de los filetes | §J2.2b |
| `hss_splice.through_plate_weld_length_a`, `hss_splice.through_plate_weld_length_b` | K-1 con una placa: l ≥ D (redondo) o l ≥ H (rectangular) para el rezago de cortante | Tabla D3.1, casos 5 y 6 |
| `hss_splice.through_plate_width`, `hss_splice.through_plate_cross_width` | K-1: las placas cruzan todo el tubo | geometría |
| `hss_splice.side_bolts_z_a`, `hss_splice.side_bolts_z_b`, `hss_splice.side_bolts_y_a`, `hss_splice.side_bolts_y_b` | S-1: perno más cargado de cada cubreplaca en cada tubo (método elástico con P, V y M_p + V x̄) frente a mín(un plano de corte F_nv A_b, o R_nv del fabricante para pernos ciegos; aplastamiento y desgarro en la placa y en la pared del tubo), reducido por rellenos | §J3.7, §J3.11, §J5.2; Manual Parte 7 |
| `hss_splice.side_plate_z_tension_yielding`, `hss_splice.side_plate_z_tension_rupture`, `hss_splice.side_plate_y_tension_yielding`, `hss_splice.side_plate_y_tension_rupture` | S-1: cubreplaca con P + 6(\|M_p\| + \|V\| e)/b_p, A_e = A_n ≤ 0,85 A_g | §J4.1 |
| `hss_splice.side_plate_z_compression`, `hss_splice.side_plate_y_compression` | S-1: compresión de la cubreplaca en la separación, L = g + 2 l_e,m, K = 0,65 (no rige con extremos fresados sin separación) | §J4.4 |
| `hss_splice.side_plate_z_shear_yielding`, `hss_splice.side_plate_z_shear_rupture`, `hss_splice.side_plate_y_shear_yielding`, `hss_splice.side_plate_y_shear_rupture` | S-1: corte en el plano de la cubreplaca (V más la torsión) | §J4.2 |
| `hss_splice.side_plate_z_block_shear`, `hss_splice.side_plate_y_block_shear` | S-1: bloque de corte de la cubreplaca con su fuerza axial (tres patrones) | §J4.3 |
| `hss_splice.side_wall_z_a_block_shear`, `hss_splice.side_wall_z_b_block_shear`, `hss_splice.side_wall_y_a_block_shear`, `hss_splice.side_wall_y_b_block_shear` | S-1: bloque de corte en la pared del tubo entre las líneas exteriores de pernos | §J4.3 |
| `hss_splice.side_tube_a_net_rupture`, `hss_splice.side_tube_b_net_rupture` | S-1: rotura del tubo en la fila de agujeros, σ_max A_g frente a φF_u U A_n; U = 1 con las cuatro caras, U = 1 − x̄/l con un par | §D2(b), §D3, Tabla D3.1 caso 2 |
| `hss_splice.side_shear_path` | S-1: V_y sin cubreplacas en ±z o V_z sin cubreplacas en ±y no tiene camino (falla) | camino de cargas |
| `hss_splice.side_bolts_z_min_spacing`, `hss_splice.side_bolts_z_max_spacing`, `hss_splice.side_bolts_z_min_edge`, `hss_splice.side_bolts_z_max_edge`, `hss_splice.side_bolts_y_min_spacing`, `hss_splice.side_bolts_y_max_spacing`, `hss_splice.side_bolts_y_min_edge`, `hss_splice.side_bolts_y_max_edge` | S-1: separación y distancia al borde (pernos ciegos: mínimos del fabricante si se dan) | §J3.4, §J3.5, §J3.6 |
| `hss_splice.side_bolts_z_on_flat`, `hss_splice.side_bolts_y_on_flat` | S-1: las líneas de pernos caben en la parte plana de la cara, (n_l − 1) g + d_h ≤ B − 3t | §B4.1b(d) |
| `hss_splice.side_filler_z_a`, `hss_splice.side_filler_z_b`, `hss_splice.side_filler_y_a`, `hss_splice.side_filler_y_b` | S-1: relleno no desarrollado ≤ 3/4 in | §J5.2 |
| `hss_splice.side_plate_z_width`, `hss_splice.side_plate_y_width` | S-1 con cuatro caras: las cubreplacas no se cruzan en las esquinas (b_z ≤ B, b_y ≤ H) | geometría |
| `hss_splice.side_bolts_crossing` | S-1 con pernos pasantes en cuatro caras: las filas de un par y del otro están a distinta altura, \|Δx\| ≥ d_h | geometría |

No se verifican: el pandeo del miembro (análisis global), la flexión local de las paredes del tubo mayor bajo la placa intermedia (se supone que la placa reparte en la línea de pared), el desgarro laminar de la placa intermedia, la palanca de bridas con momento dentro del rango de la DG24 (se aplica al perno más cargado) y la variante de K-1 con cubreplacas apernadas.

## Apoyo de armadura (`connections/truss/support.py`)

Apoyo apernado de una armadura en una columna HSS o W (Manual 16.ª ed., Parte 13, conexiones de apoyo de armaduras). Las barras de la armadura (cuerdas, montante, diagonal) se sueldan a una placa de armadura, que se apernan a una placa de columna soldada a la cara de la HSS con atiezadores triangulares entre las filas de pernos. Motor: `TrussSupport`, `check_truss_support`, `check_truss_support_envelope`, `detailing_checks`. En el proyecto, bloque `truss_support` (`io/truss_project.py`: arma el modelo y combina las fuerzas de las barras de `member_forces` con los factores de cada combinación; P y M de la columna salen de los casos), comando `openconex truss` y su ventana (`gui/truss_support.py`); también se usa desde OpenFEMConex. Las fuerzas se dan por barra (N, V_y, V_z, M_x, M_y, M_z en el extremo, ejes x saliendo de la columna, z hacia arriba) y se reducen al centro de la placa (`resultant`); también se puede dar la resultante. La tracción de cada fila de pernos se obtiene con el eje neutro elástico del grupo y la zona comprimida de la placa (`kernel/bolt_normal.py`, Manual Parte 7, caso II); el momento fuera del plano se reparte entre las columnas de pernos. Sin atiezadores, la placa se verifica como T-stub de la Parte 9 con ancho igual al paso. En una columna W (`WColumnSide`) no hay placa de columna: la placa de armadura se aperna al ala (`TrussSupport.column_face`) y las verificaciones de la columna son las del alma (§J10.2, §J10.3) en lugar de las de la HSS.

| `id` | Verificación | Norma |
|---|---|---|
| `truss.bolt_tension` | Tracción del perno más cargado (eje neutro elástico) | §J3.7, Ec. J3-1; Manual Parte 7 |
| `truss.bolt_shear` | Corte del perno: V y H repartidos por igual más la torsión (elástico) | §J3.7, Ec. J3-1 |
| `truss.bolt_combined` | Interacción tracción y corte, F'_nt | §J3.8 |
| `truss.bolt_slip` | Deslizamiento con reducción por tracción (si es de deslizamiento crítico) | §J3.9, §J3.10 |
| `truss.column_plate_panel` | Placa de columna: líneas de fluencia del panel entre atiezadores alrededor del perno, R_n = m_p [2(h_1 + h_2)/c + 2a/h_1 + 2a/h_2], m_p = F_y t²/4 | análisis racional, §B3.1 (ver `plate.yield_line`) |
| `truss.column_plate_prying` | Placa de columna: tracción con efecto palanca, T-stub de ancho equivalente p = 2 R_n b'/(F_y t²) | Manual Parte 9 |
| `truss.column_plate_bearing` | Aplastamiento en el agujero | §J3.11(a) |
| `truss.column_plate_tearout` | Desgarro en el agujero | §J3.11(b) |
| `truss.column_plate_min_spacing` | Separación mínima | §J3.4 |
| `truss.column_plate_max_spacing` | Separación máxima | §J3.6 |
| `truss.column_plate_min_edge` | Distancia mínima al borde | §J3.5, Tabla J3.4 |
| `truss.column_plate_max_edge` | Distancia máxima al borde | §J3.6 |
| `truss.truss_plate_panel` | Igual que `truss.column_plate_panel`, en la placa de armadura | análisis racional |
| `truss.truss_plate_prying` | Igual que `truss.column_plate_prying`, en la placa de armadura | Manual Parte 9 |
| `truss.truss_plate_bearing` | Aplastamiento en el agujero de la placa de armadura | §J3.11(a) |
| `truss.truss_plate_tearout` | Desgarro en el agujero de la placa de armadura | §J3.11(b) |
| `truss.truss_plate_min_spacing` | Separación mínima | §J3.4 |
| `truss.truss_plate_max_spacing` | Separación máxima | §J3.6 |
| `truss.truss_plate_min_edge` | Distancia mínima al borde | §J3.5, Tabla J3.4 |
| `truss.truss_plate_max_edge` | Distancia máxima al borde | §J3.6 |
| `truss.column_sidewall_compression` | Paredes laterales de la HSS bajo la compresión de la placa (`hss.sidewall_yielding`) | §K2.3, §J10.2 |
| `truss.column_sidewall_crippling` | Aplastamiento de las paredes laterales (`hss.sidewall_crippling`) | §K2.3, §J10.3; §K1.3 |
| `truss.column_sidewall_tension` | Paredes laterales bajo la tracción de los pernos, l_b = tramo de filas en tracción + 5 t_p | §K2.3, §J10.2 |
| `truss.column_plate_weld` | Soldadura acampanada de la placa de columna a las esquinas redondeadas de la HSS, garganta de la Tabla J2.2 con R = 2t | §J2.1, Tabla J2.2; §J2.4, Ec. J2-3 |
| `truss.column_wall_plastification` | Pared de la HSS bajo el atiezador: F_n = 1,5 F e/L sobre la línea de fluencia de `hss.wall_plastification` con B_b = L/2, H_b = t_s + 2w | análisis racional, §J3.13 |
| `truss.stiffener_wall_weld` | Soldadura del atiezador a la pared de la HSS (método elástico) | §J2.4, Ec. J2-4 |
| `truss.stiffener_plate_weld` | Soldadura del atiezador a la placa de columna (método elástico) | §J2.4, Ec. J2-4 |
| `truss.stiffener_yielding` | Atiezador como placa transversal sobre la HSS (`hss.transverse_yielding`) | §K1.2a, Ec. K1-1 |
| `truss.column_flange_prying` | Columna W (`WColumnSide`): la placa de armadura se aperna al ala, que toma el lugar de la placa de columna; T-stub de la Parte 9 con b hasta la cara del alma (`Panel(c = g/2 − t_w/2)`) y ancho igual al paso | Manual Parte 9 |
| `truss.column_flange_bearing`, `truss.column_flange_tearout` | Aplastamiento y desgarro de los pernos en el ala | §J3.11 |
| `truss.column_flange_min_spacing`, `truss.column_flange_max_spacing`, `truss.column_flange_min_edge`, `truss.column_flange_max_edge` | Detallado de los pernos en el ala (el ala es continua: solo el borde lateral) | §J3.4 a §J3.6 |
| `truss.column_flange_panel` | Solo si se dan atiezadores entre filas en el ala (`Panel.stiffener_spacing`) | análisis racional |
| `truss.column_web_compression` | Columna W: fluencia local del alma bajo la zona comprimida, l_b = largo de contacto (`local.web_local_yielding`; Ec. J10-3 si la columna termina en la unión) | §J10.2 |
| `truss.column_web_crippling` | Columna W: aplastamiento del alma bajo la zona comprimida (`local.web_local_crippling`) | §J10.3 |
| `truss.column_web_tension` | Columna W: fluencia local del alma bajo la tracción de los pernos, l_b = tramo de filas en tracción | §J10.2 |
| `truss.member_weld` | Soldadura del extremo de cada barra a la placa, método elástico con N, M_y y M_z (id `truss.member_weld.<barra>`) | §J2.4, Ec. J2-4 |
| `truss.member_yielding` | Fluencia en tracción del extremo de la barra (id `truss.member_yielding.<barra>`) | §J4.1(a) |
| `truss.member_rupture` | Rotura en tracción con A_e = U A_g, U dado (1,0 con soldadura en todos los elementos) (id `truss.member_rupture.<barra>`) | §J4.1(b) |

La verificación de la columna completa (fuerza axial y flexión de la HSS) es solo informativa: `ColumnForces` corrige Q_f, pero no se verifica la barra. No se verifican: el bloque de corte de la placa de armadura alrededor de las soldaduras de las barras ni las barras fuera de la zona de conexión.

## Nudos de armadura HSS (`connections/truss/hss_joint.py`)

Nudos soldados de tubo a tubo en T, Y, X, K y N (AISC 360-22 Capítulo K; Design Guide 24, 2.ª ed.). Solo en el motor (`HSSJoint`, `check_hss_joint`, `check_hss_joint_envelope`, `chord_side_forces`); no hay bloque en el proyecto `.ocnx`. Un cordón rectangular o cuadrado admite diagonales rectangulares, cuadradas o redondas; uno redondo, solo redondas. En una K, `gap` es la distancia entre las puntas de las diagonales sobre la cara del cordón, negativa si se traslapan; la excentricidad y el traslape salen de ella (`eccentricity`, `overlap`) y `gap_for_eccentricity` hace la cuenta inversa.

**Fuerzas.** En cada diagonal N (tracción positiva) y, en T, Y y X, momentos en el plano y fuera de él. En el cordón, N, M, V y T a cada lado del nudo; M positivo comprime la cara de la primera diagonal y V es la suma de las fuerzas a la izquierda de la sección, positiva hacia esa cara. `opposite` es una fuerza normal al cordón en la cara sin diagonales (una correa). `chord_side_forces` da N, M y V del otro lado por equilibrio.

**Reparto en cada combinación** (`classify`, §K3(b)). Se comparan las componentes normales al cordón, P sen θ. Si las dos diagonales de una K se equilibran con una diferencia de hasta 20 %, el nudo es una K. Si no, la parte equilibrada es una K; de la diferencia, lo que equilibra una fuerza en la cara opuesta es una X y el resto, que toma el corte del cordón, una Y. La utilización de la diagonal es la suma de las partes. Si las diagonales están muy separadas (e/H > 0,25 o g/B > 1,5(1 − β_eff)) se tratan como dos Y.

Los identificadores terminan en el tipo de unión y la diagonal: `hss_joint.chord_plastification.k1` es la parte K de la diagonal 1, y `.y12` o `.x12`, el conjunto de dos diagonales que empujan o tiran a la vez.

360-22 no tiene ecuaciones para T, Y y X con cordón rectangular y carga axial: remite al Capítulo J. Se usan las Tablas 9-2 y 10-2 de la Guía 24.

| id | Verificación | Cláusula |
|---|---|---|
| `hss_joint.chord_plastification` | Plastificación de la cara. Redondo: T/Y (K3-2), X (K3-3), K (K3-4 y K3-5, con Q_g). Rectangular: T/Y/X con β ≤ 0,85, F_y t² [2η/(1 − β) + 4/√(1 − β)] Q_f, interpolada hasta las paredes laterales si β < 1; K con separación (K3-7) | Tablas K3.1 y K3.2; DG24 Tabla 9-2 |
| `hss_joint.chord_punching` | Punzonado del cordón: redondo (K3-1) si D_b < D − 2t; rectangular si B_b ≤ B − 2t y (β > 0,85 o B/t < 10); en K con separación (K3-8) si las diagonales no son cuadradas | Tablas K3.1 y K3.2; DG24 Tabla 9-2 |
| `hss_joint.branch_yielding` | Fluencia local de la diagonal con anchos efectivos: T/Y/X con β ≥ 0,85; K con separación (K3-9); traslape (K3-10 a K3-15), también en la parte que no es K | Tabla K3.2; DG24 Tabla 9-2 |
| `hss_joint.sidewall_yielding` | Paredes laterales, 2F_y t (7,5t + l_b), con β > 0,85 (3,75t si el extremo del cordón está a menos de H) | §J10.2; DG24 Ec. 2-17 |
| `hss_joint.sidewall_crippling` | T/Y en compresión: aplastamiento local de las paredes con la altura completa H | §J10.3; DG24 Ec. 2-19 a 2-21 |
| `hss_joint.sidewall_buckling` | X en compresión: pandeo de las paredes; con l_b ≥ H, cada pared es una columna con KL/r = 3,46(H/t − 3)/√(sen θ) | §J10.5, §E3; DG24 §2.8 |
| `hss_joint.chord_shear` | Corte del cordón entre las diagonales, sumando el corte que ya lleva el cordón: K con separación si H < B, si actúa como dos Y o si se da V, y X inclinada con separación proyectada | §G4, §G5; DG24 Ec. 2-24 |
| `hss_joint.chord_plastification_ip` | Momento en el plano: plastificación del cordón, redondo (K4-1) o rectangular con β ≤ 0,85 | Tabla K4.1; DG24 Ec. 2-6 |
| `hss_joint.chord_plastification_op` | Momento fuera del plano: plastificación del cordón, redondo (K4-3) o rectangular con β ≤ 0,85 | Tabla K4.1; DG24 Ec. 10-6 |
| `hss_joint.chord_punching_ip` | Momento en el plano: punzonado del cordón redondo (K4-2) | Tabla K4.1 |
| `hss_joint.chord_punching_op` | Momento fuera del plano: punzonado del cordón redondo (K4-4) | Tabla K4.1 |
| `hss_joint.sidewall_ip` | Momento en el plano: paredes laterales con β > 0,85; 0,8F_y en X | Ec. K4-8; DG24 Ec. 10-4 |
| `hss_joint.sidewall_op` | Momento fuera del plano: paredes laterales con β > 0,85; 0,8F_y en X | Ec. K4-6 |
| `hss_joint.branch_yielding_ip` | Momento en el plano: fluencia local de la diagonal con β > 0,85, no menos que las dos paredes en el plano | DG24 Ec. 10-3 |
| `hss_joint.branch_yielding_op` | Momento fuera del plano: fluencia local de la diagonal con β > 0,85 | DG24 Ec. 10-9 |
| `hss_joint.chord_distortion` | Momento fuera del plano sin equilibrar: distorsión de la sección del cordón | Ec. K4-7 |
| `hss_joint.interaction` | Utilización total de la diagonal: suma de las partes K, Y y X más los momentos (el del plano al cuadrado con cordón redondo) | §K3(b), Ec. K4-5 y K4-9 |
| `hss_joint.weld` | Soldadura: longitud efectiva (K5-5 a K5-16) contra las fuerzas, sin aumento direccional, o garganta que desarrolla la pared de la diagonal | §K5, §J2.4; DG24 §3.5 |
| `hss_joint.weld_min_size` | Tamaño mínimo del filete | §J2.2b, Tabla J2.4 |
| `hss_joint.chord_section` | Sección del cordón a cada lado del nudo, con la mitad del momento de la excentricidad si los momentos no lo incluyen | §H1.1, §H3.2 |
| `hss_joint.limit_chord_slenderness` | Esbeltez de las paredes del cordón | Tablas K3.1A y K3.2A |
| `hss_joint.limit_branch_slenderness` | Esbeltez de las paredes de la diagonal, con el límite de compresión si hay compresión o momento | Tablas K3.1A y K3.2A |
| `hss_joint.limit_width_ratio` | Ancho de la diagonal entre ancho del cordón; β_eff ≥ 0,35 en K con separación | Tablas K3.1A y K3.2A; DG24 §9.7 |
| `hss_joint.limit_aspect_ratio` | 0,5 ≤ alto/ancho ≤ 2 en los tubos rectangulares | Tabla K3.2A |
| `hss_joint.limit_material` | F_y ≤ 52 ksi y F_y/F_u ≤ 0,8 (se acepta el A500, como la nota de la tabla para el Grado C) | Tablas K3.1A y K3.2A |
| `hss_joint.limit_eccentricity` | −0,55 ≤ e/H ≤ 0,25 | Tablas K3.1A y K3.2A |
| `hss_joint.limit_gap` | g ≥ t_b1 + t_b2; en cordón rectangular, 0,5 ≤ g/[B(1 − β_eff)] ≤ 1,5 | Tablas K3.1A y K3.2A |
| `hss_joint.limit_overlap` | 25 % ≤ O_v ≤ 100 % | Tablas K3.1A y K3.2A |
| `hss_joint.limit_branch_ratio` | Espesores y anchos de las dos diagonales; la que se traslapa no puede ser más ancha que la otra | Tablas K3.1A y K3.2A |
| `hss_joint.limit_out_of_plane_angle` | Diagonal a 90° si hay momento fuera del plano con cordón rectangular | DG24 Tabla 10-2 |
| `hss_joint.end_distance` | Distancia del borde de la diagonal al extremo libre del cordón: B√(1 − β) o D(1,25 − β/2) | §K1, Ec. K1-7 y K1-8 |

Fuera de un límite de aplicación las resistencias no valen y el nudo no cumple.

**Interpretaciones del programa.** El momento de la excentricidad no entra en Q_f mientras e/H esté dentro de los límites de una K (Guía §9.2); si el nudo actúa como dos Y, entra la mitad a cada lado. Q_f usa toda la fuerza del cordón en todas las partes de la diagonal (la Guía, en el ejemplo 9.5, separa la de cada parte). Dos diagonales que empujan o tiran a la vez en la misma cara se verifican por separado y juntas, con la huella combinada (Guía, ejemplo 9.3); en cordón redondo se suman las utilizaciones. Con 0,85 < β < 1 la plastificación se interpola hasta la fluencia de las paredes (CIDECT DG3) y también se verifican las paredes. Si una diagonal trabaja como K y como Y o X, o si hay traslape, la soldadura usa la menor longitud efectiva. La Ec. 10-3 con diagonales inclinadas puede dar menos que las dos paredes en el plano, que son efectivas: esa es la resistencia mínima. La diagonal que se traslapa no puede ser más ancha que la otra, aunque la tabla no lo escribe. Una soldadura de diagonal redonda con momento debe desarrollar la pared.

## Viga sobre columna (`connections/beam_on_column/support.py`)

Viga W o armada, continua sobre una columna W o HSS (rectangular, cuadrada o redonda). Solo en el motor (`BeamOnColumn`, `check_beam_on_column`, `check_beam_on_column_envelope`, `detailing_checks`); se usa desde OpenFEMConex. Configuraciones: VC-1 placa superior empernada con cuatro pernos, VC-2 con rigidizadores, VC-3 soldada (con o sin placa) y VC-4 cerca del extremo de la viga. VC-5 es cualquiera de ellas con la viga inclinada (`slope`, hasta 15°); VC-7 y VC-8, con la viga de peralte variable o acartelada (`BeamAtColumn.profile`).

`SupportForces` lleva el corte que cada lado de la viga baja a la columna, el momento de la viga a cada lado (positivo tracciona el ala inferior), la carga sobre el ala superior en la columna y las fuerzas horizontales. `column_forces` saca por equilibrio la compresión y los momentos en la cabeza de la columna.

| Identificador | Qué verifica | Referencia |
|---|---|---|
| `beam_on_column.support_restraint` | El ala superior está sujeta y hay riostra al ala inferior o rigidizadores de altura completa; si no, la conexión no cumple | DG24 §6.1; Apéndice 6 |
| `beam_on_column.brace_strength` | Fuerza exigida a la riostra: 0,01 P_r de la columna más 0,02 M_r C_d/h_o del ala inferior comprimida, sumadas como en una viga-columna (§6.4(b)) | Apéndice 6 §6.2.2, §6.3.1b |
| `beam_on_column.brace_stiffness` | Rigidez exigida: (1/φ o Ω)(8 P_r/L_br,c + 10 M_r C_d/(L_br,b h_o)), φ = 0,75, Ω = 2,00, con las longitudes reales sin arriostrar | Apéndice 6 §6.2.2, §6.3.1b |
| `beam_on_column.joint_stiffness` | La misma rigidez, dada por los rigidizadores en voladizo desde el ala inferior en serie con la columna articulada en la base: [d³/(3 E I_st) + d² L_c/(3 E I_c)]⁻¹. No cuenta pernos ni placa | DG24 §6.1; elasticidad |
| `beam_on_column.bolt_tension` | Pernos que giran sobre la cara comprimida de la columna, más la tracción por el momento fuera del plano | DG24 Ej. 6.1; §J3.7 |
| `beam_on_column.bolt_shear` | Fuerzas horizontales y fuerza de la sujeción entre cuatro pernos | §J3.7 |
| `beam_on_column.bolt_combined` | Interacción tracción y corte, F'_nt | §J3.8 |
| `beam_on_column.bolt_slip` | Deslizamiento con reducción por tracción (si es de deslizamiento crítico) | §J3.9, §J3.10 |
| `beam_on_column.flange_prying` | Ala inferior como T-stub desde la cara del alma, con el ancho tributario del ejemplo 6.1 | Manual Parte 9 |
| `beam_on_column.plate_prying` | Placa superior como T-stub desde la cara de la columna | Manual Parte 9 |
| `beam_on_column.plate_bearing` | Aplastamiento en los agujeros de la placa | §J3.11 |
| `beam_on_column.plate_tearout` | Desgarro en los agujeros de la placa | §J3.11 |
| `beam_on_column.flange_bearing` | Aplastamiento en los agujeros del ala | §J3.11 |
| `beam_on_column.flange_tearout` | Desgarro en los agujeros del ala; cuenta el extremo de la viga | §J3.11 |
| `beam_on_column.flange_local_bending` | Flexión local del ala bajo la tracción de una fila de pernos o de una cara soldada | §J10.1 |
| `beam_on_column.web_tension` | Fluencia local del alma bajo esa tracción | §J10.2 |
| `beam_on_column.web_yielding` | Peor de dos: la cara más comprimida con l_b = t + 5 t_p, y la compresión total con todo el largo de la columna + 5 t_p. No aplica con rigidizadores alineados | §J10.2; DG24 Ej. 6.1 |
| `beam_on_column.web_crippling` | Los mismos dos casos | §J10.3; DG24 Ej. 6.1 |
| `beam_on_column.web_compression_buckling` | Con carga sobre el ala superior en la columna (`P_top`): pandeo con compresión en las dos alas | §J10.5 |
| `beam_on_column.web_bending` | Alma sin rigidizadores de altura completa: momento por la fuerza lateral en el ala superior o por la excentricidad, en un ancho L_c + 5 t_p + 5 k | §J4.5 |
| `beam_on_column.column_wall_yielding` | Franja w = 2 k_1 + 5 t_f + 5 t_p de la cara de la columna, hasta el ancho de los rigidizadores alineados + 5 t_p. En la W girada, franja de su alma | §J10.2, §K2.3; DG24 §6.1 |
| `beam_on_column.column_wall_crippling` | HSS rectangular: Ec. J10-4 con l_b = 2 k_1, d = B/2, t_f = t_p | §J10.3; DG24 §6.1 |
| `beam_on_column.column_weld` | La mayor de: distribución elástica sobre el contorno, tracción de un perno en mín(g, d_b + 2b, B/2) y, sin extremo fresado, compresión de la franja | §J2.4; DG24 Ej. 6.1 |
| `beam_on_column.column_weld_min_size` | Tamaño mínimo del filete | §J2.2b, Tabla J2.4 |
| `beam_on_column.plate_weld` | Placa soldada a los dos bordes del ala: tracción, momentos y corte, método elástico | §J2.4; Manual Parte 8 |
| `beam_on_column.column_bearing` | Extremo fresado: 1,8 F_y A_w en la franja | §J1.4, §J7(a) |
| `beam_on_column.column_section` | Suma elástica de tensiones |P|/A + M_x/S_x + M_y/S_y ≤ φF_y en la cabeza; el pandeo de la columna es del miembro | §H2 |
| `beam_on_column.stiffener_compression` | Par de rigidizadores con franja de alma de 25 t_w (12 t_w cerca del extremo) como columna, L_c = 0,75 h. Demanda: una cara (dos pares) o toda la compresión (un par en el alma de una W girada); cero si no están alineados | §J10.8, §J4.4 |
| `beam_on_column.stiffener_flexure` | Compresión con el momento fuera del plano de la viga (fuerza lateral, excentricidad y sujeción), repartido entre los pares | §J4.5, §H1.1 |
| `beam_on_column.stiffener_bearing` | Extremo ajustado: 1,8 F_y · 2(b_s − recorte) t_s | §J7(a), §J10.8 |
| `beam_on_column.stiffener_weld` | Soldadura al alma, cuatro líneas | §J2.4, §J10.8 |
| `beam_on_column.stiffener_flange_weld` | Soldadura al ala inferior bajo el momento fuera del plano; sin soldadura no cumple | §J2.4; Manual Parte 8 |
| `beam_on_column.stiffener_width` | Ancho mínimo b/3 − t_w/2 | §J10.8; DG13 Ec. 4.3-2 |
| `beam_on_column.stiffener_thickness` | Espesor mínimo máx(t/2, b_s √F_y/95) | §J10.8; DG13 Ec. 4.3-3 |
| `beam_on_column.stiffener_fit` | 2 b_s + t_w no pasa del ancho del ala | geometría |
| `beam_on_column.beam_flexure` | Sección de la viga sobre la columna, sin pandeo lateral (es del miembro) | §F2, §F3 |
| `beam_on_column.beam_shear` | Corte mayor de los dos lados | §G2.1 |
| `beam_on_column.beam_flange_rupture` | Ala inferior en tracción (momento positivo, por ejemplo con succión) con dos agujeros | §F13.1 |
| `beam_on_column.plate_min_spacing` | Separación mínima en la placa | §J3.4 |
| `beam_on_column.plate_min_edge` | Borde mínimo en la placa | §J3.5 |
| `beam_on_column.plate_max_edge` | Borde máximo en la placa | §J3.6 |
| `beam_on_column.flange_min_spacing` | Separación mínima en el ala | §J3.4 |
| `beam_on_column.flange_min_edge` | Borde mínimo en el ala y en el extremo de la viga | §J3.5 |
| `beam_on_column.flange_max_edge` | Borde máximo en el ala | §J3.6 |
| `beam_on_column.beam_flange_gage` | Gramil mínimo t_w + 2(k_des − t_f) + d_h | Manual Parte 1; geometría |

**Sujeción lateral.** La cabeza de la columna y el ala inferior de la viga necesitan una sujeción lateral en el apoyo. Si la riostra declarada cumple, la unión no recibe el momento de la sujeción. Si no cumple y hay rigidizadores de altura completa, estos toman toda la fuerza: el momento P_br d pasa por rigidizadores, soldaduras, pernos y columna. §J10.4 no se verifica porque un apoyo sin sujeción ya no cumple.

**Interpretaciones del programa.** Los pernos giran sobre la cara de la columna, como en el ejemplo 6.1 de la DG24, y no sobre un eje neutro elástico: con la placa rígida hasta su borde la tracción de ese ejemplo saldría menos de la mitad. Un par de rigidizadores en el eje de una columna HSS queda entre sus paredes: sirve de sujeción, pero no releva al alma sobre las paredes. En una columna W girada 90°, sin rigidizadores solo trabaja una franja de su alma. En el alma de la viga, k_1 es t_w/2 + (k_des − t_f) si no se da.

**Viga inclinada (VC-5).** La viga sube hacia +x con el ángulo θ (`slope`, de −15° a 15°); la placa superior sigue a la viga y la columna, vertical, se corta en bisel. `SupportForces` va en ejes de la viga, en el punto donde se cruzan los ejes de la viga y de la columna; `from_vertical` pasa a esos ejes los cortes y `P_top` verticales y la fuerza `Hx` horizontal. Lo que cambia:

- Una reacción vertical R deja R cos θ perpendicular a la placa y R sen θ a lo largo de ella: esta parte pasa por el corte de los pernos, el aplastamiento y las soldaduras. `column_forces` da además la compresión `N` y el corte `V` en ejes de la columna; con carga vertical, V y el momento en el eje de la columna son cero.
- La huella de la columna en la placa crece 1/cos θ a lo largo de la viga (los pernos deben quedar fuera de ella y debe caber en la placa). La HSS redonda conserva su círculo, menor que la elipse del corte.
- La pared de la columna toma C_n/cos θ, donde C_n es la fuerza perpendicular a la placa. La sección de la columna y el Apéndice 6 usan N.
- El filete de la columna tiene la garganta de una unión en T oblicua, con ángulo agudo ψ = 90° − |θ|: w sen(ψ/2) en una HSS y el promedio de los dos lados, w [cos(ψ/2) + sen(ψ/2)]/2, en una W (AWS D1.1). Se aplica a todo el contorno, también a las caras paralelas a la viga.
- Los rigidizadores se suponen perpendiculares a las alas. La torsión en la columna por la fuerza lateral del ala superior, F d sen θ, no se suma.

**Viga de peralte variable y acartelada (VC-7, VC-8; `variable_depth.py`).** `BeamAtColumn.shape` es la sección sobre la columna, la más alta, y `VariableDepth` dice cómo baja el peralte a cada lado: el ala inferior es paralela a la placa en el largo `flat` y luego sube con su ángulo (`left`, `right`), o hasta el final de la cartela (`Haunch`, con la viga original y el largo de cada lado; un lado sin cartela solo se admite si la viga termina sobre el ala plana). El ala superior también puede bajar (`top_left`, `top_right`). Las verificaciones del apoyo usan el peralte y las chapas de esa sección. Además:

| Identificador | Qué verifica | Referencia |
|---|---|---|
| `beam_on_column.beam_flexure` | Momento elástico de la sección con sus chapas (tres alas si hay cartela): fluencia, pandeo local del ala comprimida y alma esbelta (R_pg). Sin momento plástico y sin pandeo lateral, que es del miembro | §F4, §F5 |
| `beam_on_column.beam_shear` | Paños del alma con el mayor de V y V_w = V + M (tan α_b + tan α_t)/h_o: con el ala inclinada, el momento del apoyo descarga el alma y el contrario la carga | §G2.1; equilibrio |
| `beam_on_column.kink_bending` | Quiebre del ala inferior: la componente R = (abs(M)/h_o) sen α separa el ala comprimida del alma | §J10.1; equilibrio |
| `beam_on_column.kink_yielding` | R sobre el alma, en los dos sentidos | §J10.2 |
| `beam_on_column.kink_crippling` | R que empuja el alma, con el ala inferior traccionada | §J10.3 |
| `beam_on_column.kink_stiffener` | Par de rigidizadores en el quiebre, que toma R en lugar del alma | §J10.8, §J4.1 |
| `beam_on_column.kink_stiffener_weld` | Su soldadura al ala y al alma | §J2.4 |
| `beam_on_column.ridge_bending` | Quiebre del ala superior sobre la columna: flexión local del ala, con la suma de los dos lados | §J10.1 |
| `beam_on_column.ridge_yielding` | El mismo quiebre: fluencia local del alma | §J10.2 |
| `beam_on_column.ridge_crippling` | El mismo quiebre: aplastamiento local del alma | §J10.3 |
| `beam_on_column.haunch_end_bending` | Extremo de la cartela: flexión local del ala de la viga original | §J10.1 |
| `beam_on_column.haunch_end_yielding` | Extremo de la cartela: fluencia local del alma de la viga original, con l_b = espesor del ala de la cartela | §J10.2 |
| `beam_on_column.haunch_end_crippling` | Extremo de la cartela: aplastamiento local del alma de la viga original | §J10.3 |
| `beam_on_column.web_flange_weld` | Filete del alma a las alas (y de la cartela a la viga): flujo de corte V_w/h_o con las fuerzas locales de la columna, los pernos y los quiebres repartidas en l_b + 5k | §J2.4; Manual Parte 8 |
| `beam_on_column.web_weld_min_size` | Tamaño mínimo de ese filete | §J2.2b, Tabla J2.4 |
| `beam_on_column.flat_length` | El ala plana cubre la placa, o la columna si no hay placa | geometría |

La fuerza del ala, abs(M)/h_o, es una cota superior: no descuenta lo que toma el alma, y en los quiebres usa el momento de la columna. En el extremo de la cartela, M + V L no cuenta la carga de la viga en ese tramo. La soldadura a tope del ala de la cartela al ala de la viga, los rigidizadores en ese extremo y la viga fuera de la junta se diseñan aparte. Los rigidizadores sobre la columna deben seguir hasta el ala superior a través del ala intermedia de una viga acartelada.

**Fuera del alcance.** Más de una fila de pernos por lado, viga con pendiente mayor de 15°, alas inclinadas más de 30° con el eje de la viga, viga variable que no sea más alta sobre la columna, pandeo lateral de la viga variable, almas armadas no compactas en una viga de peralte constante, sismo y bloque en el proyecto `.ocnx`.

## Nudos de armadura con cartela (`connections/truss/gusset_joint.py`)

Una, dos o tres barras que llegan a una cartela unida a un cordón continuo: nudos en K, N, KT y T. Solo en el motor (`GussetJoint`, `check_gusset_joint`, `check_gusset_joint_envelope`, `gusset_joint_detailing`, `edge_forces`, `chord_right`); no hay bloque en el proyecto `.ocnx`.

**Barras** (`JointMember`, a la izquierda, a la derecha y perpendicular al cordón en el medio). Cada una se da como un arriostre: L o 2L empernados o soldados, y HSS ranurado y soldado o con placa empernada. El ala de los ángulos unida a la cartela es la larga y su punta queda del lado del cordón.

**Cordón.** `AngleChord`: dos ángulos con la cartela entre las alas verticales, con filetes en las puntas (y en los talones) o con pernos. `TeeChord`: T con la cartela soldada a tope al borde del alma, con CJP o PJP. `HSSChord`: tubo rectangular con la cartela soldada con filetes al centro de una cara, o pasante (`through`).

**Fuerzas.** La cartela entrega al cordón la resultante de las barras y no la fuerza que el cordón ya lleva: N = Σ P sen γ, V = Σ ± P cos γ y el momento M en el borde de la cartela, que está en la punta de las alas, en el borde del alma o en la cara del tubo. El otro lado del cordón sale por equilibrio, con la carga aplicada en el nudo (`load_normal`, `load_axial`). Cada barra tira por su centroide: si los ejes no se cruzan en un punto (`offset`, `work_point`) o los pernos no están en el centroide del ángulo, el momento que resulta entra en la cartela, en su unión y, por mitades, en el cordón a cada lado del nudo. En el grupo de pernos o de filetes de la propia barra no se cuenta (§J1.7).

**Plano parcial de corte.** En una cartela compacta, la zona junto a una diagonal comprimida puede fluir por corte a lo largo del cordón o de la barra vecina antes de que pandee la sección de Whitmore. Lo estudió el proyecto NCHRP 12-84 en cartelas de puentes; no está con ese nombre en AISC 360-22. Se toma el plano que forma el menor ángulo θ con la diagonal (si son iguales, el menos resistente): a lo largo del cordón, desde el extremo de la cartela hasta la sección entre las barras, o esa sección. P_n = 0,60 F_y L t/cos θ, con φ = 0,90 y Ω = 1,67, los de compresión: es una interpretación del programa, porque el informe usa otros factores. Cuenta en el veredicto.

Los resultados llevan el id `gusset_joint.<barra>.<clave>` en cada barra (`gusset_joint.right.whitmore_yield`), `gusset_joint.<barra>_<barra>.<clave>` en la sección entre dos barras, `gusset_joint.chord_left.<clave>` y `gusset_joint.chord_right.<clave>` en la sección del cordón y `gusset_joint.<clave>` en lo demás. Las verificaciones del extremo de cada barra son las de los arriostres, con el título de una barra.

| id | Verificación | Cláusula |
|---|---|---|
| `gusset_joint.member_yield`, `gusset_joint.member_rupture` | Extremo de la barra: fluencia, y rotura con el rezago de corte (casos 2, 4, 5 y 8) | §D2, §D3, Tabla D3.1 |
| `gusset_joint.brace_weld`, `gusset_joint.hss_wall_shear`, `gusset_joint.angle_base_metal` | Filetes de la barra a la cartela y metal base del tubo o de los ángulos | §J2.4, §J4.2(b) |
| `gusset_joint.gusset_shear_yield`, `gusset_joint.gusset_shear_rupture` | Corte de la cartela junto a los filetes de la barra | §J4.2 |
| `gusset_joint.weld_min_size`, `gusset_joint.weld_max_size`, `gusset_joint.weld_min_length` | Filetes de la barra: tamaño y longitud | §J2.2b |
| `gusset_joint.bolts_angle`, `gusset_joint.bolts_gusset`, `gusset_joint.bolts_lap` | Pernos de la barra: corte, aplastamiento y desgarre en los ángulos, en la cartela y en la placa del HSS | §J3.7, §J3.11 |
| `gusset_joint.angle_block_shear`, `gusset_joint.lap_block_shear`, `gusset_joint.gusset_block_shear` | Bloque de corte de los ángulos, de la placa del HSS y de la cartela | §J4.3 |
| `gusset_joint.lap_shear_yield`, `gusset_joint.lap_shear_rupture`, `gusset_joint.lap_yield`, `gusset_joint.lap_rupture` | Placa del HSS: corte junto a la ranura y tracción | §J4.1, §J4.2 |
| `gusset_joint.lap_eccentric`, `gusset_joint.gusset_eccentric` | HSS con placa, en compresión: flexión por la excentricidad del traslapo | §H1.1, §J4.4; ASI Tech Note TN003 |
| `gusset_joint.bolt_min_spacing`, `gusset_joint.bolt_max_spacing`, `gusset_joint.bolt_min_edge`, `gusset_joint.bolt_max_edge`, `gusset_joint.bolt_gage_min_spacing`, `gusset_joint.bolt_gage_max_spacing`, `gusset_joint.gusset_bolt_min_edge` | Pernos de la barra: separación y distancias al borde | §J3.4 a §J3.6 |
| `gusset_joint.whitmore_yield`, `gusset_joint.whitmore_rupture` | Cartela en la sección de Whitmore; en los ángulos soldados, 30° desde el inicio de cada filete | §J4.1; Manual Parte 9 |
| `gusset_joint.whitmore_buckling` | Pandeo de la cartela bajo una barra comprimida, K = 0,65 (editable) y la mayor entre la longitud sobre el eje y el promedio de Thornton | §J4.4; Manual Parte 9; DG29 Apéndice C |
| `gusset_joint.partial_shear` | Plano parcial de corte junto a una diagonal comprimida | NCHRP 12-84; §J4.2(a) |
| `gusset_joint.gusset_chord_edge` | Cartela a lo largo del cordón con N, V y M: M/M_p + (N/N_p)² + (V/V_p)⁴ ≤ 1 | Manual Ec. 9-1 |
| `gusset_joint.gusset_chord_rupture` | Cartela empernada al cordón: rotura por corte en la fila de pernos con √(V² + (N + 4M/L)²) | §J4.2(b) |
| `gusset_joint.gusset_middle` | Sección vertical de la cartela entre cada dos barras, con N, V y M del equilibrio | Manual Ec. 9-1; DG29 Fig. 4-5 a 4-7 |
| `gusset_joint.gusset_free_edge` | Pandeo del borde libre entre dos barras | DG29 Apéndice C.4 |
| `gusset_joint.chord_weld` | Unión soldada al cordón. 2L y PJP de la T: grupo de filetes por el método elástico, sin aumento direccional. HSS: el mayor entre el máximo y 1,25 veces el promedio | §J2.4; Manual Partes 8 y 13 |
| `gusset_joint.chord_base_metal` | Cordón 2L soldado: rotura del ala del ángulo o de media cartela junto al filete más cargado | §J4.2(b) |
| `gusset_joint.chord_bolts` | Cordón 2L empernado: perno más cargado (método elástico) contra el menor entre corte doble, aplastamiento y desgarre con la menor distancia libre | §J3.7, §J3.11; Manual Parte 7 |
| `gusset_joint.chord_weld_min_size`, `gusset_joint.chord_weld_max_size`, `gusset_joint.chord_weld_min_length`, `gusset_joint.chord_weld_fit` | Soldadura al cordón: tamaño y longitud; cabe en la cartela (PJP: garganta hasta el espesor más delgado) | §J2.1a, §J2.2b |
| `gusset_joint.chord_bolt_min_spacing`, `gusset_joint.chord_bolt_max_spacing`, `gusset_joint.chord_bolt_min_edge`, `gusset_joint.chord_bolt_max_edge`, `gusset_joint.chord_bolt_gage_min_spacing`, `gusset_joint.chord_bolt_gage_max_spacing` | Pernos del cordón: separación y distancias al borde | §J3.4 a §J3.6 |
| `gusset_joint.chord_stem_edge` | Cordón T: el alma junto a la cartela con N, V y M | Manual Ec. 9-1 |
| `gusset_joint.chord_wall_shear` | Cordón HSS: corte de la pared a los dos lados de la cartela con la mayor fuerza por longitud | §J4.2 |
| `gusset_joint.chord_plastification` | Cordón HSS: plastificación de la cara por N, F_y t² [2(l_b/B)/(1 − β) + 4/√(1 − β)] Q_f, con β = t_p/B; el doble con cartela pasante | DG24 Tabla 8-2 (estados 7 y 10), Ec. K1-3 |
| `gusset_joint.chord_plastification_ip` | Cordón HSS: plastificación de la cara por M en el plano; la cartela pasante no la aumenta, porque la Guía no da ese valor | DG24 Tabla 8-2, Ec. 2-6 |
| `gusset_joint.chord_face` | Cordón HSS: suma de las dos utilizaciones de la cara | DG24 Tabla 8-2 (interacción lineal) |
| `gusset_joint.chord_section` | Sección del cordón a cada lado del nudo con N y M, sin pandeo de la barra. En 2L y T, momento de fluencia con el borde del lado de la cartela en compresión y ancho efectivo en compresión | §H1.1, §E7, §F7, §F9, §F10 |
| `gusset_joint.chord_shear` | Corte del cordón. En T y HSS se suma el corte local 2M/L que deja el momento de la cartela | §G3, §G4; Manual Parte 13 |
| `gusset_joint.chord_rupture` | Cordón 2L empernado: sección neta con la fuerza que pasa de largo más la que entra por las alas verticales, esta última entre U | §D2(b), Tabla D3.1 |
| `gusset_joint.limit_chord_slenderness`, `gusset_joint.limit_material` | Cordón HSS: B/t ≤ 40, F_y ≤ 52 ksi y F_y/F_u ≤ 0,8 (se acepta el A500) | DG24 Tabla 8-2A |
| `gusset_joint.chord_end_distance` | Cordón HSS: distancia de la cartela al extremo abierto, B√(1 − β) | Ec. K1-7 |
| `gusset_joint.joint_inside`, `gusset_joint.clearance`, `gusset_joint.clearance_members`, `gusset_joint.tube_clearance`, `gusset_joint.lap_width` | La unión queda dentro de la cartela y las barras se separan al menos 10 mm del cordón y entre sí; geometría del HSS con placa | geometría |
| `gusset_joint.connector_spacing` | Barra 2L: a/r_i de los conectores entre los ángulos hasta ¾ de L_c/r, si se dan la separación y la longitud | §E6.2 |

El corte 2M/L se compara con el cordón solo, sin contar la cartela que lo acompaña: es lo que el Manual hace con el alma de una viga y queda del lado de la seguridad. Alargar la cartela lo reduce. Se revisa solo la zona del nudo: el pandeo de las barras y del cordón sale del modelo de la armadura.

## Cordón de armadura empalmado en el nudo (`connections/truss/chord_splice.py`)

El nudo con cartela de la sección anterior, con el cordón de dos ángulos o T cortado en él. Solo en el motor (`SplicedChordJoint`, `check_spliced_chord`, `check_spliced_chord_envelope`, `spliced_chord_detailing`, `cut_forces`, `piece_actions`, `chord_beyond`, `spliced_outline`). Los dos tramos (`ChordPiece`) pueden ser de distinto tamaño y tener pendiente: sirve para cumbreras y cordones quebrados.

**Placa de las alas** (`FlangePlate`). Es opcional: con `plate=None` la cartela sola pasa toda la fuerza del cordón. Va sobre la cara exterior de las alas salientes o del ala de la T, empernada o soldada a cada tramo; si las caras de los dos tramos quedan a distinta altura (`shift`), el programa cuenta el relleno que hace falta (§J5.2). Con pendientes distintas, la placa va doblada en el corte.

**Sección en el corte.** La cartela y la placa trabajan como una sola sección elástica con toda la fuerza de un lado del corte y su excentricidad, σ = N/A − M (w − w_c)/I. Es el método del proyecto NCHRP 12-84 para cartelas de puentes; no está en AISC 360-22. Las resistencias son las de AISC 360-22 (φ = 0,90 y 0,75): el informe propone un factor menor para puentes nuevos. Una barra o una carga que cruza el corte se cuenta en el lado más desfavorable. No se cuenta el contacto entre los extremos de los dos tramos (§J1.4).

**Reparto.** La placa toma su esfuerzo medio por su área. Lo demás entra a la cartela por las alas verticales o el alma de cada tramo, cuya unión toma también el momento que deja ese reparto.

Las barras conservan los ids `gusset_joint.<barra>.<clave>`. Lo de cada tramo lleva el id `chord_splice.chord_left.<clave>` o `chord_splice.chord_right.<clave>`; la sección entre dos barras, `chord_splice.<barra>_<barra>.<clave>`; el corte, `chord_splice.<clave>`.

| Id | Qué verifica | Cláusula |
|---|---|---|
| `chord_splice.cut_gusset`, `chord_splice.cut_gusset_rupture` | Corte del cordón: la cartela y la placa como una sección. Esfuerzo en los bordes de la cartela contra la fluencia o el pandeo entre los dos tramos, y rotura en la sección neta | NCHRP 12-84; §J4.1, §J4.4; DG29 Apéndice C.4 |
| `chord_splice.cut_shear` | Corte del cordón: la cartela con la fuerza transversal | §J4.2(a) |
| `chord_splice.cut_plate`, `chord_splice.cut_plate_rupture` | Corte del cordón: esfuerzo en la placa de las alas (fluencia o pandeo entre los primeros sujetadores) y rotura en la sección neta | NCHRP 12-84; §J4.1, §J4.4 |
| `chord_splice.web_weld`, `chord_splice.web_base_metal` | Cada tramo: filetes (2L) o soldadura del alma (T) a la cartela, por el método elástico con el momento que deja el reparto, y metal base | §J2.4, §J4.2(b); Manual Parte 8 |
| `chord_splice.web_bolts`, `chord_splice.web_block_shear`, `chord_splice.gusset_block_shear` | Cada tramo 2L empernado: perno más cargado (método elástico) y bloque de corte de los ángulos y de la cartela | §J3.7, §J3.11, §J4.3; Manual Parte 7 |
| `chord_splice.gusset_edge`, `chord_splice.stem_edge` | La cartela a lo largo de cada tramo, y el alma de la T junto a ella, con N, V y M | Manual Ec. 9-1 |
| `chord_splice.gusset_middle`, `chord_splice.gusset_free_edge` | Cartela en la sección entre dos barras que no coincide con el corte del cordón, y su borde libre | Manual Ec. 9-1; DG29 Apéndice C.4 |
| `chord_splice.flange_yield`, `chord_splice.flange_block_shear` | Alas salientes de cada tramo: fuerza de la placa y bloque de corte | §J4.1(a), §J4.3, §J4.4 |
| `chord_splice.plate_weld`, `chord_splice.plate_base_metal` | Placa de las alas soldada: filetes longitudinales y metal base | §J2.4, §J2.2b(d), §J4.2(b) |
| `chord_splice.plate_bolts`, `chord_splice.plate_block_shear`, `chord_splice.plate_rupture` | Placa de las alas empernada: corte (reducido por los rellenos), aplastamiento, desgarre, bloque de corte y sección neta efectiva | §J3.7, §J3.11, §J5.2, §J4.3, §J4.1(b) |
| `chord_splice.plate_bolts_tension`, `chord_splice.plate_bend` | Cordón quebrado: la fuerza transversal q = F (tan β_i + tan β_d) en el quiebre, en los pernos con corte y en la flexión de la placa | §J3.8, §H1.1, §J4.5 |
| `chord_splice.chord_section`, `chord_splice.chord_shear`, `chord_splice.chord_rupture` | Cada tramo fuera de la cartela: N con M, corte y rotura con el rezago de corte | §H1.1, §G3, §D2(b), Tabla D3.1 |
| `chord_splice.clearance`, `chord_splice.gusset_recess`, `chord_splice.web_weld_fit`, `chord_splice.plate_weld_fit`, `chord_splice.plate_bolt_clearance` | La barra se separa del cordón, la cartela no sobresale de los ángulos bajo la placa, y caben las soldaduras y los pernos | geometría |
| `chord_splice.web_weld_min_size`, `chord_splice.web_weld_max_size`, `chord_splice.web_weld_min_length`, `chord_splice.plate_weld_min_size`, `chord_splice.plate_weld_max_size`, `chord_splice.plate_weld_min_length` | Filetes de los tramos y de la placa: tamaño y longitud | §J2.2b |
| `chord_splice.web_bolt_min_spacing`, `chord_splice.web_bolt_max_spacing`, `chord_splice.web_bolt_min_edge`, `chord_splice.web_bolt_max_edge`, `chord_splice.web_bolt_gage_min_spacing`, `chord_splice.web_bolt_gage_max_spacing`, `chord_splice.plate_bolt_min_spacing`, `chord_splice.plate_bolt_max_spacing`, `chord_splice.plate_bolt_min_edge`, `chord_splice.plate_bolt_max_edge`, `chord_splice.plate_bolt_gage_min_spacing`, `chord_splice.plate_bolt_gage_max_spacing` | Pernos de los tramos y de la placa: separación y distancias al borde | §J3.4 a §J3.6 |

**Fuera del alcance.** Cordón HSS (se empalma fuera del nudo), T empernada por el alma, sismo, fatiga y pandeo del cordón como barra.

## Apoyo de armadura sobre un asiento (`connections/truss/seat.py`)

Nudo de extremo de la armadura con cartela, apoyado sobre un asiento. Solo en el motor (`TrussSeat`, `SeatForces`, `check_truss_seat`, `check_truss_seat_envelope`, `truss_seat_detailing`, `seat_reaction`, `seat_joint_forces`). El asiento va bajo el cordón inferior o, con `gusset_side`, bajo el cordón superior de una armadura colgada. Debajo hay una placa superior de columna W o HSS (`SeatColumn`), el ala de una viga W (`SeatBeam`) o concreto (`SeatConcrete`).

**Reacción.** El usuario da las fuerzas de las barras y del cordón; la reacción R y la fuerza horizontal H salen del equilibrio. La reacción actúa en el centro del asiento. Si no queda bajo el nudo, deja un momento M = R s + H a, que toma el cordón salvo que el usuario dé una parte a las barras (`member_shares`). El asiento no toma momento.

**Asiento fijo o deslizante.** El fijo pasa H por los pernos o los anclajes. El deslizante (`Slide`, ranuras largas) la pasa solo por fricción: si H es mayor que μR no cumple, y donde μR es mayor que H se usa μR.

**Reacción en el cordón.** Las alas verticales, el alma o las paredes del tubo se verifican como el alma de una viga sobre su apoyo, por analogía; el borde de la cartela no se cuenta. Si no alcanzan, se agregan rigidizadores (`SeatStiffeners`).

Las barras, la cartela y el cordón conservan los ids `gusset_joint.*`; lo propio del apoyo lleva `truss_seat.<clave>`.

| Id | Qué verifica | Cláusula |
|---|---|---|
| `truss_seat.web_yielding`, `truss_seat.web_crippling`, `truss_seat.web_buckling` | Cordón sobre el asiento: alas verticales, alma o paredes del tubo; el extremo del cordón cuenta como extremo de barra | §J10.2, §J10.3, §J10.5, §K2.3 |
| `truss_seat.gusset_strip` | Franja de la cartela que recibe la reacción, con K = 1,2 (editable) | §J4.4 |
| `truss_seat.edge_near_seat` | Filetes o pernos de la cartela en la zona del asiento, con la reacción concentrada | §J2.4, §J3.7, §J3.11 |
| `truss_seat.chord_overhang`, `truss_seat.chord_overhang_shear` | Asiento fuera de la cartela: el cordón entre los dos con N, M y V | §H1.1, §G3 |
| `truss_seat.stiffener_compression`, `truss_seat.stiffener_bearing`, `truss_seat.stiffener_weld`, `truss_seat.stiffener_gusset_shear`, `truss_seat.stiffener_slenderness` | Rigidizadores sobre el asiento: columna de 0,75 h, aplastamiento, filetes, corte de la cartela y esbeltez | §J10.8, §J4.4, §J7(a), §J2.4, §J4.2 |
| `truss_seat.member_bending` | Barra a la que el usuario da una parte del momento | §H1.1 |
| `truss_seat.plate_weld` | Filetes de la placa de apoyo al cordón | §J2.4 |
| `truss_seat.plate_bending`, `truss_seat.legs_bending`, `truss_seat.concrete_bearing` | Asiento sobre concreto: flexión de la placa y de las alas con presión uniforme, y aplastamiento | Manual Parte 14; §J4.5; §J8 |
| `truss_seat.bolt_shear`, `truss_seat.bolt_tension`, `truss_seat.uplift_bending` | Pernos o anclajes: corte, tracción por levantamiento con corte, y palanca en las alas o en la placa | §J3.7, §J3.8; Manual Parte 9 |
| `truss_seat.chord_bearing`, `truss_seat.chord_tearout`, `truss_seat.support_bearing`, `truss_seat.support_tearout` | Aplastamiento y desgarre en el cordón o su placa y en el apoyo | §J3.11 |
| `truss_seat.slide_friction`, `truss_seat.slot_length` | Asiento deslizante: la fuerza horizontal no pasa de μR y la ranura alcanza para el movimiento en los dos sentidos | estática; Tabla J3.3 |
| `truss_seat.not_held` | Asiento sin pernos con levantamiento o fuerza horizontal | estática |
| `truss_seat.beam_web_yielding`, `truss_seat.beam_web_crippling`, `truss_seat.beam_web_tension`, `truss_seat.beam_flange_prying` | Viga W de apoyo: alma bajo la reacción, y alma y ala con levantamiento | §J10.2, §J10.3; Manual Parte 9 |
| `truss_seat.column_wall_yielding`, `truss_seat.column_wall_crippling`, `truss_seat.column_weld`, `truss_seat.cap_prying` | Columna de apoyo con placa superior: pared, soldadura y palanca. Son las de la viga sobre columna | §J10.2, §J10.3, §K2.3, §J2.4; Manual Parte 9 |
| `truss_seat.anchor_steel_tension`, `truss_seat.anchor_concrete_breakout_tension`, `truss_seat.anchor_pullout`, `truss_seat.anchor_side_face_blowout`, `truss_seat.anchor_steel_shear`, `truss_seat.anchor_concrete_breakout_shear`, `truss_seat.anchor_pryout`, `truss_seat.anchor_interaction` | Anclajes con cabeza, con levantamiento y corte, con y sin mortero | ACI 318-19 §17.6 a §17.8 |
| `truss_seat.anchors_lrfd_only` | ACI 318-19 no da resistencias ASD. `check_truss_seat` lo deja como nota (no aplica), porque las combinaciones LRFD del mismo apoyo revisan los anclajes; `check_truss_seat_envelope` con ASD no recibe esas combinaciones: con los anclajes cargados, no cumple | ACI 318-19 Cap. 17 |
| `truss_seat.anchor_spacing`, `truss_seat.anchor_edge`, `truss_seat.anchor_depth` | Anclajes: separación, distancia al borde y espesor del concreto | ACI 318-19 Tabla 17.9.2(a), §20.5.1.3 |
| `truss_seat.bolt_clearance`, `truss_seat.support_bolt_clearance`, `truss_seat.seat_on_support`, `truss_seat.plate_weld_fit`, `truss_seat.stiffener_clearance` | Caben las tuercas, la soldadura, los rigidizadores y el asiento | geometría |
| `truss_seat.plate_weld_min_size`, `truss_seat.plate_weld_max_size`, `truss_seat.plate_weld_min_length`, `truss_seat.stiffener_weld_min_size`, `truss_seat.stiffener_weld_max_size`, `truss_seat.stiffener_weld_min_length` | Filetes de la placa y de los rigidizadores: tamaño y longitud | §J2.2b |
| `truss_seat.chord_bolt_min_spacing`, `truss_seat.chord_bolt_max_spacing`, `truss_seat.chord_bolt_min_edge`, `truss_seat.chord_bolt_max_edge`, `truss_seat.chord_bolt_gage_min_spacing`, `truss_seat.support_bolt_min_spacing`, `truss_seat.support_bolt_max_spacing`, `truss_seat.support_bolt_min_edge`, `truss_seat.support_bolt_max_edge`, `truss_seat.support_bolt_gage_min_spacing` | Pernos en el cordón o su placa y en el apoyo: separación y distancias al borde | §J3.4 a §J3.6 |

**Fuera del alcance.** Asiento que no es paralelo al cordón, fuerzas perpendiculares a la armadura, momento en el asiento, columna, viga o pedestal como elementos, llave de corte y sismo.

## Apoyo de armadura contra una columna (`connections/truss/column_gusset.py`)

El cordón y la diagonal extrema llegan a una cartela unida al ala o al alma de una columna W, sin asiento. Solo en el motor (`TrussColumnGusset`, `check_truss_column_gusset`, `check_truss_column_gusset_envelope`, `truss_column_detailing`, `column_moment`). La unión puede ser soldada (`GussetWeld`), con placa simple o ángulos dobles (`GussetShear`) o con placa de extremo (`GussetEndPlate`). Las tres primeras son las de los arriostres.

**Dónde está la articulación.** Con el punto de trabajo en el eje de la columna, la unión toma el momento de la excentricidad entre ese eje y la cara. Con el punto en la cara (`work_point = 0`) la unión es una articulación y el momento va a la columna: `column_moment` lo da, y hay que incluirlo en el diseño de la columna. En los pernos en línea, M se suma a N en proporción a la distancia al centro.

Las barras y la cartela conservan los ids `gusset_joint.*` (`left` diagonal inferior, `middle` cordón, `right` diagonal superior). Lo propio lleva `truss_column.<clave>`, y la placa simple o los ángulos, `truss_column.connection.<clave>` con los títulos de las conexiones a corte.

| Id | Qué verifica | Cláusula |
|---|---|---|
| `truss_column.column_weld` | Filetes de la cartela a la columna o a la placa de extremo: el mayor entre el máximo y 1,25 veces el promedio | §J2.4; Manual Parte 13 |
| `truss_column.gusset_column_edge` | Cartela a lo largo de la columna con N, V y M | Manual Ec. 9-1 |
| `truss_column.gusset_column_rupture`, `truss_column.gusset_column_block_shear`, `truss_column.gusset_column_block_shear_axial`, `truss_column.gusset_column_block_shear_interaction` | Cartela empernada a la placa simple o a los ángulos: rotura y bloque de corte | §J4.2(b), §J4.3 |
| `truss_column.column_web_yielding`, `truss_column.column_web_crippling`, `truss_column.column_web_yield_line`, `truss_column.column_flange_prying` | Ala o alma de la columna frente a N, con el momento de la unión | §J10.2, §J10.3; Manual Parte 9 |
| `truss_column.angles_without_prying` | Ángulos en un alma flexible: tan gruesos que no dependen de la palanca | Manual Parte 9 |
| `truss_column.plate_bolt_shear`, `truss_column.plate_bolt_tension`, `truss_column.plate_bolt_bearing`, `truss_column.plate_bolt_tearout`, `truss_column.column_bolt_bearing`, `truss_column.column_bolt_tearout` | Placa de extremo: pernos con corte y la tracción de N y M, y aplastamiento y desgarre en la placa y en la columna | §J3.7, §J3.8, §J3.11; Manual Parte 7 |
| `truss_column.plate_shear_yield`, `truss_column.plate_shear_rupture`, `truss_column.plate_block_shear`, `truss_column.plate_prying` | Placa de extremo: corte, bloque de corte y palanca | §J4.2, §J4.3; Manual Parte 9 |
| `truss_column.plate_bolt_clearance`, `truss_column.column_bolt_clearance`, `truss_column.plate_covers_edge`, `truss_column.connection_width`, `truss_column.connection_on_edge`, `truss_column.clearance_connection` | Caben los pernos, la placa y los ángulos, y las barras se separan de la unión | geometría |
| `truss_column.column_weld_min_size`, `truss_column.column_weld_max_size`, `truss_column.column_weld_min_length` | Filetes de la cartela: tamaño y longitud | §J2.2b |
| `truss_column.gusset_column_bolt_min_spacing`, `truss_column.gusset_column_bolt_max_spacing`, `truss_column.gusset_column_bolt_min_edge`, `truss_column.gusset_column_bolt_max_edge`, `truss_column.plate_bolt_min_spacing`, `truss_column.plate_bolt_max_spacing`, `truss_column.plate_bolt_min_edge`, `truss_column.plate_bolt_max_edge`, `truss_column.column_bolt_min_spacing`, `truss_column.column_bolt_max_spacing`, `truss_column.column_bolt_min_edge`, `truss_column.column_bolt_max_edge` | Pernos de la cartela, de la placa de extremo y de los ángulos: separación y distancias al borde | §J3.4 a §J3.6 |

**Fuera del alcance.** Columna HSS, unión que no quede centrada en el borde de la cartela, la columna como barra y sismo.

## Columna sobre viga (`connections/column_on_beam/support.py`)

Columna W o HSS (rectangular, cuadrada o redonda) apoyada sobre el ala superior de una viga W. Motor: `ColumnOnBeam`, `check_column_on_beam`, `check_column_on_beam_envelope`, `detailing_checks`. En el proyecto, bloque `column_on_beam` (`io/column_on_beam_project.py`, que también arma la viga HSS de B-1: los casos dan las fuerzas de la columna en ejes de la viga, P de compresión positiva, y `beam_forces` y `lower_forces` las de la viga y la columna inferior por caso), comando `openconex column-on-beam` y su ventana (`gui/column_on_beam.py`); también se usa desde OpenFEMConex. Configuraciones: A-1 columna soldada a una placa base apernada al ala, A-2 la misma con rigidizadores de apoyo a ambos lados del alma (`BearingStiffeners`, un par bajo cada cara de la columna que cruza la viga o un par bajo el eje), A-3 columna soldada directamente al ala, A-4 viga entre una columna arriba y otra abajo (`through=True`, mismo detalle en las dos alas, columna inferior opcional `lower_column`). La columna puede girar 90° (`ColumnSection.web_along_beam`) y quedar desplazada del alma (`eccentricity`). Ejes: x a lo largo de la viga, y transversal, z hacia arriba; las fuerzas de la columna (`ColumnBaseForces`: N en tracción positiva, V_x, V_y, M_x alrededor del eje de la viga, M_y en el plano de la viga, T) se dan en la cara superior de la placa y se trasladan a la cara de contacto. La columna inclinada es una fase posterior.

Recorrido de la carga: la columna pasa a la placa por un grupo de soldaduras sobre su contorno (método elástico, k_ds = 1); con extremo fresado (`milled`, §J1.4 y §M2.6) la compresión pasa por contacto y la soldadura solo toma tracción. La placa pasa a la viga por los pernos: tracción con el eje neutro elástico a lo largo de la viga (Manual Parte 7, `kernel/bolt_normal.py`) con ancho de contacto igual al solape de placa y ala, y M_x repartido elásticamente entre las columnas de pernos; palanca en la placa (T-stub desde la cara de la columna, ancho por perno = ancho de placa/columnas) y en el ala de la viga (T-stub desde la cara del alma, ancho por perno = paso o largo de placa/filas). La compresión llega al alma con l_b = mín(largo de contacto, L_c + 2t_p), o L_c con la columna soldada directamente (presión lineal sobre la huella, `_line_load`). Con rigidizadores, las verificaciones del alma sin rigidizar pasan a no aplicables y los rigidizadores toman toda la compresión de su lado.

| `id` | Verificación | Norma |
|---|---|---|
| `column_on_beam.bolt_tension` | Tracción del perno más cargado (eje neutro elástico más M_x entre columnas de pernos) | §J3.7, Ec. J3-1; Manual Parte 7 |
| `column_on_beam.bolt_shear` | Corte del perno: V_x y V_y repartidos por igual más la torsión T (elástico) | §J3.7, Ec. J3-1 |
| `column_on_beam.bolt_combined` | Interacción tracción y corte, F'_nt | §J3.8 |
| `column_on_beam.bolt_slip` | Deslizamiento con reducción por tracción (si es de deslizamiento crítico) | §J3.9, §J3.10 |
| `column_on_beam.plate_prying` | Placa base: tracción con efecto palanca, b = distancia de la fila de pernos a la cara de la columna | Manual Parte 9 |
| `column_on_beam.flange_prying` | Ala de la viga: tracción con efecto palanca, b = distancia del perno a la cara del alma | Manual Parte 9 |
| `column_on_beam.plate_bearing`, `column_on_beam.plate_tearout` | Aplastamiento y desgarro en los agujeros de la placa | §J3.11 |
| `column_on_beam.flange_bearing`, `column_on_beam.flange_tearout` | Aplastamiento y desgarro en los agujeros del ala | §J3.11 |
| `column_on_beam.flange_local_bending` | Flexión local del ala bajo la tracción total de los pernos (o de la soldadura en A-3); mitad cerca del extremo | §J10.1 |
| `column_on_beam.web_tension` | Fluencia local del alma bajo la tracción, l_b = tramo de filas en tracción | §J10.2 |
| `column_on_beam.plate_overhang` | Placa en voladizo desde el borde del ala bajo la parte de la columna que queda fuera del ancho del ala: M = σ_c Σ A_o e_o con σ_c = N_c/A + M_x y/I_x + M_y x/I_y (en valor absoluto), frente a F_y Z con Z = b t_p²/4, b = mín(largo de placa, L_c) | §J4.5 |
| `column_on_beam.column_weld` | Soldadura de filete de la columna a la placa o al ala sobre el contorno (W: caras exteriores e interiores de las alas y ambas caras del alma; HSS: perímetro), método elástico con N, M_x, M_y, V_x, V_y y T. Una CJP no se verifica (iguala al metal base) | §J2.4, Ec. J2-4 |
| `column_on_beam.column_bearing` | Extremo fresado: aplastamiento 1,8 F_y A_pb con A_pb = área de la columna | §J1.4, §J7(a) |
| `column_on_beam.web_yielding` | Fluencia local del alma bajo la compresión (Ec. J10-3 si la columna está a menos de d del extremo) | §J10.2 |
| `column_on_beam.web_crippling` | Aplastamiento local del alma (Ec. J10-5 a menos de d/2 del extremo) | §J10.3 |
| `column_on_beam.web_sidesway_buckling` | Pandeo lateral del alma (`local.web_sidesway_buckling`) si las alas no están arriostradas en la columna; C_r según el momento de la viga (`BeamForces`) | §J10.4 |
| `column_on_beam.web_compression_buckling` | A-4: pandeo del alma con compresión en las dos alas, demanda = la menor de las dos | §J10.5 |
| `column_on_beam.stiffener_compression` | Par de rigidizadores con franja de alma de 25 t_w (12 t_w cerca del extremo) como columna, L_c = 0,75 h; demanda = parte de la compresión del par más cargado según la posición de la resultante | §J10.8, §J4.4 |
| `column_on_beam.stiffener_bearing` | Extremo ajustado: 1,8 F_y A_pb con A_pb = 2(b_s − recorte) t_s (en A-4, también `column_on_beam.lower.stiffener_bearing`) | §J7(a), §J10.8 |
| `column_on_beam.stiffener_weld` | Soldadura de los rigidizadores al alma, cuatro líneas sobre la altura libre menos los recortes | §J2.4, §J10.8 |
| `column_on_beam.stiffener_width` | Ancho mínimo b/3 − t_w/2 (b = ancho de la placa o de la columna, hasta el ancho del ala) | §J10.8; DG13 Ec. 4.3-2 |
| `column_on_beam.stiffener_thickness` | Espesor mínimo máx(t/2, b_s √F_y/95) con t = espesor de la placa o de la cara de la columna | §J10.8; DG13 Ec. 4.3-3 |
| `column_on_beam.beam_torsion` | Informativa: torsión T_b = M_x + e N − (d/2) V_y en el centro de corte y flexión lateral de las alas entre restricciones a torsión (`BeamSide.torsion_span`, analogía de flexión de alas de la DG9), f = (T_b/h_o) k/S_f + V_y k/S_y (en valor absoluto) con k = a(L_t − a)/L_t, frente a φF_y. Con torsión o V_y y sin restricción declarada, capacidad nula (error) | §H1, §F6; DG9 |
| `column_on_beam.plate_min_spacing`, `column_on_beam.plate_max_spacing`, `column_on_beam.plate_min_edge`, `column_on_beam.plate_max_edge` | Detallado de los pernos en la placa | §J3.4 a §J3.6 |
| `column_on_beam.flange_min_spacing`, `column_on_beam.flange_max_spacing`, `column_on_beam.flange_min_edge`, `column_on_beam.flange_max_edge` | Detallado de los pernos en el ala (el ala es continua: solo el borde lateral) | §J3.4 a §J3.6 |
| `column_on_beam.beam_flange_gage` | Agujeros fuera del filete del alma: distancia del perno al plano del alma ≥ t_w/2 + (k_des − t_f) + d_h/2 | Manual Parte 1 (k_des); geometría |
| `column_on_beam.footprint_on_flange` | A-3: la huella de la columna (con la excentricidad) cabe en el ancho del ala | geometría |

En A-4, las verificaciones de la unión inferior llevan el id `column_on_beam.lower.<clave>` con el mismo título. Los pernos deben quedar fuera de la huella de la columna a lo largo de la viga y al menos dos columnas de pernos cruzan la viga. No se verifican: la viga completa (flexión, corte y pandeo lateral-torsional fuera de la zona), la columna como barra, la interacción del alma con el corte y el momento de la viga, y la holgura de llave para apretar los pernos junto al alma.

### Viga HSS (B-1, `connections/column_on_beam/hss_beam.py`)

Columna W o HSS (rectangular, cuadrada o redonda) sobre la cara superior de una viga HSS rectangular o cuadrada (`ColumnOnHSSBeam`, `HSSBeamSide`, `check_column_on_hss_beam`, `check_column_on_hss_beam_envelope`, `hss_beam_detailing_checks`). La columna se suelda directamente al tubo o a una placa (`CapPlate`) soldada al tubo; no hay pernos (no hay acceso al interior). Mismos ejes y fuerzas que A-1 a A-4; `BeamForces` agrega la fuerza axial de la viga `N` para Q_f. La columna es la rama de una unión en T con huella equivalente B_b × H_b: la de la columna soldada directamente; con placa, la huella de la columna repartida 1:1 en el espesor de la placa, hasta la placa y el ancho del tubo. Una columna W es una rama rectangular de la misma huella; una redonda, una cuadrada de lado D con las resistencias de la cara multiplicadas por π/4 (CIDECT DG3, ramas CHS sobre cordón RHS). Q_f (§K1.3) con la cara siempre comprimida y U del momento y la fuerza axial de la viga. La 360-22 ya no trae en la Tabla K3.2 la unión en T de HSS rectangular con carga axial (Nota de Usuario de la Tabla K3.1A: Capítulo J y Parte 9 del Manual) y en la Tabla K4.2 deja solo las Ec. K4-6 a K4-8. La plastificación de la cara, el punzonamiento y la fluencia local de la rama usan las ecuaciones de las Tablas K3.2 y K4.2 de la 360-16, que son los modelos de líneas de fluencia, punzonamiento y sección eficaz de la Tabla C-K1.1 del Comentario de la 360-22; las paredes laterales con N, §J10.2 y §J10.3 con dos almas, k = 1,5t y d = H − 3t (Comentario §J10). Para 0,85 < β < 1 la plastificación se interpola entre β = 0,85 y la fluencia de las paredes laterales en β = 1 (CIDECT DG3). La columna inclinada (OpenFEMConex) entra con la huella del corte; la sección verdadera y sen θ (`true_column`, `branch_sin`) solo entran en la fluencia local de la rama.

| `id` | Verificación | Norma |
|---|---|---|
| `column_on_beam.chord_plastification` | Plastificación de la cara, F_y t² [2η/(1 − β) + 4/√(1 − β)] Q_f, β ≤ 0,85 (interpolada hasta β < 1), φ = 1,00 | Coment. Tabla C-K1.1 (360-16 Tabla K3.2); CIDECT DG3 |
| `column_on_beam.chord_punching` | Punzonamiento de la cara, 0,6 F_y t B (2η + 2β_eop), β_eop = 5β/γ ≤ β, si 0,85 < β ≤ 1 − 1/γ (o B/t < 10), φ = 0,95 | Coment. Tabla C-K1.1 (360-16 Tabla K3.2); Ec. K1-2 |
| `column_on_beam.chord_sidewall_yielding` | Fluencia de las paredes laterales, 2 F_y t (5k + H_b), k = 1,5t (2,5k a menos de H del extremo), si β > 0,85 | §J10.2, Ec. J10-2/J10-3 (Coment. §K1.2, §J10) |
| `column_on_beam.chord_sidewall_crippling` | Aplastamiento de las paredes laterales con N en compresión, 1,6 t² [1 + 3H_b/(H − 3t)] √(E F_y) Q_f, si β > 0,85 | §J10.3, Ec. J10-4 (Coment. §K1.2, §J10) |
| `column_on_beam.branch_yielding` | Fluencia local de la columna por reparto desigual, F_yb A_e con las paredes a lo largo de la viga en los bordes de la huella y b_eoi (Ec. K1-1) de las que cruzan la viga; demanda N/sen θ; si β > 0,85 y sin placa | Coment. Tabla C-K1.1 (360-16 Tabla K3.2) |
| `column_on_beam.chord_plastification_ip` | M_y: plastificación de la cara, F_y t² H_b [1/(2η) + 2/√(1 − β) + η/(1 − β)] Q_f, β ≤ 0,85 | Coment. Tabla C-K1.1 (360-16 Tabla K4.2) |
| `column_on_beam.chord_sidewall_ip` | M_y: fluencia de las paredes laterales, 0,5 F_y t (H_b + 5t)², β > 0,85 | Tabla K4.2, Ec. K4-8 |
| `column_on_beam.branch_yielding_ip` | M_y: fluencia local de la columna, F_yb Z_e con la misma sección eficaz, β > 0,85 y sin placa | Coment. Tabla C-K1.1 (360-16 Tabla K4.2) |
| `column_on_beam.chord_plastification_op` | M_x: plastificación de la cara, F_y t² [0,5 H_b (1 + β)/(1 − β) + √(2 B B_b (1 + β)/(1 − β))] Q_f, β ≤ 0,85 | Coment. Tabla C-K1.1 (360-16 Tabla K4.2) |
| `column_on_beam.chord_sidewall_op` | M_x: fluencia de las paredes laterales, F_y t (B − t)(H_b + 5t), β > 0,85 | Tabla K4.2, Ec. K4-6 |
| `column_on_beam.chord_distortion` | M_x: distorsión del tubo, 2 F_y t [H_b t + √(B H t (B + H))], φ = 0,95 | Tabla K4.2, Ec. K4-7 |
| `column_on_beam.branch_yielding_op` | M_x: fluencia local de la columna, F_yb Z_e, β > 0,85 y sin placa | Coment. Tabla C-K1.1 (360-16 Tabla K4.2) |
| `column_on_beam.chord_interaction` | P_r/P_c + M_ip/M_c,ip + M_op/M_c,op ≤ 1,0 con las menores resistencias aplicables | §K4, Ec. K4-9 (HSS rectangular) |
| `column_on_beam.hss_beam_section` | Sección de la viga en la unión: M_b + M_y/2, corte N/2 y V_y/2, axial N_b ± V_x/2 y torsión completa T_b = M_x − (H/2) V_y (`hss_section.section_interaction`) | §H1.1, §H3.2 |
| `column_on_beam.plate_weld` | Placa al tubo: filetes en los bordes sobre la parte plana de la cara (B − 4t) y biseles abocinados en las esquinas cuando la placa llega a ellas (t_e = 5/16 · 2t); método elástico, cada punto con su garganta | §J2.4; Tabla J2.2 |
| `column_on_beam.hss_applicability` | Límites de las Tablas K3.2A y K4.2A: B/t y H/t ≤ 35, 0,5 ≤ H/B ≤ 2, β ≥ 0,25, F_y ≤ 52 ksi, F_y/F_u ≤ 0,8 (salvo A500), y en columna HSS rectangular soldada directamente 0,5 ≤ H_b/B_b ≤ 2 y B_b/t_b ≤ 35; valor = mayor cociente | §K1.3, Tablas K3.2A y K4.2A |
| `column_on_beam.hss_end_distance` | Con `end_distance`: H_b/2 + B√(1 − β) ≤ distancia al extremo | §K1, Ec. K1-7 |
| `column_on_beam.footprint_on_face` | Columna soldada directamente: su ancho cabe en el tubo | geometría |

`column_on_beam.column_weld` usa, con la columna HSS rectangular soldada directamente al tubo, el largo eficaz de §K5 (2H_b + 2b_eoi); W y redondas, el contorno completo. `column_on_beam.plate_overhang` aplica cuando la columna sobresale del ancho del tubo. No se verifican: la viga fuera de la unión ni el pandeo de la columna.

## Arriostres en la unión viga-columna (`connections/bracing`)

Arriostres verticales con cartela en la esquina de una viga y una columna (Manual Parte 13; Design Guide 29). Solo en el motor (`BeamColumnBrace`, `check_bracing`, `check_bracing_envelope`, `detailing_checks`); se usa desde OpenFEMConex y todavía no tiene bloque en el proyecto `.ocnx`. Uno o dos arriostres (`upper`, sobre la viga, y `lower`, debajo) a un lado de la columna, al ala o al alma. El arriostre es un HSS ranurado y soldado a la cartela, un HSS con una placa soldada en su ranura y empernada a un lado de la cartela (`LapPlate`), un ángulo o dos ángulos empernados, o un perfil W unido con piezas en el alma o en las alas. La cartela va soldada a la viga o empernada a su ala con ángulos dobles (`GussetAngles`), y llega a la columna con placa simple, placa simple extendida, ángulos dobles empernados o filetes, o no llega (caso especial 3).

**Reparto de fuerzas** (`ufm.py`): método de la fuerza uniforme. Con la unión a la columna empernada, β = β̄ y el momento que falta va a la viga (M_b); con las dos soldadas, α y β salen de la excentricidad mínima (Manual Ec. 13-25 a 13-27). Caso especial 1 (punto de trabajo fuera de los ejes) con η de la DG29 §4.2.2; caso 2 (`transfer`, fracción de V_b que pasa a la columna); caso 3 (cartela solo a la viga; al ala de la columna exige una conexión de momento, que recibe V_b e_c). En el alma de la columna, e_c = 0. La unión de la viga recibe V = R − V_b,sup + V_b,inf y T = N_viga + ΣH_b.

Los resultados llevan el id `bracing.upper.<clave>` o `bracing.lower.<clave>`, `bracing.beam_column.<clave>` en la unión de la viga y `bracing.<clave>` en las del nudo, con los títulos de la tabla. La unión a la columna y los ángulos sobre la viga agregan las verificaciones de su tipo con sus propios títulos (`bracing.upper.column.single_plate.bolts`, los ángulos sobre la viga `bracing.upper.beam.double_angle.bolts_beam`, `bracing.beam_column.moment.web_bolts`, …).

### Arriostres: extremo del arriostre y cartela (`connections/bracing/brace.py`)

| `id` | Verificación | Norma |
|---|---|---|
| `bracing.member_yield` | Fluencia del arriostre, F_y A_g | §J4.1(a), §D2(a) |
| `bracing.member_rupture` | Rotura del arriostre, F_u U A_n. HSS ranurado: A_n = A_g − 2t(t_g + holgura) y U del caso 5 de la Tabla D3.1; ángulos empernados: el mayor entre 1 − x̄/l y el caso 8; ángulos soldados (`Brace.fillets`): caso 4, 3l²/(3l² + b²)(1 − x̄/l) con l el promedio de los filetes del talón y de la punta, o caso 2 si hay también filete transversal; con placas de refuerzo, U = 1 − x̄/l con el x̄ del conjunto (en un HSS redondo con barras también, y no la fórmula del caso 5) | §D2(b), §D3, Tabla D3.1 |
| `bracing.brace_weld` | Cuatro filetes (HSS ranurado) a lo largo del arriostre, o los de los ángulos soldados: máx(R_l + R_t, 0,85R_l + 1,5R_t). No se cuenta la excentricidad entre los filetes y el centroide de los ángulos (§J1.7, carga estática) | §J2.4 |
| `bracing.angle_base_metal` | Ángulos soldados: rotura por corte de las alas junto a los filetes del talón y de la punta, con su parte de la fuerza por longitud | §J4.2(b) |
| `bracing.hss_wall_shear` | Rotura por corte de las paredes del HSS junto a los filetes, 0,6 F_u 4 t l | §J4.2(b) |
| `bracing.gusset_shear_yield`, `bracing.gusset_shear_rupture` | Fluencia y rotura por corte de la cartela junto a los filetes, dos planos (en ángulos soldados, uno en el talón y otro en la punta) | §J4.2 |
| `bracing.weld_min_size`, `bracing.weld_max_size`, `bracing.weld_min_length` | Filetes del arriostre: tamaño y longitud mínimos y, en los ángulos, tamaño máximo | §J2.2b |
| `bracing.bolts_angle`, `bracing.bolts_gusset` | Ángulos: corte, aplastamiento y desgarre de los pernos en el arriostre y en la cartela, con la distancia real al contorno de la cartela | §J3.7, §J3.11 |
| `bracing.bolts_lap` | HSS con placa: los mismos estados de los pernos, en corte simple, en la placa (`bolts_gusset` en la cartela) | §J3.7, §J3.11 |
| `bracing.lap_shear_yield`, `bracing.lap_shear_rupture` | HSS con placa: corte de la placa junto a los filetes de la ranura, dos planos | §J4.2 |
| `bracing.lap_yield`, `bracing.lap_rupture`, `bracing.lap_block_shear` | HSS con placa: fluencia y rotura de la placa en el ancho que alcanzan los pernos (30°; A_e ≤ 0,85 A_g) y bloque de corte. En tracción no se cuenta la flexión por la excentricidad | §J4.1, §J4.3 |
| `bracing.lap_eccentric`, `bracing.gusset_eccentric` | HSS con placa, en compresión: la placa y la cartela como barra que se desplaza de lado, L_c = 1,2 (L_prom + del primer perno al tubo), con el momento C (t_p + t_g)/2 repartido por rigidez (b t³, mínimo 10 %) y amplificado por 1/(1 − αC/P_e) | §H1.1, §J4.4; ASI Tech Note TN003 |
| `bracing.tube_clearance`, `bracing.lap_width` | HSS con placa: el tubo queda a 10 mm o más de la cartela y la placa sobresale para los filetes, b_p ≥ H + 2w | geometría |
| `bracing.angle_block_shear` | Bloque de corte de los ángulos | §J4.3 |
| `bracing.bolt_min_spacing`, `bracing.bolt_max_spacing`, `bracing.bolt_min_edge`, `bracing.bolt_max_edge`, `bracing.bolt_gage_min_spacing`, `bracing.bolt_gage_max_spacing`, `bracing.gusset_bolt_min_edge` | Separación y distancias al borde de los pernos del arriostre | §J3.4 a §J3.6 |
| `bracing.whitmore_yield`, `bracing.whitmore_rupture` | Fluencia y rotura de la cartela en la sección de Whitmore (30°, solo la parte dentro de la cartela) | §J4.1; Manual Parte 9 |
| `bracing.whitmore_buckling` | Arriostre en compresión: pandeo de la sección de Whitmore con la longitud media de Thornton, K = 0,65 (editable) | §J4.4; Manual Parte 9 |
| `bracing.gusset_block_shear` | Bloque de corte de la cartela en la unión del arriostre | §J4.3 |
| `bracing.joint_inside`, `bracing.clearance` | La unión queda dentro de la cartela y el arriostre se separa al menos 10 mm de la viga y de la columna (o de sus alas, si no cabe entre ellas) | geometría |
| `bracing.reinforcement_weld_near`, `bracing.reinforcement_weld_far`, `bracing.reinforcement_base_metal_near`, `bracing.reinforcement_base_metal_far` | Placas de refuerzo de la sección neta: filetes y metal base a cada lado de la sección reducida, con la parte de P que toma cada placa por área. En un HSS redondo (barras a 90° de la ranura), garganta (w − g) cos(45° + ψ/2), con sen ψ = b_r/D y g la separación entre los bordes de la barra y el tubo si pasa de 1/16 in | §J2.4, §J4.2(b); AISC 341-22 §F2.5b |
| `bracing.reinforcement_weld_min_size`, `bracing.reinforcement_weld_max_size`, `bracing.reinforcement_weld_min_length`, `bracing.reinforcement_weld_vs_width`, `bracing.reinforcement_fit`, `bracing.reinforcement_on_brace` | Placas de refuerzo: detallado de los filetes y geometría. `reinforcement_fit`: placa y filetes en la parte plana de la pared o del ala; en un HSS redondo, separación bajo los bordes de la barra de 3/16 in como máximo | §J2.2b; geometría |

### Arriostres: perfil W (`connections/bracing/wbrace.py`)

Arriostre W con el alma en el plano de la cartela (Design Guide 29 §3.1 y §3.2). El perfil termina antes de la cartela y la fuerza pasa por piezas (`WEnd`): en el alma, una T, dos ángulos o una placa a cada lado (`WebParts`); en las alas, cuatro ángulos por la cara exterior (`ClawAngles`); o las dos. Con las dos, la fuerza se reparte según las áreas de las alas, 2 b_f t_f/A_g, y del resto. Solo con piezas en el alma o solo en las alas, toda la fuerza pasa por ellas. Las placas solas en el alma se rechazan, porque la Guía las desaconseja en compresión. Las piezas van empernadas a la cartela y empernadas o soldadas al arriostre.

La fluencia y la rotura del arriostre son `member_yield` y `member_rupture`: A_n descuenta los agujeros del alma y de las alas, y U es el mayor de los casos 2 y 7 de la Tabla D3.1 con pernos y el caso 4 con filetes solo a lo largo. Si se unen el alma y las alas, U = 1 (caso 1), salvo con filetes solo a lo largo: el caso 1 los excluye y se toma el caso 4 con x̄ = 0 en cada elemento, promediado por áreas. Un filete transversal en el extremo de las piezas (`PartWeld.end`) evita esa reducción; su resistencia no se cuenta. La sección de Whitmore suma las franjas de cada grupo de pernos sin contar dos veces donde se cruzan. `bolts_gusset`, `gusset_block_shear` y las separaciones de los pernos usan los títulos de la tabla del extremo del arriostre.

| `id` | Verificación | Norma |
|---|---|---|
| `bracing.bolts_brace_web`, `bracing.bolts_web_part` | Piezas del alma: pernos en corte doble en el alma del arriostre y en las piezas (en la cartela, `bolts_gusset`), con la reducción por rellenos entre el alma y la cartela | §J3.7, §J3.11, §J5.2 |
| `bracing.web_block_shear`, `bracing.web_part_block_shear` | Bloque de corte del alma entre las filas de pernos y de las piezas hacia sus bordes | §J4.3 |
| `bracing.web_part_yield`, `bracing.web_part_rupture` | Fluencia y rotura de las dos piezas, con U de los casos 2, 4, 7 u 8 de la Tabla D3.1; placas, A_e ≤ 0,85 A_g | §J4.1, §D3 |
| `bracing.web_part_compression` | Piezas en compresión entre los pernos de la cartela y la unión al arriostre, L_c = 1,2 L y el menor radio de giro | §J4.4 |
| `bracing.web_part_weld`, `bracing.web_part_base_metal`, `bracing.claw_weld`, `bracing.claw_base_metal` | Piezas soldadas al arriostre: filetes a lo largo, con el tamaño reducido por el relleno, y rotura por corte del metal base | §J2.4, §J5.1, §J4.2(b) |
| `bracing.web_part_weld_min_size`, `bracing.web_part_weld_max_size`, `bracing.web_part_weld_min_length`, `bracing.claw_weld_min_size`, `bracing.claw_weld_max_size`, `bracing.claw_weld_min_length` | Tamaño y longitud de esos filetes | §J2.2b |
| `bracing.bolts_gusset_claw`, `bracing.bolts_brace_flange`, `bracing.bolts_claw` | Ángulos de las alas: pernos en corte doble en la cartela y en corte simple en las alas | §J3.7, §J3.11 |
| `bracing.gusset_claw_block_shear`, `bracing.flange_block_shear`, `bracing.claw_block_shear` | Bloque de corte de la cartela, las alas y los ángulos | §J4.3 |
| `bracing.gusset_claw_strip` | Fluencia de la franja de la cartela que abarcan los pernos de un ala (30°, dentro de la cartela y hasta el eje) con la fuerza de esa ala | §J4.1(a); Manual Parte 9 |
| `bracing.claw_yield`, `bracing.claw_rupture`, `bracing.claw_compression` | Los cuatro ángulos: fluencia, rotura con U de los casos 2, 4 u 8, y compresión entre uniones con L_c = 1,2 L y r_z | §J4.1, §J4.4, §D3 |
| `bracing.claw_eccentricity` | Largo entre los centros de los dos grupos de pernos de cada ángulo, L/g ≥ 4, para no contar su excentricidad | Thornton, Engineering Journal |
| `bracing.web_part_fit`, `bracing.claw_fit`, `bracing.brace_flange_gage`, `bracing.brace_gap` | Las piezas caben entre los filetes de laminación (d − 2 k_des) o en el ala; g ≥ t_w + 2(k_des − t_f + d_b) deja lugar a la tuerca junto al alma; el arriostre queda a 10 mm o más de la cartela | geometría |

No se verifican el pandeo del arriostre fuera de la unión ni la excentricidad del grupo de pernos de una T o de un ángulo con su centroide (se cuenta con U). Con `Brace.reinforcement`, una placa en la cara exterior de cada ala, bajo los ángulos y perforada con el ala, repone los agujeros: empieza en el extremo del arriostre y pasa la última fila de pernos en `beyond`. Pide ángulos empernados al arriostre y piezas en el alma. Los ángulos se separan el espesor de la placa. El aplastamiento y el bloque de corte de las alas no cuentan la placa, del lado de la seguridad.

### Arriostres: bordes de la cartela y viga (`connections/bracing/corner.py`)

| `id` | Verificación | Norma |
|---|---|---|
| `bracing.beam_weld`, `bracing.column_weld` | Filetes de la cartela a la viga y a la columna: N, V y M en la línea, demanda máx(R_máx; 1,25 R_prom) con las dos mitades de la soldadura (4M/L) | §J2.4; Manual Parte 13; DG29 Ej. 5.7 y Apéndice B |
| `bracing.beam_weld_min_size`, `bracing.beam_weld_min_length`, `bracing.column_weld_min_size`, `bracing.column_weld_min_length` | Tamaño y longitud mínimos de esos filetes | §J2.2b |
| `bracing.gusset_beam_edge`, `bracing.gusset_column_edge` | Fluencia de la cartela en el borde: M/M_p + (N/N_p)² + (V/V_p)⁴ ≤ 1. En una unión empernada, se suma V × distancia a la última línea de pernos | Manual Ec. 9-1; DG29 Ej. 5.1 |
| `bracing.beam_web_yielding`, `bracing.beam_web_crippling` | Alma de la viga bajo la cartela con la fuerza equivalente V_b + 4 M_b/L (Ec. J10-3 si el centro queda a menos de d del extremo; Ec. J10-5 a menos de d/2) | §J10.2, §J10.3; DG29 Ej. 5.7 |
| `bracing.beam_web_buckling` | Dos cartelas que empujan a la vez: pandeo del alma con la menor de las dos fuerzas | §J10.5 |
| `bracing.gusset_column_rupture`, `bracing.gusset_beam_rupture` | Rotura por corte de la cartela en la línea de pernos | §J4.2(b) |
| `bracing.gusset_column_block_shear`, `bracing.gusset_column_block_shear_axial`, `bracing.gusset_column_block_shear_interaction`, `bracing.gusset_beam_block_shear`, `bracing.gusset_beam_block_shear_axial`, `bracing.gusset_beam_block_shear_interaction` | Bloque de corte de la cartela en los pernos por la fuerza a lo largo del borde, por la normal en tracción e interacción (V/R_v)² + (N/R_t)² ≤ 1 | §J4.3; como Manual Ec. 12-1 |
| `bracing.beam_web_block_shear_axial` | Bloque de corte del alma de la viga por la fuerza axial en la placa simple | §J4.3 |
| `bracing.gusset_column_bolt_min_spacing`, `bracing.gusset_column_bolt_max_spacing`, `bracing.gusset_column_bolt_min_edge`, `bracing.gusset_column_bolt_max_edge`, `bracing.beam_web_bolt_min_spacing`, `bracing.beam_web_bolt_max_spacing`, `bracing.beam_web_bolt_min_edge`, `bracing.beam_web_bolt_max_edge` | Pernos a la columna: separación y distancia al borde en la cartela y en el alma de la viga | §J3.4 a §J3.6 |
| `bracing.column_bolts_inside`, `bracing.clearance_connection`, `bracing.fits_beam_web`, `bracing.beam_fits_column` | Los pernos caen dentro de la cartela, el arriostre no choca con la placa o los ángulos, estos caben en el alma de la viga y la viga cabe entre las alas de la columna | geometría; Manual Parte 1 |

**Cartela empernada a la viga.** Los ángulos usan las verificaciones del ángulo doble, con la cartela en lugar del alma de la viga y el ala de la viga en lugar del apoyo. El momento del borde, M_b, va a los pernos en proporción a su distancia y al centro de la línea; la unión se verifica con N_e = N ± n |M_b| y_máx/Σy², exacto para el perno extremo y del lado de la seguridad para los ángulos. En compresión la fuerza pasa por los ángulos, sin contar el contacto de la cartela.

| `id` | Verificación | Norma |
|---|---|---|
| `bracing.beam_flange_prying` | Ala de la viga como T con efecto palanca bajo los pernos en tracción | Manual Parte 9 |
| `bracing.gusset_beam_bolt_min_spacing`, `bracing.gusset_beam_bolt_max_spacing`, `bracing.gusset_beam_bolt_min_edge`, `bracing.gusset_beam_bolt_max_edge`, `bracing.beam_flange_bolt_min_spacing`, `bracing.beam_flange_bolt_max_spacing`, `bracing.beam_flange_bolt_min_edge`, `bracing.beam_flange_bolt_max_edge` | Pernos de los ángulos: separación y distancia al borde en la cartela (al contorno real) y en el ala y el extremo de la viga | §J3.4 a §J3.6 |
| `bracing.beam_bolts_inside`, `bracing.clearance_beam_connection`, `bracing.clearance_angles`, `bracing.beam_flange_gage` | Los pernos caen dentro de la cartela, los ángulos no chocan con el arriostre ni con la unión a la columna y el gramil deja lugar a la tuerca junto al alma, g ≥ t_w + 2(k_des − t_f + d) | geometría |

### Arriostres: columna (`connections/bracing/corner.py`)

| `id` | Verificación | Norma |
|---|---|---|
| `bracing.column_web_yielding`, `bracing.column_web_crippling` | Unión al ala: alma de la columna con la fuerza normal de cada cartela y de la viga (extremo de la columna con `column_near_end`) | §J10.2, §J10.3 |
| `bracing.column_flange_prying` | Ángulos dobles al ala, en tracción: ala de la columna como T con efecto palanca | Manual Parte 9; DG29 Ej. 5.1 |
| `bracing.column_web_shear` | Unión al ala: corte del alma de la columna, V_col + máx H_c | §J10.6 |
| `bracing.column_web_yield_line` | Unión al alma por un solo lado: líneas de fluencia, 8 m_p[√(2h/(h − g)) + l/(2(h − g))]; con `web_backed` no se verifica | DG29 Ej. 5.5 (Tamboli, 2010) |
| `bracing.angles_without_prying` | Unión al alma con ángulos en tracción: espesor de los ángulos sin contar con el efecto palanca, si la resistencia del alma es menor que 10 veces la fuerza | Manual Parte 9; DG29 Ej. 5.5 |

### Arriostres: columna HSS (`connections/bracing/hss_corner.py`, `hss_wall.py`)

Con `support="hss"` la columna es un tubo cuadrado o rectangular (`HSSShape`: `bf` es la cara que recibe el nudo y `d` la profundidad en el plano). La cartela va soldada a la cara o, con `GussetWeld(through=True)`, atraviesa el tubo y se suelda a las dos caras. La viga se une con una placa simple, en la cara o pasante (`single_plate.hss_*`). El método de la fuerza uniforme usa e_c = `d`/2. `column_axial` y `column_moment` son la compresión y el momento que comprimen la cara, para Q_f.

| `id` | Verificación | Norma |
|---|---|---|
| `bracing.column_weld` | Filetes de la cara del frente. Con la cartela pasante llevan la mitad de H_c y todo V_c y M_c (criterio del programa) | §J2.4 |
| `bracing.column_wall_shear` | Corte de la pared a los dos lados de la cartela con la fuerza pico por longitud | §J4.2 |
| `bracing.column_wall_plastification` | Líneas de fluencia de la cara con H_c, φ = 1,00 (Ω = 1,50), y Q_f; el doble con la cartela pasante | DG24 Tabla 8-2, estados 7 y 10; §K1.3 |
| `bracing.column_wall_plastification_ip`, `bracing.column_wall_face` | Líneas de fluencia con M_c, en una sola cara, e interacción lineal | DG24 Ec. 2-6 |
| `bracing.column_wall_group` | Cartelas y placa de la viga que empujan o tiran a la vez: un solo mecanismo desde la primera hasta la última (criterio del programa) | DG24 Tabla 8-2 |
| `bracing.column_web_shear` | Paredes laterales con V_col + máx H_c | §J10.6 con A_w de §G4 |
| `bracing.column_flat_width` | t_p + 2w ≤ B − 3t | §B4.1b(d) |
| `bracing.column_wall_slenderness`, `bracing.column_material` | B/t ≤ 40, F_y ≤ 52 ksi y F_y/F_u ≤ 0,8 (A500 Gr. C se acepta) | DG24 Tabla 8-2A |
| `bracing.column_end_distance` | Con `column_end`: distancia al extremo de la columna ≥ B√(1 − β) | §K1, Ec. K1-7 |

Los ángulos soldados al tubo no se ofrecen para la viga: no hay un procedimiento publicado para su fuerza axial, y este nudo siempre la produce. Tampoco los pórticos SCBF. OCBF sí.

### Arriostres: diseño sísmico (`connections/bracing/seismic.py`)

Pórticos arriostrados concéntricos ordinarios (OCBF, AISC 341-22 §F1) y especiales (SCBF, §F2), con `SeismicFrame`. `capacity_forces` da las fuerzas del nudo y `check_seismic_bracing` lo verifica con ellas; `seismic_detailing` reúne los requisitos que no dependen de las cargas.

- **SCBF:** tracción R_y F_y A_g y compresión mín(R_y F_y A_g, F_ne A_g/0,877), entre α_s; el análisis (b) usa 0,3 veces la compresión (§F2.3, §F2.6c). Sin la longitud del arriostre, la compresión se toma igual a la fluencia.
- **OCBF:** la fuerza de la combinación con sobrerresistencia, limitada a R_y F_y A_g y mín(R_y F_y A_g, F_ne A_g), entre α_s (§F1.6a).
- La fuerza horizontal que el nudo pasa a la columna, N + Σ P sen θ, se conserva; la viga equilibra el cambio de las fuerzas de los arriostres. Es una interpretación del programa.
- En esas combinaciones no se revisa la fluencia del arriostre ni, en SCBF, la rotura de su sección neta (queda cubierta por §F2.5b(c)); en OCBF la rotura sí se revisa. Sus demás estados límite usan R_y F_y y R_t F_u (§A3.2).
- **Pandeo de la cartela en SCBF:** L_c = K L_1, con L_1 la distancia sobre el eje del arriostre hasta el borde de la cartela, si es mayor que el promedio de Thornton (en el HSS empernado con placa, igual dentro de su longitud). Es la longitud de los ejemplos 5.3.9 y 5.3.10 del Seismic Design Manual y 6.1a de la DG29.

| `id` | Verificación | Norma |
|---|---|---|
| `bracing.seismic_force` | Traza de la fuerza de diseño por capacidad (informativa) | AISC 341-22 §F1.6a, §F2.3, §F2.6c |
| `bracing.ductility` | Relación ancho-espesor del arriostre: λ_md en OCBF y λ_hd en SCBF; paredes de HSS con b = B − 3t | AISC 341-22 §F1.5a, §F2.5a, Tabla D1.1a |
| `bracing.web_ductility` | Arriostre de perfil W: alma, (d − 2 k_des)/t_w ≤ 1,49 √(E/(R_y F_y)) en los dos sistemas. En las alas, `ductility` usa b_f/(2 t_f) | AISC 341-22 §F1.5a, §F2.5a, Tabla D1.1a |
| `bracing.slenderness` | SCBF: L_c/r ≤ 200 (si se da la longitud) | AISC 341-22 §F2.5b(a) |
| `bracing.net_area`, `bracing.reinforcement_grade` | SCBF: A_e ≥ A_g, y placas de refuerzo de fluencia no menor que la del arriostre. Sus filetes se verifican para R_y F_y t_r b_r/α_s | AISC 341-22 §F2.5b(c) |
| `bracing.hinge_clearance` | SCBF: zona libre para el giro del extremo del arriostre fuera del plano. Lineal, 2 t_g hasta la perpendicular al eje por el punto restringido más lejano; elíptica, banda de 8 t_g junto al cuarto de elipse que une los extremos de los bordes restringidos, con centro en la esquina opuesta. Con placas o ángulos en la columna, la cartela se toma restringida hasta el borde libre de la placa o del ángulo | AISC 341-22 §F2.6c.3(b) y su Comentario; Lehman et al. (2008) |
| `bracing.beam_weld_ductility`, `bracing.column_weld_ductility` | SCBF, bordes soldados: filetes de la cartela a la viga y a la columna para 0,6 R_y F_y t_g/α_s | AISC 341-22 §F2.6c.4 |
| `bracing.rotation_gap` | SCBF con unión simple de la viga: la holgura en la columna no se cierra al girar 0,025 rad alrededor de la media altura del nudo (interpretación del programa) | AISC 341-22 §F2.6b(a) |
| `bracing.seismic_web_bolts`, `bracing.seismic_web_plate_shear_yielding`, `bracing.seismic_web_plate_shear_rupture`, `bracing.seismic_web_plate_block_shear`, `bracing.seismic_web_weld`, `bracing.seismic_web_support_rupture` | SCBF con alas CJP al ala de la columna: placa de alma con el corte V + 2(1,1 R_y M_p)/(α_s L_cf) | AISC 341-22 §F2.6b(c), §E1.6b(c)(5), Ec. E1-1 |

**Arriostres de perfil W.** Con el alma en el plano de la cartela, el arriostre pandea sobre su eje débil, fuera de ese plano, y su extremo, para la zona libre, es el de las piezas que lo unen a la cartela. A_e ≥ A_g se cumple con las alas y el alma unidas por piezas soldadas que tengan también el filete transversal, o por piezas empernadas con placas en las alas; con la unión solo por el alma no se llega. Las piezas van todas empernadas o todas soldadas al arriostre, porque los pernos y la soldadura no comparten la fuerza (§D2.2(b)): otra cosa da un error.

Con alas CJP al alma de la columna, el momento de la viga es al menos el menor entre 1,1 R_y M_p de la viga y 1,1 Σ R_y F_y Z de la columna, entre α_s (§F2.6b(b)). No se verifican: la capacidad de deformación de las placas, los ángulos y los pernos con el giro de 0,025 rad (OpenFEMConex la comprueba con elementos finitos), la forma de los agujeros de acceso ni la calidad de las soldaduras (AWS D1.8), los conectores de un ángulo doble (§F2.5b(b)), las zonas protegidas ni los requisitos del pórtico, la viga y la columna.

## Arriostres en chevron (`connections/bracing/chevron.py`)

Dos arriostres que llegan a la viga entre sus apoyos con una sola cartela (Manual Parte 13; Design Guide 29). Solo en el motor (`ChevronJoint`, `check_chevron`, `check_chevron_envelope`, `chevron_detailing`). La cartela `lower` cuelga del ala inferior (V invertida) y la `upper` se apoya en el ala superior (V); con las dos, el nudo es el de una X de dos pisos. La cartela va soldada al ala o empernada con ángulos dobles; los arriostres son los de la unión viga-columna: HSS, ángulos o perfiles W con sus piezas.

**Fuerzas en el borde de la viga.** Con P positiva en tracción, γ el ángulo con la viga, e la distancia del punto de trabajo al ala y x_c el centro del borde: N = P_d sen γ_d + P_i sen γ_i, V = P_d cos γ_d − P_i cos γ_i y M = e V − x_c N. Con un punto de trabajo fuera del eje, la viga recibe el momento que falta, V (d/2 − e).

**Efecto chevron.** El par M entra al alma de la viga a lo largo de la cartela y deja entre los arriostres un corte que el análisis del pórtico no muestra (Fortney y Thornton). Hay dos métodos (`method`):

- `uniform`, tensiones uniformes (Manual 16.ª ed., Parte 13): N/2 ± 2M/L en cada mitad del borde y corte 2M/L en la viga.
- `concentrated`, tensiones concentradas (Sabelli y Saxey, Engineering Journal, 2021): M es un par R_z = M/(L − z) en longitudes z de los extremos, y N va al centro. El corte de la viga baja hasta lo que admiten el alma, la cartela y la soldadura. La longitud z se puede dar (`zone`); si no, el programa elige la que equilibra las relaciones del corte de la viga y de las zonas de los extremos, y conserva el método uniforme cuando ninguna mejora. Con dos cartelas, cada una usa el corte disponible en proporción a su par. Solo con cartela soldada.

**Atiezadores** (`EndStiffeners`): un par en cada extremo de la cartela, con el método de tensiones concentradas. La zona queda centrada en el atiezador, z = 2 × `inset`, y este toma toda la fuerza R_z; el alma solo se verifica con N en el centro. El par del efecto chevron empuja el ala en un extremo de la cartela y tira de ella en el otro, y con la carga reversible los dos extremos tiran: por eso el atiezador va soldado al ala cargada (§J10.8), con el mismo filete que al alma (`weld_size`).

**Viga.** Los diagramas de los arriostres salen de la estática de una viga simplemente apoyada con las fuerzas normales de las cartelas y el par V d/2 repartido en su longitud; se les suman el corte y el momento de las cargas de la viga (`beam_shear`, `beam_moment`, en el nudo). La fuerza axial es la dada a la izquierda del nudo o, sin ella, la mitad de la fuerza horizontal de los arriostres a cada lado. Sin `span` solo se verifica el corte dentro de la cartela, con el nudo supuesto a mitad de la luz.

**Pandeo de la cartela bajo el arriostre:** L_c = K L_1, con K = 0,65 y L_1 la distancia sobre el eje del arriostre hasta el borde, si es mayor que el promedio de Thornton.

Los resultados llevan el id `bracing.<cartela>.<lado>.<clave>` en cada arriostre (`bracing.lower.right.whitmore_yield`), `bracing.<cartela>.<clave>` en la cartela y `bracing.<clave>` en la viga. Las verificaciones del extremo del arriostre y los ángulos sobre la viga son las de la unión viga-columna, y también `bracing.beam_weld`, `bracing.gusset_beam_edge`, `bracing.beam_web_yielding`, `bracing.beam_web_crippling` y `bracing.beam_web_buckling`, con las fuerzas de cada mitad o zona del borde.

| `id` | Verificación | Norma |
|---|---|---|
| `bracing.gusset_middle` | Sección vertical de la cartela entre los dos arriostres con N', V' y M' del equilibrio de una mitad: M/M_p + (N/N_p)² + (V/V_p)⁴ ≤ 1 | Manual Ec. 9-1; DG29 Fig. 4-5 a 4-7 |
| `bracing.gusset_free_edge` | Pandeo del borde libre entre los arriostres con la mayor compresión de esa sección, 4 abs(M')/h − N' | DG29 Apéndice C.4, Ej. 5.9 |
| `bracing.beam_shear` | Corte de la viga: máximo del diagrama de los arriostres, con el efecto chevron, más el corte de las cargas de la viga | §G2.1; Manual Parte 13 |
| `bracing.beam_flexure` | Flexión de la viga con la fuerza vertical desbalanceada y el efecto chevron: fluencia, pandeo lateral-torsional y pandeo local del ala; el alma debe ser compacta | §F2, §F3 |
| `bracing.beam_compression` | Compresión de la viga: pandeo en los dos ejes, por torsión y elementos esbeltos | §E3, §E4, §E7 |
| `bracing.beam_interaction` | Flexión y fuerza axial con B_1 (C_m = 1) en compresión, a cada lado del nudo | §H1.1; Apéndice 8.2.1 |
| `bracing.stiffener_compression`, `bracing.stiffener_bearing`, `bracing.stiffener_tension`, `bracing.stiffener_flange_weld`, `bracing.stiffener_weld`, `bracing.stiffener_web_shear` | Atiezadores con R_z: columna con 25 t_w de alma y 0,75 h, aplastamiento contra el ala, tracción junto al ala y filetes al ala cargada en el extremo que tira, filetes al alma y corte del alma a los dos lados del atiezador | §J10.8, §J4.4, §J7, §J4.1, §J2.4, §J4.2 |
| `bracing.stiffener_width`, `bracing.stiffener_thickness`, `bracing.stiffener_weld_min_size`, `bracing.stiffener_weld_min_length` | Proporciones y filetes mínimos de los atiezadores | §J10.8, Tabla B4.1a, §J2.2b |
| `bracing.clearance_braces`, `bracing.angles_on_gusset` | Los dos arriostres no chocan y los ángulos caben en el borde de la cartela | geometría |

### Arriostres en chevron: diseño sísmico (`connections/bracing/chevron_seismic.py`)

OCBF (AISC 341-22 §F1) y SCBF (§F2), con `ChevronFrame`. `check_seismic_chevron` recibe las fuerzas de la combinación sísmica y se corre dos veces, con `post` falso y verdadero; `seismic_chevron_detailing` reúne los requisitos que no dependen de las cargas. Las resistencias esperadas y las verificaciones del arriostre son las de la [unión viga-columna](#arriostres-diseño-sísmico-connectionsbracingseismicpy). La longitud de los arriostres es obligatoria: sin ella, la fuerza que queda después del pandeo saldría alta, y eso va contra la seguridad de la viga.

- **Sentido del sismo.** En cada cartela un arriostre tira y el otro empuja, aunque la gravedad comprima los dos. El sentido es el de la fuerza horizontal de la cartela en la combinación; `signs` lo reemplaza.
- **SCBF** (§F2.3, §F2.6c). Análisis (a): tracción y compresión esperadas. Análisis (b), `post`: el comprimido conserva 0,3 de su resistencia y la fuerza vertical desbalanceada flexiona la viga.
- **`limited_beam`** (§F2.3, Excepción (d)): para la flexión y la fuerza axial de la viga, la tracción no pasa de la compresión esperada. La viga fluye junto a la cartela, que es zona protegida en un largo igual a su peralte (§F2.5c(c)). La unión y el corte que ella deja en la viga conservan la tracción completa.
- **OCBF.** La unión usa las fuerzas con sobrerresistencia, limitadas a las esperadas (§F1.6a). La viga se verifica además con `post` (§F1.4a): la tracción con sobrerresistencia y la compresión limitada a 0,3 P_n/α_s. El divisor α_s en ASD es una interpretación del programa.
- **Cargas de la viga.** `beam_shear` y `beam_moment` se dan sin contar con el apoyo de los arriostres (§F1.4a(a)). Si se da la fuerza axial de la viga, el cambio de la fuerza horizontal de los arriostres se reparte por mitades a los dos lados del nudo (interpretación del programa).

| `id` | Verificación | Norma |
|---|---|---|
| `bracing.beam_unbalanced_force` | Traza de las fuerzas de los arriostres para el diseño de la viga (informativa) | AISC 341-22 §F1.4a, §F2.3 |
| `bracing.beam_flange_ductility` | SCBF: b_f/(2 t_f) de la viga ≤ 0,30 √(E/(R_y F_y)) | AISC 341-22 §F2.5a, Tabla D1.1b |
| `bracing.beam_web_ductility` | SCBF: h/t_w de la viga con C_a = α_s P_r/(R_y F_y A_g): 2,45 (1 − 1,04 C_a) √(E/(R_y F_y)) si C_a ≤ 0,113, y máx(2,26 (1 − 0,38 C_a), 1,56) √(E/(R_y F_y)) si es mayor | AISC 341-22 §F2.5a, Tabla D1.1b, caso 13 |
| `bracing.beam_brace_spacing` | SCBF: longitud sin arriostrar L_b ≤ 0,17 r_y E/(R_y F_y) | AISC 341-22 §F2.4b(b), Ec. D1-2 |
| `bracing.beam_bracing_strength`, `bracing.beam_bracing_stiffness` | Arriostramiento lateral de cada ala en el nudo: P_br = 0,02 M_r/h_o y β_br = (1/φ) 10 M_r/(L_br h_o), con M_r = R_y F_y Z/α_s. Sin los datos del arriostramiento (`bracing`) solo se informa lo que se necesita. En OCBF, ese M_r queda del lado seguro | AISC 341-22 §F1.4a(b), §F2.4b, §D1.2a; AISC 360-22 Apéndice 6.3.1b |

Las demás tienen el mismo id que en la unión viga-columna. `bracing.slenderness` es L_c/r ≤ 200 en SCBF y ≤ 4 √(E/F_y) en OCBF (§F1.5b), también en la X de dos pisos. `bracing.hinge_clearance` usa 6 t_g, medidos perpendicularmente a la viga desde la línea donde la cartela está sujeta hasta la esquina más próxima del arriostre (`horizontal`), o 2 t_g sobre su eje (`linear`). `bracing.beam_weld_ductility` no usa la excepción de §F2.6c.4, que admite filetes más pequeños. En un arriostre W se agrega `bracing.web_ductility`, el pandeo es sobre su eje débil, la zona libre va hasta el extremo de las piezas y estas van todas empernadas o todas soldadas al arriostre (§D2.2(b)): otra cosa da un error. No se verifican la torsión que el pandeo del arriostre lleva a la viga, los pórticos de varios niveles entre pisos ni la distribución de los arriostres en el edificio (§F2.4a).

## Placa embebida en concreto (`connections/embedded_plate/`)

Viga de acero que llega a un muro o una columna de concreto: una placa simple, convencional o extendida, soldada a una placa que quedó al ras del concreto y anclada con pernos de cabeza. Solo en el motor (`EmbeddedConnection`, `check_embedded_plate`, `check_embedded_envelope`, `embedded_detailing`; `check_anchorage` recibe las fuerzas en cualquier pieza soldada a la placa). La placa simple usa las verificaciones de las conexiones de corte, con la placa embebida como apoyo.

**Fuerzas.** La viga entrega V en los pernos de la placa simple, a la distancia a del concreto: M = V a, más N por su excentricidad. El programa no cuenta el rozamiento bajo la zona comprimida ni la palanca de la placa.

**Tracción de los pernos.** La placa gira como cuerpo rígido; los pernos trabajan solo a tracción (E_s A_se) y el concreto solo a compresión (E_c), con dos momentos y la fuerza axial. El concreto se apoya en el contorno de la placa simple más una franja de 2t (`projection`), no en toda la placa: así una placa delgada no cuenta con un brazo de palanca que no tiene.

**Corte.** Partes iguales más la torsión V e_x con la inercia polar del grupo. En los pernos soldados a una misma placa, la fila más alejada del borde toma todo el corte (§17.7.2.1). Si las filas de adelante se romperían antes con su parte, solo la fila de atrás cuenta para el acero (interpretación del programa a partir de R17.7.2.1).

**Coeficiente 8 en V_b** (§17.7.2.2.2) solo si la placa mide al menos 3/8 in y d_a/2, los pernos están a 2 1/2 in o más y las esquinas a menos de 1,5 h_ef llevan refuerzo (`corner_reinforcement`); si no, 7.

**h_ef** va de la cara del concreto a la cara de apoyo de la cabeza e incluye el espesor de la placa si esta queda dentro de la superficie de rotura (nota del ejemplo B1(b) de ACI 349.2R-07).

**Tolerancia de colocación** (`tolerance_x`, `tolerance_y`, 1 in si no se indica): la placa se corre a las cuatro esquinas de ese rectángulo con la viga en su sitio, lo que cambia la excentricidad y los bordes, y queda el peor resultado de cada verificación.

**Refuerzo de anclaje.** `TensionBars` reemplaza el arrancamiento en tracción por barras junto a cada perno; `ShearHairpins` reemplaza el arrancamiento hacia el borde, pero no el paralelo a los bordes laterales. La interacción de §17.8 usa la mayor relación de tracción y la mayor de corte.

**Fuerzas de otro análisis.** `check_stud_forces` recibe la tracción y el corte de cada perno, por ejemplo de un modelo de elementos finitos, y hace con ellas las mismas verificaciones de los pernos y del concreto (acero, arrancamiento, extracción, palanca trasera, refuerzo e interacción). Una tracción negativa cuenta como cero, y la torsión del grupo sale de los cortes. No verifica la placa, el aplastamiento ni el muro o la columna. Con las fuerzas del reparto propio da las mismas relaciones que `check_anchorage` (`test_stud_forces_of_another_analysis`).

**Sismo (§17.10, categorías C a F).** `SeismicDemand` lleva la combinación con el sismo a nivel de resistencia (`strength`) y la parte del sismo (`quake`); las fuerzas que recibe `check_embedded_plate` son entonces las de §17.10.5.3(b), (c) o (d) y §17.10.6.3.

- *Umbral del 20 %* (§17.10.5.1, §17.10.6.1): `seismic_scope` lo revisa por separado en tracción y en corte. La tracción no es lineal con la carga; su parte sísmica es la mayor entre lo que el sismo agrega y lo que da solo (interpretación del programa). Donde no se pasa del umbral, los pernos se verifican con `strength` y sin reducción.
- *Concreto en tracción* por 0,75 (§17.10.5.4): arrancamiento, extracción y desprendimiento lateral. El acero, el refuerzo de anclaje (§17.10.5.5), el corte y la palanca trasera no se reducen.
- *Perno dúctil* (`ductile`, §17.10.5.3(a)): la tracción es la de `strength`; se pide que el perno más cargado llegue a 1,2 N_sa antes que el concreto a su resistencia nominal y 8 d_a de longitud de estirado entre la placa y la cabeza. El vástago debe poder estirarse: el programa no comprueba que esté sin adherencia. El corte no tiene esta opción.
- *Fluencia de la placa simple* (`tab_mechanism`, §17.10.5.3(b) y §17.10.6.3(a)): cuántas veces la combinación puede entregar la placa antes de fluir con 1,1 R_y F_y en flexión, corte o tracción. Cada mecanismo solo ya es un límite superior. La placa se verifica con `strength`.

La norma no aplica en zonas de articulación plástica (§17.10.2); el programa no lo comprueba.

Las verificaciones de cada perno y del grupo en tracción, la palanca y la interacción llevan los id de [Anclajes](#anclajes-kernelanchorspy-aci-318-19-cap-17-solo-lrfd).

| `id` | Verificación | Norma |
|---|---|---|
| `embedded_plate.breakout_shear_edge` | Arrancamiento a corte hacia el borde al que apunta V, desde la fila más alejada; con c_a1 limitado en piezas angostas y delgadas | ACI 318-19 §17.7.2, §17.7.2.1.2 |
| `embedded_plate.breakout_shear_side` | Arrancamiento a corte paralelo a cada borde lateral: el doble, con ψ_ed,V = 1 | ACI 318-19 §17.7.2.1(c) |
| `embedded_plate.breakout_shear_couple` | Fuerzas horizontales de la torsión hacia cada borde lateral | ACI 318-19 §17.7.2 |
| `embedded_plate.bearing` | Aplastamiento con el área centrada en la resultante de la compresión | ACI 318-19 §22.8.3.2 |
| `embedded_plate.plate_bending` | Flexión de la placa entre el perno más exigente y la placa simple; ancho efectivo a 45° | AISC 360-22 §F11; ACI 349.2R-07 Ej. B1(b) |
| `embedded_plate.plate_bearing_bending` | Flexión de la franja que se apoya en el concreto | AISC 360-22 §F11 |
| `embedded_plate.member_flexure` | Flexión del muro (franja B + 2h) o la columna con α V (a + h/2) y su fuerza axial, si se dan las barras (`MemberBars`) | ACI 318-19 §22.2 a §22.4 |
| `embedded_plate.stud_spacing` | Separación entre pernos ≥ 4 d_a | ACI 318-19 Tabla 17.9.2(a) |
| `embedded_plate.stud_diameter` | d_a ≤ 2,5 t | AISC 360-22 §I8.1 |
| `embedded_plate.stud_back_cover` | Los pernos y su recubrimiento caben en el espesor | ACI 318-19 §20.5.1.3 |
| `embedded_plate.stud_side_cover` | Recubrimiento de la cabeza al borde, con la tolerancia | ACI 318-19 Tabla 17.9.2(a), §20.5.1.3 |
| `embedded_plate.tab_on_plate` | La placa simple, su soldadura y la tolerancia caben en la altura de la placa | geometría |
| `embedded_plate.stretch_length` | Pernos dúctiles: 8 d_a entre la placa y la cabeza | ACI 318-19 §17.10.5.3(a)(iii) |
| `embedded_plate.reinforcement_distance` | Refuerzo de anclaje a 0,5 h_ef o menos del perno | ACI 318-19 §R17.5.2.1.1 |

## Paredes de HSS (`kernel/hss.py`, `kernel/yield_line.py`, AISC 360-22 Cap. K)

Fuerzas concentradas sobre una pared de HSS rectangular. Q_f según §K1.3 (Ec. K1-3/K1-4, U de la Ec. K1-6 con F_c = F_y en LRFD y 0,6 F_y en ASD). §K2.3 remite las fuerzas en las paredes laterales al Capítulo J (§J10) con t_w = t, d = H − 3t y dos paredes; la fuerza de pernos en tracción sobre la pared se trata por análisis racional (§J3.13) con la línea de fluencia de la Ec. K2-13 de AISC 360-10.

| `id` | Verificación | Norma |
|---|---|---|
| `hss.transverse_yielding` | Fluencia local de la placa transversal, R_n = F_yb t_b B_e | §K1.2a, Ec. K1-1; §J4.1(a) |
| `hss.punching` | Punzonamiento de la cara, R_n = 0,6 F_y t (2t_b + 2B_ep), si 0,85B ≤ B_b ≤ B − 2t | §K1.2a, Ec. K1-2; §J4.2(a) |
| `hss.sidewall_yielding` | Fluencia de las dos paredes laterales, 2 F_y t (5k + l_b) (2,5k cerca del extremo), k = 1,5t | §K2.3, §J10.2, Ec. J10-2/J10-3 |
| `hss.sidewall_crippling` | Aplastamiento de las paredes laterales, 1,6 t² [1 + 3 l_b/(H − 3t)] √(E F_y) Q_f | §K2.3, §J10.3, Ec. J10-4; §K1.3 |
| `hss.sidewall_buckling` | Pandeo de las paredes laterales, 48 t³ √(E F_y) Q_f/(H − 3t) | §K2.3, §J10.5, Ec. J10-8; §K1.3 |
| `hss.wall_plastification` | Plastificación de la cara, F_y t² [2η/(1 − β) + 4/√(1 − β)] Q_f, φ = 1,00 (Ω = 1,50), si β ≤ 0,85 | análisis racional, §J3.13 (AISC 360-10 Ec. K2-13) |
| `plate.yield_line` | Placa con atiezadores: mecanismo de líneas de fluencia alrededor de un perno en el panel, R_n = m_p [2(h_1 + h_2)/c + 2a/h_1 + 2a/h_2], φ = 0,90 | análisis racional, §B3.1 |

## Anclajes (`kernel/anchors.py`, ACI 318-19 Cap. 17, solo LRFD)

| `id` | Verificación | Norma | Placa base |
|---|---|---|---|
| `anchor.steel_tension` | Acero del anclaje a tracción | §17.6.1.2 | ✔ |
| `anchor.concrete_breakout_tension` | Arrancamiento del concreto a tracción (grupo) | §17.6.2 | ✔ si `hef` > 0 |
| `anchor.pullout` | Extracción (tuerca o gancho) | §17.6.3 | ✔ |
| `anchor.side_face_blowout` | Desprendimiento lateral del concreto | §17.6.4 | ✔ si h_ef > 2,5 c_a1 |
| `anchor.steel_shear` | Acero del anclaje a corte (×0,8 con mortero) | §17.7.1 | ✔ sin fricción |
| `anchor.concrete_breakout_shear` | Arrancamiento del concreto a corte | §17.7.2 | ✔ corte en anclajes con borde |
| `anchor.pryout` | Desprendimiento por palanca | §17.7.3 | ✔ corte en anclajes |
| `anchor.interaction` | Interacción tracción–corte | §17.8 | ✔ tracción y corte en anclajes |
| `anchor.embedment_missing` | Concreto no verificado porque falta `hef` con barras traccionadas o con corte: no cumple (capacidad 0) | §17.6.2, §17.6.4, §17.7.3 | ✔ LRFD con `hef` = 0 |
| `anchor.concrete_asd` | Recordatorio en cada combinación ASD con carga en las barras: el concreto (ACI 318) solo se verifica con combinaciones LRFD; estado «No aplica» | Cap. 17 | ✔ ASD |
| `anchor.shear_lug_bearing` | Aplastamiento del concreto en la llave de corte, hasta dos espesores de profundidad | §17.11.2 | ✔ con llave |
| `anchor.shear_lug_breakout` | Arrancamiento del concreto por la llave | §17.11.3 | ✔ con llave y `ca1` |
| `anchor.reinforcement` | Refuerzo de anclaje en tracción | §17.5.2.1 | con refuerzo LRFD |
| `anchor.reinforcement_development` | Desarrollo del gancho sobre el plano de falla | §25.4.3.1 | con refuerzo LRFD |
| `anchor.reinforcement_straight_development` | Desarrollo recto bajo el plano de falla, con reducción por exceso de área | §25.4.2.4, §25.4.10 | con refuerzo LRFD |
| `anchor.reinforcement_embedment` | Empotramiento requerido para el refuerzo | §17.5.2.1 | con refuerzo LRFD |
| `anchor.ductile_steel` | El acero (1,2 N_sa) llega antes que el concreto: N_ua,g/N_cbg, N_ua,i/N_pn y N_ua/N_sb ≤ N_ua,i/(1,2 N_sa) | §17.10.5.3(a) | placa embebida con sismo |
| `anchor.shear_reinforcement` | Refuerzo de anclaje en corte: horquillas paralelas al corte | §17.5.2.1.2 | placa embebida |
| `anchor.shear_reinforcement_development` | Desarrollo recto de las horquillas más allá de la rotura | §17.5.2.1.2, §25.4.2.4 | placa embebida |
| `concrete.bearing` | Aplastamiento en el concreto (título reservado; la placa base usa `base_plate.bearing`) | AISC 360-22 §J8 | — |

## Pernos (`kernel/bolts.py`, AISC 360-22 §J3)

| `id` | Verificación | Norma | Placa base |
|---|---|---|---|
| `bolt.tension` | Tracción (también barras de anclaje en ASD) | §J3.7, Ec. J3-1 | ✔ ASD |
| `bolt.shear` | Corte | §J3.7, Ec. J3-1 | ✔ ASD |
| `bolt.combined` | Interacción tracción y corte | §J3.8 | — |
| `bolt.slip` | Deslizamiento crítico | §J3.9, Ec. J3-4 | — |
| `bolt.bearing` | Aplastamiento en el agujero | §J3.11(a) | — |
| `bolt.tearout` | Desgarro en el agujero | §J3.11(b) | — |
| `bolt.min_spacing` | Separación mínima | §J3.4 | — |
| `bolt.max_spacing` | Separación máxima | §J3.6 | — |
| `bolt.min_edge` | Distancia mínima al borde | §J3.5, Tabla J3.4 | — |
| `bolt.max_edge` | Distancia máxima al borde | §J3.6 | — |
| `bolt_group.eccentric` | Grupo de pernos con carga excéntrica (elástico o centro instantáneo) | Manual AISC Parte 7 | — |
| `prying.tension` | Tracción con efecto palanca | Manual AISC Parte 9 | — |
| `prying.min_thickness` | Espesor mínimo para despreciar el efecto palanca | Manual AISC Parte 9 | — |

## Soldaduras (`kernel/welds.py`, `kernel/weld_group.py`, AISC 360-22 §J2)

| `id` | Verificación | Norma | Placa base |
|---|---|---|---|
| `weld.strength` | Resistencia de soldadura de filete (con aumento direccional) | §J2.4, Ec. J2-4, J2-5 | ✔ con `flange_weld` |
| `weld.min_size` | Tamaño mínimo de filete | §J2.2b, Tabla J2.4 | — |
| `weld.max_size` | Tamaño máximo de filete | §J2.2b(b) | — |
| `weld.min_length` | Longitud mínima de filete | §J2.2b(c) | — |
| `weld.pjp` | Soldadura de penetración parcial | §J2.4, Tabla J2.5 | — |
| `weld_group.eccentric` | Grupo de soldaduras con carga excéntrica (elástico o centro instantáneo, con C1 de la Tabla 8-3) | §J2.4(c); Manual Parte 8 | — |

## Elementos de conexión (`kernel/elements.py`, AISC 360-22 §J4)

| `id` | Verificación | Norma |
|---|---|---|
| `element.tension_yielding` | Fluencia en tracción | §J4.1(a), Ec. J4-1 |
| `element.tension_rupture` | Rotura en tracción | §J4.1(b), Ec. J4-2 |
| `element.shear_yielding` | Fluencia en corte | §J4.2(a), Ec. J4-3 |
| `element.shear_rupture` | Rotura en corte | §J4.2(b), Ec. J4-4 |
| `element.block_shear` | Bloque de corte | §J4.3, Ec. J4-5 |
| `element.compression` | Compresión | §J4.4 |
| `element.flexural_yielding` | Fluencia en flexión | §J4.5 |
| `element.flexural_rupture` | Rotura en flexión | §J4.5 |

En la placa base, las verificaciones de la llave usan estas funciones pero se renombran a `base_plate.lug_*`.

## Fuerzas concentradas (`kernel/local.py`, AISC 360-22 §J10)

| `id` | Verificación | Norma |
|---|---|---|
| `local.flange_bending` | Flexión local del ala | §J10.1, Ec. J10-1 |
| `local.web_yielding` | Fluencia local del alma | §J10.2, Ec. J10-2/J10-3 |
| `local.web_crippling` | Aplastamiento local del alma | §J10.3, Ec. J10-4/J10-5 |
| `local.web_sidesway_buckling` | Pandeo lateral del alma bajo una fuerza de compresión, con C_r = 6,62×10⁶ MPa (3,31×10⁶ si M_r alcanza M_y) y h = d − 2k_des; no aplica si (h/t_w)/(l/b_f) > 2,3 con el ala cargada restringida al giro o > 1,7 sin restricción | §J10.4, Ec. J10-6/J10-7 |
| `local.web_compression_buckling` | Pandeo del alma por compresión | §J10.5, Ec. J10-8 |
| `local.panel_zone` | Corte en la zona de panel | §J10.6, Ec. J10-9 a J10-12 |
