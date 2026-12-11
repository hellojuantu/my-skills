import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_console_jobs import created_job
from record_job_create import CREATE_JOB_PATH, CreateReceiptClient


class CreateReceiptTest(unittest.TestCase):
    def test_real_status_job_id_and_no_private_headers_or_fields(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "create.json"
            client = Mock()
            client.endpoint.return_value = "http://console.test:8111" + CREATE_JOB_PATH
            client.post_multipart_raw.return_value = (201, {"Set-Cookie": "private"}, b'{"code":"1","data":"57"}')
            recorder = CreateReceiptClient(client, path)
            self.assertEqual(recorder.post_multipart(CREATE_JOB_PATH, {"password": "private"})["data"], "57")
            saved, _, job_id = created_job(path)
            self.assertEqual((saved["httpStatus"], job_id), (201, 57))
            self.assertNotIn("private", json.dumps(saved))
            with self.assertRaises(FileExistsError):
                recorder.post_multipart(CREATE_JOB_PATH, {})
            self.assertEqual(client.post_multipart_raw.call_count, 1)

    def test_precheck_then_uncertain_create_never_resends(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "create.json"
            client = Mock()
            recorder = CreateReceiptClient(client, path)
            recorder.post_multipart("/precheck", {})
            client.post_multipart.assert_called_once_with("/precheck", {})
            self.assertFalse(path.exists())
            client.post_multipart_raw.side_effect = TimeoutError("lost response")
            with self.assertRaises(TimeoutError):
                recorder.post_multipart(CREATE_JOB_PATH, {})
            with self.assertRaises(FileExistsError):
                recorder.post_multipart(CREATE_JOB_PATH, {})
            self.assertEqual(client.post_multipart_raw.call_count, 1)
