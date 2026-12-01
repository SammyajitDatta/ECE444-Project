from contextlib import closing

import boto3
from botocore.exceptions import ClientError

from .storage_repository import validate_storage_key


class S3StorageRepository:
    def __init__(self, bucket, endpoint_url=None):
        self._bucket = bucket
        self._client = boto3.client("s3", endpoint_url=endpoint_url)

    def save(self, key, content):
        validate_storage_key(key)
        self._client.put_object(Bucket=self._bucket, Key=key, Body=content)
        return key

    def read(self, key):
        validate_storage_key(key)
        try:
            result = self._client.get_object(Bucket=self._bucket, Key=key)
        except ClientError as error:
            if error.response["Error"]["Code"] == "NoSuchKey":
                raise FileNotFoundError(key) from error
            raise
        with closing(result["Body"]) as body:
            return body.read()

    def exists(self, key):
        validate_storage_key(key)
        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
        except ClientError as error:
            if error.response["Error"]["Code"] in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise
        return True

    def delete(self, key):
        validate_storage_key(key)
        self._client.delete_object(Bucket=self._bucket, Key=key)
