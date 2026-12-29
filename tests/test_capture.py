import tempfile
import unittest
from pathlib import Path

from leadflow.adapters import normalize_instagram, normalize_website
from leadflow.crm import CRM, IdentityConflict
from leadflow.models import Status


def instagram(event_id="ig-1", email="buyer@example.test", phone=None):
    return normalize_instagram({"id":event_id,"sender":{"id":"synthetic-user","email":email,"phone":phone},
                                "text":"Need help with our website"})


def website(event_id="web-1", email="BUYER@example.test", phone=None):
    return normalize_website({"submission_id":event_id,"contact":{"email":email,"phone":phone},
                              "enquiry":"Can we discuss development?"})


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.crm = CRM(Path(self.temp.name)/"leads.sqlite")

    def tearDown(self):
        self.temp.cleanup()

    def test_two_sources_merge_by_email(self):
        a, accepted = self.crm.capture(instagram())
        b, second = self.crm.capture(website())
        self.assertEqual(a,b)
        self.assertTrue(accepted and second)
        self.assertEqual(self.crm.count(),1)
        self.assertEqual(len(self.crm.history(a)),2)

    def test_idempotent_webhook(self):
        a, _ = self.crm.capture(instagram())
        b, accepted = self.crm.capture(instagram())
        self.assertEqual(a,b)
        self.assertFalse(accepted)
        self.assertEqual(len(self.crm.history(a)),1)

    def test_opt_out_terminal(self):
        a, _ = self.crm.capture(instagram())
        self.crm.transition(a,Status.OPTED_OUT)
        with self.assertRaises(ValueError):
            self.crm.transition(a,Status.FOLLOW_UP_SENT)

    def test_cannot_skip_scoring(self):
        a, _ = self.crm.capture(instagram())
        with self.assertRaises(ValueError):
            self.crm.transition(a,Status.FOLLOW_UP_SENT)
        self.crm.transition(a,Status.QUALIFYING)
        self.crm.transition(a,Status.SCORED)
        self.assertEqual(self.crm.get(a)["status"],Status.SCORED)

    def test_phone_merge(self):
        a,_=self.crm.capture(instagram(email=None,phone="+91 98765 43210"))
        b,_=self.crm.capture(website(email=None,phone="+919876543210"))
        self.assertEqual(a,b)

    def test_conflicting_identity_refuses_merge(self):
        a,_=self.crm.capture(instagram(email="first@example.test"))
        b,_=self.crm.capture(website(email="second@example.test",phone="+919000000000"))
        self.assertNotEqual(a,b)
        with self.assertRaises(IdentityConflict):
            self.crm.capture(website(event_id="w2",email="first@example.test",phone="+919000000000"))


if __name__ == "__main__":
    unittest.main()
