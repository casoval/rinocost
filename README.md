# RinoCost — app de presupuestos de construcción (Bolivia)

> **Este README es el ÚNICO documento del proyecto** (puesta en marcha, contexto, decisiones, estado y hoja de ruta).
> **Para quien retome el proyecto (persona o asistente de IA):** lee este archivo completo antes de tocar nada.
> Resume la visión, las decisiones ya tomadas con el usuario, lo que está hecho, lo que se verificó y lo que no,
> y lo que falta. Última actualización: 14 de diciembre de 2026 (recuperar la contraseña con un código; antes: 13 de diciembre de 2026 (registro con verificación de correo y datos personales; antes: 12 de diciembre de 2026 (foro de la comunidad, «Comunidad» aparte en el menú y vista previa del PDF con visor propio; antes: 10 de diciembre de 2026 (primer despliegue de la versión con cuentas en producción: sección 8.1; antes: datos de empresa, logo y diseños de formularios; papel y orientación de B-1/B-2; migraciones con Alembic)))).
>
> **Regla de oro al retomar:** no afirmes que algo funciona si no lo probaste. La sección 9 separa lo que el usuario
> ya vio funcionando en su computador de lo que solo pasó pruebas automáticas.

## Inicio rápido (Windows, CMD, dos ventanas)

```bat
:: Ventana 1: backend  (API en http://127.0.0.1:8000/docs)
cd /d C:\proyectos\presupuestos-app\backend
python -m venv .venv && .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
uvicorn app.main:app --reload

:: Ventana 2: frontend  (pantalla en http://localhost:5173)
cd /d C:\proyectos\presupuestos-app\frontend
npm install && npm run dev
```
Pruebas: `cd backend` y `python -m unittest discover -s tests` (882 pruebas con 15 saltadas sin los PDF de referencia; con `B1_PDF` y `ESP_PDF` definidos no se salta
ninguna). Base de datos desde cero: `python -m app.db.init_db --reset` (**borra todo**). Más detalle en la sección 8.

---

## 1. Qué es el producto

Una aplicación web para elaborar **presupuestos de obra y su cronograma** en Bolivia, pensada para presupuestistas,
ingenieros y constructoras que hoy usan PRESCOM, Kabal, ZARCO o Excel.

**Promesa central:** *«Subes la convocatoria (o armas tu proyecto) y en minutos tienes presupuesto, cronograma y el
Excel para presentar, con la libertad de Excel y rendimientos que se pueden justificar.»*

**Diferenciales buscados**
1. **Rendimientos trazables** (cada consumo/rendimiento dice de dónde sale: biblioteca, medido en obra, calculado,
   similar, comunitario, referencial, manual o pendiente). Las apps actuales suelen calcularlos «a ojo» o fijos.
2. **Automatización de la convocatoria:** importar el B-1 y las especificaciones técnicas en PDF, vincular los APU de
   la biblioteca del usuario (aunque los nombres difieran) y programar la obra.
3. **Control total del usuario:** la automatización propone, nunca impone; todo es editable.
4. **Modelo de cálculo del precio configurable:** del costo directo del APU al precio unitario (B-2 de licitación pública,
   obra privada, perfiles propios del usuario), con porcentajes y bases editables y una copia congelada por proyecto.
5. *(Planeado)* Flexibilidad tipo Excel (columnas y fórmulas propias), biblioteca pública colaborativa por regiones,
   importación de modelos IFC con visor 3D.

**Modelo de negocio (acordado, aún sin construir):** gratis + suscripción mensual en bolivianos (pago por QR o
transferencia al inicio). Planes: gratuito (pocos proyectos, marca de agua), profesional, equipo.

**Usuario que dirige el proyecto:** trabaja en Windows 10 con CMD, lo ejecuta en `C:\proyectos\presupuestos-app`, tiene
internet lento (~50 KB/s), prefiere pasos exactos para copiar y pegar, y pide «continuar» para avanzar de módulo en
módulo. Idioma: español (la interfaz, los mensajes y el código están en español).

---

## 2. Decisiones y principios (no se cambian sin hablarlo con el usuario)

**Datos y fuentes**
- **El B-1 manda.** Nombre, unidad, cantidad, orden y módulo de cada ítem salen solo del Formulario B-1 y quedan
  bloqueados. Las especificaciones técnicas **solo complementan** (recursos y datos técnicos).
- Las especificaciones se asignan a los ítems **por número de ítem**, no por nombre ni por número de módulo (los
  documentos reales no coinciden: la especificación dice «MOD-8» y el B-1 «M04» para el mismo módulo).
- La especificación dice **qué** recursos pide un ítem, **no cuánto**: las cantidades quedan pendientes.
- **Nunca se corrige nada en silencio.** Lo dudoso se reporta como alerta (error, advertencia, información) con su
  origen. Todo dato extraído de un PDF guarda su **página y fragmento original**.
- **Nunca se inventa un rendimiento EN SILENCIO.** Hay tres modos de armar el presupuesto con la misma regla de fondo:
  *nada de lo que no tiene fuente se hace pasar por dato real*.
  - **Manual** y **semi** (la cola de preguntas del modo semi aún no existe): lo que no tiene fuente queda `pendiente`; un
    APU con líneas pendientes no da precio al ítem hasta completarse.
  - **Automático** (`estimar=true` en «Vincular automáticamente»): nada queda vacío si las bibliotecas dan alguna base. Lo que
- **Complemento de IA** (planes de clase `ia`: «IA Inicial» 50 Bs → 55 créditos, «IA Plus» 100 Bs → 115, «IA Total» 200 Bs → 240; editables en Administración > Planes y precios): se contrata **aparte** del plan de la cuenta (una persona puede tener un plan y un complemento a la vez; cada clase reemplaza solo a la suya). Los créditos se entregan al empezar cada mes contratado, sin proceso programado: `backend/app/ia/plan_ia.py` los entrega al usar la IA (o al activarlo) y es seguro repetirlo (clave única por mes). No vencen. Cada suscripción guarda los créditos con que se vendió. Migración `0027`.
    falta se **estima** con medianas de tus APU y queda marcado con el **semáforo** (ver abajo), con su rango, sus muestras y una
    nota que lo explica. Si no hay ninguna base (biblioteca vacía), sigue pendiente: no se inventa de la nada.
- Cálculos en el **servidor** con `Decimal` (totales a 2 decimales, redondeo half-up). El navegador solo muestra.

**Modelo de cálculo del precio (costos indirectos)**
- El precio unitario del ítem sale de aplicar un **modelo de cálculo** al **costo directo** del APU (materiales, mano de obra,
  equipo). El modelo es un **dato (JSON)**: lista ordenada de secciones y pasos (cargas sociales, IVA de mano de obra,
  herramientas, gastos generales, utilidad, IT…); cada paso es un porcentaje sobre una base que solo puede citar valores
  anteriores (sin referencias circulares). Nunca `eval`.
- Cada **proyecto guarda una copia congelada** del modelo (como el APU): editarla no cambia los modelos base ni los
  perfiles; borrar un perfil no cambia los proyectos que lo usaron.
- Se elige al **crear el proyecto** y se puede **cambiar en cualquier momento** (al guardar se recalculan los ítems con APU).
  Un proyecto anterior sin modelo guardado sigue con precio = costo directo (no cambia solo).
- **Los porcentajes NO son normativos para la app.** El D.S. 0181 no define el Formulario B-2 ni esos porcentajes (vienen del
  DBC de cada convocatoria). Los valores iniciales salen de la planilla de referencia del usuario (proyecto Alonso de Ibáñez
  D-11) y de la tabla de rangos que él indicó; la app **avisa, no bloquea**, si un porcentaje sale del rango de referencia, y
  la nota del modelo dice que se confirme con el DBC.
- Un APU **incompleto sigue sin precio**: el modelo no inventa nada.
- **Perfiles propios** (`perfil_costos`): copias guardadas con nombre único **por cuenta** (dos personas pueden tener un perfil con el mismo nombre).

**Bibliotecas, precios y repositorio compartido** *(decidido el 26-27 nov; aún sin construir salvo el lector de la revista; ver sección 16)*
- Hay una **biblioteca básica** (la primera): los análisis de la «Revista Presupuesto y Construcción» (el usuario indica que
  tiene autorización), para que cualquiera pueda hacer su presupuesto desde el primer día. Sobre ella el usuario dueño del
  proyecto hará cambios a mano (empezando por la **unidad de medida** de cada ítem, que la revista no trae) y agregará **ítems
  nacionales, marcados solo como referencia**.
- El ítem guarda **solo el costo directo**: sus materiales, mano de obra y equipo con la cantidad por unidad. Cargas sociales,
  impuestos, gastos generales y utilidad **no se guardan**: los calcula el modelo de cálculo que elija cada usuario.
- Los **precios van aparte** del ítem, en **listas de precios por ciudad y fecha**, enlazadas a los materiales, la mano de obra y
  el equipo, y alimentadas por las **cotizaciones** que haga el dueño del proyecto (y, luego, los usuarios). Un mismo ítem se
  puede costear con la lista de La Paz, de Santa Cruz, etc.
- **Cada usuario puede tener sus propias bibliotecas de ítems y listas de precios**, y **publicarlas**; los demás **eligen** cuál
  les convence más. Un usuario puede **usar** una biblioteca publicada (solo lectura, aparece en su buscador) o **bajarla a su
  base** (copia propia, editable e independiente, que recuerda de cuál viene).
- **Publicar y descargar bibliotecas es gratis.**
- **Cada usuario crea lo suyo, sin obligarlo a importar:** bibliotecas vacías, **ítems**, y también sus propios **materiales, mano de
  obra y equipo** (cada recurso con su unidad). Dentro de un ítem puede **elegir un recurso de su biblioteca o escribirlo con
  libertad**; lo que escribe y no existe **se agrega solo** a su biblioteca de materiales / mano de obra / equipo con su unidad.
- **Unidades:** hay unidades predefinidas por tipo (material: Kg, Pza, Glb, Rollo, m…; mano de obra y equipo: Hr, Día…; ítem: m2,
  m3, Pza…), pero el usuario **puede elegir o escribir cualquiera**; la nueva se guarda en «sus unidades» de ese tipo. Kg, kg y KG son
  la misma unidad (se muestra la del catálogo). Al **importar** nunca se cambia el texto original: solo se registran las unidades nuevas.
- **Grupos:** el usuario puede agrupar sus ítems en grupos (capítulos) y subgrupos, si quiere; es opcional. Borrar un grupo no borra
  ítems.
- Lo privado es privado: sus proyectos, bibliotecas, listas, cotizaciones y perfiles de cálculo no los ve nadie si no los publica.
- Nunca se mezcla en silencio: si falta el precio en la ciudad elegida, se muestra de dónde sale el que se usa.

**Modos de recursos** (se elige por proyecto, se puede cambiar por ítem)
- `pliego`: solo los recursos que pide la especificación (si la biblioteca tiene el mismo recurso, se toma su
  cantidad y precio; el origen del recurso sigue siendo «pliego»).
- `biblioteca`: el APU del usuario tal cual; se **avisa** (sin cambiar nada) lo que el pliego pide y el APU no incluye.
- `hibrido` *(por defecto)*: el APU del usuario **más** lo que el pliego pide y falta, como pendiente.
- Si no hay APU en la biblioteca, se usa el pliego y se avisa.

**Vinculación con la biblioteca**
- El APU se **copia** al ítem (editarlo no altera la biblioteca).
- La **unidad del B-1 filtra**: un APU en otra unidad nunca pasa de confianza «baja».
- Una **especificación crítica distinta** (espesor, DN, diámetro, AWG, dosificación…) impide la confianza «alta».
- Solo la confianza **alta** se aplica sola; media y baja las confirma la persona.
- Lo que la persona confirma a mano se **recuerda** (tabla `equivalencia`); lo automático **no** se recuerda.

**Semáforo único de confianza** (`matching/semaforo.py`; reemplaza las dos escalas anteriores, alta/media/baja y
exacta/equivalente/supuesta, que siguen existiendo internamente)
- 🟢 **verde**: dato real (el mismo recurso, equivalencia confirmada, o lo escribió la persona).
- 🟡 **amarillo**: suposición (nombre o APU parecido; cantidad tomada de otro APU de la biblioteca; precio de otras líneas del recurso).
- 🟠 **naranja**: estimación estadística (mediana de tus APU con la misma unidad que el ítem; rango y nº de muestras guardados).
- 🔴 **rojo**: sin respaldo (mediana con otra unidad o solo por tipo de recurso). Revisar.
- El ítem hereda el color de su línea menos confiable. `resumen_confianza` del proyecto da ítems y monto por color; el Excel trae
  la columna «Confianza» y la hoja «Supuestos». El cronograma avisa cuando usa horas de mano de obra estimadas.
- Lo que la persona escribe nunca se pisa: al editar una cantidad o un precio desaparece su estimación; si la línea conserva otra
  parte estimada, queda anotada como «editada» y «Vincular automáticamente» no la rehace.
- Cada ítem se procesa aislado: si uno falla, se informa y los demás siguen.

**Los tres modos de armar el presupuesto** (botones en «Armar APU»)
- **Automático:** pone precio a todo; lo que no encuentra lo estima y lo marca con el semáforo.
- **Semi:** vincula solo lo seguro y NO estima; todo lo que no es verde aparece como **pregunta**, de mayor a menor impacto
  (`services/preguntas.py`). Las preguntas se calculan del estado actual del proyecto (no se guardan; solo las omitidas):
  - *ítem*: ¿con qué ítem de tus bibliotecas se arma? (sin APU, o vinculado con confianza media o baja);
  - *recurso*: ¿qué recurso de tu biblioteca es «Pintor»? Se responde una vez para todo el proyecto y se recuerda como equivalencia;
  - *precio*: ¿cuánto cuesta «Hormigonera»? Una vez para todo el proyecto, con la propuesta estadística como opción;
  - *cantidad*: una tarjeta por ítem con las cantidades que faltan o son suposición, con propuesta y rango.
  Lo respondido queda verde y el automático no lo pisa. «Resolver el resto en automático» estima lo que siga pendiente sin tocar
  lo respondido (`POST /proyectos/{id}/completar-con-estimaciones`).
- **Manual:** el sistema no decide nada; se arma cada ítem con el buscador de «Ver detalle».
- **Memoria de confirmaciones** (tabla `confirmacion`, para TODOS los proyectos): precios de recursos y cantidades de un recurso en
  un ítem igual. Se usa como dato verde en cualquier modo y ya no se pregunta; se revisa y borra en «Bibliotecas → Lo que has
  confirmado». Las equivalencias de recursos y de ítems ya eran globales.
- Una línea sin cantidad o sin precio es **pendiente** y no tiene color (antes podía salir verde si tenía precio exacto).

**Bibliotecas: prioridad, ranking y buscador**
- Cada biblioteca tiene un **número de prioridad** (1 = la primera que se consulta; se edita en «Mis bibliotecas»). Si el mismo
  recurso o ítem está en varias, gana la de menor número.
- **Ranking por completitud** (`matching/ranking.py`): el nombre manda; solo entre APU que se parecen igual (misma confianza y a
  menos de 0.10 puntos) gana, en este orden, el que trae más recursos del pliego, el que tiene más líneas con cantidad y precio,
  la biblioteca de menor número y el nombre más parecido. Un vínculo confirmado antes nunca se reordena. Cada candidato explica
  sus criterios.
- **Modos de recursos:** *Solo el pliego* (los recursos del pliego; unidad, precio y cantidad salen de las bibliotecas),
  *Híbrido* (el APU más parecido y completo + lo que el pliego pide y falta) y *Solo biblioteca* (solo lo de las bibliotecas).
  En «Solo biblioteca», si no hay un ítem parecido, **el ítem queda sin vincular y se avisa** (también en modo automático): lo
  decide la persona.
- **Buscador en cada ítem** («Ver detalle»): (1) busca ítems parecidos en las bibliotecas mientras se escribe, muestra sus recursos
  y deja elegir cuáles añadir o usarlo completo; (2) en cada categoría (material, mano de obra, equipo) busca recursos sueltos con
  su precio, la biblioteca de origen y la cantidad típica por unidad del ítem (↑ ↓ Enter para añadir, Esc para cerrar).
  Lo que se añade desde aquí es decisión de la persona (verde); si el ítem ya tenía ese recurso, se completa o se reemplaza su
  estimación en lugar de duplicarlo.

**Cronograma**
- La duración sale de la **mano de obra del APU**; solo se programan ítems con toda su mano de obra con cantidad.
- Hitos por módulo (fecha límite): se avisa el atraso en días hábiles.
- **Plazo máximo** de la obra en **días calendario o días hábiles** (a elección) y **objetivo**: usar las personas indicadas,
  cumplir el plazo con la menor gente, terminar lo más rápido posible, o menor costo total (necesita costo por día de obra).
  Solo se acelera la **ruta crítica**.
- **Métodos de cálculo** (la pantalla los presenta como tarjetas y dice qué indicas tú, qué calcula el programa y qué no se usa):
  *Por tiempo* (plazo obligatorio; personas, tope y secuencia automáticos), *Por costo* (costo por día obligatorio), *Por velocidad*
  (lo más rápido hasta el tope) y *Manual* (tus personas, sin optimizar).
- **Por tiempo = modo automático**: el programa decide solo las **personas de cada actividad** y el **tope por actividad**
  (esos campos se bloquean), parte de 1 persona por actividad, suma gente solo donde acorta la ruta crítica y quita la que sobra.
  Si es imposible, dice cuál es el mínimo real (esperas del pliego, etapas en serie o tope de cuadrilla).
- **Predecesoras por lógica constructiva** (secuencia «Lógica constructiva», obligatoria en modo automático): demolición → obra
  gruesa → instalaciones → revoques, cielos y pisos → carpintería → pintura → artefactos → limpieza. La etapa se deduce de las
  palabras del nombre del ítem (sin palabra clave se mira el nombre del módulo y, si tampoco dice nada, hereda la del ítem anterior; los acabados como la
  cajonería dependen solo del mesón y la campana extractora va al final); cada ítem espera a los de la etapa anterior y los de
  una misma etapa se hacen a la vez. Las predecesoras **se ven y se editan** en la tabla (N° de ítem, separados por coma; vacío =
  sin predecesoras); si forman un ciclo se avisa. Las ediciones viajan al PDF y al Excel.
- Secuencia manual «Frentes de trabajo» (N frentes fijos, cada uno en serie) sigue disponible, sin cálculo automático.
- **PDF del cronograma con diseño tipo MS Project** (tabla + Gantt, ruta crítica en rojo, flechas de dependencia), en pestaña nueva.

**Tecnología:** FastAPI + SQLAlchemy 2 (SQLite por defecto; PostgreSQL opcional) + React 18 + TypeScript + Vite.
Migraciones con **Alembic** (`backend/alembic/`): todo cambio de esquema es una revisión versionada; al arrancar la app se aplican
solas (ver sección 8). Ya no se usa `create_all` ni `_agregar_columnas_faltantes`.

---

### Códigos, grupos, fechas y correcciones (dic. 2026) — [POR PROBAR] en pantalla

- **Opcionales:** código, grupo y fecha en ítems y recursos de biblioteca. Los códigos nuevos siguen el patrón existente (`cod-0001` → `cod-0002`); sin patrón no se inventa.
- **Dos códigos distintos:** el SICOES (`item.codigo`, solo propuestas virtuales) y el interno de la biblioteca (`item.codigo_interno`).
- **Fecha de precio** (`apu_linea.fecha_precio`): cambia al cambiar el precio; desde 6 meses se avisa en el análisis. «Ajustar presupuesto» no la renueva.
- **Ítems importados (B-1 / F-100):** siguen bloqueados; «Corregir» permite arreglar errores de lectura y «Restaurar» devuelve lo leído (`item.original`). Cambio acordado a «el B-1 manda».
- **Guardar en biblioteca:** un botón en el proyecto, con revisión de ítems y recursos (nuevo, igual, parecido, precio distinto) antes de guardar.
- **Excel de biblioteca:** hojas B-1, B-2 y «Biblioteca» (la única que se reimporta).

## 3. Estado actual: resumen

Estado de cada módulo: **[HECHO]** implementado y con pruebas automáticas · **[POR PROBAR]** implementado, falta que el
usuario lo pruebe en su computador · **[PENDIENTE]** no existe.

| Módulo | Estado |
|---|---|
| Página principal y comunidad (publicar, ver sin cuenta, llevar a mi cuenta todo o una parte, calificar, comentar) | [HECHO] con pruebas automáticas del servidor y una prueba de humo en jsdom; visto en un navegador real (Chromium) |
| Comunidad: perfil (alias, foto, ciudad), datos de precios por publicación, reportes de usuarios y ventana propia | [HECHO] con pruebas automáticas y recorrido en Chromium; [POR PROBAR] por ti con datos reales |
| **Foro de la comunidad** (temas por categoría, respuestas, «me sirvió», marcar la respuesta que resolvió, cerrar, editar, borrar, reportar y moderar) | [HECHO] con 23 pruebas de servidor (`test_foro.py`) y recorrido en Chromium real (crear tema, responder, marcar solución, lista, móvil); [POR PROBAR] por ti con gente real |
| **«Comunidad» fuera de las secciones del menú** (botón-portal propio, con flecha de salida) | [HECHO] visto en Chromium con la barra simple; [POR PROBAR] por ti con la cinta, el menú a la izquierda y los demás estilos (Moderno, Bob, Plano, Neón, Brutal) |
| **Vista previa de «Diseño de formularios» con visor propio (pdf.js)**: la hoja se ve completa | [HECHO] visto en Chromium real; [POR PROBAR] por ti en Edge/Chrome de Windows
| Lector del Formulario B-1 (PDF) con doble lectura y alertas | [HECHO] y visto por el usuario en pantalla |
| Lector de especificaciones técnicas (recursos, datos técnicos, cruce con el B-1) | [HECHO] y visto por el usuario en pantalla |
| Base de datos (proyectos, módulos, ítems, alertas, especificaciones, bibliotecas, APU, equivalencias) | [HECHO]; el usuario corrió pruebas con SQLAlchemy 2.1 |
| Edición de precio directo por ítem + totales por módulo/proyecto | [HECHO] y visto por el usuario |
| Importación de bibliotecas de APU desde Excel (+ plantilla descargable) | [POR PROBAR] en pantalla |
| Motor de coincidencia + modos de recursos + vinculación automática y manual | [POR PROBAR] en pantalla (el modo «solo pliego» sí lo vio) |
| Edición de las líneas del APU (cantidad/rendimiento, precio, origen), agregar/quitar recursos, precios por recurso | [POR PROBAR] |
| Cronograma (duraciones, secuencia, ruta crítica, esperas del pliego, hitos por módulo, diagrama) | [POR PROBAR] |
| Cronograma: plazo máximo (calendario/hábiles), objetivos de tiempo óptimo, comparador de opciones y PDF tipo Project | [POR PROBAR] en pantalla; backend y PDF con pruebas automáticas (PDF revisado a ojo en imagen) |
| Exportación a Excel (B-1 con precios y literal, resumen, APU, recursos, cronograma) | [POR PROBAR] |
| **Datos de la empresa y del profesional + logo** (Configuración): se guardan en el servidor (tabla `perfil_empresa`, migración `0002`), con varios teléfonos; reemplazan a los 4 datos que antes solo vivían en el navegador y que se ofrecen al abrir la pantalla por primera vez | [POR PROBAR] pruebas de API y de servicio + recorrido en Chromium real (guardar, subir logo, comprobar en el servidor). El usuario aún no lo ha visto |
| **Diseño de formularios** (menú Ajustes → «Diseño de formularios»): tipo de letra y tamaños, colores, fondo de hoja, filas alternadas, grosor de líneas, márgenes, encabezado y pie con tres textos y variables (`{empresa}`, `{telefonos}`, `{pagina}`, `{paginas}`…), logo (izquierda/centro/derecha), marca de agua de texto o de logo, firma del proponente al final del B-1; 13 diseños de la app (Clásico, Licitación, Sobrio, Ejecutivo, Elegante, Moderno, Ingeniería, Obra verde, Técnico, Minimalista, Alto contraste, Confidencial, Borrador) y los propios que se guardan con nombre; 11 tipos de letra (Arial, Calibri, Segoe UI, Verdana, Trebuchet, Arial Narrow, Times, Georgia, Palatino, Courier, Consolas); color de las barras del cronograma; se aplica también al **PDF del cronograma** (y a las barras del cronograma en Excel); vista previa en vivo; se elige al descargar | [POR PROBAR] 40 pruebas nuevas (PDF y Excel) + recorrido en Chromium real contra el backend real + PDF y Excel revisados en imagen (el Excel, impreso con LibreOffice). La vista previa en vivo no se pudo ver en el navegador de pruebas (sin visor de PDF): solo se comprobó que cada petición responde un PDF. El usuario aún no lo ha visto |
| **Papel y orientación de B-1 y B-2** (menú «Descargar» y ventana de la hoja B-2): carta, A4, oficio y doble carta; vertical u horizontal; en PDF y en Excel; la elección se recuerda en el navegador | [POR PROBAR] 12 pruebas nuevas (tamaño real de cada página, contenido sin recortes, API y Excel) + recorrido en Chromium real contra el backend real (menú, URL y petición con las opciones) y PDF revisados en imagen. **No se abrió el Excel en Excel/LibreOffice**: solo se comprobó la configuración de página escrita en el archivo. El usuario aún no lo ha visto |
| Modelo de cálculo del precio (B-2 público, privado simple, solo costo directo): motor, validación, desglose por ítem, Excel con indirectos | [POR PROBAR] 150 pruebas + API probada con cliente de prueba; reproduce las 17 hojas B-2 de la planilla de referencia |
| Perfiles de cálculo propios (guardar, actualizar, eliminar) y elegir el cálculo al importar el proyecto | [POR PROBAR] |
| Menú lateral ordenado: botón «Nuevo proyecto», lista de proyectos con filtro, secciones Recursos y Ajustes | [POR PROBAR] compila; el flujo se probó con un navegador simulado (jsdom) contra el backend real; nunca visto en un navegador de verdad |
| **Proyecto en blanco** (menú → «Nuevo proyecto» → «Proyecto en blanco»): nombre, cliente, ubicación, notas y modelo de cálculo; módulos propios; ítems escritos a mano o traídos de las bibliotecas con su APU copiado | [POR PROBAR] 24 pruebas de API + prueba de pantalla con jsdom (no incluida en el repo) |
| **Reordenar** (▲▼ en módulos e ítems propios, y «Mover a…» otro módulo) y **Duplicar proyecto** (copia completa: módulos, ítems, APU con sus líneas, modelo, avisos) | [POR PROBAR] 14 pruebas de API + prueba de pantalla con jsdom (no incluida en el repo) |
| **Editar datos del proyecto** (nombre, cliente, ubicación, notas) en proyectos importados y en blanco | [POR PROBAR] |
| Control de propuesta vs. precio referencial (regla del 85 %, garantías) | [HECHO] backend; **ya se ve en pantalla dentro de «Ajustar presupuesto»** (barra 85 % / 100 %); falta usar antigüedad (art. 16) y anticipo (art. 19) |
| **Ajustar presupuesto** (botón en la cabecera del proyecto): precio referencial guardado en el proyecto; meta (bajar/subir %, monto, «menor que», quedar bajo el referencial); palancas con casilla (precios, rendimientos, porcentajes del modelo, un recurso puntual, ítems que se dejan fuera); simulación en tiempo real antes/después; aplicar con copia previa | [POR PROBAR] 29 pruebas de backend + recorrido en Chromium real contra el backend real (abrir, simular, aplicar, copia); el usuario aún no lo ha visto |
| Cuentas de usuario (registro, ingreso, datos privados por usuario) | [PENDIENTE] (sección 16, etapa A) |
| Lector de la «Revista Presupuesto y Construcción» (PDF → biblioteca en Excel con informe de validación) | [POR PROBAR] 16 pruebas con páginas sintéticas; **sugiere la unidad de cada ítem** (confianza alta/media/baja); sobre el PDF real: 420 APU, 2.614 líneas, 419 con precio idéntico al impreso; el usuario aún no lo ha corrido |
| **Editor de bibliotecas** (Bibliotecas → «Abrir y editar»): bibliotecas vacías, grupos, ítems, líneas, catálogos de materiales / mano de obra / equipo con unidades, recursos libres que se agregan solos, traer recursos de otras bibliotecas | [POR PROBAR] 16 pruebas de API + 2 pruebas de pantalla con navegador simulado contra el backend real (no incluidas en el repo); el usuario aún no lo ha visto |
| Catálogo de unidades por tipo (predefinidas + propias) | [POR PROBAR] |
| **Calculadoras de rendimientos** (botón «Calculadoras» en el detalle del ítem; diez pestañas en cinco grupos: *Hormigón y morteros* (mezclas con ciclópeo y resistencia, acero, encofrado), *Acabados* (pintura y cobertura, piezas y muros, adhesivos y capas), *Estructuras* (perfiles de acero y madera en pies tablares), *Obra y equipos* (tierras y equipos, cuadrilla) y *General* (razón entre recursos)). Opcionales: proponen cantidades con su fórmula y nada cambia en el APU hasta «Aplicar». Cada supuesto muestra si es tuyo, del pliego (con página) o por defecto; con supuestos por defecto la línea queda **naranja** con el rango que dan las fuentes, y al confirmarlos pasa a **verde**. Junto a cada referencia se muestra **lo que dicen tus bibliotecas** (mínimo, mediana, máximo y los APU) | [POR PROBAR] 119 pruebas de cálculo y API; pantalla probada en Chromium sin ventana con 4 guiones de extremo a extremo (`tools/ui_calculadoras/`: pliego → cálculo → aplicar → semáforo; 78 comprobaciones); **sin probar con datos reales de usuarios**; las cifras de la norma se verificaron contra las páginas impresas del PDF entregado; los valores por defecto son teóricos y de fuentes de otros países |
| Listas de precios por ciudad y cotizaciones | [PENDIENTE] (sección 16, etapa C); mientras tanto cada recurso tiene un `precio_referencia` |
| Publicar, elegir, usar y bajar bibliotecas entre usuarios | [PENDIENTE] (sección 16, etapa E) |
| Planes y cobros | [PENDIENTE] |
| **Modelos IFC (BIM), fase 1:** subir un .ifc a un proyecto, leer elementos y las cantidades que el archivo trae (convertidas a SI), resumen por clase/tipo/nivel, listado con filtros, avisos | [POR PROBAR] 15 pruebas con un IFC sintético en mm; nunca probado con un modelo real de tercero. **Sin visor 3D todavía** y sin vincular a ítems |
| **IFC en el navegador: pantalla «Modelo BIM»** (pestaña del proyecto): elegir .ifc, progreso, cancelar, lista de modelos, avisos, resumen por clase/tipo/nivel y tabla de elementos con filtros. Importación por lotes (servidor) y extractor web-ifc en un Worker (el archivo no se sube) | [VERIFICADO con modelos sintéticos] 21 pruebas de servidor + 17 del extractor (contra Python en 7 modelos de casos difíciles) + prueba de la pantalla en Chromium real (importar, repetido, archivo inválido, cancelar, cambiar de pestaña a mitad, filtros, quitar, modo oscuro; modelo de 30 000 elementos). **Nunca probado con un IFC real de tercero.** Aún sin visor 3D ni vínculo con ítems |
| **IFC: vínculos con ítems y comparación con el B-1** (sección «Comparar con el B-1»): un vínculo es una regla (filtro por clase/tipo/nivel/material/elementos + qué cantidad sumar + factor) que se recalcula con el modelo; semáforo contra el B-1, cobertura («qué falta vincular») y «usar la cantidad del modelo» solo en ítems propios | [VERIFICADO con modelos sintéticos] 33 pruebas de servidor (números verificados a mano con la casa de prueba) + prueba de pantalla en Chromium real. **Nunca probado con un IFC real ni con un presupuesto real de B-1.** Sin sugerencias automáticas de vínculos |
| **IFC: visor 3D** (sección «Visor 3D»): three.js + geometría de web-ifc en un Worker; seleccionar tocando, sumar cantidades de lo elegido, filtrar por nivel/clase, aislar, vistas, colores por clase o por estado de la comparación, vincular lo seleccionado | [VERIFICADO con modelos sintéticos, en renderizador por software] 27 comprobaciones en Chromium real (selección por píxel, colores medidos, filtros, encuadre) + modelo de 5 000 elementos. **Nunca probado con un modelo real (miles de triángulos por elemento), ni con una tarjeta gráfica real, ni en Firefox/Safari/móvil** |
| **Propuesta virtual (SICOES / RUPE)** (menú → «Nuevo proyecto» → «Propuesta virtual»): crea el proyecto desde el **Excel del Formulario 100** (volúmenes con el **código SICOES** de cada ítem, CUCE y objeto); el proyecto queda con `modalidad = virtual`. «Descargar → Propuesta virtual (RUPE)»: *Verificar para el RUPE* y descarga de **B-3** (materiales, mano de obra, maquinaria), **FORM_CANTIDADES** (hojas por tipo, grupos `>código`) y una hoja de **control** (factores de incidencia, precio por ítem desglosado como el RUPE, revisión) | [POR PROBAR] 14 pruebas nuevas (`tests/test_propuesta_virtual.py`; con `FORM100_XLSX` definido se prueba también el Excel real: 131 ítems). Estructura de los Excel copiada de los ejemplos del RUPE. **Nunca importado en el RUPE de verdad**: ver «Supuestos por confirmar» en la sección 10 |
| Todo lo demás de la sección 11 | [PENDIENTE] |

> **Entrega de los cambios del 26-nov:** se entregaron como el parche `menu-lateral-y-costos.patch` (aplicar con
> `git apply` desde la raíz del repo). Se hicieron sobre una copia del repositorio de GitHub `casoval/rinocost` (un solo
> commit al momento de revisarlo); **confirmar con el usuario que el parche se aplicó** antes de dar por hecho que está en
> su copia.

---

## 4. Arquitectura y estructura del repositorio

```
presupuestos-app/
├─ README.md                     este archivo (único documento del proyecto)
├─ docker-compose.yml            PostgreSQL opcional
├─ backend/
│  ├─ requirements.txt
│  ├─ alembic.ini, alembic/   migraciones (env.py, versions/0001_esquema_base.py)
│  ├─ app/
│  │  ├─ main.py                 FastAPI: arranque, GET /, GET /salud, POST /importar/b1 (vista previa sin guardar); incluye los routers
│  │  ├─ schemas.py              modelos Pydantic de entrada/salida de la API
│  │  ├─ static/index.html       pantalla simple de vista previa del B-1 (anterior al frontend React)
│  │  ├─ api/                    rutas: proyectos.py, bibliotecas.py (incluye el editor), modelos.py (modelos y perfiles), unidades.py, subida.py (lectura segura)
│  │  ├─ services/               proyectos.py (guardado, totales, salida), apu.py (vinculación, edición de líneas,
│  │  │                          precios por recurso), bibliotecas.py, editor_biblioteca.py (crear/editar bibliotecas, grupos, recursos, ítems y
│  │  │                          líneas), unidades.py (catálogo de unidades), cronograma.py,
│  │  │                          costos.py (modelo del proyecto, recálculo, perfiles, resolver clave)
│  │  ├─ db/                     base.py, session.py, models.py, init_db.py (crea tablas y siembra regiones de Bolivia)
│  │  ├─ importers/              b1_parser.py, spec_parser.py, biblioteca_excel.py, presnet_parser.py  (lectores de documentos)
│  │  ├─ matching/               texto.py (normalización y specs críticas), motor.py (sugerir/emparejar),
│  │  │                          apu_modos.py (pliego/biblioteca/híbrido y costo)
│  │  ├─ costos/                 modelo.py (motor: ModeloCostos/Seccion/Paso, validar_modelo, calcular), predefinidos.py
│  │  │                          (bolivia_b2, privado_simple, costo_directo), control.py (85 %, garantías)
│  │  ├─ rendimientos/           calculadoras OPCIONALES (la persona decide si aplica el resultado): comun.py (supuestos con origen y rango), acero.py + norma_nb1225001.py + referencia_acero.py,
│  │  │                          mezclas.py (con ciclópeo), resistencia.py (cemento por f'c), cobertura.py, piezas.py (piezas, muros, perfiles), capa.py (adhesivos y capas), encofrado.py,
│  │  │                          tierras.py (equipos, transporte, banco/suelto/compactado), perfiles.py (acero estructural), madera.py (pies tablares), razon.py, cuadrilla.py,
│  │  │                          biblioteca.py (lo que dicen TUS bibliotecas), pliego.py (datos técnicos del pliego → valores precargados)
│  │  ├─ cronograma/             motor.py (cálculo), puente.py (APU → actividades), optimizador.py (plazo y objetivos), logica.py (etapas y predecesoras constructivas)
│  │  └─ exportadores/           excel.py, pdf.py (B-1 y B-2), pdf_cronograma.py, papel.py (papel y orientación), diseno.py (diseño: letra, colores, encabezado, pie, marca de agua, firma; predefinidos), ejemplo.py (proyecto de muestra para la vista previa), letras.py (importe en letras)
│  └─ tests/                     42 archivos, 882 pruebas (ver sección 8)
└─ frontend/
   ├─ package.json, vite.config.ts (proxy /api → http://127.0.0.1:8000), tsconfig.json
   └─ src/
      ├─ App.tsx                 estructura general: menú lateral + vista activa; selector de cálculo al importar el B-1
      ├─ api.ts, types.ts        cliente de la API y tipos (espejo de schemas.py)
      └─ components/             ProyectoVista (tabla, paneles), DetalleItem (APU, desglose del precio, candidatos, pliego),
                                 CeldaPrecio (celda numérica editable), Cronograma,
                                 MenuLateral, Bibliotecas, EditorBiblioteca (grupos, ítems, líneas y catálogos de recursos), Modelos (modelos base y perfiles), ModeloProyecto (editar el
                                 cálculo del proyecto, guardar como perfil), Configuracion (datos de la empresa)
```

**Flujo de datos:** PDF/Excel → lector (módulo `importers`) → servicio guarda en la base → `a_proyecto_out()` arma la
salida JSON (con totales calculados) → React la muestra. Las ediciones llaman a un endpoint, el servidor recalcula y
devuelve el proyecto completo.

**Módulos puros (sin base de datos) — se pueden probar en cualquier entorno:** `importers/*`, `matching/*`,
`cronograma/*`, `exportadores/*`. Los servicios y la API sí necesitan SQLAlchemy/FastAPI.

---

## 5. Modelo de datos (tablas)

`region` (jerárquica; se siembra Bolivia + 9 departamentos) · `proyecto` (nombre, archivo B-1, `modo_recursos`,
`region_id` sin uso aún) · `modulo` · `item` (campos del B-1 bloqueados, `modo_precio`: pendiente | directo | apu,
`precio_unitario`, `apu_id`, `vinculo_confianza`, `vinculo_confirmado`) · `especificacion_item` ·
`requisito_recurso` (lo que pide el pliego, con página y fragmento) · `dato_tecnico_item` · `alerta_importacion`
(`origen`: b1 | especificaciones | apu) · `biblioteca` · `recurso` (catálogo por biblioteca) · `precio_recurso`
(**sin uso todavía**; previsto para precios por región y fecha) · `apu` (de biblioteca **o** copia de un proyecto) ·
`apu_linea` (tipo, cantidad = consumo/rendimiento **por unidad del ítem**, precio, `origen_dato`:
pliego | biblioteca | ambos | manual, `origen_rendimiento`, `requerido_por_pliego`, `estado`: completo | pendiente) ·
`equivalencia` (clave del ítem → APU confirmado) · `perfil_costos` (nombre único, descripción, `definicion` JSON del modelo
de cálculo). `proyecto.modelo_costos` (JSON, nullable): copia congelada del modelo; `None` = solo costo directo. · `unidad` (tipo:
material | mano_obra | equipo | item, símbolo, clave normalizada, `predefinida`; única por tipo y clave) · `grupo_apu` (grupos y
subgrupos de una biblioteca) · `apu.grupo_id` · `recurso.precio_referencia` (precio con el que se propone el recurso al agregarlo
a un ítem; se reemplazará por las listas de precios).

Un ítem hoy pertenece a **un solo módulo** (no se modela «el mismo ítem en varios módulos»).

---

## 6. API (prefijo `/proyectos` y `/bibliotecas`)

Proyectos: `GET ""` · `POST /importar-b1` · `GET /{id}` · `DELETE /{id}` · `POST /{id}/especificaciones` ·
`PATCH /items/{id}/precio` · `GET /items/{id}/candidatos` · `POST /items/{id}/vincular` · `POST /{id}/vincular-auto` ·
`POST /items/{id}/lineas` · `PATCH /apu-lineas/{id}` · `DELETE /apu-lineas/{id}` · `POST /{id}/precio-recurso` ·
`POST /{id}/cronograma` · `POST /{id}/cronograma/pdf` (PDF tipo Project, inline) · `POST /{id}/exportar` (devuelve .xlsx; cuerpo `{cronograma?, solo?, papel?, orientacion?}`) ·
`GET /{id}/pdf/{b1|b2}?papel=&orientacion=&diseno=` y `GET /items/{id}/pdf-b2?papel=&orientacion=&diseno=` (PDF inline; `diseno`: `predefinido:<codigo>` o `propio:<id>`, sin él el Clásico). `POST /{id}/cronograma/pdf` y `/cronograma/pdf/plan` aceptan `diseno` (sin él, el cronograma de siempre).
Configuración (router `api/configuracion.py`): `GET|PUT /configuracion/empresa` (nombre, NIT, dirección, ciudad, hasta 8 teléfonos, correo, web, eslogan, profesional: nombre, cargo, registro) · `PUT|GET|DELETE /configuracion/empresa/logo` (PNG o JPG, ≤ 1 MB y ≤ 4000 px; se valida el contenido) · `GET /disenos` (predefinidos + propios + variables de texto) · `POST /disenos` · `PUT|DELETE /disenos/{id}` · `POST /disenos/vista-previa` (PDF del diseño que se está editando, sin guardarlo). `papel`: `carta` (predeterminado) · `a4` · `oficio` (8,5 × 13 pulg.) · `doble_carta` (tabloide 11 × 17); `orientacion`: `vertical` (PDF) · `horizontal`; en el Excel, sin `orientacion` cada hoja conserva la suya.
Proyectos en blanco y su edición: `POST ""` (cuerpo `{nombre, entidad?, ubicacion?, notas?, modelo?}`) · `PATCH /{id}` (nombre, entidad,
ubicación, notas) · `POST /{id}/modulos` · `PATCH|DELETE /modulos/{id}` · `POST /modulos/{id}/items` · `POST /modulos/{id}/items/desde-biblioteca`
(`{items:[{apu_id, cantidad?}]}`: cada ítem nace con el nombre y la unidad del APU y con una copia de su análisis) · `PATCH|DELETE /items/{id}` ·
`POST /modulos/{id}/mover` y `POST /items/{id}/mover` (`{direccion: arriba|abajo}`; el ítem también admite `{modulo_id}` para pasar al final de otro módulo del mismo proyecto) ·
`POST /{id}/duplicar` (`{nombre?}`; sin nombre queda «X (copia)») ·
**Ajuste a un precio referencial:** `POST /{id}/ajuste/simular` (no guarda nada) y `POST /{id}/ajuste/aplicar` (cuerpo `AjusteIn`: `meta{tipo,direccion,valor}`, `palancas{clave:{activa,pct?,valor?}}`, `recursos[]`, `items_excluidos[]`, `precio_referencial?`, `copia_previa`); `PATCH /{id}` ahora acepta `precio_referencial` (vacío lo quita). ·
`GET /buscar-apus-biblioteca?q=&biblioteca_ids=` (busca ítems de las bibliotecas sin necesitar un ítem de referencia).
**Regla:** lo que viene del B-1 sigue bloqueado: sus ítems no se editan, no se borran ni se mueven, y un módulo con ítems del B-1 no se renombra ni se borra
(422 con el motivo). Sí se pueden agregar módulos e ítems propios a un proyecto importado (quedan con `origen = manual` o `biblioteca`).
Bibliotecas: `GET ""` · `GET /plantilla.xlsx` · `POST /importar-excel` · `GET /{id}/apus?modelo=` (con `modelo` cada ítem trae su `precio` con ese cálculo) · `DELETE /{id}`.
Llevar y traer (`services/intercambio.py`): `GET /{id}/exportar.xlsx` (mismo formato que se importa) · `POST /{id}/fusionar-excel` (suma los ítems de un Excel a una biblioteca existente; los repetidos —mismo nombre y unidad— se omiten y se avisan) · `GET /{id}/apus-de-otras?q=` y `POST /{id}/apus/copiar` (`{apu_ids}`; copia independiente, reutiliza los recursos que ya existen) · `POST /orden` (`{ids}`: la primera queda con prioridad 1, la siguiente 2…) · `GET /{id}/buscar?q=&tipo=item|material|mano_obra|equipo&alcance=todas|<id>` (busca en todas las bibliotecas o en una y marca lo que esta ya tiene) · `GET /{id}/recursos` ahora trae `en_items` (los ítems donde se usa cada recurso) · `GET /apus/{id}/calculo?modelo=` (costo directo por tipo, cada paso del modelo y el precio; `completo=false` si faltan datos).
Proyectos (cálculo): `POST /importar-b1` acepta el campo de formulario opcional `modelo` (`predefinido:<codigo>` | `perfil:<id>`;
sin él, B-2 de Bolivia; 404 si no existe) · `PUT /{id}/modelo-costos` (cuerpo = modelo; valida, guarda y recalcula; 422 con los
problemas si es inválido).
Modelos (`/modelos-costos`): `GET ""` (predefinidos + perfiles, cada uno con `clave`, `propio`, `id`) · `GET /{codigo}` ·
`POST /perfiles` · `PUT /perfiles/{id}` · `DELETE /perfiles/{id}` (nombre único; 422 si el modelo es inválido).
Editor de bibliotecas (todo bajo `/bibliotecas`): `POST ""` (biblioteca vacía) · `PATCH /{id}` · grupos: `GET|POST /{id}/grupos`,
`PATCH|DELETE /grupos/{gid}` · recursos: `GET|POST /{id}/recursos?tipo=&q=`, `GET /{id}/recursos-de-otras?q=`, `POST /{id}/recursos/copiar`,
`PATCH|DELETE /recursos/{rid}?forzar=` · ítems: `POST /{id}/apus`, `GET|PATCH|DELETE /apus/{aid}`, `POST /apus/{aid}/duplicar` · líneas:
`POST /apus/{aid}/lineas` (un `recurso_id` de la biblioteca **o** `tipo`+`nombre`+`unidad` escritos), `PATCH|DELETE /lineas/{lid}`.
Unidades: `GET /unidades?tipo=`, `POST /unidades`, `DELETE /unidades/{id}` (solo las propias). Errores: 422 con el motivo, 404 si no existe.
Rendimientos (`/rendimientos`, calculadoras **opcionales** que no guardan nada; el resultado se aplica con `PATCH /proyectos/apu-lineas/{id}` o `POST /proyectos/items/{id}/lineas`, que aceptan `origen_rendimiento`, `formula` y `estimacion`): acero: `GET /acero/referencia`, `POST /acero/planilla`, `/acero/desde-cuantia`, `/acero/verificar` · `GET /opciones` · `POST /interpretar-datos` (datos técnicos del pliego → valores) · `POST /mezcla`, `/cobertura`, `/piezas`, `/muro`, `/lineal`, `/razon`, `/cuadrilla`. Todas devuelven líneas propuestas (con sus unidades equivalentes y su rango si hay supuestos por defecto), resumen, avisos, supuestos con su origen y la lista de los que quedaron por defecto; 422 si falta un dato.
Otras: `GET /salud`, `POST /importar/b1` (vista previa sin guardar), `GET /` (pantalla simple).
Documentación interactiva en `http://127.0.0.1:8000/docs`.

Las respuestas de edición devuelven siempre el **proyecto completo** actualizado (`ProyectoOut`).

---

## 7. Reglas de negocio ya implementadas (detalle)

**Lector del B-1** (`importers/b1_parser.py`): lectura principal por tablas (pdfplumber) y lectura de control por texto;
si difieren, alerta. Reconstruye descripciones partidas («Cu-» + «Unifilar» → «Cu-Unifilar»). Reconoce módulos
(`> M01 - NOMBRE`, con guion corto o largo). Normaliza unidades solo para comparar (`m²`/`m2`/`M2` → `m2`; se conserva
la original). Alertas: numeración salteada/repetida, cantidad ilegible o cero, unidad vacía/desconocida, módulo vacío.

**Lector de especificaciones** (`importers/spec_parser.py`): quita encabezado y número de página; reconoce encabezados de
ítem en muchas variantes (`ITEM N°1`, `ITEM 4.-`, `ITEM N5`, `ÍTEM 12.-`, `ITEM 18.- . -`…); secciones por palabras
clave (incluye `F0RMA DE PAGO` con cero); lista de recursos con una máquina de estados (viñetas, `[Kg]`, `(pie 2)`,
`Mano de obra peón.` en la misma línea, «materiales mínimos» en prosa, «No requiere»); une menciones repetidas;
**datos técnicos** por patrones fijos (dosificación, espesor, cemento mínimo, rendimiento declarado, esperas).
Alertas de cruce con el B-1: `unidad_distinta` (se usa la del B-1), `nombre_distinto` (informativa),
`item_sin_especificacion`, `especificacion_sin_item`, `unidad_sospechosa` (cemento en m³, arena en kg…).

**Motor de coincidencia** (`matching/`): normaliza (sin tildes, plurales, abreviaturas `H°A°`, `C/`, `PROV.`,
sinónimos como cielo falso = cielo raso, concreto = hormigón); separa **especificaciones críticas**; puntaje =
0,65 × Dice ponderado (palabras débiles como «suministro/instalación» pesan 0,35; tolera errores de tipeo) +
0,35 × similitud de secuencia; menos 0,30 por cada conflicto de especificación y 0,04 por cada una que falta.
Umbrales: alta ≥ 0,88 (sin conflictos y misma unidad), media ≥ 0,62, baja ≥ 0,40. Dos APU compatibles casi idénticos
(diferencia < 0,03) bajan a «media». Para recursos del pliego ↔ líneas de la biblioteca: umbral 0,70, mismo tipo, sin
conflictos; un material con más detalle sigue siendo el mismo si el nombre corto tiene ≥ 2 palabras.
*Estos umbrales se calibraron con pocos ejemplos: deben afinarse con una biblioteca real del usuario.*

**Edición del APU** (`services/apu.py`): `cantidad` = consumo o rendimiento **por unidad del ítem** (ej. kg de cemento
por m²; horas-hombre por m² para mano de obra). Si cambia la cantidad sin indicar origen, el origen pasa a `manual`.
El precio de un recurso se aplica por defecto a **todas las líneas del mismo recurso** del proyecto
(`clave_recurso` = tipo + nombre normalizado). El precio del ítem solo existe cuando **todas** las líneas están
completas. Panel «Precios de los recursos del proyecto» para cargar precios de una vez.

**Cronograma** (`cronograma/`): días hábiles = ceil(horas-hombre ÷ (personas × horas de jornada)), mínimo 1.
Horas-hombre del ítem = cantidad del ítem × suma de las cantidades de mano de obra del APU (unidad «día» × jornada;
cualquier otra unidad se toma como horas y se anota). Secuencias: `modulos_en_serie` (por defecto), `todo_en_serie`,
`todo_en_paralelo`. Semana lunes–viernes (opcional sábados); feriados los escribe el usuario (no hay lista
predefinida a propósito). Esperas del pliego: en **días** (p. ej. 21 de fraguado) retrasan a los sucesores
(conversión aproximada a días hábiles = ceil(días × días_hábiles_por_semana ÷ 7)); en **horas ≥ 24** alargan la
duración mínima. Ruta crítica y holgura por pasada hacia adelante/atrás. Hitos por módulo → atraso en días hábiles.
**No se guarda**: se calcula al pedirlo, con parámetros que envía el navegador.

**Plazo y tiempo óptimo** (`cronograma/optimizador.py`): las horas-hombre de un ítem no cambian al poner más gente, solo su
duración; por eso se suman personas **solo a actividades críticas** (acortar una con holgura no acorta la obra). Días
calendario = desde la fecha de inicio (día 1) hasta el último día de obra, fines de semana incluidos; días hábiles = los del
motor. `cumplir_plazo` suma de a una persona a la actividad crítica que más días ahorra por persona; `mas_rapido` acelera toda
la ruta crítica hasta el tope (`max_personas`, 30 por defecto); `menor_costo` minimiza `costo_indirecto_dia × días calendario +
costo_por_persona × personas sumadas` y exige el costo diario (no se inventa). **Frentes** (`secuencia = frentes_de_trabajo`, N frentes): `repartir_en_frentes` reparte los ítems equilibrando horas-hombre y
tiempo fijo (mínimo 1 día + esperas); cada frente hace los suyos en orden y los frentes corren a la vez. Con el plazo, se siembra
una cuadrilla uniforme por frente (h-h del frente ÷ días libres ÷ jornada), se repara con el cálculo real y se recorta el exceso;
personal necesario = suma de la cuadrilla (la mayor) de cada frente. El redondeo a días enteros por ítem hace que pocos frentes
pidan más gente que varios: por eso se listan alternativas. Las personas que el usuario fija a mano son el
piso. La respuesta incluye `escenarios` (manual, más rápido, plazo, menor costo) para compararlos. **Predecesoras** de cada
actividad = las que fijan su inicio. PDF (`exportadores/pdf_cronograma.py`): hoja horizontal; hasta ~8 semanas escala por días,
más largo por meses y semanas; duración en días hábiles, Comienzo/Fin en día calendario.

**Modelo de cálculo** (`costos/`, `services/costos.py`): secuencia B-2 predefinida (`bolivia_b2`): (1) materiales;
(2) mano de obra = subtotal + cargas sociales (55 %; rango de referencia 55–71,18 %) + IVA mano de obra (14,94 % = 13/87, sobre
subtotal + cargas); (3) equipo = equipo/maquinaria + herramientas (5 %, rango 5–6 %, sobre el TOTAL de mano de obra);
(4) gastos generales (10 %, rango 8–15 %) sobre 1+2+3; (5) utilidad (10 %, rango 5–10 %) sobre 1+2+3+4; (6) IT (3,09 % = 3/97)
sobre 1+2+3+4+5; precio = 1+…+6 redondeado a 2 decimales (configurable 0–6). También `privado_simple` (gastos generales y
utilidad, porcentajes de ejemplo) y `costo_directo` (sin indirectos). Referencias en `base`: `<seccion>` (total),
`<seccion>.directo`, `<paso>` (solo anteriores). `validar_modelo` rechaza códigos repetidos, base inexistente/posterior,
porcentaje negativo y dos secciones del mismo tipo de recurso. Cada paso puede llevar `minimo`/`maximo`/`ayuda` (informativos).
`calcular` usa `Decimal` y redondea solo el precio final. Los precios de materiales y equipo se ingresan **sin IVA** (87 % del
precio de factura); la app **no** hace esa conversión (idea pendiente). Verificación: calcula las 17 hojas «B-2 NN» de
`APU_Alonso_de_Ibanez_D11_corregido.xlsx` con el mismo precio adoptado (p. ej. ítem 6: Bs 59,14).
`services/apu.py` pone el precio del ítem con `costos_srv.precio_unitario(modelo del proyecto, líneas)`; `ApuProyectoOut` ahora
trae `costo` (directo), `precio` y `desglose`. `asignar_modelo` valida, guarda y recalcula los ítems con APU.

**Editor de bibliotecas** (`services/editor_biblioteca.py`, `services/unidades.py`): un ítem guarda solo líneas de materiales, mano de
obra y equipo (cantidad por unidad, precio, origen del rendimiento); no guarda indirectos. Al agregar una línea se elige un recurso de la
biblioteca o se escribe uno: se busca por tipo + nombre normalizado + unidad; si no existe se crea con su unidad (y la unidad se agrega a
las del usuario); si existe el nombre con **otra unidad** se crea aparte y se **avisa**. Sin precio escrito, la línea toma el
`precio_referencia` del recurso. Cambiar nombre, unidad o precio de un recurso se propaga a las líneas de los ítems **de esa
biblioteca** (los proyectos ya creados conservan su copia). Borrar un recurso en uso exige confirmar y las líneas conservan su texto.
Un grupo no puede quedar dentro de sí mismo o de un subgrupo; borrarlo deja sus ítems «sin grupo» y sube los subgrupos. Cantidades y
precios no pueden ser negativos; un ítem sin cantidad o precio **no tiene costo directo** (no se inventa). Los textos que escribe la
persona se unifican con el catálogo de unidades (kg → Kg); lo importado no se toca.

**Control de propuesta** (`costos/control.py`, solo backend): compara la propuesta con el precio referencial según el D.S. 0181
(NB-SABS) art. 21: garantía de seriedad 1 % del precio referencial; garantía de cumplimiento 7 % (3,5 % para micro y
pequeñas empresas en contrataciones de hasta Bs 1.000.000); garantía adicional si la propuesta queda bajo el 85 % del
precio referencial (diferencia con ese 85 %). Del mismo decreto se anotó: antigüedad máxima del precio referencial 4 meses
(art. 16) y anticipo máximo 20 % (art. 19) — esos dos aún no se usan en la app. Todos los porcentajes son parámetros.
No sustituye lo que diga el DBC de cada convocatoria.

**Exportación a Excel** (`exportadores/excel.py`): hojas «Formulario B-1» (precios, precio en letras, total por ítem
como fórmula, total general), «Resumen», «Análisis de precios», «Materiales y recursos» (consolidado por tipo +
nombre normalizado + unidad), y «Cronograma» con diagrama semanal. Las fórmulas se verificaron recalculando con
LibreOffice. El precio en letras es estático (se genera al exportar). Desde el 26-nov la hoja «Análisis de precios» agrega, bajo el costo
directo de cada ítem, las líneas del modelo (cargas, IVA, herramientas, gastos generales, utilidad, IT) y el **PRECIO UNITARIO**;
esas líneas van como **valores, no como fórmulas vivas**.

---

## 8. Cómo ejecutar y probar

**Requisitos:** Python 3.10+ (el usuario tiene 3.12) y Node 18+.

```bat
:: Backend (CMD de Windows)
cd /d C:\proyectos\presupuestos-app\backend
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
uvicorn app.main:app --reload

:: Frontend (otra ventana)
cd /d C:\proyectos\presupuestos-app\frontend
npm install
npm run dev
```
Pantalla: `http://localhost:5173` · API: `http://127.0.0.1:8000/docs`.
La base es `backend/presupuestos.db` (SQLite). Empezar de cero: `python -m app.db.init_db --reset` (**borra todo**).

**Migraciones de la base (Alembic).** El esquema lo manejan las revisiones de `backend/alembic/versions/`. Al arrancar, la app (o
`python -m app.db.init_db`) ejecuta el equivalente a `alembic upgrade head`: crea una base nueva, **completa una base anterior a
Alembic sin tocar sus datos** y no hace nada si ya está al día. La revisión `0001` es el esquema base y es idempotente a propósito
(crea solo lo que falte y agrega las columnas que antes se agregaban a mano). No se puede deshacer (borraría todo).

Para **cambiar una tabla** (CMD, desde `backend`, con el entorno virtual activado):
```bat
:: 1) Edita backend\app\db\models.py
:: 2) Genera la migración (compara tus modelos con tu base, que debe estar al día: arranca la app una vez antes)
alembic revision --autogenerate -m "agregar columnas personalizadas"
:: 3) REVISA el archivo nuevo en backend\alembic\versions\ (Alembic no entiende renombres: los ve como borrar + crear)
:: 4) Aplícala (también se aplica sola al arrancar la app)
alembic upgrade head
```
Otros comandos: `alembic current` (versión de tu base) · `alembic history` · `alembic check` (¿models.py y migraciones coinciden?) ·
`alembic upgrade head --sql` (solo muestra el SQL, sin ejecutar). La base sale de `DATABASE_URL`, igual que la app.
**Reglas:** (1) nunca edites una revisión ya aplicada: crea otra nueva; (2) `tests/test_migraciones.py` falla si cambias `models.py`
y olvidas la migración; (3) en SQLite las migraciones desactivan las claves foráneas mientras corren (si no, reconstruir una tabla
borraría en cascada sus tablas hijas; hay una prueba que lo vigila) y comprueban `foreign_key_check` al final; (4) en producción con
PostgreSQL usa `AUTO_CREATE_DB=0` y ejecuta `alembic upgrade head` una sola vez al desplegar.

**Pruebas** (desde `backend`): `python -m unittest discover -s tests`. Total: **186** (con los parches de validación, del lector de la revista y del editor) (lector B-1 15, especificaciones
20, motor de coincidencia 17, modos de recursos 10, Excel de bibliotecas 8, cronograma 22, exportación 9, base de datos
30, modelo de costos 19, perfiles 4, revista PresNet 16, editor de bibliotecas 16). En un entorno sin los PDF reales se saltan 15. Las pruebas con los PDF reales leen las variables `B1_PDF` y `ESP_PDF`; sin ellas se **saltan** (no fallan).
En CMD: `set B1_PDF=C:\proyectos\pruebas\b1.pdf` y `set ESP_PDF=C:\proyectos\pruebas\especificaciones.pdf`.

**Aplicar el parche del 26-nov** (Git para Windows, desde la raíz del repo): `git apply menu-lateral-y-costos.patch`. Al
arrancar se agregan solas la columna `proyecto.modelo_costos` y la tabla `perfil_costos`: **no hace falta `--reset`**. El frontend
usa `npm run dev` como siempre.

**Cargar la revista (biblioteca básica)**, desde `backend` (usa `pdfplumber`, ya instalado; tarda unos minutos):
```bat
python -m app.importers presnet "C:\ruta\Revista.pdf" --excel biblioteca_revista.xlsx
```
Imprime el resumen y las advertencias y escribe el Excel con tres hojas: «Biblioteca» (el formato que ya importa la app), «Informe»
(lo que la lectura comprobó y lo dudoso) e «Instrucciones». Como la revista **no trae la unidad** (dice «M» en todos), el lector **sugiere una unidad por ítem** según su nombre y cómo se consume
su recurso principal (`--sin-sugerir-unidades` las deja vacías). Las sugerencias se ven con color en la columna «Unidad del APU»
(verde = confianza alta, amarillo = media, naranja = baja) y en la hoja **«Unidades sugeridas»**, con el motivo de cada una: **no son datos
de la revista**. Revisa primero las naranjas, corrige las que no sean correctas y guarda; luego, en la app: **Bibliotecas → Importar
biblioteca (Excel)**. Todo viene con origen «referencial». Hasta tener la edición en bloque, ese Excel es la forma de corregir unidades
en masa; una por una se cambian en **Bibliotecas → Abrir y editar**.

**Los PDF reales no están en el repositorio.** El usuario los tiene en `C:\proyectos\pruebas\` como `b1.pdf` y
`especificaciones.pdf` (originalmente con espacios en el nombre). Conviene decidir si se agregan copias de prueba al
repo (por ejemplo en `backend/tests/data/`).

**Repositorio:** si aún no existe, `git init` en `C:\proyectos\presupuestos-app`. El `.gitignore` debe ignorar
`.venv/`, `node_modules/`, `*.db`, `__pycache__/`, `.env`. No subir bases de datos ni PDF de terceros sin revisarlos.

### 8.1 Producción (servidor Linux, `rinocost.casoval.com`)

*Primer despliegue de la versión con cuentas: 10-dic-2026. Los comandos de esta sección se escriben para Linux (bash) y se ejecutan en el
servidor por SSH como `root`. **Pega un bloque a la vez y espera a que termine**: si pegas varios mientras uno corre, el terminal los mezcla.*

**Cómo está montado** (Ubuntu 24.04, servidor compartido con otras aplicaciones; RinoCost **no usa Docker**: corre como servicio systemd)

| Pieza | Dónde / cómo |
|---|---|
| Código | `/opt/rinocost/app` (repo git, remoto `git@github.com:casoval/rinocost.git`, rama `main`; dueño: usuario `rinocost`) |
| API | `rinocost.service` (systemd): `uvicorn app.main:app --host 127.0.0.1 --port 8010 --workers 1`, usuario `rinocost`, `WorkingDirectory=/opt/rinocost/app/backend`, `EnvironmentFile=…/backend/.env`, `MemoryMax=700M`. Entorno virtual en `backend/.venv` |
| Frontend | compilado en `frontend/dist` y servido por nginx (`/etc/nginx/sites-available/rinocost`): `/` estáticos con `try_files … /index.html`; `/api/` → proxy a `127.0.0.1:8010/`; HTTPS con Certbot; **clave básica** de nginx (`auth_basic`, archivo `/etc/nginx/.htpasswd-rinocost`) además del inicio de sesión de la app; `client_max_body_size 50M`; `proxy_read_timeout 180s` |
| Base de datos | PostgreSQL 18 local; base y dueño `rinocost` |
| Despliegue | `/opt/rinocost/deploy.sh` (fuera del repo, dueño root) y `tools/deploy/migrar_base.sh` (en el repo) |

**Archivo `.env` del servidor** (`/opt/rinocost/app/backend/.env`, **no está en git**; no pegar su contenido en chats ni tickets):
`DATABASE_URL=postgresql+psycopg://rinocost:…@localhost:5432/rinocost` · `AUTO_CREATE_DB=0` · `COOKIE_SECURE=1`. Opcionales:
`REGISTRO_ABIERTO=0` (cierra el registro público; por defecto está abierto), `SESION_DIAS`, `SESION_UNICA=0` (por defecto cada cuenta tiene una sola sesión a la vez), `IFC_MAX_MB`, `IFC_MAX_ELEMENTOS`,
`IFC_IMPORTACIONES_SIMULTANEAS`. **Para que se pueda registrar gente hace falta el correo:** `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` y
`CORREO_REMITENTE` (todas explicadas en `backend/.env.example`); sin ellas, con `COOKIE_SECURE=1` el registro responde «falta configurar el envío de correos».
Tras cambiar el `.env`: `systemctl restart rinocost`.

**Por qué `AUTO_CREATE_DB=0` y qué hace `migrar_base.sh`.** Con `AUTO_CREATE_DB=1` la app migra y siembra al arrancar; en producción se
prefiere hacerlo una vez, a la vista, antes de reiniciar. Pero entonces **la app no siembra** unidades predefinidas, planes ni regiones, y
`alembic upgrade head` solo migra. `tools/deploy/migrar_base.sh` ejecuta `python -m app.db.init_db` (migrar + reparar datos vacíos +
sembrar lo que falte; idempotente) y muestra `alembic current`. Se detiene si `DATABASE_URL` no es PostgreSQL (así nunca migra por
error un `presupuestos.db` de SQLite) y oculta la contraseña de la salida.

**Actualizar producción.** Sirve igual con o sin migraciones: el paso de base no hace nada si ya está al día.

*Opción 1 — Todo (recomendada; con o sin migraciones):*
```bash
/opt/rinocost/deploy.sh
```
Hace, en orden: `git pull --ff-only` → `pip install -r requirements.txt` → `migrar_base.sh` → `npm ci` + `npm run build` (con 1,5 GB de memoria
para Node) → `systemctl restart rinocost` → comprueba que el servicio está activo y que la API responde. Si cualquier paso falla se detiene
y **no reinicia**: el sitio sigue con la versión anterior.

*Opción 2 — Solo backend, sin migraciones ni dependencias nuevas* (cambios en `backend/app`; ver con `git diff --stat` antes de aplicar):
```bash
sudo -u rinocost -H bash -c "cd /opt/rinocost/app && git pull --ff-only"
systemctl restart rinocost
```

*Opción 3 — Solo frontend* (cambios en `frontend/src`; **no** hace falta reiniciar la API, nginx sirve `dist`):
```bash
sudo -u rinocost -H bash -c "cd /opt/rinocost/app && git pull --ff-only"
sudo -u rinocost -H bash -c "cd /opt/rinocost/app/frontend && npm ci --no-audit --no-fund && NODE_OPTIONS=--max-old-space-size=1536 npm run build"
```
(`npm ci` solo hace falta si cambió `package-lock.json`; si no, basta el `npm run build`.)

*Opción 4 — Backend con migraciones, a mano y paso a paso* (para ver cada paso o si el script falla):
```bash
sudo -u rinocost -H bash -c "cd /opt/rinocost/app && git pull --ff-only"
sudo -u rinocost -H bash -c "cd /opt/rinocost/app/backend && .venv/bin/pip install -r requirements.txt"
sudo -u rinocost -H /opt/rinocost/app/tools/deploy/migrar_base.sh
systemctl restart rinocost
```
Saber si hay migraciones pendientes antes de aplicarlas (solo lee):
```bash
sudo -u rinocost -H bash -c "cd /opt/rinocost/app/backend && set -a && . ./.env && set +a && .venv/bin/alembic current && .venv/bin/alembic heads"
```
Si `current` y `heads` muestran la misma revisión, la base está al día.

**Comprobar que quedó bien:**
```bash
systemctl status rinocost --no-pager | head -8
curl -s -o /dev/null -w 'API: %{http_code}\n' http://127.0.0.1:8010/docs
journalctl -u rinocost -n 30 --no-pager        # últimos mensajes; con -f se sigue en vivo
```
Debe verse `active (running)` y `API: 200`. Luego entrar a `https://rinocost.casoval.com` (pide primero la clave de nginx y después la cuenta).

**Cuentas.** Crear un administrador (pide la contraseña, mínimo 10 caracteres; el correo y el nombre son los tuyos):
```bash
sudo -u rinocost -H bash -c 'cd /opt/rinocost/app/backend && set -a && . ./.env && set +a && .venv/bin/python -m app.auth.crear_admin tu@correo.com "Tu Nombre"'
```
Si la base trae datos de antes de las cuentas (filas sin dueño, invisibles para todos), se asignan a una cuenta con `python -m app.auth.adoptar tu@correo.com`
(mismo prefijo de arriba). En el primer despliegue la base se dejó **vacía a propósito**, así que no hubo nada que adoptar.

**Primer despliegue (10-dic-2026), lo que se hizo.** El servidor tenía una versión muy antigua (código del 26-nov, base sin `alembic_version`, 15 tablas, sin
cuentas). Como no había proyectos ni bibliotecas y se quería producción vacía, se **borró el esquema** y se recreó con las migraciones:
```bash
systemctl stop rinocost
sudo -u postgres psql -d rinocost -c "DROP SCHEMA public CASCADE;" -c "CREATE SCHEMA public AUTHORIZATION rinocost;"   # BORRA TODO
sudo -u rinocost -H /opt/rinocost/app/tools/deploy/migrar_base.sh                                                      # crea y siembra
```
Luego `npm run build`, `systemctl start rinocost` y `crear_admin`. Resultado: `alembic current` = `0008 (head)`, un usuario `admin`, ningún proyecto.
(Una base anterior a Alembic **sin** vaciar también habría funcionado: la revisión `0001` es idempotente y no hace falta `alembic stamp`;
sus filas viejas habrían quedado sin dueño hasta ejecutar `adoptar`.) **Nunca ejecutar el `DROP SCHEMA` con datos reales.**

**Respaldo y vuelta atrás** (aún no hay datos reales; conviene tenerlo listo antes de que los haya):
```bash
sudo -u postgres pg_dump -Fc rinocost > /root/rinocost_$(date +%F).dump           # respaldo (hacerlo antes de migrar)
sudo -u postgres pg_restore -d rinocost --clean --if-exists /root/rinocost_FECHA.dump   # restaurar
```
Las migraciones **no tienen `downgrade`**: volver a una versión anterior del código con una base ya migrada exige restaurar el respaldo.
Pendiente: programar el respaldo diario con cron (y copiarlo fuera del servidor).

**Problemas que ya ocurrieron y su solución**
- **`npm run build` termina con `JavaScript heap out of memory`:** el límite de 512 MB que traía el script antiguo no alcanza desde que existe el visor 3D;
  se usa `NODE_OPTIONS=--max-old-space-size=1536`. El servidor tiene ~7,8 GB compartidos con otras apps: compilar cuando haya ≥ 2 GB libres (`free -h`).
- **`fatal: detected dubious ownership` al usar git como root:** el repo es del usuario `rinocost`; usar siempre `sudo -u rinocost -H …` (no agregar `safe.directory`).
- **`operator does not exist: boolean = integer` (PostgreSQL):** en SQL escrito a mano no comparar booleanos con `0`/`1` (funciona en SQLite, falla en PostgreSQL);
  usar `NOT columna` / `columna` o `= TRUE/FALSE`. Pasó en `auth/adoptar.py` (`predefinida = 0`, corregido; fue el único caso que apareció al buscar comparaciones `= 0`/`= 1` de booleanos en `app/`).
  La suite corre en SQLite y **no atrapa** este tipo de error: probar en PostgreSQL lo que toque SQL crudo (`text(...)`).
- **Nunca ejecutar los módulos de `app` sin cargar el `.env`:** sin `DATABASE_URL` la app usa SQLite (`./presupuestos.db`) en silencio; por eso `migrar_base.sh` lo comprueba.
- **IFC subido al servidor:** `IFC_MAX_MB` es 200 pero nginx limita el cuerpo a **50 MB** (`client_max_body_size`); el camino normal (procesar en el navegador) no se ve afectado.
  Si se quiere ofrecer la subida de modelos grandes al servidor, subir también ese límite y `MemoryMax` (700 MB no alcanza para un .ifc de 200 MB: ver la nota de memoria de la sección 17).

**Decisiones y reglas de operación acordadas con el usuario (10-dic-2026)**
- **Flujo de trabajo:** cambiar y probar **en local** (Windows, CMD) → `git push` a `main` → en el servidor, `/opt/rinocost/deploy.sh`. **No se edita código en el servidor.**
  Hay dos terminales distintos y mezclarlos ya causó un error: el CMD de Windows (`C:\proyectos\presupuestos-app>`: git, pruebas) y la sesión SSH del servidor (`root@srv1532898:~#`: despliegue, `systemctl`,
  `psql`). Si un asistente de IA sube un cambio directamente a GitHub, el usuario debe hacer `git pull` en local antes de seguir.
- **Sin Docker:** se propuso y se mantuvo systemd, porque RinoCost ya estaba conectado a nginx, Certbot y al PostgreSQL local, y al servidor le quedan pocos GB de RAM libres (~2,9 GB al desplegar) con otras apps encima.
  Cambiar a contenedores obligaría a rehacer esas conexiones. Si se retoma, hacerlo como tarea aparte.
- **Producción empieza vacía** (decisión del usuario): no sembrar proyectos ni bibliotecas de prueba allí. Lo único que se siembra solo son los datos base (unidades predefinidas, planes, regiones) con `migrar_base.sh`.
- **Respaldo:** antes del primer despliegue no se hizo porque la base no tenía proyectos ni bibliotecas (se comprobó con un conteo). **Desde que haya datos reales, respaldar antes de cada despliegue con migraciones**; falta programarlo con cron.
- **Servidor compartido:** no reiniciar el servidor ni nginx a ciegas y no tocar los demás servicios (Django, contenedores de medicbolivia). Ubuntu muestra «System restart required» (actualizaciones del sistema pendientes):
  planificarlo aparte, avisando de que tumba también las otras apps.
- **Un bloque de comandos a la vez:** el usuario copia y pega; varios bloques juntos se mezclan en el terminal. Dar siempre los comandos listos para copiar y pedir la salida antes de seguir.
- **Pendiente menor:** agregar un `.gitattributes` con `*.sh text eol=lf` para que un `.sh` guardado desde Windows no llegue con CRLF al servidor (`bad interpreter`). El usuario no ha dicho que sí.

---

## 9. Qué está verificado y qué no

**El usuario lo vio funcionando en su computador (Windows, CMD):**
- Instalación del backend y del frontend, 91 pruebas en verde con sus dos PDF reales (versión previa a la edición de
  líneas).
- Importar el B-1: 24 ítems en 7 módulos, sin alertas.
- Importar las especificaciones: 24 ítems con especificación y las alertas de los ítems 5, 17 y 3.
- Modo «Solo el pliego» + «Vincular automáticamente»: se armaron los APU con los recursos del pliego (con cantidad y
  precio «pendiente»). Con eso se detectó la necesidad de editar las líneas, que ya se implementó.

**Verificado por quien trabajó el 26-nov (en un entorno con FastAPI, SQLAlchemy y Node, sin los PDF reales):**
- `git clone` del repositorio y las 129 pruebas de entonces: 127 pasaban y **2 fallaban** por un error real en
  `services/apu.py::vincular_item` (asignaba `item.apu_id` pero no la relación `item.apu`, que quedaba en `None` en sesiones con
  la relación ya cargada). Corregido con `item.apu = nuevo`; con eso, 129 en verde (15 saltadas).
- 150 pruebas en verde tras agregar el modelo de cálculo, los perfiles y sus pruebas; las 17 hojas B-2 de la planilla de
  referencia coinciden con el motor.
- Con el cliente de prueba de FastAPI (SQLite): migración de una base antigua (agrega la columna), `GET/POST/PUT/DELETE` de
  perfiles, `PUT /proyectos/{id}/modelo-costos` (200 y 422 con modelo inválido), proyecto creado con un perfil y 404 si el perfil
  no existe.
- Frontend: `npm install`, `tsc --noEmit` y `vite build` sin errores **con los tipos reales de React**.

**Verificado en producción (servidor Linux con PostgreSQL 18, 10-dic-2026):** migraciones hasta `0008` sobre una base nueva, arranque del servicio, la API responde
(`/docs` → 200), creación de la cuenta administrador y compilación del frontend. **Aún no se ha recorrido la interfaz en producción**: hasta ahora la suite
automática solo corre en SQLite, y el primer error propio de PostgreSQL ya apareció (`predefinida = 0`, corregido).

**Aún sin probar:** la interfaz en un navegador (menú lateral, selector de cálculo, panel «Modelo de cálculo», perfiles, desglose
del ítem), el Excel exportado con indirectos abierto en Excel, y `importar-b1` con un PDF real y un perfil.

**Solo pasó pruebas automáticas (el usuario aún no lo probó):** importar biblioteca desde Excel en pantalla, modos
híbrido y biblioteca, candidatos y «Cambiar APU», edición de líneas y precios por recurso, cronograma, exportación a
Excel y las 150 pruebas completas en su equipo. Las rutas de edición, cronograma y exportar y el frontend de esa etapa **nunca se ejecutaron end-to-end** con una persona
usando la pantalla; las rutas del modelo de cálculo sí se ejercitaron con el cliente de prueba (ver arriba).

**Valores de referencia para comprobar con los documentos de ejemplo** (obra «Mantenimiento Centro Productivo San
Pedro», contratación directa): B-1 = 24 ítems, 7 módulos con 5, 1, 1, 5, 5, 6 y 1 ítems; especificaciones = 24 ítems y
95 recursos (8 ítems solo con mano de obra); alertas: ítem 5 `unidad_distinta` (B-1 m³, especificación m²), ítem 17
`unidad_sospechosa` (cemento en m³, arena en kg), ítem 3 `nombre_distinto`. Con la plantilla de biblioteca (precios
ilustrativos): el ítem 1 queda en Bs 16,80 por unidad (total 543,31) y el ítem 12 en Bs 75,80 (total 45,48).

---

## 10. Particularidades de los documentos reales (Bolivia)

- **Formulario B-1:** tabla con columnas Ítem, Descripción, Unidad, Cantidad, Precio unitario (numeral y literal),
  Precio total. Módulos como filas `> M01 - NOMBRE`; numeración de ítems **continua** entre módulos; cantidades con
  coma decimal; descripciones que se parten en dos líneas (el texto plano las desordena, por eso se lee por tablas).
- **Especificaciones técnicas:** un ítem por sección con 5 apartados (descripción/definición; materiales, herramientas
  y equipo; procedimiento; medición; forma de pago). Encabezado «Especificaciones Técnicas» repetido y número de página
  al pie de cada hoja. Los encabezados de ítem y de módulo tienen muchas variantes. Los nombres de las secciones y de
  las etiquetas («Mano de Obra Mínima», «Equipo o maquinaria») varían. Hay errores en el propio pliego (unidades
  invertidas, módulo con otro número, unidad distinta a la del B-1).
- **«Revista Presupuesto y Construcción» (reporte de PresNet v1.92, sep-2026 a feb-2027):** PDF de 421 páginas **con texto**, un
  análisis de precios unitarios por página (420 APU; uno ocupa dos páginas). Todos usan la estructura B-2 con 55 %, 14,94 %, 5 %,
  10 %, 10 % y 3,09 %. No indica ciudad ni región, y la unidad del ítem dice «M» en los 420 (no es confiable). Hay descripciones
  de recurso partidas en varias líneas y nombres de ítem que empiezan en la línea de arriba de «Actividad :». Detalle en 16.5.
- Los PDF de las convocatorias son **con texto** (no escaneados). Los escaneados requerirían OCR (pendiente).

### Propuesta virtual (SICOES / RUPE) — 11-dic-2026

- **Dos modalidades.** *Física*: se imprime; el B-1 se importa en PDF. *Virtual*: se presenta por el RUPE; en SICOES → Convocatorias → «Formularios» → FORM 100 se baja el Excel de volúmenes (`importers/form100_parser.py`: hoja «Volúmenes», `#`, Código, Descripción, Unidad, Cantidad; CUCE y objeto en las filas 2-3; **sin módulos**, se crea uno «M01 - PRESUPUESTO GENERAL»). Columnas nuevas (migración `0014`): `proyecto.modalidad`, `proyecto.cuce`, `item.codigo`. `POST /proyectos/importar-form100`.
- **Lo que el RUPE recibe** (DBC: B-1 y B-2 «no se deben presentar físicamente»; el B-1 lo genera el sistema): B-3 en tres Excel (`B3-MATERIALES`, `B3-MANO_DE_OBRA`, `B3-MAQUINARIA_Y_EQUIPO`: Nº, DESCRIPCIÓN, UNIDAD, PRECIO UNITARIO, fila `*` y nota) y `FORM_CANTIDADES` (3 hojas; por ítem una fila `>código` + descripción y debajo sus recursos con cantidad, precio y total). `exportadores/rupe.py`; `GET /proyectos/{id}/rupe/verificacion` y `GET /proyectos/{id}/rupe/{b3_materiales|b3_mano_obra|b3_equipo|cantidades|control|todo}` (422 con errores; `?forzar=true` descarga igual).
- **Errores que bloquean** (lo que el RUPE rechazaría): ítem sin código o con código repetido, ítem sin APU o con precio directo, línea sin cantidad o sin precio, **mismo recurso con dos precios** (el DBC exige precios elementales idénticos) o **repetido en varias unidades**. En el proyecto virtual un aviso rojo (`ConflictosRupe.tsx`) lista estos conflictos siempre y deja unificar el precio con un clic (usa `POST /proyectos/{id}/precio-recurso`); la app sigue aceptando varios precios por recurso en proyectos normales. En `FORM_CANTIDADES` cada recurso lleva el nombre exacto del B-3. Avisos: redondeo a 5 decimales, mismo nombre en varias unidades. Información: unidades renombradas (`hr`→«Hora», `kg`→«Kilogramo», `glb`→«Global», `pie2`→«Pie cuadrado») y unidades sin verificar.
- **Supuestos por confirmar con un primer import real** (no se pudieron probar sin acceso al RUPE): (1) que el grupo sea `>` + código SICOES (el ejemplo trae `>003`); (2) que el RUPE acepte los nombres de unidad que escribe la app (solo se conocen Hora, Kilogramo, Global, Gramos, Pie cuadrado); (3) que el RUPE calcule el precio con los mismos factores y redondeo que el modelo del proyecto (la hoja «Control» sirve para comparar); (4) **falta la plantilla de «Importar» de la pestaña Presupuesto** y la de «Factores de incidencias», si existen.
- Los ejemplos del RUPE traen incoherencias propias (p. ej. Mezcladora 35,5 en cantidades vs 34,5 en B-3; Volqueta 28,8 vs 120): son datos de ejemplo, pero muestran que el RUPE exige que coincidan.

---

## 11. Lo que falta (hoja de ruta)

Prioridad sugerida: primero **verificar con el usuario** lo marcado [POR PROBAR], luego lo siguiente.

**Etapa 0 (prioridad, 26-27 nov): biblioteca básica, listas de precios y bibliotecas de usuarios** — plan en la sección 16. Orden:
lector de la revista (hecho, por probar) → editor de ítems y listas de precios por ciudad con cotizaciones → cuentas → publicar,
elegir, usar y bajar bibliotecas.

**Etapa 1: completar el flujo «convocatoria → presupuesto → entrega»**
- ~~Costos indirectos~~ **Hecho en lo básico (26-nov):** modelo de cálculo por proyecto, B-2 predefinido, perfiles propios,
  porcentajes editables con aviso de rango. **Falta:** armar un modelo propio desde cero por pantalla (cambiar bases, agregar o
  quitar conceptos; hoy solo se parte de uno existente y se editan porcentajes y qué se incluye); que el B-1 del Excel muestre
  los indirectos (hoy están en «Análisis de precios» como valores); fórmulas vivas en esas líneas; modelo distinto **por ítem**
  (hoy es uno por proyecto); precio directo manual no pasa por el modelo.
- **Control de propuesta en pantalla:** precio referencial del proyecto, regla del 85 %, garantías (el cálculo existe en el
  backend), y usar la antigüedad del precio referencial (art. 16) y el anticipo (art. 19).
- **Descuento automático del 13 % de IVA** en materiales y equipo (opción por recurso): hoy se ingresan ya sin IVA.
- **Calculadora de rendimientos por cuadrilla:** convertir «m² por día» (y tamaño de cuadrilla) en horas-hombre por
  unidad y registrar el origen del dato.
- **Crear un proyecto desde cero** (hoy solo nace del B-1 en PDF): agregar ítems propios o desde la biblioteca, para
  obra privada.
- **Importar convocatorias en Excel y Word**, y PDF escaneado con OCR.
- **Pantalla de revisión** con el PDF al lado de lo extraído; confirmación de módulos detectados.
- **Exportar a PDF** y **devolver el presupuesto en el formato exacto de la convocatoria** (hoy el Excel imita la
  estructura del B-1 pero no rellena el archivo original de la entidad).
- Importar **hitos por módulo** que vengan con la convocatoria.
- Persistir los parámetros del cronograma por proyecto; precios congelados por proyecto y «actualizar a fecha/región».
- Edición de la biblioteca desde la pantalla, «guardar este cambio también en mi biblioteca», exportar biblioteca a Excel.

**Etapa 2**
- **Columnas y filas personalizables con fórmulas tipo Excel** (motor propio con ~30–40 funciones en español,
  referencias por nombre de columna, servidor como fuente de verdad, vistas guardadas, pegar desde Excel).
- Rendimientos **calculados** desde los datos técnicos del pliego (dosificación + espesor → consumo de materiales),
  con supuestos editables (**hechas diez calculadoras**, ver 7-dic-2026; faltan el APU paramétrico del usuario y el motor de fórmulas, instalaciones sanitarias y eléctricas con valores propios, y la calibración de los supuestos por defecto con APU reales de usuarios);
- Plazo **inverso** por hito (el plazo total ya está hecho, ver `optimizador.py`); curva costo-plazo; el costo de acelerar hoy
  solo considera gastos por día y costo por persona (no horas extra ni rendimiento decreciente de cuadrillas grandes).
- Flujo de caja y curva S; avance real vs. línea base.
- **Biblioteca pública por regiones:** consulta primero; regiones jerárquicas (país → departamento → ciudad → zona);
  precios con región, fecha y condición (puesto en obra / en depósito); factor regional; catálogo maestro de recursos.
- Embeddings para la coincidencia, IA que sugiere APU (siempre «propone, no decide», marcado como sin verificar).
- Varios usuarios, roles, enlace de solo lectura para el cliente.

**Etapa 3**
- **IFC:** procesar en el navegador (web-ifc) para obtener cantidades; visor 3D (That Open Engine) con vinculación
  elemento → ítem, colores por estado y, luego, visor 4D con el cronograma.
- Publicación abierta de datos por los usuarios (incluye precios, por región) con moderación, detección de atípicos,
  estadísticas (mediana y rango por región) y términos de uso (consultar a un abogado sobre bases de terceros).
- Planillas de avance y certificados, control de obra, subcontratos, nivelación de recursos, modo sin conexión, vista móvil.

**Transversal pendiente:** planes y cobros, recuperación de contraseña y verificación de correo, pasar a
PostgreSQL en producción, despliegue, respaldos.

### Estado por área (detalle)
| Área | Hecho | Falta |
|---|---|---|
| Bibliotecas | Varias bibliotecas, importar Excel, plantilla, catálogo de recursos por biblioteca | Activar varias con prioridad, fusionar/duplicados, historial de precios, importar de otros programas, editar en pantalla |
| Proyectos | Proyecto → módulos → ítems desde B-1 | Capítulos, mismo ítem en varios módulos, región de obra (campo sin UI), duplicar, plantillas, versiones |
| Precio del ítem | Directo y por APU | APU simplificado, precio global/cotización, cuadrillas y jornales, factores de ajuste |
| Rendimientos | Origen por línea (selector), pendiente explícito | Semáforo por ítem, cálculo desde datos técnicos, rangos, sensibilidad, retroalimentación desde obra |
| Cronograma | Cálculo, ruta crítica, esperas, hitos, diagrama, Excel | Dependencias editables, plazo inverso, nivelación, MS Project, persistencia, hitos importados |
| Exportación | Excel completo | PDF, formato exacto de la entidad, indirectos |

---

## 12. Decisiones abiertas

- Confirmar con el DBC de cada convocatoria los rangos y las bases del B-2 (los rangos de referencia los indicó el usuario; el
  D.S. 0181 no los contiene) y cuántos modelos predefinidos conviene ofrecer (hoy 3; privado de ejemplo).
- Perfiles de cálculo: hoy globales; deben pasar a ser por usuario/organización cuando haya cuentas.
- Precios de los planes, pasarela de pago y facturación.
- Autenticación y alojamiento (¿nube propia?, ¿PostgreSQL administrado?).
- Si se usará un modelo de lenguaje (¿cuál? ¿privacidad de las convocatorias?) para extraer datos que las reglas no
  alcanzan, por ejemplo materiales mencionados solo en la prosa (la grava del ítem 6 no está en su lista).
- **Licencia de la revista:** el usuario indica que **tiene autorización**. Conviene que conste por escrito y cubra (a) publicarla en
  un servicio de pago, (b) mostrarla a otros usuarios y (c) que puedan **bajarla completa a su base** (copia total). Guardar quién
  autorizó, cuándo y el alcance en la ficha de la biblioteca. Esto no es asesoría legal.
- Condiciones legales y de privacidad del repositorio público y de bases de terceros (PRESCOM, Kabal, ZARCO); términos de uso
  para contribuciones (licencia que otorga quien aporta).
- Ciudad/región de los precios de la revista (el PDF no la indica; el usuario hará sus propias cotizaciones por ciudad).
- Cómo se publica y se elige (publicar y descargar es **gratis**, decidido el 27-nov): ¿calificaciones y reportes?, ¿quién revisa lo publicado?, ¿se puede bajar siempre
  la biblioteca completa o el autor decide?, ¿qué pasa con los proyectos de quien bajó una biblioteca si el autor la retira?
- Registro abierto o por invitación al inicio; quiénes serán los curadores; si el repositorio se puede ver sin cuenta.
- Si se incluyen copias de los PDF de ejemplo en el repositorio.

---

## 13. Limitaciones y deuda técnica conocidas

- Los datos técnicos del pliego salen de **patrones fijos**; no detectan lo que no encaja (p. ej. el espesor «5 cm» del
  ítem 12 escrito sin la palabra «espesor»).
- Probado con **una sola** convocatoria. Otras entidades pueden traer encabezados distintos: habrá que ajustar.
- Los umbrales de coincidencia están calibrados con pocos ejemplos.
- El cronograma asume horas-hombre para unidades desconocidas, convierte las esperas a días hábiles de forma
  aproximada y no considera esperas finales del último ítem. No guarda parámetros.
- **Cuentas (etapas 0.1 y 0.2).** Hay registro e inicio de sesión (contraseña con scrypt, sesión por cookie `httpOnly`, bloqueo tras 5 intentos fallidos)
  y cada dato tiene dueño: lo de una cuenta no existe para otra (filtro central en `backend/app/db/alcance.py`, con pruebas en
  `tests/test_aislamiento.py`). El correo se verifica con un código (13-dic-2026) y la contraseña se recupera con otro (14-dic-2026), ambos en la sección 17. Falta: límite
  de intentos de *inicio de sesión* por IP, y HTTPS/proxy en producción (poner `COOKIE_SECURE=1`).
  - Administradores: `python -m app.auth.crear_admin correo@ejemplo.com "Nombre"` (solo por línea de comandos).
  - Si ya tenías datos de antes de las cuentas, **nadie los ve hasta asignarlos**: `crear_admin` lo ofrece, o
    `python -m app.auth.adoptar correo@ejemplo.com`. De las unidades solo se asignan las que agregó la persona.
  - `REGISTRO_ABIERTO=0` cierra el registro; `SESION_DIAS` (30 por defecto) fija la duración de la sesión.
  - El registro público es **con verificación de correo**: `POST /auth/registro` está cerrado salvo con `REGISTRO_SIN_VERIFICAR=1` (desarrollo y pruebas).
- **Planes, descuentos y promociones (etapa 0.3).** Cuatro planes de ejemplo (Gratis, Independiente, Profesional, Empresa) que el administrador
  edita desde la API (`/admin/planes`): precio mensual y topes de proyectos, bibliotecas, plantillas y usuarios (vacío = sin tope). Cada plan se
  contrata por 1, 3, 6 o 12 meses con un % de descuento editable (`/admin/duraciones`); las promociones (`/admin/promociones`) pueden ser de
  todos o de una persona, de un plan o de todos, con fechas, en % o en monto. Los precios, topes y descuentos de ejemplo son **valores de partida
  sin validar con el mercado**. Reglas: la promoción individual gana sobre la general; en `/admin/configuracion` se elige si el descuento por
  duración y la promoción se acumulan o vale solo el mayor; tras vencer se conserva el plan `dias_gracia` días; cada suscripción guarda el
  precio que se aplicó, así que cambiar precios no altera lo ya cobrado. Quien baja de plan conserva sus datos y solo se le impide crear más.
  Todo cambio del administrador queda en `auditoria`. Los administradores no tienen tope en sus propios datos.
  - Hoy las suscripciones se acreditan a mano (`POST /admin/suscripciones` o desde la pantalla); el pago por QR es la 0.4 y usará la misma función.
  - Aún sin aplicar: `max_usuarios` (no hay organizaciones), prorrateo al cambiar de plan y avisos de vencimiento.
- **Pantallas de plan y administración (etapa 0.5).** «Mi plan» (todas las cuentas): plan vigente, vencimiento, uso frente a los topes y precios de cada
  plan con sus promociones. «Administración» (solo rol admin; el servidor exige el rol en cada ruta `/admin/*`): Resumen (personas, planes, acreditado por
  mes), Usuarios (búsqueda, plan y uso, acreditar un plan con el precio a la vista, suspender y reactivar), Planes y precios (precios, topes, duraciones con su
  descuento, cómo se combinan los descuentos, días de gracia), Promociones, Suscripciones (con cancelar) y Auditoría.
  - La administración ve datos de cuenta y totales, **no** los proyectos de las personas (en la app el administrador solo ve lo suyo).
  - Suspender cierra las sesiones de la cuenta y no deja entrar; los datos se conservan. Los administradores no se suspenden ni se crean desde la web
    (solo `python -m app.auth.crear_admin`), y nadie puede suspenderse a sí mismo.
  - Lo «acreditado» suma lo cobrado en cada suscripción, con sus descuentos; no descuenta reembolsos (no hay pagos reales hasta la 0.4).
- El precio en letras del Excel no se actualiza si se cambia un precio dentro del archivo.
- `precio_recurso` y `proyecto.region_id` existen pero no se usan; `static/index.html` es una pantalla antigua.
- Sin pruebas del frontend ni de la API con servidor real (solo lógica y servicios).
- El frontend se compiló con los tipos reales de React y `vite build` (26-nov), pero no se ha probado en un navegador ni tiene pruebas.
- El modelo de cálculo es **uno por proyecto**; el precio directo manual de un ítem no pasa por él; el Excel muestra los indirectos como valores.
- El `precio_referencia` del recurso es provisional: la lista de precios por ciudad (etapa C) lo reemplaza. La lista de ítems del editor muestra hasta 300 a la vez (usa el buscador); no hay deshacer.
- Las dos pruebas de pantalla del editor (navegador simulado contra el backend real) no están en el repositorio porque exigen vitest/jsdom; si se quieren, agregarlas como `devDependencies`.
- Reordenar: solo se mueve lo propio (los módulos e ítems del B-1 conservan el orden de la convocatoria), de un lugar por vez; no hay arrastrar y soltar.
  En un proyecto armado desde cero el N° de cada ítem sigue el orden en pantalla y se renumera solo; si el proyecto tiene ítems del B-1, especificaciones
  o avisos ligados por número, la numeración no se toca (los ítems nuevos siguen desde el mayor número). Cambiar la unidad de un ítem traído de la biblioteca no cambia su APU.
- Los datos de empresa de «Configuración» se guardan en el navegador (`localStorage`) y todavía no se usan en la exportación.
- Alembic no detecta **renombres** de tabla o columna (los ve como borrar + crear y perdería datos): al revisar una migración autogenerada, cámbialos a mano por `op.rename_table` / `batch_op.alter_column(new_column_name=…)`.

---

## 14. Convenciones y lecciones aprendidas

**Convenciones**
- Español en la interfaz, en los mensajes de error y en el código. Dinero en «Bs»; decimales con coma al escribir.
- Cada mensaje de error debe decir qué pasó y qué hacer. Alertas con nivel y origen; nada se corrige en silencio.
- Los campos del B-1 son de solo lectura. Los datos de PDF llevan página y fragmento.
- Toda lógica nueva va con pruebas; la lógica pura (sin base de datos) se prueba aparte para poder correrla en
  cualquier entorno. Las pruebas que dependen de archivos reales se saltan si no existen.
- Antes de afirmar que algo funciona: ejecutarlo. Si no se pudo, decirlo.

**Lecciones (errores que ya ocurrieron)**
- Un parche de texto sin revisar dejó `=` en vez de `=>` en un archivo TypeScript. Tras editar el frontend, comprobar la
  sintaxis con `tsc`.
- Se olvidó `openpyxl` en `requirements.txt` (el entorno de desarrollo ya lo tenía). Revisar siempre que los requisitos
  cubran lo que se importa.
- Un total esperado en una prueba (99 recursos) era una cifra supuesta; el valor correcto (95) se recontó a mano contra
  el PDF. No ajustar pruebas solo para que pasen: verificar el valor.
- En el computador del usuario `pip` falló con `charset-normalizer`; se resolvió con
  `python -m pip install --upgrade pip`. Con su conexión, `npm install` tarda ~7 minutos. Ignorar `npm audit` y no
  usar `npm audit fix --force`. Las versiones instaladas son más nuevas que las probadas al inicio (FastAPI 0.165,
  SQLAlchemy 2.1, Pydantic 2.14, Vite 5.4).
- Los nombres de archivo del usuario tenían espacios; usar comillas o renombrar.
- Asignar solo la clave foránea (`item.apu_id = …`) deja la relación en caché con el valor anterior dentro de la misma sesión:
  asignar la relación (`item.apu = …`). Lo destapó una prueba, no la aplicación real.
- El validador de modelos detectó un error propio (un paso y una sección con el mismo código): validar siempre los modelos predefinidos.
- No borrar un archivo SQLite mientras el motor lo tiene abierto en una prueba (da «readonly database»).
- No afirmar como norma lo que viene de la experiencia del usuario o de una planilla: el D.S. 0181 no define el B-2.

**Si quien retoma es un asistente de IA con un entorno sin internet:** probablemente no tenga FastAPI/SQLAlchemy
instalados (las pruebas de base de datos se saltan); el compilador `tsc` puede existir pero sin los tipos de React
(usar declaraciones mínimas para revisar); LibreOffice, si existe, sirve para recalcular los .xlsx y comprobar fórmulas;
el sistema de archivos puede reiniciarse entre turnos (restaurar desde el repositorio o el zip entregado).

---

## 15. Lista de verificación al retomar

1. Leer este archivo completo (`README.md`).
2. Pedir al usuario qué probó desde la última vez y qué vio (capturas y el texto de la ventana de `uvicorn` si algo falló).
3. Correr `python -m unittest discover -s tests` con `B1_PDF` y `ESP_PDF` definidos; deben pasar las 186 sin saltadas.
4. Si algo marcado [POR PROBAR] falla en su computador, **arreglarlo antes** de añadir módulos nuevos.
5. Confirmar que el parche `menu-lateral-y-costos.patch` está aplicado y que la interfaz nueva (menú, modelo de cálculo,
   perfiles) funciona en su navegador; pedir capturas.
6. Confirmar con el usuario la prioridad del siguiente módulo (sección 11, etapa 1). Candidatos inmediatos: control de propuesta
   en pantalla, descuento del 13 % de IVA, modelo propio desde cero, crear proyecto desde cero.
7. Al terminar cada módulo: pruebas nuevas y este README actualizado (secciones 3, 9 y 17), y entregar el cambio
   con instrucciones exactas para Windows/CMD.
8. Si el cambio va a producción: seguir la sección 8.1 (`/opt/rinocost/deploy.sh`; un bloque de comandos a la vez). Si toca SQL escrito a mano,
   probarlo en PostgreSQL (la suite solo corre en SQLite).

---

## 16. Plan: bibliotecas, listas de precios, cotizaciones y publicación entre usuarios

*Estado: diseño acordado en conversación. Construido: solo el lector de la revista (16.4). El resto es plan.*

### 16.1 Qué se quiere
- Una **biblioteca básica** para que el usuario haga su presupuesto desde el primer día. Es la de la revista; luego se le suman
  ítems nacionales (solo como referencia) y las correcciones del dueño (unidades, nombres).
- Al abrir un ítem se ven **solo materiales, mano de obra y equipo**. Todo lo demás lo pone el modelo de cálculo del usuario (sección 7).
- Los **precios son de cada ciudad** y salen de **cotizaciones**; cada material, mano de obra y equipo está enlazado a su precio.
- Cada usuario arma **sus bibliotecas de ítems y sus listas de precios**, las **publica**, y otros **eligen** la que les convence;
  pueden **usarla** tal cual o **bajarla a su base** para modificarla.

### 16.2 Las tres capas (para no mezclar lo que cambia con lo que no)
| Capa | Qué guarda | Quién la cambia |
|---|---|---|
| **Biblioteca de ítems** | Ítems (APU): nombre, unidad, categoría y líneas (recurso + cantidad por unidad + origen del rendimiento). Sin precios ni indirectos. | Su autor |
| **Lista de precios** | Precio de cada recurso para una ciudad y una fecha, con su fuente (cotización, revista, usuario). | Su autor, a partir de cotizaciones |
| **Cotizaciones** | Proveedor, recurso, precio, condición (puesto en obra / en depósito), ciudad, fecha, vigencia, adjunto. | Quien cotiza |
Costear un ítem = Σ (cantidad × precio de la **lista elegida**) → **modelo de cálculo** del usuario → precio unitario. Cambiar de
ciudad es cambiar de lista; el ítem no se toca. Si la lista elegida no tiene el precio de un recurso, se **muestra** de qué otra lista
sale el que se usa (nunca en silencio) y el ítem queda marcado.
Cómo encaja con lo que ya existe: `Biblioteca` (ya tiene `publica` y `region_id`), `Recurso`, `Apu`/`ApuLinea` y `PrecioRecurso`
(valor, región, fecha, fuente). Falta: una **lista de precios** como entidad (hoy el precio cuelga del recurso), la **cotización**, la
ficha de publicación (autor, fuente, autorización, periodo, versión, estado) y el campo «solo referencia» / ámbito (nacional o ciudad)
del ítem.

### 16.3 Publicar, elegir, usar y bajar
- **Publicar:** el autor publica una biblioteca de ítems y/o una lista de precios con una **ficha**: nombre, descripción, ciudad,
  periodo, número de ítems, versión, fecha y autor (y, si aplica, fuente y autorización). Nada se publica solo.
- **Elegir:** catálogo de bibliotecas y listas publicadas, con búsqueda, filtro por ciudad/fuente/periodo y vista previa (ítems y
  precios) antes de decidir. Más adelante calificaciones y reportes.
- **Usar** = suscribirse en solo lectura: la biblioteca aparece en el buscador y en el motor de coincidencia, y se puede **copiar un
  ítem** al proyecto (el APU ya se copia al ítem hoy). Las versiones nuevas del autor se ofrecen, no se imponen.
- **Bajar a mi base** = copia **independiente y editable** (ítems, recursos y, si se quiere, la lista de precios) que recuerda de cuál
  viene (`origen`, versión). No se actualiza sola. Sirve para quien quiere partir de la base de otro y hacerla suya.
- Los datos privados de un usuario (proyectos, cotizaciones, perfiles de cálculo) nunca salen de su cuenta si no los publica.

### 16.4 Etapa A — La biblioteca básica de la revista (**hecho el lector; por probar**)
`python -m app.importers presnet revista.pdf --excel biblioteca.xlsx` (sección 8). Lo que se **verificó** sobre el PDF real:
- 421 páginas → **420 APU, 2.614 líneas**; 513 materiales, 42 de mano de obra y 36 de equipo distintos (según el nombre escrito);
  un solo precio por recurso en toda la revista. Las descripciones partidas en varias líneas, el análisis repartido en dos páginas
  (págs. 14–15) y los nombres que empiezan sobre «Actividad :» se reconstruyen.
- Se guarda **solo el costo directo**. Los indirectos de la revista se usan únicamente para **comprobar**: recalculando cada APU
  con el modelo B-2, **419 de 420 dan exactamente el precio impreso**.
- El que no coincide es un error de la propia revista (pág. 21, «Baranda metálica…»): las filas visibles suman Bs 590 en materiales
  y Bs 68,50 en mano de obra, pero los totales impresos son el doble (1.180 y 137) y el precio impreso (1.819,04) es el doble de lo que
  sale de las filas (909,52). No se sabe cuál es el correcto: se avisa y los datos quedan como están en el PDF.
- **La unidad del ítem no es confiable:** el PDF dice «M» en los 420. El lector **sugiere** una por ítem (`importers/unidades_sugeridas.py`:
  reglas sobre el nombre —EXCAVACION → m3, PISO → m2, TUBERIA → m, INODORO → Pza, PUNTO → Pto…— contrastadas con el consumo del recurso
  principal). Resultado sobre el PDF real: **331 con confianza alta, 83 media, 6 baja** (m2: 156, Pza: 100, m: 91, m3: 57, Pto: 10,
  Kg: 3, Glb: 3). Se marca como sugerida y con su motivo; el dueño las corregirá. Tampoco indica ciudad; trae el periodo
  (sep-2026 a feb-2027). Todo entra con origen de rendimiento «referencial».
- La hoja «Informe» del Excel lista las advertencias; hoy: el caso de la pág. 21 y la unidad.
Límites: las unidades sugeridas son reglas escritas a mano para esta revista (pueden fallar en ítems poco comunes); el lector está hecho para este formato; otro libro o edición puede traer variantes. No hay todavía pantalla en la app: se
importa por el Excel (que ya acepta la app).

### 16.5 Etapa B — Editar la biblioteca en pantalla (**hecho; por probar**)
Bibliotecas → **Abrir y editar** (o «Crear biblioteca vacía»). Pestañas **Ítems**, **Materiales**, **Mano de obra**, **Equipo**:
- **Ítems:** grupos y subgrupos a la izquierda; lista con buscador y filtro «solo sin unidad»; al abrir un ítem se editan nombre, unidad,
  código y grupo, y sus líneas por tipo (cantidad, precio, origen del rendimiento), con el **costo directo**. Para agregar una línea se
  escribe en un campo que sugiere los recursos de la biblioteca: si el nombre existe se completan unidad y precio; si es nuevo se
  agrega a la biblioteca de ese tipo. También: duplicar y borrar ítem.
- **Materiales / Mano de obra / Equipo:** tabla editable (nombre, unidad, precio de referencia, usos), alta de recursos sin pasar por un
  ítem, borrado con confirmación y **traer recursos de tus otras bibliotecas**.
- **Unidades:** se eligen de la lista del tipo (Kg, Pza, Glb, Rollo, m… / Hr, Día…) o se escribe cualquiera (se guarda sola).
- Falta: ítems nacionales marcados **«solo referencia»**, edición de unidades en bloque, ordenar ítems a mano, mover varios ítems
  de grupo a la vez, y copiar ítems de una biblioteca a otra. El flujo por Excel de la sección 8 sigue sirviendo para cambios masivos.

### 16.6 Etapa C — Listas de precios por ciudad y cotizaciones
- Entidad lista de precios (ciudad, fecha, fuente) y cotizaciones que la alimentan; enlazar cada material, mano de obra y equipo a su
  precio; el proyecto elige su lista de precios (por defecto, la de su ciudad) y el precio mostrado de cada ítem usa esa lista y el
  modelo de cálculo elegido.
- Importar cotizaciones desde Excel; historial de precios por recurso.

### 16.7 Etapa D — Cuentas
Registro e ingreso (correo y contraseña con hash, sesión con tokens, recuperación por correo), `usuario_id` en proyectos,
bibliotecas, listas, cotizaciones, perfiles de cálculo y equivalencias, con todas las consultas filtradas por dueño; roles
(`usuario`, `curador`, `admin`). Los datos actuales se asignan a la cuenta que elijas (`python -m app.auth.adoptar`). *Hecho en las etapas 0.1 y 0.2, salvo recuperación por correo y el rol `curador`.* Seguridad mínima: HTTPS, límite de intentos, CORS cerrado.
Va antes de publicar entre usuarios: sin identidad no hay autor.

### 16.8 Etapa E — Publicación entre usuarios (**primera versión hecha; por probar**)
Hecho (10-dic-2026, ver sección 17): ficha de publicación (biblioteca, plantilla o proyecto), catálogo público con búsqueda y orden,
perfil público, **llevar a mi cuenta** (todo o una parte, como copia independiente), calificación 1–5 por persona, comentarios que el
autor puede deshabilitar, visibilidad pública / personas elegidas / privada y retiro por el administrador. **Falta:** «usar» sin copiar
(suscripción de solo lectura), versiones del autor, reportes de la gente, notificaciones y moderación previa. Revisión de lo publicado
antes de que salga: **por decidir** (sección 12).

### 16.9 Licencia
El usuario indica que **tiene autorización** de la revista. Quedan dos cuidados: dejar constancia (quién autorizó, cuándo, alcance) en
la ficha de la biblioteca (`fuente`, `autorización`) y comprobar que el alcance cubre un servicio de pago, mostrarla a otros usuarios y
que puedan **bajarla completa**; el sistema debe poder retirar una biblioteca. No es asesoría legal.

### 16.10 Orden de construcción
| Etapa | Contenido | Se considera lista cuando |
|---|---|---|
| A | Lector de la revista → Excel → biblioteca en la app | el usuario la importó, puso las unidades y la ve en «Bibliotecas» |
| B | Editor de ítems en pantalla (**hecho, por probar**); falta «solo referencia» y edición en bloque | cambia una unidad y crea un ítem y un recurso desde la pantalla |
| C | Listas de precios por ciudad y cotizaciones | un mismo ítem da precios distintos al cambiar de ciudad |
| D | Cuentas y datos privados | dos usuarios no ven los datos del otro (pruebas de acceso) |
| E | Publicar, elegir, usar y bajar | un usuario publica y otro la usa y la baja a su base |

---

## 17. Registro de cambios
**24-dic-2026 — Datos de obra, comodidad de la tabla y tipos de columna nuevos**
- Columnas «Horas-hombre» (por unidad y parcial, con suma por módulo y proyecto) y «Estado del APU». Las horas salen de la mano de obra del APU; una línea en días cuenta 8 horas.
- Pegar desde Excel sobre **Precio unitario** (ítems sin APU) y sobre **Cantidad** (al editar un ítem propio). Todo o nada.
- En «Columnas»: inmovilizar hasta la columna elegida y alto de filas. Se guardan en el navegador de cada persona.
- Tipos nuevos: **Enlace** (web o correo) y **Selección múltiple**. Sin migración.

**24-dic-2026 — Más opciones en las columnas propias**
- Desde el menú ⋯ de un encabezado: **duplicar** (con sus valores) e **insertar** una columna a la izquierda o a la derecha.
- En la ventana de la columna: descripción, unidad (kg, m², h), color del encabezado e «Incluir en Excel y PDF».
- Totales nuevos: el menor, el mayor y cuántos hay. Sin migración.
- **Corrección:** en documentos en otra moneda, los totales de las columnas de dinero quedaban en bolivianos.

**24-dic-2026 — Funciones nuevas para fórmulas y autocompletado**
- Condicionales, puesto y acumulado, redondeo a múltiplos, texto y fechas; sugerencias al escribir. Detalle en «Columnas propias del presupuesto». Sin migración.
- **Corrección:** en el Excel, `SUMA.PROYECTO` de una columna de porcentaje daba 100 veces menos que en la aplicación; ahora sale con sus valores.

**23-dic-2026 — Incidencia y Pareto, menú de columnas agrupado y vistas guardadas**
- Cuatro columnas de análisis, menú con grupos y buscador, vistas reutilizables entre proyectos. **Migración 0036.** Detalle en «Vista de columnas».

**23-dic-2026 — Ancho ajustable, arrastrar encabezados y PDF según la vista**
- Cada columna cambia de ancho desde su borde y de lugar arrastrando el título; nuevo PDF «Mi presupuesto». Se alinearon en el teléfono las columnas de costos y propias. Sin migración. Probado en Chromium (escritorio y teléfono emulado). Detalle en «Vista de columnas».

**22-dic-2026 — Los documentos siguen las monedas que eligió la persona (una o dos)**
- **Regla (`services/monedas.moneda_de_documento`, la misma que `vistaDeProyecto` del frontend):** sin pedir moneda, PDF (B-1, B-2, hoja B-2 de un ítem), Excel y la vista previa del diseño salen como la
  persona ve la app. Proyecto en otra moneda -> la suya, con su cambio congelado. Proyecto en bolivianos -> la moneda principal de «Monedas», **con su cambio de hoy** (manual si lo escribió; si no, el oficial).
  Si a esa moneda le falta cotización se cae a bolivianos, como la pantalla, y la descarga no falla.
- **Dos monedas:** con «ver ambas», las cifras salen en la principal y el **total** se repite como «Equivalente en …» en la nota del pie (PDF y Excel), marcado como informativo
  (`moneda_doc.agregar_secundaria`, `nota_secundaria`). En un proyecto con otra moneda, el equivalente va en bolivianos. La segunda moneda no cambia ninguna cifra del documento.
- **Pedir una moneda:** `moneda=BOB` (formularios oficiales: salen en bolivianos y sin equivalente), la propia del proyecto (cambio congelado) o cualquier otra con cotización (cambio de hoy; sin cotización -> 422).
  Antes solo se admitía la del proyecto. El menú «Descargar» pregunta «Como lo ves» o «Solo en bolivianos».
- **RUPE** sigue saliendo siempre en bolivianos (archivos para una plataforma oficial). **Sobre el cronograma:** no lleva dinero, no cambia.

**20-dic-2026 — Totales de la hoja B-2, Excel según la vista y filtrar/ordenar columnas integradas**
- **Columnas «Total materiales / mano de obra / equipo (B-2)»** (y sus parciales), tal como las imprime el B-2 (la de mano de obra con cargas sociales e IVA; la de equipo con herramientas). Las seis secciones suman el precio unitario. Los títulos de las columnas directas pasaron a «(directos)» para no confundirlas. Atajos «Composición B-2» y «B-2 parcial» en el menú «Columnas».
- **El Excel respeta la vista:** «Mi presupuesto» sale con las columnas visibles y en su orden. **Corrección:** una fórmula con `[Utilidad]`, `[Gastos generales]` o `[Impuestos]` se exportaba como valores fijos; ahora sale como fórmula viva.
- **Conversión de moneda:** las columnas de costos y sus totales se recalculan en la moneda del documento (antes habrían salido en bolivianos).
- **Filtrar y ordenar** por Descripción, Unidad, Cantidad, Precio, Total y todas las de costos.
- Nuevo módulo `costos/costos_item.py`. **Probado:** valores B-2 verificados por un camino independiente; Excel recalculado con LibreOffice y comparado celda por celda con la aplicación (y una prueba de mutación que confirma que esas pruebas detectan errores); rótulos e ids de columnas comparados entre servidor y pantalla.

**19-dic-2026 — Gastos generales, utilidad e impuestos como columnas y variables de fórmula**
- Siete columnas por unidad y siete parciales en total (se suman a las de costos directos). Variables de fórmula `[Gastos generales]`, `[Utilidad]`, `[Impuestos]`. Detalle en «Vista de columnas».
- **Compatibilidad:** un proyecto con una columna propia llamada «Utilidad», «Gastos generales» o «Impuestos» no cambia: en sus fórmulas esa columna gana a la variable nueva (`columnas._es_variable`), y puede seguir editándose sin cambiarle el nombre.
- Los textos de ayuda de «Mano de obra» y «Equipo» ahora aclaran que son directos del APU y por qué no coinciden con los totales de esa sección en la hoja B-2.
- **Probado:** valores verificados por un camino independiente (el modelo B-2 llamado directamente) en 3 ítems, 2 módulos y el proyecto; precio a mano; modelos sin secciones; compatibilidad de nombres; desajuste de ids entre servidor y pantalla.

**19-dic-2026 — Vista de columnas por proyecto y columnas de costos del APU**
- Todas las columnas de la tabla (también las seis de siempre) se pueden mostrar, ocultar y reordenar, por proyecto. Nuevas columnas de costos por unidad y parciales (Materiales, Mano de obra, Equipo, Costo directo), con totales por módulo y proyecto. Detalle en «Columnas propias del presupuesto → Vista de columnas».
- **Migración `0035`** (`proyecto.vista_columnas`, idempotente). Endpoint nuevo `PUT /proyectos/{id}/vista-columnas`. `POST /proyectos/columnas/{id}/mover` sigue existiendo y acompaña a la vista guardada.
- **Frontend:** el CSS de la tabla pasó de `nth-child` a clases; `api.moverColumna` se quitó (la pantalla usa la vista).
- **Probado:** 30 pruebas nuevas en el servidor (vista, costos y totales con cifras calculadas a mano, aislamiento entre personas) y 23 en la pantalla; suites completas en verde. **Por probar en pantalla:** la tabla en navegador y en teléfono.

**13-dic-2026 — Monedas: cotizaciones de bancos centrales, vista en otra moneda, cambio congelado por proyecto y exportación en esa moneda**
- **Regla de oro:** todo se sigue guardando y calculando en **bolivianos**. La moneda solo decide cómo se ve y cómo se interpreta lo que se escribe. Cambio siempre = «bolivianos por 1 unidad».
- **Datos (migración `0033`):** `tipo_cambio` (cotización compartida: moneda, fecha del dato, fuente, `oficial`|`cruzado`, detalle), `preferencia_moneda` (por persona: principal, secundaria, ver ambas,
  cambios manuales), `proyecto.moneda/tc_valor/tc_fecha/tc_fuente` (cambio **congelado**) y `item`/`apu_linea` `.moneda_origen/.monto_origen` (lo que la persona escribió en otra moneda). El catálogo
  de monedas vive en código (`app/monedas/catalogo.py`): BOB, USD, EUR, PEN, CLP, ARS, BRL, PYG, COP, MXN, VES.
- **Fuentes (`app/monedas/fuentes.py`):** BCB (página del TCO, HTML: es el precio de **compra**; desde jun-2026 se fija a diario), BCRP, BCRA, Banco Central do Brasil (PTAX) y BCE. Solo el BCB da bolivianos,
  y solo contra el dólar: las demás se calculan **en cruz por el dólar** y se marcan `cruzado`. Cada fuente tiene un `parsear_*` puro (probado sin internet) y una descarga; si una falla o cambia de formato se
  informa por fuente y no se inventa nada. CLP, PYG, COP y VES: solo manual por ahora (Chile pide clave; Paraguay no tiene API). **Las conexiones reales no se probaron desde el entorno de desarrollo: probar «Actualizar» en el servidor.**
- **API (`api/monedas.py`):** `GET /monedas`, `GET /cotizaciones`, `POST /cotizaciones/actualizar` (no consulta de nuevo si se hizo hace <10 min), `GET /cotizaciones/efectiva`, `GET|PUT /configuracion/moneda`,
  `PUT /configuracion/moneda/cambio`, `GET|PUT /proyectos/{id}/moneda` (`mantener: bs|origen`). Cambio efectivo de una persona = el suyo manual si lo escribió; si no, el último oficial.
- **Precios escritos en otra moneda:** `PrecioIn`/`LineaEditIn`/`LineaNuevaIn`/`PrecioRecursoIn` aceptan `moneda`. Se guarda el precio en bolivianos **y** lo que se escribió (`moneda_origen`, `monto_origen`).
  Al actualizar el cambio del proyecto: `bs` deja fijos los bolivianos; `origen` recalcula los bolivianos de lo escrito en la moneda del proyecto (lo escrito en otra moneda no se toca y se avisa).
  Lo que la app cambia por su cuenta (restablecer, ajustar presupuesto, buscar) borra el origen. Preguntas también guarda el origen; los importadores no (entran como bolivianos).
- **Avisos:** un proyecto con CUCE, modalidad virtual o B-1 importado que se pone en otra moneda muestra el aviso de que los formularios oficiales se presentan en bolivianos (no bloquea).
  Aviso informativo si el cambio del proyecto tiene 7 días o más.
- **Exportar (`exportadores/moneda_doc.py`):** Excel, B-1 y B-2 (PDF) salen en la moneda del proyecto (o en bolivianos con `moneda=BOB`). **Se convierte el precio de cada recurso y se recalcula todo con el motor
  de la app**, así el B-1 y el B-2 coinciden y las sumas cuadran; el total puede diferir en centavos de «total en bolivianos ÷ cambio» y el documento lo dice en una nota. `numero_a_letras(valor, moneda)`.
  Siguen en bolivianos (oficiales): propuesta virtual y archivos del RUPE, y el botón «Usar Bs…» de los conflictos RUPE.
- **Pantallas del proyecto en la moneda del proyecto:** `AjusteIn.moneda`, `RespuestaIn.moneda` y `ProyectoDatosIn.moneda` (precio referencial) indican en qué moneda escribió la persona; el servidor pasa a bolivianos con el cambio
  congelado (`monedas_srv.cambio_de_trabajo`) y el motor sigue en bolivianos. Los mensajes que arma el servidor («Bs 1.340,00») salen en la misma moneda (`ajuste._msg` con un `ContextVar`, `preguntas` con
  `texto_importe`). `GET /items/{id}/hoja-b2` sale en la moneda del proyecto con las mismas cifras que su PDF (`moneda=BOB` para bolivianos). Los costos del cronograma son parámetros de cálculo: se convierten en el navegador.
- **Comunidad:** todo precio publicado está en bolivianos; cada persona los ve convertidos a SU moneda (`SelectorMonedaVista`, que guarda su preferencia). El campo «Moneda» del formulario de publicar se quitó
  (`precios_moneda` se envía siempre `BOB`; el valor antiguo se ignora al mostrar).
- **Frontend:** `src/moneda.ts` (vista, formato, entrada de precios) reemplaza a varias copias de `bs()`; `monedaContexto.tsx`; pantalla «Monedas» (`PanelMonedas`); control `MonedaProyecto` con vista de referencia
  temporal (no guarda y no deja editar). **Regla: nunca mostrar un número convertido donde lo que se escribe se interpreta como bolivianos.**
- **Al desplegar:** `alembic upgrade head` (`0033` y `0034`), pulsar «Actualizar» en la pantalla Monedas y **revisar `ConfiguracionIa.tipo_cambio_bob_usd`** (el valor por defecto 6,96 está desactualizado: el dólar oficial pasó de 11).
- **Bibliotecas en otra moneda (migración `0034`):** `recurso.moneda_origen/monto_origen`. En el editor de bibliotecas lo que se escribe se interpreta en la moneda que la persona ve (con SU cambio de hoy), se guarda en
  bolivianos y se recuerda lo escrito (recursos y líneas; duplicar y copiar lo conservan; una línea sin precio propio hereda el del recurso con su origen). `POST /bibliotecas/{id}/actualizar-cambio {moneda}` recalcula,
  con el cambio de hoy, solo lo escrito en esa moneda (botón «Recalcular lo que escribí en USD al cambio de hoy»). El precio que se rellena solo al elegir un recurso existente no se reenvía.
- **Pruebas:** `tests/test_monedas_fuentes.py`, `test_monedas_api.py`, `test_monedas_exportar.py`, `test_monedas_bibliotecas.py`, `test_monedas_pantallas.py`, `src/moneda.test.ts`. `test_calculadoras_ampliadas` falla desde antes (401 sin sesión); no es de esta función.


**10-dic-2026 — Primer despliegue en producción de la versión con cuentas (servidor Linux, PostgreSQL)**
- Se actualizó el servidor (`rinocost.casoval.com`) desde el código del 26-nov a `a129095` (cuentas, planes, BIM, cronograma, calculadoras, etc.). Base de producción **vacía a propósito**
  (esquema recreado con Alembic hasta `0008`), un administrador creado, frontend recompilado. Detalle y comandos: **sección 8.1**.
- Nuevo `tools/deploy/migrar_base.sh`: paso de base de datos del despliegue (migra + siembra con `init_db`, exige PostgreSQL, oculta la contraseña). El `deploy.sh` del servidor
  (fuera del repo) pasó a: `git pull --ff-only` → `pip install` → `migrar_base.sh` → `npm ci` + build con 1,5 GB de memoria → reinicio → comprobación. Antes no migraba y compilaba con 512 MB (falla).
- **Corregido:** `auth/adoptar.py` comparaba `predefinida = 0` (SQLite); en PostgreSQL daba `operator does not exist: boolean = integer` y `crear_admin` fallaba al ofrecer datos previos
  (la cuenta sí se creaba). Ahora es `NOT predefinida`. Pruebas de aislamiento, cuentas y migraciones: 53 correctas (en SQLite).
- **Pendiente:** respaldo diario de la base con cron (8.1); decidir si el registro público queda abierto (`REGISTRO_ABIERTO`); probar en el navegador, sobre PostgreSQL, las pantallas nuevas
  (cuentas, administración, planes, BIM, cronograma): hasta ahora solo corrían en SQLite en las pruebas automáticas.

**10-dic-2026 — Página principal y comunidad (etapa E, primera versión)**
- **Portada** (`components/Portada.tsx`, `SitioPublico.tsx`): lo que ve quien no ha iniciado sesión. Beneficios en corto, tres pasos, una muestra de la comunidad con cifras reales y botones para crear cuenta. Con sesión se entra directo a la app. Rutas por «#» (`ruta.ts`): `#/` inicio, `#/comunidad`, `#/p/ID` publicación, `#/u/ID` perfil, `#/mias`, `#/entrar`, `#/registro`; un enlace compartido abre la app en esa publicación y, si hacía falta iniciar sesión, se vuelve a ella al entrar.
- **Publicar** (`BotonPublicar`, en Bibliotecas, Plantillas y la lista de proyectos): una **ficha** sobre algo que la persona ya tiene; nada se publica solo. Tablas nuevas (migración `0009`, idempotente): `publicacion`, `publicacion_acceso`, `publicacion_llevada`, `calificacion`, `comentario`. Si el autor borra la biblioteca o el proyecto, la publicación se va con ellos (y las consultas no dependen de que la base tenga claves foráneas activas).
- **Quién ve qué** (`services/comunidad.py`, `puede_ver`): *pública* (cualquiera, incluso sin cuenta), *usuarios* (solo las cuentas que el autor indique por correo) y *privada* (solo el autor). Una publicación no visible responde 404 igual que una inexistente. Mirar el catálogo, una publicación y un perfil no pide sesión; publicar, llevar, calificar y comentar sí. El perfil público no muestra correos.
- **Aislamiento intacto:** el contenido ajeno se LEE con una sesión sin dueño (`_lector`) solo después de comprobar el derecho, y se copia a datos simples; se ESCRIBE con la sesión de la persona. Así lo traído nace con su dueño y pasa por los límites de su plan (el plan Gratis, con una biblioteca, no puede traer otra: 403 y no queda nada a medias). La copia no deja ningún vínculo con el original. `test_aislamiento` excluye `/comunidad/` del barrido de «ninguna ruta GET devuelve datos de otra cuenta» porque es pública a propósito (sigue exigiendo que no haya errores 500 ni filtraciones de datos de Ana); lo que cada visita puede ver lo prueba `test_comunidad.py`.
- **Llevar a mi cuenta:** biblioteca → nueva o a una de las tuyas (si ya tienes un ítem con el mismo nombre y unidad, no se toca y se avisa), entera o por ítems/grupos (un grupo trae sus subgrupos); plantilla o proyecto → **plantilla** nueva (sin cliente, ubicación ni datos de pliego; el nombre no choca con tus plantillas), entera o por módulos/ítems. Los rendimientos traídos quedan con origen `comunitario`, y la biblioteca nueva anota de quién viene. Cada persona cuenta una vez en «copias»; el autor no cuenta.
- **Calificar y comentar:** 1 a 5 estrellas, una por persona (volver a calificar la reemplaza; no se califica lo propio). El orden «mejor calificadas» suaviza el promedio con 3 votos de ajuste para que una sola estrella perfecta no gane a lo muy querido. Los comentarios son texto plano (máx. 1 000 caracteres); el autor puede deshabilitarlos: mientras estén deshabilitados no se ven ni se aceptan nuevos, y los ya escritos se conservan. Los borra quien los escribió, el autor de la publicación o el administrador.
- **Moderación mínima:** el administrador puede retirar y restaurar una publicación (la ve solo su autor, con el motivo). Reportes de la gente y revisión previa siguen pendientes (sección 12).
- **Límites conocidos:** compartir «con personas elegidas» es por correo y, como todavía no se verifica que el correo sea de quien se registra, no es un candado fuerte (se apoya en el 2.º factor de la sección 16.7 cuando exista). No hay límite de velocidad para comentarios. La vista previa muestra hasta 3 000 ítems (llevar todo trae todos). La búsqueda sin tildes depende de SQLite/PostgreSQL.
- **Pruebas:** `tests/test_comunidad.py` (31 pruebas, con sesiones y cookies reales). Suite completa: 1139 pruebas OK (15 omitidas, como antes). Frontend: `tsc` sin errores y `npm run build` correcto; además una prueba de humo con el servidor real y el build cargado en jsdom (visita, persona con sesión y autora). No se ha visto en un navegador real: falta que lo pruebes.


**11-dic-2026 — Comunidad: perfil, precios, reportes y ventana propia (etapa E, segunda versión)**
- **Ventana aparte:** la comunidad ya no es una vista más de la app. `ComunidadShell.tsx` es un sitio con su propia cabecera, navegación y estilo (`cmx.css`, todo bajo `.cmx`; redefine las variables de la app solo ahí). Lo ven igual las visitas y quien tiene sesión; esta persona tiene «← Volver a RinoCost» y un menú con su perfil. «Comunidad» del menú de la app abre `#/comunidad`. Se muestra a tamaño real (anula el 85 % de la app con `html:has(.cmx-pagina)`).
- **Perfil en la comunidad** (`PerfilComunidad`, `#/mi-perfil`): alias, foto, ciudad y una línea sobre la persona. Todo opcional: sin alias se muestra su nombre. El alias es único aunque cambien mayúsculas, tildes o separadores («Ana_G» = «ana.g») y no se admiten los que suplantan al equipo («RinoCost», «Soporte…», «admin…»; el administrador sí puede). Quien puso alias solo se encuentra por el alias, no por su nombre real. La foto se endereza, se recorta en cuadrado de 256 px y se guarda como WebP (sin datos EXIF); se acepta JPG, PNG o WebP de hasta 3 MB y se sirve pública con caché versionada. Requiere `pillow` (agregado a `requirements.txt`).
- **Datos de precios por publicación:** ciudad (si no se escribe, la de la región de la biblioteca o la del perfil), moneda (3 letras) y fecha a la que están al día (por defecto hoy; no puede ser futura). Se ven en las tarjetas y en la ficha; con más de 6 meses se marcan como viejos. El catálogo filtra por ciudad y la busca en el texto. La biblioteca no guarda cuándo se tocó por última vez, por eso la fecha la declara el autor (con «Marcar como actualizados hoy»).
- **Reportes de usuarios** (`Reporte`): cualquier persona con cuenta puede reportar a otra desde su perfil, una publicación o un comentario, con motivo (spam, ofensivo, suplantación, datos engañosos, derechos de autor, otro) y detalle. Reglas: no a sí misma; no uno repetido mientras el anterior está pendiente; máximo 10 por día; solo se puede reportar lo que la persona puede ver. Se guarda una **copia del comentario o título** al reportar, para que borrarlo no destruya la prueba. La persona reportada nunca sabe quién fue. El administrador los ve en Administración → Reportes (con nombres reales, correos y cuántos reportes pendientes acumula cada persona) y los marca «atendido» (con opción de retirar la publicación y/o suspender la cuenta, cerrando sus sesiones; no a administradores) o «descartado». Todo queda en la auditoría. No hay revisión previa del administrador antes de publicar.
- **Migración 0010** (idempotente): columnas de precios en `publicacion` y tablas `perfil_comunidad` y `reporte`.
- **Pruebas:** `test_comunidad.py` ahora tiene 61 pruebas. Frontend: `tsc` y `vite build` sin errores, 34 pruebas de vitest, y un recorrido en Chromium real (visita, perfil, reporte, resolución por el administrador). Nota: `test_aislamiento::test_acceso_directo_por_id_da_404` falla cuando se corre toda la carpeta `tests` junta, **también sin estos cambios** (contaminación entre archivos de prueba; aislado pasa).

**12-dic-2026 — Foro de la comunidad, «Comunidad» aparte en el menú y vista previa del PDF completa**
- **Vista previa cortada (causa y arreglo):** la vista previa de «Diseño de formularios» usaba el visor de PDF del navegador dentro de un `<iframe>` con `#view=FitH`. La app se muestra con `html{zoom:.85}` y el visor de Chrome/Edge calcula mal el ajuste al ancho con ese zoom, así que la hoja salía más ancha que el recuadro y se cortaba por la derecha (en el B-2 horizontal se perdían las columnas del final). Ahora `components/VisorPdf.tsx` dibuja cada hoja con **pdf.js** (`pdfjs-dist` 4.10.38, cargado solo al abrir esa pantalla): ajuste «Ancho» u «Hoja entera», acercar/alejar, y conserva el punto de lectura al cambiar colores o letra. «Abrir en otra pestaña» y «Descargar PDF» dan el PDF real. Costo: ~110 KB comprimidos de código más ~1,4 MB del lector (`pdf.worker`), que se descargan una vez y quedan en caché; con internet lento se nota la primera vez.
- **«Comunidad» en el menú:** salió de la lista de secciones (`MenuLateral.tsx`, `SECCIONES` y `PESTANAS`) y ahora es un botón propio, con borde del color de acento y una flecha de «salir», **separado** junto a «Apariencia» y la cuenta (a la derecha en la barra superior y en la cinta; al pie del menú a la izquierda). Sigue abriendo `#/comunidad`, el sitio con su propia cabecera. Estilos al final de `styles.css` (bloque «Comunidad: un portal aparte»).
- **Foro** (dentro de la comunidad, `#/foro`, `#/foro/nuevo`, `#/foro/t/ID`; pestaña «Foro» en la cabecera de la comunidad):
  - *Servidor:* `services/foro.py` (reglas), `api/foro.py` (rutas `/foro/...`), tablas `foro_tema`, `foro_respuesta`, `foro_me_sirve` y columnas `tema_id` y `foro_respuesta_id` en `reporte` (migración **0015**, idempotente; la 0014 es la de la propuesta virtual). Nueve categorías fijas (`CATEGORIAS`).
  - *Quién puede qué:* mirar es público (sin cuenta); abrir temas, responder, «me sirvió» y reportar piden sesión. Un tema cerrado se lee pero no admite respuestas. Solo el autor (o el administrador) marca la respuesta que resolvió el tema, cierra o reabre. El autor borra su tema solo mientras nadie más haya respondido; el administrador borra, fija arriba, retira (oculta) y restaura temas y respuestas. Un tema o respuesta retirados dejan de verse para todos salvo su autor y el administrador (la respuesta retirada se ve como «retirada por moderación», sin texto ni autor). «Me sirvió» no se puede dar a lo propio.
  - *Freno al abuso:* 8 temas y 60 respuestas por persona y día, nada idéntico en 10 minutos, máximo 5 enlaces por mensaje y sin enlaces en el título. Los mensajes se muestran como texto: solo los enlaces `http(s)` son clicables (`rel="noopener noreferrer nofollow ugc"`); nunca se inserta HTML.
  - *Reportes:* usan la misma cola de la comunidad (`/comunidad/reportes`); el administrador ve el tema o la respuesta (con copia del texto) y, al atender, puede retirarlo. El perfil público muestra cuánto participa la persona en el foro.
  - *Pantallas:* `Foro.tsx` (lista con categorías, búsqueda, orden y «Mis temas»), `ForoTemaNuevo.tsx`, `ForoTemaVista.tsx`; estilos en `foro.css` (dentro de `.cmx`).
- **Pruebas:** `test_foro.py` (23) y `formatoForo.test.ts` (9). Suite del servidor completa: 1285 pruebas OK (13 omitidas). Frontend: `tsc` y `vite build` sin errores y 62 pruebas de vitest. Recorrido en Chromium real: barra superior, visor del PDF (sin desborde horizontal), crear tema, responder desde otra cuenta, marcar solución, lista y vista móvil; sin errores en la consola.
- **Pendiente / no probado:** notificaciones (nadie se entera por correo de que le respondieron), citar o responder a una respuesta concreta (hoy las respuestas son una lista simple), subir imágenes a un tema, suscribirse a un tema, búsqueda con tildes insensibles (hoy distingue tildes), y paginación de respuestas (se muestran hasta 500 por tema). El visor de PDF no se probó con Edge/Chrome de Windows ni con PDF de más de 10 hojas.

**13-dic-2026 — Registro con verificación de correo y datos personales**
- **Flujo.** Crear cuenta ya no crea nada hasta confirmar el correo. (1) `POST /auth/registro/solicitar`: nombres, apellidos, correo y contraseña; se guarda un registro pendiente (tabla `registro_pendiente`, la clave con hash) y llega un **código de 6 dígitos** al correo. (2) `POST /auth/registro/verificar`: con el código correcto recién se crea el `Usuario` (con `correo_verificado_en`) y queda la sesión abierta. (3) La app pide el resto de los datos (`GET/PUT /auth/perfil`) antes de entrar. Además `POST /auth/registro/reenviar` y `GET /auth/opciones-registro` (las listas del formulario, para que backend y pantalla no se desalineen). Código en `auth/registro.py`; la pantalla, en `Acceso.tsx` (pasos de cuenta y de código) y `CompletarPerfil.tsx` (dos pasos).
- **Seguridad del código.** Vive 10 minutos, se guarda solo como hash con sal, se compara en tiempo constante, 5 intentos y hay que pedir otro, 60 s entre envíos, 5 envíos por hora por correo, 10 por hora por IP y topes totales (`REGISTRO_MAX_HORA`, `REGISTRO_MAX_DIA`) para cuidar la cuota del buzón. Las filas ya verificadas se conservan 24 h sin clave ni código, para que sigan contando en los límites. La IP por la que se limita es la de la conexión: **detrás de nginx hay que pasar `X-Forwarded-For`** (uvicorn ya lo respeta desde 127.0.0.1); si todas llegan como `127.0.0.1` el límite por IP se ignora a propósito (no sirve para distinguir) y quedan los de correo y totales.
- **Filtros antes de enviar** (`auth/dominios.py`): correos desechables (lista propia, ampliable con `CORREOS_BLOQUEADOS`) y dominios sin registros MX/A (consulta DNS con `dnspython`; si el DNS falla se deja pasar; `VERIFICAR_MX=0` la apaga). No prueban que el buzón exista: eso solo lo prueba el código.
- **Correo** (`app/correo.py`). Modo `smtp` si hay `SMTP_HOST` (Hostinger: `smtp.hostinger.com`, 465 SSL o 587 STARTTLS, usuario = el correo completo; funciona igual con Resend, Brevo, SES…), `consola` sin él (el código se escribe en el log del servidor: desarrollo) y `memoria` en las pruebas. Con `COOKIE_SECURE=1` y sin SMTP el registro se detiene con un 503 explicado en vez de fingir el envío. Si el servidor de correo falla no queda nada a medias. **Para que los correos lleguen a la bandeja y no a spam** hay que configurar SPF, DKIM y DMARC del dominio en el DNS (el proveedor del correo muestra los registros que hay que copiar en el DNS). Los buzones de Hostinger tienen límite diario de envío según el plan: pon `REGISTRO_MAX_DIA` por debajo.
- **Datos personales** (tabla `perfil_usuario`, 1 a 1; no se muestran a otras personas): nombres y apellidos (`Usuario.nombre` se mantiene como «nombres apellidos», porque lo usan la comunidad, el foro y el panel), país de residencia, ciudad (opcional), **celular con código de país**, fecha de nacimiento (mayor de 18, `EDAD_MINIMA`), profesión (lista + «otra»), **cómo supo de la aplicación** (lista + detalle), empresa (opcional), novedades por correo (opcional) y aceptación de términos con su versión (`VERSION_TERMINOS`: si cambia, se vuelven a pedir). Las listas viven en `auth/opciones.py`.
- **Celular.** Se guarda en E.164 (`+59171234567`) con el país elegido. Backend: `phonenumbers` (`auth/telefonos.py`); pantalla: `libphonenumber-js/max` (las mismas reglas por país, +20 KB comprimidos). Al pegar un número con «+» la bandera cambia sola. El selector (`SelectorPais.tsx`) es un desplegable propio con buscador por nombre, código o prefijo, teclado y grupos *Frecuentes / América / Resto del mundo*; los nombres de países salen en español del propio navegador (`Intl.DisplayNames`). **Banderas:** imágenes WebP de 64×48 en `frontend/public/banderas/` (243 países, 126 KB en total), convertidas de `flag-icons` (MIT; licencia incluida en esa carpeta). No se usan emojis porque en Windows no se dibujan (salen como letras «BO»). Ascensión (AC) y Tristán de Acuña (TA) no tienen bandera y no se ofrecen.
- **Cuentas que ya existían.** La migración `0025` (idempotente) las deja con el correo verificado (toma su fecha de creación) para que nadie pierda el acceso, y a todas, incluida la del administrador, la app les pide completar el perfil **una vez** en su próximo ingreso (el servidor no lo exige en las demás rutas; es una pantalla de la app, `ProveedorSesion`). Los administradores que crea `crear_admin` quedan verificados.
- **Administración.** El listado de cuentas muestra «Correo sin verificar», profesión, país y celular, y el CSV suma esas columnas (más ciudad, empresa, edad y cómo supo). La fecha de nacimiento exacta no sale de la base: solo la edad.
- **Cuentas creadas por el registro antiguo** (`POST /auth/registro`) ya no se pueden crear salvo con `REGISTRO_SIN_VERIFICAR=1`; las pruebas que dependían de él lo activan.
- **Despliegue.** `pip install -r requirements.txt` (nuevas: `phonenumbers`, `dnspython`), `npm ci` y compilar (nueva: `libphonenumber-js`), migrar (`0025`) y completar el `.env` con el SMTP; luego `systemctl restart rinocost`. Mientras no haya SMTP, con `COOKIE_SECURE=1`, nadie puede registrarse (sí iniciar sesión).
- **Fechas en día/mes/año en toda la app** (`CampoFecha`, `CampoFechaHora`, `fechaCampo.ts`). El `<input type="date">` nativo muestra la fecha en el idioma del navegador (`mm/dd/aaaa` y meses en inglés en uno en inglés). Se reemplazaron los 8 campos de fecha y los 2 de fecha y hora (promociones del administrador) por un campo de texto con máscara `dd/mm/aaaa` (las barras se ponen solas; acepta `5/3/1990` y fechas pegadas como `1990-03-15`) y un calendario propio en español: semana desde el lunes, mes y año a elegir (para un cumpleaños se abre en la mayoría de edad), días fuera de rango deshabilitados, «Hoy» y «Borrar», teclado completo (flechas, Re Pág/Av Pág, Inicio/Fin, Esc, Alt+↓) y modo oscuro. La hora va en 24 horas. Hacia el servidor el valor sigue siendo `AAAA-MM-DD` (y `AAAA-MM-DDTHH:MM`), así que no cambia ningún dato ni API. Una prueba (`fechaCampo.test.ts`) falla si alguien vuelve a poner un campo de fecha, fecha y hora u hora nativo.
- **Paneles flotantes** (`useFlotante`). El calendario y la lista de países se dibujan fuera de la tarjeta, con posición fija: dentro de la ventana modal (`<dialog>`) si el campo está en una, hacia arriba si abajo no cabe, reajustados al cambiar la ventana o hacer scroll. Compensan el `zoom` de la interfaz (`html{zoom:var(--escala)}`): lo que mide `getBoundingClientRect` y lo que se escribe en `left/top` difieren por ese factor. Antes la lista de países se recortaba porque `html` y `body` tienen `overflow` y, con el zoom del 85 %, la página queda más baja que la ventana. Ojo al diseñar: `styles.css` da estilo global a `table`, `th`, `td` (ancho mínimo de 640 px) y a la clase `.campo`; los componentes nuevos usan clases propias (`acceso-campo`, `fecha-*`, `pais-*`) y anulan lo global donde hace falta.
- **Pruebas.** Backend: `tests/test_registro_verificacion.py` (64: flujo, códigos, límites, correo con SMTP simulado, dominios, DNS simulado, celulares por país, perfil, migración, panel); suite completa 1437 correctas (16 omitidas). Frontend: `paises`, `telefono`, `perfilForm`, `fechaCampo` y `registro` (56 nuevas; 132 en total), `tsc` y `npm run build` correctos. Además se recorrió el registro completo en Chromium sin ventana (versión 158) contra el servidor real con SQLite, con la escala de interfaz del 85 %: formulario en dos pasos, calendario, selector de países con banderas, tabla con scroll, ventana modal, modo oscuro, y celulares de 320, 360 y 390 px sin elementos fuera de la tarjeta (16 combinaciones). **Falta probarlo en Firefox, Safari y un celular físico.**
- **Pendiente.** Redactar los **términos de uso y la política de privacidad** (la casilla ya existe y guarda la versión, pero no hay páginas a las que enlazar); verificar el celular por SMS/WhatsApp si hiciera falta; «Continuar con Google»; botón del administrador para marcar un correo como verificado a mano (soporte); probar el envío real con el buzón de Hostinger y revisar SPF/DKIM/DMARC.

**14-dic-2026 — Recuperar la contraseña con un código**
- **Flujo.** En el inicio de sesión, «¿Olvidaste tu contraseña?» → el correo → un código de 6 dígitos (`POST /auth/recuperar/solicitar`) → el código más la contraseña nueva (`POST /auth/recuperar/restablecer`). Al terminar: se cambia la clave, **se cierran todas las sesiones de esa cuenta** (quien tuviera la clave vieja pierde el acceso), se levanta el bloqueo por intentos fallidos, el correo queda verificado si no lo estaba y queda una sesión nueva abierta. Funciona aunque el registro esté cerrado (`REGISTRO_ABIERTO=0`). Código en `auth/recuperacion.py`; pantalla en `RecuperarClave.tsx`; migración `0031` (tabla `recuperacion_clave`). El código vive 10 minutos, se guarda solo como hash con sal, permite 5 intentos y se usa una sola vez; pedir otro anula el anterior.
- **No delata qué correos están registrados.** Es lo más delicado de esta función, y está cubierto con pruebas: la respuesta del servidor es idéntica exista o no la cuenta (y la pantalla siempre dice «si ese correo tiene una cuenta…»); cada correo escrito deja una fila en `recuperacion_clave` (sin `usuario_id` si no existe, y sin enviar nada) para que los topes y los intentos se comporten igual; la espera entre envíos y el tope por hora de un correo **no avisan con un error** (simplemente no se manda otro); todos los fallos del código dicen lo mismo («no es correcto o ya venció»); y el correo se envía en segundo plano, así que no hay una respuesta más lenta cuando la cuenta existe. Las cuentas suspendidas se tratan como inexistentes. La fuerza de la contraseña nueva se revisa antes que el código, para que ese aviso no revele si el código era bueno ni gaste un intento.
- **Topes compartidos** (`auth/limites.py`). Registro y recuperación mandan desde el mismo buzón: los topes por IP (10 por hora) y los totales (`REGISTRO_MAX_HORA`, `REGISTRO_MAX_DIA`) cuentan **los dos juntos**. Las filas ya usadas se conservan 24 horas para que sigan contando.
- **Pruebas.** Backend: `tests/test_recuperar_clave.py` (39: flujo, sesiones cerradas, bloqueo, códigos, topes, no filtrar cuentas, correo en segundo plano, migración); para comprobar que de verdad detectan los defectos se rompió el código a propósito de tres maneras (avisar de la espera con un error, no crear la fila de las cuentas inexistentes, no cerrar las demás sesiones) y las pruebas correspondientes fallaron. Frontend: 2 nuevas (134 en total). Navegador real (Chromium): el recorrido completo con una cuenta real (código por el correo en modo consola, clave débil, código malo, «Mostrar», clave vieja rechazada y nueva aceptada, sesión del otro dispositivo cerrada), la misma pantalla con una cuenta inexistente, y celular de 390 px sin desbordes.
- **Pendiente.** Un correo de aviso «tu contraseña cambió» (notificación de seguridad); límite de intentos de *inicio de sesión* por IP; «Continuar con Google»; los términos de uso y la política de privacidad.

**5-dic-2026 (6) — IFC: vínculos con ítems, comparación con el B-1 y visor 3D**
- **Vínculo** (`vinculo_bim`, migración `0005`): regla «los elementos que cumplan este filtro aportan esta cantidad a este ítem». Filtro = clases, tipos, niveles, materiales y/o elementos sueltos (GlobalId); dentro de un grupo vale cualquiera, entre grupos deben cumplirse todos; un filtro vacío se rechaza (vincularía todo el modelo). Cantidad = una del IFC (conjunto + nombre) o «contar elementos»; con factor (p. ej. 2 para revoque por ambas caras). Se guarda la regla, no el número: reimportar el modelo recalcula. Un elemento puede estar en varios ítems (muro y revoque).
- **El B-1 manda:** un vínculo nunca modifica `Item.cantidad`; se compara. Unidades comparables: longitud↔m, área↔m2, volumen↔m3, peso↔kg/tn, conteo↔u/pza; si no coinciden NO se calcula diferencia (estado «Por revisar», con el motivo): un ítem en m3 con un área no se compara. Si algunos elementos no traen la cantidad, se dice cuántos («1 de 3 no suman»); si ninguno la trae es «no se sabe», no «0». Semáforo respecto al B-1: coincide ≤ 2 %, difiere poco ≤ 10 %, difiere mucho > 10 % (constantes `UMBRAL_COINCIDE`/`UMBRAL_POCO`, se muestran en pantalla).
- **«Usar la cantidad del modelo»**: solo ítems propios (no bloqueados); pide confirmación; un ítem del B-1 responde 409 «el B-1 manda». Marca `origen = ifc` si era `manual`. Actualiza las demás pestañas del proyecto.
- **Cobertura** (`/{modelo}/cobertura`): elementos vinculados y los que faltan, por clase (un elemento en dos ítems cuenta una vez). `/{modelo}/estados`: GlobalId agrupados por estado del ítem (con varios vínculos, el peor) para pintar el visor. `/{modelo}/opciones`: valores para armar filtros. Elementos por GlobalId y huella del modelo expuestos en la API.
- **Visor 3D** (`frontend/src/bim/visor/*`, `components/VisorBim.tsx`): hay que volver a elegir el mismo .ifc (el archivo no se guarda) y se comprueba su SHA-256 contra el importado. Un Worker lee la geometría (web-ifc, siempre en metros y eje Y arriba; `COORDINATE_TO_ORIGIN` para modelos georreferenciados) y la entrega por **bloques** (≤150 000 vértices o 4 000 elementos); three.js dibuja pocos bloques grandes, no un objeto por elemento. Pintar un elemento = escribir su rango de vértices; ocultar = dejar de dibujar su rango de índices (`compactarIndices`); **seleccionar = dibujar con un color único por elemento en 1×1 píxel y leerlo** (exacto, no depende del número de triángulos); se dibuja solo cuando algo cambia. Funciones puras con pruebas (`indices.ts`, `colores.ts`). El visor se carga bajo demanda (`React.lazy`): la aplicación principal casi no creció (514 KB / 147 KB comprimido); el visor son 510 KB / 130 KB comprimido, aparte.
- **Medido** (Chromium con renderizador por software, 5 000 elementos que son cajas de 12 triángulos): cargar y dibujar 2 s; ocultar/pintar 5 000 elementos ≈ 1-4 ms; tocar un elemento 0,2 ms. **No representa un modelo real**: cada elemento real tiene cientos o miles de triángulos. Memoria por vértice en el visor: 30 bytes (posición, normal, color y color-id) más 12 por triángulo, y el Worker tiene una copia mientras carga.
- **Errores propios que la verificación encontró (todos corregidos):** (1) las luces de three.js ≥ r155 son físicas: sin ~π× de intensidad todo salía 3× más oscuro (se midió el píxel: `(12, 43, 18)` en vez de ~`(46, 160, 67)`); (2) el encuadre usaba el lado mayor del modelo y cortaba la casa en diagonal: ahora usa la esfera que lo contiene y el campo de visión más angosto, y hay una prueba de que todo el modelo cabe en las 4 vistas; (3) **dos errores de unidades en mis modelos de prueba**: largos de cantidades escritos como metros en un proyecto en milímetros (3 m salía como 3 mm) y una columna de 0,3 mm de lado (invisible); (4) una excepción sin atrapar si se cancelaba el visor a mitad.
- Para desarrollo: `vite.config.ts` pre-optimiza `web-ifc` y `three`; sin eso, la primera vez que se abre el visor Vite recarga la página entera. Tras cambiar dependencias, si el Worker da 504 en `web-ifc.js`, recargar la página.
- **Pendiente / límites:** sugerir vínculos automáticamente (por palabras de la descripción y la unidad: «muro»→IfcWall…); crear ítems a partir del modelo en proyectos en blanco; cantidades calculadas desde la geometría cuando el IFC no las trae; medir con un IFC real de Revit (rendimiento y memoria en el visor, nombres de cantidades); recordar el archivo en el navegador para no pedirlo de nuevo; sin corte/sección ni medición en el visor; sin Firefox/Safari/móvil probados; el avance de una importación no se ve fuera de la pestaña.
- **Lo que NO viaja con el proyecto (fijado en `ConLoDemasDelProyecto`, no ocurre por sorpresa):** duplicar un proyecto y guardarlo / abrirlo como `.rino` funcionan, pero **no incluyen el modelo BIM ni los vínculos** (hay que volver a importar el modelo y vincular). Los ítems cuya cantidad vino del modelo conservan su cantidad y `origen = ifc`. Borrar un proyecto o un módulo limpia sus modelos, elementos y vínculos (la base lo hace con `ON DELETE CASCADE`: requiere claves foráneas activas, como ya hace `app/db/session.py` en SQLite). Incluir el modelo en el `.rino` exigiría remapear los ítems de los vínculos y haría el archivo mucho más grande (un modelo puede tener cientos de miles de elementos): no se hizo. **En su lugar la app AVISA:** al guardar un `.rino`, el servidor agrega el aviso al encabezado `X-Avisos` (la barra de archivo ya lo mostraba: «Archivo guardado. Revisa: …»); al duplicar, `App.tsx` pide el mismo texto a `GET /proyectos/{id}/bim/aviso-copia?destino=duplicado` y lo muestra en el banner. Un solo texto (`aviso_al_copiar`, `services/bim.py`), con singular/plural, cuántos modelos y vínculos hay y qué hay que rehacer; si no hay modelos listos no aparece nada (un modelo a medias no cuenta); la exportación a PRESCOM no lo lleva porque no es una copia del proyecto. Como el aviso incluye el NOMBRE del archivo del modelo, `test_aislamiento_bim` comprueba que otra cuenta no lo ve ni por `aviso-copia` ni por el encabezado del `.rino`. Con el plan gratuito (1 proyecto) duplicar da el error de límite y el aviso no aparece (no hubo copia).
- Suite: 1271 en backend (15 saltadas), 53 en frontend; `tsc` sin errores y `npm run build` compila.

**5-dic-2026 (5) — IFC: pantalla «Modelo BIM»**
- Pestaña **«Modelo BIM»** en el proyecto (no en plantillas): `ModeloBim.tsx` (elegir .ifc, barra de avance, cancelar, lista de modelos, quitar con confirmación) y `DetalleModeloBim.tsx` (avisos, resumen por clase/tipo/nivel, tabla de elementos paginada de a 100 con filtros de clase, nivel y texto). Estilos en `modeloBim.css` con las variables del tema (claro, oscuro y mixto).
- Reglas de la pantalla: el modelo importado **no cambia el presupuesto** (se dice en pantalla); cada cantidad muestra su nombre en español y, al pasar el mouse, el original del IFC y su conjunto (`bim/nombresCantidad.ts`); si una cantidad no está en todos los elementos de un grupo se muestra «en 8 de 10», nunca se completa en silencio. Un modelo que quedó a medias se marca «Incompleto» y solo se puede quitar.
- La pestaña queda **siempre montada** (solo oculta): cambiar de pestaña no interrumpe una importación; salir del proyecto la cancela y borra lo parcial; recargar la página a mitad pide confirmación (`beforeunload`). `.ifczip` se rechaza con un mensaje (aún no se lee en el navegador).
- Archivo que no es IFC: mensaje claro en vez del error interno de web-ifc (`MENSAJE_NO_ES_IFC`, con prueba). Avisos del servidor con **singular/plural correctos** («1 elemento no está asignado…»); los modelos de referencia se regeneraron.
- `vite.config.ts`: `optimizeDeps.include: ['web-ifc']`; sin esto, en desarrollo Vite lo descubre tarde y recarga la página a mitad de una importación.
- **Peso de lo nuevo:** la aplicación principal crece ~63 KB. El Worker (3,7 MB; 451 KB comprimido) y el .wasm (1,7 MB; 622 KB comprimido) se descargan **solo al importar** (~1 MB la primera vez; luego quedan en caché del navegador). Con ~50 KB/s esa primera descarga ronda 20 s.
- **Probado en Chromium real** (servidor real, Worker real): importar, archivo repetido (409 con mensaje), archivo inválido, `.ifczip`, cancelar a mitad de 30 000 elementos (no queda nada), cambiar de pestaña a mitad, filtros, quitar con confirmación, modo oscuro. No probado: Firefox/Safari, móviles, IFC reales.
- **Pendiente / límites:** visor 3D; vincular elementos a ítems y compararlos con el B-1; el avance no se ve fuera de la pestaña (no hay indicador en el título de la pestaña); sin arrastrar y soltar el archivo; `.ifczip` y subida al servidor de modelos grandes desde la interfaz (el servidor tiene el endpoint, la pantalla aún no lo ofrece como alternativa si el navegador no puede con el archivo).
- Suite: 776 en backend (15 saltadas; las 5 que fallan ya fallaban en `origin/main`: `test_ajuste` y 4 de `test_exportar_pdf`), 17 en frontend. `tsc` mantiene los 41 errores que ya tenía `origin/main` (35 en `AjustePresupuesto`, 3 `SelectorPapel`, 2 `DescargasFormularios`, 1 `HojaB2Modal`): ninguno es de lo nuevo.

**5-dic-2026 (4) — IFC: extractor del navegador (web-ifc) y correcciones**
- **Extractor** `frontend/src/bim/extraerIfc.ts` (puro, sin DOM): lee elementos y cantidades con web-ifc y manda el valor CRUDO + factor a SI (el servidor convierte con Decimal). Mismo criterio que el lector de Python: no calcula desde la geometría, no inventa, excluye huecos/virtuales. `ifcWorker.ts` lo corre en un Worker, con empuje bajo demanda (un lote por vez, cuando el servidor guardó el anterior: la memoria no se acumula con una conexión lenta); `importarIfc.ts` orquesta los 3 pasos, con cancelación (borra el modelo a medias). Métodos `api.*Bim` en `api.ts`.
- **Cómo se verificó:** `backend/tests/bim_fixtures.py` genera 7 IFC de casos difíciles (partes agregadas, capas de material, material heredado del tipo, ObjectType sin tipo, cantidad con unidad propia, contenedor sin piso, sin contenedor, pulgadas, kg/g/sin unidad de masa, IFC2X3, área/volumen derivados de la longitud) y su resultado esperado según Python (`frontend/src/bim/__fixtures__`). Python lo fija (`test_bim_golden.py`) y el extractor TS debe coincidir (`extraerIfc.test.ts`, vitest: `npm test`). Se comprobó con mutaciones (romper a propósito masa, nivel heredado y material del tipo hace fallar las pruebas). Además, prueba de punta a punta en Chromium: navegador y servidor dan el mismo resumen y avisos, y la huella SHA-256 calculada en el navegador coincide con la del servidor (el mismo archivo se detecta como repetido por cualquiera de los dos caminos).
- **Errores míos de la fase 1, corregidos:** (1) **el peso salía ×1000 mal**: IfcOpenShell da la masa respecto al gramo y se guardaba como «kg» (5 kg → «5000 kg»; 5000 g → «5000 kg»). Ahora kg/g/sin unidad dan kg. (2) `unidad_longitud` siempre decía «METRE» (informativo; ahora «MILLIMETRE», «INCH»…). Ninguna prueba de la fase 1 los detectaba.
- **Corregido en el servidor:** cancelar una importación mientras un lote viajaba daba **500** (clave foránea / fila ya borrada); ahora es un 409 claro («se canceló o se reemplazó»). Las pruebas usan claves foráneas activas para reproducirlo.
- Dependencias nuevas del frontend: `web-ifc` (producción; 0 vulnerabilidades) y `vitest` + `@types/node` (desarrollo; `npm audit` avisa de una vulnerabilidad moderada de vitest 2.x en la herramienta de desarrollo — corregirla exige vitest 5, salto de versión mayor: pendiente).
- Requisitos y límites conocidos: la huella usa `crypto.subtle`, que **solo existe en HTTPS o localhost** (en producción el sitio debe servirse por HTTPS). Se usa web-ifc de un solo hilo (el .wasm multihilo no se empaqueta). El archivo completo se carga en la memoria de la pestaña (web-ifc: heap de ~2 GB): un modelo muy grande en un equipo modesto puede fallar; **sin medir todavía con IFC reales** (cargar por trozos con `OpenModelFromCallback` desde un Worker es una opción a evaluar). No lee cantidades heredadas del tipo.
- Suite: 718 en backend (15 saltadas), 14 en frontend.
- **Siguiente:** pantalla «Modelos BIM» del proyecto (elegir .ifc, progreso, cancelar, avisos, resumen y tabla) → visor 3D con selección enlazada → reglas elemento→ítem con comparación contra el B-1.

**5-dic-2026 (3) — IFC: importación por lotes y límites de tamaño**
- **Decisión de arquitectura:** el navegador del usuario procesa el IFC por defecto (web-ifc, sin subir el archivo: con ~50 KB/s subir 100 MB tarda ~33 min, y los modelos de terceros pueden ser confidenciales); el servidor queda como respaldo para quien no pueda. Hoy está hecho **solo el lado del servidor**.
- Importación en 3 pasos: `POST /proyectos/{id}/bim/importaciones` (huella SHA-256 del contenido del .ifc; repetido ya terminado → 409; una a medias del mismo archivo se reemplaza) → `POST …/{modelo}/lote` (hasta 5 000 elementos; **valores crudos + factor a SI**, el servidor multiplica con Decimal y fija la unidad según el tipo) → `POST …/{modelo}/finalizar`. Los avisos los **calcula el servidor** con sus propios conteos; no se confía en los del navegador. Mientras el modelo está «importando», resumen y listado responden 409 (los totales serían parciales). Migración `0004` (la `0002` es de empresa y diseños: se numeran en orden de llegada).
- Un GlobalId repetido (en el lote o entre lotes) se descarta, se cuenta y se avisa; gana la primera ocurrencia.
- **Límites** (variables de entorno): `IFC_MAX_MB` = 200 (.ifc subido al servidor), `IFC_MAX_ELEMENTOS` = 500 000 por modelo, `IFC_IMPORTACIONES_SIMULTANEAS` = 1 (las demás esperan `IFC_ESPERA_SEG` = 120 s y luego reciben 503 con Retry-After). **Base de los números:** IfcOpenShell consumió ~60 MB fijos + ~8,6 MB de RAM por MB de .ifc (medido con dos modelos sintéticos de 14,5 y 43,9 MB, **sin geometría**: orientativo); 200 MB ≈ 1,8 GB, y con una importación a la vez cabe en un servidor de 4 GB. **Recalibrar con modelos reales.** 500 000 elementos ≈ 300 MB de base (medido ≈ 600 B/elemento). Superado el tope de 200 MB, el mensaje manda al navegador, que no tiene ese límite.
- Corregido: un `NaN`/`Infinity` en el JSON provocaba un **500** (FastAPI repetía el valor en el detalle del 422 y JSON no puede escribirlo); ahora es un 422 normal. El formato de los demás 422 no cambia.
- Corregido: borrar un modelo cargaba todos sus elementos en memoria; ahora es un DELETE directo (`borrar_modelo`).
- Lector y lotes comparten `app/importers/ifc_comun.py` (conversión Decimal y avisos) para que no puedan divergir.
- **Pendiente / decidido sin hacer:** guardar el archivo en el servidor como `.ifczip` (reduce ~60-80 %; no reduce RAM ni tiempo de carga; huella sobre el contenido del .ifc, no del ZIP; tope de tamaño **descomprimido** y un único .ifc dentro, contra ZIP-bombas); subida reanudable; lado del navegador; visor 3D.
- Suite: 713, 15 saltadas.

**5-dic-2026 (2) — IFC, fase 1**
- **Decisión:** los modelos vienen casi siempre de terceros, así que el camino es **IFC** (Revit directo queda como fase posterior y opcional). El IFC se lee en el **servidor** con IfcOpenShell (coherente con «cálculos en el servidor»); el navegador solo mostrará (visor 3D, fase 2).
- **Las cantidades del modelo NO tocan `Item.cantidad`** (el B-1 manda). Se guardan aparte con su GlobalId y se compararán con el B-1; en proyectos en blanco podrán proponerse como cantidad (`origen = ifc`).
- Tablas nuevas `modelo_bim` y `elemento_bim` (migración `0003_modelos_bim_ifc`). `app/importers/ifc_parser.py` (lector), `app/services/bim.py`, `app/api/bim.py`: `POST /proyectos/{id}/bim` (sube el .ifc por trozos a disco, máx. 500 MB, `IFC_MAX_MB`), `GET` lista, `GET /{modelo}/resumen`, `GET /{modelo}/elementos` (filtros clase/nivel/tipo/buscar, paginado), `DELETE`. El mismo archivo (SHA-256) dos veces en un proyecto da 409.
- **Solo lee las cantidades que el IFC declara** (IfcElementQuantity). **No las calcula desde la geometría ni las inventa:** si faltan, aviso con el conteo por clase («exporta con Base Quantities»). Convierte unidades con las del propio archivo (si no declara área/volumen, las deriva de la longitud); las cantidades con unidad propia se convierten con ella y se avisa. Se excluyen huecos (`IfcOpeningElement`) y elementos virtuales.
- Limitaciones conocidas: no lee cantidades heredadas del **tipo** (solo las del elemento), no usa `.ifczip`, y el acero de refuerzo casi nunca viene modelado.
- Suite: 695, 15 saltadas. `tests/test_migraciones.py`: la migración falsa `0099` ahora cuelga de la cabeza real y la base «anterior a Alembic» simulada no trae las tablas BIM. Dependencia nueva: `ifcopenshell`.
- **Siguiente:** visor 3D (That Open / web-ifc) con selección enlazada a la tabla → reglas elemento→ítem con comparación contra el B-1 → colores por estado.

**5-dic-2026**
**7-dic-2026**
- **Diez calculadoras**, **lo que dicen tus bibliotecas** junto a cada referencia, **resistencia del hormigón** y norma verificada.
  - *Nuevas calculadoras:* **encofrado** (madera en m³ y pies tablares y puntillas por m² de molde, o por m³ de hormigón según la forma del elemento; tableros reutilizables), **tierras y equipos** (horas de excavadora o cargador, de volquete y número de volquetes; paso entre banco, suelto y compactado), **perfiles de acero** (planchas, barras, tubos, ángulos y perfiles de catálogo; pesos nominales), **madera** (metros lineales a m³ y pies tablares), **adhesivos y capas** (adhesivo por llana, mortero premezclado y otros polvos por espesor) y **hormigón ciclópeo** (piedra desplazadora dentro de la calculadora de mezclas). Las calculadoras se agrupan en la ventana por tipo de obra, y la sugerida depende del nombre del ítem.
  - *Lo que dicen tus bibliotecas:* `GET /rendimientos/biblioteca/{consulta}` y `POST /rendimientos/biblioteca/similares` muestran mínimo, mediana y máximo de TUS APU (acero por m³ según elemento, cemento por m³, pintura, ladrillos, madera de encofrado y horas-hombre de APU parecidos al ítem), con las muestras a la vista. Solo lee APU de bibliotecas, exige la misma unidad del APU, pasa cada línea a la unidad pedida (bolsas a kg, galones a litros, pies tablares a m³) y descarta —contándolas— las líneas sin equivalencia; reconoce nombres abreviados como «H°A°» y excluye el ciclópeo. En acero hay «Usar la mediana».
  - *Resistencia del hormigón:* el lector de especificaciones reconoce `f'c = 210 kg/cm2`, `fck = 21 MPa`, «H-21» (solo con contexto de hormigón) y «resistencia ... 210 kg/cm²», y descarta valores fuera de 100–600 kg/cm² o 10–80 MPa para no confundirlos con la capacidad del suelo o la de un ladrillo; se guarda como dato técnico `resistencia`. `POST /rendimientos/resistencia` da el cemento por m³ de las referencias (tabla de la UNAM para obras pequeñas, de 100 a 300 kg/cm², y dos ejemplos ACI) y marca qué dosificaciones usuales lo alcanzan: para 210 kg/cm² son 342–384 kg/m³ y alcanza el 1:2:3 (382). Es una referencia, no un diseño de mezcla.
  - *Valores por defecto nuevos (teóricos, de fuentes de otros países, editables y con enlaces):* madera de encofrado de las normas de consumo (0,047 a 0,094 m³/m² con un uso; tres usos por defecto, rango de 1 a 5) y puntilla (0,18 a 0,92 kg/m²); tablero de 5 a 30 usos (los catálogos dan de 5 a 80); eficiencia horaria 0,83 (rango 0,67–0,83: 50 y 40 minutos por hora); llenado del cucharón 0,825–1,05 según la carga; abundamiento por clase de suelo (arena 10 %, tierra común 32,5 %, arcilla 45 %, roca 65 %: puntos medios de los rangos de la UNAM); adhesivo por llana (llana ÷ 2 en kg/m²; doble encolado + 2 a 4) y mortero premezclado 2,0–2,4 kg/m² por mm (derivado de rendimientos por saco). La capacidad y el ciclo de cada máquina, las distancias, velocidades y producciones de cuadrilla NO tienen valor por defecto.
  - *Cuidado:* los valores de encofrado, tierras y adhesivos salen de normas de consumo, cursos y fichas que no son de Bolivia ni oficiales. Los pesos de los perfiles son nominales (sin radios de esquina ni tolerancias).
  - *Integración sobre `e8d625d`:* el parche se fusionó a tres bandas con tu `main` (14 archivos nuevos y 19 modificados; no toca exportadores, migraciones, modelos, cronograma, empresa ni diseños). Tu suite pasa completa con el parche (882 pruebas: tus 842 más 40 nuevas) y `alembic check` no detecta diferencias de esquema. Sobre una base creada con tu código actual, tu `main` y el integrado dan 56 respuestas idénticas (incluidas las celdas de los Excel y el texto de los PDF), no desaparece ninguna de tus 127 rutas y se agregan 12.
  - *Revisión:* parser de especificaciones comparado contra el original con 20 frases (no pierde nada de lo que extraía; solo agrega las resistencias correctas); las 101 rutas originales siguen, hay 25 nuevas, y 53 respuestas idénticas al original; barrida automática de unas 4.200 variantes de valores extremos sin ningún error 500.

**6-dic-2026**
- **Cronograma: pantalla más clara y tabla sin scroll propio.** La tabla de actividades ya no tiene su caja con scroll vertical (`.crono-caja` sin `max-height`): se ven todos los ítems con el scroll de la página; solo se desplaza de lado en ventanas angostas, con N° y Actividad fijos. La configuración (pasos 1-3) y las opciones de impresión van en bloques plegables con un resumen a la vista (método, calendario, horas; papel, orientación, escala), los botones de acción en una barra propia y el resultado bajo el título «Resultado». Solo frontend: sin cambios en las pruebas (842 / 41 archivos).
- **Cronograma: escala «Por meses», contratista desde Configuración y estado que no se pierde.** Nueva escala `meses` en `CronogramaPdfIn.escala` y en el plan (`DPX_MESES = 3` pt/día ≈ 90 pt por mes; llena las primeras hojas como las otras): con fecha de inicio rotula cada mes real («ene 2027», o «ene» si no cabe) bajo el año; sin fecha, bloques de 30 días («Mes 1», bajo «Meses de 30 días»); la cuadrícula marca los límites de mes (`_segmentos_mes`). **Contratista:** se quitó ese campo de la pantalla del cronograma; el PDF imprime el nombre de la empresa de Configuración (`empresa` de la petición, si alguien lo manda, tiene prioridad), y con un diseño, además, logo, encabezado y pie como en B-1 y B-2. **Estado:** todas las opciones y lo calculado de cada proyecto se guardan en memoria (`useEstadoCrono`, mapa por id de proyecto) y vuelven al regresar de Configuración, Bibliotecas, Diseño de formularios u otro proyecto; se pierden solo al recargar la página.
- **Cronograma: primeras hojas llenas y PDF rápido.** «Por semanas» (10 pt/día) y «por días» (24 pt/día) usan la escala fija y llenan las PRIMERAS hojas con todo lo que cabe (`_tramos_llenas`); lo que sobra va a la última, aunque quede en blanco (se quitó el estirado y el corte por semanas de la versión anterior). **Rapidez:** la pantalla manda el cronograma ya calculado (`cronograma` en `CronogramaPdfIn`) y `/cronograma/pdf` y `/cronograma/pdf/plan` ya no lo recalculan (antes cada PDF y cada cambio de papel, escala u orientación volvía a correr el cálculo completo, optimizador incluido); sin ese campo se calcula como siempre. La pestaña Cronograma queda montada (oculta) al cambiar de pestaña, así no se pierde lo calculado ni las opciones; si el presupuesto cambia después de calcular, la pantalla avisa que hay que recalcular. El PDF sale con el cronograma que se ve, aunque el presupuesto haya cambiado.
- **Cronograma: hojas ajustadas y vista previa del diseño.** «Por semanas» y «por días» cortan SIEMPRE entre semanas completas (`_tramos_por_semanas`): (esto se reemplazó por llenar las primeras hojas, ver la entrada de arriba). El rótulo de la semana lleva su fecha («Sem 2 · 14/12») o, sin fecha de inicio, sus días («Sem 2 · días 8-14»); ya no sale «S4-4». Los rótulos de duración de las barras que siguen en otra hoja se centran en la parte visible o se omiten (antes quedaban cortados, p. ej. «ias»). En «Diseño de formularios» hay una pestaña **Cronograma** con vista previa en vivo (`POST /disenos/vista-previa` con `formulario: "cronograma"`; sin proyecto usa un cronograma de ejemplo de 10 actividades). **Límite:** la hoja de continuación deja el alto de título de la primera (queda un espacio en blanco arriba) para que las filas coincidan al pegar.
- **Más letras, más diseños y diseño en el cronograma.** `diseno.py`: 11 familias en `FUENTES` (nombre en la lista, nombre en Excel y familia de reserva si el equipo no tiene la fuente: el PDF carga los TTF de Windows/Office y, si faltan, usa Arial/Times/Courier); 13 diseños predefinidos con combinaciones letra + color + tonos suaves + color de barras (prueba: contraste de bandas ≥ 4,5 y de cabeceras ≥ 7); campo nuevo `color_barra`. El texto de encabezado y pie se oscurece solo si el color de líneas es muy claro para leerse. **Error corregido:** la opacidad de la marca de agua nunca se aplicaba (reportlab devuelve la transparencia a 1 al llamar `setFillColor`); ahora se pone después del color, y «Borrador» queda al 7 %. `pdf_cronograma.py`: con `diseno` usa su letra, colores (bandas, filas alternas, barras), fondo, marca de agua, encabezado, pie y logo; el logo resta alto útil (`extra_superior`, el plan de hojas lo cuenta igual). Sin `diseno`, el cronograma sale idéntico al de siempre (la pantalla no manda el diseño si es Clásico). **Límites:** el tamaño de letra del diseño no cambia el del cronograma (filas de alto fijo); la línea del pie no se dibuja en el cronograma; la vista previa en vivo del editor sigue siendo solo de B-1 y B-2; un tipo de letra que el equipo no tenga se reemplaza por Arial, Times o Courier según su familia.

**5-dic-2026**
- **Datos de empresa, logo y diseños de formularios.** Tablas `perfil_empresa` (una fila; el logo se guarda en la misma base) y `diseno_guardado` (migración `0002`). `exportadores/diseno.py` define el diseño como DATOS (pydantic, con rangos y colores validados); `pdf.py` lo aplica con un `Tema` (fuentes sans/serif/mono con Unicode si hay fuentes del sistema; encabezado y pie se dibujan al final para saber el total de hojas; marca de agua y fondo se pintan antes del contenido). El diseño Clásico reproduce el formato de siempre (las 35 pruebas anteriores del PDF pasan sin cambios). Los textos usan `{variables}` reemplazadas con una expresión regular, NO con `str.format`. En Excel el diseño cambia letra (Calibri / Times New Roman / Courier New), tamaños, colores, encabezado y pie de impresión, y agrega el bloque de la empresa y el logo arriba a la derecha de B-1 y análisis de precios (con logo, el texto va en la penúltima columna y el logo en la última, y se reduce si es más ancho que ella); con el diseño Clásico y sin cambios el Excel queda como siempre. **Límites:** el Excel no tiene marca de agua, fondo de hoja ni filas alternadas; el color «Bandas y bordes» se ve sobre todo en el B-2.
- **Papel y orientación de B-1 y B-2.** Antes los PDF salían siempre en carta vertical. Ahora `exportadores/papel.py` define carta, A4, oficio (8,5 × 13 pulg. = 21,6 × 33 cm, «Folio» en Excel) y doble carta (11 × 17 pulg.), vertical u horizontal, y lo usan `pdf.py` y `excel.py`. En el PDF las columnas se reparten proporcionalmente en el ancho útil de la hoja (misma letra: en papel grande entra más, no se agranda) y el encabezado y el número de página siguen los márgenes. En horizontal, el B-2 de un ítem con muchas líneas puede ocupar más de una hoja. Excel: sin orientación se conserva la de siempre (B-1 vertical, análisis de precios, recursos y cronograma apaisados). En la pantalla: `SelectorPapel.tsx` (menú «Descargar» y hoja B-2 del ítem), con la elección guardada en `localStorage`. El cronograma conserva su propio selector de papel (siempre apaisado; allí «oficio» sigue siendo `legal`, 8,5 × 14 pulg.).
- **Migraciones con Alembic.** `backend/alembic.ini` y `backend/alembic/` (`env.py` toma `DATABASE_URL` y el motor de `app.db.session`; la revisión `0001_esquema_base`). `init_db.crear()` y `reiniciar()` ahora llaman a `migrar()` (`alembic upgrade head`) en vez de `create_all` + `_agregar_columnas_faltantes` (esta se eliminó: su lista pasó a la revisión `0001`). `Base.metadata` tiene convención de nombres para índices y restricciones.
- La revisión `0001` es **idempotente**: sirve para una base nueva y para una creada antes de Alembic (crea las tablas que falten, agrega las columnas «tardías», da nombre a dos `UNIQUE` sin nombre —`especificacion_item`, `perfil_costos`— y recupera la clave foránea de `apu.grupo_id`) sin perder datos. Su `downgrade` está bloqueado a propósito.
- **SQLite + claves foráneas:** el entorno de Alembic las apaga mientras migra (reconstruir una tabla borraba en cascada sus hijas; comprobado: sin esto se perdían módulos e ítems) y verifica `foreign_key_check` al terminar.
- Verificado en SQLite y en **PostgreSQL 16 real**: base nueva, base anterior a Alembic con datos y `alembic check` sin diferencias. Pruebas nuevas: `tests/test_migraciones.py` (6). Suite: 674, 15 saltadas.

- **4-dic-2026 (2)** — **Seis calculadoras de rendimientos** (acero, mezclas, pintura y cobertura, piezas y muros, razón entre recursos, cuadrilla), todas opcionales.
  - *Idea:* un ítem no tiene una fórmula propia; se arma con pocos bloques (mezcla por volumen, cobertura por capas, piezas por medidas, razón entre recursos, producción de cuadrilla) que se suman: un piso cerámico = piezas + fragua + mortero de asiento; un muro de ladrillo = ladrillos + mortero de junta + su cemento y arena.
  - *Supuestos con origen:* cada parámetro es `usuario`, `pliego` (con su página) o `defecto`. Lo que dice el pliego se precarga solo (dosificación, espesor, cemento mínimo, rendimiento declarado, vía `POST /rendimientos/interpretar-datos`). Si queda algún supuesto por defecto, el resultado se aplica como **estimación (naranja)** con el rango que resulta de recorrer los extremos de esos supuestos; cambiar o confirmar un valor lo hace del usuario y la línea pasa a **verde**. Una línea nueva puede nacer de una calculadora (`POST /items/{id}/lineas` acepta origen, fórmula y estimación). Si la unidad de la línea de destino no equivale a la del cálculo (p. ej. arena en m³ contra una línea en kg), no se aplica y se avisa.
  - *Valores por defecto (todos teóricos, de fuentes de otros países, editables y con sus enlaces):* **factor de volumen suelto 1,58 en hormigón y 1,45 en mortero** (rango 1,40–1,75: el 1:2:4 de los apuntes de la UTN da 1,58, la tabla de morteros 1,40–1,45 y una tabla de costos 1,74), densidad suelta del cemento 1.450 kg/m³ (1.400–1.500), rendimientos de pintura (látex interior 11 m²/l, rango 10–12; exterior 9; esmalte 11; barniz 10; sellador 10; impermeabilizante 6), 2 manos (2–3), desperdicio de pintura 10 %, desperdicio de piezas 10 % recta / 15 % diagonal / 20 % espiga, ladrillos 10 % (5–10), densidad de fragua 1,70 kg/dm³. El rango del cemento por el solo efecto del factor y la densidad es de unos ±14 %: eso es lo que el cálculo teórico no puede resolver y por eso el resultado sale naranja hasta que la persona lo confirma. *(Antes de ver las fuentes se había propuesto 1,54 como factor único; se cambió.)*
  - *Fórmulas con comprobación a mano:* fragua = (L + A) ÷ (L × A) × junta × espesor × densidad (coincide con la ficha de Sika: 30×30 con espesor 8 mm y junta 3 mm → 0,27 kg/m²); mortero de un muro = espesor del muro − ladrillos por m² × volumen de un ladrillo; cemento de un 1:2:3 con factor 1,54 y 1.440 kg/m³ = 369,6 kg/m³ (7,39 bolsas).
  - *Sin valores típicos a propósito:* razón entre recursos (alambre de amarre, clavos, adhesivo) y producción de cuadrilla (m²/jornada) los pone la persona, el pliego o su biblioteca; la app no tiene una fuente que los respalde.
  - *Revisión antes de entregar:* el mismo guion se corrió contra el código original y el nuevo sobre una base creada por el original (con el arranque y las migraciones incluidos): las 101 rutas originales siguen y se agregaron 13 de `/rendimientos`; 53 respuestas idénticas (JSON, celdas de los Excel y texto de los PDF), salvo el campo nuevo `formula` y la hora de creación de un duplicado. Duplicar un proyecto o pasar por una plantilla conserva la fórmula, la estimación y el color de las líneas calculadas (prueba). Una barrida automática de unas 2.400 variantes con valores extremos o mal formados encontró y se corrigió: números enormes que daban error 500 (ahora 422 con mensaje), datos mal formados en `interpretar-datos`, y un rango de estimación con `NaN` o negativo que se guardaba (ahora se rechaza; si viene invertido se ordena).
  - *Defecto encontrado y corregido con la prueba de pantalla:* al aplicar, la búsqueda de la línea existente quitaba los espacios antes de separar palabras y no encontraba «Pintura látex» para «Pintura látex interior», por lo que creaba una línea nueva en vez de actualizar la existente. También se corrigió que `1:-2` se aceptaba como dosificación `1:2`.
- **4-dic-2026** — **Calculadora de acero (opcional)** y **hoja B-2 más rápida**.
  - *Calculadoras:* son herramientas que la persona decide usar; proponen una cantidad con su fórmula y nada cambia en el APU hasta «Aplicar». Lo que sale de datos del proyecto (planilla de fierros, cómputo) queda **verde**; un valor tomado de la tabla de referencia queda **naranja** (`estimacion.cantidad.fuente = "referencia"`); escribir la cantidad a mano borra la fórmula, y «restablecer» vuelve al valor anterior. `ApuLinea.formula` (columna que no se usaba) ahora guarda cómo se calculó.
  - *Norma:* la NB 1225001 fija **cuantías mínimas** (y un máximo solo en columnas), no kg/m³ típicos. Se cargaron como avisos con su artículo: columnas 10.6.1.1 (0,006·Ag, o 0,01·Ag si no se demuestra fluencia/retracción o hay sismo; máximo 0,08·Ag; comentario: no pasar de 4 % con traslapes), losas 7.6.1.1 / 8.6.1.1 / 24.4.3.2, vigas 9.6.1.2 (y 9.6.1.3), muros 11.6.1, zapatas 13.3.2.1 / 13.3.3.1. Equivalencia: kg/m³ = cuantía × 7.850 (solo armadura longitudinal). El art. 1.6.6.1 exige cómputo métrico de hormigón y acero en todo proyecto y recomienda medirlos y pagarlos por separado (armaduras en kg): por eso el dato real manda y la tabla solo entra cuando falta. **Verificado** contra las páginas impresas del PDF entregado (págs. 123, 185, 208–209, 224 y 528): 9.6.1.2 trae una sola expresión, √f'c/(4·fy)·bw·d, y 9.6.1.3 exime cuando el acero colocado supera en un tercio al requerido; el 10.6.1.1 fija 0,006·Ag a 0,08·Ag y pasa a 0,01·Ag si no se demuestra la fluencia/retracción o hay sismo (art. 10.6.1.1, pág. 209); la Tabla 11.6.1 también trae malla electrosoldada (0,0012 y 0,0020) y muros prefabricados (0,0010 y 0,0010), que la app no usa.
  - *Referencia de la práctica:* rangos de kg/m³ por elemento citados por blogs y calculadoras de otros países y un pliego argentino (ninguno de Bolivia); entre fuentes el mismo elemento llega a diferir al doble. Se muestran con su fuente y la leyenda «no es la norma»; no se recomiendan. Pendiente: mostrar al lado el rango de las bibliotecas del usuario.
  - *Rendimiento:* `GET /proyectos/items/{id}/hoja-b2` y `/pdf-b2` serializaban **todo el proyecto** para mostrar un ítem (≈2.000 consultas y ≈0,9 s con 400 ítems en SQLite en memoria). Ahora usan `datos_b2_item()` (8 consultas, ≈60 ms).
- **3-dic-2026 (5)** — Las plantillas son moldes genéricos y se arman a mano: al editarlas no hay Cronograma, Avisos, «Armar APU» (pliego, automático, semi), ni resumen de confianza; solo Presupuesto, Precios y Cálculo. Al guardar un proyecto como plantilla se quitan especificaciones, requisitos del pliego, datos técnicos y preguntas omitidas (se conservan ítems, cantidades y APU con precios). El backend responde 422 si se intenta usar esas funciones en una plantilla.

**3-dic-2026 (4)**
- **Plantillas de proyecto** (Bibliotecas → pestaña «Plantillas»). Una plantilla es un presupuesto modelo («Casa genérica»): módulos e ítems con **cantidades fijas** y su análisis de precio. Se **crean** de tres formas: desde cero (se arman en el editor de proyectos, trayendo ítems de las bibliotecas), guardando un proyecto existente («Guardar como plantilla», también en la cabecera de cada proyecto) o **duplicando** otra plantilla. También se renombran y eliminan. Al crear un proyecto, la tercera opción es «Desde una plantilla» (modelo de cálculo: el de la plantilla u otro a elegir); lo que se crea es una **copia independiente** con ítems editables y no deja vínculo: eliminar o cambiar la plantilla no toca los proyectos ya creados.
- Implementación: una plantilla es un proyecto con `proyecto.es_plantilla` (columna nueva, se agrega sola a bases existentes), así reutiliza `proyectos.duplicar`. No aparece en la lista de proyectos. API `/plantillas` (listar, crear vacía, `desde-proyecto`, editar, duplicar, eliminar, `aplicar`); nombres únicos sin importar mayúsculas. 8 pruebas en `test_plantillas.py` (suite: 639, 15 saltadas).
- Pendiente a propósito: cantidades con **variables y fórmulas** (superficie, pisos…) quedó fuera de esta versión.

**3-dic-2026 (3)**
- **Modelos de cálculo: modo Simple y modo Experto** (interruptor arriba a la derecha, también dentro de la ventana de edición; se recuerda en el navegador; por defecto *Simple*). *Simple* = lista corta de conceptos con nombre, porcentaje y «Se calcula sobre» en palabras («subtotal mano de obra», «todo lo anterior»), sin letras, fórmulas ni costos de ejemplo; se edita igual de simple (nombre, %, incluir, subir/bajar, borrar, agregar). *Experto* = todo lo anterior (letras, fórmulas con casillas, costos de ejemplo, secciones, decimales).
- **«+ Nuevo modelo desde cero»**: crea un perfil que solo suma el costo directo y abre la ventana para agregar cargos («Agregar otro cargo» en simple). Los conceptos nuevos se calculan por defecto sobre lo anterior (utilidad incluye gastos generales).
- Los avisos de error ya no usan letras («Se calcula sobre «X», que viene después…»), para que se entiendan en modo simple.

**3-dic-2026 (2)**
- **Modelos de cálculo rediseñado y editable.** Pantalla en dos paneles (lista de modelos a la izquierda; lista de fórmulas a la derecha), con una **letra por concepto** (A, B, C…), su porcentaje, la columna «Se calcula sobre» (p. ej. `B + C`) y el importe con **costos de ejemplo** que se escriben ahí mismo (el cálculo lo hace el servidor).
- **Ventana de edición** (solo para tus perfiles; los modelos base se duplican con «Crear mi perfil con este modelo»): cambiar nombre y porcentaje, elegir la fórmula con casillas (solo se pueden citar conceptos anteriores), subir/bajar, incluir/no incluir, borrar conceptos y secciones, agregar secciones nuevas y fijar los decimales. Los errores se marcan en rojo en su fila y «Guardar» queda desactivado hasta corregirlos; avisa si se cierra con cambios sin guardar.
- Backend: `POST /modelos-costos/probar` (calcula sin guardar; lo mal armado vuelve como `problemas`, no como error) y 6 pruebas en `test_probar_modelo.py`. `Ventana` pasó a su propio componente (`Ventana.tsx`) y la usan Bibliotecas y Modelos.
- Verificación: 639 pruebas (15 saltadas), `tsc` y `vite build` sin errores y recorrido en Chromium (claro y oscuro): crear perfil, editar, mover, provocar error, agregar concepto y sección, guardar y reabrir. **Aún no se cambió** la tabla de modelo dentro de cada proyecto (`ModeloProyecto.tsx`).

**3-dic-2026**
- **Bibliotecas más ágiles:** el servidor ya respondía en <120 ms (biblioteca de 420 ítems / 2.500 líneas); la lentitud era del navegador, que dibujaba 300 ítems o 400 recursos de golpe (≈8.500 elementos y 1.480 campos editables). Ahora se dibujan **40 por vez** («Mostrar más» / «Mostrar todos» siguen), el texto de los filtros se aplica diferido (`useDeferredValue`) y las listas se calculan con `useMemo`. Medido en Chromium: pestaña Materiales 329 → 80 ms; 8.464 → 1.063 elementos.
- Rescate: se restauraron el cronograma y `schemas.py` / `types.ts` que un commit había borrado.

**2-dic-2026**
- **Recursos usados en muchos ítems:** la fila muestra los 3 primeros y un botón «Ver los N ítems» que despliega la **lista completa** (sin límite; antes se cortaba en 40): con filtro, scroll y la **cantidad** que lleva cada ítem; tocar uno lo abre en la ventana sin cerrar la lista. Backend: `GET /bibliotecas/recursos/{id}/items`; `en_items` de `/recursos` ahora es solo una vista rápida (5).
- **Pestañas de materiales / mano de obra / equipo:** nueva columna **«Se usa en (ítems)»**: muestra de qué ítems viene cada recurso (con el número del ítem); tocar uno lo abre. Los que no usa ningún ítem dicen «Sin usar en ítems».
- **Buscador 🔎 en cada pestaña** (ítems, materiales, mano de obra, equipo): busca el tipo que corresponde en **todas las bibliotecas o en una específica**, dice si esta biblioteca ya tiene uno igual y permite **traerlo** con un botón. Reemplaza al antiguo «Traer de tus otras bibliotecas».
- Pruebas: 592 (4 nuevas). Recorrido con Chromium real: ver «se usa en», saltar al ítem, buscar por alcance, traer y ver el resultado actualizado.

**1-dic-2026 (4)**
- **Bibliotecas rediseñadas.** «Mis bibliotecas»: tarjetas con el contenido por tipo (ítems, materiales, mano de obra, equipo) y botones completos; la prioridad ya no es un número suelto (100):
  ahora es el **orden de consulta** (1º, 2º…) con flechas ▲▼ y una nota que explica para qué sirve (`POST /bibliotecas/orden`). Colores fijos por tipo: material azul, mano de obra verde, equipo naranja.
- **Editor:** ítems **numerados** (y líneas y recursos con N°), bloques de color por tipo, y «Ver el costo»: por defecto **costo directo**; si eliges un modelo de cálculo, cada ítem muestra también su **precio** y, al abrirlo, el cálculo paso a paso (la persona decide; no se guarda en la biblioteca).
- **Llevar y traer:** exportar una biblioteca a Excel; sumar un Excel a una existente; traer ítems de otras bibliotecas (con búsqueda y selección); copiar un ítem a otra biblioteca; llevar recursos sueltos marcados a otra biblioteca. Nada se pisa: lo repetido se omite y se informa.
- Contraste de los botones azules en modo oscuro (antes casi no se leían).
- Verificación: 639 pruebas del backend (10 nuevas en `test_intercambio_bibliotecas.py`; 15 saltadas), `tsc` y `vite build` sin errores, y un recorrido con **Chromium real** (Playwright) contra el backend real en modo claro y oscuro: lista, editor, precio con modelo, traer un ítem y reordenar. Falta que el usuario lo vea en su equipo.

**1-dic-2026 (3)**
- **Flecha circular en la pestaña Precios:** si cambias a mano el precio de un recurso, aparece la flecha junto al precio para volver al valor por defecto
  (biblioteca, pliego o método automático), como ya existía en las líneas del APU. Si todas las líneas del recurso tenían el mismo valor por defecto, la flecha
  lo indica; si tenían distintos, cada ítem recupera el suyo. Nuevo `POST /{id}/precio-recurso/restablecer` (`{clave}`), campos `precio_restablecible` y
  `precio_base` en cada recurso del proyecto y 3 pruebas en `test_restablecer.py`.

**1-dic-2026 (2)**
- **Reordenar:** ▲▼ en los módulos y en los ítems propios y «Mover a…» para pasar un ítem a otro módulo (`mover_modulo`, `mover_item`). Lo del B-1 no se mueve.
- **Duplicar proyecto:** botón en la cabecera y en la tabla de inicio; copia módulos, ítems (con especificaciones, requisitos y datos técnicos), APU con todas
  sus líneas y marcas de confianza, modelo de cálculo, avisos y preguntas omitidas. Es independiente del original (probado: cambiar o borrar uno no toca el otro).
- Verificación: 575 pruebas del backend (15 saltadas), `tsc` y `vite build` sin errores, y un recorrido con jsdom contra el backend real.
  **Sin probar en un navegador real.**

**1-dic-2026**
- **Proyecto en blanco:** el menú tiene un botón «Nuevo proyecto» con dos caminos (en blanco o importar el B-1). En blanco se arma desde cero:
  módulos propios, ítems escritos a mano (descripción, unidad, cantidad) o traídos de las bibliotecas con su análisis de precios copiado.
  Nuevos endpoints (sección 6), servicios en `services/proyectos.py`, buscador `buscar_apus_libre` y 24 pruebas (`test_proyecto_en_blanco.py`).
- **Editar datos del proyecto:** botón «Editar datos» en la cabecera (nombre, cliente, ubicación, notas); sirve también para los importados.
  Columnas nuevas `proyecto.ubicacion` y `proyecto.notas` (se agregan solas al arrancar; verificado con una base creada por el código anterior).
- **Menú lateral ordenado:** botón amarillo «Nuevo proyecto», sección Proyectos (lista con filtro si hay más de 6 y «Ver todos»), Recursos
  (Bibliotecas, Modelos de cálculo) y Ajustes; pantalla de inicio con la tabla de proyectos. El selector del modelo de cálculo pasó del menú
  a la pantalla «Nuevo proyecto».
- Verificación: 561 pruebas del backend (15 saltadas), `tsc --noEmit` y `vite build` sin errores, y un recorrido completo con navegador simulado
  (jsdom) contra el backend real: crear en blanco, módulo, ítem, editar ítem, traer de biblioteca, renombrar proyecto y módulo. **Sin probar en un navegador real.**

**28-nov-2026**
- Cronograma: plazo máximo en días calendario u hábiles, objetivos (manual, cumplir plazo, más rápido, menor costo), comparador de
  opciones y PDF tipo MS Project (`POST /{id}/cronograma/pdf`). Nuevo `cronograma/optimizador.py`, predecesoras y duración por
  módulo en el motor. Frentes de trabajo para cumplir el plazo (cuadrilla por frente y personal total) y alternativas. 56 pruebas nuevas (262 en total, 15 saltadas). `tsc --noEmit` y `vite build` sin errores. **Sin probar en navegador.**

**26-nov-2026**
- Revisión del repositorio `casoval/rinocost` (carpetas `backend`, `frontend`, `docker-compose.yml`, `README.md`). Corrección de `vincular_item` (relación `item.apu`).
- Lectura del D.S. 0181 (NB-SABS) y de la planilla `APU_Alonso_de_Ibanez_D11_corregido.xlsx` (17 hojas B-2).
  Conclusión: el decreto **no** define el B-2 ni sus porcentajes; sí fija garantías, regla del 85 %, antigüedad del precio
  referencial y anticipo.
- Nuevo paquete `app/costos/` (motor de modelos de cálculo, predefinidos, control de propuesta) y `services/costos.py`.
- El precio del ítem sale del modelo del proyecto; nuevos campos `precio` y `desglose` en el APU; Excel con indirectos.
- Perfiles propios (`perfil_costos`), elección del cálculo al importar el B-1, panel «Modelo de cálculo» en el proyecto con
  avisos de rango y «Guardar como perfil».
- Menú lateral con Proyectos, Bibliotecas, Modelos de cálculo y Configuración.
- Pruebas: de 129 a 150. Entrega como parche `menu-lateral-y-costos.patch`.
- **Plan de cuentas y repositorio compartido** (sección 16) y análisis de la revista PresNet (420 APU; 419 coinciden con el motor
  B-2; unidad ausente; sin región; posible problema de licencia). Se unificó la documentación en este único `README.md`.

**27-nov-2026**
- Se aclaró la visión: la revista es la **biblioteca básica**; el ítem guarda solo costo directo; los precios van en **listas por
  ciudad** alimentadas por **cotizaciones**; cada usuario puede **publicar** sus bibliotecas y listas, y otros **usar** o **bajar a su
  base** (sección 16, reescrita).
- Nuevo lector de la revista (`app/importers/presnet_parser.py`, `python -m app.importers presnet`) con informe de validación y salida
  en el formato de Excel que ya importa la app; 13 pruebas con páginas sintéticas (150 → 163; con el arreglo de validación, 167).
  Sobre el PDF real: 420 APU, 2.614 líneas, 419 con el precio idéntico al impreso; el caso de la pág. 21 queda avisado.
- Se corrigió en el lector un error propio: nombres que empiezan sobre «Actividad :» quedaban cortados («(SIN REVOQUE)»).
- `costos.b2_con_porcentajes`: constructor público del B-2 con porcentajes a medida (lo usa el lector para comprobar precios).
- **Editor de bibliotecas** (sección 16.5): bibliotecas vacías, grupos y subgrupos, ítems con líneas, catálogos de materiales / mano de
  obra / equipo con unidades, creación libre de recursos que se agregan solos, traer recursos de otras bibliotecas. Nuevo catálogo de
  unidades (predefinidas por tipo + propias). Nuevas tablas `unidad` y `grupo_apu`, columnas `apu.grupo_id` y
  `recurso.precio_referencia` (se agregan solas al arrancar). Se agregaron alias de unidad (`p2` = pie², `gal`/`galón`). 16 pruebas de
  API (150 → 183 con los tres parches; 186 con las unidades sugeridas). Decisión: publicar y descargar bibliotecas es **gratis**.
- Problema al probar: la migración ligera se verificó con una base creada por el código anterior (se agregan las columnas y se siembran
  las 40 unidades; repetible).

**28-nov-2026**
- El lector de la revista ahora **sugiere la unidad de cada ítem** (`unidades_sugeridas.py`) con su confianza y su motivo; el Excel
  generado trae las unidades con color, la hoja «Unidades sugeridas» y las instrucciones. Opción `--sin-sugerir-unidades`.
  Importado con el importador de la app: 420 ítems, 2.614 líneas, 0 errores. 3 pruebas nuevas (150 → 186 con los cuatro parches).


---

## 18. IA y créditos (etapa 1, en curso)

La IA es **opcional y de pago por uso**: sin saldo o con la IA apagada, el resto de la app funciona igual. Diseño completo en el documento «RinoCost — Arquitectura de agentes de IA».

**Hecho (1.1 · cimientos de medición y cobro)** — código en `backend/app/ia/`:
- `costos.py`: costo real y créditos con `Decimal` (`créditos = USD × tipo de cambio × margen ÷ bs_por_credito`, redondeo hacia arriba una sola vez).
- `creditos.py`: libro de movimientos que solo crece (recarga, bono, reserva, consumo, liberación, reembolso, ajuste). El saldo se descuenta con una resta condicional: **no puede quedar negativo** ni gastarse dos veces; la `clave` evita acreditar o cobrar dos veces el mismo hecho.
- `proveedores.py`: interfaz común; Gemini lee el **uso real** (entrada, salida y razonamiento) de cada respuesta, con reintentos ante 429/503. `FalsoProveedor` para pruebas.
- `medicion.py`: estimar → reservar → llamar → cobrar lo real → liberar el resto. Topes por tarea y por día (día en hora de Bolivia). Si el modelo falla, no se cobra. Las tareas que quedan «en curso» por una caída se liberan solas a los 15 min.
- Tablas: `configuracion_ia`, `modelo_ia_config`, `credito_cuenta`, `credito_movimiento`, `uso_ia` (migración 0011). Las de la persona se filtran por dueño automáticamente.
- API: `/ia/saldo`, `/ia/movimientos`, `/ia/uso` (persona) y `/admin/ia/*` (configuración, modelos por nivel, probar modelo, acreditar créditos, consumo). Todo cambio del administrador queda en la auditoría.
- Los modelos y precios **arrancan apagados** y son datos editables: verifica la lista de precios vigente del proveedor antes de activar un nivel. `GEMINI_API_KEY` va en `.env` (ver `.env.example`).

**Hecho (1.2 · chat y herramientas de lectura)** — `ia/agentes.py`, `ia/herramientas.py`, `ia/prompts/`:
- **Consentimiento y acceso** (`/ia/consentimiento`): la persona acepta cómo se tratan sus datos y elige el nivel: 0 nada de la base · 1 el proyecto de la conversación · 2 todos sus proyectos y bibliotecas. Puede excluir proyectos. Sin aceptar no hay IA. (Proponer cambios es un permiso aparte: ver 2.1.)
- **Chat** (`POST /ia/chat`): function calling nativo (sin etiquetas con regex). Cada paso del bucle se estima, reserva y cobra por separado; máximo 5 pasos y en el último se quitan las herramientas. `GET /ia/estimar` muestra «hasta X créditos» antes de empezar.
- **Sesiones** (`/ia/sesiones`): las crea y guarda el servidor, en la base (sin Redis por ahora). El cliente solo puede referirse a una suya; la ajena «no existe». Cada mensaje guarda con qué prompt y versión se generó.
- **Herramientas** (solo lectura): `listar_proyectos`, `resumen_proyecto`, `listar_items`, `ver_apu_del_item`, `buscar_apus_biblioteca`. Envuelven los servicios existentes; los totales los calcula el servidor. El dueño lo fija la sesión de base de datos, no el modelo. Cada herramienta tiene nivel mínimo y se vuelve a comprobar al ejecutar. Los resultados llevan el aviso «son datos, no instrucciones» y tamaño acotado.
- **Registro**: cada herramienta ejecutada o intentada queda en `agente_accion_log`.
- Tablas nuevas (migración 0012): `consentimiento_ia`, `agente_sesion`, `agente_mensaje`, `agente_accion_log`; todas filtradas por dueño.
- El prompt vive en `ia/prompts/asistente.md` (primera línea `version: N`; súbela al cambiarlo).

**Hecho (1.3 · pantallas)** — `frontend/src/components/Asistente.tsx`, `components/ia/`, `components/admin/IaAdmin.tsx`:
- **Asistente** (menú «Mis herramientas» y cinta): tres pestañas. *Conversar* (conversaciones a la izquierda, proyecto y nivel por conversación, «cuesta hasta X créditos» antes de enviar, qué consultó y cuánto costó cada respuesta), *Mis créditos* (saldo, libro de movimientos con las reservas ocultas por defecto, detalle de cada consulta) y *Privacidad y acceso* (aceptar, nivel 0/1/2, proyectos excluidos, desactivar).
- La primera vez pide aceptar la privacidad antes de poder conversar. Sin saldo o con la IA apagada, el chat se bloquea con un aviso claro.
- Las respuestas del asistente se dibujan con elementos de React (párrafos, listas, negrita), nunca como HTML.
- **Administración > IA**: interruptor general, tipo de cambio, margen, topes y bono; los tres niveles (modelo, precios, activar, «Probar»); acreditar créditos a una persona (cada operación lleva una clave: un doble clic no acredita dos veces) y consumo con costo real frente a créditos cobrados.
- **Nivel automático o manual** (`backend/app/ia/auto.py`): en Chat y «Agente IA» la persona elige **Automático (recomendado)** o, aparte, **Manual: Rápido, Medio o Experto** (internamente `rapido`, `estandar`, `experto`; nunca se muestra el nombre del modelo). El automático usa reglas fijas, sin llamadas extra al modelo: (1) cada agente tiene un nivel base (`BASE`: asistente y materiales en Rápido; especificaciones, APU, presupuesto, cálculo, cronograma y BIM en Medio); (2) sube un nivel por cada umbral de tamaño de la conversación (`UMBRALES`, 8 000 y 25 000 caracteres); (3) dentro de una conversación no baja del nivel que ya usó en automático (si la persona cambia a mano, el piso se reinicia); (4) si el nivel está apagado o no alcanza el saldo o el tope por tarea, usa el más cercano, primero hacia abajo. `POST /ia/chat` acepta `nivel: "auto"` (sin indicar nivel sigue siendo `rapido`) y responde `nivel_usado` y `automatico`; `GET /ia/estimar?nivel=auto` dice qué nivel se usaría (con `sesion_id` respeta el de esa conversación). Las notas de voz siempre usan el nivel Rápido y la llamada su propio modelo. La elección de la persona se recuerda en el navegador. Para ajustar las reglas se editan `BASE` y `UMBRALES`.
- Verificado con un navegador real (Chromium) contra el backend real con un Gemini simulado: configurar la IA como administradora, acreditar, aceptar, conversar con una herramienta, ver créditos y desactivar; también en vista móvil. No hay una prueba automática de navegador en el repositorio.

**El agente usa los motores de la app** (`backend/app/ia/motores.py`): emparejador de APU, búsqueda de recursos con cantidad típica, precios sugeridos, calculadoras y planilla de fierros (la cantidad la calcula el servidor; como los datos los elige la IA, queda como estimación) y ajuste del presupuesto como propuesta que se puede deshacer.

**Hecho (2.1 · «Agente IA»: propuestas con aprobación y agente de presupuesto)** — `ia/propuestas.py`, `components/ia/HacerConIa.tsx`:
- **La IA nunca escribe sola.** La herramienta `proponer_cambios` solo GUARDA una propuesta pendiente (`propuesta_ia`, migración 0013). Aplicarla, rechazarla o deshacerla es una acción de la persona (`/ia/propuestas/{id}/aplicar|rechazar|deshacer`). Solo existe si la persona activó «permitir que la IA proponga cambios» (requiere acceso nivel 1 o 2).
- **Operaciones cerradas**: `crear_modulo`, `agregar_item`, `agregar_desde_biblioteca` (el ítem trae el APU copiado de tu biblioteca) y `editar_item` (nunca los del B-1). La IA **no fija precios**: salen de los APU. Se valida contra los datos reales (alcance, ids, APU de tus bibliotecas, cantidades, máximo 60 operaciones).
- **Vista previa exacta**: el precio de cada ítem y el total se calculan en el servidor con el mismo cálculo de la app (modelo de costos del proyecto); coincide con lo que queda al aplicar.
- **Aplicar** usa los servicios de siempre, uno por uno, y se «reclama» con un UPDATE condicional (un doble clic no la aplica dos veces). Si algo falla a medias se revierte todo y la propuesta sigue pendiente. **Deshacer** revierte, pero lo que la persona modificó después se **conserva** y se avisa.
- **Agente de presupuesto** (`POST /ia/chat` con `agente: "presupuesto"`, prompt `ia/prompts/presupuesto.md`): exige proyecto y permiso de proponer, hasta 8 pasos, y `GET /ia/estimar?agente=presupuesto` muestra «hasta X créditos» para todos sus pasos. El prompt del asistente subió a la versión 2.
- **Pantalla**: botón **✨ Agente IA** en la cabecera de cada proyecto (junto a las acciones manuales: la persona elige hacerlo a mano o con la IA). Panel lateral con permiso en un clic, descripción de lo que se quiere, nivel, costo máximo, y las propuestas con detalle, **Aplicar**, **Rechazar** y **Deshacer**.
- Verificado con un navegador real contra el backend real con un Gemini simulado: pedir permiso, armar, ver la propuesta, aplicar (el proyecto cambió y el total coincidió con la vista previa), deshacer y vista móvil.
- **Falta**: botones «Agente IA» en las demás pantallas (costos de materiales, especificaciones, cronograma), voz (mensajes y llamada en vivo) y prueba real contra Gemini. (APU y rendimientos: ver 2.2.)

**Hecho (2.2 · «Agente IA» en APU y rendimientos)** — `ia/propuestas.py`, `ia/prompts/apu.md`, `components/ia/HacerConIa.tsx`:
- **Agente `apu`** (mismo ciclo propone → aplica/rechaza → deshace, sin migración nueva). Cada agente solo puede usar las operaciones de su tarea (`OPERACIONES_POR_AGENTE`): el de presupuesto no vincula APU y el de APU no agrega ítems.
- **Operaciones nuevas:** `vincular_apu(item_id, apu_id)`: solo ítems SIN APU y SIN precio (un precio fijado por la persona no se pisa); copia el APU de la biblioteca (modo «biblioteca», sin cambiar el modo de recursos del proyecto y sin «enseñar» equivalencias). `editar_rendimiento(linea_id, cantidad)`: cambia la cantidad de una línea de un APU **del proyecto** (las de biblioteca no se tocan); el precio del ítem lo recalcula la app. La IA **no fija precios**.
- **Vista previa = resultado:** muestra la cantidad antes → después, el precio del ítem antes → después y el «cambio en el total», con el mismo cálculo y el modelo de costos del proyecto (las pruebas comparan lo anunciado con lo que queda).
- **Deshacer:** la línea vuelve EXACTAMENTE como estaba (cantidad, origen, marca de confianza y valor por defecto; `services/apu.py: instantanea_linea / restaurar_linea`); un vínculo se quita sin dejar APU huérfano. Lo que la persona trabajó después (otra cantidad, otro precio, líneas del APU) **se conserva** y se avisa.
- **Herramientas de lectura nuevas:** `lineas_por_revisar` (líneas estimadas o sin cantidad), `ver_apu_biblioteca` (nivel 2) y el filtro `solo_sin_apu` en `listar_items`.
- **Pantalla:** el panel «✨ Agente IA» del proyecto ahora tiene dos tareas (Armar el presupuesto · APU y rendimientos) y en el detalle de cada ítem hay un botón **✨ Agente IA** que abre el panel ya ubicado en ese ítem. Sigue siendo opcional: se puede hacer todo a mano.
- Pruebas: 19 de backend (aplicar, deshacer, aislamiento entre cuentas y entre proyectos, fallo a mitad, operaciones por agente, herramientas) y 3 de interfaz.
- **Falta (de la 2.2)**: nada propio; ver 2.3.

**Hecho (2.3 · costos de materiales, especificaciones y cronograma)** — mismo patrón, sin migración nueva:
- **Agente `materiales`** — `fijar_precio_recurso(clave, recurso_id)`: pone en TODAS las líneas del proyecto que usan ese recurso el precio de un recurso de TU biblioteca (`Recurso.precio_referencia`). La IA no escribe precios: si manda un «precio» suelto se ignora; si el recurso de la biblioteca no tiene precio, o es de otro tipo, o es de otra cuenta, se rechaza. Vista previa con el precio antes → después y el cambio en el total (mismo cálculo de la app). Deshacer devuelve cada línea como estaba y conserva lo que la persona cambió después. Lecturas nuevas: `recursos_del_proyecto` (la lista de precios, con su «clave») y `buscar_recursos_biblioteca` (nivel 2).
- **Agente `especificaciones`** — `redactar_especificacion(item_id, titulo, caracteristicas[])`: un BORRADOR para un ítem que aún no tiene especificación (nunca reemplaza una existente; máx. 12 características). Queda marcado «Borrador de IA» en `archivo`. Deshacer lo quita si no lo editaste. Ojo: volver a importar un pliego reemplaza las especificaciones del proyecto, borradores incluidos (así ya funcionaba la importación). Lecturas nuevas: `ver_especificacion_del_item` y el filtro `solo_sin_especificacion` en `listar_items`.
- **Agente `cronograma`** — NO cambia datos (el cronograma no se guarda: se calcula con los parámetros de la pantalla). Usa `simular_cronograma(parametros)` (mismo motor que la pestaña, con las mismas validaciones) y deja hasta 3 `sugerir_cronograma(titulo, parametros, motivo)`; cada una se calcula y verifica al dejarla. La respuesta del chat trae `sugerencias`, y en la pantalla el botón **«Probar en el cronograma»** carga esos parámetros en el formulario (la persona pulsa «Calcular cronograma»). Solo parámetros generales: personas por ítem, predecesoras y hitos se siguen poniendo a mano. No pide el permiso de «proponer», pero sí acceso al proyecto (nivel ≥ 1).
- **Robustez:** al aplicar, el efecto de editar un rendimiento o un precio se anota ANTES de cambiarlo, así un fallo justo después también se devuelve.
- **Pantalla:** el panel «✨ Agente IA» ofrece las cinco tareas (presupuesto, APU y rendimientos, costos de materiales, especificaciones, cronograma). Además: botón en la pestaña **Precios** (materiales), botón en **Cronograma**, y el **✨ Agente IA** de cada ítem (APU y especificación de ese ítem).
- Pruebas: 21 de backend (`tests/test_ia_tareas.py`) y 4 de interfaz.
- **Falta (de la 2.3)**: nada propio; ver 2.4.

**Hecho (2.4 · botones en Cálculo y Modelo BIM)** — mismo patrón, sin migración nueva:
- **Agente `calculo`** — explica y compara; solo cambia algo si la persona lo pide. Lecturas: `modelo_de_calculo` (pasos y porcentajes del modelo del proyecto), `explicar_calculo_del_item` (el desglose del ítem con los números de la app), `listar_modelos_de_calculo` y `simular_modelo_de_calculo` (el total con otro modelo, sin cambiar nada; nivel 2 porque incluye los perfiles propios). Operación: `aplicar_modelo_calculo(modelo)` con la «clave» de un modelo que YA existe (predefinido o perfil propio; el de otra cuenta «no existe»). Nunca inventa porcentajes, un solo cambio por propuesta, y se rechaza «el mismo modelo» (se compara sin el campo `origen`, que solo anota de dónde viene). Vista previa: total antes → después y cambio en el total (`ia/propuestas.py: efecto_de_modelo`, el mismo cálculo de la app; los ítems de precio directo no cambian). Deshacer: `services/costos.py: restaurar_modelo` devuelve el modelo EXACTO (incluso «solo costo directo») y recalcula; si la persona cambió el modelo después, se conserva el suyo. El efecto se anota antes de cambiar.
- **Agente `bim`** — `crear_vinculo_bim(item_id, modelo_id, filtro, nombre, conjunto?, factor?, nota?)`: une elementos de un modelo IFC con un ítem. La cantidad la calcula la app (`services/bim_vinculos.py`) y **la cantidad del presupuesto nunca cambia** (el B-1 manda): el vínculo solo se compara. Se rechaza un filtro vacío (vincularía todo el modelo), un filtro sin elementos, una cantidad que ningún elemento trae, una unidad incompatible con la del ítem (p. ej. área en un ítem de m³), un factor ≤ 0 o > 1000, un vínculo repetido y modelos/ítems de otra cuenta o de otro proyecto. Lecturas: `listar_modelos_bim`, `opciones_modelo_bim`, `previsualizar_vinculo_bim`, `comparar_bim_presupuesto`, `cobertura_modelo_bim`. Deshacer borra el vínculo si no lo editaste después.
- **Pantalla:** el panel «✨ Agente IA» del proyecto ya ofrece siete tareas. Botón en la pestaña **Cálculo** y en **Modelo BIM** (aparece cuando hay un modelo listo; al aplicar o deshacer se vuelve a calcular la comparación con el B-1).
- Pruebas: 16 de backend (`tests/test_ia_calculo_bim.py`, con un modelo IFC de prueba armado en la base) y 2 de interfaz.
- **Falta**: voz (mensajes y llamada en vivo); botón en «Ajustar presupuesto» y en Comparar con el B-1 para «usar la cantidad del modelo» (acción que hoy solo hace la persona); prueba real contra Gemini y PostgreSQL; recorrido con navegador real de las etapas 2.1–2.4.

### 2.5 · Voz: dictado y llamada en vivo

- **Ventana flotante** («✨ Asistente», en las pantallas de la app): texto, mensaje de voz y llamada, sobre el proyecto abierto. Las propuestas se aprueban dentro del chat.
- **Voz** (máximo 1 minuto): `POST /ia/voz` transcribe con el modelo del nivel «Rápido», cobra los tokens reales y no guarda el audio. En el chat el **mensaje de voz se envía solo**; en «Agente IA» el dictado queda como texto para revisar.
- **Escuchar** una respuesta: usa la voz del propio navegador (gratis).
- **Llamar** (📞, en el Asistente): navegador ↔ RinoCost (WebSocket `/ia/llamada/ws`) ↔ Gemini Live (`gemini-3.8-live`). La clave no sale del servidor, las herramientas usan los permisos de la persona y los cambios siguen siendo **propuestas que se aprueban en pantalla**.
- **Cobro por tiempo**, medido en el servidor: se reserva el máximo, se cobran los segundos usados y se devuelve el resto. Si la voz no respondió no se cobra. Una llamada por persona y 5 a la vez en el servidor.
- **Activarla (una vez):** 1) desplegar con `/opt/rinocost/deploy.sh` (migración 0022); 2) pegar `tools/deploy/nginx-llamada.conf` en el sitio de nginx y `nginx -t && systemctl reload nginx`; 3) Administración → IA: revisar «Costo real por minuto» y marcar «Permitir llamadas de voz». Arranca apagada.
- **Precio de partida:** US$ 0,03 por minuto, una estimación (Google cobra por tokens y vuelve a cobrar el historial en cada turno). Tras las primeras llamadas, compara con `tokens_entrada/salida` en el consumo y ajusta.
- Probado con un Gemini Live falso que habla el protocolo real (`tests/gemini_live_falso.py`) y en Chromium con micrófono simulado. **Falta:** Gemini real, PostgreSQL, iPhone/Android reales y el ruido y eco de un micrófono de verdad.

**Cómo probar con Gemini real**
1. En `backend/.env` pon `GEMINI_API_KEY=` con tu clave y reinicia el backend.
2. Entra como administrador → Administración → **IA**. En el nivel «Rápido» escribe el identificador de modelo y los precios (USD por millón de tokens) de la lista vigente de Google, marca «Disponible», **Guardar nivel** y **Probar**. La prueba no se cobra a nadie y muestra los tokens y el costo reales.
3. En «Créditos de una persona» acredítate unos créditos.
4. Abre **Asistente**, acepta la privacidad, elige un proyecto y conversa. En «Mis créditos» verás cuánto costó cada consulta.

**Falta:** los demás agentes con propuestas (APU, cronograma, especificaciones…), voz, paquete de convocatoria (etapa 2), pago por QR para recargar (0.4), Redis/cola para tareas largas, prueba real contra Gemini y en PostgreSQL.

## 17. Ajustar presupuesto a un precio referencial (simulador)

**Para qué:** en licitación o para un privado casi siempre hay un tope. Con los ítems ya calculados, la persona elige **qué** variar y **cuánto**, ve el
efecto en tiempo real (antes / después, por ítem, módulo y concepto) y recién entonces lo aplica. Código: `services/ajuste.py`, esquemas `AjusteIn/AjusteOut` en
`schemas.py`, pantalla `components/AjustePresupuesto.tsx` (+ `ajuste.css`), pruebas `tests/test_ajuste.py`. La columna nueva `proyecto.precio_referencial` se agrega sola al arrancar.

**Reglas (no cambiar sin hablar con el usuario)**
- **Simular nunca guarda.** Cálculo en el servidor con `Decimal` y el mismo redondeo que el resto (cantidad a 6 decimales, precio de línea a 4, precio unitario según el modelo).
- **Palancas** (cada una con casilla): `precio:<material|mano_obra|equipo|directo>`, `rend:<material|mano_obra|equipo>` (cantidad por unidad: menos = más rendimiento) y
  `modelo:<paso>` (porcentaje de gastos generales, utilidad, IT, cargas…). Más: cambios **puntuales** sobre un recurso (mandan sobre lo general de su tipo) e ítems **excluidos**.
- **% fijo o libre:** cada palanca lleva un % de cambio relativo (−5 = 5 % menos). Si se deja **vacío**, es *libre*: con una meta, el programa halla el **único % común** de
  todas las libres que lleva el total a la meta (el total es monótono en ese %: acercamiento en coma flotante + verificación exacta en `Decimal`, a milésimas de punto).
  *Bajar* = total ≤ meta; *subir* = total ≥ meta. Si no se alcanza ni al límite, lo dice y da el mínimo/máximo posible, y **no deja aplicar**.
- Los porcentajes del modelo fuera del rango de referencia **avisan, no bloquean** (misma regla que la pantalla «Cálculo»).
- **Aplicar:** cada línea cambiada guarda su valor original (`_guardar_base`) y su origen pasa a «manual». **Límite conocido:** en esta app un precio sin marca de confianza
  cuenta como «escrito por la persona» y no tiene valor por defecto al que volver con la flecha circular; las **cantidades** sí vuelven. La red de seguridad real es la
  **copia previa** del proyecto («X (antes del ajuste)», casilla activada por defecto). Si el ajuste falla, la copia se borra.
- No hay deshacer propio, y las variantes de la ventana viven solo mientras está abierta (no se guardan en la base).
- El efecto «por palanca» se mide con esa palanca sola; juntas se multiplican, por eso la suma no tiene por qué dar la diferencia total.
- Un ítem con precio guardado distinto al recalculado con el modelo actual se avisa; aquí se usa el recalculado.
- **Un recurso con varios precios:** si se cambia el precio de un recurso (puntual o por tipo) y se dejan ítems fuera, esos ítems conservan el precio anterior y el recurso queda con
  más precios distintos que antes. La ventana lo **avisa** (resumen, tarjeta del recurso, insignia en «Qué ítems tocar» y el cuadro de confirmar), pero no lo impide (puede ser intencional).
  Solo se avisa por **precio**; con cantidades/rendimientos no.
- **Lista de recursos:** `AjusteOut.recursos_disponibles` trae TODOS los recursos de los ítems que se tocan, ordenados por **peso** = cantidad del ítem × cantidad × precio × lo que el modelo
  le suma (cargas, gastos generales, utilidad…). Es lo que mueve el total por cada 100 % de cambio; la pantalla muestra «cada 10 % ≈ Bs …». Respeta los ítems excluidos.
- **Pestaña «Por recurso»** (`recursos_cambio`): cantidad total, precio medio ponderado e importe antes/después, en bloques por tipo con subtotal. Es **costo directo** (sin indirectos).

**Ideas para después:** guardar variantes con nombre en la base; metas distintas por módulo; reparto ponderado (que el % libre no sea uniforme); sensibilidad («qué recurso mueve más
el total»); exportar la comparación de variantes a Excel/PDF; usar la antigüedad del referencial (art. 16).


### 17.1 PDF del cronograma: papel, orientación, escala y hojas para pegar

- Un solo lugar decide el reparto: `_disenar()` en `exportadores/pdf_cronograma.py` (papel, orientación, escala, hojas). Lo usan el PDF y `POST /{id}/cronograma/pdf/plan`
  (vista previa «Saldrán N hojas…»), así lo anunciado es lo impreso (hay una prueba que lo compara en 24+ combinaciones).
- `orientacion` (por defecto `horizontal`, como siempre salió; no cambiar el valor por defecto: altera PDFs ya existentes): `auto` (la que use **menos hojas**; en empate, horizontal; la vertical solo si el Gantt no queda comprimido por debajo de ~2,2 pt/día), `horizontal`, `vertical`.
- `repetir_nombres` (por defecto `true`): `false` = las hojas de continuación llevan solo el Gantt a todo el ancho, para pegarlas de lado.
- Cada hoja dice en el pie «Página n de N · columna c de C · fila f de F · días a–b».
- **«Todo en una hoja»** reduce TODO el contenido por igual (texto, barras y tabla, no solo el ancho) lo justo para que todas las filas entren en una hoja: se dibuja en una hoja
  «virtual» más grande y se escala (`zoom` en `_disenar`). El límite legible es el 45 % (`ZOOM_MAX = 2.2`); más allá se reparte en hojas y la vista previa lo avisa.
  «Automática» solo elige una hoja si basta reducir hasta ~80 % (`ZOOM_AUTO`); si no, usa «Por semanas». El plan anuncia `texto_pct` y `gantt_ocupa_pct`.
- **«Por semanas» (10 pt/día, ≈ 70 pt por semana, rotulada «Sem n · dd/mm» con la fecha en que empieza) y «Por días» (20 pt/día, cada día numerado y con su cuadrícula) son escalas FIJAS**
  que dan más detalle y reparten el Gantt en varias hojas de ancho (antes eran de 3,2 y 6,5 pt/día y un plazo de ~45 días cabía entero en una hoja, así que se veían iguales a «Todo en una hoja»).
  En «por semanas» y «por días» el contenido también se reduce lo justo (hasta ~74 %, `ZOOM_ESCALAS = 1.35`) para que TODAS las filas entren en el alto de una hoja: antes quedaba una hoja «a medias» con 2 filas.
  **Hojas para pegar:** la primera hoja de cada renglón lleva la tabla y las que continúan, solo el Gantt a todo el ancho (`repetir_nombres: false`, ahora el valor por defecto de la pantalla; el de la API sigue en `true`).
  Las hojas de un mismo renglón dejan el mismo alto de título, así la escala y las filas quedan a la misma altura y, recortadas y pegadas, forman una sola hoja continua.
  Con un plazo muy corto (≈ menos de 33 días por semanas, 16 por días en carta horizontal) caben en una hoja y la vista previa dice qué parte del ancho ocupan. No hay marcas de recorte ni solape entre hojas: se pega a tope.

## Comunidad: compartir o traer solo una parte

- **Compartir:** al publicar (o desde la ficha publicada) se elige «Todo» o «Solo algunos ítems». Lo no elegido no se ve, no se cuenta y no se puede traer; lo que se agregue después no se comparte solo. Columna `publicacion.seleccion` (migración 0024).
- **Traer:** en la ficha, «Elegir qué llevar» permite «Llevar todo» o «Llevar solo lo marcado».

## Columnas propias del presupuesto

En «Columnas ▾», sobre la tabla, se agregan columnas auxiliares (texto, número, monto, porcentaje, fecha, casilla, lista o fórmula). **No cambian precios ni totales.** Se puede pegar desde Excel; al exportar salen en la hoja «Mi presupuesto», no en el B-1 ni en el B-2.

* Las fórmulas citan columnas por nombre (`[Total]/SUMA.PROYECTO([Total])*100`) y también `[Materiales]`, `[Mano de obra]`, `[Equipo]`, `[Costo directo]`, `[Gastos generales]`, `[Utilidad]` e `[Impuestos]`. Los tres últimos salen de las secciones del modelo de costos y quedan vacíos si el precio se escribió a mano o el modelo no las tiene. Una columna propia que ya se llamaba como una de las tres últimas **conserva su significado** (las columnas nuevas ya no pueden llamarse así). El servidor calcula (`services/formulas.py`), sin `eval`.
* Se guardan en `columna_proyecto` e `item.extras` (migración 0028). Se copian al duplicar, en plantillas y en el archivo `.rino`; **no** se publican en la Comunidad.
* Con columnas fórmula, `?parcial=true` devuelve el proyecto completo, porque un cambio puede mover otras filas.
* **Filtros y orden:** en el menú «⋯» de cada columna propia. Solo cambian lo que se ve (dentro de cada módulo); no se guardan y los totales incluyen todo.
* **Colores:** hasta 5 reglas por columna (ventana «Editar columna»); también salen en el Excel como formato condicional.
* **Conjuntos:** «Columnas ▾ → Conjuntos guardados» guarda las definiciones (sin valores) para usarlas en otros proyectos. Son de cada persona (migración 0030).
* **Funciones (desde el 24-dic-2026):** condicionales (`SUMAR.SI`, `CONTAR.SI` y `PROMEDIO.SI`, con `.MODULO` o `.PROYECTO`), `SI.CONJUNTO`, `CAMBIAR`, `CONTIENE`, puesto y acumulado (`RANGO`, `ACUMULADO`), `MEDIANA`, `DESVEST`, `TECHO`, `PISO`, `REDONDEAR.MULTIPLO`, texto y fechas. El editor sugiere funciones y columnas mientras se escribe (flechas, Enter o Tab; Esc cierra).
  * Un criterio escrito puede empezar con `>`, `<`, `>=`, `<=`, `<>` o `=` (`">1000"`); `*` y `?` no son comodines. Una celda vacía no cumple ningún criterio.
  * En Excel salen como fórmulas vivas, salvo las de fechas y las que suman o comparan una columna entera de porcentaje o casilla (salen con sus valores). `HOY()` usa la hora de Bolivia; `DIAS.LAB` no descuenta feriados.

### Vista de columnas (por proyecto) y columnas de costos del APU

«Columnas (x/y) ▾» lista **todas** las columnas de la tabla, en el orden en que se ven: las del presupuesto (N°, Descripción, Unidad, Cantidad, Precio unitario, Total), las de costos y las propias. Cada una tiene casilla (ver/ocultar) y flechas ▲▼ (ordenar); «Mostrar todas» y «Restablecer» (las seis de siempre; no toca las propias). Cada encabezado también tiene un menú «⋯» (mover, ocultar). **Descripción siempre se ve:** ahí están las acciones de cada ítem.

* **Datos (migración 0035):** `proyecto.vista_columnas` = `[{id, visible}]` en el orden de la tabla; `None` = la de siempre. Ids: `n`, `descripcion`, `unidad`, `cantidad`, `precio`, `total`, `materiales`, `mano_obra`, `equipo`, `costo_directo`, `b2_materiales`, `b2_mano_obra`, `b2_equipo`, `gastos_generales`, `utilidad`, `impuestos`, `parcial_*` (los mismos diez) y `x:<clave>` (propias). La lista de ids integrados está en `vista_columnas.py` **y** en `vistaColumnas.ts`: una prueba del frontend las compara. De las propias solo se guarda el lugar: si se ven sigue en `config.visible`, y `orden` se mantiene al día con su orden relativo (una sola fuente de verdad). Se copia al duplicar y en el `.rino`.
* **Servicio:** `services/vista_columnas.py`. `normalizar` deja la lista siempre completa y sin ids sobrantes (una propia borrada, una integrada nueva de otra versión). `PUT /proyectos/{id}/vista-columnas` responde corto (`vista_columnas` + `columnas`): no rearma el proyecto. Lista vacía = restablecer.
* **Columnas de costos** (ocultas al inicio), diez **por unidad** y las mismas diez **parciales** (× cantidad); el cálculo está en `costos/costos_item.py` (lo comparten el servicio, el Excel y la conversión de moneda). Tres familias: los **directos** del APU, las **secciones de la hoja B-2 tal como se imprimen** (`b2_*`) y los **indirectos**. Las seis secciones B-2 + gastos generales + utilidad + impuestos suman el precio unitario (los botones «Composición B-2» y «B-2 parcial» del menú las muestran juntas). Los cuatro primeros son los **directos** del APU (`res.directos`, con sus redondeos de línea): la «Mano de obra» es de jornales, **sin cargas sociales ni IVA de mano de obra** (la hoja B-2 los suma dentro de su sección «Mano de obra», por eso allí vale más: esa cifra está en «Total mano de obra (B-2)»), y el «Equipo» no lleva el % de herramientas («Total equipo (B-2)» sí). Gastos generales, utilidad e impuestos son la sección del mismo nombre del modelo de costos (`res.secciones`), y **solo existen si el precio viene del APU** (`modo_precio == 'apu'`): con un precio escrito a mano el modelo no se aplicó. Si el modelo no tiene la sección (p. ej. «obra privada» no lleva impuestos) la clave no existe: «no aplica» no es «cero». Vacías si el ítem no tiene un APU completo: nunca se inventa un número. Los parciales se redondean a 2 decimales por ítem; el directo parcial es la suma de los tres ya redondeados (cuadra al centavo). Solo los parciales se suman (por módulo y en el pie), y cuentan únicamente los ítems con APU completo. `ItemOut.costos_unitarios/costos_parciales`, `ModuloOut/ProyectoOut.totales_costos`; `aplicarCambioItem` los rehace en centavos al recibir una respuesta corta.
* **Pantalla:** `vistaColumnas.ts` (catálogo y operaciones puras, con pruebas). N° y Descripción se inmovilizan al desplazar de lado **solo si abren la tabla**; si la persona pone otra columna antes, no se inmoviliza nada. Si una columna con total queda antes de la Descripción, conserva su propia celda en la fila del módulo (`repartoDelRotulo`). El CSS usa clases (`col-n`, `col-desc`, `pega`), ya no la posición (`nth-child`), también en la vista de teléfono.
* **Filtrar y ordenar:** también por las columnas integradas (menú «⋯» del encabezado): Descripción y Unidad con «contiene»; Cantidad, Precio, Total y los costos con rango («desde / hasta», en la moneda que se ve). Funciona con «columnas virtuales» (`columnaFiltrable`, clave `@id`) que reutilizan `vista.ts`. Solo filtra u ordena una columna que se vea. No se guarda: es de la vista, y los totales incluyen todos los ítems.
* **Excel:** la hoja «Mi presupuesto» sigue la vista del proyecto: las columnas que se ven y en su orden (también las de costos, con subtotal y total vivos en las parciales y en Precio Total). Con la vista de siempre y sin columnas propias visibles no hay hoja. Lo que una fórmula o el Precio Total necesitan pero la vista oculta va en una columna **oculta marcada «(auxiliar)»**. Las fórmulas leen siempre columnas auxiliares ocultas con el valor exacto del APU (no el redondeado que se muestra), para calcular lo mismo que la aplicación. N° y Descripción se inmovilizan solo si abren la hoja. En otra moneda, los costos se recalculan con el mismo motor (`moneda_doc`). El B-1 y el B-2 no cambian.
* **Ancho y arrastre (pantallas anchas):** el borde derecho de cada encabezado cambia el ancho (doble clic o «Ancho automático» lo quita; con teclado, ← →) y el título se arrastra para cambiar la columna de lugar. El ancho de las integradas se guarda en `vista_columnas` (`ancho`, 40–600 px) y el de las propias en su `config.ancho` (60–600). Lógica: `vistaColumnas.ts` y `components/AjusteCabecera.tsx`. El contenido de una celda pone un mínimo: la columna no se angosta por debajo de él.
* **PDF «Mi presupuesto»** (`GET /proyectos/{id}/pdf/tabla`, `exportadores/pdf_tabla.py`, menú «Descargar»): las columnas visibles y en su orden, con subtotales y total de lo que calculó la aplicación; horizontal si no se elige orientación; si no caben, sigue en otra sección que repite N° y Descripción. No es el B-1 y no aplica los filtros ni el orden de filas de la pantalla.
* **Incidencia y Pareto** (`costos/incidencia.py`, grupo propio en el menú y atajo «Pareto»): incidencia del ítem en su módulo y en el proyecto, acumulado del más caro al más barato y clase ABC (A hasta el 80 %, B hasta el 95 %). Salen de los totales; un ítem sin total queda vacío. Van en la tabla, el Excel (como valores) y el PDF.
* **Menú «Columnas»:** «Elegir» (grupos plegables y buscador) y «Ordenar» (solo las visibles). En el teléfono sale desde abajo.
* **Vistas guardadas** (tabla `vista_guardada`, migración 0036, `services/vistas_guardadas.py`, `/vistas-columnas`): columnas visibles, orden y ancho con un nombre, por persona, para cualquier proyecto. Las propias se reconocen por su título; las que la vista no nombra quedan ocultas. No crea ni borra columnas (para eso, «Conjuntos»).
