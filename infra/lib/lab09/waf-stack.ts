import * as cdk from 'aws-cdk-lib';
import * as apigw from 'aws-cdk-lib/aws-apigateway';
import * as wafv2 from 'aws-cdk-lib/aws-wafv2';
import { Construct } from 'constructs';
import { LabContext } from '../shared/lab-context';
import { LabStack } from '../shared/lab-stack';
import { PolicyFiles } from '../shared/policy-files';
import { lab09Names } from './names';

const RULE_KEYS = ['Name', 'Priority', 'Statement', 'Action', 'OverrideAction', 'VisibilityConfig',
  'RuleLabels', 'CaptchaConfig', 'ChallengeConfig'];
const WINDOWS = [60, 120, 300, 600];

/**
 * Catch the usual mistakes in infra/policies/lab09/waf-rules.json at synth time,
 * with a message that names the rule, instead of a CloudFormation rollback a few
 * minutes later: camelCase keys (CDK's spelling instead of the WAF API's),
 * missing required keys, and a rate limit or window WAF does not allow.
 * It does not try to be a full WAF validator; CloudFormation still checks the rest.
 */
export function validateWafRules(rules: unknown[]): void {
  const where = 'infra/policies/lab09/waf-rules.json';
  rules.forEach((rule, i) => {
    if (typeof rule !== 'object' || rule === null || Array.isArray(rule)) {
      throw new Error(`${where}: rule ${i} must be a JSON object.`);
    }
    const r = rule as Record<string, unknown>;
    const label = `${where}: rule ${i} (${String(r.Name ?? 'no Name')})`;
    for (const k of Object.keys(r)) {
      if (!RULE_KEYS.includes(k)) {
        throw new Error(`${label} has an unknown key "${k}". The file uses the WAF API's PascalCase names: ${RULE_KEYS.join(', ')}.`);
      }
    }
    for (const k of ['Name', 'Priority', 'Statement', 'VisibilityConfig']) {
      if (!(k in r)) {
        throw new Error(`${label} is missing "${k}".`);
      }
    }
    if (!('Action' in r) && !('OverrideAction' in r)) {
      throw new Error(`${label} needs an "Action", for example { "Block": {} }.`);
    }
    const rate = (r.Statement as Record<string, unknown>)?.RateBasedStatement as Record<string, unknown> | undefined;
    if (rate) {
      const limit = rate.Limit;
      if (typeof limit !== 'number' || limit < 10) {
        throw new Error(`${label}: RateBasedStatement.Limit must be a number, at least 10. Got ${JSON.stringify(limit)}.`);
      }
      if (rate.EvaluationWindowSec !== undefined && !WINDOWS.includes(rate.EvaluationWindowSec as number)) {
        throw new Error(`${label}: EvaluationWindowSec must be one of ${WINDOWS.join(', ')}. Got ${JSON.stringify(rate.EvaluationWindowSec)}.`);
      }
      if (rate.AggregateKeyType === undefined) {
        throw new Error(`${label}: RateBasedStatement needs "AggregateKeyType", for example "IP".`);
      }
    }
  });
}

export interface WafStackProps {
  readonly ctx: LabContext;
}

/**
 * Session-Waf (session: a web ACL bills by the month, prorated by the hour).
 *
 *   lab09.py burst ──GET /prod/corrections──▶ WAF web ACL ──▶ REST API (stage prod) ──▶ mock integration
 *
 * - A small API Gateway REST API, "score corrections". WAF attaches to REST API
 *   stages, Application Load Balancers, CloudFront, AppSync, Cognito user pools,
 *   App Runner and Verified Access, but not to the HTTP API the platform uses, so
 *   this lab needs a REST API of its own. Its one route answers from a mock
 *   integration: no Lambda function, so no concurrency quota and nothing behind it.
 * - The stage has its own throttle (50 requests a second, burst 100), so even
 *   without WAF the burst cannot cost more than requests.
 * - A REGIONAL web ACL whose default action is Allow. Its rules are
 *   infra/policies/lab09/waf-rules.json, in the WAF API's own JSON (the shape the
 *   console's JSON editor and `aws wafv2 get-web-acl` show), copied into the
 *   template unchanged. The starter file is empty; the learner writes the
 *   rate-based rule in Part 4.
 */
export class WafStack extends LabStack {
  constructor(scope: Construct, id: string, props: WafStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab09',
      kind: 'session',
      description: 'Courtside lab 09 (session): a REST API for score corrections behind a WAF web ACL.',
    });
    const names = lab09Names(this.ctx.lab, this.region);

    // ---------- The API ----------
    const api = new apigw.RestApi(this, 'Corrections', {
      restApiName: names.correctionsApi,
      description: 'Courtside score corrections (lab 09): a mock route behind WAF.',
      endpointTypes: [apigw.EndpointType.REGIONAL],
      cloudWatchRole: false,
      deployOptions: {
        stageName: names.correctionsStage,
        throttlingRateLimit: 50,
        throttlingBurstLimit: 100,
      },
    });
    const body = JSON.stringify({
      corrections: [
        { game_id: 'g003', field: 'away_score', note: 'free throw credited to the wrong team' },
      ],
      source: 'mock integration, Session-Waf',
    });
    const mock = new apigw.MockIntegration({
      requestTemplates: { 'application/json': '{"statusCode": 200}' },
      integrationResponses: [{ statusCode: '200', responseTemplates: { 'application/json': body } }],
    });
    api.root.addResource('corrections').addMethod('GET', mock, {
      methodResponses: [{ statusCode: '200' }],
    });

    // ---------- The web ACL ----------
    const rules = new PolicyFiles('lab09', {}, this.ctx.useSolutions).statements('waf-rules.json');
    validateWafRules(rules);
    const acl = new wafv2.CfnWebACL(this, 'Acl', {
      name: names.webAcl,
      description: 'Courtside lab 09 - protects the score-corrections API',
      scope: 'REGIONAL',
      defaultAction: { allow: {} },
      visibilityConfig: {
        metricName: names.webAcl,
        sampledRequestsEnabled: true,
        cloudWatchMetricsEnabled: true,
      },
    });
    // The rules exactly as written in the JSON file (WAF API shape, PascalCase).
    acl.addPropertyOverride('Rules', rules);

    const stageArn = `arn:${this.partition}:apigateway:${this.region}::/restapis/${api.restApiId}/stages/${api.deploymentStage.stageName}`;
    new wafv2.CfnWebACLAssociation(this, 'AclOnStage', {
      resourceArn: stageArn,
      webAclArn: acl.attrArn,
    });

    new cdk.CfnOutput(this, 'CorrectionsUrl', { value: api.urlForPath('/corrections') });
    new cdk.CfnOutput(this, 'WebAclArn', { value: acl.attrArn });
    new cdk.CfnOutput(this, 'WebAclName', { value: names.webAcl });
    new cdk.CfnOutput(this, 'RuleCount', { value: String(rules.length) });
  }
}
