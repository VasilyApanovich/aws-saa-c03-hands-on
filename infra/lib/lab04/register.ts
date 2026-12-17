import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { FargateStack } from './fargate-stack';
import { ImageStack } from './image-stack';
import { NoWayOutStack } from './no-way-out-stack';
import { StatsStack } from './stats-stack';

/**
 * Lab 4's `-c fault=` variants. The core breaks (pull permission, throttling) are
 * injected through the API with `python tools/lab04.py break …`, because a deploy that
 * can never stabilise would hang or roll back instead of leaving something to diagnose.
 */
export const faults = ['no-dynamodb-endpoint'] as const;

export const retires = [] as const;

export function register(app: cdk.App, ctx: LabContext): void {
  new StatsStack(app, 'Courtside-Stats', { ctx });
  new ImageStack(app, 'Courtside-Image', { ctx });
  new FargateStack(app, 'Session-Fargate', { ctx });
  new NoWayOutStack(app, 'Session-NoWayOut', { ctx });
}
