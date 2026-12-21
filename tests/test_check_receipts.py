import unittest
from unittest.mock import Mock
from contextlib import redirect_stdout
from io import StringIO
import test_h3
import check_receipts as cr


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.client = Mock(base="lan")
        self.item = dict(id="a"*32, project_id="b"*32, shot="S01", strategy="audio_led", state="review")
        body = dict(shot_meta=dict(client_shot_id="S01"), strategy="audio_led")
        self.state = dict(base_url="lan", title="demo", requests={"one":dict(body=body,receipt=self.item.copy())})
        self.client.intake_status.return_value = self.item

    def test_review(self):
        with redirect_stdout(StringIO()) as out:
            cr.inspect(self.client, self.state, True)
        self.assertIn("待复核",out.getvalue())
        self.client.quality.assert_not_called()
        self.client.submit.assert_not_called()

    def test_pair(self):
        self.item.update(state="submitted", receipt=dict(job_ids=["c"*32]))
        self.client.quality.return_value = dict(repair=dict(job_id="d"*32))
        with redirect_stdout(StringIO()) as out:
            cr.inspect(self.client, self.state, True)
        self.assertIn("d"*32,out.getvalue())
        self.client.quality.assert_called_once_with("c"*32)

    def test_other_server(self):
        self.client.base = "elsewhere"
        with self.assertRaises(cr.Error):
            cr.inspect(self.client,self.state)
        self.client.intake_status.assert_not_called()
