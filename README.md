# KPI Claro

Asistente RAG para explicar una diferencia entre el reporte de pedidos brutos y el dashboard de ventas netas de una tienda ficticia. La conciliación usa tres pedidos de ejemplo. Cada ajuste incluye un extracto del diccionario de métricas.

## Ejecutar en local

Con Python 3.13 en PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app
```

Abre `http://127.0.0.1:8000`. La conciliación y los extractos están disponibles desde el primer arranque. Para habilitar la generación, configura `GEMINI_API_KEY` en el entorno del proceso antes de iniciar el servidor. `GEMINI_MODEL` permite cambiar el modelo predeterminado `gemini-3.8-flash` por otro disponible en tu cuenta con salida estructurada y configuración de razonamiento compatible.

También puedes usar Docker:

```powershell
docker build -t kpi-claro .
docker run --rm -p 127.0.0.1:8080:8080 --env GEMINI_API_KEY --env GEMINI_MODEL kpi-claro
```

## Pruebas y evaluación

```powershell
.\.venv\Scripts\python -m unittest discover -s tests -v
.\.venv\Scripts\python -m evaluation.run
.\.venv\Scripts\python -m evaluation.run --generate
```

La primera evaluación usa [12 preguntas con una pauta verificable](evaluation/questions.json). Los resultados describen el corpus de la demo.

| Prueba | Resultado |
| --- | ---: |
| Sección esperada entre los tres primeros resultados | 9 de 9 |
| Consultas sin respaldo para las que la búsqueda descartó todos los candidatos | 3 de 3 |
| Exactitud y abstenciones de Gemini sin documentos y con RAG | Pendiente de ejecución con credenciales |
| Respuestas de Gemini respaldadas por las citas | Pendiente de revisión de las respuestas reales |

Por ejemplo, para P-103 la primera fuente recuperada es [Devolución parcial](docs/kpis/devoluciones.md#devolución-parcial). El pedido bruto es S/ 300 y el reembolso es S/ 120. Por eso quedan S/ 180 en ventas netas.

`--generate` ejecuta las dos variantes con el mismo modelo y los mismos datos numéricos. Las respuestas quedan en `evaluation/results.local.json`, junto con campos para revisar exactitud y respaldo documental. Para las preguntas fuera del corpus, una abstención correcta cuenta como acierto. En las preguntas respondibles, contrasta las afirmaciones y los montos con la pauta. Revisa por separado si cada fuente citada contiene la regla que justifica la respuesta.

## Despliegue en AWS

CloudFormation prepara un nodo de Lightsail y un rol IAM de GitHub Actions. La pila acepta reutilizar el proveedor OIDC de GitHub si ya existe en la cuenta. Despliega desde una sesión AWS autenticada. El siguiente ejemplo reutiliza un proveedor existente.

```powershell
aws cloudformation deploy --region us-east-1 --stack-name kpi-claro --template-file infra/lightsail.yml --capabilities CAPABILITY_IAM --parameter-overrides GitHubRepository=iovargasjeff/kpi-claro ReuseGitHubOidcProvider=true
aws cloudformation describe-stacks --region us-east-1 --stack-name kpi-claro --query 'Stacks[0].Outputs' --output table
```

Si la cuenta carece del proveedor OIDC, usa `ReuseGitHubOidcProvider=false`. La confianza predeterminada usa `repo:PROPIETARIO/REPOSITORIO:ref:refs/heads/main`. Si el repositorio usa el formato de GitHub con IDs, proporciona el `GitHubOidcSubject` exacto con esa misma restricción de rama.

En GitHub Actions configura las variables `AWS_REGION`, `AWS_ROLE_ARN` y `LIGHTSAIL_SERVICE` con la región y los valores de la pila. Guarda la clave en el secreto `GEMINI_API_KEY`. Puedes definir `GEMINI_MODEL` como variable. Tras pasar CI, un cambio en `main` publica una imagen nueva y comprueba que `/health` devuelve el SHA esperado. La URL pública y las referencias de imagen quedan en el resumen del trabajo de despliegue.

Para revertir, ejecuta manualmente el flujo desde `main` con la referencia de la imagen anterior y el SHA completo de su commit. El flujo comprueba que la revisión elegida queda activa mediante la misma prueba HTTPS. El límite local de generación es de 8 consultas por minuto y 120 por día por proceso, para la demo de un nodo.
