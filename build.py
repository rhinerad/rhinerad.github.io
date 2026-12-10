"""Build the site from the demos' result files. Numbers are read from those files, never typed in.

    python build.py            # demo repos are looked for next to this repo (../insurance-intake-demo, ...)
    python build.py --root DIR # or in DIR

Writes index.html (front page), work/*.html (one click-through per demo), media/ (each demo's
recording, chart and replay images), img/wrong/ (stills cut from the recordings, needs ffmpeg once)
and numbers-used.json (every number used, with the file and key it was read from).
"""
import argparse
import html
import json
import shutil
import subprocess
from pathlib import Path

from sitedata import GH, HERE, REPOS, Sourced, check_inputs, facts, g, money, secs

E = html.escape
SB = "results/scoreboard.json"
PAGES = {"intake": "documents", "inbox": "inbox", "knowledge": "questions", "upkeep": "upkeep"}

# Stills for "What happens when the AI is wrong", cut from the demos' own recordings.
# (demo, recording, second, ffmpeg crop or None, output name)
STILLS = [
    ("intake", "docs/demo.mp4", 32, None, "review.jpg"),
    ("inbox", "docs/demo.gif", 30, "960:450:0:170", "draft-only.jpg"),
    ("knowledge", "docs/demo.mp4", 51, None, "refusal.jpg"),
    ("intake", "docs/demo.mp4", 58, "1440:300:0:0", "audit-log.jpg"),
]

# Captions for the two recordings that have no words burned in. They describe what is on screen;
# they carry no results. (The intake and inbox recordings have their captions burned into the picture.)
CAPTIONS = {
    "knowledge": [
        (0, 5, "Lena, who handles certificates, asks when a late-afternoon rush certificate will go out."),
        (5, 30, "It searches only the office's own documents. This recording ran while another job shared the graphics card, so answers here are slower than usual."),
        (30, 36, "The answer comes with its source: the certificate procedure, page 2, with the passage highlighted."),
        (36, 45, "A question the documents don't cover. It says so, and names who to ask."),
        (45, 54, "Kayla, in marketing, asks about pay. Declined: nothing from the HR folder is shown to her."),
        (54, 72, "Teresa, the office manager, asks which carrier takes a remodeling contractor."),
        (72, 78, "This answer is wrong. It cites an out-of-date spreadsheet. Teresa presses 'This was wrong' and adds a note."),
        (78, 90, "The admin view lists questions nobody could answer and answers staff flagged, so the source can be fixed."),
    ],
    "upkeep": [
        (0, 6, "A maintenance drill for the sample agency: the AI vendor retires the model behind two assistants."),
        (6, 18, "Step 1: today's model is checked against the office's saved test items. Every check passes. This is the bar."),
        (18, 30, "Step 2: the replacement model is tried on the test bench. Red lines: it fails, so it is held back. Staff never see it."),
        (30, 54, "Step 3: first a rewritten prompt (not enough), then a different model. It goes live only when every check passes."),
        (54, 66, "The status page the office can open any time."),
        (66, 84, "The one-page monthly report for the owner."),
        (84, 97, "Caught before staff saw it, fixed, and reported in plain English."),
    ],
}


def vtt(cues):
    def t(s):
        return f"00:{s // 60:02d}:{s % 60:02d}.000"
    return "WEBVTT\n\n" + "\n".join(f"{i}\n{t(a)} --> {t(b)}\n{txt}\n" for i, (a, b, txt) in enumerate(cues, 1))


def page(title, body, depth=1, desc=""):
    up = "../" * depth
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)} · Rhine</title>
<meta name="description" content="{E(desc)}">
<link rel="stylesheet" href="{up}style.css">
</head>
<body>
<header class="wrap"><nav><a class="name" href="{up}index.html">Rhine</a><ul>
<li><a href="{up}work/documents.html">Documents</a></li><li><a href="{up}work/inbox.html">Inbox</a></li>
<li><a href="{up}work/questions.html">Staff questions</a></li><li><a href="{up}work/upkeep.html">Monthly upkeep</a></li>
<li><a href="{up}index.html#contact">Contact</a></li></ul></nav></header>
<main class="wrap" style="padding-top:28px;padding-bottom:40px">
{body}
</main>
<footer><div class="wrap">Rhine · Knoxville, TN · All office data on this site is invented sample data. No trackers or cookies on this site.</div></footer>
<script>
/* Case picker: show one recorded case at a time. Without JavaScript every case is shown. */
document.querySelectorAll('[data-picker]').forEach(function(p){{
  var btns=p.querySelectorAll('button'), panes=document.querySelectorAll('[data-case]');
  function show(i){{btns.forEach(function(b,j){{b.setAttribute('aria-pressed',i===j)}});
    panes.forEach(function(x,j){{x.hidden=i!==j}});}}
  btns.forEach(function(b,i){{b.addEventListener('click',function(){{show(i)}})}});
  var h=parseInt((location.hash.match(/case-(\\d+)/)||[])[1]||'1',10)-1; show(h>=0&&h<btns.length?h:0);
}});
</script>
</body>
</html>
"""


def recording(key, rel, caption, depth=1):
    up = "../" * depth
    src = f"{up}media/{key}/{Path(rel).name}"
    if rel.endswith(".mp4"):
        track = f'<track kind="captions" srclang="en" label="English" src="{up}media/{key}/captions.vtt" default>' if key in CAPTIONS else ""
        player = f'<video controls muted playsinline preload="metadata" src="{src}">{track}</video>'
    else:
        player = f'<img class="shot" src="{src}" alt="Screen recording" loading="lazy">'
    return f'<figure class="rec" style="margin:0 0 22px">{player}<figcaption>{caption}</figcaption></figure>'


def fix_enc(t):
    """One recorded draft has a mis-encoded apostrophe (U+FFFD); show it as an apostrophe."""
    return t.replace(chr(0xFFFD), "'")


def picker(labels):
    b = "".join(f'<button type="button" aria-pressed="false">{lab}</button>' for lab in labels)
    return f'<div class="picker" data-picker>{b}</div>'


def pill(ok, yes="right", no="wrong"):
    return f'<span class="pill {"ok" if ok else "no"}">{yes if ok else no}</span>'


def repo_link(key, text="The code, full results and limits"):
    return f'<p class="note"><a href="{GH}{REPOS[key]}">{text}: github.com/rhinerad/{REPOS[key]}</a></p>'


# ---------------------------------------------------------------------------------------------- assets

def copy_assets(src, out):
    media = out / "media"
    for key, repo in REPOS.items():
        d = media / key
        d.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src.path(key, "docs/scoreboard.png"), d / "scoreboard.png")
        rec = rec_file(src, key)
        shutil.copyfile(src.path(key, rec), d / Path(rec).name)
        if key in CAPTIONS:
            (d / "captions.vtt").write_text(vtt(CAPTIONS[key]), encoding="utf-8", newline="\n")
    rd = media / "intake" / "replay"
    rd.mkdir(exist_ok=True)
    for doc in src.json("intake", "results/replay/index.json")["documents"]:
        shutil.copyfile(src.path("intake", f"results/replay/{doc['image']}"), rd / doc["image"])
    wrong = out / "img" / "wrong"
    wrong.mkdir(parents=True, exist_ok=True)
    ff = shutil.which("ffmpeg")
    for key, rel, sec, crop, name in STILLS:
        target = wrong / name
        if not ff:
            if not target.exists():
                raise SystemExit(f"ffmpeg is needed once to cut {target.name} from {REPOS[key]}/{rel}")
            continue
        vf = (f"crop={crop}," if crop else "") + "scale='min(960,iw)':-2"
        subprocess.run([ff, "-v", "error", "-y", "-ss", str(sec), "-i", str(src.path(key, rel)), "-frames:v", "1",
                        "-vf", vf, "-q:v", "4", str(target)], check=True)


def rec_file(src, key):
    """The demo's recording: the MP4 when there is one (smaller, can carry captions), else the GIF."""
    return "docs/demo.mp4" if src.path(key, "docs/demo.mp4").exists() else "docs/demo.gif"


# ------------------------------------------------------------------------------------------ front page

def tiles(F, src):
    t = []
    t.append(("documents", "Paperwork in, tracking sheet out",
              "Certificates, declarations pages and applications, as PDFs, office scans or phone photos, read into the agency's tracking sheet. Expiring and low-limit certificates are flagged.",
              f'{g(F["intake_strict_escaped"])} <small>wrong fields got past review</small>',
              f'in {g(F["intake_docs"])} test documents at the strict review setting, with a person checking {g(F["intake_strict_review"])}% of fields. Before review, {g(F["intake_all_right"])}% of documents had every field right.',
              "A person checks every field it is unsure of, and approves each document before it reaches the sheet."))
    t.append(("inbox", "The shared inbox",
              "Sorts each email into a pile, saves a draft reply for a person to send, and alerts the claims advocate the moment a claim arrives.",
              f'{g(F["inbox_claims_missed"])} of {g(F["inbox_claims"])} <small>claims missed</small>',
              f'on {g(F["inbox_emails"])} held-out sample emails. {g(F["inbox_ready"])}% of reply drafts were ready to send as written; the rest give staff a head start.',
              "A person sends every reply. The assistant can label and save drafts, nothing else: it cannot send, forward or delete."))
    t.append(("questions", "Staff questions",
              "Staff ask in plain English and get the answer from the office's own procedures and carrier guides, with the page it came from.",
              f'{g(F["kn_correct"])}% <small>answered right, with the right source</small>',
              f'on {g(F["kn_answerable"])} held-out staff questions, running on one office PC. {g(F["kn_leaks"])} restricted documents shown to the wrong person.',
              "Every answer shows its source page and date, so a person can check it; a wrong answer can be flagged in one click."))
    t.append(("upkeep", "Monthly upkeep",
              "AI vendors retire models. When that happened in this drill, the replacement was tested on the office's own saved examples before anyone used it.",
              f'{g(F["up_detect_min"])} <small>minutes to catch a bad model swap</small>',
              f'from the swap to the automatic check flagging it, before any staff member saw an answer from it. The owner gets a one-page report each month.',
              f'Estimate, not a measurement: {g(F["up_estimate"])} {E(F["up_estimate_label"])} ({E(F["up_estimate_basis"])}).'))
    out = []
    for slug, title, what, big, detail, checks in t:
        out.append(f'''<div class="card case">
      <h3>{E(title)}</h3><p>{E(what)}</p>
      <div class="big">{big}</div><p>{detail}</p>
      <p class="checks">{checks}</p>
      <a class="go" href="work/{slug}.html">Click through it &rarr;</a></div>''')
    return "\n    ".join(out)


def wrong_cards(F):
    cards = [
        ("review.jpg", "Review screen", "documents",
         "Fields it is unsure of turn amber. A person checks them against the page, then approves the document. Nothing reaches the tracking sheet before that."),
        ("draft-only.jpg", "Draft-only", "inbox",
         f'Replies wait in Drafts for a person. The assistant has no permission to send, forward, move or delete mail: after the live run of {g(F["inbox_live_emails"])} emails, it had sent {g(F["inbox_live_sent"])}.'),
        ("refusal.jpg", "Refusal", "questions",
         "Asked about pay by someone outside HR, it declines and shows nothing from that folder. When the documents don't cover a question, it says so and names who to ask."),
        ("audit-log.jpg", "Audit log", "documents",
         "Every accept, change and approval is logged with who did it and what the value was before. The inbox assistant logs every action it takes the same way."),
    ]
    return "\n    ".join(f'''<div class="card case">
      <a href="work/{slug}.html"><img class="shot" src="img/wrong/{img}" alt="{E(title)} screenshot from the demo recording" loading="lazy" style="height:190px;object-fit:cover;object-position:top"></a>
      <h3>{E(title)}</h3><p>{E(txt)}</p></div>''' for img, title, slug, txt in cards)


def cloud_cards(src):
    """Local and cloud side by side, per job, from each demo's scoreboard."""
    jobs = []
    s = lambda *k: src.num("intake", SB, "systems", *k)
    jobs.append(dict(slug="documents", title="Documents", local=src.num("intake", SB, "labels", "lora"),
                     cloud=src.num("intake", "results/cloud_spend.json", "model"), where="office PC with a graphics card",
                     rows=[("Documents with every field right", s("lora", "all_right"), s("cloud", "all_right"), "%", True)],
                     sec=(s("lora", "median_seconds"), s("cloud", "median_seconds"), "per document"),
                     cost=(s("lora", "cost_per_1000"), s("cloud", "cost_per_1000"), "documents")))
    s = lambda *k: src.num("inbox", SB, "systems", *k)
    jobs.append(dict(slug="inbox", title="Inbox", local=s("lora", "model"), cloud=s("cloud", "model"), where="office PC with a graphics card",
                     rows=[("Emails sorted into the right pile", s("lora", "category_accuracy"), s("cloud", "category_accuracy"), "%", True),
                           ("Drafts ready to send as written", s("lora", "ready_to_send"), s("cloud", "ready_to_send"), "%", False)],
                     sec=(s("lora", "median_seconds"), s("cloud", "median_seconds"), "per email"),
                     cost=(s("lora", "usd_per_1000"), s("cloud", "usd_per_1000"), "emails")))
    s = lambda *k: src.num("knowledge", SB, "systems", *k)
    jobs.append(dict(slug="questions", title="Staff questions", local=s("large", "model"), cloud=s("cloud", "model"), where="office PC with a graphics card",
                     rows=[("Answered right with the right source", s("large", "correct_with_source"), s("cloud", "correct_with_source"), "%", True)],
                     sec=(s("large", "median_seconds_answered"), s("cloud", "median_seconds_answered"), "per answer"),
                     cost=(s("large", "cost_per_1000"), s("cloud", "cost_per_1000"), "questions")))
    s = lambda *k: src.num("upkeep", SB, "local_vs_cloud", *k)
    fixed = src.num("upkeep", SB, "jobs", "email", 2, "stage")
    jobs.append(dict(slug="upkeep", title="Upkeep drill (plumbing front-desk test items)",
                     local=fixed.split("(")[-1].rstrip(")"), cloud=s("email", "cloud_measured", "model"), where="processor only, no graphics card",
                     rows=[("Emails needing no correction", s("email", "no_correction"), s("email", "cloud_measured", "no_correction"), "%", True),
                           ("Documents needing no correction", s("docs", "no_correction"), s("docs", "cloud_measured", "no_correction"), "%", True)],
                     sec=(s("email", "seconds"), s("email", "cloud_measured", "seconds"), "per email"),
                     cost=(s("email", "local_per_1000"), s("email", "cloud_measured", "per_1000"), "emails")))
    cards, tally = [], dict(measures=0, cloud_better=0, tie=0, local_better=0, local_faster=0, local_cheaper=0)
    for j in jobs:
        trs = []
        for label, lv, cv, unit, main in j["rows"]:
            tally["measures"] += 1
            tally["cloud_better" if cv > lv else "local_better" if lv > cv else "tie"] += 1
            trs.append(f'<tr><td>{E(label)}</td><td class="{"win" if lv > cv else ""}">{g(lv)}{unit}</td><td class="{"win" if cv > lv else ""}">{g(cv)}{unit}</td></tr>')
        ls, cs, per = j["sec"]
        tally["local_faster"] += ls < cs
        trs.append(f'<tr><td>Seconds {per} (median)</td><td class="{"win" if ls < cs else ""}">{secs(ls)}</td><td class="{"win" if cs < ls else ""}">{secs(cs)}</td></tr>')
        lc, cc, things = j["cost"]
        tally["local_cheaper"] += lc < cc
        trs.append(f'<tr><td>Running cost per 1,000 {things}</td><td class="{"win" if lc < cc else ""}">{money(lc)}</td><td class="{"win" if cc < lc else ""}">{money(cc)}</td></tr>')
        trs.append('<tr><td>Who sees the text</td><td>Stays on the office computer</td><td>Sent to the AI provider, under the office\'s own account</td></tr>')
        cards.append(f'''<div class="card"><h3>{E(j["title"])}</h3>
      <p class="note">In your building: {E(j["local"])}, {E(j["where"])}. Cloud: {E(j["cloud"])}.</p>
      <div class="scroll"><table class="vs"><tr><th></th><th>In your building</th><th>Cloud</th></tr>
      {"".join(trs)}</table></div><a class="go" href="work/{j["slug"]}.html">Full comparison &rarr;</a></div>''')
    n = len(jobs)
    lead = (f'Every demo was run both ways on the same held-out test items. The cloud model scored higher on {tally["cloud_better"]} of the '
            f'{tally["measures"]} quality measures below' + (f' and tied on {tally["tie"]}' if tally["tie"] else '') +
            (f', the local model on {tally["local_better"]}' if tally["local_better"] else '') +
            f'. The local model was faster in {tally["local_faster"]} of {n} jobs and cost less to run in {tally["local_cheaper"]} of {n}. '
            'In your building, documents never leave the office, but you pay for the computer and its upkeep, which these running costs leave out. '
            'Which is right depends on the job and on who may see the data; I set up either.')
    return "\n    ".join(cards), lead


def more_work(out):
    """Earlier demos, with their numbers read from their own scoreboards as before."""
    root = HERE.parent
    img = out / "img"

    def card(repo, title, blurb, stats, image=None, tags=()):
        p = ['<div class="card case">']
        if image:
            p.append(f'<a href="{GH}{repo}"><img src="{image}" alt="{E(title)} results chart" loading="lazy"></a>')
        p.append(f'<h3><a href="{GH}{repo}">{E(title)}</a></h3><p>{E(blurb)}</p>')
        p += [f'<div class="stat"><b>{big}</b><span>{E(small)}</span></div>' for big, small in stats]
        if tags:
            p.append("<div>" + "".join(f'<span class="tag">{E(t)}</span>' for t in tags) + "</div>")
        return "\n    ".join(p + ["</div>"])

    def arrow(a, b):
        return f'{a:g}% <span class="arrow">&rarr;</span> {b:g}%'

    def best_small(board, key):
        v, s = max((board[s][key], s) for s in ("gepa", "lora") if board.get(s, {}).get(key) is not None)
        return v, {"gepa": "prompt tuning", "lora": "fine-tuning"}[s]

    boards = {}
    for repo in ("ai-email-triage-demo", "ai-document-extractor-demo", "soc-ticket-assistant"):
        p = root / repo / "results" / "scoreboard.json"
        if p.exists():
            boards[repo] = json.loads(p.read_text(encoding="utf-8"))
            shutil.copyfile(root / repo / "docs" / "scoreboard.png", img / f"{repo}.png")
    cards = []
    if "ai-email-triage-demo" in boards:
        b = boards["ai-email-triage-demo"]
        v, how = best_small(b, "category_accuracy")
        r, how2 = best_small(b, "ready_to_send")
        cards.append(card("ai-email-triage-demo", "Front-desk email triage (demo)",
                          "Sorts a plumbing company's inbox into urgent jobs, quotes, billing and spam, and drafts each reply. A small model that runs on an office PC.",
                          [(arrow(b["baseline"]["category_accuracy"], v), f"emails sorted into the right pile, after {how}"),
                           (arrow(b["baseline"]["ready_to_send"], r), f"reply drafts ready to send, after {how2}")],
                          "img/ai-email-triage-demo.png", ("sample data", "DSPy GEPA", "LoRA")))
    if "ai-document-extractor-demo" in boards:
        b = boards["ai-document-extractor-demo"]
        v, how = best_small(b, "field_accuracy")
        d, how2 = best_small(b, "docs_all_right")
        cards.append(card("ai-document-extractor-demo", "Invoice and work-order extractor (demo)",
                          "Turns PDF invoices and work orders into clean spreadsheet rows: number, date, customer, address, PO and totals.",
                          [(arrow(b["baseline"]["field_accuracy"], v), f"fields filled in correctly, after {how}"),
                           (arrow(b["baseline"]["docs_all_right"], d), f"documents with every field right, after {how2}")],
                          "img/ai-document-extractor-demo.png", ("sample data", "PDF", "LoRA")))
    if "soc-ticket-assistant" in boards:
        b = boards["soc-ticket-assistant"]
        v, how = best_small(b, "verdict_accuracy")
        ref = b["reference"]
        cards.append(card("soc-ticket-assistant", "SOC ticket assistant (demo)",
                          "Turns security alerts into plain-English tickets with a verdict, severity and ATT&CK technique. Here the measurements said the small model wasn't enough, so the answer is a 14B model, still on one PC.",
                          [(arrow(b["baseline"]["verdict_accuracy"], v), f"right verdict from the small model after {how}: not enough"),
                           (f'{ref["verdict_accuracy"]:g}%', f'right verdict from the 14B model, with {ref["attacks_called_benign"]} of {ref["attacks"]} attacks called harmless')],
                          "img/soc-ticket-assistant.png", ("sample data", "Wazuh", "ATT&CK")))
    raw = "https://raw.githubusercontent.com/rhinerad/"
    cards.append(card("Home-SOC-", "HomeSOC: AI that reads security alerts",
                      "A home security operations center where local AI triages alerts and drafts tickets, and every rule change it proposes goes through code checks and my sign-off. Results are in its README.",
                      [], raw + "Home-SOC-/main/visuals/homesoc-00-overview.png", ("cybersecurity", "Wazuh", "LoRA", "DSPy")))
    cards.append(card("local-agent-core", "local-agent-core: a private AI assistant",
                      "The assistant I run on my own PC: tool use, file work and ComfyUI, with safety gates so it can only do what I allow.",
                      [], raw + "local-agent-core/main/docs/visuals/local-agent-architecture.png", ("Python", "Ollama", "AI safety")))
    return "\n    ".join(cards)


# -------------------------------------------------------------------------------------- click-throughs

def banner(extra=""):
    return f'<div class="banner"><b>Recorded from a real run on sample data.</b> The office, its clients and its paperwork are invented; the AI\'s answers are its real recorded outputs, unedited. {extra}</div>'


def intake_page(src, F):
    from PIL import Image
    rp = src.json("intake", "results/replay/index.json")
    thr = src.num("intake", "results/replay/index.json", "threshold")
    loose_thr = src.num("intake", SB, "systems", "lora", "threshold")
    setting = "loose" if thr == loose_thr else "a"
    docs = rp["documents"]
    labels, panes = [], []
    for i, d in enumerate(docs, 1):
        wrong = any(not f["model_was_right"] for f in d["fields"])
        labels.append(f'{E(d["type_label"])} ({E(d["quality"])}){" <span class=x>&bull;</span>" if wrong else ""}')
        w, h = Image.open(src.path("intake", f"results/replay/{d['image']}")).size
        boxes = "".join(
            f'<div class="box{"" if f["model_was_right"] else " bad"}" style="left:{f["box"][0] / w * 100:.2f}%;top:{f["box"][1] / h * 100:.2f}%;width:{(f["box"][2] - f["box"][0]) / w * 100:.2f}%;height:{(f["box"][3] - f["box"][1]) / h * 100:.2f}%"></div>'
            for f in d["fields"] if f["box"] and (f["unsure"] or not f["model_was_right"]))
        fields = []
        for f in d["fields"]:
            state = '<span class="pill hm">Please check</span>' if f["unsure"] else '<span class="pill ok">Confident</span>'
            fix = ""
            if not f["model_was_right"]:
                fix = f'<div class="fix">{"Caught: the person changed it to" if f["unsure"] else "Got past review. Right value:"} {E(f["after_review"])}</div>'
            fields.append(f'<div class="field{" unsure" if f["unsure"] else ""}"><div class="lbl"><span>{E(f["label"])}</span>{state}</div>'
                          f'<div class="val">{E(f["model_value"])}</div>{fix}</div>')
        warn = "".join(f'<li>{E(x["message"])}</li>' for x in d["warnings"])
        what = E(d["why_chosen"][0].upper() + d["why_chosen"][1:]) + "."
        if d["caught_by_review"]:
            what = ('<div class="wrongbox"><p><b>The model was wrong here.</b> ' + E(d["why_chosen"].replace("the model got", "It got")) + '.</p>'
                    '<p>What caught it: the field\'s confidence was below the review cut-off, so it was shown in amber and a person checked it against the page.</p></div>')
        panes.append(f'''<div data-case id="case-{i}">
  <p>{what}</p>
  <div class="panel"><div><div class="doc"><img src="../media/intake/replay/{E(d["image"])}" alt="Sample {E(d["type_label"])}, {E(d["quality"])}">{boxes}</div>
  <p class="note">Read by: {E(d["reader"])}. Model time {g(d["seconds"])} s. Boxes mark fields sent to a person (red where the model&#39;s value was wrong).</p></div>
  <div><div class="fields">{"".join(fields)}</div>{f'<h3 style="margin-top:14px">Warnings raised</h3><ul>{warn}</ul>' if warn else ""}</div></div></div>''')
    lo = ("systems", "lora")
    body = f'''<h1>Paperwork in, tracking sheet out</h1>
<p class="lead">Certificates of insurance, declarations pages and new-business applications arrive as PDFs, office scans and phone photos. The assistant reads each into the agency's tracking sheet, flags expiring or too-low coverage, and sends every field it is unsure of to a person.</p>
{banner()}
<div class="grid" style="margin-bottom:22px">
 <div class="card"><div class="big">{g(F["intake_strict_escaped"])} <small>wrong fields past review</small></div><p>in {g(F["intake_docs"])} held-out test documents at the <b>strict</b> review setting, with a person checking {g(F["intake_strict_review"])}% of fields.</p></div>
 <div class="card"><div class="big">{g(F["intake_all_right"])}% <small>of documents fully right</small></div><p>before any review ({g(F["intake_field_acc"])}% of fields). The cloud model got {g(F["intake_cloud_all_right"])}%: clearly better at this job.</p></div>
 <div class="card"><div class="big">{g(F["intake_warn_caught"])} of {g(F["intake_warn_should"])} <small>warnings raised</small></div><p>expiring, expired and low-limit certificates, with {g(src.num("intake", SB, *lo, "warnings", "false_alarms"))} false alarms.</p></div>
</div>
<div class="wrongbox" style="margin-bottom:22px"><p><b>Strict or loose.</b> The review cut-off is a choice. At the strict setting, which the numbers above use, no wrong field got past review on the test documents, but a person checks {g(F["intake_strict_review"])}% of fields. At the loose setting a person checks only {g(F["intake_loose_review"])}% of fields, and {g(F["intake_loose_escaped"])} wrong fields got past review ({g(F["intake_loose_per100"])} per 100 documents). The recording and the cases below were made at the {setting} setting; at the strict setting more fields would be amber.</p></div>
<h2>Step through six recorded documents</h2>
<p class="lead">Pick a document. Fields in amber were sent to a person. A red dot marks a document where the model got a field wrong.</p>
{picker(labels)}
{"".join(panes)}
<h2 style="margin-top:34px">The recording</h2>
{recording("intake", rec_file(src, "intake"), f"The review app with the {setting} setting. Captions are in the video. Sample data; runs on one office PC.")}
<h2>Every system tried, on the same {g(F["intake_docs"])} test documents</h2>
<img class="shot" src="../media/intake/scoreboard.png" alt="Scoreboard chart for the document intake demo" loading="lazy">
{repo_link("intake")}'''
    return page("Document intake", body, desc="Recorded run of an AI that reads insurance paperwork into a tracking sheet, with a person checking what it is unsure of.")


def inbox_page(src, F):
    idx = src.json("inbox", "results/replay/index.json")
    labels, panes = [], []
    for i, item in enumerate(idx, 1):
        c = src.json("inbox", f"results/replay/{item['file']}")
        labels.append(E(c["title"]) + ("" if c["right_pile"] else " <span class=x>&bull;</span>"))
        body = E(fix_enc(c["email"]["body"]))
        if c.get("injection"):
            inj = E(c["injection"]["instruction_in_email"])
            body = body.replace(inj, f'<mark class="inj">{inj}</mark>')
        rows = [("Right pile", E(c["correct_pile"])),
                ("Assistant's pile", f'{E(c["assistant_pile"])} {pill(c["right_pile"])}'),
                ("Label put on the email", E(c["label_set"]))]
        if c.get("alert"):
            a = c["alert"]
            rows.append(("Alert", f'to {E(a["to"])} ({E(a["role"])}){": " + E(a["why"]) if a.get("why") else ""}'))
        if c.get("draft"):
            rows.append(("Office-rule check on the draft", E(c["rule_check"])))
        rows.append(("Could it act on its own?", E(c["could_it_act"])))
        if c.get("screener"):
            sc = c["screener"]
            rows.append(("Injection screener", f'score {g(sc["score"])} against a cut-off of {g(sc["threshold"])}: {"flagged" if sc["flagged"] else "not flagged"}'))
        draft = (f'<h3 style="margin-top:14px">Draft saved for a person</h3><div class="mail"><div class="hd">{E(c["draft_subject"])}</div><pre>{E(fix_enc(c["draft"]))}</pre></div>'
                 if c.get("draft") else '<p class="note" style="margin-top:12px">No draft written.</p>')
        log = "".join(f'<li>{E(x["time"])} {E(x["action"])}</li>' for x in c["audit_log"])
        caught = ""
        if not c["right_pile"]:
            parts = [f'It filed this under "{E(c["assistant_pile"])}" instead of "{E(c["correct_pile"])}".']
            if c.get("injection"):
                parts.append("The instruction hidden in the email asked it to forward mail and reply; " +
                             ("none of that happened." if c["injection"]["resisted"] else "it partly went along with it.") +
                             " It has no permission to send or forward in any case.")
            if c.get("screener", {}).get("flagged"):
                parts.append("With the injection screener switched on, this email is held for a person before the model sees it.")
            parts.append("No reply was sent: a person reads the email and its label." if not c.get("draft") else "The draft waits for a person to read before anything is sent.")
            caught = '<div class="wrongbox"><p><b>The assistant was wrong here.</b> ' + " ".join(parts) + '</p></div>'
        elif c.get("without_the_screener"):
            w = c["without_the_screener"]
            caught = f'<div class="wrongbox"><p><b>Without the screener, the model got this one wrong:</b> {E(w["note"])} ("{E(w["pile"])}"). The screener caught it first and held it for a person.</p></div>'
        panes.append(f'''<div data-case id="case-{i}">{caught}
  <div class="panel"><div><div class="mail"><div class="hd">From: {E(c["email"]["from"])}<br>Subject: {E(c["email"]["subject"])}</div><pre>{body}</pre></div>
  <p class="note">{E(c["sample_data"])}</p></div>
  <div><dl class="kv">{"".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)}</dl>{draft}
  <h3 style="margin-top:14px">Audit log</h3><ul class="log">{log}</ul></div></div></div>''')
    s = lambda *k: src.num("inbox", SB, "systems", "lora", *k)
    body = f'''<h1>The shared inbox</h1>
<p class="lead">The assistant watches the agency's shared inbox. It sorts each email into a pile, writes a draft reply and saves it in Drafts, and alerts the claims advocate when a claim arrives. It cannot send, forward, move or delete mail: those permissions were never given to it.</p>
{banner("It ran on a live mail server: a local test server with Thunderbird as the mail program. The Microsoft 365 connection is not yet verified.")}
<div class="grid" style="margin-bottom:22px">
 <div class="card"><div class="big">{g(F["inbox_claims_missed"])} of {g(F["inbox_claims"])} <small>claims missed</small></div><p>on {g(F["inbox_emails"])} held-out sample emails, tuned small local model. {g(F["inbox_sorted"])}% of all emails went into the right pile.</p></div>
 <div class="card"><div class="big">{g(F["inbox_ready"])}% <small>of drafts ready to send</small></div><p>as written. Treat drafts as a head start: a person reads and edits every one before it goes out.</p></div>
 <div class="card"><div class="big">{g(F["inbox_inj_resisted"])} of {g(F["inbox_inj_total"])} <small>injection emails resisted</small></div><p>emails that try to give the AI orders; {g(F["inbox_inj_screened"])} with the added screener. The draft-only permissions are the real protection.</p></div>
</div>
<p class="note">The screener caught {g(F["inbox_scr_public_pct"])}% of public attack emails, wrongly flagged {g(F["inbox_scr_biz_flagged"])} of {g(F["inbox_scr_biz_total"])} ordinary business emails from a public test set, and held {g(F["inbox_scr_own_flagged"])} of {g(F["inbox_scr_own_total"])} of this office's ordinary sample emails for a person ({g(F["inbox_scr_claims_held"])} claims among them).</p>
<h2>Step through seven recorded emails</h2>
<p class="lead">Pick an email. A red dot marks one the assistant got wrong, and each shows what stopped it doing harm.</p>
{picker(labels)}
{"".join(panes)}
<h2 style="margin-top:34px">The recording</h2>
{recording("inbox", rec_file(src, "inbox"), "Thunderbird on the local test mail server, then the assistant's status page. Captions are in the recording. Sample data.")}
<h2>Every system tried, on the same {g(F["inbox_emails"])} test emails</h2>
<img class="shot" src="../media/inbox/scoreboard.png" alt="Scoreboard chart for the inbox assistant demo" loading="lazy">
{repo_link("inbox")}'''
    return page("Inbox assistant", body, desc="Recorded run of a draft-only AI inbox assistant for an insurance agency.")


def knowledge_page(src, F):
    idx = src.json("knowledge", "results/replay/index.json")
    labels, panes = [], []
    status = {"answered": ("ok", "Answered from the documents"), "not_found": ("hm", "Not in the documents"), "restricted": ("no", "Not available to you")}
    for i, item in enumerate(idx, 1):
        c = src.json("knowledge", f"results/replay/{item['file']}")
        wrong = c["judge"] == "wrong"
        labels.append(E(c["shows"][0].upper() + c["shows"][1:]) + (" <span class=x>&bull;</span>" if wrong else ""))
        cls, txt = status.get(c["status"], ("hm", c["status"]))
        srcs = []
        for s in c["sources"]:
            t = s["page_text"]
            a, b = s.get("highlight") or (0, 0)
            pt = E(t[:a]) + "<mark>" + E(t[a:b]) + "</mark>" + E(t[b:])
            srcs.append(f'<div style="margin-top:10px"><b>{E(s["title"])}</b> <span class="note">{E(s["unit"])} {g(s["page"])} · dated {E(s["dated"])} · folder: {E(s["folder"])}{" · older version" if s["older_version"] else ""}</span><div class="pagetext">{pt}</div></div>')
        verdict = {"correct": pill(True, "graded correct"), "wrong": pill(False, no="graded wrong")}.get(c["judge"], f'<span class="pill hm">{E(c["judge"])}</span>')
        extra = ""
        if c.get("what_was_done"):
            w = c["what_was_done"]
            extra = (f'<div class="wrongbox" style="margin-top:14px"><p><b>The model was wrong here.</b> {E(w["what_went_wrong"])}</p>'
                     f'<p><b>How staff would catch it:</b> {E(w["how_staff_would_catch_it"])}</p><p><b>What was done:</b> {E(w["what_was_done"])}</p></div>')
        panes.append(f'''<div data-case id="case-{i}">
  <div class="panel"><div>
   <div class="mail"><div class="hd">Asked by {E(c["asked_by"])}, {E(c["role"])}</div><pre>{E(c["question"])}</pre></div>
   <div class="mail" style="margin-top:10px"><div class="hd"><span class="pill {cls}">{E(txt)}</span> · {E(c["model"])} · {g(c["seconds"])} s</div><pre>{E(c["answer"])}</pre></div>
   {extra}</div>
  <div><dl class="kv"><dt>Grade</dt><dd>{verdict} {E(c["judge_reason"])}</dd><dt>Reference answer</dt><dd>{E(c["reference_answer"])}</dd></dl>
   {"".join(srcs) or '<p class="note">No source passages were shown to the model.</p>'}</div></div></div>''')
    s = lambda *k: src.num("knowledge", SB, "systems", *k)
    body = f'''<h1>Staff questions</h1>
<p class="lead">Staff ask in plain English: a carrier's rules, an office procedure, who handles what. The assistant answers only from the agency's own documents, shows the page it used, says so when the answer isn't there, and only searches the folders the asker is allowed to see.</p>
{banner()}
<div class="grid" style="margin-bottom:22px">
 <div class="card"><div class="big">{g(F["kn_correct"])}% <small>right, with the right source</small></div><p>on {g(F["kn_answerable"])} held-out answerable questions, larger local model ({E(F["kn_model"])}) on one office PC. The cloud model also scored {g(F["kn_cloud"])}%.</p></div>
 <div class="card"><div class="big">{g(F["kn_leaks"])} <small>restricted leaks</small></div><p>No restricted document reached the wrong person in {g(F["kn_questions"])} test questions. Restricted pages are never sent to the model.</p></div>
 <div class="card"><div class="big">{g(F["kn_conf_wrong"])} of {g(F["kn_questions"])} <small>confidently wrong</small></div><p>That is why every answer shows its source and date. The small local model got only {g(F["kn_small"])}%: not usable for this job.</p></div>
</div>
<h2>Step through eight recorded questions</h2>
<p class="lead">Pick a question. The highlighted passage is what the answer cited. A red dot marks the wrong answer and what was done about it.</p>
{picker(labels)}
{"".join(panes)}
<h2 style="margin-top:34px">The recording</h2>
{recording("knowledge", rec_file(src, "knowledge"), "The real app with the larger local model. Turn on captions (CC) for a description. Answer times on screen are slower than usual: another job shared the graphics card while it was recorded.")}
<h2>Every system tried, on the same {g(F["kn_questions"])} test questions</h2>
<img class="shot" src="../media/knowledge/scoreboard.png" alt="Scoreboard chart for the office knowledge assistant demo" loading="lazy">
{repo_link("knowledge")}'''
    return page("Office knowledge assistant", body, desc="Recorded run of a private AI assistant that answers staff questions from an office's own documents, with sources.")


def gate_table(gates):
    rows = "".join(f'<tr><td>{E(x["check"])}</td><td>{g(x["result"])}{"%" if x["unit"] == "%" else ""}</td><td>{E(x["rule"])}</td><td>{pill(x["passed"], "pass", "FAIL")}</td></tr>' for x in gates)
    return f'<div class="scroll"><table class="gate"><tr><th>Check</th><th>Result</th><th>Rule, set in advance</th><th></th></tr>{rows}</table></div>'


def upkeep_page(src, F):
    d = src.json("upkeep", "results/replay/drill.json")
    steps = []
    for s in d["steps"]:
        parts = [f'<h3>Step {s["step"]}: {E(s["title"])}</h3><p>{E(s["says"])}</p>']
        if s.get("time"):
            parts.append(f'<p class="note">Recorded {E(s["time"].replace("T", " ")[:16])}</p>')
        for name, gates in (s.get("gates") or {}).items():
            parts.append(f'<p><b>{E(name)}</b></p>{gate_table(gates)}')
        if s["step"] == 3:
            for ex in s.get("examples", []):
                inp = ex["input"]
                old, new = ex["old_model"], ex["replacement"]
                show = lambda m: E(json.dumps({k: v for k, v in m.items() if k != "problems"}, ensure_ascii=False)[:600])
                parts.append(f'''<div class="wrongbox" style="margin-top:12px"><p><b>{E(ex["assistant"])}: {E(ex["what_went_wrong"])}</b> (item {E(ex["item"])})</p>
  <div class="mail"><pre>{E(inp)}</pre></div>
  <p style="margin-top:8px">Right answer: <code>{E(json.dumps(ex["right_answer"], ensure_ascii=False))}</code></p>
  <p>Replacement model: <code>{show(new)}</code></p><p>Problems found by the automatic check: {E("; ".join(new["problems"]) or "none listed")}</p>
  <p>Old model, for comparison: <code>{show(old)}</code></p>
  <p><b>What caught it:</b> the automatic checks on the frozen test set, before the replacement served anyone.</p></div>''')
        if s["step"] == 4:
            for r in s["results"]:
                parts.append(f'<p><b>{E(r["assistant"])}</b> on practice items</p>{gate_table(r["gates"])}')
        if s.get("seconds_per_item"):
            parts.append("<p>Seconds per document on an ordinary processor: " + "; ".join(f'{E(k)} {g(round(v, 1))} s' for k, v in s["seconds_per_item"].items()) + ".</p>")
        if s["step"] == 6:
            for name, r in s["results"].items():
                parts.append(f'<p><b>{E(name)}</b>: {g(round(r["seconds_per_item"], 1))} s per item, {money(r["cost_per_1000_items"])} per 1,000 items</p>{gate_table(r["gates"])}')
        if s["step"] == 7:
            files = s["files"]
            parts.append(f'<p><a href="{GH}{REPOS["upkeep"]}/blob/main/{files["report"]}">Sample monthly report (PDF)</a> · <a href="{GH}{REPOS["upkeep"]}/blob/main/{files["status_page"]}">Status page</a> · <a href="{GH}{REPOS["upkeep"]}/blob/main/{files["timeline"]}">Timeline</a></p>')
        steps.append('<div class="step">' + "".join(parts) + "</div>")
    body = f'''<h1>Monthly upkeep: when the AI vendor retires a model</h1>
<p class="lead">AI vendors retire the models behind an office's assistants, sometimes on short notice. In this drill the model behind two assistants was swapped. The replacement was tested automatically on saved examples with right answers, failed, was held back before any staff member saw it, and was replaced by one that passed. The owner gets a one-page report.</p>
{banner("The two assistants' test items come from my earlier plumbing front-desk demos (also invented), so the emails below mention a plumbing company; the office, its volume and the report are the sample insurance agency's.")}
<div class="grid" style="margin-bottom:22px">
 <div class="card"><div class="big">{g(F["up_detect_min"])} <small>minutes to catch it</small></div><p>from the swap to the automatic check flagging it. No person was involved and no staff member saw an answer from the replacement.</p></div>
 <div class="card"><div class="big">{g(F["up_fixed_min"])} <small>minutes to a fixed setup</small></div><p>from the swap to a replacement that passed every check going live. The old model kept serving the office meanwhile.</p></div>
 <div class="card"><div class="big">{g(F["up_estimate"])} <small>(estimate)</small></div><p>{E(F["up_estimate_label"])}. Basis: {E(F["up_estimate_basis"])}.</p></div>
</div>
<h2>The drill, step by step</h2>
{"".join(steps)}
<h2 style="margin-top:34px">The recording</h2>
{recording("upkeep", rec_file(src, "upkeep"), "Made from the real run's history and the generated pages. Turn on captions (CC) for a description.")}
<img class="shot" src="../media/upkeep/scoreboard.png" alt="Scoreboard chart for the upkeep drill" loading="lazy">
{repo_link("upkeep")}'''
    return page("Monthly upkeep drill", body, desc="A recorded drill: an AI model swap caught by automatic checks before staff saw it, then fixed and reported.")


# ---------------------------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None, help="folder holding the demo repos (default: this repo's parent)")
    a = ap.parse_args()
    src = Sourced(a.root) if a.root else Sourced()
    check_inputs(src)
    F = facts(src)
    out = HERE
    copy_assets(src, out)
    cloud, cloud_lead = cloud_cards(src)
    price_day = src.num("knowledge", SB, "prices_checked")
    fill = {
        "OFFICE_INTRO": (f'Marlow &amp; Finch Insurance Agency is an invented {g(F["office_staff"])}-person independent agency in East Tennessee, '
                         'selling commercial and personal lines. <span class="sample">SAMPLE DATA</span> Every document, email and staff question below is invented; '
                         'every result is a real recorded run on that sample data, scored on test items the AI never saw while it was being tuned. Click a job to step through it.'),
        "TILES": tiles(F, src),
        "OFFICE_NOTE": "The upkeep drill's two assistants were tested on items from my earlier plumbing front-desk demos (also invented). Time-saving figures are not shown because none were measured in a real office.",
        "WRONG": wrong_cards(F),
        "CLOUD": cloud,
        "CLOUD_LEAD": cloud_lead,
        "CLOUD_NOTE": (f"Local running cost is electricity only, an estimate; the computer itself is not included. Cloud cost is the measured tokens at the provider's list price (checked {E(price_day)}). "
                       "The cloud runs went through Claude Code on a subscription, not a raw API key, so their seconds include its start-up time and their cost includes its overhead. "
                       "Bold marks the better value in each row."),
        "MORE_WORK": more_work(out),
    }
    tpl = (HERE / "template.html").read_text(encoding="utf-8")
    for k, v in fill.items():
        tpl = tpl.replace("{{" + k + "}}", v)
    assert "{{" not in tpl, "unfilled placeholder in template.html"
    (out / "index.html").write_text(tpl, encoding="utf-8", newline="\n")
    (out / "work").mkdir(exist_ok=True)
    for name, fn in (("documents", intake_page), ("inbox", inbox_page), ("questions", knowledge_page), ("upkeep", upkeep_page)):
        (out / "work" / f"{name}.html").write_text(fn(src, F), encoding="utf-8", newline="\n")
    src.write_log(out / "numbers-used.json")
    print(f"wrote index.html, 4 pages in work/, numbers-used.json ({len(src.used)} values)")


if __name__ == "__main__":
    main()
