import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import pins


class PinterestTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.fromisoformat("2026-12-07T18:15:00+00:00")
        self.slot = pins.slots(self.now, 2)[0]
        self.pin = pins.select(pins.catalog(12), [], self.slot, set())
        self.pin["link"] = self.pin["url"] + "?utm_source=pinterest"

    def test_channel_handles_are_exact(self):
        hosts = {"www.pinterest.com", "www.pinterest.fr"}
        self.assertTrue(pins.channel_handle_matches({"name":"@Eco_Balcon"}, "eco_balcon", hosts))
        self.assertTrue(pins.channel_handle_matches(
            {"externalLink":"https://www.pinterest.fr/eco_balcon/?view=profile"}, "eco_balcon", hosts))
        self.assertFalse(pins.channel_handle_matches(
            {"name":"eco_balcon", "externalLink":"https://www.pinterest.com/personal/"}, "eco_balcon", hosts))
        self.assertFalse(pins.channel_handle_matches({"name":"eco-balcon"}, "eco_balcon", hosts))

    def test_schedule_and_dst(self):
        self.assertEqual(pins.iso(self.slot), "2026-12-08T17:30:00Z")
        summer = datetime.fromisoformat("2027-07-05T07:23:00+00:00")
        self.assertEqual(pins.iso(pins.slots(summer, 2)[0]), "2027-07-06T16:30:00Z")

    def test_winter_order_and_history(self):
        self.assertEqual(self.pin["slug"], "proteger-pots-gel-balcon")
        posts = [{"status":"sent", "dueAt":pins.iso(self.now),
                  "metadata":{"url":self.pin["link"], "title":self.pin["title"]}}]
        choice = pins.select(pins.catalog(12), posts, self.slot, set())
        self.assertNotEqual(choice["url"], self.pin["url"])
        self.assertNotEqual(choice["topic"], self.pin["topic"])
        self.assertNotEqual(pins.layout(choice), pins.layout(self.pin))
        self.assertNotIn("rose-de-noel-en-pot-balcon", {p["slug"] for p in pins.catalog(7)})
        self.assertGreater(min(len(pins.catalog(m)) for m in range(1,13)), 20)

    def test_rotation_avoids_recent_topic_and_format_before_rank(self):
        def pin(slug, topic, layout, rank):
            return dict(slug=slug, url=f"https://ecobalcon.com/articles/{slug}/", title=slug,
                        topic=topic, visual_format=layout, rank=rank)
        first = pin("pot-gel", "hors-gel", "illustration", 5)
        same_topic = pin("abri", "hors-gel", "comparison", 10)
        same_layout = pin("eau", "drainage", "illustration", 10)
        fresh = pin("ail", "potager", "photo", 1)
        candidates = [first, same_topic, same_layout, fresh]
        history = [{"status": "sent", "dueAt": pins.iso(self.now),
                    "metadata": {"url": first["url"] + "?utm_source=pinterest"}}]
        self.assertEqual(pins.select(candidates, history, self.slot, set()), fresh)
        self.assertEqual(pins.select(candidates, [], self.slot, {first["url"]}), fresh)

    def test_render_both_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i, pin in enumerate([self.pin, next(p for p in pins.catalog(7) if not p["photo"])]):
                path = Path(tmp) / f"{i}.jpg"
                pins.render(pin, path, i)
                with Image.open(path) as image:
                    self.assertEqual(image.size, (1000, 1500))

    def test_publish_refuses_missing_link(self):
        draft = self.post()
        draft["metadata"]["url"] = None
        class Api:
            def post(self, *_):
                raise AssertionError("Aucune mutation en cas de lien perdu")
        with self.assertRaisesRegex(RuntimeError, "lien"):
            pins.finalize(Api(), draft, self.pin, "board", self.slot)

    def test_publish_rolls_back_unverified_schedule(self):
        changes = []
        test = self
        class Api:
            def post(self, _, payload):
                changes.append(payload)
                return test.post("scheduled", None) if len(changes) == 1 else test.post()
        with self.assertRaisesRegex(RuntimeError, "non confirmée"):
            pins.finalize(Api(), self.post(), self.pin, "board", self.slot)
        self.assertTrue(changes[-1]["saveToDraft"])

    def test_publish_verifies_confirmed_post(self):
        test = self
        class Api:
            def post(self, operation, payload):
                test.assertEqual(operation, "editPost")
                test.assertEqual(payload["dueAt"], pins.iso(test.slot))
                return test.post("scheduled")
        pins.finalize(Api(), self.post(), self.pin, "board", self.slot)

    def test_target_never_guesses_another_pinterest_account(self):
        api = pins.Buffer("demo-not-sent")
        responses = [{"account":{"organizations":[{"id":"org"}]}},
                     {"channels":[{"service":"pinterest","id":"personal","displayName":"Maxime","externalLink":"https://pinterest.com/maxime"}]}]
        with patch.dict(os.environ, {"PINTEREST_CHANNEL_ID":""}), patch.object(api, "graphql", side_effect=responses):
            with self.assertRaisesRegex(RuntimeError, "EcoBalcon unique"):
                api.target()

    def post(self, status="draft", link=True):
        return {"id":"draft-id","status":status,"dueAt":pins.iso(self.slot),
                "metadata":{"url":self.pin["link"] if link else None,
                            "title":self.pin["title"],"board":{"serviceId":"board"}},
                "assets":[{"id":"image-id"}]}


if __name__ == "__main__":
    unittest.main()
