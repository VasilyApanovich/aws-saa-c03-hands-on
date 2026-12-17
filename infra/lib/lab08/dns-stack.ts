import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as route53 from 'aws-cdk-lib/aws-route53';
import { Construct } from 'constructs';
import { LabStack, LabStackProps, labFunction } from '../shared/lab-stack';
import { PlatformParam, importArena, readParam } from '../shared/platform';
import { DNS_VALUES, lab08Names } from './names';

/**
 * Session-Dns (session: a hosted zone has a monthly fee unless it is deleted
 * within 12 hours, and a health check bills prorated by the month).
 *
 *   private hosted zone courtside.internal, attached to the arena VPC (Lab 2)
 *     scores.courtside.internal  A  weighted:  blue 192.0.2.10 (75), green 192.0.2.20 (25)
 *     live.courtside.internal    A  failover:  PRIMARY 192.0.2.30 (health check), SECONDARY 192.0.2.40
 *
 *   courtside-lab08-resolver (Lambda, in the arena's private subnets) resolves a
 *   name N times through the VPC's resolver and counts the answers.
 *
 * The addresses are documentation addresses (RFC 5737): nothing listens there,
 * and nothing needs to; the lab watches DNS answers only.
 *
 * Route 53 health checkers live on the public internet and cannot reach a
 * private address, so the PRIMARY's health check watches something public that
 * the platform already has: Courtside's CloudFront address, over plain HTTP on
 * port 80 (CloudFront answers 301 to HTTPS, and Route 53 counts 2xx and 3xx as
 * healthy; HTTPS would be a paid optional feature). The learner makes it fail on
 * purpose by inverting the check, and recovers by un-inverting it.
 *
 * TTL 0 on every record, so the VPC resolver does not cache one answer and
 * hand it back for every query; real records use 60 s or more.
 */
export class DnsStack extends LabStack {
  constructor(scope: Construct, id: string, props: Omit<LabStackProps, 'kind' | 'labId' | 'description'>) {
    super(scope, id, {
      ...props,
      labId: 'lab08',
      kind: 'session',
      description: 'Courtside lab 08: a private hosted zone with weighted and failover records (session only).',
    });
    const names = lab08Names(this.ctx.lab, this.region);
    const arena = importArena(this, 'Arena');

    const zone = new route53.PrivateHostedZone(this, 'Zone', {
      zoneName: names.zoneName,
      vpc: arena.vpc,
      comment: 'Courtside lab 08: routing policies, session only',
    });
    zone.applyRemovalPolicy(cdk.RemovalPolicy.DESTROY);

    const fqdn = (label: string) => `${label}.${names.zoneName}`;

    // ---------- Weighted ----------
    for (const [setId, rec] of [['blue', DNS_VALUES.blue], ['green', DNS_VALUES.green]] as const) {
      new route53.CfnRecordSet(this, `Weighted-${setId}`, {
        hostedZoneId: zone.hostedZoneId,
        name: fqdn(DNS_VALUES.weightedName),
        type: 'A',
        ttl: '0',
        resourceRecords: [rec.ip],
        setIdentifier: setId,
        weight: rec.weight,
      });
    }

    // ---------- Failover with a health check ----------
    const health = new route53.CfnHealthCheck(this, 'PrimaryHealth', {
      healthCheckConfig: {
        type: 'HTTP',
        fullyQualifiedDomainName: readParam(this, PlatformParam.EDGE_DOMAIN),
        port: 80,
        resourcePath: '/index.html',
        requestInterval: 30,
        failureThreshold: 2,
        inverted: false,
      },
      healthCheckTags: [{ key: 'Name', value: 'courtside-lab08-primary' }],
    });
    new route53.CfnRecordSet(this, 'Failover-primary', {
      hostedZoneId: zone.hostedZoneId,
      name: fqdn(DNS_VALUES.failoverName),
      type: 'A',
      ttl: '0',
      resourceRecords: [DNS_VALUES.primary],
      setIdentifier: 'primary',
      failover: 'PRIMARY',
      healthCheckId: health.attrHealthCheckId,
    });
    new route53.CfnRecordSet(this, 'Failover-secondary', {
      hostedZoneId: zone.hostedZoneId,
      name: fqdn(DNS_VALUES.failoverName),
      type: 'A',
      ttl: '0',
      resourceRecords: [DNS_VALUES.secondary],
      setIdentifier: 'secondary',
      failover: 'SECONDARY',
    });

    // ---------- The probe that asks the VPC's resolver ----------
    const sg = new ec2.SecurityGroup(this, 'ResolverSg', {
      vpc: arena.vpc,
      description: 'Courtside lab 08 resolver function: no inbound, DNS out to the VPC resolver',
      allowAllOutbound: true,
    });
    const resolver = labFunction(this, 'Resolver', {
      source: 'lab08/resolver',
      handler: 'handler.handler',
      functionName: names.resolverFunction,
      description: 'Courtside lab 08: resolve a name many times inside the arena VPC and count the answers',
      memorySize: 128,
      timeout: cdk.Duration.seconds(30),
      vpc: arena.vpc,
      vpcSubnets: arena.privateSubnets,
      securityGroups: [sg],
    });

    new cdk.CfnOutput(this, 'ZoneId', { value: zone.hostedZoneId });
    new cdk.CfnOutput(this, 'ZoneName', { value: names.zoneName });
    new cdk.CfnOutput(this, 'WeightedName', { value: fqdn(DNS_VALUES.weightedName) });
    new cdk.CfnOutput(this, 'FailoverName', { value: fqdn(DNS_VALUES.failoverName) });
    new cdk.CfnOutput(this, 'HealthCheckId', { value: health.attrHealthCheckId });
    new cdk.CfnOutput(this, 'ResolverFunction', { value: resolver.functionName });
  }
}
