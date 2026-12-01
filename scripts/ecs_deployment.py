#!/usr/bin/env python3
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


class DeploymentError(Exception):
    pass


def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise DeploymentError(f"Set {name} in the CodeBuild environment.")
    return value


def aws_json(*args: str) -> dict[str, Any]:
    result = subprocess.run(
        ["aws", *args, "--output", "json"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        detail = result.stderr.strip()
        command = " ".join(args[:2])
        raise DeploymentError(
            f"AWS CLI command '{command}' failed"
            + (f": {detail}" if detail else ".")
        )
    try:
        value = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise DeploymentError(f"AWS CLI returned invalid JSON for '{args[0]}'.") from exc
    if not isinstance(value, dict):
        raise DeploymentError(f"AWS CLI returned an unexpected response for '{args[0]}'.")
    return value


def describe_service(cluster: str, service_name: str) -> dict[str, Any]:
    response = aws_json(
        "ecs", "describe-services", "--cluster", cluster, "--services", service_name
    )
    services = response.get("services", [])
    failures = response.get("failures", [])
    if failures or len(services) != 1:
        reasons = ", ".join(
            str(item.get("reason", "unknown failure")) for item in failures
        )
        raise DeploymentError(
            f"Could not resolve ECS service '{service_name}' in cluster '{cluster}'"
            + (f": {reasons}" if reasons else ".")
        )
    return services[0]


def resolve_web_service(cluster: str) -> tuple[str, dict[str, Any]]:
    configured = os.environ.get("ECS_WEB_SERVICE", "").strip()
    if configured:
        return configured, describe_service(cluster, configured)

    target_group = required_env("ECS_WEB_TARGET_GROUP_NAME")
    listed = aws_json("ecs", "list-services", "--cluster", cluster)
    service_arns = listed.get("serviceArns", [])
    if not service_arns:
        raise DeploymentError(f"No ECS services were found in cluster '{cluster}'.")

    matches: list[tuple[str, dict[str, Any]]] = []
    for offset in range(0, len(service_arns), 10):
        response = aws_json(
            "ecs",
            "describe-services",
            "--cluster",
            cluster,
            "--services",
            *service_arns[offset : offset + 10],
        )
        if response.get("failures"):
            raise DeploymentError(
                "Could not inspect every ECS service while resolving the web service."
            )
        for service in response.get("services", []):
            attached_groups = {
                str(item.get("targetGroupArn", "")).rsplit("/", 2)[-2]
                for item in service.get("loadBalancers", [])
                if item.get("targetGroupArn")
            }
            if target_group in attached_groups:
                matches.append((str(service.get("serviceName", "")), service))

    if len(matches) != 1 or not matches[0][0]:
        if not matches:
            raise DeploymentError(
                f"No ECS service in '{cluster}' is attached to target group "
                f"'{target_group}'. Set ECS_WEB_SERVICE explicitly."
            )
        raise DeploymentError(
            f"Multiple ECS services use target group '{target_group}'. "
            "Set ECS_WEB_SERVICE explicitly."
        )
    return matches[0]


def describe_task_definition(service: dict[str, Any]) -> dict[str, Any]:
    task_definition_arn = str(service.get("taskDefinition", "")).strip()
    if not task_definition_arn:
        raise DeploymentError("The ECS service has no task definition configured.")
    response = aws_json(
        "ecs", "describe-task-definition", "--task-definition", task_definition_arn
    )
    task_definition = response.get("taskDefinition")
    if not isinstance(task_definition, dict):
        raise DeploymentError(
            f"Could not read ECS task definition '{task_definition_arn}'."
        )
    return task_definition


def resolve_container_name(
    task_definition: dict[str, Any],
    service: dict[str, Any],
    configured_name: str,
    role: str,
) -> str:
    containers = task_definition.get("containerDefinitions", [])
    if not isinstance(containers, list) or not containers:
        raise DeploymentError(f"The {role} task definition has no containers.")
    names = {
        str(container.get("name", "")): container
        for container in containers
        if container.get("name")
    }

    if configured_name:
        if configured_name not in names:
            raise DeploymentError(
                f"{role} container '{configured_name}' is not present in the service task definition."
            )
        return configured_name

    if role == "web":
        load_balancer_names = {
            str(item.get("containerName", ""))
            for item in service.get("loadBalancers", [])
            if item.get("containerName")
        }
        if len(load_balancer_names) == 1:
            name = next(iter(load_balancer_names))
            if name in names:
                return name
        if len(load_balancer_names) > 1:
            raise DeploymentError(
                "The web service has multiple load-balancer containers. "
                "Set ECS_WEB_CONTAINER explicitly."
            )

    essential_names = {
        name
        for name, container in names.items()
        if container.get("essential", True) is True
    }
    if len(essential_names) == 1:
        return next(iter(essential_names))
    variable = "ECS_WEB_CONTAINER" if role == "web" else "ECS_WORKER_CONTAINER"
    raise DeploymentError(
        f"Could not uniquely identify the {role} application container. "
        f"Set {variable} to a container name from its ECS task definition."
    )


def get_web_config() -> tuple[str, dict[str, Any], dict[str, Any], str]:
    cluster = required_env("ECS_CLUSTER")
    service_name, service = resolve_web_service(cluster)
    task_definition = describe_task_definition(service)
    container_name = resolve_container_name(
        task_definition,
        service,
        os.environ.get("ECS_WEB_CONTAINER", "").strip(),
        "web",
    )
    return service_name, service, task_definition, container_name


def write_json_atomically(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as temporary:
        json.dump(value, temporary, separators=(",", ":"))
        temporary.write("\n")
        temporary_path = Path(temporary.name)
    temporary_path.replace(path)


def generate_image_definitions() -> None:
    cluster = required_env("ECS_CLUSTER")
    image_uri = required_env("ECS_IMAGE_URI")
    source_dir = Path(required_env("CODEBUILD_SRC_DIR")).resolve()
    if not source_dir.is_dir():
        raise DeploymentError("CODEBUILD_SRC_DIR must point to an existing directory.")

    web_service_name, _, _, web_container_name = get_web_config()
    artifacts = [
        (
            source_dir / "imagedefinitions.json",
            web_container_name,
        )
    ]

    worker_service_name = os.environ.get("ECS_WORKER_SERVICE", "").strip()
    worker_artifact = source_dir / "imagedefinitions-worker.json"
    worker_artifact.unlink(missing_ok=True)
    if worker_service_name and worker_service_name != web_service_name:
        worker_service = describe_service(cluster, worker_service_name)
        worker_task_definition = describe_task_definition(worker_service)
        worker_container_name = resolve_container_name(
            worker_task_definition,
            worker_service,
            os.environ.get("ECS_WORKER_CONTAINER", "").strip(),
            "worker",
        )
        artifacts.append((worker_artifact, worker_container_name))

    for path, container_name in artifacts:
        definition = [{"name": container_name, "imageUri": image_uri}]
        write_json_atomically(path, definition)
        with path.open(encoding="utf-8") as generated:
            validated = json.load(generated)
        if (
            len(validated) != 1
            or validated[0].get("name") != container_name
            or validated[0].get("imageUri") != image_uri
        ):
            raise DeploymentError(f"Generated image definition '{path.name}' is invalid.")
        if path.parent != source_dir or not path.is_file():
            raise DeploymentError(
                f"Image definition '{path.name}' was not written to CODEBUILD_SRC_DIR."
            )

    print(f"Generated web image definition for ECS service '{web_service_name}'.")
    if len(artifacts) == 2:
        print(f"Generated worker image definition for ECS service '{worker_service_name}'.")
    else:
        print("No separate ECS worker service configured; worker artifact omitted.")


def validate_configuration() -> None:
    cluster = required_env("ECS_CLUSTER")
    timeout = os.environ.get("ECS_MIGRATION_TIMEOUT_SECONDS", "1800")
    if not timeout.isdecimal() or int(timeout) <= 0:
        raise DeploymentError("ECS_MIGRATION_TIMEOUT_SECONDS must be a positive integer.")

    web_service_name, _, _, web_container_name = get_web_config()
    print(
        f"Validated web service '{web_service_name}' and container '{web_container_name}'."
    )
    worker_service_name = os.environ.get("ECS_WORKER_SERVICE", "").strip()
    if worker_service_name and worker_service_name != web_service_name:
        worker_service = describe_service(cluster, worker_service_name)
        worker_task_definition = describe_task_definition(worker_service)
        worker_container_name = resolve_container_name(
            worker_task_definition,
            worker_service,
            os.environ.get("ECS_WORKER_CONTAINER", "").strip(),
            "worker",
        )
        print(
            f"Validated worker service '{worker_service_name}' and container "
            f"'{worker_container_name}'."
        )
    else:
        print("No separate ECS worker service configured.")


def migration_task_definition(
    task_definition: dict[str, Any], container_name: str, image_uri: str
) -> dict[str, Any]:
    definition = json.loads(json.dumps(task_definition))
    matching = [
        container
        for container in definition.get("containerDefinitions", [])
        if container.get("name") == container_name
    ]
    if len(matching) != 1:
        raise DeploymentError(
            f"Container '{container_name}' was not found exactly once in the task definition."
        )
    matching[0]["image"] = image_uri
    for key in (
        "taskDefinitionArn",
        "revision",
        "status",
        "requiresAttributes",
        "compatibilities",
        "registeredAt",
        "registeredBy",
        "deregisteredAt",
    ):
        definition.pop(key, None)
    return definition


def run_aws(*args: str) -> dict[str, Any]:
    return aws_json(*args)


def run_migration() -> None:
    cluster = required_env("ECS_CLUSTER")
    image_uri = required_env("ECS_IMAGE_URI")
    timeout = os.environ.get("ECS_MIGRATION_TIMEOUT_SECONDS", "1800")
    if not timeout.isdecimal() or int(timeout) <= 0:
        raise DeploymentError("ECS_MIGRATION_TIMEOUT_SECONDS must be a positive integer.")

    service_name, service, task_definition, container_name = get_web_config()
    print(
        f"Starting one migration task for '{service_name}' with the image built for this commit."
    )

    definition = migration_task_definition(task_definition, container_name, image_uri)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".json", delete=False
    ) as temporary:
        json.dump(definition, temporary, separators=(",", ":"))
        definition_path = Path(temporary.name)
    try:
        registration = aws_json(
            "ecs",
            "register-task-definition",
            "--cli-input-json",
            f"file://{definition_path}",
        )
    finally:
        definition_path.unlink(missing_ok=True)

    registered_definition = registration.get("taskDefinition", {})
    registered_arn = registered_definition.get("taskDefinitionArn")
    if not registered_arn:
        raise DeploymentError("ECS did not return a migration task-definition ARN.")

    overrides = {
        "containerOverrides": [
            {
                "name": container_name,
                "command": ["python", "manage.py", "migrate", "--noinput"],
            }
        ]
    }
    build_id = os.environ.get("CODEBUILD_BUILD_ID", "local")
    started_by = "migration-" + re.sub(r"[^A-Za-z0-9_-]", "-", build_id)[-24:]
    run_args = [
        "ecs",
        "run-task",
        "--cluster",
        cluster,
        "--task-definition",
        str(registered_arn),
        "--count",
        "1",
        "--started-by",
        started_by,
        "--overrides",
        json.dumps(overrides, separators=(",", ":")),
    ]

    network_configuration = service.get("networkConfiguration")
    if network_configuration:
        run_args.extend(
            ["--network-configuration", json.dumps(network_configuration, separators=(",", ":"))]
        )
    capacity_provider_strategy = service.get("capacityProviderStrategy") or []
    if capacity_provider_strategy:
        run_args.extend(
            [
                "--capacity-provider-strategy",
                json.dumps(capacity_provider_strategy, separators=(",", ":")),
            ]
        )
    elif service.get("launchType"):
        run_args.extend(["--launch-type", str(service["launchType"])])

    run_response = run_aws(*run_args)
    tasks = run_response.get("tasks", [])
    failures = run_response.get("failures", [])
    if failures or len(tasks) != 1:
        reasons = ", ".join(str(item.get("reason", "unknown")) for item in failures)
        raise DeploymentError(
            "ECS could not start exactly one migration task"
            + (f": {reasons}" if reasons else ".")
        )
    task_arn = tasks[0].get("taskArn")
    if not task_arn:
        raise DeploymentError("ECS started a migration task without returning its ARN.")

    deadline = time.monotonic() + int(timeout)
    print(f"Waiting for migration task {task_arn} to stop.")

    while True:
        response = run_aws(
            "ecs", "describe-tasks", "--cluster", cluster, "--tasks", str(task_arn)
        )
        described_tasks = response.get("tasks", [])
        if len(described_tasks) != 1:
            raise DeploymentError(f"Could not inspect migration task '{task_arn}'.")
        task = described_tasks[0]
        if task.get("lastStatus") == "STOPPED":
            break
        if time.monotonic() >= deadline:
            try:
                run_aws(
                    "ecs",
                    "stop-task",
                    "--cluster",
                    cluster,
                    "--task",
                    str(task_arn),
                    "--reason",
                    "Migration task timed out",
                )
            except DeploymentError as exc:
                print(f"WARNING: Could not stop timed-out migration task: {exc}", file=sys.stderr)
            raise DeploymentError(
                f"Migration task exceeded {int(timeout)} seconds and was stopped."
            )
        time.sleep(min(10, max(1, deadline - time.monotonic())))

    containers = [
        item
        for item in task.get("containers", [])
        if item.get("name") == container_name
    ]
    if len(containers) != 1 or containers[0].get("exitCode") != 0:
        container = containers[0] if containers else {}
        detail = container.get("reason") or task.get("stoppedReason") or "unknown reason"
        exit_code = container.get("exitCode", "unknown")
        raise DeploymentError(
            f"Migration task failed (container exit code: {exit_code}; {detail})."
        )
    print("Database migrations completed successfully.")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("validate", "images", "migrate"))
    args = parser.parse_args()
    try:
        if args.action == "validate":
            validate_configuration()
        elif args.action == "images":
            generate_image_definitions()
        else:
            run_migration()
    except DeploymentError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
