# KPI Claro · Plan de desarrollo con datos de Olist

## Objetivo

Investigar cambios en el desempeño de entregas de un comercio electrónico real. El analista compara meses, identifica qué estados aportaron al cambio, revisa la brecha entre preparación y tránsito y comprueba su relación con las calificaciones. El asistente RAG explica el resultado con evidencia del dataset y del diccionario de métricas.

## Caso de la demo

La vista inicial compara febrero y marzo de 2018. En todo Brasil, los retrasos aumentaron de 926 a 1 328. Minas Gerais aportó 109 retrasos adicionales y São Paulo 87. Río de Janeiro tuvo una tasa de 34,5 % en marzo y su cantidad de atrasos bajó de 299 a 298. Se puede cambiar el mes o seleccionar un estado para investigar sus indicadores.

El traslado desde la entrega al transportista hasta la entrega al cliente presenta la mayor brecha de medianas en el caso nacional de marzo. Entre pedidos con calificación, el 67,7 % de los tardíos recibió una o dos estrellas frente al 10,5 % de los puntuales. El análisis muestra asociaciones observadas. [Dataset oficial de Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)

## Implementación y evaluación

- [x] Vincular las tablas de pedidos, clientes y reseñas. Publicar un script reproducible, la atribución y la huella del archivo original. Cargar solo agregados en el contenedor.
- [x] Calcular indicadores por mes de compra con SQLite. Validar que los aportes por estado sumen el cambio nacional y que cada indicador use su denominador.
- [x] Crear un panel con filtros interactivos, evolución mensual, aportes por estado, tiempos por etapa y calificaciones.
- [x] Recuperar los indicadores de cada consulta junto a sus definiciones. Validar citas y abstenerse ante preguntas sin respaldo. Con Gemini configurado, enviar los fragmentos y filtros al modelo. El asistente puede mostrar los cálculos directamente mientras se configura la clave.
- [x] Preparar 12 consultas con respuestas esperadas y ejecutar las pruebas sin credenciales en GitHub Actions.
- [ ] Ejecutar la comparación con Gemini real, con y sin evidencia recuperada. Registrar exactitud, abstenciones y respaldo de las citas.

## Repositorio y despliegue

- [x] Mantener público el [repositorio GitHub](https://github.com/iovargasjeff/kpi-claro) y documentar el dataset, las consultas y la ejecución local. Conservar el caso anterior en `/caso-original`.
- [x] Reutilizar Lightsail Nano en `us-east-2` y el rol IAM con OIDC para `main`. Guardar la región, el ARN del rol y el nombre del servicio en las variables de GitHub.
- [x] Configurar el flujo que construye la imagen por commit, ejecuta las pruebas, despliega y verifica la revisión y el cálculo en el endpoint público.
- [ ] Activar la generación con `GEMINI_API_KEY` en GitHub Actions y verificar una respuesta generada de extremo a extremo.
- [ ] Invitar a integrantes y agregar la licencia acordada para el código del equipo. Los datos de Olist tienen licencia CC BY-NC-SA 4.0.

## Criterios de entrega

El panel permite explorar casos con datos reales y reproducir las cifras desde el dataset público. El asistente vincula sus afirmaciones con resultados y definiciones concretos. Un cambio en `main` pasa las pruebas y activa el despliegue automatizado en AWS. La evaluación documenta el resultado de cada variante, incluida la diferencia entre calcular y generar una explicación.
