"""Fixture for check_boto_calls: deliberate mistakes are marked BAD."""
import boto3
from boto3 import client as make_client

s3 = boto3.client("s3", region_name="us-west-2")
ddb = boto3.resource("dynamodb")
table = ddb.Table("scores")


def get_client(name, profile=None):
    return boto3.Session(profile_name=profile).client(name)


class Door:
    def __init__(self):
        self.sts = boto3.client("sts")

    def assume(self):
        return self.sts.assume_role(RoleArn="arn", RoleSessionName="x")  # ok

    def bad(self):
        return self.sts.assume_role(RoleArn="arn", SessionName="x")  # BAD param + missing required


def run(kwargs):
    s3.put_object(Bucket="b", Key="k", Body=b"x")  # ok
    s3.put_objekt(Bucket="b", Key="k")  # BAD method
    s3.list_objects_v2(Bucket="b", prefix="p")  # BAD param (Prefix)
    s3.get_object(**kwargs)  # ok, unknown kwargs
    s3.get_object(Key="k", **kwargs)  # ok: required not checked with **
    s3.upload_file("a", "b", "c")  # ok injected method
    s3.generate_presigned_url("get_object", Params={"Bucket": "b"})  # ok helper
    p = s3.get_paginator("list_objects_v2")  # ok
    for page in p.paginate(Bucket="b", PaginationConfig={"MaxItems": 5}):  # ok
        pass
    s3.get_paginator("list_object_v9")  # BAD paginator
    w = s3.get_waiter("bucket_exists")
    w.wait(Bucket="b", WaiterConfig={"Delay": 1})  # ok
    s3.get_waiter("bucket_exploded")  # BAD waiter
    ec2 = get_client("ec2")
    ec2.describe_vpcs(VpcIds=["v"])  # ok
    ec2.describe_vpcs(VpcIDs=["v"])  # BAD
    ec2.run_instances(MinCount=1, MaxCount=1)  # ok (ClientToken idempotency)
    table.put_item(Item={"a": 1})  # ok, TableName from identifier
    table.put_item(Itme={"a": 1})  # BAD
    sqs = make_client("sqs")
    sqs.send_message(QueueUrl="u", MessageBody="m")  # ok
    sqs.send_message("u", MessageBody="m")  # BAD positional
    other = something_else.client("not-a-service")
    other.whatever(X=1)  # unknown, skipped
    unknown = maybe_client()
    unknown.put_objekt()  # unknown, skipped
