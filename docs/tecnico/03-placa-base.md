# 3. Placa base: el algoritmo

Código: `connections/base_plate/check.py` (`check_base_plate`) con los modelos de `plate.py` y `transfer.py`. Referencias: AISC Design Guide 1, 3ª ed. (DG1), AISC 360-22 y ACI 318-19 Capítulo 17.

Para cada combinación se calculan las fuerzas P, V = √(V2² + V3²), M = |M3| y M2 = |M2|, y se siguen estos pasos.

`check_base_plate` solo encadena los pasos; cada uno es una función de `check.py`:

| Paso | Función |
|---|---|
| Fuerzas válidas para el modelo | `_validate_forces` |
| 0. Parte de la llave de corte | `_demand` (devuelve `_Demand`: P, V, M, M2 y el corte de la llave y de las barras) |
| 1. Eje fuerte | `_bending_checks`; con base débil, antes `_ductile_anchors` y después `_weak_base_checks` |
| 2. Eje débil | `_weak_axis`, y al final `_biaxial_interaction` |
| 3 y 4. Anclajes en tracción y corte | `_rod_tension` (devuelve `_RodTension`), `_anchor_checks` y, en LRFD, `_anchor_tension_aci` |
| 5. Llave de corte | `_shear_lug_checks` |
| 6 y 8. Soldadura de las alas y pedestal | `_weld_and_pedestal` |
| 7. Base empotrada | `_embedded_base_checks` |

Si el proyecto define `connection_type = "embedded"` con `embedded_base.type = "I"`, la verificación es la de una base empotrada tipo I (DG1 Capítulo 5) y no se ejecutan los pasos 0 a 6 de la placa base expuesta. Con `type = "II"` se ejecutan los pasos de la sección 7 y, además, los pasos 0 a 8 de la placa expuesta con su parte del momento.

## 0. Llave de corte (si la hay)

La llave toma la componente del corte de su orientación: |V2| con `strong`, |V3| con `weak`, ambas con `both`. Su momento V·e, con e = espesor del mortero + h_sl/2, se suma al momento de la placa en el mismo eje, como en DG1 Ejemplo 4.7-5. El corte que queda (√ de las componentes no tomadas) pasa a fricción o a los anclajes.

## 1. Aplastamiento y espesor, eje fuerte

**Presión máxima** (AISC 360-22 §J8): f_p(max) = φ_c 0,85 f'c √(A2/A1) ≤ φ_c 1,7 f'c, con φ_c = 0,65 (Ω_c = 2,31). La carga por unidad de largo es q_max = f_p(max) B.

**Voladizos** (DG1 Ec. 4-10 y 4-11):
- Perfil I: m = (N − 0,95d)/2 y n = (B − 0,8b_f)/2.
- HSS rectangular: m = (N - 0,95d)/2 y n = (B - 0,95b)/2.
- HSS circular: m = n = (N - 0,8D)/2.
- En HSS rectangular o cuadrado con momento, estos cantilevers y el modelo rectangular están validados contra el Ejemplo 2 del artículo del Steel Tube Institute (2024). El HSS circular con momento se rechaza porque no hay un ejemplo publicado que valide el conjunto.

Por defecto se usa la distribución rectangular (`plate.rectangular_bending`). La opción `pressure_model = "triangular"` usa `plate.triangular_bending` (DG1 Apéndice B.2) en cada eje con compresión (`P > 0`); en el eje débil se intercambian `N` y `B`, y `rod_edge = B/2 - rod_spacing/2`. Las combinaciones con levantamiento siguen usando el modelo rectangular. La opción `bearing_area_model = "effective"` usa `plate.effective_area` (DG1 Apéndice B.3) para la capacidad de aplastamiento en compresión concéntrica de perfiles I; se rechaza con momento o levantamiento.

Según la excentricidad e = M/P se clasifica el caso (`plate.rectangular_bending`):

| Caso | Condición | Modelo |
|---|---|---|
| Compresión pura | M = 0 | DG1 §4.3.1: P ≤ φ_c P_p; espesor con l = máx(m, n, λn′). Para perfiles I, λn′ = λ√(d b_f)/4 (Ec. 4-12 a 4-14); en HSS no se usa λn′. |
| Momento pequeño | e ≤ e_crit = N/2 − P/(2 q_max) | DG1 §4.3.3: Y = N − 2e, q = P/Y ≤ q_max; espesor con f_p = q/B (Ec. 4-47 a 4-51). |
| Momento grande | e > e_crit | DG1 §4.3.4, momentos respecto de la fila traccionada: Y = (f + N/2) − √[(f + N/2)² − 2(Pf + M)/q_max] (Ec. 4-58); T = q_max Y − P (Ec. 4-55). Espesor en compresión con f_p(max) y Y; espesor en tracción t_p = 2,11√(T x/(B F_y)) con x = f − d/2 + t_f/2 (Ec. 4-61 y 4-62). |
| Levantamiento con momento pequeño | P < 0 y M ≤ −P f | Sin aplastamiento: todas las barras en tracción, r = −P/n ± M/(n f) (DG1 Ejemplo 4.7-13). |
| Imposible | el radicando es negativo | La placa no puede equilibrar P y M: la verificación `base_plate.bearing` da NG. |

**Espesor en la interfaz de compresión** (DG1 Ec. 4-47 a 4-52): M_pl = f_p l²/2 si Y ≥ l, o M_pl = f_p Y (l − Y/2) si Y < l, con l = máx(m, n). Luego t_p,req = √(4 M_pl/(φ_b F_y)), con φ_b = 0,90 (√(4 Ω_b M_pl/F_y) en ASD).

## 2. Eje débil y flexión biaxial (si M2 ≠ 0)

Se repite el paso 1 con la placa girada:
- N y B intercambiados, junto con el peralte y el ancho de la columna: m se mide contra b_f y n contra d.
- f = `rod_spacing`/2, con dos barras por cara (la barra extrema de cada fila).
- En la interfaz de tracción, x = rod_spacing/2 - b_f/2 en perfiles I (punta de las alas) y x = rod_spacing/2 - b/2 + t/2 en HSS.
- Con `pressure_model = "triangular"` y `P > 0`, se usa el mismo modelo triangular en el eje débil con las dimensiones giradas; en levantamiento se usa el rectangular.

Sin barras fuera del eje (una por fila o `rod_spacing` = 0), el momento débil solo puede resistirse por aplastamiento: M2 ≤ P (B/2 − P/(2 q_max)).

**Interacción** (DG1 §4.3.7, Ec. 4-69, Ejemplo 4.7-14). La capacidad a momento de cada eje sale con las barras de la cara traccionada a su resistencia de acero:
- T_cap = n_cara φN_sa (LRFD) o n_cara F_nt A_b/Ω (ASD).
- Y = (T_cap + P)/q_max.
- M_cap = q_max Y (f + N/2 − Y/2) − P f.

Y se exige (M/M_x,cap)² + (M2/M_y,cap)² ≤ 1,0.

## 3. Anclajes en tracción

**Tracción por barra:**
- T/`rods_per_side` del eje fuerte.
- Con M2, la mayor entre la de cada eje (T_débil/2).
- Con levantamiento y momento biaxial, también la distribución elástica sin aplastamiento: r = −P/n + M x/Σx² + M2 y/Σy². Se toma la mayor.

**LRFD** (ACI 318-19):
- acero del anclaje (§17.6.1);
- arrancamiento del concreto del grupo, si se da `hef` (§17.6.2), con concreto fisurado y factor sísmico 0,75 (§17.10.5.4). El grupo es la fila traccionada (`rod_spacing` de ancho); con levantamiento sin aplastamiento son las dos filas (2f de alto). A_Nc se limita a n A_Nco (§17.6.2.1.1), con n las barras del grupo: rige cuando las barras distan más de 3h_ef;
- extracción con tuerca hexagonal pesada (§17.6.3);
- desprendimiento lateral (§17.6.4) de la barra más cercana a un borde, solo si h_ef > 2,5 c_a1, con el factor sísmico 0,75 (§17.10.5.4(d)) si `seismic`.

En todas las verificaciones del Capítulo 17 (tracción, corte y llave de corte) f'c se limita a 10 000 psi (§17.3.1), y en las longitudes de desarrollo √f'c ≤ 100 psi (§25.4.1.4). En el arrancamiento por corte, A_Vc se limita a n A_Vco (§17.7.2.1.1), con n las barras de la fila delantera.

**Bordes del concreto.** Si el proyecto da `edges`, se usan tal cual. Si no, y hay `pedestal_N` y `pedestal_B`, se deducen del pedestal (`concrete_edges`): a los lados, (B_ped − rod_spacing)/2; hacia el borde de la fila traccionada, N_ped/2 − f; hacia el borde opuesto, N_ped/2 + f (N_ped/2 − f si traccionan las dos filas). Sin `edges` ni pedestal, el concreto se toma ilimitado (zapata).

**A2/A1.** Con pedestal, `base_plate.a2_over_a1` comprueba que el A2/A1 del proyecto no supere el del mayor rectángulo semejante y concéntrico que cabe en el pedestal: mín[(N_ped/N)², (B_ped/B)², 4] (AISC 360-22 §J8).

**ASD:** tracción en la barra como perno (AISC 360-22 §J3.6).

**Base sísmica débil.** Si el proyecto define `weak_base`, la tracción `T` se usa para dimensionar la sección reducida de la barra dúctil y su longitud de estiramiento. Los estados no dúctiles se comprueban con `n Rt T_red` (DG1 §6.4). Solo LRFD, presión rectangular y sin momento débil.

**Refuerzo de anclaje.** Si el proyecto define `reinforcement`, el arrancamiento del concreto en tracción se sustituye por: capacidad `φ A_s f_y`, desarrollo del gancho `l_dh` (ACI 318-19 §25.4.3.1, con ψr = 1,0 si `hook_spacing` ≥ 6d_b o `tied`, si no 1,6, y ψo = 1,0 si `side_cover` ≥ 6d_b o, con `in_core`, ≥ 2,5 in, si no 1,25; solo barras No. 11 o menores) y empotramiento requerido `h_ef,req = l_dh + g/1.5 + c_c` (DG1 4.7-15). La longitud disponible es `le`.

**Flexión de placa por los anclajes.** Si el proyecto define `rod_bending_lever`, cada barra en tracción se comprueba con `transfer.plate_bending_at_rods` (DG1 Ejemplos 4.7-3 y 4.7-7): `M_r = r a`, ancho efectivo `b_eff = 2a` y flexión de la placa. Si no se define, la verificación no se ejecuta.

## 4. Corte

Con el corte que no tomó la llave:
- **Fricción** (LRFD, P > 0 y sin arandelas soldadas): φV_n = mín[0,65 μ P, 0,75·0,2 f'c A_c, 0,75·0,8 ksi A_c] (DG1 Ec. 4-30). Es el caso usual.
- **Corte en los anclajes:** si no hay compresión, o en ASD. Con mortero, V_sa se multiplica por 0,8 (ACI §17.7.1.2.1). El corte se reparte entre las barras de una fila, o entre todas si hay arandelas soldadas.
- **Concreto con corte en los anclajes** (LRFD, cuando el corte va a las barras):
  - arrancamiento hacia el borde (§17.7.2) para cada componente del corte, con la fila más cercana al borde tomando todo el corte (ACI Fig. R17.7.2.1b, caso 3; DG1 Ejemplo 4.7-4). Para V2, c_a1 es el borde `bottom` y la fila mide `rod_spacing`; para V3, c_a1 es `left` y la fila mide 2f. El pedestal se toma profundo (h_a ≥ 1,5 c_a1);
  - desprendimiento por palanca (§17.7.3) del grupo completo, si se da `hef`;
  - interacción tracción–corte (§17.8) con la relación más alta de cada uno.
- **Arandelas soldadas (`washer_thickness`):** se verifica la barra con tracción, corte y flexión (DG1 Ejemplo 4.7-6). El brazo es l = (t_p + t_w/2)/2, M_r = (V/n) l y Z = d³/6; f_t = N/(n A_b) + M_r/Z se compara con F′_nt de AISC 360-22 §J3.8.

## 5. Llave de corte

Para cada componente que toma la llave (ver paso 0), con V y M_sl = V e:
- **Aplastamiento del concreto:** V_brg,sl = 1,7 f'c A_ef,sl ψ_brg,sl, con φ = 0,65 (ACI §17.11.2). A_ef,sl = b_sl h_ef,sl, con h_ef,sl = mín(h_sl, 2 t_sl) medido desde la superficie del concreto, bajo el mortero (§17.11.2.1.1): lo que la llave baja de dos espesores no apoya. En la llave en cruz cada placa rigidiza a la otra: bajo esa profundidad apoya además una franja de 5 t_sl (el rigidizador y 2 t_sl a cada lado), si la otra placa sobresale al menos 0,5 h_sl (§17.11.2.3). Antes se tomaba h_sl completo y la resistencia salía h_sl/(2 t_sl) veces mayor en las llaves más profundas que dos espesores. ψ_brg,sl = 1 + 4P/(A_bp f'c) ≤ 2 con compresión, o 1 + P/(n N_sa) ≤ 1 con tracción (§17.11.2.2).
- **Arrancamiento del concreto hacia el borde,** si se da `ca1` (§17.11.3).
- **Acero de la llave** (AISC 360-22 §J4.2 y §J4.5):
  - fluencia y rotura por corte con A = b_sl t_sl;
  - fluencia y rotura por flexión con Z = b_sl t_sl²/4.
- **Soldaduras de filete en las dos caras:** a = t_sl + 2w/3, r = √[(V/2b)² + (M/(a b))²], θ = 90° (DG1 Ejemplo 4.7-5).
- **Flexión local de la placa base:** el momento concentrado de la llave, M_sl = V e, entra a la placa en la llave y lo equilibran los anclajes en tracción y un bloque de aplastamiento en el borde opuesto, como en DG1 Ejemplo 4.7-5: P = 0, momento grande, Y = (f + N/2) − √[(f + N/2)² − 2M_sl/q_max], T = q_max Y y M_pl = máx[T f, q_max Y (N/2 − Y/2)] (las dos partes suman M_sl, así que M_pl ≤ V e). Se compara con Z = b_sl t_bp²/4, ancho efectivo b_sl (AISC 360-22 §J4.5). En la dirección débil N y B se intercambian y f = separación de anclajes/2. La carga axial y el momento de la columna no entran: llegan a la placa por la columna, cuyo perfil rigidiza la placa sobre la llave, y los voladizos de la placa fuera de la columna ya se verifican con el espesor de los pasos 1 a 3. Antes se tomaba q_max Y del bloque de la columna, una fuerza de aplastamiento muy superior a P, y el momento salía 10 a 20 veces mayor; con levantamiento la verificación no se hacía.
- **Empotramiento de los anclajes:** h_ef ≥ 2,5 h_sl.

Las verificaciones de concreto son solo LRFD.

## 6. Soldadura de las alas (si se da `flange_weld`)

Cada ala transmite la fuerza R = M/d como carga transversal (θ = 90°) sobre una soldadura de filete de largo b_f (DG1 Ejemplo 4.7-9; AISC 360-22 §J2.4).

## 7. Base empotrada (si `connection_type = "embedded"`)

La base empotrada tipo I se verifica con `seismic.embedded_base_moment` y `seismic.face_plate_design`:

- **Momento por apoyo horizontal** (DG1 §5.2, Ec. 5-1 y 5-6):
  f_b = 1,54 √f'c (B_f/b_f)^0,66 ≤ 1,7 f'c;
  b_j = b_f si no hay placa embebida, o (b_f + B)/2 si la hay;
  M_HB = (F_r,t − F_r,b − V)d_e/2 − (F_r,b − F_r,t + V)²/(4 b_j f_b)
  − β1 b_j d_e² f_b(β1 − 2)/4 − F_r,t d_r,t + F_r,b d_r,b;
  φM_HB = 0,75 M_HB, o 0,75(0,8 M_HB) si se activa `damage_limit`.
- **Aplastamiento de las placas de cara** (DG1 §5.3, Ec. 5-7):
  A1 = (b_f − t_w)(d − 2t_f); φP_p = 0,65 (1,7 f'c) A1.
- **Espesor de las placas de cara** (DG1 §5.3, Ec. 5-8):
  l = √(d b_f)/4; t_p,min = l √[2P/(0,9 F_y A1)].
- **Detalle sísmico:** t_p ≥ máx(0,75 t_w, 3/8 in) (AISC 341-22 §F3.5b.4).
- Las placas de apoyo frontal se sitúan en la cara superior del cimiento, no en el fondo del empotramiento (DG1 Fig. 5-1 y §5.3).

- **Soldadura de las placas de cara** (si se da `face_plate_weld`, AISC 360-22 §J2.4, Ec. J2-4): cada placa se suelda al alma y a la cara interior de las dos alas, L = 2(d − 2t_f) + 2(b_f − t_w); φR_n = 0,75 · 0,60 F_EXX · 0,707 w · L ≥ P. No se usa el incremento direccional (k_ds = 1). Sin `face_plate_weld` se supone CJP o un detalle que desarrolla la placa.
- **Placa embebida** (si se da `base_plate_width`, cuadrada B × B): se verifica con la carga axial completa como una placa de compresión concéntrica (DG1 §4.3.1, Ec. 4-10 a 4-15): aplastamiento P ≤ φ_c P_p con `A2_over_A1` y espesor t ≥ l √(2|P|/(0,9 F_y B²)). Es conservador, porque las placas de cara también toman P.
- **Levantamiento neto** (P < 0): exige placa embebida. La placa trabaja como la cabeza de un anclaje con h_ef = `embedment`: arrancamiento del concreto (ACI 318-19 §17.6.2) con separación igual al ancho de la placa y bordes (`foundation_width` − B)/2, extracción N_p = 8 A_brg f'c con A_brg = B² − A_columna (§17.6.3) y flexión de la placa con la misma expresión de la Ec. 4-15 y la fuerza T = −P. Las placas de cara no se verifican porque no hay compresión.

Se admite únicamente en LRFD, con perfiles I y sin momento débil, llave de corte, base débil ni combinaciones ASD.

### 7.1 Tipo II: cimiento bajo la placa embebida diseñado para carga vertical

La DG1 §5.2.2 define el Tipo II como una base empotrada cuyo cimiento bajo la placa embebida se diseña para cargas verticales. Al apoyo horizontal del Tipo I se suma un momento por apoyo vertical, M_VB: la placa embebida apoya hacia abajo en el lado comprimido y su levantamiento queda restringido por el concreto de encima en el lado traccionado. La guía describe tres escenarios de falla del lado traccionado (1: cono de arrancamiento sin refuerzo horizontal soldado, Ec. 5-9; 2: con refuerzo horizontal soldado y sin estribos, resistencia al levantamiento casi nula; 3: con estribos, falla por corte directo), no da un método definitivo y remite a Hassan y Kanvinde (2023). El Ejemplo 5.3-1 es solo de Tipo I.

OpenConex implementa la versión conservadora:

1. `base_plate.embedded_moment`: M_u ≤ φM_HB (Ec. 5-6) con b_j = (b_f + B)/2 de la placa embebida, el refuerzo horizontal y `damage_limit` como en el Tipo I. M_VB = 0, que es el límite inferior del escenario 2.
2. La placa embebida es obligatoria y transmite toda la carga axial (DG1 §5.2.2): con compresión, `embedded_plate_bearing` y `embedded_plate_thickness`; con levantamiento, `embedded_plate_thickness`, `embedded_uplift_breakout` y `embedded_uplift_pullout`, como en el Tipo I. No hay placas de cara.
3. Sin refuerzo horizontal (escenario 1), la traza del momento informa F_t = (40/9) A_35 √(f'c/d_embed) (Ec. 5-9, método CCD con f'c en psi y longitudes en in; el resultado es en lb). A_35 se toma como el área proyectada de un cono a 35° desde un bloque de 0,3B en el borde traccionado de la placa y de ancho B, con la extensión d_embed/tan 35° limitada por el ancho del cimiento. Es informativa: no entra en ninguna verificación.

Con la misma placa embebida, el Tipo II da el mismo φM_HB que el Tipo I (prueba `test_type2_equals_type1_with_the_same_embedded_plate`).

## 8. Pedestal como columna corta (si se da `pedestal`)

Código: `connections/base_plate/pedestal.py`. Solo combinaciones LRFD. La sección es el pedestal completo (`pedestal_N` × `pedestal_B`, o círculo de diámetro `pedestal_N`) y las barras son `pedestal_rebars`.

- **Momento de diseño** en la base del pedestal: M_x = |M3| + |V2| h y M_y = |M2| + |V3| h, con h = `height`.
- **Flexocompresión** (ACI 318-19 §22.2): compatibilidad de deformaciones con ε_cu = 0,003, bloque 0,85 f'c sobre a = β1 c (β1 de la Tabla 22.2.2.4.3), barras elastoplásticas con E_s = 29 000 ksi y descuento del concreto desplazado por las barras comprimidas dentro del bloque. En el pedestal circular el bloque es un segmento circular. Para la P_u de la combinación se busca por bisección la profundidad c que cumple φ(c)P_n(c) = P_u, con φ de la Tabla 21.2.2 (miembros con estribos: 0,65 a 0,90 según ε_t), y la capacidad es φM_n(c). Se evalúan los dos sentidos del momento y se toma el menor. Fuera de [φP_nt, φP_n,max] la capacidad es cero.
- **Biaxial:** M_x/φM_nx + M_y/φM_ny ≤ 1, contorno de carga lineal, conservador frente al de Bresler (ACI 318-19 R22.4).
- **Axial** (§22.4.2): P_o = 0,85 f'c (A_g − A_st) + f_y A_st; φP_n,max = 0,65 · 0,80 P_o (Tabla 22.4.2.1); en tracción φP_nt = 0,90 f_y A_st.
- **Corte** (§22.5), en cada dirección con carga: d = h/2 + máxima distancia de una barra traccionada al centro (rectangular) o d = 0,8D y b_w = D (circular, §22.5.2.2). Con A_v ≥ A_v,min = máx(0,75√f'c, 50) b_w s/f_yt: V_c = (2λ√f'c + N_u/6A_g) b_w d (Tabla 22.5.5.1(a)); si no, V_c = (8λ_s λ ρ_w^(1/3) √f'c + N_u/6A_g) b_w d (c). N_u/6A_g ≤ 0,05 f'c, 0 ≤ V_c ≤ 5λ√f'c b_w d. V_s = A_v f_yt d/s ≤ 8√f'c b_w d con f_yt ≤ 60 ksi. φ = 0,75.
- **Detalles:** ρ_min ≤ ρ_g ≤ 0,08 (§10.6.1.1; ρ_min = `min_ratio`, 0,01 por defecto), s ≤ mín(16 d_b, 48 d_estribo, b_min) (§25.7.2.1) y h/b_min ≤ 3 (definición de pedestal, §2.3); por encima de 3 hay que considerar esbeltez, que no se calcula.
- **Pedestal circular:** las distancias de los anclajes al borde, para el arrancamiento y el corte, son las del rectángulo inscrito en el círculo con bordes iguales e, (f + e)² + (s/2 + e)² = R² (`pedestal.round_edges`). Sus áreas proyectadas quedan dentro del concreto, por lo que es conservador. A2/A1 se limita con k = D/√(N² + B²), el rectángulo semejante a la placa inscrito en el círculo.

## 9. Revisor de interferencias en planta

Para la placa base expuesta se comprueba la huella cuadrada de la arandela de placa (Manual AISC Tabla 14-2) frente a:

- el acero de la columna; en perfiles I, las dos alas y el alma, esta ensanchada a cada lado con el filete alma-ala (k_des − t_f), de modo que los anclajes entre las alas junto al alma son válidos si su arandela libra esas caras (como en DG1 Ejemplo 4.7-5); en HSS, que son cerrados, el rectángulo exterior o el diámetro exterior;
- los bordes de la placa: la distancia del eje al borde debe ser al menos la mayor entre la Tabla J3.4 de AISC 360-22 y media arandela, de modo que la arandela quede dentro de la placa;
- la planta de la llave de corte, según su dirección (`strong`, `weak` o `both`);
- las barras longitudinales del pedestal definidas en `pedestal_rebars`, con separación libre entre el eje del anclaje y el de la barra.

Son verificaciones geométricas, no dependen de las cargas y se repiten para cada combinación para que aparezcan en la memoria.

## 10. Optimización

Código: `connections/base_plate/optimize.py`, función `optimize(bp, combinaciones, fuerzas, mode)`, compartida por `openconex baseplate --optimize` y la GUI.

- **Local** (`check.optimize_base_plate`): descenso por coordenadas desde la placa actual; reduce N y B en pasos de 1 in y tp en pasos de 1/4 in mientras toda la envolvente cumpla. Los anclajes no se mueven.
- **Global** (`optimize_global`): explora disposiciones de anclajes, diámetros estándar (3/4 a 2 in) desde el actual y 2, 3 o 4 barras por fila. Para cada una conserva la distancia de los anclajes al borde de la placa (o la mínima de la Tabla J3.4 y la media arandela de la Tabla 14-2, si es mayor), agranda la placa si hace falta hasta que cumple y luego hace el descenso por coordenadas sobre N, B (1 in) y tp (1/8 in, mínimo 3/8 in), moviendo `f` y `rod_spacing` con los bordes. También son candidatas la placa inicial y el resultado local. Se elige el menor peso de acero (placa + barras, de h_ef a la tuerca superior), con desempate por N, B, tp y diámetro.
- **Garantías:** una candidata solo se acepta si ninguna verificación de ninguna combinación da NG (`check_envelope`, incluidos interferencias y pedestal); el resultado no pesa más que la placa inicial ni que el óptimo local; la búsqueda es determinista. La traza (`OptimizationResult.trace`) guarda cada disposición con N, B, tp, peso, si cumple, la verificación que gobierna y el número de evaluaciones.
- **Optimalidad:** la prueba `test_global_optimum_matches_brute_force_on_a_small_grid` compara el resultado con una búsqueda exhaustiva en una malla de N, B y tp para una disposición.

## Lo que no hace la verificación completa

- La base empotrada no comprueba el momento débil; el Tipo II desprecia M_VB (conservador) porque la DG1 no da un método definitivo.
- El pedestal no considera esbeltez, zunchos en espiral ni el traslapo con la zapata.
- La llave de corte ya se dibuja en DXF/3D y se comprueba su flexión local; no se comprueba la interacción completa placa-llave por elementos finitos.
