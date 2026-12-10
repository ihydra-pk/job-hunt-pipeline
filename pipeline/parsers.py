"""One parser per alert sender. Email content is untrusted data: it is only read, never followed.

A parser returns (jobs, skipped): jobs have title, company, location, url, source;
skipped counts listings that have no stable job URL.
"""
import re
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup

STEPSTONE = "info@jobagent.stepstone.de"


def links(msg):
    html = msg.get_body(preferencelist=("html",)).get_content()
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all("a", href=True):
        yield tag, urlsplit(tag["href"].strip())


def clean(text):
    return re.sub(r"[\s​‌͏\xad]+", " ", text).strip()


def strings(tag):
    return [s for s in (clean(s) for s in tag.stripped_strings) if s]


def split_remote(location):
    """Drop LinkedIn's "(On-site)/(Hybrid)/(Remote)" suffix and say whether the job is fully remote."""
    match = re.search(r"\s*\((on-site|hybrid|remote)\)$", location, re.IGNORECASE)
    kind = match[1].lower() if match else ""
    if match:
        location = location[:match.start()]
    remote = kind == "remote" or bool(re.fullmatch(r"(?i)remote|home ?office", location))
    return location, remote


def job(source, url, title, company="", location=""):
    location, remote = split_remote(location)
    return {"title": title, "company": company, "location": location, "remote": remote,
            "url": url, "source": source}


def linkedin(msg):
    best = {}
    for tag, url in links(msg):
        match = re.search(r"/jobs/view/(\d+)", url.path)
        # One job has several links; the card link carries the most text.
        if match and len(strings(tag)) > len(best.get(match[1], [])):
            best[match[1]] = strings(tag)
    jobs = []
    for job_id, text in best.items():
        company, _, location = (text[1] if len(text) > 1 else "").partition(" · ")
        jobs.append(job("LinkedIn", f"https://www.linkedin.com/jobs/view/{job_id}/", text[0], company, location))
    return jobs, 0


def indeed(msg):
    jobs, sponsored = [], 0
    for tag, url in links(msg):
        if "/pagead/clk" in url.path:
            sponsored += 1  # sponsored listings carry no job ID
            continue
        job_id = parse_qs(url.query).get("jk", [""])[0].lower()
        if "/rc/clk" not in url.path or not re.fullmatch(r"[0-9a-f]+", job_id):
            continue
        row = tag.find_parent("table") or tag
        title = clean(tag.get_text(" "))
        rest = [s for s in strings(row) if s != title and not re.fullmatch(r"\d[.,]\d.*|★+", s)]
        company, location = (rest + ["", ""])[:2]
        jobs.append(job("Indeed", f"https://{url.netloc.lower()}/viewjob?jk={job_id}", title, company, location))
    return jobs, sponsored


def greenhouse(msg):
    jobs = []
    for tag, url in links(msg):
        match = re.fullmatch(r"/jobs/([^/]+)/(\d+)/?", url.path)
        if not match:
            continue
        title = clean(tag.get_text(" "))
        # The company name is the first text after the title link.
        company = next((clean(s) for s in tag.find_all_next(string=True)
                        if clean(s) and clean(s) != title and tag not in s.parents), "")
        jobs.append(job("Other", f"https://{url.netloc.lower()}/jobs/{match[1]}/{match[2]}", title, company))
    return jobs, 0


def jobs2web(company):
    def parse(msg):
        jobs = []
        for tag, url in links(msg):
            if "/job/" not in url.path:
                continue
            title, location = clean(tag.get_text(" ")), ""
            # SPORTFIVE style: "Title - City, DE, 12345"
            match = re.fullmatch(r"(.+) - ([^-]+, [A-Z]{2}(?:, \w+)?)", title)
            if match:
                title, location = match[1], match[2]
            path = url.path.rstrip("/") + "/"
            jobs.append(job("Other", f"https://{url.netloc.lower()}{path}", title, company, location))
        return jobs, 0
    return parse


def stepstone(msg):
    """Return (cards, unfollowed). A card's url is still a tracking link.

    Only job-title links are returned: a text link directly after a company logo link.
    The other links can unsubscribe, report a job or signal interest to the employer,
    so a job offered only through "Ich bin interessiert" is returned without a URL.
    """
    cards, unfollowed = [], []
    anchors = [tag for tag, _ in links(msg)]
    footer_logos = {"Stepstone logo", "Facebook", "Instagram", "Youtube", "Twitter", "Blog"}
    for previous, tag in zip(anchors, anchors[1:]):
        logo = previous.find("img")
        if not logo or strings(previous) or logo.get("alt", "") in footer_logos or tag.find("img"):
            continue
        title = clean(tag.get_text(" "))
        url = urlsplit(tag["href"].strip())
        if not title or url.scheme != "https" or url.netloc != "click.stepstone.de":
            continue
        node = tag
        while node.parent is not None and len(strings(node)) < 3:
            node = node.parent
        text = strings(node)
        company, location = (text[text.index(title) + 1:] + ["", ""])[:2] if title in text else ("", "")
        cards.append(job("StepStone", tag["href"].strip(), title, company, location))

    interest = next((t for t in anchors if clean(t.get_text(" ")) == "Ich bin interessiert"), None)
    if interest:
        node = interest
        while node.parent is not None and len(strings(node)) < 5:
            node = node.parent
        text = strings(node)
        hello = next((i for i, s in enumerate(text) if s.startswith("Hallo ")), None)
        rest = [s for s in text[hello + 2:] if not s.startswith(("Passt ", "Beliebter Job"))] if hello is not None else []
        title, company, location = (rest + ["", "", ""])[:3]
        unfollowed.append({"title": title or str(msg["Subject"]), "company": company, "location": location})
    return cards, unfollowed


# sender address (lowercase) -> parser. StepStone is handled separately: its links need resolving.
PARSERS = {
    "jobalerts-noreply@linkedin.com": linkedin,
    "donotreply@jobalert.indeed.com": indeed,
    "notifications@us.greenhouse-jobs.com": greenhouse,
    "sportfiveg-jobnotification@noreply55.jobs2web.com": jobs2web("SPORTFIVE"),
    "worldline-jobnotification@noreply2.jobs2web.com": jobs2web("Worldline"),
}
