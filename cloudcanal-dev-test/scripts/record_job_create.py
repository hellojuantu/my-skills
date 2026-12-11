#!/usr/bin/env python3
"""Run Console create-job and save its redacted HTTP receipt for api-job."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "cloudcanal-console-automation" / "scripts"))
from cc_console.auth import client_from_args
from cc_console.cli import build_parser
from cc_console.client import ApiError
from cc_console.datajob import CREATE_JOB_PATH, create_datajob_cmd


class CreateReceiptClient:
    def __init__(self, client, receipt):
        self.client = client
        self.receipt = receipt

    def __getattr__(self, name):
        return getattr(self.client, name)

    def post_multipart(self, path, fields):
        if path != CREATE_JOB_PATH:
            return self.client.post_multipart(path, fields)
        # Reserve this attempt before sending it. A lost response leaves the file for reconciliation.
        with self.receipt.open("x", encoding="utf-8") as output:
            status, _, body = self.client.post_multipart_raw(path, fields)
            response = json.loads(body)
            job_id = response.get("data")
            if isinstance(job_id, str) and job_id.isdecimal():
                job_id = int(job_id)
            record = {
                "capturedAt": datetime.now(timezone.utc).isoformat(),
                "requestUrl": self.client.endpoint(path),
                "method": "POST",
                "httpStatus": status,
                "code": response.get("code"),
                "dataJobId": job_id if type(job_id) is int else None,
            }
            json.dump(record, output, indent=2)
            output.write("\n")
        return response


def main():
    parser = argparse.ArgumentParser(description=__doc__, usage="%(prog)s RECEIPT [create-job options]")
    parser.add_argument("receipt", type=Path)
    parser.add_argument("options", nargs=argparse.REMAINDER)
    command = parser.parse_args()
    args = build_parser().parse_args(["create-job", *command.options])
    client = client_from_args(args)
    client.retries = 0
    return create_datajob_cmd(args, CreateReceiptClient(client, command.receipt))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ApiError, ValueError) as error:
        sys.exit(str(error))
