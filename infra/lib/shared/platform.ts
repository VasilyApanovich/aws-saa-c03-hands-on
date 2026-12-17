import * as cdk from 'aws-cdk-lib';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpIamAuthorizer } from 'aws-cdk-lib/aws-apigatewayv2-authorizers';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as ssm from 'aws-cdk-lib/aws-ssm';
import { Construct } from 'constructs';
import { HOME_REGION } from './lab-context';

/**
 * How stacks find each other: SSM Parameter Store parameters under /courtside/.
 *
 * A producer stack calls `publishParam(this, PlatformParam.API_ID, api.apiId)`.
 * A consumer stack calls `readParam(this, PlatformParam.API_ID)`, which becomes a
 * CloudFormation parameter of type AWS::SSM::Parameter::Value<String>: the value is
 * read when the consumer is deployed, so synth needs no credentials, and the
 * producer can be updated without CloudFormation exports locking it in place.
 *
 * Consequence: a consumer sees a new value only when it is deployed again.
 */
export const PARAM_ROOT = '/courtside/';

/** The cross-lab keys (docs/lab-contract.md, "Cross-lab platform parameters"). */
export const PlatformParam = {
  // Lab 0, Courtside-Scores
  API_ID: 'api/id',
  /** Base URL of the shared HTTP API, no trailing slash. */
  API_URL: 'api/url',
  /** Partition key `game_id` (String). */
  SCORES_TABLE: 'scores/table',
  // Lab 0, Courtside-SiteV0 (retired in Lab 8)
  SITE_V0_BUCKET: 'site/v0-bucket',
  SITE_V0_URL: 'site/v0-url',
  // Lab 2, Courtside-Network (AZ a = <home>a, AZ b = <home>b)
  VPC_ID: 'network/vpc-id',
  VPC_CIDR: 'network/vpc-cidr',
  PUBLIC_SUBNET_A: 'network/public-subnet-a',
  PUBLIC_SUBNET_B: 'network/public-subnet-b',
  PRIVATE_SUBNET_A: 'network/private-subnet-a',
  PRIVATE_SUBNET_B: 'network/private-subnet-b',
  /** CDK's Vpc gives every subnet its own route table, so there are two public ones. */
  PUBLIC_ROUTE_TABLE_A: 'network/public-route-table-a',
  PUBLIC_ROUTE_TABLE_B: 'network/public-route-table-b',
  PRIVATE_ROUTE_TABLE_A: 'network/private-route-table-a',
  PRIVATE_ROUTE_TABLE_B: 'network/private-route-table-b',
  // Lab 4, Courtside-Image
  IMAGE_REPO_NAME: 'image/repo-name',
  IMAGE_REPO_URI: 'image/repo-uri',
  // Lab 5, Courtside-PlayByPlay
  PLAYS_TOPIC_ARN: 'plays/topic-arn',
  PLAYS_TABLE: 'plays/table',
  // Lab 6, Courtside-Film
  FILM_BUCKET: 'film/bucket',
  FILM_INDEX_TABLE: 'film/index-table',
  // Lab 7, Courtside-League
  LEAGUE_CLUSTER_ID: 'league/cluster-id',
  LEAGUE_CLUSTER_ARN: 'league/cluster-arn',
  LEAGUE_SECRET_ARN: 'league/secret-arn',
  LEAGUE_SECURITY_GROUP_ID: 'league/security-group-id',
  LEAGUE_DATABASE: 'league/database',
  // Lab 8, Courtside-Edge
  EDGE_DOMAIN: 'edge/domain',
  EDGE_DISTRIBUTION_ID: 'edge/distribution-id',
  EDGE_SITE_BUCKET: 'edge/site-bucket',
  // Lab 11, Courtside-Lake
  LAKE_BUCKET: 'lake/bucket',
  LAKE_DATABASE: 'lake/database',
  LAKE_WORKGROUP: 'lake/workgroup',
} as const;

function paramName(key: string): string {
  if (!/^[a-z0-9-]+(\/[a-z0-9-]+)*$/.test(key)) {
    throw new Error(`Platform parameter key '${key}' must look like 'api/id' (lowercase, no leading slash).`);
  }
  return PARAM_ROOT + key;
}

/**
 * Publishes `value` as the String parameter `/courtside/<key>` (standard tier, free).
 * Keys only your lab uses go under `labNN/…`. The construct id is derived from the key.
 */
export function publishParam(scope: Construct, key: string, value: string): ssm.StringParameter {
  return new ssm.StringParameter(scope, `Param-${key.replace(/\//g, '-')}`, {
    parameterName: paramName(key),
    stringValue: value,
    tier: ssm.ParameterTier.STANDARD,
  });
}

/** The value of `/courtside/<key>`, resolved when this stack is deployed (a token at synth). */
export function readParam(scope: Construct, key: string): string {
  return ssm.StringParameter.valueForStringParameter(scope, paramName(key));
}

/** What `importArena` returns. Subnet and route table lists are ordered [AZ a, AZ b]. */
export interface ImportedArena {
  /** The platform VPC as an `IVpc` (public subnets public, private subnets PRIVATE_WITH_EGRESS). */
  readonly vpc: ec2.IVpc;
  /** Both public subnets, for ALBs, NAT gateways, public tasks. */
  readonly publicSubnets: ec2.SubnetSelection;
  /** Both private subnets, for ASGs, ECS services, RDS subnet groups, VPC Lambda functions. */
  readonly privateSubnets: ec2.SubnetSelection;
  readonly availabilityZones: string[];
  readonly vpcId: string;
  readonly vpcCidr: string;
  readonly publicSubnetIds: string[];
  readonly privateSubnetIds: string[];
  readonly publicRouteTableIds: string[];
  readonly privateRouteTableIds: string[];
}

/**
 * The platform VPC (published by `Courtside-Network`), rebuilt from the
 * `network/…` parameters. Works only in a home-Region stack.
 *
 *   const arena = importArena(this, 'Arena');
 *   new autoscaling.AutoScalingGroup(this, 'Asg', { vpc: arena.vpc, vpcSubnets: arena.privateSubnets, … });
 *
 *   // a session-only way out for the private subnets:
 *   const eip = new ec2.CfnEIP(this, 'NatIp', { domain: 'vpc' });
 *   const nat = new ec2.CfnNatGateway(this, 'Nat', { subnetId: arena.publicSubnetIds[0], allocationId: eip.attrAllocationId });
 *   arena.privateRouteTableIds.forEach((rt, i) => new ec2.CfnRoute(this, `NatRoute${i}`,
 *     { routeTableId: rt, destinationCidrBlock: '0.0.0.0/0', natGatewayId: nat.ref }));
 *
 * Differences from a VPC you create: CDK does not know about routes added
 * elsewhere, so instances in the private subnets do not wait for your NAT routes
 * (add `asg.node.addDependency(route)` yourself); subnet CIDR blocks are unknown
 * (`subnet.ipv4CidrBlock` throws; use `vpcCidr`); and every id is a deploy-time token.
 */
export function importArena(scope: Construct, id: string): ImportedArena {
  const stackRegion = cdk.Stack.of(scope).region;
  if (stackRegion !== HOME_REGION) {
    throw new Error(`importArena: the arena VPC lives in ${HOME_REGION}; this stack is in ${stackRegion}.`);
  }
  const holder = new Construct(scope, id);
  const p = (key: string) => readParam(holder, key);
  // Values most stacks never use are SSM dynamic references ({{resolve:ssm:…}}),
  // also resolved at deploy time, so they leave no unused template parameter behind.
  const ref = (key: string) =>
    new cdk.CfnDynamicReference(cdk.CfnDynamicReferenceService.SSM, paramName(key)).toString();
  const availabilityZones = [`${HOME_REGION}a`, `${HOME_REGION}b`];
  const vpcId = p(PlatformParam.VPC_ID);
  const vpcCidr = ref(PlatformParam.VPC_CIDR);
  const publicSubnetIds = [p(PlatformParam.PUBLIC_SUBNET_A), p(PlatformParam.PUBLIC_SUBNET_B)];
  const privateSubnetIds = [p(PlatformParam.PRIVATE_SUBNET_A), p(PlatformParam.PRIVATE_SUBNET_B)];
  const publicRouteTableIds = [ref(PlatformParam.PUBLIC_ROUTE_TABLE_A), ref(PlatformParam.PUBLIC_ROUTE_TABLE_B)];
  const privateRouteTableIds = [p(PlatformParam.PRIVATE_ROUTE_TABLE_A), p(PlatformParam.PRIVATE_ROUTE_TABLE_B)];

  // Each id is its own token (one SSM parameter each), not a token list, so
  // constructs that need individual subnets (Instance, NAT, RDS) work too.
  const vpc = ec2.Vpc.fromVpcAttributes(holder, 'Vpc', {
    vpcId,
    vpcCidrBlock: vpcCidr,
    availabilityZones,
    publicSubnetIds,
    publicSubnetRouteTableIds: publicRouteTableIds,
    privateSubnetIds,
    privateSubnetRouteTableIds: privateRouteTableIds,
  });
  return {
    vpc,
    publicSubnets: { subnets: vpc.publicSubnets },
    privateSubnets: { subnets: vpc.privateSubnets },
    availabilityZones,
    vpcId,
    vpcCidr,
    publicSubnetIds,
    privateSubnetIds,
    publicRouteTableIds,
    privateRouteTableIds,
  };
}

/**
 * The shared HTTP API (created by `Courtside-Scores` in Lab 0) from `api/id` and
 * `api/url`. `apiId` and `apiEndpoint` are deploy-time tokens.
 */
export function importPlatformApi(scope: Construct, id: string): apigwv2.IHttpApi {
  return apigwv2.HttpApi.fromHttpApiAttributes(scope, id, {
    httpApiId: readParam(scope, PlatformParam.API_ID),
    apiEndpoint: readParam(scope, PlatformParam.API_URL),
  });
}

export interface ApiRouteProps {
  /** Usually `importPlatformApi(this, 'Api')`. */
  readonly api: apigwv2.IHttpApi;
  /** `'<METHOD> /api/…'`, e.g. `'GET /api/stats/{team}'`. Every route starts with `/api/`. */
  readonly routeKey: string;
  /** The function behind the route (Lambda proxy integration, payload format 2.0). */
  readonly handler: lambda.IFunction;
  /** Require SigV4 (IAM) authorization. Use for every route that writes. */
  readonly iamAuth?: boolean;
}

/**
 * Attaches one route to an API that another stack owns. Creates, in this stack,
 * the integration (AWS::ApiGatewayV2::Integration), the route
 * (AWS::ApiGatewayV2::Route) and the permission for API Gateway to invoke
 * `handler` from this API (AWS::Lambda::Permission).
 *
 * No deployment resource is needed: the shared API's `$default` stage has
 * auto-deploy on, so API Gateway publishes the new route by itself. When this
 * stack is destroyed, the route goes with it and the API keeps working.
 */
export function addApiRoute(scope: Construct, id: string, props: ApiRouteProps): apigwv2.HttpRoute {
  const match = /^([A-Z]+|ANY) (\/api\/\S*)$/.exec(props.routeKey);
  if (!match) {
    throw new Error(`addApiRoute ${id}: routeKey must look like 'GET /api/…', got '${props.routeKey}'.`);
  }
  const [, method, routePath] = match;
  if (!(Object.values(apigwv2.HttpMethod) as string[]).includes(method)) {
    throw new Error(`addApiRoute ${id}: unknown method '${method}'.`);
  }
  return new apigwv2.HttpRoute(scope, id, {
    httpApi: props.api,
    routeKey: apigwv2.HttpRouteKey.with(routePath, method as apigwv2.HttpMethod),
    integration: new HttpLambdaIntegration(`${id}Integration`, props.handler, {
      payloadFormatVersion: apigwv2.PayloadFormatVersion.VERSION_2_0,
    }),
    authorizer: props.iamAuth ? new HttpIamAuthorizer() : undefined,
  });
}
