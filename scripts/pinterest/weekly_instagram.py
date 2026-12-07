"""Plan the EcoBalcon Instagram feed alongside Pinterest, via Buffer."""
import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image, ImageOps

from crosspost import instagram
from pins import (Buffer, Meta, Request, STYLES, catalog, due_close, iso, parse_date,
                  render, report, select, slots, urlopen)

ACTIVE = {"scheduled", "sending", "sent", "error", "needs_approval"}
METADATA = {"instagram": {"type": "post", "shouldShareToFeed": True}}


def caption(pin):
    return (f"{pin['title']} 🌱\n\n{pin['desc']}\n\n"
            "Retrouve le guide complet sur ecobalcon.com.\n\n"
            "#EcoBalcon #JardinageDeBalcon #JardinageUrbain")


def topic_for_slot(candidates, pinterest, ig, slot, skip):
    recent = set(skip)
    for post in ig:
        when = parse_date(post.get("dueAt"))
        if post["status"] in ACTIVE and (when is None or when >= slot - timedelta(days=120)):
            recent.update(p["url"] for p in candidates if caption(p) == post.get("text"))
    # Reuse the known article for an already-scheduled Pinterest post, even after a retry.
    for post in pinterest:
        if post["status"] not in {"scheduled", "sending", "sent"} or not due_close(post, slot):
            continue
        link = urlsplit((post.get("metadata") or {}).get("url") or "")
        if link.scheme != "https" or link.netloc != "ecobalcon.com":
            continue
        url = f"https://ecobalcon.com{link.path}"
        match = next((p for p in candidates if p["url"] == url and url not in recent), None)
        if match:
            return match
    return select(candidates, pinterest, slot, recent)


def instagram_image(pin, file, style):
    original = file.with_name(file.stem + "-source.jpg")
    render(pin, original, style)
    with Image.open(original) as im:
        ImageOps.pad(im, (1080, 1350), method=Image.Resampling.LANCZOS,
                     color=im.getpixel((0, 0))).save(file, quality=92, optimize=True)
    original.unlink()


def verify_site(pin):
    with urlopen(Request(pin["url"], headers={"User-Agent": "EcoBalcon-Pin-Check/1.0"}), timeout=15) as page:
        parsed = Meta()
        parsed.feed(page.read(500_000).decode("utf-8-sig"))
        if page.status != 200 or page.geturl() != pin["url"] or parsed.values.get("canonical") != pin["url"]:
            raise RuntimeError("Article EcoBalcon non vérifié : aucun post Instagram créé.")


def instagram_schedule(api, org, channel, history, file, text, slot):
    matches = [p for p in history if p["status"] == "draft" and p["text"] == text]
    if len(matches) > 1:
        raise RuntimeError("Plusieurs brouillons Instagram identiques : aucune programmation.")
    draft = matches[0] if matches else api.post("createPost", dict(
        channelId=channel, schedulingType="automatic", mode="addToQueue", saveToDraft=True,
        text=text, assets=[{"image": {"id": api.upload(file, org)}}], metadata=METADATA,
    ))

    def matches_content(post):
        return post.get("text") == text and bool(post.get("assets"))

    if draft["status"] != "draft" or not matches_content(draft):
        raise RuntimeError("Brouillon Instagram conservé : légende ou visuel non confirmé.")
    queued = api.post("editPost", dict(id=draft["id"], saveToDraft=False, mode="customScheduled",
                                     schedulingType="automatic", dueAt=iso(slot)))
    if queued["status"] != "scheduled" or parse_date(queued.get("dueAt")) != slot or not matches_content(queued):
        if queued["status"] == "scheduled":
            rollback = api.post("editPost", dict(id=draft["id"], saveToDraft=True))
            if rollback["status"] != "draft":
                raise RuntimeError("Retour au brouillon non confirmé, vérifier la file Instagram avant toute relance.")
        raise RuntimeError("Programmation Instagram non confirmée.")
    return queued


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("preview", "check", "publish"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--now")
    args = parser.parse_args()
    if args.now and args.mode != "preview":
        parser.error("--now est réservé à l’aperçu.")
    now = datetime.now(timezone.utc) if not args.now else parse_date(args.now)
    if now is None or now.tzinfo is None:
        parser.error("Date ISO avec fuseau requise.")
    api, pinterest, history = None, [], []
    if args.mode != "preview":
        api = Buffer(os.environ.get("BUFFER_API_KEY"))
        org, pinterest_channel, _, _ = api.target()
        ig = instagram(api, org)
        pinterest = api.history(org, pinterest_channel)
        history = api.history(org, ig)
        report("Instagram @eco_balcon : canal vérifié dans la même organisation Buffer que Pinterest.")
    if args.mode == "check":
        return

    args.out.mkdir(parents=True, exist_ok=True)
    skip = set()
    for i, slot in enumerate(slots(now, 2)):
        if any(p["status"] in ACTIVE and due_close(p, slot) for p in history):
            report(f"{iso(slot)} : un post Instagram existe déjà sur ce créneau, aucune création.")
            continue
        pin = topic_for_slot(catalog(slot.month), pinterest, history, slot, skip)
        if not pin:
            raise RuntimeError("Aucun article de saison suffisamment distinct pour Instagram.")
        skip.add(pin["url"])
        path = args.out / (pin["slug"] + "-instagram.jpg")
        text = caption(pin)
        instagram_image(pin, path, (slot.toordinal() + i) % len(STYLES))
        path.with_suffix(".json").write_text(json.dumps({"caption": text, "due_at": iso(slot)},
                                                       ensure_ascii=False, indent=2), encoding="utf-8")
        report(f"{slot:%d/%m/%Y %H:%M} (Paris) : Instagram — {pin['title']}")
        if api:
            verify_site(pin)
            scheduled = instagram_schedule(api, org, ig, history, path, text, slot)
            history.append(scheduled)
            report(f"Instagram programmé dans Buffer : {scheduled['id']}.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit("Échec Instagram : " + " ".join(str(exc).split())[:500]) from None
