"""One-off Christmas rose post to the verified EcoBalcon Pinterest and Instagram accounts."""
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageOps

from pins import Buffer, Meta, channel_handle_matches, catalog, render, report, meta_matches, Request, urlopen

SLUG = "rose-de-noel-en-pot-balcon"
CAPTION = ("On t’a offert une rose de Noël ? 🤍 Elle se plaît dehors, dans un coin lumineux "
           "à mi-ombre et à l’abri du vent. Vérifie que le pot laisse bien l’eau s’écouler : "
           "mieux vaut éviter qu’elle stagne au fond du cache-pot.\n\n"
           "Retrouve le guide « Rose de Noël en pot » sur ecobalcon.com.\n\n"
           "#RoseDeNoël #JardinageDeBalcon #PlantesEnPot")

def instagram(api, org):
    channels = api.graphql("""query Channels($org: OrganizationId!) {
      channels(input:{organizationId:$org}) {
        id name service type externalLink isDisconnected isLocked isQueuePaused
      }
    }""", {"org": org})["channels"]
    matches = [c for c in channels if c["service"] == "instagram" and
               channel_handle_matches(c, "eco_balcon", {"www.instagram.com", "instagram.com"})]
    if len(matches) != 1:
        raise RuntimeError("Instagram @eco_balcon non identifié de façon unique dans l’organisation Buffer de Pinterest.")
    c = matches[0]
    if c["type"] == "profile" or any(c[k] for k in ("isDisconnected", "isLocked", "isQueuePaused")):
        raise RuntimeError("Instagram @eco_balcon indisponible pour la publication automatique.")
    return c["id"]

def main():
    out = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "pinterest-preview"
    out.mkdir(parents=True, exist_ok=True)
    api = Buffer(os.environ.get("BUFFER_API_KEY"))
    org, pinterest, board, name = api.target()
    ig = instagram(api, org)
    report(f"Comptes vérifiés dans la même organisation : Pinterest « {name} » et Instagram @eco_balcon.")
    pin = next(x for x in catalog(12) if x["slug"] == SLUG)
    pin["link"] = pin["url"] + "?utm_source=pinterest&utm_medium=organic_social&utm_campaign=ecobalcon&utm_content=" + SLUG
    with urlopen(Request(pin["url"],headers={"User-Agent":"EcoBalcon-Pin-Check/1.0"}),timeout=15) as page:
        document = Meta()
        document.feed(page.read(500_000).decode("utf-8-sig"))
        if page.status != 200 or page.geturl() != pin["url"] or document.values.get("canonical") != pin["url"]:
            raise RuntimeError("Lien canonique EcoBalcon non vérifié.")
    path = out / (SLUG + ".jpg")
    render(pin, path, 3)
    insta = out / (SLUG + "-instagram.jpg")
    with Image.open(path) as im:
        ImageOps.pad(im, (1080,1350), method=Image.Resampling.LANCZOS,
                     color=im.getpixel((0,0))).save(insta,quality=92,optimize=True)
    plans = [
        ("Pinterest",pinterest,path,pin["desc"],
         {"pinterest":{"boardServiceId":board,"title":pin["title"],"url":pin["link"]}},
         lambda p: meta_matches(p,pin,board)),
        ("Instagram",ig,insta,CAPTION,{"instagram":{"type":"post","shouldShareToFeed":True}},
         lambda p: p.get("text") == CAPTION and bool(p.get("assets"))),
    ]
    ready = []
    for label, channel, file, caption, metadata, validate in plans:
        matches = [p for p in api.history(org,channel) if p["text"] == caption]
        if len(matches) > 1:
            raise RuntimeError(f"{label} : plusieurs résultats, vérifier la file Buffer avant de retenter.")
        if matches and matches[0]["status"] in {"sent","scheduled","sending"}:
            if not validate(matches[0]):
                raise RuntimeError(f"{label} : un post existe déjà mais ses champs diffèrent.")
            report(f"{label} : statut Buffer {matches[0]['status']} pour {matches[0]['id']}, aucun doublon créé.")
            ready.append((label,channel,caption,matches[0],False))
            continue
        if matches and matches[0]["status"] != "draft":
            raise RuntimeError(f"{label} : un ancien essai nécessite une vérification manuelle.")
        post = matches[0] if matches else api.post("createPost", dict(
            channelId=channel,schedulingType="automatic",mode="addToQueue",saveToDraft=True,
            text=caption,assets=[{"image":{"id":api.upload(file,org)}}],metadata=metadata))
        if post["status"] != "draft" or not validate(post):
            raise RuntimeError(f"{label} : brouillon conservé, visuel ou destination non confirmés.")
        ready.append((label,channel,caption,post,True))
    # Verify both destinations and both drafts before any public write.
    for label,channel,caption,post,is_draft in ready:
        if is_draft:
            result = api.post("editPost", {"id":post["id"],"saveToDraft":False,
                                            "mode":"shareNow","schedulingType":"automatic"})
            if result["status"] not in {"scheduled","sending","sent"}:
                raise RuntimeError(f"{label} : publication immédiate non confirmée.")
            report(f"{label} : demande acceptée par Buffer ({result['status']}, {post['id']}).")
    for attempt in range(10):
        states = {}
        for label,channel,caption,post,_ in ready:
            matches = [p for p in api.history(org,channel) if p["id"] == post["id"]]
            states[label] = matches[0]["status"] if matches else "non confirmé"
        if all(status == "sent" for status in states.values()) or "error" in states.values():
            break
        if attempt != 9:
            time.sleep(8)
    report("Statuts Buffer : " + " ; ".join(f"{label} : {status}" for label,status in states.items()))
    if not all(status == "sent" for status in states.values()):
        raise RuntimeError("Les deux publications ne sont pas confirmées. Lire les statuts avant toute relance.")

if __name__ == "__main__":
    main()
