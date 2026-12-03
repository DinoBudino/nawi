# Model card · Potencial de captación de Ñawi

| | |
|---|---|
| Versión | `potential-v2` (corrida 39, 2 de diciembre de 2026) |
| Tipo | Regresión por cuantiles con *gradient boosting* y restricciones monótonas (`HistGradientBoostingRegressor` de scikit-learn) |
| Código | `backend/src/nawi/modeling/potential.py` (modelo), `scoring.py` (zonas), `finance.py` (margen) |
| Entrenar | `uv run nawi pipeline run modeling` |
| Datos de la Caja | **No usa** la cartera de Caja Trujillo; solo datos públicos y sus estados financieros publicados por la SBS |

## 1. Qué predice

Para cada zona (hexágono H3 de ~0.7 km² en Trujillo metropolitano) responde: **¿cuánto crédito
para micro y pequeña empresa podría tener por habitante si se pareciera a las mejores zonas
similares del país?**

Es el **nivel alcanzable**: el **percentil 75** del crédito por habitante entre provincias con
demanda parecida (densidad, ingreso, educación y negocios). No es el promedio esperado. Si una zona
está por debajo de ese nivel, hay espacio para crecer: esa diferencia es la **brecha**.

## 2. Uso previsto

- **Para:** supervisores de agencia y gerencia comercial de Caja Trujillo. Sirve para priorizar
  dónde salir a captar, comparar zonas y explicar por qué una zona es prioritaria.
- **No es para:**
  - Decidir créditos individuales ni evaluar personas: el modelo no ve personas, solo zonas.
  - Fijar metas comerciales sin validación en campo.
  - Usarse fuera del Perú o en áreas rurales muy distintas de las provincias de entrenamiento.

## 3. Datos

### Entrenamiento: 196 provincias del Perú

| Variable | Fuente | Rol |
|---|---|---|
| Crédito a micro y pequeña empresa por habitante | SBS, créditos por oficina (B-2358, C-1234, C-2234, C-4228); para bancos, su participación en micro y pequeña empresa (B-2333), octubre 2026 | Objetivo |
| Densidad de población (log) | INEI Censo 2025 + PNUD (superficie) | Variable |
| Ingreso por habitante (S/ al mes) | PNUD | Variable |
| Años de educación | PNUD | Variable |
| Negocios formales por 1,000 habitantes | SUNAT, padrón reducido del RUC (contribuyentes activos) | Variable |

**A propósito no se incluye el número de oficinas**, para que el modelo no aprenda que «hay
crédito donde hay oficinas». Se busca medir demanda, no oferta.

**Por qué provincias y no distritos:** la SBS anota cada crédito en la oficina que lo otorga, no
donde vive el cliente. A nivel distrito, el 80 % sale en cero aunque su población sí tenga
créditos (los saca en el distrito vecino). Una provincia contiene, en su mayoría, a sus propios
deudores.

### Aplicación: 367 celdas H3 de Trujillo

Población de Meta (30 m), ajustada al Censo 2025 por distrito; edificios de Google Open Buildings;
negocios de SUNAT repartidos por edificios, más OpenStreetMap; ingreso y educación del distrito
(PNUD); agencias de Caja Trujillo y bancos/cajeros de otras entidades (OpenStreetMap).

## 4. Cómo funciona

- **300 árboles de decisión pequeños** (*gradient boosting*): cada uno corrige parte del error de
  los anteriores.
- **Restricciones monótonas:** más densidad, ingreso, educación o negocios **nunca bajan** el
  potencial. Así la explicación de cada zona siempre tiene sentido económico.
- **Árboles poco profundos y regularizados** (profundidad 3, 7 hojas, al menos 12 provincias por
  hoja), porque 196 filas son pocas y un modelo complejo memorizaría.

### De la provincia a cada zona

1. Se aplica el modelo a cada celda con sus cifras (densidad, negocios) y las de su distrito
   (ingreso, educación).
2. **Potencial** = crédito alcanzable por habitante × población ÷ crédito promedio por cliente
   (~S/ 13,465, Caja Trujillo).
3. **Ya atendidos (estimado)** = crédito real de la provincia repartido por población y cercanía
   a los **5 puntos financieros más cercanos** (bancos, cajeros y agencias; a 1.5 km cada punto
   cuenta la mitad). Se usan cinco y no solo el más cercano para que un cajero de más o de menos
   en OpenStreetMap no cambie una zona de golpe (ver «Sensibilidad a OpenStreetMap»).
4. **Brecha** = potencial − ya atendidos.
5. **Margen** = brecha × crédito promedio × margen neto de Caja Trujillo (rendimiento 19.8 % −
   fondeo 4.0 % − gastos 9.7 % − pérdida 3.7 %, EEFF SBS). La pérdida se ajusta por el ingreso del
   distrito y los gastos suben 15 % por cada 10 minutos de distancia a la agencia.

### Rango e incertidumbre

- **Rango p10–p90:** el modelo se reentrena 40 veces con muestras distintas de provincias
  (*bootstrap*). Si las 40 versiones coinciden, el rango es estrecho y la **certeza** es alta.
- **MAPIE** (regresión por cuantiles conformalizada) valida que los intervalos del modelo cubran
  lo observado.

### Explicación

**SHAP** mide cuánto empuja cada variable el potencial de cada zona. En la ficha se muestra como
«▲ sube N %»: la participación de cada variable en la explicación.

## 5. Evaluación

Validación cruzada espacial: en cada prueba se ocultan **departamentos completos** y el modelo
predice sobre ellos sin haberlos visto (5 particiones).

| Modelo | Error pinball (p75, menor es mejor) | Orden de provincias (Spearman) |
|---|---|---|
| Sin modelo (mismo nivel para todas) | 537.4 | – |
| LightGBM (versión anterior) | 415.6 | 0.61 |
| Regresión lineal por cuantiles | 413.4 | 0.59 |
| **Boosting monótono (actual)** | **401.7** | 0.60 |

- **25 % menos error** que no usar modelo.
- **Cobertura del intervalo MAPIE:** 92 % (meta 80 %): el rango es algo más ancho de lo necesario,
  es decir, conservador.

### Por qué no la regresión lineal

Rinde casi igual en la validación, pero el modelo aprende con provincias y predice en celdas, que
son mucho más densas: entre el 17 % y el 22 % de las celdas de Trujillo quedan fuera del rango de
entrenamiento (densidad y negocios por habitante). Ahí la lineal extrapola sin límite y llega a
**S/ 25,589 por habitante**, casi 4 veces la provincia más alta del Perú (6,890). Los árboles no
salen del rango observado (máximo 5,837).

### Por qué no LightGBM

No permite restricciones monótonas con un objetivo por cuantiles. Además, estimaba para Trujillo
una mediana de S/ 2,624 por habitante, **por debajo** de los S/ 2,880 que Trujillo ya tiene: el
nivel «alcanzable» no puede quedar debajo del actual. El modelo actual estima S/ 3,525.

### Sensibilidad a OpenStreetMap

Los bancos y cajeros salen de OpenStreetMap, que se edita a diario y en Trujillo tiene pocos
puntos (113; la SBS registra 96 oficinas en la provincia y OSM tiene 87). Para medir cuánto
dependen las cifras de esos puntos, se cambiaron al azar 200 veces por escenario
(`uv run python -m nawi.modeling.sensitivity`). Cifras desde Ag. La Esperanza a ≤ 15 min:

| Si OpenStreetMap cambia… | Zonas | Brecha total | Cambio típico de la brecha de una zona |
|---|---|---|---|
| Sin cambios | 39 | 28,307 | – |
| Se quita 1 punto | 39–41 | 27,700–29,700 | 0 % |
| Se quita el 5 % | 38–41 | 26,500–30,300 | 0.3 % |
| Aparece un 5 % nuevo | 37–42 | 26,300–30,200 | 0.4 % |
| Se quita el 10 % | 38–42 | 26,100–30,400 | 0.6 % |

- La brecha de una zona típica cambia menos de 1 % y el top 10 conserva en general 9 o 10 zonas.
- Con solo el punto más cercano (versión anterior), un cajero nuevo junto a una zona podía bajar su
  brecha a menos de la mitad (La Esperanza 16: de 1,276 a 509); con cinco puntos, a lo más ~20 %.
  El rango de la brecha total a 15 min se redujo de ~6,200 a ~3,900 clientes.
- OSM se descarga **tal como estaba en una fecha fija** (`osm_date`) y `uv run nawi data check`
  verifica que los datos de entrada sean los del equipo: con los mismos datos, las cifras son
  idénticas en cualquier computadora (el modelo usa semilla fija).

## 6. Resultados en Trujillo (corrida 39)

| Cifra | Valor |
|---|---|
| Celdas evaluadas | 367 |
| Zonas rentables | 143 |
| Brecha en zonas rentables | ~87,700 clientes |
| Brecha sumando todas las celdas (incluidas las no rentables) | ~125,700 clientes |
| Zonas rentables a ≤ 15 min de Ag. La Esperanza | 39 (brecha ~28,300) |
| Zona n.º 1 desde Ag. La Esperanza | La Esperanza 7 |

## 7. Limitaciones

- **Sin validación con captaciones reales.** Llega con los datos históricos de prospección de la
  Caja o con el piloto.
- **196 provincias son pocas:** las diferencias entre modelos (401 vs. 415) son reales pero
  pequeñas.
- **Crédito registrado en la oficina:** el objetivo mezcla dónde se otorga el crédito con dónde
  vive el deudor; por eso se entrena por provincia.
- **«Ya atendidos» es una estimación** repartida por población y cercanía, no la cartera real.
- **Sin mora por zona:** no es pública. Se usa la pérdida real de la Caja ajustada por ingreso.
- **Ingreso y educación son promedios del distrito:** todas las zonas de un distrito comparten el
  valor.
- **OpenStreetMap está incompleto** en Trujillo: tiene casi todas las oficinas, pero pocos cajeros
  y ningún agente; la competencia y la cercanía al sistema financiero probablemente están
  subestimadas. Ninguna fuente abierta tiene cajeros y agentes (Overture Maps tiene menos); en el
  piloto se tomarían de la Caja.
- **Distancias en línea recta** (× 1.35 a 20 km/h), no por calles.
- **Alto Trujillo** (distrito creado en 2021) hereda el ingreso y la educación de El Porvenir.

## 8. Privacidad y ética

- **Sin datos personales:** todo es agregado por zona. El padrón de SUNAT solo se usa para contar
  contribuyentes activos por distrito.
- **k-anonimato:** no se publican agregados con menos de 10 clientes (`K_ANONYMITY=10`).
- **Inclusión financiera:** el control «Priorizar por» deja ponderar zonas con menos acceso al
  crédito, no solo las más rentables.
- **Riesgo:** priorizar solo por margen puede dejar fuera zonas de bajo ingreso; por eso la
  inclusión es parte explícita de la prioridad.

## 9. Cómo mejorarlo

1. Recalibrar con la **cartera de la Caja por zona y producto**: «ya atendidos» y la mora dejan de
   ser estimaciones.
2. Validar con **visitas y captaciones históricas** por zona.
3. **Tiempos de viaje reales** (OSRM) en vez de línea recta.
4. Un **modelo de propensión por producto** cuando haya suficientes visitas registradas.
