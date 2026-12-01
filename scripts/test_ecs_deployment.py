import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import ecs_deployment


class EcsDeploymentTests(unittest.TestCase):
    @patch.dict(os.environ, {"ECS_WEB_SERVICE": "", "ECS_WEB_TARGET_GROUP_NAME": "web-tg"})
    @patch("scripts.ecs_deployment.aws_json")
    def test_discovers_web_service_by_target_group(self, aws_json):
        aws_json.side_effect = [
            {"serviceArns": ["service-arn"]},
            {
                "services": [
                    {
                        "serviceName": "web-service",
                        "loadBalancers": [
                            {
                                "targetGroupArn": (
                                    "arn:aws:elasticloadbalancing:region:account:"
                                    "targetgroup/web-tg/target-group-id"
                                )
                            }
                        ],
                    }
                ]
            },
        ]

        name, service = ecs_deployment.resolve_web_service("cluster")

        self.assertEqual(name, "web-service")
        self.assertEqual(service["serviceName"], "web-service")

    def test_resolves_web_container_from_load_balancer(self):
        task_definition = {
            "containerDefinitions": [
                {"name": "otel-sidecar", "essential": True},
                {"name": "django-app", "essential": True},
            ]
        }
        service = {
            "loadBalancers": [{"containerName": "django-app"}],
        }

        self.assertEqual(
            ecs_deployment.resolve_container_name(task_definition, service, "", "web"),
            "django-app",
        )

    def test_requires_explicit_name_when_worker_has_multiple_essential_containers(self):
        task_definition = {
            "containerDefinitions": [
                {"name": "celery", "essential": True},
                {"name": "log-router", "essential": True},
            ]
        }

        with self.assertRaisesRegex(ecs_deployment.DeploymentError, "ECS_WORKER_CONTAINER"):
            ecs_deployment.resolve_container_name(task_definition, {}, "", "worker")

    def test_migration_definition_uses_deployment_image_without_response_metadata(self):
        task_definition = {
            "taskDefinitionArn": "arn:aws:ecs:region:account:task-definition/web:4",
            "revision": 4,
            "status": "ACTIVE",
            "containerDefinitions": [
                {"name": "web-app", "image": "old-image"},
                {"name": "sidecar", "image": "sidecar-image"},
            ],
        }

        updated = ecs_deployment.migration_task_definition(
            task_definition, "web-app", "new-image"
        )

        self.assertNotIn("taskDefinitionArn", updated)
        self.assertEqual(updated["containerDefinitions"][0]["image"], "new-image")
        self.assertEqual(
            updated["containerDefinitions"][1]["image"], "sidecar-image"
        )
        self.assertEqual(task_definition["containerDefinitions"][0]["image"], "old-image")

    @patch.dict(
        os.environ,
        {
            "ECS_CLUSTER": "cluster",
            "ECS_IMAGE_URI": "registry/image:commit",
            "ECS_MIGRATION_TIMEOUT_SECONDS": "10",
            "CODEBUILD_BUILD_ID": "pipeline:build-17",
        },
        clear=False,
    )
    @patch("scripts.ecs_deployment.get_web_config")
    @patch("scripts.ecs_deployment.aws_json")
    def test_runs_one_migration_task_and_waits_for_success(
        self, aws_json, get_web_config
    ):
        get_web_config.return_value = (
            "web-service",
            {
                "launchType": "FARGATE",
                "networkConfiguration": {
                    "awsvpcConfiguration": {
                        "subnets": ["subnet-1"],
                        "securityGroups": ["sg-1"],
                        "assignPublicIp": "DISABLED",
                    }
                },
            },
            {
                "containerDefinitions": [
                    {"name": "django", "image": "old-image"},
                ]
            },
            "django",
        )
        aws_json.side_effect = [
            {"taskDefinition": {"taskDefinitionArn": "task-definition:2"}},
            {"tasks": [{"taskArn": "task-arn"}]},
            {
                "tasks": [
                    {
                        "taskArn": "task-arn",
                        "lastStatus": "STOPPED",
                        "containers": [{"name": "django", "exitCode": 0}],
                    }
                ]
            },
        ]

        ecs_deployment.run_migration()

        run_task_call = aws_json.call_args_list[1].args
        self.assertIn("--count", run_task_call)
        self.assertEqual(run_task_call[run_task_call.index("--count") + 1], "1")
        overrides = json.loads(
            run_task_call[run_task_call.index("--overrides") + 1]
        )
        self.assertEqual(
            overrides["containerOverrides"][0]["command"],
            ["python", "manage.py", "migrate", "--noinput"],
        )
        self.assertEqual(aws_json.call_count, 3)

    @patch.dict(
        os.environ,
        {
            "ECS_CLUSTER": "cluster",
            "ECS_IMAGE_URI": "registry/image:commit",
            "ECS_MIGRATION_TIMEOUT_SECONDS": "10",
        },
        clear=False,
    )
    @patch("scripts.ecs_deployment.get_web_config")
    @patch("scripts.ecs_deployment.aws_json")
    def test_fails_build_when_migration_container_exits_nonzero(
        self, aws_json, get_web_config
    ):
        get_web_config.return_value = (
            "web-service",
            {"launchType": "FARGATE"},
            {"containerDefinitions": [{"name": "django", "image": "old-image"}]},
            "django",
        )
        aws_json.side_effect = [
            {"taskDefinition": {"taskDefinitionArn": "task-definition:2"}},
            {"tasks": [{"taskArn": "task-arn"}]},
            {
                "tasks": [
                    {
                        "taskArn": "task-arn",
                        "lastStatus": "STOPPED",
                        "stoppedReason": "Essential container exited",
                        "containers": [{"name": "django", "exitCode": 1}],
                    }
                ]
            },
        ]

        with self.assertRaisesRegex(ecs_deployment.DeploymentError, "exit code: 1"):
            ecs_deployment.run_migration()

        self.assertEqual(aws_json.call_count, 3)

    @patch.dict(
        os.environ,
        {
            "ECS_CLUSTER": "cluster",
            "ECS_IMAGE_URI": "registry/image:commit",
            "CODEBUILD_SRC_DIR": "",
            "ECS_WORKER_SERVICE": "worker-service",
        },
        clear=False,
    )
    @patch("scripts.ecs_deployment.resolve_web_service")
    @patch("scripts.ecs_deployment.describe_service")
    @patch("scripts.ecs_deployment.describe_task_definition")
    def test_generates_worker_artifact_for_separate_service(
        self, describe_task_definition, describe_service, resolve_web_service
    ):
        with tempfile.TemporaryDirectory() as source_dir:
            os.environ["CODEBUILD_SRC_DIR"] = source_dir
            resolve_web_service.return_value = (
                "web-service",
                {"loadBalancers": [{"containerName": "django"}]},
            )
            describe_service.return_value = {"serviceName": "worker-service"}
            describe_task_definition.side_effect = [
                {"containerDefinitions": [{"name": "django", "essential": True}]},
                {"containerDefinitions": [{"name": "celery", "essential": True}]},
            ]

            ecs_deployment.generate_image_definitions()

            worker_definition = json.loads(
                (Path(source_dir) / "imagedefinitions-worker.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(
                worker_definition,
                [{"name": "celery", "imageUri": "registry/image:commit"}],
            )

    @patch.dict(
        os.environ,
        {
            "ECS_CLUSTER": "cluster",
            "ECS_IMAGE_URI": "registry/image:commit",
            "CODEBUILD_SRC_DIR": "",
            "ECS_WORKER_SERVICE": "",
        },
        clear=False,
    )
    @patch("scripts.ecs_deployment.resolve_web_service")
    @patch("scripts.ecs_deployment.describe_task_definition")
    def test_generates_only_web_artifact_when_worker_is_not_configured(
        self, describe_task_definition, resolve_web_service
    ):
        with tempfile.TemporaryDirectory() as source_dir:
            os.environ["CODEBUILD_SRC_DIR"] = source_dir
            resolve_web_service.return_value = (
                "web-service",
                {"loadBalancers": [{"containerName": "django"}]},
            )
            describe_task_definition.return_value = {
                "containerDefinitions": [{"name": "django", "essential": True}]
            }
            (Path(source_dir) / "imagedefinitions-worker.json").write_text(
                "stale", encoding="utf-8"
            )

            ecs_deployment.generate_image_definitions()

            web_definition = json.loads(
                (Path(source_dir) / "imagedefinitions.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(
                web_definition,
                [{"name": "django", "imageUri": "registry/image:commit"}],
            )
            self.assertFalse(
                (Path(source_dir) / "imagedefinitions-worker.json").exists()
            )


if __name__ == "__main__":
    unittest.main()
