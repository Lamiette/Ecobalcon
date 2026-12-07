import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from PIL import Image

from pins import catalog, iso, slots
from weekly_instagram import caption, instagram_image, instagram_schedule, topic_for_slot


class WeeklyInstagramTests(unittest.TestCase):
    def setUp(self):
        self.slot = slots(datetime.fromisoformat("2026-12-10T09:00:00+01:00"), 2)[0]
        self.candidates = catalog(12)
        self.pin = next(p for p in self.candidates if p["slug"] == "proteger-pots-gel-balcon")

    def test_completed_pinterest_slot_supplies_its_topic(self):
        history = [{"status": "scheduled", "dueAt": iso(self.slot),
                    "metadata": {"url": self.pin["url"] + "?utm_source=pinterest"}}]
        self.assertEqual(topic_for_slot(self.candidates, history, [], self.slot, set()), self.pin)

    def test_instagram_topic_is_not_reused_recently(self):
        history = [{"status": "sent", "dueAt": "2026-12-05T17:30:00Z", "text": caption(self.pin)}]
        self.assertNotEqual(topic_for_slot(self.candidates, [], history, self.slot, set()), self.pin)

    def test_render_has_instagram_dimensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ig.jpg"
            instagram_image(self.pin, path, 0)
            with Image.open(path) as im:
                self.assertEqual(im.size, (1080, 1350))
            self.assertEqual(list(Path(tmp).iterdir()), [path])

    def test_reuses_draft_and_checks_exact_scheduled_time(self):
        text = caption(self.pin)
        slot = self.slot
        draft = {"id": "test", "status": "draft", "text": text, "assets": [{"id": "test-image"}]}
        calls = []
        class Api:
            def post(self, method, data):
                calls.append((method, data))
                return dict(draft, status="scheduled", dueAt=iso(slot))
        result = instagram_schedule(Api(), "org", "ig", [draft], Path("not-read.jpg"), text, slot)
        self.assertEqual(result["status"], "scheduled")
        self.assertEqual(calls, [("editPost", dict(id="test", saveToDraft=False, mode="customScheduled",
                                                  schedulingType="automatic", dueAt=iso(slot)))])

    def test_unverified_time_rolls_back(self):
        text = caption(self.pin)
        draft = {"id": "test", "status": "draft", "text": text, "assets": [{"id": "test-image"}]}
        calls = []
        class Api:
            def post(self, method, data):
                calls.append(data)
                return draft if len(calls) == 2 else dict(draft, status="scheduled", dueAt="2026-12-12T12:00:00Z")
        with self.assertRaisesRegex(RuntimeError, "non confirmée"):
            instagram_schedule(Api(), "org", "ig", [draft], Path("not-read.jpg"), text, self.slot)
        self.assertTrue(calls[1]["saveToDraft"])
