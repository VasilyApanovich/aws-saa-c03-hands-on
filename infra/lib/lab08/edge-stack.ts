import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import { Construct } from 'constructs';
import { LabStack, LabStackProps, SRC_ROOT, labLogGroup } from '../shared/lab-stack';
import { PlatformParam, publishParam, readParam } from '../shared/platform';
import { PolicyFiles } from '../shared/policy-files';
import { API_TTL_SECONDS, lab08Names } from './names';

/**
 * Courtside-Edge (platform, stays): Courtside's permanent address.
 *
 *   viewer ──HTTPS──▶ CloudFront ──/* (default)──▶ S3 site bucket (private, origin access control)
 *                         │
 *                         └──/api/* (GET, HEAD, OPTIONS)──HTTPS──▶ the shared HTTP API (Lab 0)
 *
 * - The bucket holds src/web/ plus a config.js generated here with `api: "/api"`:
 *   the browser now calls the API on the same address as the page, so CORS no
 *   longer applies.
 * - The bucket blocks all public access. CloudFront signs its requests to S3 with
 *   SigV4 (origin access control, OAC); the bucket policy decides whether this one
 *   distribution may read. That policy is infra/policies/lab08/site-bucket-policy.json,
 *   which the learner writes in Part 1. CDK's `S3BucketOrigin.withOriginAccessControl`
 *   would write it for you, so this stack uses a plain S3 origin and attaches the
 *   OAC itself (one property override below).
 * - The API origin is `<api/id>.execute-api.<region>.amazonaws.com`, HTTPS only.
 *   Origin request policy: the managed AllViewerExceptHostHeader, because API
 *   Gateway routes by the Host header and must see its own name, not the
 *   cloudfront.net one. The API's routes already start with /api/, so no path rewrite.
 * - /api/* allows only GET, HEAD and OPTIONS. Writes are SigV4-signed, and the
 *   signature covers the host name, so signed writes go straight to the API.
 * - /api/* is cached for API_TTL_SECONDS.correct (5 s); every query string is in
 *   the key; a CloudFront Function strips marketing parameters first (stretch X1).
 *
 * Faults:
 * - `api-long-ttl`: the /api/* cache policy keeps answers for 10 minutes (Part 3).
 * - `no-strip-tracking`: the tracking-parameter function is not attached (stretch X1).
 */
export class EdgeStack extends LabStack {
  constructor(scope: Construct, id: string, props: Omit<LabStackProps, 'kind' | 'labId' | 'description'>) {
    super(scope, id, {
      ...props,
      labId: 'lab08',
      kind: 'platform',
      description: 'Courtside lab 08: the CloudFront front door, the private site bucket and the /api/* origin.',
    });
    const names = lab08Names(this.ctx.lab, this.region);

    // ---------- The private site bucket ----------
    const site = new s3.Bucket(this, 'Site', {
      bucketName: names.siteBucket,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
      encryption: s3.BucketEncryption.S3_MANAGED,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ---------- Origins ----------
    const oac = new cloudfront.S3OriginAccessControl(this, 'SiteOac', {
      originAccessControlName: names.oacName,
      description: 'Courtside: CloudFront signs every request to the site bucket (SigV4).',
      signing: cloudfront.Signing.SIGV4_ALWAYS,
    });
    const siteOrigin = origins.S3BucketOrigin.withBucketDefaults(site);

    // The API's domain name, built at deploy time from /courtside/api/id.
    const apiDomain = `${readParam(this, PlatformParam.API_ID)}.execute-api.${this.region}.${this.urlSuffix}`;
    const apiOrigin = new origins.HttpOrigin(apiDomain, {
      protocolPolicy: cloudfront.OriginProtocolPolicy.HTTPS_ONLY,
      originSslProtocols: [cloudfront.OriginSslPolicy.TLS_V1_2],
    });

    // ---------- /api/* caching ----------
    const ttl = cdk.Duration.seconds(this.ctx.hasFault('api-long-ttl') ? API_TTL_SECONDS.long : API_TTL_SECONDS.correct);
    const apiCache = new cloudfront.CachePolicy(this, 'ApiCache', {
      cachePolicyName: names.apiCachePolicy,
      comment: 'Courtside /api/*: a few seconds, so a live scoreboard stays live and the API sees one request per edge per URL.',
      minTtl: ttl,
      defaultTtl: ttl,
      maxTtl: ttl,
      queryStringBehavior: cloudfront.CacheQueryStringBehavior.all(),
      headerBehavior: cloudfront.CacheHeaderBehavior.none(),
      cookieBehavior: cloudfront.CacheCookieBehavior.none(),
      enableAcceptEncodingGzip: true,
      enableAcceptEncodingBrotli: true,
    });

    const stripTracking = new cloudfront.Function(this, 'StripTracking', {
      functionName: names.stripFunction,
      comment: 'Courtside: drop utm_*, fbclid and gclid before the cache key is built',
      runtime: cloudfront.FunctionRuntime.JS_2_0,
      code: cloudfront.FunctionCode.fromFile({ filePath: path.join(__dirname, 'strip-tracking.js') }),
    });

    // ---------- The distribution ----------
    const distribution = new cloudfront.Distribution(this, 'Edge', {
      comment: 'Courtside: the site from S3 and /api/* from the shared HTTP API',
      defaultRootObject: 'index.html',
      priceClass: cloudfront.PriceClass.PRICE_CLASS_100,
      httpVersion: cloudfront.HttpVersion.HTTP2_AND_3,
      defaultBehavior: {
        origin: siteOrigin,
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
        allowedMethods: cloudfront.AllowedMethods.ALLOW_GET_HEAD,
        cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
        compress: true,
      },
      additionalBehaviors: {
        '/api/*': {
          origin: apiOrigin,
          viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
          allowedMethods: cloudfront.AllowedMethods.ALLOW_GET_HEAD_OPTIONS,
          cachedMethods: cloudfront.CachedMethods.CACHE_GET_HEAD,
          cachePolicy: apiCache,
          originRequestPolicy: cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
          compress: true,
          functionAssociations: this.ctx.hasFault('no-strip-tracking') ? [] : [{
            function: stripTracking,
            eventType: cloudfront.FunctionEventType.VIEWER_REQUEST,
          }],
        },
      },
    });
    // Attach the origin access control to the S3 origin (the first origin: the
    // default behaviour's). S3OriginConfig.OriginAccessIdentity stays "", which is
    // what CloudFront requires when an OAC is used.
    const cfn = distribution.node.defaultChild as cloudfront.CfnDistribution;
    cfn.addPropertyOverride('DistributionConfig.Origins.0.OriginAccessControlId', oac.originAccessControlId);

    // ---------- Who may read the bucket: the learner's policy ----------
    const policies = new PolicyFiles('lab08', {
      SITE_BUCKET: names.siteBucket,
      ACCOUNT: this.ctx.lab.sandboxAccountId,
      DISTRIBUTION_ID: distribution.distributionId,
    }, this.ctx.useSolutions);
    for (const statement of policies.statements('site-bucket-policy.json')) {
      site.addToResourcePolicy(iam.PolicyStatement.fromJson(statement));
    }

    // ---------- Publish the web app ----------
    new s3deploy.BucketDeployment(this, 'Publish', {
      destinationBucket: site,
      sources: [
        s3deploy.Source.asset(path.join(SRC_ROOT, 'web'), {
          exclude: ['config.js', 'dev-fixtures', 'dev-fixtures/**', 'README.md', '.DS_Store', '**/.DS_Store'],
        }),
        s3deploy.Source.data(
          'config.js',
          '// Generated by Courtside-Edge at deploy time. The API is on the same address as\n' +
          '// the page, behind CloudFront\'s /api/* behaviour.\n' +
          'window.COURTSIDE_CONFIG = { api: "/api" };\n',
        ),
      ],
      prune: true,
      memoryLimit: 256,
      logGroup: labLogGroup(this, 'PublishLogs'),
      // New files (a later lab's panel, a fix to the shell) must not wait out the
      // site's 24-hour edge cache: invalidate everything after each publish.
      distribution,
      distributionPaths: ['/*'],
    });

    // ---------- Wiring for later labs ----------
    publishParam(this, PlatformParam.EDGE_DOMAIN, distribution.distributionDomainName);
    publishParam(this, PlatformParam.EDGE_DISTRIBUTION_ID, distribution.distributionId);
    publishParam(this, PlatformParam.EDGE_SITE_BUCKET, site.bucketName);

    new cdk.CfnOutput(this, 'EdgeUrl', { value: `https://${distribution.distributionDomainName}`, description: 'Courtside, for good' });
    new cdk.CfnOutput(this, 'EdgeDomain', { value: distribution.distributionDomainName });
    new cdk.CfnOutput(this, 'DistributionId', { value: distribution.distributionId });
    new cdk.CfnOutput(this, 'SiteBucket', { value: site.bucketName });
    new cdk.CfnOutput(this, 'ApiOriginDomain', { value: apiDomain });
    new cdk.CfnOutput(this, 'ApiCacheTtlSeconds', { value: String(ttl.toSeconds()) });
  }
}
