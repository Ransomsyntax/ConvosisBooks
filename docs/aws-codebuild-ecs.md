# AWS CodeBuild and ECS deployment

`buildspec.yml` builds the existing multi-stage Docker image, tags it with the
full Git commit SHA, pushes it to ECR, creates image definitions from the
currently deployed ECS task definitions, and runs one migration task before
CodeBuild returns its artifacts. A failed migration fails the build, so a
downstream CodePipeline ECS deploy action cannot start from that build.

The web service is resolved from the ECS service attached to
`cnvs-tg-web`. Set `ECS_WEB_SERVICE` in CodeBuild to pin a service explicitly
if multiple services use that target group or if the target group name differs.
The web container name is taken from the service load balancer configuration.
If it cannot be identified uniquely from the ECS service, set
`ECS_WEB_CONTAINER` to the exact name in the web task definition.

## CodeBuild configuration

The buildspec defaults the non-secret identifiers supplied for this deployment:

- `AWS_DEFAULT_REGION`: `ap-south-1`
- `AWS_ACCOUNT_ID`: `690039670395`
- `IMAGE_REPO_NAME`: `convobooks-ecr`
- `ECS_CLUSTER`: `cnvs-cluster`
- `ECS_WEB_TARGET_GROUP_NAME`: `cnvs-tg-web`
- `ECS_WORKER_SERVICE`: `cnvs-convobooks-worker`

Set or override these CodeBuild environment variables as required:

- `ECS_WEB_SERVICE` (recommended): exact ECS web service name. If absent, the
  service is discovered from the configured target group.
- `ECS_WEB_CONTAINER`: web application container name when service metadata is
  ambiguous.
- `ECS_WORKER_SERVICE`: separate ECS worker service name; set it to an empty
  value if this deployment has no separate worker service.
- `ECS_WORKER_CONTAINER`: required only when the worker task definition has
  multiple essential containers and no unique application container.
- `ECS_MIGRATION_TIMEOUT_SECONDS`: positive timeout in seconds (default 1800).

Do not configure AWS access keys as build variables. Use the CodeBuild service
role. The role needs ECR authentication and image push permissions, ECS
`ListServices`, `DescribeServices`, `DescribeTaskDefinition`,
`RegisterTaskDefinition`, `RunTask`, `DescribeTasks`, and `StopTask`, plus
`iam:PassRole` for the task and execution roles found on the web task
definition. Restrict resource permissions to the intended ECR repository,
cluster, task roles, and services where supported.

## Pipeline order and deployment actions

1. CodeBuild authenticates to ECR, builds and tags the image with the source
   commit SHA, and pushes it.
2. CodeBuild derives the actual ECS container names from the deployed service
   task definitions and writes valid `imagedefinitions.json`. It writes
   `imagedefinitions-worker.json` only when a distinct worker service is
   configured.
3. CodeBuild registers a one-off migration task definition based on the web
   service definition, changes only the web image to this build's image, and
   runs exactly one `python manage.py migrate --noinput` task with the service
   network and launch configuration. The build waits for STOPPED and requires
   exit code 0. It does not update either ECS service.
4. Configure downstream CodePipeline ECS deploy actions to consume the web
   image definition and, only when applicable, the worker image definition.
   The deploy stage must follow the successful CodeBuild stage.
5. To verify the rollout, configure post-deployment checks to wait for each ECS
   service to stabilize, confirm healthy targets, and request the existing
   `/api/v2/health/` endpoint. Those checks run after the ECS deploy action,
   not inside the preceding CodeBuild build.

Set the CodeBuild project `concurrentBuildLimit` to `1` and configure the
CodePipeline execution mode to `QUEUED` so separate builds do not run the
migration stage concurrently.

The migration task uses the newly pushed image and the existing web task
definition's environment, secrets, task role, and networking. No database
flush, destructive migration command, or database resource replacement is
performed by the pipeline.
