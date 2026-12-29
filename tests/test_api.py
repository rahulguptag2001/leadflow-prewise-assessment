import tempfile,unittest
from pathlib import Path
from fastapi.testclient import TestClient
from leadflow.api import create_app
from leadflow.crm import CRM
from leadflow.workflow import Workflow
from test_workflow import FixtureQualifier,hot


class APITests(unittest.TestCase):
    def test_webhook_to_crm(self):
        with tempfile.TemporaryDirectory() as temp:
            flow=Workflow(CRM(Path(temp)/"db.sqlite"),FixtureQualifier(hot()))
            c=TestClient(create_app(flow))
            payload={"submission_id":"a1","contact":{"email":"demo@example.test"},
                     "enquiry":"I am the founder. Need website. Approved $5000. Start next week."}
            self.assertEqual(c.get("/health").status_code,200)
            r=c.post("/webhooks/website",json=payload)
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.json()["score"],"Hot")
            self.assertEqual(c.get("/leads/"+r.json()["lead_id"]).json()["email"],"[masked]")
            self.assertEqual(len(c.get("/outbox").json()),1)
            self.assertTrue(c.post("/webhooks/website",json=payload).json()["duplicate_event"])
            self.assertEqual(c.post("/webhooks/website",json={}).status_code,422)


if __name__=="__main__": unittest.main()
