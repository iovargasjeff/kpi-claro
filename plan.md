# KPI Claro · Plan de desarrollo

## Objetivo

Construir una aplicación RAG en español para investigar discrepancias entre reportes de una tienda ficticia. La demo abre con una diferencia de **S/ 660** entre el reporte de pedidos y el dashboard de ventas netas. El usuario reconstruye la diferencia con los pedidos de ejemplo y consulta las políticas que explican cada ajuste. El código estará en un repositorio público de GitHub y la demo se desplegará automáticamente en AWS.

## Caso de la demo · ¿Dónde quedaron S/ 660?

La pantalla compara **S/ 1 500 en pedidos brutos** con **S/ 840 en ventas netas** para el mismo período. Todos los importes del caso se expresan sin IGV. Al pulsar **Investigar diferencia**, el usuario ve tres pedidos y puede abrir el extracto de la política que explica cada ajuste.

| Pedido | Importe bruto | Ajuste aplicado | Importe neto |
| --- | ---: | --- | ---: |
| P-101 | S/ 720 | S/ 60 de descuento | S/ 660 |
| P-102 | S/ 480 | S/ 480 de devolución total | S/ 0 |
| P-103 | S/ 300 | S/ 120 de devolución parcial | S/ 180 |
| **Total** | **S/ 1 500** | **S/ 660 de ajustes** | **S/ 840** |

La app calcula estos importes en Python a partir de un archivo JSON con los tres pedidos. El RAG recupera las reglas de ventas netas y devoluciones y las usa para explicar por qué cada ajuste se aplica. El usuario puede preguntar «¿Por qué P-103 todavía aporta a ventas netas?» y abrir la regla de devoluciones parciales. Ante «¿Cuál fue el presupuesto publicitario de abril?», la app indica que el corpus carece de ese dato.

## Alcance y arquitectura

| Componente | Decisión |
| --- | --- |
| Corpus | Seis documentos Markdown propios sobre ventas netas, margen bruto, ticket promedio, devoluciones, pedidos válidos y cierre. Cada métrica tendrá fórmula, exclusiones y ejemplo. |
| Recuperación | Python y scikit-learn. Indexar por sección al iniciar la aplicación y ordenar fragmentos con TF‑IDF y similitud coseno. Recuperar hasta tres secciones y calibrar el umbral con las preguntas de prueba. |
| Cálculo | Tres pedidos versionados en `data/caso-cierre.json`. Calcular totales y ajustes en Python con importes en céntimos. Mostrar los montos calculados desde el servidor. |
| Generación | API de Gemini desde el servidor, con el modelo configurable. Enviar la pregunta, los extractos recuperados y el detalle calculado del caso cuando corresponda. Validar los identificadores de cita y devolver un mensaje de evidencia insuficiente cuando corresponda. |
| Interfaz | FastAPI y una página HTML con el comparativo de reportes, un botón para investigar, la tabla de pedidos y el panel de preguntas y fuentes. Exponer `GET /`, `POST /api/ask` y `GET /health`. |
| Publicación | Repositorio público `kpi-claro`, un contenedor Docker Linux y una URL pública HTTPS en Amazon Lightsail Container Service. |

## Fases de trabajo

### 1. Crear el repositorio público

- [ ] Elegir la cuenta u organización de GitHub, crear `kpi-claro` con visibilidad pública e invitar a los integrantes.
- [ ] Inicializar `main` con `README.md`, `.gitignore`, `.env.example` con valores de ejemplo y la licencia acordada por el equipo. Documentar el objetivo y el arranque local.
- [ ] Organizar el trabajo en ramas y pull requests. Reservar `app/` para la aplicación, `docs/kpis/` para el corpus, `tests/` para la evaluación y `.github/workflows/` para la automatización.

### 2. Desarrollar la aplicación

- [ ] Escribir el corpus y el archivo de pedidos. Definir qué regla documentada respalda cada ajuste y fijar los resultados esperados antes de ajustar la búsqueda. Dar a cada sección un identificador estable y enlazable.
- [ ] Implementar la conciliación del caso y el flujo **Investigar diferencia**. Mostrar el detalle calculado al abrir la investigación y usar el RAG para explicar las reglas que lo sustentan.
- [ ] Implementar la recuperación y después integrar Gemini. Validar las referencias en el servidor y manejar los casos de contexto insuficiente, tiempo de espera y cuota agotada.
- [ ] Implementar la página y contenerizarla. Limitar el tamaño de las preguntas y la frecuencia de solicitudes para la demo pública.

### 3. Evaluar el resultado

- [ ] Preparar 12 consultas. Incluir seis directas, tres reformuladas y tres sin respaldo documental. Registrar cuántas de las nueve consultas con respuesta recuperan la sección esperada entre los tres primeros resultados.
- [ ] Verificar que pedidos y ajustes cuadren con los dos reportes, incluidos los casos de devolución total y parcial. Comprobar que cada ajuste abre su fuente y que las explicaciones coinciden con los importes calculados.
- [ ] Verificar que las citas sostengan las respuestas y que los tres casos sin respaldo se abstengan. Ejecutar las pruebas en GitHub Actions con el generador simulado y probar manualmente al menos una respuesta con Gemini real.
- [ ] Comparar Gemini con y sin documentos sobre las mismas 12 consultas. Dar a ambas variantes el mismo detalle calculado del caso y la misma pauta de evaluación. Permitir que la variante sin documentos responda con su conocimiento general y registrar si acierta las reglas de esta tienda o hace suposiciones. Medir exactitud y abstenciones en ambas variantes y comprobar si las citas del RAG respaldan lo afirmado. Publicar la tabla de resultados y un ejemplo representativo en el README.

### 4. Automatizar el despliegue en AWS

- [ ] Crear un servicio de contenedores en Lightsail con un nodo. Empezar con Nano y comprobar el consumo de memoria al cargar el índice. Configurar el endpoint público HTTPS de Lightsail y usar `/health` como comprobación de disponibilidad. Nano figura desde 7 USD al mes por nodo. Confirmar el precio en AWS al aprovisionar. [Precios de Lightsail](https://aws.amazon.com/lightsail/pricing/) · [Despliegues de contenedores en Lightsail](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-container-services-deployments.html)
- [ ] Configurar un rol IAM de despliegue para GitHub Actions mediante OIDC, limitado al repositorio y a `main`. Guardar `GEMINI_API_KEY` en los secretos de GitHub Actions e inyectarla como variable de entorno del contenedor durante el despliegue. Restringir el acceso a la configuración de Lightsail y evitar registrar los valores del despliegue. [OIDC de GitHub Actions en AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
- [ ] Tras superar las pruebas en `main`, construir la imagen con una etiqueta basada en el SHA del commit, subirla con AWS CLI y `lightsailctl`, y crear una revisión de despliegue. Esperar a que la revisión quede activa y comprobar `GET /health` desde su URL pública. Conservar la referencia del último despliegue funcional para revertir si hace falta. [Gestión de contenedores en Lightsail](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-container-services.html) · [Comando de despliegue de AWS CLI](https://docs.aws.amazon.com/cli/latest/reference/lightsail/create-container-service-deployment.html)
- [ ] Verificar desde una ventana privada el repositorio y la demo. Añadir al README la URL pública, el enlace a una ejecución exitosa del despliegue y el resultado de la evaluación.

## Criterios de cierre

- El repositorio es público e incluye instrucciones para ejecutar la app en local.
- La demo abre por HTTPS, permite reconstruir la diferencia de S/ 660, enlaza las reglas que respaldan los ajustes y se abstiene ante una consulta sin evidencia.
- Un cambio integrado en `main` supera las pruebas y llega automáticamente a la demo pública, con evidencia en GitHub Actions.
