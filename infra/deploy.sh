#!/usr/bin/env bash
set -euo pipefail

: "${SERVICE:?Configura LIGHTSAIL_SERVICE}"
: "${GITHUB_SHA:?Falta el SHA del commit}"
export AWS_PAGER=""

if [[ -n "${ROLLBACK_IMAGE:-}" || -n "${ROLLBACK_REVISION:-}" ]]; then
    if [[ ! ${ROLLBACK_IMAGE:-} =~ ^:[a-z0-9-]+\.[a-z0-9-]+\.[0-9]+$ || ! ${ROLLBACK_REVISION:-} =~ ^[0-9a-f]{40}$ ]]; then
        echo 'La reversión necesita una referencia de imagen de Lightsail y su SHA completo.' >&2
        exit 1
    fi
    image=$ROLLBACK_IMAGE
    revision=$ROLLBACK_REVISION
else
    revision=$GITHUB_SHA
    label="git-$revision"
    docker build --platform linux/amd64 --provenance=false -t "kpi-claro:$revision" .
    aws lightsail push-container-image --service-name "$SERVICE" --label "$label" --image "kpi-claro:$revision"
    image=$(aws lightsail get-container-images --service-name "$SERVICE" --output json |
        jq -er --arg prefix ":$SERVICE.$label." '[.containerImages[] | select(.image | startswith($prefix))] | max_by(.createdAt) | .image')
fi

previous=$(aws lightsail get-container-services --service-name "$SERVICE" --query 'containerServices[0].currentDeployment.containers.app.image' --output text)
payload=$(mktemp)
trap 'rm -f -- "$payload"' EXIT
export DEPLOY_IMAGE="$image" APP_REVISION="$revision"

jq -n '{serviceName: env.SERVICE, containers: {app: {
    image: env.DEPLOY_IMAGE,
    ports: {"8080": "HTTP"},
    environment: {
        APP_REVISION: env.APP_REVISION,
        GEMINI_API_KEY: (env.GEMINI_API_KEY // ""),
        GEMINI_MODEL: (env.GEMINI_MODEL // ""),
        SOURCE_BASE_URL: ("https://github.com/" + env.GITHUB_REPOSITORY + "/blob/" + env.APP_REVISION)
    }
}}, publicEndpoint: {containerName: "app", containerPort: 8080,
    healthCheck: {path: "/health", successCodes: "200", healthyThreshold: 2}}}' > "$payload"

url=$(aws lightsail create-container-service-deployment --cli-input-json "file://$payload" --query 'containerService.url' --output text)
printf 'Imagen publicada: `%s`\nImagen activa anterior: `%s`\n' "$image" "$previous" >> "$GITHUB_STEP_SUMMARY"

for _ in {1..60}; do
    active=$(aws lightsail get-container-services --service-name "$SERVICE" --query 'containerServices[0].currentDeployment.containers.app.image' --output text)
    if [[ $active == "$image" ]] && curl --fail --silent --max-time 8 "${url%/}/health" | jq -e --arg revision "$revision" '.status == "ok" and .revision == $revision' > /dev/null; then
        if [[ -z ${ROLLBACK_IMAGE:-} ]]; then
            curl --fail --silent --max-time 8 "${url%/}/api/logistics" | jq -e '.current.late - .baseline.late == 402' > /dev/null
        fi
        printf '\nDemo verificada: %s\nRevisión: `%s`\n' "$url" "$revision" >> "$GITHUB_STEP_SUMMARY"
        exit 0
    fi
    sleep 10
done
echo 'La revisión esperada no respondió en el endpoint público.' >&2
exit 1
