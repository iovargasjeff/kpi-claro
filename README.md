# KPI Claro

Aplicación RAG en español para investigar la puntualidad de entregas y su relación con las calificaciones en el conjunto público de Olist. Compara meses, calcula cuánto aportó cada estado al cambio nacional y muestra los tiempos de preparación y tránsito. El asistente usa el resultado de SQLite y un extracto de la metodología como evidencia.

[Demo de KPI Claro](https://kpi-claro.7p4s9m95v5pym.us-east-2.cs.amazonlightsail.com/) · [Despliegues de GitHub Actions](https://github.com/iovargasjeff/kpi-claro/actions/workflows/ci-cd.yml)

## Caso de investigación

Entre febrero y marzo de 2018, los pedidos tardíos pasaron de 926 a 1 328 en Brasil. Minas Gerais aportó 109 retrasos adicionales y São Paulo 87. Río de Janeiro tuvo una tasa del 34,5 % en marzo y pasó de 299 a 298 atrasos. Entre los pedidos de marzo con calificación, el 67,7 % de los tardíos recibió una o dos estrellas frente al 10,5 % de los puntuales. La comparación describe una asociación.

## Datos y reproducción

El conjunto público de Olist contiene alrededor de 100 000 pedidos históricos anonimizados de Brasil. Se usan las tablas de pedidos, clientes y reseñas. La selección incluye pedidos entregados con fechas prometida y real y meses de compra con al menos 1 000 pedidos elegibles en Brasil. El [diccionario](docs/logistica/) documenta los denominadores, los cortes de fecha y las reglas de cada indicador.

```powershell
python data/build_olist.py
# También acepta el archivo original descargado de Kaggle.
python data/build_olist.py --archive ruta-al-archivo.zip
```

El script publica [911 filas agregadas](data/olist-monthly.json) de 19 meses con la huella SHA-256 del ZIP procesado. El archivo agregado contiene conteos y medianas por mes, destino y puntualidad. El contenedor arranca usando ese archivo, sin descargar datos en producción. Los datos y las agregaciones se atribuyen a Olist y se distribuyen bajo CC BY-NC-SA 4.0. [Dataset de Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) · [Licencia de los datos](https://creativecommons.org/licenses/by-nc-sa/4.0/)

## Ejecutar en local

Con Python 3.13 en PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app
```

Abre `http://127.0.0.1:8000`. El panel y los extractos están disponibles desde el primer arranque. Para habilitar la generación RAG, configura `GEMINI_API_KEY` en el entorno del proceso antes de iniciar el servidor. `GEMINI_MODEL` permite cambiar el modelo predeterminado `gemini-3.8-flash` por otro disponible en tu cuenta con salida estructurada y configuración de razonamiento compatible. Puedes abrir el caso ficticio original en `/caso-original`.

También puedes usar Docker:

```powershell
docker build -t kpi-claro .
docker run --rm -p 127.0.0.1:8080:8080 --env GEMINI_API_KEY --env GEMINI_MODEL kpi-claro
```

## Pruebas y evaluación

```powershell
.\.venv\Scripts\python -m unittest discover -s tests -v
.\.venv\Scripts\python -m evaluation.olist
.\.venv\Scripts\python -m evaluation.olist --generate
```

La evaluación de Olist usa [12 preguntas con una pauta verificable](evaluation/olist-questions.json).

| Prueba | Resultado |
| --- | ---: |
| Consultas respondibles con evidencia esperada | 9 de 9 |
| Consultas sin respaldo con abstención esperada | 3 de 3 |
| Exactitud y abstenciones de Gemini sin documentos y con RAG | Pendiente de ejecución con credenciales |
| Respuestas de Gemini respaldadas por las citas | Pendiente de revisión de las respuestas reales |

`--generate` compara las dos variantes con el mismo modelo, las mismas preguntas y los mismos filtros. La variante RAG recibe la evidencia calculada y las definiciones. Las respuestas quedan en `evaluation/results.local.json`, junto con campos para revisar exactitud y respaldo documental. Una abstención correcta cuenta como acierto en preguntas fuera del corpus.

Con `GEMINI_API_KEY` configurada en GitHub, también puedes ejecutar el flujo manualmente con la opción `evaluate` y descargar el artefacto `evaluacion-gemini` desde el resultado de GitHub Actions.

## Despliegue en AWS

El servicio ya tiene configurado en AWS el proveedor OIDC de GitHub y un rol IAM con acceso temporal para este repositorio y la rama `main`. En GitHub Actions están configuradas `AWS_REGION`, `AWS_ROLE_ARN` y `LIGHTSAIL_SERVICE`. El ARN incluye el ID de la cuenta y el nombre del rol. El workflow usa ese rol para autenticarse sin claves de acceso permanentes.

Para aprovisionar una cuenta nueva, ejecuta el script con AWS CLI y GitHub CLI autenticados. CloudFormation prepara el nodo y el rol IAM, y el script guarda las tres variables en el repositorio.

```powershell
pwsh -File infra/bootstrap.ps1 -Region us-east-2
gh workflow run ci-cd.yml --ref main
```

Después de CI, los cambios en `main` publican una imagen y comprueban por HTTPS que `/health` devuelve el SHA esperado y que el panel devuelve la diferencia inicial de 402 pedidos tardíos. La URL y las referencias de imagen quedan en el resumen de GitHub Actions. Para producción, `GEMINI_API_KEY` es un secreto de GitHub Actions para habilitar Gemini. El despliegue de AWS usa OIDC de forma independiente.

Para revertir, ejecuta manualmente el flujo desde `main` con la referencia de la imagen anterior y el SHA completo de su commit. El flujo comprueba que la revisión elegida queda activa mediante la misma prueba HTTPS. El límite local de generación es de 8 consultas por minuto y 120 por día por proceso, para la demo de un nodo.
