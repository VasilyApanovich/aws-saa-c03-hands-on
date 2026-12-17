import * as cdk from 'aws-cdk-lib';
import * as codebuild from 'aws-cdk-lib/aws-codebuild';
import * as ecr from 'aws-cdk-lib/aws-ecr';
import { Construct } from 'constructs';
import { LabStack, labLogGroup } from '../shared/lab-stack';
import { LabContext } from '../shared/lab-context';
import { PlatformParam, publishParam } from '../shared/platform';
import { StatsApiCode } from '../shared/stats-api';

export const IMAGE_REPO_NAME = 'courtside-stats';
export const BUILD_PROJECT_NAME = 'courtside-stats-image';

export interface ImageStackProps {
  readonly ctx: LabContext;
}

/**
 * Courtside-Image (platform): where the stats service's container image is built and kept.
 *
 * - A private ECR repository `courtside-stats`: scan on push, mutable tags (`latest`
 *   moves with each build; every build also gets `build-<n>`), and a lifecycle
 *   policy that drops untagged images after a day and keeps the last five images.
 * - A CodeBuild project `courtside-stats-image` that takes `src/stats_api` as an S3
 *   source (a CDK asset, uploaded at deploy time), runs `docker build` on an ARM64
 *   build image in privileged mode (Docker needs it), and pushes to the repository.
 *   ARM64, because the Fargate task runs on ARM64: an image must match the CPU
 *   architecture of the task that runs it.
 *
 * Nothing builds at deploy time: the learner starts the build with the CLI.
 * Idle cost: nothing for the project; cents per month of image storage.
 * Publishes `image/repo-name` and `image/repo-uri`.
 */
export class ImageStack extends LabStack {
  constructor(scope: Construct, id: string, props: ImageStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab04',
      kind: 'platform',
      description: 'Courtside lab 04: ECR repository for the stats service and the CodeBuild project that builds it.',
    });

    const repo = new ecr.Repository(this, 'Repo', {
      repositoryName: IMAGE_REPO_NAME,
      imageScanOnPush: true,
      imageTagMutability: ecr.TagMutability.MUTABLE,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      emptyOnDelete: true,
      lifecycleRules: [
        { rulePriority: 1, description: 'Untagged images go after a day', tagStatus: ecr.TagStatus.UNTAGGED, maxImageAge: cdk.Duration.days(1) },
        { rulePriority: 2, description: 'Keep the five newest images', tagStatus: ecr.TagStatus.ANY, maxImageCount: 5 },
      ],
    });

    const source = new StatsApiCode(this, 'StatsApiSource');
    const logGroup = labLogGroup(this, 'BuildLogs', `/aws/codebuild/${BUILD_PROJECT_NAME}`);

    const project = new codebuild.Project(this, 'Build', {
      projectName: BUILD_PROJECT_NAME,
      description: 'Builds src/stats_api into an ARM64 image and pushes it to courtside-stats.',
      source: codebuild.Source.s3({ bucket: source.bucket, path: source.s3ObjectKey }),
      environment: {
        buildImage: codebuild.LinuxArmBuildImage.AMAZON_LINUX_2023_STANDARD_3_0,
        computeType: codebuild.ComputeType.SMALL,
        privileged: true,
      },
      environmentVariables: {
        REPO_URI: { value: repo.repositoryUri },
      },
      timeout: cdk.Duration.minutes(20),
      logging: { cloudWatch: { logGroup } },
      buildSpec: codebuild.BuildSpec.fromObject({
        version: '0.2',
        phases: {
          pre_build: {
            commands: [
              'echo "Logging Docker in to ${REPO_URI%%/*}"',
              'aws ecr get-login-password --region "$AWS_DEFAULT_REGION" | docker login --username AWS --password-stdin "${REPO_URI%%/*}"',
            ],
          },
          build: {
            commands: [
              'uname -m',
              'docker build -t "$REPO_URI:latest" -t "$REPO_URI:build-$CODEBUILD_BUILD_NUMBER" .',
              'docker push "$REPO_URI:build-$CODEBUILD_BUILD_NUMBER"',
              'docker push "$REPO_URI:latest"',
            ],
          },
        },
      }),
    });
    repo.grantPullPush(project);

    publishParam(this, PlatformParam.IMAGE_REPO_NAME, repo.repositoryName);
    publishParam(this, PlatformParam.IMAGE_REPO_URI, repo.repositoryUri);

    new cdk.CfnOutput(this, 'RepoName', { value: repo.repositoryName });
    new cdk.CfnOutput(this, 'RepoUri', { value: repo.repositoryUri });
    new cdk.CfnOutput(this, 'ProjectName', { value: project.projectName });
  }
}
