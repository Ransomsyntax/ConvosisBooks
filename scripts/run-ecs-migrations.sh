#!/usr/bin/env bash
set -Eeuo pipefail

: "${ECS_CLUSTER:=cnvs-cluster}"
: "${ECS_WEB_SERVICE:?Set ECS_WEB_SERVICE to the ECS web service name.}"
: "${ECS_WEB_CONTAINER:=web}"
: "${ECS_IMAGE_URI:?Set ECS_IMAGE_URI to the image built for this deployment.}"
: "${ECS_MIGRATION_TIMEOUT_SECONDS:=1800}"

if ! [[ "$ECS_MIGRATION_TIMEOUT_SECONDS" =~ ^[1-9][0-9]*$ ]]; then
  echo "ECS_MIGRATION_TIMEOUT_SECONDS must be a positive integer." >&2
  exit 2
fi

if ! command -v jq >/dev/null 2>&1; then
  echo "jq is required to create the one-off migration task definition." >&2
  exit 2
fi

service_json=$(aws ecs describe-services \
  --cluster "$ECS_CLUSTER" \
  --services "$ECS_WEB_SERVICE" \
  --output json)

if [[ $(jq '.services | length' <<<"$service_json") -ne 1 ]] || \
   [[ $(jq '.failures | length' <<<"$service_json") -ne 0 ]]; then
  echo "Could not resolve ECS service '$ECS_WEB_SERVICE' in '$ECS_CLUSTER'." >&2
  jq '.failures' <<<"$service_json" >&2
  exit 1
fi

base_task_definition=$(jq -r '.services[0].taskDefinition' <<<"$service_json")
task_definition_json=$(aws ecs describe-task-definition \
  --task-definition "$base_task_definition" \
  --query taskDefinition \
  --output json)

if ! jq -e --arg container "$ECS_WEB_CONTAINER" \
  '[.containerDefinitions[] | select(.name == $container)] | length == 1' \
  >/dev/null <<<"$task_definition_json"; then
  echo "Container '$ECS_WEB_CONTAINER' was not found exactly once in '$base_task_definition'." >&2
  exit 1
fi

migration_task_definition=$(jq -c \
  --arg container "$ECS_WEB_CONTAINER" \
  --arg image "$ECS_IMAGE_URI" '
    .containerDefinitions |= map(
      if .name == $container then .image = $image else . end
    )
    | del(
        .taskDefinitionArn,
        .revision,
        .status,
        .requiresAttributes,
        .compatibilities,
        .registeredAt,
        .registeredBy
      )
  ' <<<"$task_definition_json")

migration_task_definition_arn=$(aws ecs register-task-definition \
  --cli-input-json "$migration_task_definition" \
  --query 'taskDefinition.taskDefinitionArn' \
  --output text)

overrides=$(jq -cn --arg container "$ECS_WEB_CONTAINER" '{
  containerOverrides: [{
    name: $container,
    command: ["python", "manage.py", "migrate_locked", "--noinput"]
  }]
}')

run_task_args=(
  --cluster "$ECS_CLUSTER"
  --task-definition "$migration_task_definition_arn"
  --count 1
  --started-by "migration-${CODEBUILD_BUILD_NUMBER:-$(date +%s)}"
  --overrides "$overrides"
  --output json
)

network_mode=$(jq -r '.networkMode // "bridge"' <<<"$task_definition_json")
if [[ "$network_mode" == "awsvpc" ]]; then
  network_configuration=$(jq -c \
    '.services[0].networkConfiguration.awsvpcConfiguration // empty' \
    <<<"$service_json")
  if [[ -z "$network_configuration" ]]; then
    echo "The service has no awsvpc network configuration for the migration task." >&2
    exit 1
  fi
  run_task_args+=(--network-configuration "$network_configuration")
fi

capacity_provider_strategy=$(jq -c \
  '.services[0].capacityProviderStrategy // []' <<<"$service_json")
if [[ "$capacity_provider_strategy" != "[]" ]]; then
  run_task_args+=(--capacity-provider-strategy "$capacity_provider_strategy")
else
  launch_type=$(jq -r '.services[0].launchType // empty' <<<"$service_json")
  if [[ -n "$launch_type" ]]; then
    run_task_args+=(--launch-type "$launch_type")
  fi
fi

run_task_response=$(aws ecs run-task "${run_task_args[@]}")
if [[ $(jq '.failures | length' <<<"$run_task_response") -ne 0 ]] || \
   [[ $(jq '.tasks | length' <<<"$run_task_response") -ne 1 ]]; then
  echo "ECS could not start the one-off migration task." >&2
  jq '{failures, tasks}' <<<"$run_task_response" >&2
  exit 1
fi

task_arn=$(jq -r '.tasks[0].taskArn' <<<"$run_task_response")
echo "Waiting for migration task $task_arn"
deadline=$((SECONDS + ECS_MIGRATION_TIMEOUT_SECONDS))

while true; do
  task_status=$(aws ecs describe-tasks \
    --cluster "$ECS_CLUSTER" \
    --tasks "$task_arn" \
    --query 'tasks[0].lastStatus' \
    --output text)

  if [[ "$task_status" == "STOPPED" ]]; then
    break
  fi

  if (( SECONDS >= deadline )); then
    echo "Migration task exceeded ${ECS_MIGRATION_TIMEOUT_SECONDS}s; stopping it." >&2
    if ! aws ecs stop-task \
      --cluster "$ECS_CLUSTER" \
      --task "$task_arn" \
      --reason "Migration task timed out" >/dev/null; then
      echo "Failed to stop timed-out migration task $task_arn." >&2
    fi
    exit 1
  fi

  sleep 10
done

task_json=$(aws ecs describe-tasks \
  --cluster "$ECS_CLUSTER" \
  --tasks "$task_arn" \
  --output json)
exit_code=$(jq -r --arg container "$ECS_WEB_CONTAINER" \
  '.tasks[0].containers[] | select(.name == $container) | .exitCode // empty' \
  <<<"$task_json")
if [[ "$exit_code" != "0" ]]; then
  echo "Migration task failed (exit code: ${exit_code:-unknown})." >&2
  jq '.tasks[0] | {stopCode, stoppedReason, containers: [.containers[] | {name, exitCode, reason}]}' \
    <<<"$task_json" >&2
  exit 1
fi

echo "Database migrations completed successfully."
