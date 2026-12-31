# 7. Validación

Cada parte del cálculo se compara con ejemplos resueltos o tablas publicadas. Las pruebas están en `tests/` y corren en cada pull request, en Windows, macOS y Linux. El [manual de verificación](../verificacion/README.md) ([English](../verificacion/README.en.md)) resume la evidencia y el protocolo de comparación cruzada.

## AISC Design Guide 1 (3ª ed.)

`tests/reference/dg1/*.toml` guarda los datos y resultados de 20 ejemplos, y `tests/base_plate/test_dg1_acceptance.py` compara 369 valores publicados con una tolerancia del 1 %. Hay tolerancias mayores en algunos valores, con su motivo escrito en cada archivo, porque la guía redondea pasos intermedios.

| Ejemplo | Tema |
|---|---|
| 4.7-1, 4.7-2 | compresión axial, sin y con confinamiento del concreto |
| 4.7-3 | tracción axial (levantamiento neto) |
| 4.7-4 | corte resistido por anclajes, limitado por el borde (también `tests/base_plate/test_pedestal_concrete.py`, con la verificación completa: φV_cbg = 18,4 kip) |
| 4.7-5 | llave de corte (también `tests/base_plate/test_shear_lug.py`, con la verificación completa; la flexión local de la placa da 47,8 kip-in con φM_n = 90,0 kip-in, y el mismo momento con compresión, momento de columna o levantamiento, porque solo depende de V e; los cuatro anclajes entre las alas del W14×90 pasan la separación a la columna) |
| 4.7-6 | anclajes con tracción, corte y flexión de la barra |
| 4.7-7, 4.7-8 | bases de arriostramiento: tracción y corte; compresión, corte y fricción |
| 4.7-9 | flexión pura con placa extendida |
| 4.7-10, 4.7-11 | compresión con momento pequeño y grande |
| 4.7-12, 4.7-13 | levantamiento con momento grande y pequeño |
| 4.7-14 | flexión biaxial (también `tests/base_plate/test_biaxial.py`: interacción 0,988) |
| 4.7-15 | refuerzo de anclaje (gancho l_dh = 9,71 in; recto l_d = 17,1 in; l_e = 15,2 in) |
| 5.3-1 | base empotrada tipo I (también `tests/base_plate/test_embedded_base.py`, con la verificación completa) |
| 6.4-1 | base débil con anclajes dúctiles (sísmica) |
| B.2-1, B.2-2, B.3-1 | distribución triangular y área efectiva (Apéndice B) |

## Pedestal como columna corta (ACI 318-19)

Prueba: `tests/base_plate/test_pedestal.py`.

| Referencia | Sección | Valores comprobados |
|---|---|---|
| Reynolds y Kramer, *Interaction Diagrams for Concrete Columns*, ACI Designing Concrete Structures E702.2 (2007) | 12 × 12 in, 4 #8, f'c = 4 ksi, f_y = 60 ksi | P_n y M_n en c = 25,05, 7,06, 5,40 y 2,14 in (658,98/2,82; 281,02/99,41; 160,96/105,45; −43,73/52,38 kip, kip·ft); φP_n,max = 347,60 kip; φP_nt = −170,64 kip; φM_n = 64,62 kip·ft para φP_n = 182,67 kip y 47,14 kip·ft para −39,36 kip |
| StructurePoint, *Interaction Diagram - Circular Reinforced Concrete Column (ACI 318-14)* (2020), según Wang et al., 8.ª ed. | Ø 20 in, 8 #9 en un círculo de 14,72 in, f'c = 5 ksi | P_n y M_n en c = 17,37, 12,91, 10,28, 6,51 y 6,256 in (1 312,6/277,5; 856,3/375,2; 518,9/407,7; 37,5/330,3; 0/320,1); P_o = 1 902 kip; φP_nt = −548,6 kip |

E702.2 usa la transición de φ de ACI 318-05 (ε_t entre ε_y y 0,005); se comparan los valores nominales y los puntos con φ = 0,65 o 0,90, que coinciden con ACI 318-19. El corte del pedestal (Tabla 22.5.5.1 y §22.5.8.5.3) se comprueba contra el cálculo directo de las ecuaciones; no hay un ejemplo publicado.

## Base empotrada: soldadura, placa embebida y Tipo II

- Soldadura de las placas de cara: φR_n = 1,392 D L kip con E70 (Manual AISC, Ec. 8-2a).
- Placa embebida: misma función que los ejemplos DG1 4.7-1 y 4.7-2 (`plate.compression_design`).
- Levantamiento: funciones de arrancamiento y extracción de ACI 318-19 ya validadas con DG1 4.7-3 y 4.7-12.
- Tipo II (DG1 §5.2.2): la DG1 no tiene ejemplo resuelto de Tipo II (el 5.3-1 es de Tipo I). Se prueba que φM_HB es el de la Ec. 5-6 con b_j de la placa embebida (la misma función validada con el 5.3-1), que coincide con el Tipo I con la misma placa, que M_VB = 0 y la F_t de la Ec. 5-9 calculada a mano.

## Optimización global

`tests/base_plate/test_optimize_global.py`: el resultado cumple todas las combinaciones de cinco ejemplos, no pesa más que la placa inicial ni que el óptimo local, es reproducible y, para una disposición, no es peor que la búsqueda exhaustiva en una malla de N, B y tp.

## Steel Tube Institute (2024)

El artículo *HSS Base Plate Design for Axial Compression and Bending Moment* (M. Manor, septiembre de 2024) adapta la DG1 a columnas HSS e incluye dos ejemplos resueltos. Se comparan con `tests/base_plate/test_hss_moment.py`:

| Ejemplo | Tema | Valores comprobados |
|---|---|---|
| 1 | HSS circular 12x0.375, Pu = 500 kip, placa 18x18x1¼ in, f'c = 3 ksi | t_p,req = 1,10 in |
| 2 | HSS rectangular 16x12x½, Pu = 376 kip, Mu = 300 kip·ft, placa 24x20x1½ in, f'c = 4 ksi | Y = 9,71 in, T = 53,3 kip, t_p,compresión = 1,38 in, t_p,tracción = 0,73 in, 13,3 kip/anclaje |

El artículo no incluye un ejemplo de HSS circular con momento; por eso OpenConex rechaza ese caso en lugar de presentar una aproximación no validada.

## Manual AISC (16ª ed.)

| Tabla | Contenido | Valores | Prueba |
|---|---|---|---|
| 7-6 | grupos de pernos excéntricos, una fila | 242 + 22 de C' | `tests/kernel/test_bolt_group_manual.py` |
| 7-7, 7-8 | dos filas (gramil 3 y 5½ in) | 1 776 | `tests/kernel/test_bolt_group_manual_two_rows.py` |
| 8-3 | coeficiente C1 del electrodo | 6 | `tests/kernel/test_weld_group.py` |
| 8-4, 8-5 | soldaduras en dos líneas | 496 | `tests/kernel/test_weld_group_manual.py` |
| 8-7, 8-8, 8-9 | soldaduras en caja y en C | 1 760 | `tests/kernel/test_weld_group_manual_shapes.py` |
| 8-6, 8-10, 8-11 | soldaduras en caja y en L | 1 760 | `tests/kernel/test_weld_group_manual_angles.py` |
| 14-2 | agujeros y arandelas de placa base | todas las filas | `tests/test_bolting_and_model.py` |

La tolerancia es del 1 % (o 0,005 en valores pequeños), porque las tablas redondean a tres cifras.

## AISC Design Examples (v16.0 y v16.1)

| Ejemplo | Tema | Prueba |
|---|---|---|
| II.A-1A, Parte B | doble ángulo apernado: transferencia de corte en los agujeros (282/187 kip), fluencia (441/294) y rotura (302/201) por corte, bloque de corte (315/210), LRFD/ASD | `tests/connections/test_double_angle.py` |
| II.A-2A, Parte B | doble ángulo apernado a la viga y soldado al apoyo: agujeros (286/190 kip), fluencia (528/352) y rotura (363/242) por corte, bloque de corte (380/253), soldaduras B (318/212) y t_min = 0,238 in | `tests/connections/test_double_angle.py` |
| II.A-1B | doble ángulo con corte y tracción: pernos en el alma (182/122 kip), pernos a tracción con efecto palanca (98,1/65,4), ángulos a corte y tracción, bloques de corte (368/245, 542/362, 379/253) e interacción, y viga (192/128, 662/440, 256/171, 159/106). La interacción usa el menor bloque axial (forma U), algo más conservador que el ejemplo | `tests/connections/test_double_angle_axial.py` |
| II.A-3 | doble ángulo totalmente soldado: soldaduras A (257/171 kip) y B (260/173), fluencia (450/300) y rotura (439/293) por corte, t_w,min = 0,286 in y t_f,min = 0,190 in | `tests/connections/test_double_angle.py` |
| II.A-17A | placa simple convencional: agujeros (58,5/38,9 kip; el centro instantáneo da C = 3,556 frente a 3,54 interpolado, 0,5 %), fluencia (86,4/57,6) y rotura (58,5/39,0) por corte, bloque de corte (65,3/43,6), límites dimensionales | `tests/connections/test_single_plate.py` |
| II.A-17B | placa simple con corte y tracción axial: pernos (98,9/65,9 kip con C a 30°), fluencia y rotura por corte, tracción y flexión, pandeo lateral-torsional, interacciones (0,181 y 0,500), bloques de corte en ambas direcciones e interacción (0,241), corte del ala de la columna | `tests/connections/test_single_plate_axial.py` |
| DG24 2.ª ed., 5.1 | placa simple en la cara de HSS8×8×1/2: pernos (85,4/56,8 kip), fluencia (163/109), rotura (111/74,0), bloque (122/81,0), punzonamiento (455/303) y t_min = 0,200 in | `tests/connections/test_hss_face.py` |
| DG24 2.ª ed., 5.2 | doble ángulo con bisel acampanado a las esquinas de HSS6×6×3/8: fluencia (258/172), rotura (165/110), bloque (176/117), soldadura (150/100) y t_min = 0,246 in | `tests/connections/test_hss_face.py` |
| DG24 2.ª ed., 5.3 | placa pasante en HSS10×4×1/4: corte de la pared (203/135 y 188/126), fuerza en los filetes (113/75) y tamaño necesario (2,80/16 in). El ejemplo toma e = a en los pernos (C = 4,39); el programa, a/2 | `tests/connections/test_hss_face.py` |
| Manual Tabla 10-12a | un ángulo de 3/8 in soldado al apoyo, 2 a 12 pernos: ángulo (1 %) y soldadura de 1/4 in (1,5 %) | `tests/connections/test_hss_face.py` |
| II.A-18 | placa simple en viga con destaje superior: pernos (58,5/38,9 kip), bloque de corte de la placa (65,3/43,6) y bloque de corte de la viga destajada (88,2/58,7) | `tests/connections/test_shear_project.py` |
| II.A-4, II.A-6 (A y B), II.A-7 | viga con destaje: flexión de la sección destajada con destaje superior (374/249, 116/77,2, 150/100 kip) y en ambas alas (37,9/25,2), corte del alma, bloque de corte del alma (68,6/45,8) y S_c, Z_c de la Tabla 9-2 | `tests/connections/test_coped_beam.py` |
| II.A-9 | doble ángulo desplazado: fila de pernos compartida por dos vigas, doble cortante (35,8 kip/perno) y aplastamiento en el alma del apoyo (31,2 kip/perno) para 2R | `tests/connections/test_double_angle.py` |
| II.A-10 | conexión sesgada de doble placa doblada: pernos 7/8 in (grupo 61,4/40,9 kip con t = 5/16 in), fluencia por corte (57,5/38,3), rotura por corte (44,9/30,0 con 5/16; 53,8/35,9 con 3/8), bloque de corte (56,1/37,5), soldadura en C (C = 2,52; D_req = 3,11/16), t_w,min = 0,296 in y t_p,min = 5/16 in | `tests/connections/test_bent_plate.py` |
| II.A-6 C/D | refuerzo del destaje: placa doble 1/4 × 6,5 in (S_net = 25,5 in³, Z_net = 44,8 in³; R_n = 183/110 kip) y rigidizador 4 × 1/4 in (S_xc = 28,6 in³; R_n = 151/90,4 kip), más esbelteces y soldaduras | `tests/connections/test_cope_reinforcement.py` |
| II.A-19A | placa simple extendida con dos líneas de pernos: grupo (41,7/27,7 kip), t_max = 0,575 in, corte, bloque de corte (145/96,5), flexión y pandeo lateral-torsional (810/539 kip·in), interacción (0,200), rotura por flexión (624/416; Z_net = 12,75 in³ contra 12,8 de la Tabla 15-2) | `tests/connections/test_extended_single_plate.py` |
| II.A-19B | placa simple extendida con tracción axial (PL ¾ × 15 in, l_ev = 1½ in, l_eh = 2 in, l_eh de la viga 2 in): grupo (112/74,8 kip con la Tabla 7-7 a 30°; el ICR a 38,7° da 120), fluencia (339/226) y rotura (199/133) por corte, fluencia (509/338) y rotura (332/221) por tracción, flexión (1 900/1 260 kip·in) y rotura por flexión (1 260/840), bloques de corte (237/158 y 369/246 kip), interacciones (0,246, 0,592 y 0,127), t_max = 0,971 in y corte del alma de la columna (386/258). Comentarios: compresión de la placa con K = 1,2 (410/272 kip). Hasta 0.5.15 el ejemplo y la prueba usaban una geometría distinta (placa de 14½ in, l_ev = 1¼ in, l_eh = 1¾ in) y valores que no son los publicados | `tests/connections/test_extended_single_plate_axial.py` |
| II.A-1B, II.A-17B | corte del alma de la viga W18×50 sin destaje: 192/128 kip (`shear_connection.beam_shear_yielding`) | `tests/connections/test_beam_web_shear.py` |
| II.A-11A, Parte B | placa de extremo de corte: agujeros (96,4/64,1 kip), fluencia (128/85,3) y rotura (86,3/57,5) por corte, bloque de corte (93,8/62,5), soldaduras (67,9/45,3) y t_w,min = 0,286 in | `tests/connections/test_end_plate.py` |
| II.A-12A | asiento no rigidizado apernado: longitud de apoyo por fluencia (0,309/0,307 in) y aplastamiento local (negativo, gobierna k_des = 1,03 in), fluencia por corte del ala A36 (108/72 kip) y flexión del ala con l_b = 1 1/16 in (90,0/59,9, Tabla 10-5); el programa usa k_des por defecto (95,5/63,6) y admite el valor tabulado; 4 pernos, 71,6/47,7 kip; ángulo superior estándar L4×4×1/4 con dos pernos por ala | `tests/connections/test_seated.py`, `tests/connections/test_shear_project.py` |
| II.A-13, II.A-16 | asiento soldado: soldaduras (66,7/44,5 y 53,4/35,6 kip, Tabla 10-6); ángulo superior soldado con filete de 3/16 in | `tests/connections/test_seated.py` |
| II.A-14, II.A-15 | asiento rigidizado: W_min por aplastamiento (6,93/6,96 in) y fluencia (3,59/3,61 in), soldaduras (139/93,0 kip, Tabla 10-8), espesor del rigidizador (0,469 in) y del apoyo (0,238 in; 0,476 in con asientos a ambos lados, que no cumple); placa de asiento PL 3/8×7×8 con aplastamiento sobre el rigidizador (295/197 kip) y soldadura de longitud mínima 0,2 l = 3 in | `tests/connections/test_stiffened_seat.py` |
| Manual 16.ª ed., Tabla 10-7 | asiento rigidizado apernado: aplastamiento de las alas salientes para W = 3 1/2, 4 y 5 in y t = 5/16 a 3/4 in, y corte de pernos de dos filas de 3 a 7 pernos (3/4 in Grupo 120-N, 7/8 in Grupo 120-X, 1 in Grupo 150-N), LRFD y ASD, dentro del 0,6 %; desgarre del perno superior y tracción con excentricidad en un alma, con cálculo propio | `tests/connections/test_bolted_stiffened_seat.py` |
| II.B-1 | placas de ala apernadas: rotura de la viga (318/211 kip·ft), placa del alma (pernos 71,2/47,5, fluencia 101/67,3, rotura 65,9/43,9, bloque 82,2/54,9, soldadura 100/66,8, ala de la columna 410/273), pernos de ala (194/130), placa a tracción (237/157 y 183/122), bloques de corte (300/200 y 294/197), soldadura a la columna (D_min = 5,51), compresión (237/157) y columna (171/114, 186/124, 233/155 kip) | `tests/moment/test_fr_moment.py` |
| II.B-2 | placas de ala soldadas: tracción (270/180), soldadura superior a la viga (169/113, Ec. J2-6), t_min = 0,238 in, soldaduras a la columna (D_min = 6,39 y 4,38), compresión (295/196), soldadura inferior (l_min = 12,1 in) y rotura del ala de la viga (419/279 kip) | `tests/moment/test_fr_moment.py` |
| II.B-3 | alas soldadas con penetración completa: solo la placa del alma y la columna (el ejemplo no da valores propios) | `tests/moment/test_fr_moment.py` |

## AISC Design Guide 16 (2002, revisión 2016)

`tests/moment/test_end_plate_dg16.py` comprueba los nueve ejemplos de placas de extremo de momento (capítulos 3 y 4), con la placa y los pernos del procedimiento de diseño 1 (placa gruesa) y del 2 (placa delgada), contra la resistencia φM_n que da la Guía con el diagrama del Apéndice B (LRFD): Y, la clasificación gruesa/delgada y φM_n con tolerancia del 1 %; además φM_q, Q_max,i y Q_max,o del perno de prueba del procedimiento 2 y la carga axial del ejemplo 4.2.3 (16,9 kip de tracción suman 200 k-in).

| Ejemplo | Configuración | φM_n (procedimientos 1 / 2, k-in) |
|---|---|---|
| 3.2.1 | enrasada de dos pernos | 673 / 693 |
| 3.2.2 | enrasada de cuatro pernos | 783 / 643 |
| 3.2.3 | enrasada de cuatro pernos, rigidizador entre filas | 1045 / 1069 |
| 3.2.4 | enrasada de cuatro pernos, rigidizador bajo las filas | 1045 / (ver hallazgos) |
| 4.2.1 | extendida 4E | 1987 / 2108 |
| 4.2.2 | extendida 4ES | 1987 / 1824 |
| 4.2.3 | extendida multifila 1/2, con tracción axial | (ver hallazgos) / 2431 |
| 4.2.4 | extendida multifila 1/3 | 5460 / 5415 |
| 4.2.5 | extendida multifila 1/3 rigidizada | 5460 / 4935 |

Diferencias de redondeo de la Guía: en 4.2.2 redondea a_i = 0,375 a 0,38 in (Q_max 1 % menor, φM_q 1824 frente a 1809 k-in) y en 4.2.4 usa d_3 = 28,6875 in en lugar de h_3 = 28,875 in en Y (380,3 frente a 381,1 in).

## AISC Design Guide 4 (2ª ed., 2004)

`tests/moment/test_end_plate_dg4.py` compara los ejemplos del capítulo 4 (viga W21×55 a columna W14×109, LRFD):

| Ejemplo | Valores comprobados |
|---|---|
| 4E A (sísmico, 1¼ in A490) | Y_c = 170,1 in, t_fc,req = 1,10 in; con placas de continuidad de ½ in, Y_c = 309,1 in y 0,82 in; ala sin rigidizar 279 kip, fluencia del alma 326 kip (N = 1,15 in), pandeo 330 kip, aplastamiento 284 kip; pernos de compresión en la placa 508 kip con el agujero de la Guía |
| 4E B (viento, 1 in A325, filete de ⅜ in) | t_fc,req = 0,790 in, aplastamiento del alma 275 kip (N = 0,787 in) |
| 8ES (1 in A325) | Y_p = 277,6 in, M_np = 11 470 k-in, Y_c = 224,6 in y t_fc,req = 0,97 in; rigidizada, 377,7 in y 0,75 in; ala 369 kip, fluencia 306 kip, pandeo 330 kip, aplastamiento 284 kip |

Diferencias documentadas:

- Los agujeros son los de AISC 360-22 Tabla J3.3 (1⅜ in para pernos de 1¼ in y 1⅛ in para 1 in); la Guía usa 1 5/16 y 1 1/16 in. En 4E A el desgarro de los pernos exteriores da 91,4 kip en lugar de 94,5 kip (503 frente a 508 kip en total); la prueba también comprueba los 94,5 kip con el agujero de la Guía.
- La Guía toma el desgarro hacia el borde de la placa en los pernos exteriores de 4E A, pero no en 4E B ni en 8ES (411 y 807 kip). OpenConex lo considera siempre, porque el corte puede cambiar de sentido: 314 y 646 kip.
- En 4E B la Guía usa N = t_fb = 0,522 in para la fluencia del alma (289 kip) y N = 0,787 in para el aplastamiento; OpenConex usa 0,787 in en ambos (296 kip).
- La fuerza de las placas de continuidad (Ec. 3.32) se calcula con las resistencias de los pasos 15 a 18: 396 − 279 = 117 kip en 4E A y 399 − 284 = 115 kip en 8ES. La Guía resta valores que no coinciden con esos pasos (268 kip) y publica 128 y 131 kip.
- El ejemplo 8ES escribe h_2 = 22,24 in en Y_c rigidizado, en lugar de 22,29 in.
- La fluencia por corte de la extensión usa φ = 1,0 (AISC 360-22 §J4.2) en lugar del 0,9 de la Guía (LRFD 1999).

## AISC Design Guide 13 (1999, rev. 2003)

`tests/moment/test_column_stiffening_dg13.py` reproduce el Ejemplo 6-3: viga W18×50 con alas soldadas a una columna W14×53 (F_y = 50 ksi), M_u = 250 ft-kips, P_u = 300 kips, rigidizadores de altura parcial PL ⅜ × 3 × 6½ in de acero A36 con recorte de ¾ in (LRFD).

| Solución | Valores comprobados |
|---|---|
| A (doble placa de ⅝ in con filete de ¼ in, filetes de ¼ in al alma) | R_ust = 49 kips, A_st,mín = 1,51 in², b_s,mín = 2,31 in, t_s,mín = 0,285 in, l_mín = 6,30 in; largos mínimos por corte del rigidizador (4,11 in), soldadura al alma (2,95 in) y corte del alma (1,23 in sin recorte); soldadura a las alas w_mín = 0,182 in; doble placa: t_mín = 0,181 in por pandeo, V_udp = 33 kips, t_eff = 0,122 in y w_mín = 0,172 in |
| B (doble placa de ¼ in con CJP, filetes de 3/16 in al alma) | largos mínimos por corte de la doble placa (3,27 in) y de la soldadura al alma (3,68 in) |
| Ejemplo 6-1 (columna sin rigidizar) | φR_v = 139 kips, φR_n = 123 kips por flexión del ala |

Diferencias documentadas: la base de perfiles de la 16ª ed. da d = 13,9 in para la W14×53 (13,92 in en la Guía), P_uf = 172,2 kips (la Guía redondea R_ust a 49 kips), y en la Solución A la Guía escribe l_mín = 1,23 in para el corte del alma sin sumar el recorte de ¾ in (1,98 in con él), que la Solución B sí suma.

## AISC 358-22 (opción sísmica)

**Cotejo con la norma (noviembre de 2026).** Los límites de precalificación, los factores y las ecuaciones se compararon con el texto de AISC 358-22 (Caps. 2, 5, 6, 7 y 8) y de AISC 341-22 (Tablas A3.2 y D1.1b, §E2 y §E3). El cotejo corrigió:

- WUF-W: C_pr = 1,4 (§8.6), que el programa tomaba de la Ec. 2.4-2.
- RBS: viga hasta W44, 408 lb/ft y t_bf de 2-1/8 in; columna hasta W40 (§5.3).
- BFP: la verificación del diámetro máximo era una fórmula sin respaldo en la norma. La reemplazan la rotura de la sección neta del ala, R_t F_u Z_b,net ≥ R_y F_y Z_b (Ec. 7.5-1), y el límite de 1-1/8 in (§7.4.4). Se agregaron la columna W14 sin losa estructural (§7.3.2) y las reglas de material de placas y pernos (§7.4). Después se agregó la soldadura de las placas de ala a la columna, que debe ser de penetración completa (§7.4.2): el programa aceptaba filetes.
- Placas de extremo (Tabla 6.1): d máximo de la 4E de 24 in (no 55) y d mínimo de la 8ES de 18 in (no 18,5). b_p ≤ b_bf + 1 in en la fluencia por corte de la extensión (Ec. 6.7-7). Aplastamiento y desgarro en todos los pernos de compresión (Ec. 6.7-12).
- V_gravedad con 0,15S, y V_u = V_h + w_u S_h para el corte de la viga (§2.4.4, §2.5).
- Tabla A3.2: valores separados para perfiles y para placas. Se quitaron los aceros que la tabla no lista (A572 Gr. 42 en perfiles; A529, A913 y A992 en placas) y se agregó A709 Gr. 50W.
- Tabla D1.1b: alas 0,30 y 0,38 √(E/R_yF_y); almas de pórticos de momento 2,5 y 5,4 √(E/R_yF_y)(1 − C_a)^2,3, con C_a = P_r/(R_yF_yA_g).
- Zona de panel solo en SMF, con φ_v = 1,00 (§E3.6e.1); espesor por la Ec. E3-6 y doble placa de al menos 1/4 in.
- Placas de continuidad (§E3.6f): t_lim = b_bf/6 (la expresión 0,4√(1,8…) no está en AISC 341-22), P_f = 0,85M_f/d* con alma soldada, espesor 0,50/0,75 t_bf, ancho hasta los bordes del ala y b/t ≤ 0,56√(E/R_yF_y).
- Números de ecuación y de paso según la edición 2022 (§5.7, §6.7, §7.5, §8.6).

Coinciden con la norma: la fórmula de C_pr, φ_d y φ_n, los rangos de a, b y c, Z_RBS, S_h, M_pe, la rotura de pernos y la fluencia de la placa de extremo, las verificaciones de la extensión 4E, del rigidizador y de los pernos de compresión, el ala de la columna (Ec. 6.7-13), r_n, n, F_pr, la fluencia, la rotura, el bloque de corte y el pandeo de las placas de BFP, y los límites de viga de BFP y WUF-W.

**Pruebas.** `tests/moment/test_seismic_aisc358.py` compara las cinco conexiones (`examples/moment_seismic_*.ocnx`) con cálculos a mano independientes en kip e in, a partir de las dimensiones de la base de perfiles. Compara M_pr, V_h, V_u, M_f, Z_RBS, M_pe, φ_vV_n, la relación columna-viga, el espesor de la zona de panel, t_lim y el tamaño de las placas de continuidad. En WUF-W compara C_pr = 1,4, la placa simple, P_f = 0,85M_f/d* y φ_v = 1,00; en BFP, Z_b,net, el diámetro máximo, los pernos y la fluencia y rotura de las placas. En la 4E compara M_np, el Y_p de la DG16 Tabla 4-2, la extensión con b_p ≤ b_bf + 1 in y los pernos de compresión. También compara el rigidizador de la 8ES, los límites de esbeltez de la Tabla D1.1b y la Tabla A3.2.

**Ejemplos publicados (noviembre de 2026).** `tests/moment/test_seismic_manual.py` calcula cinco ejemplos resueltos transcritos como proyectos en `tests/reference/aisc358/` y compara los valores publicados (kip e in, con el redondeo de cada ejemplo) dentro del 0,5 % salvo donde se indica:

| Ejemplo | Conexión | Valores comparados |
|---|---|---|
| Seismic Design Manual 3.ª ed., 4.3.6 | RBS, W24X76 en W14X176, dos vigas | M_f 9720, M_pe 11 000, V_u 73,7, φV_n 315; flexión local del ala 483, fluencia del alma 424, aplastamiento 668; placas de continuidad b ≥ 4,08 y t ≥ 0,510 in; zona de panel R_u 691 con V_c 125 y doble placa de 1/2 in; t_mín 0,390 in; ΣM*_pc 34 100 y ΣM*_be 19 800 (1 %) |
| Seismic Design Manual 3.ª ed., 4.3.7 | BFP, W24X76 en W14X176, PL 1-1/2 × 9, 14 pernos de 7/8 in | F_pr 591 (1,5 %), pernos 636, fluencia 675, rotura 614 y pandeo 608 de la placa, V_u 102 (1,5 %); ala y alma de la columna 483, 458 y 719; placas de continuidad; ΣM*_pc 34 100 y ΣM*_be 30 600 (1 %) |
| Design Guide 39, 6.3-1 | 4E (BUEEP), perfiles armados (viga 20 × 6, columna 20 × 8), un lado, en el tope de la columna | M_f 6250, V_u 40,9, φV_n 203; esbeltez del ala 6,89 y L_c/d 29,0; límites de la Tabla 6.1; φM_np, Y_p 138; corte de la extensión: fluencia 210 y rotura 167; pernos de compresión 192; t_cf,req 0,952 (Y_c 153); alma de la columna: fluencia 169 y aplastamiento 294 (con una sola w, ver abajo); zona de panel φR_n 336, t_mín 0,411 in; soldadura de las placas de continuidad al alma 276 |
| Design Guide 39, 6.3-2 | 4ES, W24X62 en W14X159, un lado | M_f 10 400 (1 %), φM_np, Y_p 223 con b_p,ef = 8,04 in, rigidizador, φV_n 306, pernos de compresión 301; t_cf,req 1,08 (1 %), φ_dR_n 610; zona de panel φR_n 419; ΣM*_pc 27 500 y ΣM*_be 11 000; t_cw,req 0,390 |
| Design Guide 39, 6.3-3 | 8ES, W36X150 en W18X258, un lado | M_f 39 600, φM_np, Y_p 528, rigidizador (h_st/t_s = 12), φV_n 673, pernos 725; límites de la Tabla 6.1 y L_c/d = 12,8; t_cf,req 1,54, φ_dR_n 2800, aplastamiento del alma 1960 (1,5 %); zona de panel φR_n 982; ΣM*_pc 57 100 y ΣM*_be 41 800; t_cw,req 0,566 |

La comparación corrigió:

- Y_p de la placa de extremo: el programa usaba las tablas de la DG16 y la DG4 (h hasta la cara del ala en compresión y, en la 4ES con d_e ≤ s, h_1/2s). Ahora usa las Tablas 6.2 a 6.4 de AISC 358-22, con h al centro del ala, 1/(2d_e) en el caso 1 y los coeficientes de cada caso de la 8ES, y con b_p,ef = mín(b_p, b_bf + 1 in) también en Y_p y en la rotura por corte de la extensión. Con la placa de 9 in de 6.3-2 el valor anterior era mayor que el publicado (del lado inseguro).
- φ_v = 1,00 solo en perfiles laminados (§G2.1(a)); las secciones armadas toman 0,90, como en el Ejemplo 6.3-1.
- Zona de panel: se resta el corte de la columna `column_shear` (Comentario de AISC 341-22, Ec. C-E3-11) y, con dos vigas, se suma M_f de una viga con M_f,mín de la otra (la gravedad reduce su corte), como en el Ejemplo 4.3.6.
- Relación columna-viga: con dos vigas, V_h + V_h,mín; con `column_height_above` y `column_height_below`, M*_pc proyectado al eje de la viga.
- Alma de la columna cerca de su extremo (diciembre de 2026, con 6.3-1): en la opción sísmica, C_t reducía también el término 2t_p de la fluencia (151,6 kip; la Ec. 6.7-17 da 176,6), y la casilla `column_near_end` aplicaba a la vez los límites d_c y d_c/2, así que un ala a 19,5 in del tope con d_c = 20 in tomaba la mitad del aplastamiento (148,9 kip; ahora 297,8). El campo `column_end_distance` da a cada estado límite su propio límite. Los dos valores anteriores estaban del lado de la seguridad. Sin placa de extremo sísmica se mantiene la Ec. 3.24 de la DG4, que reduce también 2t_p.
- Columna de las placas de extremo: φ_d = 1,00 en la resistencia del ala sin rigidizar (Ec. 6.7-15) y l_b con 2t_p en el aplastamiento del alma (Ec. 6.7-18).

Diferencias que se mantienen (cada prueba las indica):

- Los ejemplos del Manual siguen AISC 358-16 y 341-16: comparan los estados límite locales con P_f = M_f/d* (419 kip en 4.3.6) y no con 0,85M_f/d* (§E3.6f.1(a), 2022), y en la zona de panel de BFP proyectan R_yF_yZ_e (782 kip) en lugar de M_f (994 kip con la Ec. C-E3-11 y d + t_p de §7.5, paso 17). En BFP el Manual calcula V_h con w_u L_cf/2 (M_f 15 000 frente a 14 870).
- El bloque de corte de BFP usa F_y y F_u (AISC 360 §J4.3); el Manual usa R_y F_y y R_t F_u del ala de la viga (909 kip).
- La DG39 resta P_ub/2 en la zona de panel (Fig. 3.15(b)); el programa no lo resta (17,5, 14 y 20 kip más de demanda en 6.3-1, 6.3-2 y 6.3-3).
- La DG39 toma l_b = t_bf + w + 2t_p; la Ec. 6.7-17 dice t_bf + 2w + 2t_p, que es lo que usa el programa (529 frente a 517 kip en 6.3-2; en 6.3-1, 176,6 frente a 169 kip en fluencia y 297,8 frente a 294 en aplastamiento). Con un solo filete de refuerzo por ala, la lectura de la guía es más conservadora.
- L_st = h_st/tan 30° (6,28 in en 6.3-2); la DG39 usa el largo detallado de 6,5 in (M_f 10 340 frente a 10 400).
- El aplastamiento de los pernos de compresión incluye el desgarro hacia el borde de la extensión; la DG39 verifica solo el aplastamiento en la placa (543 frente a 788 kip en 6.3-2; 377 frente a 562 en 6.3-1).
- En 6.3-1 el diámetro del perno y el espesor de la placa requeridos son 1,00 in por redondeo; sin redondear, el programa da relaciones de 1,003 y 1,006, y marca los dos como «no cumple».
- En 6.3-1 la guía compara la fuerza de las placas de continuidad (152 kip) con el área bruta (169 kip); el programa descuenta el recorte de esquina (DG13, 135 kip), y con sus 144 kip de demanda no cumple.
- En 6.3-1 la guía incluye la axial de la viga en el límite de esbeltez del alma (C_a = 0,049; 51,2). El programa no recibe esa axial y toma C_a = 0 (57,4), **del lado inseguro** si la viga tiene axial importante.
- En 6.3-1 la guía exime la relación columna-viga (un piso, P_uc/P_y < 0,3), así que no valida esa verificación, y acepta la placa de tope por inspección; el programa no la verifica. R_y = 1,1 se da en el proyecto porque la Tabla A3.2 no lista A529 en placas.
- WUF-W no tiene ejemplo en estas fuentes.

## Conexiones al alma de la columna

La DG13 (Apéndice D) da reglas de detalle y el modelo de fuerzas, pero no un ejemplo resuelto. `tests/moment/test_column_web.py` comprueba los espesores mínimos (t_f + 1/4 in y t_f + 3/8 in) y la prolongación de 3/4 in de la guía, y las resistencias (fluencia de la placa, soldaduras a las alas y rotura del alma en la placa simple) contra cálculos manuales con AISC 360-22. En la matriz figuran como parciales. El ejemplo `examples/angle_splice_2l_chord.ocnx` lleva al proyecto ese mismo empalme de cordón (con 384 kN LRFD en lugar de 421 kN).

## Empalmes (F7)

No hay todavía un ejemplo publicado de empalme apernado de viga o de columna en el proyecto. `docs/verificacion/calculos/empalmes.py` recalcula, sin importar `openconex`, los estados límite principales de los dos ejemplos (`examples/splice_beam_bolted.ocnx` con V = 60 kip, M = 300 kip·ft y P = −20 kip; `examples/splice_column_fillers.ocnx` con P = 200 kip, M = 150 kip·ft y V_weak = 20 kip, LRFD), y `tests/splice/test_splice.py` compara el programa con ese cálculo dentro del 0,5 %: pernos de ala (con desgarro hacia los extremos y el factor de rellenos de §J5.2), fluencia y rotura de las cubreplacas (A_e ≤ 0,85 A_g), compresión, bloque de corte del ala, §F13.1, corte, bloque y flexión de las cubreplacas del alma y aplastamiento de extremos fresados. El grupo excéntrico de pernos del alma usa el centro instantáneo ya validado contra las Tablas 7-6 a 7-8. En la matriz figuran como parciales hasta compararlos con un ejemplo publicado o con otro programa.

Los empalmes soldados (`connections/splice/welded.py`) se comparan con el mismo cálculo independiente sobre los mismos perfiles (`tests/splice/test_welded.py`): viga CJP (metal base de alas y alma, agujeros de acceso), viga con cubreplacas de ala soldadas (Ec. J2-6, metal base, fluencia y rotura de la cubreplaca), columna PJP con M_weak (soldadura y metal base de las alas, alma) y columna soldada en taller a la inferior y apernada a la superior con V_weak y M_weak (método elástico en los pernos, soldaduras y metal base). Las gargantas mínimas de PJP (Tabla J2.3), los tamaños mínimos de filete (Tabla J2.4) y U de la Tabla D3.1, caso 4, se comparan con los valores de las tablas.

Los empalmes de angulares (`connections/splice/angle.py`) no tienen ejemplo publicado del empalme completo. `tests/splice/test_angle.py` los compara con un cálculo manual del empalme de la cuerda inferior de una armadura real (datos genéricos: 2L6×6×3/8 A36 con 3 in entre espaldas, cubreplacas de 5/8 in en cada ala de cada angular, 28 pernos A325-N de 5/8 in, N = 421 kN LRFD): reparto entre alas según sus áreas, grupos de pernos (corte, desgarro hacia el extremo del tramo), fluencia y rotura del 2L, bloque de corte del ala y rotura de las cubreplacas. El mismo detalle estaba calculado con un modelo de elementos finitos de un programa comercial: OpenConex da 34,9 kN por perno en el ala vertical frente a 34,8 kN del programa, y 63,5 % de la resistencia a corte del perno frente a 63,1 %; el aplastamiento (108,9 kN) y el desgarro (73,0 kN) por perno coinciden. U y la rotura del angular conectado por un ala se validan con el AISC Design Example D.2 (L4×4×1/2, U = 0,869, φP_n = 122 y 125 kip). El resto (2L-2 a doble corte con rellenos, ángulos de empalme interiores, la cubreplaca excéntrica con §H1, compresión, ASD y detallado) se comprueba con cálculos a mano y por comportamiento. En la matriz figuran como parciales.

Los empalmes de HSS (`connections/splice/hss.py`) se validan con la AISC Design Guide 24, 2.ª ed. (`tests/splice/test_hss.py` y `tests/kernel/test_hss_flange.py`, solo datos numéricos): ejemplo 7.3 (brida circular, HSS6.625×0.375, seis pernos de 7/8 in Grupo 120, P_u = 150 kips: t_p ≥ 0,610 in, n ≥ 5,58 en LRFD y 5,57 en ASD, soldadura ≥ 0,446 in para desarrollar la pared; OpenConex reproduce las tres al 1 %, la diferencia viene del redondeo de k_1 y k_3 en la guía), ejemplo 7.4 (brida cuadrada con pernos en cuatro lados, HSS6×6×3/8, ocho pernos de 3/4 in: p = 4,18 in, p_max = 7,36 in, t_c = 0,742 in, t ≥ 0,458 in, α' = 0,932 y soldadura ≥ 0,307 in con L_w = 2(B + H)) y ejemplo 7.2 (HSS6.000×0.250 ranurado con cartela de 3/8 × 7 in: fluencia 190 kips, rotura 152 kips con U = 0,811, fluencia de la placa 119 kips y soldaduras 101 kips). Las propiedades de sección se comparan con la Tabla 1-12 del Manual (HSS6×6×3/8: A, I, S, Z y C al 1 %) y la tracción de pernos en dos ejes con la solución de un eje de `kernel/bolt_normal.py` y con el equilibrio. La brida con pernos en dos lados, la soldadura directa, la placa intermedia, la placa pasante en cruz, la torsión y las bridas con momento no tienen ejemplo publicado: se comprueban por comportamiento y con cálculos a mano; en la matriz figuran como parciales. Los ejemplos `hss_splice_round_flange`, `hss_splice_four_sides` y `hss_splice_through_plate` llevan al proyecto los datos de los ejemplos 7.3, 7.4 y 7.2, y `tests/splice/test_hss_project.py` comprueba que el proyecto de la brida circular da n ≥ 5,58 como la guía.

## Arriostres en la unión viga-columna (F10)

Contra AISC Design Guide 29 (`tests/bracing/`, solo datos numéricos, en kip e in):

| Ejemplo | Qué se compara | Tolerancia |
|---|---|---|
| 5.1 (ala, caso general, P = 840) | V_c 302, H_c 176, V_b 269, H_b 440; unión de la viga 319 y 276 con la transferencia de 100; soldadura 6,20/16 in (LRFD y ASD); interacción 0,0829 en el borde de la cartela; alma de la viga 897/598 y 766/511; 2L8×6×1: fluencia 849, rotura 879, pernos 856, bloque de corte de los ángulos 938 y de la cartela 855, Whitmore 23,8 in | 0,5 % a 1,5 % |
| 5.2 (caso especial 1) | Momentos de la viga (998) y de la columna (801) con η = 0,384 | 1 % |
| 5.3 (caso especial 2) | V_c 404, V_b 167, M_b 1790, unión de la viga 217 | 1 % |
| 5.4 (caso especial 3) | H_b 86,3, V_b 50,5, M_b 123, momento 308 y corte 80,5 en la unión de la viga | 2 % |
| 5.5 (alma de la columna) | V_b 124, V_c 38,3, unión de la viga 184 y 37,5; líneas de fluencia del alma 307/204 | 2 % |
| 5.6 (caso especial 1 en el alma) | V_c 162, V_b 0, momento de la viga 2010 | 1 % |
| 5.7 (caso especial 2 en el alma) | V_c 93, V_b 69, M_b 782; soldadura 2,81/16 in; alma de la viga 504 y 322 | 1 % |

Los ejemplos usan una placa de extremo o ángulos soldados a la cartela en la unión a la columna; aquí se comparan las fuerzas y los estados límite comunes, y las uniones empernadas usan las conexiones de corte ya validadas con los Design Examples. Diferencias: la Guía suma al ancho de Whitmore la parte que cae en el alma de la viga, y OpenConex solo cuenta la que queda dentro de la cartela; el pandeo usa K = 0,65 en vez del 0,50 de la Guía. El extremo de un HSS ranurado, las placas de refuerzo, el detallado y la geometría se comprueban con cálculos a mano, y el equilibrio de la cartela y del nudo, en todos los casos. La compresión del doble ángulo usa el modelo de la placa simple (II.A-19B) y se comprueba a mano.

Cartela empernada a la viga y HSS con placa empernada (`tests/bracing/test_bolted.py`), con cálculos a mano: equilibrio con la holgura bajo la cartela, el ángulo doble contra la conexión de corte ya validada, la fuerza del perno extremo con M_b, la rotura de la cartela, y de la placa, la fluencia, la rotura, el bloque de corte y la compresión excéntrica. No hay un ejemplo publicado con números para esta última: sigue el procedimiento descrito en la Tech Note TN003 del Australian Steel Institute, con la interacción de §H1.1 y la amplificación de segundo orden, que TN003 no pide.

Arriostre de perfil W (`tests/bracing/test_wbrace.py`), contra la DG29, ejemplo 5.5 (W12×58, dos WT5×16,5, cartela de 1/2 in A36, diez pernos A325-N de 1 in por lado, P = 270/180, LRFD/ASD), en kip: fluencia 765/509 y rotura 707/471 del arriostre, bloque de corte 373/249 y pernos 378/252 en el alma, bloque de corte 304/203 y pernos 455/304 en la cartela, fluencia 437/290 y rotura 350/233 de las T, Whitmore 18,9 in y 306 y longitud de pandeo 8,5 in; tolerancia 0,7 %. La Guía usa los agujeros de AISC 360-10 (1 1/16 in para pernos de 1 in) y la prueba los fija; con los de 360-22 (1 1/8 in) el programa da hasta un 4 % menos. Diferencia: en el bloque de corte de las T la Guía cuenta el espesor de las dos T en el área de tracción de cada una y obtiene 584; el programa da 505 con una sola. La unión por las alas, las placas de alma, los rellenos y las piezas soldadas no tienen un ejemplo publicado completo: se comprueban con cálculos a mano.

Diseño sísmico (`tests/bracing/test_seismic.py`), con cálculos a mano: resistencias esperadas de un HSS5×5×3/8, fuerzas de los dos análisis y del límite de OCBF con la transferencia constante, relaciones ancho-espesor, sección neta con y sin placas, esbeltez, holguras lineal y elíptica (esta contra el radio polar de la elipse de semiejes a − 8t y b − 8t de Lehman et al.), holgura de giro y unión de la viga. La soldadura de la cartela se compara con la relación w/t = 0,74 para acero de 50 ksi de la nota de AISC 341-22 §F2.6c.4.

Arriostres de perfil W en OCBF y SCBF (`tests/bracing/test_seismic_wbrace.py`), con cálculos a mano: resistencias esperadas de un W12×96 con el pandeo sobre su eje débil, relaciones ancho-espesor de cinco perfiles contra los límites de la Tabla D1.1a, área neta efectiva de la unión soldada y de la empernada con placas, soldaduras de esas placas, bloque de corte con R_y F_y y R_t F_u, y zona libre. No se halló un ejemplo publicado con números.

Contra ejemplos publicados de OCBF y SCBF (`tests/bracing/test_seismic_examples.py`, solo datos numéricos, en kip e in; el Manual usa AISC 341-16 y 360-16, con F_y = 46 ksi en los HSS redondos de A500 Gr. C, y la Guía, AISC 341-10):

| Ejemplo | Qué se compara | Tolerancia |
|---|---|---|
| Seismic Design Manual 3.ª ed., 5.2.4 (OCBF) | V_c 14,3, H_c 19,5, H_b 18,2, V_b 23,4 y M_b 41,0 con e_c en la línea de pernos; soldadura 0,823/16 in; alma de la viga 265 y 131 (LRFD y ASD) | 1 % |
| Seismic Design Manual, 5.3.9 (SCBF, 2t, dos arriostres) | Resistencias esperadas 560/449/135 y 616/524/157, F_cre 42,1 y 44,6; las dos combinaciones de signos; sección neta 9,49 y 8,08 in²; longitudes de solape 9,00 y 9,90 por la pared y 25,1 y 27,7 por la soldadura; bloque de corte 1130 y 1220; longitud de pandeo 17,3 y 18,4, y pandeo 735 y 778 con el ancho del ejemplo; línea de restricción a 32,3 y 33,4; soldadura de ductilidad 8,89/16 in; almas de la viga y de la columna; fuerzas en los bordes con los centroides del ejemplo | 0,5 % a 1 % |
| Seismic Design Manual, 5.3.7 y 5.3.9 (barras de refuerzo de HSS redondos) | Área neta con dos barras cuadradas de 1 1/4 y 1 1/2 in: 11,2 y 14,0 in²; U 0,900 y 0,894; A_e 10,1 y 12,5 in²; fuerza por barra 85,8/57,2 y 124/82,5; largo de filete 6,16 y 11,1 con la garganta del ejemplo | 0,3 % a 1,2 % |
| Seismic Design Manual, 5.3.10 (SCBF, 8t) | Extremo del arriostre a 8 t = 4,0 in de la elipse (0,2 in); ancho de Whitmore 36,9; longitud de pandeo 16,5 y pandeo 589/391 con ese ancho; bloque de corte 750/500; almas 1150, 1370, 1010 y 689 | 0,6 % a 1,2 % |
| DG29, 6.1a (SCBF) | Resistencias esperadas 1060/783 y 704/522, F_cre 41,9; λ 10,8 y λ_hd 13,8; área neta 15,1 y 25,1 y efectiva 12,7 y 20,7 in²; soldadura del arriostre 10,0/16 in; bloque de corte 1250/830; Whitmore 1350/895; pandeo 1060/703; línea de restricción a 41,0 y zona libre 2,0; placas de refuerzo para 275; alma de la viga 1210 y 1210; fuerzas en los bordes con β = β̄ | 0,5 % a 1,5 % |

La comparación cambió un punto del motor: el pandeo de la cartela de un SCBF usaba el promedio de las tres longitudes de Thornton y daba entre 14 % y 31 % más resistencia que los ejemplos, que toman la longitud sobre el eje del arriostre. Ahora se usa la del eje si es mayor. Diferencias que quedan:

- Con la cartela soldada a los dos bordes, el programa reparte el momento con las excentricidades mínimas; 5.3.9 lo deja en la columna, 6.1a en la viga y 5.3.10 usa el método de fuerzas paralelas, por lo que ahí no se comparan las fuerzas de los bordes.
- 5.3.9 abre la sección de Whitmore 20° y el programa 30° dentro de la cartela: el ancho sale hasta 9 % mayor. En 5.3.10 el programa descuenta la parte que cae fuera de la cartela.
- La soldadura larga (l > 100 w) se reduce con β (§J2.2b(d)); el Manual no lo hace en 5.3.9.
- La cartela se suelda siempre para 0,6 R_y F_y t_g; no está la excepción de §F2.6c.4, con la que 5.3.9 baja de 9/16 a 7/16 in.
- En las barras de refuerzo de los HSS redondos el Manual toma la garganta 0,707 w y desprecia la separación con el tubo; el programa descuenta la separación mayor que 1/16 in y el ángulo que abre la pared curva. Los filetes salen 11 % más largos con las barras de 1 1/4 in y 60 % más largos con las de 1 1/2 in, cuya separación (0,076 in por geometría, 0,037 en el Manual) pasa de ese límite.
- No se comparan el giro de 0,025 rad ni la placa de alma con alas CJP; el empalme articulado de la viga queda fuera del alcance.

## Arriostres en chevron (F10)

`tests/bracing/test_chevron.py`, solo datos numéricos, en kip e in:

| Ejemplo | Qué se compara | Tolerancia |
|---|---|---|
| DG29, 5.9 (V invertida, W27×114, ±289) | V 408, N 0 y M 5560 en la viga; V' 30,3 en el centro; soldadura 2,98/16 in; bloque de corte 698; Whitmore 21,9 in. Con los dos arriostres en compresión, N 408, N' 204, M' 1350 y borde libre 37,3 contra 30,2 ksi con 3/4 in (no cumple) y 32,0 contra 34,5 con 7/8 in | 0,5 % a 2 % |
| Seismic Design Manual 3.ª ed., 5.3.4 y 5.3.7 (X de dos pisos, W21×147) | Las dos combinaciones de capacidad: N, V y M de las dos cartelas (V hasta 713, M hasta 7910); corte de la viga 452 y 314 contra 477 y momento 2780 y 9600; N', V' y M' en el centro; interacción 0,310 en el borde; φM_n 1400 y φP_n 1640; interacción de la viga 0,820 | 0,5 % a 2 %; V' ± 1 kip, M' ± 20 kip-in y soldadura 8 % |
| Sabelli y Saxey (2021), W24×94 con dos cartelas | Método de tensiones concentradas: V 782 y 703, M 9500 y 8550, R_z 195, z 7,38 in por la cartela, soldadura de los extremos 0,474 in, corte de la viga 375 | 0,2 % a 1,5 % |
| McManus y Puckett (2025), ejemplo 1, W18×40 | V 400, M 3580, fuerza local 143 y aplastamiento del alma 264, corte de la viga 169 | 0,5 %; aplastamiento 4 % |

Además, el equilibrio de la cartela por el otro lado, los diagramas de la viga contra una integración numérica, un nudo asimétrico contra su espejo y los atiezadores y los ángulos con cálculos a mano. La barra W (`tests/kernel/test_w_member.py`) se compara con los Design Examples v15.0 (E.1A, E.1B, F.1-2B, F.1-3B, F.3B y G.1B).

Diferencias con los ejemplos: el Manual sísmico y la DG29 verifican el alma con toda la longitud de la cartela y N + 4M/L; el programa usa la mitad de la longitud con N/2 + 2M/L, como la Parte 13 del Manual 16.ª ed. La soldadura del Manual sísmico (3,45 y 6,33/16 in) sale hasta 8 % distinta por el factor direccional del ángulo de la carga. La Guía suma al ancho de Whitmore la parte que cae en el alma de la viga y el programa no.

### Diseño sísmico de los chevron

`tests/bracing/test_chevron_seismic.py`, Seismic Design Manual 3.ª ed., nudo de los ejemplos 5.3.2 a 5.3.7 (X de dos pisos, W21×147, SCBF), en kip e in:

| Qué se compara | Valor | Tolerancia |
|---|---|---|
| Fuerzas de los análisis (a) y (b) | tracción 312 y 560; compresión 228 y 449; después del pandeo 68,4 y 135 | 1 % |
| Arriostramiento lateral de la viga con L_br = 150 in | P_br 19,5; β_br 86,8 kip/in | 0,5 % |
| Distancia libre del arriostre superior a la línea de sujeción | 2,0 in | 0,07 in |

El Manual usa F_y = 46 ksi en los HSS redondos; la prueba lo toma así. La longitud de los arriostres, 144 in, es la que da las dos compresiones del Manual, así que esos dos valores comprueban una sola longitud, no dos resultados independientes. No se encontró un ejemplo publicado de chevron OCBF ni de la Excepción (d) de §F2.3: se verifican con cálculos a mano.

### Arriostres de perfil W en chevron

`tests/bracing/test_chevron_wbrace.py`: el extremo del ejemplo 5.5 de la DG29 (W12×58 con dos WT5×16,5), llevado a la mitad de una viga W24×131, da las mismas nueve resistencias en kip (765, 707, 373, 378, 304, 455, 437, 350 y 306) con una tolerancia de 0,7 %. Lo demás se comprueba con cálculos a mano: ductilidad de las alas y del alma, esbeltez sobre el eje débil, fuerzas de los dos análisis, zona libre hasta el extremo de las piezas y choque de los dos arriostres. No se halló un ejemplo publicado de chevron con arriostres W.

## Placa embebida en concreto (F10d)

`tests/kernel/test_studs.py` y `tests/embedded_plate/`, solo datos numéricos, en kip e in. Las dos guías usan las ecuaciones del Capítulo 17 (entonces Apéndice D); de ACI 349.2R se comparan resistencias nominales porque sus φ son otros.

| Ejemplo | Qué se compara | Tolerancia |
|---|---|---|
| ACI 349.2R-07, A2 y A3 (un perno) | V_sa = N_sa 12,74 y 19,96; arrancamiento a corte 15,62 y 25,19; N_cb 25,95; N_pn 29,44; N_sb 116,5 | 0,5 % |
| ACI 349.2R-07, B1(b) y B2(a) (cuatro pernos) | N_cbg 61,7; fila de atrás con c_a1 = 23: A_Vc 1332 in², V_b 59,8, V_cbg 33,5; tracción del par con M = 70 kip-in: 15,2 contra 14,0 | 0,5 % a 1 %; tracción +9 % |
| ACI 355.3R-11, 10 (placa de 24 × 24 con ocho pernos, V = 20, M = 360 kip-in) | φN_cbg 45,9; φV_cbg 33,2; pernos de arriba 6,02 contra 6,20; relaciones 0,58 y 0,58 contra 0,51 y 0,60; interacción 1,16 contra 1,12 | 1 % en resistencias |
| ACI 355.3R-11, 12 (sísmico, seis pernos de 3/4 in a 8 in, h_ef = 14, cuatro a tracción con 8,18 cada uno) | φN_sa 86,2/4 por perno; 0,75 φN_cbg con φN_cbg 100,03; 0,75 φN_pn con φN_pn 105,3/4; el acero gobierna antes que el concreto, aquí con 1,2 N_sa de §17.10.5.3(a): 0,229 contra 0,237 | 0,5 % |
| ACI 318, Fig. R17.7.2.1.2 | c_a1' 5,33 in, A_Vc 168 in², A_Vco 128 in² | 0,2 % |
| Ensayos de Smithaniuk (2022), Universidad de Alberta: cuatro pernos de 16 mm a 150 mm del borde, V a 65 mm de la placa | Los seis ensayos con rotura del concreto (254 a 287 kN) dan 1,51 a 1,71 veces la resistencia nominal calculada, 168 kN sin φ y con concreto no fisurado; el modo previsto, corte hacia el borde, es el observado | ensayo/cálculo entre 1,45 y 1,75 |

Además, la sección fisurada en una dirección, la torsión del grupo, el área de grupos que no son rectángulos, el desarrollo de las horquillas y la flexión del muro con cálculos a mano, y el equilibrio del reparto con dos momentos y fuerza axial.

Las resistencias nominales de ACI 318 son un percentil bajo (5 %), no la media, por eso los ensayos quedan por encima.

Diferencias con los ejemplos:

- El límite 9 λ √f'c c_a1^1,5 de V_b (Ec. 17.7.2.2.1b) es posterior a las dos guías y gobierna con h_ef ≥ 8 d_a desde 5/8 in: la resistencia baja 6 % con 5/8 in y 21 % con 7/8 in.
- ACI 355.3R limita c_a1 a 12 in con un solo borde lateral cercano; el programa lo hace solo con los dos (§17.7.2.1.2).
- ACI 349.2R (B2) no agrega ψ_h,V, posterior, ni descuenta la cabeza de h_ef.
- La Fig. R17.7.2.1.2 anota ψ_ed,V = 0,98; con la Ec. 17.7.2.4.1b sale 0,89, que es lo que usa el programa.

## Viga sobre columna (F13)

`tests/beam_on_column/test_support.py` reproduce el ejemplo 6.1 de la AISC Design Guide 24 (2.ª ed.): viga W18×40 sobre HSS8×8×1/4, placa superior de 1/2 in y cuatro pernos de 3/4 in, LRFD (P = 45 kip, M = 27 kip-ft) y ASD (30 kip, 18 kip-ft).

| Resultado | Guía LRFD | Guía ASD | Tolerancia |
|---|---|---|---|
| Tracción por perno (kip) | 7,60 | 5,05 | 0,5 % |
| Compresión en una cara (kip) | 60,2 | 40,1 | 0,5 % |
| Alma: fluencia y aplastamiento (kip) | 116 y 113 | 77,3 y 75,0 | 1 % |
| Pared de la HSS: fluencia y aplastamiento (kip) | 78,6 y 79,5 | 52,4 y 53,0 | 1 % |
| Espesor sin palanca, ala y placa (in) | 0,338 y 0,366 | | 1 % |
| Soldadura junto al perno (kip/in) | 2,17 | | 0,5 % |

Diferencias: el ejemplo no hace pasar la compresión por la soldadura; el programa solo lo admite con el extremo fresado (`milled`), que es como corre la prueba. La distribución elástica de P y M en el contorno pide un poco más de soldadura (0,86 contra 0,78 de un filete de 1/8 in).

El ejemplo no calcula la sujeción lateral. Esa parte (fuerza y rigidez del Apéndice 6, rigidez de los rigidizadores con la columna), la columna W girada, la redonda, la succión, el extremo de viga y la unión soldada se comprueban con cálculos a mano y equilibrio. La viga inclinada (VC-5) tampoco tiene ejemplo publicado: se comprueba que una reacción vertical baja por el eje de la columna sin corte ni momento, el brazo de una fuerza horizontal, la garganta de la soldadura oblicua, el corte por perno y la fuerza en la pared a mano, que con pendiente casi cero salen todos los resultados de la viga horizontal (W, HSS y redonda) y que la pendiente contraria con las fuerzas reflejadas da lo mismo. La viga variable y la acartelada se comprueban a mano en `tests/beam_on_column/test_variable_depth.py`: propiedades de la sección, R_pg, corte con las alas inclinadas, fuerzas en los quiebres y en el extremo de la cartela, y soldadura del alma. Las fórmulas del Apéndice 6 (Ec. A-6-3, A-6-4, A-6-7 y A-6-8, φ, Ω y la suma de §6.4(b)) se revisaron contra el PDF de la 360-22 el 2026-12-24.

La flexión de la sección variable se compara con el ejemplo 5.3 de la AISC Design Guide 25 (2011, basada en la 360-05): alas de 6×1/4 in, alma de 0,125 in, F_y = 55 ksi.

| Altura del alma (in) | S_x (in³) | R_pg | M_n por pandeo local del ala, guía (kip-in) | Programa (kip-in) |
|---|---|---|---|---|
| 15,8 | 28,7 | 1,0 | 1360 | 1354 |
| 19,5 | 37,0 | 0,976 | 1690 | 1694 |
| 21,8 | 42,4 | 0,955 | 1900 | 1899 |
| 24,0 | 47,8 | 0,932 | 2090 | 2089 |

En la sección de 24 in la utilización coincide: 0,957 (LRFD) y 0,959 (ASD). En la de 15,8 in la guía usa además R_pc = 1,01, que el programa no cuenta. El cortante de su ejemplo 5.5 no se compara: usa el k_v y el C_v de la 360-05, distintos de los de §G2.1 de la 360-22. La guía no trae ejemplos del apoyo ni de la fuerza en el quiebre del ala, que siguen solo con cálculo manual.

## Columna sobre viga (F9)

`local.web_sidesway_buckling` (§J10.4) se compara en `tests/kernel/test_local.py` con las Ec. J10-6 y J10-7 evaluadas a mano en kip-in para un W18×50 (ala restringida y libre, C_r a la mitad con M_r ≥ M_y, y los límites 2,3 y 1,7 en que deja de aplicar); no hay ejemplo publicado en el proyecto. La columna sobre viga (`connections/column_on_beam/support.py`) no tiene ejemplo publicado del apoyo completo: `tests/column_on_beam/test_support.py` comprueba con cálculos manuales el reparto de la tracción entre pernos (concéntrica y con M_x), el corte con torsión, la geometría de los dos T-stub de palanca, las resultantes de la presión lineal bajo una columna soldada, la soldadura sobre el contorno de una HSS cuadrada y redonda (con y sin extremo fresado), el aplastamiento del extremo fresado, el voladizo de la placa, los rigidizadores (columna con franja de alma, aplastamiento y soldadura), §J10.5 con columna arriba y abajo, la torsión de la viga y el detallado. Las verificaciones del núcleo que usa (§J10.1 a §J10.3, pernos, palanca, soldaduras y elementos) ya están validadas en sus familias. En la matriz figuran como parciales.

Viga HSS (B-1, `hss_beam.py`): sin ejemplo publicado de una columna sobre una viga HSS. `tests/column_on_beam/test_hss_beam.py` compara en kip-in con las fórmulas evaluadas a mano (Ec. K4-6 a K4-8 de la 360-22 y, para la cara y la rama, las de la 360-16 que recoge la Tabla C-K1.1 del Comentario; citas revisadas contra el PDF de la 360-22 el 2026-12-07) para una HSS12×8×1/2 (plastificación axial y en los dos planos con β = 0,75, distorsión, paredes laterales y rama con β = 1, interpolación con β = 0,875, rama redonda = cuadrada × π/4, largo eficaz de §K5), además de Q_f, la interacción, la placa, los límites de aplicación y la distancia al extremo. Pendiente: contrastar con un ejemplo de la AISC Design Guide 24 o de CIDECT.

El bloque del proyecto (`tests/column_on_beam/test_project.py`) comprueba con `examples/column_on_beam_bolted.ocnx`, `column_on_beam_through.ocnx` y `column_on_beam_hss.ocnx` la correspondencia de los campos de los casos con los ejes de la viga (P de compresión → N de tracción, V a lo largo de la viga, M débil alrededor de su eje), que los resultados son los del motor en cada combinación, el uso de `lower_forces` en A-4 y de `beam_forces` en Q_f de la viga HSS, y que los bloques incompletos o con datos de otra viga se rechazan.

## Apoyo de armadura y paredes de HSS (F8)

`kernel/hss.py` se valida con la AISC Design Guide 24, 2.ª ed. (`tests/kernel/test_hss_dg24.py`, solo datos numéricos): ejemplo 8.3 (fluencia local y pandeo de las paredes laterales, ancho efectivo B_e), ejemplos 3.2 y 3.3 (plastificación de la pared por pernos en tracción con la línea de fluencia de la Ec. K2-13 de AISC 360-10, en LRFD y ASD), los límites de Q_f, el rango de B_ep y la garganta de la soldadura acampanada de la Tabla J2.2. `kernel/bolt_normal.py` reproduce el pivote del ejemplo 4.1 de la DG24 (2T_u y C_u) y comprueba el equilibrio del eje neutro elástico y una fila única en forma cerrada (`tests/kernel/test_bolt_normal.py`). El mecanismo de líneas de fluencia de `kernel/yield_line.py` no tiene ejemplo publicado: se compara con un cálculo manual y con la equivalencia con el T-stub de la Parte 9.

`connections/truss/support.py` no tiene ejemplo publicado. El bloque del proyecto (`tests/truss/test_project.py`) reproduce con `examples/truss_support_hss.ocnx` y `truss_support_w.ocnx` los resultados del modelo de esas pruebas (diferencias menores a 0,5 % por el redondeo de materiales y filetes) y rechaza bloques incompletos. `tests/truss/test_support.py` comprueba la reducción de fuerzas a mano, la tracción de pernos según el signo del momento, ASD frente a LRFD, la envolvente y el detallado, el caso sin atiezadores (T-stub) y un detalle real de nave industrial (datos genéricos), donde gobierna la plastificación de la pared de la HSS bajo los atiezadores. La columna W (`WColumnSide`) comprueba con cálculo manual la fluencia local y el aplastamiento del alma (Ec. J10-2, J10-3 y J10-4, núcleo `kernel/local.py` validado con el Manual) y el detallado en el ala. OpenFEMConex contrasta el apoyo con su modelo de elementos finitos (CalculiX).

## Nudos de armadura HSS (F11)

`tests/truss/test_hss_joint.py`, contra la AISC Design Guide 24, 2.ª ed. (solo datos numéricos, en kip e in, LRFD y ASD, tolerancia de 1 %):

| Ejemplo | Qué se compara (LRFD) |
|---|---|
| 9.1 (Y redonda) | Punzonado 214 y plastificación 112 |
| 9.2 (N redonda con traslape) | Traslape 5,54 in y 64 %; plastificación 211 y 275 |
| 9.3 (X rectangular, dos diagonales por cara) | Fluencia de la diagonal 247, fluencia 518 y pandeo 224 de las paredes laterales |
| 9.4 y 3.4 (K rectangular con traslape) | Traslape 50,1 %; diagonales 163 y 255; gargantas 0,163 y 0,183 in |
| 3.5 | Gargantas que desarrollan la pared: 0,357 y 0,449 in |
| 9.5 (K con separación y fuerzas sin equilibrar) | e = 0,907 in; parte K 360 (0,353), parte X 223, suma 0,860; longitud efectiva 31,5 in; distancia al extremo 6,92 in |
| 10.1 (X redonda, momento en el plano) | Plastificación 257 y punzonado 248 kip-in |
| 10.2 (Vierendeel) | 0,00975 + 0,818 = 0,828; paredes 488 y 1450 kip y 903 kip-in |
| 10.3 (X, momento fuera del plano) | Plastificación 247 kip-in |
| 10.4 (T, momento fuera del plano) | Diagonal 1370 y paredes 1810 kip-in |

Además, con cálculos a mano: el reparto K, Y y X, dos Y por separación grande, el corte del cordón, la soldadura con momento (K5-6 y K5-7), la longitud efectiva redonda (K5-16) y el equilibrio del cordón. No hay ejemplo publicado de la K rectangular con diagonales no cuadradas (K3-8 y K3-9), del traslape menor de 50 % o mayor de 80 % ni de la distorsión K4-7.

El ejemplo 9.5 mostró que la distancia al extremo de la Ec. K1-7 es B√(1 − β). El programa usaba B(1 − β), que es menor: se corrigió también en la columna sobre viga HSS.

## Nudos de armadura con cartela (F12)

No se encontró un nudo intermedio completo resuelto con AISC 360-22, así que `tests/truss/test_gusset_joint.py` lo comprueba por partes (solo datos numéricos, en kip e in, tolerancia de 1 % salvo V', 1,5 %):

| Fuente | Qué se compara |
|---|---|
| DG29, 5.9 (dos diagonales a 45°, ±289) | V 408, N 0 y M 5560 en el borde; V' 30,3 en la sección entre las barras. Con las dos en compresión, N 408, N' 204, M' 1350 y borde libre 37,3 contra 30,2 ksi con 3/4 in y 32,0 contra 34,5 con 7/8 |
| DG24 2.ª ed., 8.1 (placa longitudinal en la cara de un HSS8×8×1/4) | 25,8 (LRFD) y 16,8 (ASD); pasante, 51,6 y 33,6; distancia al extremo 7,87 in |
| DG24 2.ª ed., 7.2 (HSS6.000×0.250 ranurado) | Fluencia 190 y rotura 152 |

Con cálculos a mano: el momento en el plano sobre la cara del tubo (339 kip-in contra 191, 349 y 428), los ángulos soldados (U del caso 4 y del caso 2, filetes, metal base y bloque de corte), los grupos de filetes y de pernos del cordón 2L, su sección neta, el cordón T, el plano parcial de corte y los conectores. También se comprueban el equilibrio del nudo, las excentricidades y que el nudo reflejado dé los mismos resultados.

Sin valor publicado con el que comparar: el momento en el plano sobre la cara (la Guía da la ecuación, pero ningún ejemplo de placa longitudinal con momento), la interacción lineal de la cara y el plano parcial de corte con los factores de AISC. El modelo de elementos finitos de OpenFEMConex los contrastará con ensayos.

## Cordón empalmado y apoyos de armadura (F14)

No se encontró un ejemplo numérico publicado de un cordón empalmado en el nudo ni ensayos hasta la rotura, y no se han leído todavía los ejemplos II.C-1 y II.C-2 de los *Design Examples* de AISC, que tratan nudos de armadura. Las pruebas comparan por partes:

| Prueba | Con qué se compara |
|---|---|
| `tests/truss/test_chord_splice.py` | La sección en el corte, con la fórmula cerrada del informe NCHRP 12-84, P = F S A/(S + e A), y con un cálculo a mano; el equilibrio de cada mitad de la cartela; el nudo reflejado; los grupos de pernos y de filetes, los rellenos y el quiebre, a mano |
| `tests/truss/test_truss_seat.py` | La reacción y su momento, por estática; las alas verticales y el concreto, a mano; el alma, los anclajes, la viga y la columna, con las funciones ya validadas |
| `tests/truss/test_column_gusset.py` | La unión a la columna, con la de los arriostres (validada con la DG29) cuando no hay momento; los filetes, la línea de pernos y la placa de extremo, a mano |

**Ejemplo del cordón empalmado** (kip e in, LRFD). Nudo en K con diagonales 2L4×3×3/8 a 45° con ±60, cordón 2L4×4×3/8 (A572 Gr. 50) cortado en el nudo con 185 en un lado, y cartela de 3/8. En el corte pasan 185 − 60 cos 45° = 142,6.

| | Sin placa | Con placa de 1/2 × 8 1/2 bajo las alas |
|---|---|---|
| Esfuerzo mayor en la cartela | 81,2 ksi | 21,4 ksi |
| Utilización en el corte (45 ksi) | 1,80, no cumple | 0,47, cumple |
| Pernos de la placa, 2 filas de 4 de 3/4 in por lado | — | 0,65 |

La fuerza del cordón va 1,1 in por encima de los talones y la cartela sola tiene su centro mucho más arriba: la excentricidad, y no la fuerza, es lo que la agota. La placa baja el centro de la sección hasta la línea de la fuerza. Por eso el ejemplo la lleva puesta, aunque es opcional.

**Ejemplo del apoyo sobre asiento.** Reacción de 45 a 3 in del nudo: el cordón 2L4×4×3/8 recibe 135 kip-in y llega a 1,09, no cumple. Con el asiento centrado bajo el nudo, lo que gobierna en resistencia es la rotura por corte de la cartela junto a la diagonal, 0,53.

Sin valor publicado con el que comparar: las resistencias de AISC con el método del informe NCHRP, las alas verticales del cordón sobre el asiento por analogía con el alma de una viga, y el momento en la placa de extremo de la cartela. El modelo de elementos finitos de OpenFEMConex los contrastará.

## Momento a columnas HSS (F15)

`tests/moment/test_hss_column.py`, contra la AISC Design Guide 24, 2.ª ed. (solo datos numéricos, en kip e in, LRFD y ASD, tolerancia de 1 % salvo la placa pasante, 1,2 %):

| Ejemplo | Qué se compara (LRFD) |
|---|---|
| 6.2 (diafragma externo, W18×35 en HSS10×10×1/2) | Franja en compresión 135, fluencia 270, rotura 293, pernos 179, bloques 506 y 322; viga 199 kip-ft |
| 6.3 (soldada directa, W16×57 en HSS10×10×1/2) | Plastificación 69,4, punzonado 112, paredes 195; 90,8 kip-ft |
| 6.4 (placa pasante, W18×71 en HSS20×12×1/2) | Placa 315 y 284, pernos 254, bloques 249 y 441; soldadura 10,6 kip/in; pared 0,399 in |
| 6.5 (WT8×28,5, W16×36 en HSS12×8×1/2) | Ala de la WT 101, alma 160, paredes 410, soldadura 139, pernos 97,2, alma en tracción 136 y 105, bloques 141 |

Diferencias con la guía: la fluencia del ala usa φ = 0,90 de AISC 360-22 §J4.1 y no 0,95 (69,2 en lugar de 73,1 kip en el 6.3); el aplastamiento de las paredes usa la altura plana H − 3t (menos de 5 % más). En el 6.5 la guía cuenta dos veces las dos paredes en el aplastamiento (765 en lugar de 382 kip), y en el 6.2 toma M_n sin φ como demanda LRFD y descuenta el agujero completo en el desgarre del ala. Ninguna cambia el estado límite que gobierna.

Diafragma interno y OMF: no tienen ejemplo resuelto publicado. Se comparan con un cálculo a mano (placas de 1/2 in en HSS12×12×1/2 y W18×35 con L_cf = 28 ft). El tercer ensayo de la UAM llevó placas por dentro y cubreplacas en las alas: llegó a 43,9 t·m, contra 14,6 de la soldada directa, y después se rompió la soldadura de la placa interior.

Ensayos de W16×36 en HSS12×12×1/2 (UAM-A, SMIE 2010), con aceros nominales porque el artículo no los informa: soldada directa, 14,6 t·m contra 9,3 con el ancho efectivo y φ; diafragma externo, 53,2 t·m contra 51,9 de la ecuación de CIDECT sin φ. La ecuación de CIDECT no tiene ejemplo resuelto publicado: se compara con ese ensayo y con un cálculo a mano (188 t). Sin valor publicado: la zona de panel, la soldadura del diafragma al tubo, las placas a tope y la distancia al extremo.

## Hallazgos de la validación

- **DG16, ejemplo 3.2.4, procedimiento 2:** φM_np = 1045 ≤ φ_b M_pl/1,11 = 1064 k-in, así que el diagrama del Apéndice B corregido por la errata de 2016 clasifica la placa como gruesa y da mín(φM_np, φ_b M_pl/γ_r) = 945 k-in (fluencia de la placa). La Guía publica 901 k-in (rotura de pernos con palanca), que corresponde a la rama de placa delgada. La prueba comprueba 945 y 1045 k-in.
- **DG16, ejemplo 4.2.3, procedimiento 1:** φM_np = 2782 k-in supera en 0,4 % a φ_b M_pl/1,11 = 2772 k-in, así que el diagrama toma la rama de placa delgada (palanca con T_b = 19 kip para los pernos de 5/8 in). La Guía publica la resistencia de placa gruesa, 2782 k-in.

- **Soldaduras concéntricas:** si todos los elementos son paralelos se usa §J2.4(b) sin compatibilidad de deformaciones. Si son longitudinales y transversales, se toma la mayor entre la compatibilidad y la Ec. J2-6.
- **Electrodos E80 y superiores:** el método del centro instantáneo usa el C1 de la Tabla 8-3, no FEXX/70 (E80: 1,03 en lugar de 1,14).
- **Grupos en L con la carga cerca del centroide de resistencia:** el centro instantáneo puede quedar del lado opuesto a la estimación elástica. En ese caso la resistencia se limita a la de traslación pura, que es lo que da la Tabla 8-10.
- **Tabla 14-2:** se corrigieron los diámetros de agujero de 1, 1¼, 1½ y 1¾ in.

## Otras pruebas

- **Resultados de los ejemplos (caracterización):** `tests/test_examples_snapshot.py` calcula los 37 proyectos de `examples/` y compara cada verificación (identificador, combinación, cláusula, demanda, capacidad, límite y estado) con `tests/reference/examples_snapshot.json`, con tolerancia relativa de 1e-9. No valida contra una fuente publicada: detecta cualquier cambio de resultados en una refactorización. Si el cambio es intencional (una fórmula corregida, un ejemplo nuevo), se regenera con `python tools/snapshot_examples.py` y el diff del archivo muestra qué se movió; ese diff se revisa en el pull request.
- **Conexiones de corte en proyecto:** los ejemplos `shear_single_plate.ocnx` y `shear_double_angle_coped.ocnx` reproducen II.A-17A y II.A-4 a través del archivo, las combinaciones y el despachador (`tests/connections/test_shear_project.py`), con memoria, comando, plano y 3D; la ventana de la interfaz se prueba en `tests/outputs/test_gui_shear.py`.

- **Unidades:** pruebas de propiedades (hypothesis) de ida y vuelta entre unidades.
- **Centro instantáneo:** equilibrio de fuerzas y momentos, resistencia decreciente con la excentricidad, límite elástico ≤ ICR.
- **Importación:** un Excel sintético con el formato de SAP2000 (`tests/test_csi_import.py`). Se probó además con una exportación real de SAP2000 v27, que no se incluye en el repositorio.
- **Salidas:** HTML, DOCX, PDF, DXF, STEP y STL se generan y se vuelven a leer (`tests/outputs/`).
- **Licencias de dependencias:** se revisan en la integración continua (`tools/check_licenses.py`).
