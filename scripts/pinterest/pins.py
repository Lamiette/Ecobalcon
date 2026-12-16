"""Generate and queue French EcoBalcon Pins. No credentials in the repository."""
import argparse
import base64
import hashlib
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from zoneinfo import ZoneInfo
from visuals import layout, render

ROOT = Path(__file__).resolve().parents[2]
BASE = "https://ecobalcon.com"
PARIS = ZoneInfo("Europe/Paris")
PLAN = json.loads((Path(__file__).with_name("editorial.json")).read_text())
MONTHS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
STYLES = [("#f5ecda","#203e32","#d6a25f"),("#dce8e7","#153e4c","#81a9a9"),
          ("#f4dfd4","#54291e","#ce805f"),("#e6eedb","#294238","#9bab76")]
FIELDS = """id text dueAt status assets { id }
metadata { ... on PinterestPostMetadata { url title board { serviceId } } }"""


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD", (s or "").lower())
                   if c.isascii() and c.isalnum())


def channel_handle_matches(channel, handle, hosts):
    """Match the actual handle; Buffer can omit externalLink on some networks."""
    expected = handle.strip().lstrip("@").casefold()
    if not expected or not re.fullmatch(r"[a-z0-9._-]+", expected):
        return False
    name = (channel.get("name") or "").strip().lstrip("@").casefold()
    url = urlsplit(channel.get("externalLink") or "")
    path = url.path.strip("/").split("/")
    if url.hostname in hosts and len(path) == 1 and path[0]:
        return path[0].casefold() == expected
    return name == expected


def shorten(text, size):
    return text if len(text) <= size else text[:size-1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


class Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and a.get("property", "").startswith("og:"):
            self.values[a["property"]] = " ".join((a.get("content") or "").split())
        if tag == "link" and a.get("rel") == "canonical":
            self.values["canonical"] = a.get("href")


def catalog(month, root=ROOT):
    data = {}
    for elem in ET.parse(root / "sitemap.xml").getroot().findall(".//{*}loc"):
        match = re.fullmatch(r"https://ecobalcon\.com/articles/([a-z0-9-]+)/", elem.text or "")
        if not match:
            continue
        slug = match[1]
        parser = Meta()
        parser.feed((root / "articles" / slug / "index.html").read_text(encoding="utf-8-sig"))
        meta = parser.values
        feature = PLAN["featured"].get(slug, {})
        seasonal = feature.get("months", [])
        if not seasonal:
            month_hint = re.search(r"(?:en-|faire-en-)(" + "|".join(norm(m) for m in MONTHS) + r")(?:-|$)", slug)
            if month_hint:
                seasonal = [list(map(norm, MONTHS)).index(month_hint[1]) + 1]
            elif re.search("tomat|courgett|concombr|poivron|haricot|basilic|plein-soleil", slug):
                seasonal = [4, 5, 6, 7, 8, 9]
        if seasonal and month not in seasonal:
            continue
        title = feature.get("title", meta.get("og:title", "").removesuffix(" | EcoBalcon"))
        desc = feature.get("description", meta.get("og:description", ""))
        if meta.get("canonical") != elem.text or not title or len(desc) < 35:
            continue
        data[slug] = dict(slug=slug, title=shorten(title, 95), desc=shorten(desc, 480),
                          url=elem.text, rank=2 if feature.get("title") else int(bool(seasonal)),
                          photo=feature.get("photo"), credit=feature.get("credit"),
                          visual_title=feature.get("visual_title"),
                          visual_motif=feature.get("visual_motif"),
                          visual_steps=feature.get("visual_steps"), visual_format=feature.get("visual_format"),
                          visual_choices=feature.get("visual_choices"), visual_note=feature.get("visual_note"),
                          instagram_text=feature.get("instagram_text"), topic=topic_for(slug))
    return list(data.values())


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def slots(now, count):
    local = now.astimezone(PARIS)
    times = [(local + timedelta(days=n)).replace(hour=18, minute=30, second=0, microsecond=0)
             for n in range(10)]
    return [t for t in times if t.weekday() in (1, 5) and
            t.astimezone(timezone.utc) >= now.astimezone(timezone.utc) + timedelta(hours=2)][:count]


def parse_date(s):
    try:
        return datetime.fromisoformat((s or "").replace("Z", "+00:00"))
    except ValueError:
        return None


def topic_for(slug):
    explicit = PLAN["featured"].get(slug, {}).get("topic")
    if explicit:
        return explicit
    for theme, words in (
        ("drainage", r"arroser|arrosage|drainage|pluie|humide|eau"),
        ("hors-gel", r"hors-gel|hivern|gel|froid"),
        ("substrat", r"compost|terreau|rempoter|paillage"),
        ("amenagement", r"ombre|vent|amenage|materiel|intimite|pot-trop"),
        ("potager", r"tomate|cultiv|potager|semis|legumes|graines"),
    ):
        if re.search(words, slug):
            return theme
    return slug


def select(candidates, history, slot, skip):
    cutoff = slot.astimezone(timezone.utc) - timedelta(days=120)
    used_urls, used_titles = set(skip), set()
    recent = []
    by_url = {p["url"]: p for p in candidates}
    for item in history:
        if item["status"] in ("scheduled", "sending", "sent", "error", "needs_approval"):
            due = parse_date(item.get("dueAt"))
            if due and due < cutoff:
                continue
            meta = item.get("metadata") or {}
            url = (meta.get("url") or "").split("?")[0]
            used_urls.add(url)
            used_titles.add(norm(meta.get("title")))
            if (item["status"] in ("scheduled", "sending", "sent") and due and
                    slot - timedelta(days=14) <= due < slot and url.startswith(BASE + "/articles/")):
                slug = url.rstrip("/").rsplit("/", 1)[-1]
                prior = by_url.get(url) or PLAN["featured"].get(slug, {})
                recent.append((due, prior.get("topic") or topic_for(slug), layout(prior)))
    choices = [p for p in candidates if p["url"] not in used_urls and norm(p["title"]) not in used_titles]
    if not choices:
        return None
    recent.sort(reverse=True)
    previous = [layout(p) for p in candidates if p["url"] in skip]
    themes = {theme for _, theme, _ in recent[:3]}
    themes.update(p.get("topic", p["slug"]) for p in candidates if p["url"] in skip)
    last = previous[0] if len(previous) == 1 else recent[0][2] if recent else None

    def score(p):
        return (p.get("topic", p["slug"]) in themes, layout(p) == last, -p["rank"],
                hashlib.sha256(f"{slot.date()}:{p['slug']}".encode()).hexdigest())

    return min(choices, key=score)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Buffer:
    def __init__(self, token):
        if not token:
            raise RuntimeError("Secret GitHub BUFFER_API_KEY manquant.")
        self.token = token
        self.http = build_opener(NoRedirect())

    def request(self, url, body, headers):
        headers["Authorization"] = f"Bearer {self.token}"
        try:
            with self.http.open(Request(url, data=body, headers=headers), timeout=45) as res:
                return json.load(res)
        except Exception as exc:
            code = getattr(exc, "code", "réseau")
            raise RuntimeError(f"Requête Buffer interrompue ({code}). Vérifier la file avant de relancer.") from None

    def graphql(self, query, variables=None):
        data = self.request("https://api.buffer.com",
                            json.dumps(dict(query=query, variables=variables or {})).encode(),
                            {"Content-Type": "application/json"})
        if data.get("errors") or not data.get("data"):
            raise RuntimeError("Erreur GraphQL Buffer : " + str([e.get("message", "") for e in data.get("errors", [])])[:420])
        return data["data"]

    def target(self):
        target = os.environ.get("PINTEREST_CHANNEL_ID", "").strip()
        handle = PLAN.get("pinterest_handle")
        hosts = {"pinterest.com", "www.pinterest.com", "pinterest.fr", "www.pinterest.fr", "fr.pinterest.com"}
        board_name = os.environ.get("PINTEREST_BOARD_NAME", "").strip() or PLAN["board"]
        orgs = self.graphql("{ account { organizations { id } } }")["account"]["organizations"]
        channels = []
        for org in orgs:
            result = self.graphql("""query Channels($org: OrganizationId!) {
              channels(input:{organizationId:$org}) {
                id name displayName externalLink service isDisconnected isLocked isQueuePaused
                metadata { ... on PinterestMetadata { boards { name serviceId } } }
              } }""", {"org": org["id"]})
            for channel in result["channels"]:
                if channel["service"] != "pinterest":
                    continue
                if target:
                    verified = channel["id"] == target
                elif handle:
                    verified = channel_handle_matches(channel, handle, hosts)
                else:
                    verified = norm(channel.get("displayName")) == "ecobalcon" or any(
                        channel_handle_matches(channel, h, hosts) for h in ("ecobalcon", "eco_balcon"))
                if verified:
                    channels.append((org["id"], channel))
        if len(channels) != 1:
            raise RuntimeError("Impossible d’identifier un compte Pinterest EcoBalcon unique dans Buffer. Vérifier la connexion ou renseigner PINTEREST_CHANNEL_ID.")
        org, channel = channels[0]
        if any(channel[k] for k in ("isDisconnected", "isLocked", "isQueuePaused")):
            raise RuntimeError("Canal EcoBalcon déconnecté, verrouillé ou mis en pause dans Buffer.")
        boards = [b for b in (channel["metadata"] or {}).get("boards", []) if norm(b["name"]) == norm(board_name)]
        if len(boards) != 1:
            raise RuntimeError("Tableau Pinterest introuvable ou ambigu. Vérifier PINTEREST_BOARD_NAME dans GitHub.")
        return org, channel["id"], boards[0]["serviceId"], boards[0]["name"]

    def history(self, org, channel):
        result, cursor = [], None
        while True:
            page = self.graphql(f"""query History($org: OrganizationId!, $channel: ChannelId!, $cursor: String) {{
               posts(first: 50, after:$cursor, input:{{organizationId:$org, filter:{{channelIds:[$channel], status:[draft,needs_approval,scheduled,sending,sent,error]}}}}) {{
                 edges {{ node {{ {FIELDS} }} }} pageInfo {{hasNextPage endCursor}}
               }} }}""", {"org":org, "channel":channel, "cursor":cursor})["posts"]
            result.extend(e["node"] for e in page["edges"])
            if not page["pageInfo"]["hasNextPage"]:
                return result
            following = page["pageInfo"]["endCursor"]
            if not following or following == cursor:
                raise RuntimeError("Historique Buffer incomplet : publication interrompue.")
            cursor = following

    def upload(self, path, org):
        body = path.read_bytes()
        meta = ",".join(k + " " + base64.b64encode(v.encode()).decode()
                        for k, v in (("filename",path.name), ("organizationId",org)))
        res = self.request("https://uploads.buffer.com/uploads", body, {
            "Content-Type":"application/offset+octet-stream","Tus-Resumable":"1.0.0",
            "Upload-Length":str(len(body)),"Upload-Metadata":meta})
        if res.get("status") != "ready" or not res.get("id"):
            raise RuntimeError("Image non confirmée dans Buffer.")
        return res["id"]

    def post(self, operation, value):
        typ = "CreatePostInput" if operation == "createPost" else "EditPostInput"
        data = self.graphql(f"""mutation Pin($data:{typ}!) {{
            {operation}(input:$data) {{
               __typename ... on PostActionSuccess {{post {{ {FIELDS} }} }}
               ... on MutationError {{message}}
            }} }}""", {"data":value})[operation]
        if not data or data.get("__typename") != "PostActionSuccess" or not data.get("post"):
            raise RuntimeError("Épingle refusée par Buffer : " + str((data or {}).get("message", "réponse inattendue"))[:320])
        return data["post"]


def meta_matches(post, pin, board):
    meta = post.get("metadata") or {}
    return (meta.get("url") == pin["link"] and meta.get("title") == pin["title"]
            and (meta.get("board") or {}).get("serviceId") == board and bool(post.get("assets")))


def due_close(post, slot):
    due = parse_date(post["dueAt"])
    return due is not None and abs((due - slot).total_seconds()) < 3600


def finalize(api, draft, pin, board, slot):
    if draft["status"] != "draft" or not meta_matches(draft, pin, board):
        raise RuntimeError("Brouillon conservé : Buffer n’a pas confirmé le lien, le visuel ou le tableau.")
    posted = api.post("editPost", dict(id=draft["id"], saveToDraft=False, mode="customScheduled",
                                     schedulingType="automatic", dueAt=iso(slot)))
    if posted["status"] != "scheduled" or not meta_matches(posted,pin,board) or parse_date(posted["dueAt"]) != slot:
        if posted["status"] == "scheduled":
            rollback = api.post("editPost", {"id":draft["id"], "saveToDraft":True})
            if rollback["status"] != "draft":
                raise RuntimeError("Vérifier et mettre en pause l’épingle dans Buffer : retour en brouillon non confirmé.")
        raise RuntimeError("Programmation non confirmée. Vérifier la file Buffer.")


def report(value):
    print(value)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as file:
            file.write(value + "\n\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("preview","check","draft","publish"), default="preview")
    parser.add_argument("--out", type=Path, default=Path("pinterest-preview"))
    parser.add_argument("--now", help="Date ISO avec fuseau; aperçu uniquement.")
    args = parser.parse_args()
    if args.now and args.mode != "preview":
        parser.error("--now est réservé à l’aperçu.")
    now = datetime.now(timezone.utc) if not args.now else parse_date(args.now)
    if now is None or now.tzinfo is None:
        parser.error("Date ISO avec fuseau requise.")
    api, history = None, []
    if args.mode != "preview":
        api = Buffer(os.environ.get("BUFFER_API_KEY"))
        org, channel, board, name = api.target()
        history = api.history(org, channel)
        report(f"Canal EcoBalcon trouvé, tableau « {name} », historique Buffer lu.")
    if args.mode == "check":
        return
    args.out.mkdir(parents=True, exist_ok=True)
    skip = set()
    for i, slot in enumerate(slots(now, 1 if args.mode == "draft" else 2)):
        if any(p["status"] in ("scheduled","sending","sent","error","needs_approval") and due_close(p,slot) for p in history):
            report(f"{iso(slot)} : un post existe déjà sur ce créneau, aucune création.")
            continue
        pin = select(catalog(slot.month), history, slot, skip)
        if not pin:
            raise RuntimeError("Aucun article de saison suffisamment distinct : créneau laissé vide.")
        skip.add(pin["url"])
        slug = pin["slug"]
        pin["link"] = pin["url"] + "?utm_source=pinterest&utm_medium=organic_social&utm_campaign=ecobalcon&utm_content=" + slug
        filename = args.out / (slug + ".jpg")
        render(pin, filename, (slot.toordinal() + i) % len(STYLES))
        report(f"{slot:%d/%m/%Y %H:%M} (Paris) : {pin['title']} — {pin['link']}")
        (args.out / (slug + ".json")).write_text(json.dumps(pin, ensure_ascii=False, indent=2),encoding="utf-8")
        if not api:
            continue
        # Do not let redirects silently lead to another site or article.
        with urlopen(Request(pin["url"], headers={"User-Agent":"EcoBalcon-Pin-Check/1.0"}),timeout=15) as page:
            if page.status != 200 or page.geturl() != pin["url"]:
                raise RuntimeError("Lien EcoBalcon non vérifié : aucune épingle envoyée.")
            document = Meta()
            document.feed(page.read(500_000).decode("utf-8-sig"))
            if document.values.get("canonical") != pin["url"]:
                raise RuntimeError("Lien canonique EcoBalcon non vérifié : aucune épingle envoyée.")
        drafts = [p for p in history if p["status"] == "draft" and
                  (p.get("metadata") or {}).get("title") == pin["title"] and p["text"] == pin["desc"]]
        if len(drafts) > 1:
            raise RuntimeError("Plusieurs brouillons identiques : aucune programmation.")
        draft = drafts[0] if drafts else api.post("createPost", dict(
            channelId=channel, schedulingType="automatic", mode="addToQueue", saveToDraft=True,
            text=pin["desc"], assets=[{"image":{"id":api.upload(filename,org)}}],
            metadata={"pinterest":{"boardServiceId":board,"title":pin["title"],"url":pin["link"]}}))
        if draft["status"] != "draft" or not meta_matches(draft, pin, board):
            raise RuntimeError("Brouillon conservé : Buffer n’a pas confirmé le lien, le visuel ou le tableau.")
        if args.mode == "draft":
            report(f"Brouillon vérifié, non publié (Buffer : {draft['id']}).")
            return
        finalize(api,draft,pin,board,slot)
        report(f"Programmée dans Buffer : {draft['id']}.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Workflow commands or secrets must never be echoed as executable log lines.
        print("Échec : " + " ".join(str(exc).split())[:550], file=sys.stderr)
        sys.exit(1)
