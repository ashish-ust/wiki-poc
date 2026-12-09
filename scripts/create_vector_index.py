"""Fallback: create the S3 Vectors bucket and index with the API instead of CloudFormation.

infra/data.yaml creates both with AWS::S3Vectors::VectorBucket / AWS::S3Vectors::Index, which
are available in ap-south-1. Use this only if a deploy reports those resource types as
unsupported; then remove VectorBucket/VectorIndex from the template and create the SSM
parameters /wiki/<env>/vector-bucket, /vector-index and /vector-index-arn (this script does).

    python scripts/create_vector_index.py --env dev [--dims 1024]
"""

from __future__ import annotations

import argparse

import _aws
from botocore.exceptions import ClientError

from app.adapters.aws.s3vectors_index import NON_FILTERABLE

INDEX = "chunks"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="create_vector_index.py")
    parser.add_argument("--env", choices=_aws.AWS_ENVS, required=True)
    parser.add_argument("--dims", type=int, default=1024)
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    session = _aws.session()
    account = session.client("sts").get_caller_identity()["Account"]
    bucket = f"wiki-{args.env}-vectors-{account}"
    _aws.confirm(
        f"About to create vector bucket {bucket} and index {INDEX} ({args.dims} dims, cosine, "
        f"non-filterable {', '.join(NON_FILTERABLE)}) and SSM parameters under /wiki/{args.env}/.",
        env=args.env,
        yes=args.yes,
    )
    s3v = session.client("s3vectors")
    try:
        s3v.create_vector_bucket(vectorBucketName=bucket)
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ConflictException":
            raise
        print(f"vector bucket {bucket} exists")
    try:
        s3v.create_index(
            vectorBucketName=bucket,
            indexName=INDEX,
            dataType="float32",
            dimension=args.dims,
            distanceMetric="cosine",
            metadataConfiguration={"nonFilterableMetadataKeys": list(NON_FILTERABLE)},
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ConflictException":
            raise
        print(f"index {INDEX} exists")
    arn = s3v.get_index(vectorBucketName=bucket, indexName=INDEX)["index"]["indexArn"]
    ssm = session.client("ssm")
    for name, value in (
        ("vector-bucket", bucket),
        ("vector-index", INDEX),
        ("vector-index-arn", arn),
    ):
        ssm.put_parameter(
            Name=f"/wiki/{args.env}/{name}", Value=value, Type="String", Overwrite=True
        )
    print(f"ready: {arn}")


if __name__ == "__main__":
    main()
