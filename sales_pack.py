"""Generate the sales-pack PDFs into sales-pack/ from the same result files as the site.

    python sales_pack.py [--root DIR]

- One-page overview per offer (documents, inbox, staff questions, monthly upkeep), insurance version
  first, then law and accounting versions with the same layout and different examples. The measured
  figures always come from the sample insurance agency's demos, and say so.
- The sample monthly report from the upkeep demo (copied as it is).
- The data-handling sheet from the pilot kit, as a sample filled in for the made-up office (rendered from its Markdown).
No prices: the site and these sheets leave pricing to the conversation.
"""
import argparse
import re
import shutil
from pathlib import Path

from fpdf import FPDF

from sitedata import HERE, Sourced, check_inputs, facts, g

OUT = HERE / "sales-pack"
# The pilot kit sits two folders up, beside the folder of repos; --data-sheet points elsewhere.
DATA_SHEET = HERE.parent.parent / "ai-business" / "pilot-kit" / "06-data-handling-sample.md"
CONTACT = "Rhine  |  Knoxville, TN  |  rhineduran@gmail.com  |  rhinerad.github.io"
SITE = "https://rhinerad.github.io/"

INDUSTRY = {
    "insurance": "insurance agencies",
    "law": "law firms",
    "accounting": "accounting firms",
}

EXAMPLES = {
    "documents": {
        "insurance": "Certificates of insurance, declarations pages and new-business applications, whether they arrive as PDFs, office scans or phone photos, read into your tracking sheet. Expiring and too-low coverage is flagged.",
        "law": "Client intake forms, engagement letters and records requests read into a review screen: names, dates of incident, opposing parties and matter details, ready to check and copy into your case system.",
        "accounting": "W-2s, 1099s, bank statements and organizer pages read into your workpaper checklist, with missing or mismatched items flagged before a preparer starts.",
    },
    "inbox": {
        "insurance": "The shared service inbox sorted into claims, certificate requests, quotes, policy changes and billing. Each email gets a draft reply in Drafts, and claims alert your claims person at once.",
        "law": "The general inbox sorted into new-client inquiries, court and deadline notices, records requests and routine client questions. Deadlines are flagged to the responsible person; routine replies are drafted for staff to send.",
        "accounting": "The client inbox sorted into document drop-offs, tax-notice letters, appointment requests and billing questions. Notices are flagged to the preparer; routine replies are drafted for staff to send.",
    },
    "questions": {
        "insurance": "Staff ask in plain English about carrier appetite, underwriting rules and office procedures, and get the answer from your own guides with the page it came from.",
        "law": "Staff ask about firm procedures, filing checklists and templates, and get the answer from your own manuals with the page it came from. Folders the asker can't open stay closed to them.",
        "accounting": "Staff ask about firm procedures, engagement checklists and your own notes on state filing rules, and get the answer from your documents with the page it came from.",
    },
    "upkeep": {
        "insurance": "Your assistants keep working when an AI vendor changes or retires a model. Every change is tested on your own saved examples before staff see it, and you get a one-page report each month.",
        "law": "Your assistants keep working when an AI vendor changes or retires a model. Every change is tested on your own saved examples before staff see it, and you get a one-page report each month.",
        "accounting": "Your assistants keep working when an AI vendor changes or retires a model. Every change is tested on your own saved examples before staff see it, and you get a one-page report each month.",
    },
}

TITLES = {
    "documents": "Paperwork in, spreadsheet out",
    "inbox": "The shared inbox, draft-only",
    "questions": "Answers from your own documents",
    "upkeep": "Monthly upkeep and report",
}

CHECKS = {
    "documents": ["Every field the assistant is unsure of is shown in amber for a person to check against the page.",
                  "A person approves each document before anything reaches your sheet or system.",
                  "Every accept, change and approval is logged with who did it."],
    "inbox": ["It can label emails and save drafts. It cannot send, forward, move or delete anything.",
              "A person reads, edits and sends every reply.",
              "Instructions written inside an email are treated as text, never as orders."],
    "questions": ["Every answer shows its source page and date, so a person can check it.",
                  "It says so when the answer is not in your documents, and names who to ask.",
                  "Each person only gets answers from the folders they are allowed to open."],
    "upkeep": ["Pass/fail checks on your own saved examples are written down before any change.",
               "A model that fails a check never reaches staff; the old one keeps working.",
               "The report says what changed and why, in plain English."],
}


def measured(F, offer):
    """Bullet lines of measured results from the sample insurance agency, every number from a result file."""
    if offer == "documents":
        return [f'{g(F["intake_strict_escaped"])} wrong fields got past review in {g(F["intake_docs"])} test documents at the strict review setting, with a person checking {g(F["intake_strict_review"])}% of fields.',
                f'{g(F["intake_all_right"])}% of documents had every field right before review (small model, fine-tuned, on one office PC). The cloud model got {g(F["intake_cloud_all_right"])}%.',
                f'{g(F["intake_warn_caught"])} of {g(F["intake_warn_should"])} expiry and low-limit warnings raised.']
    if offer == "inbox":
        return [f'{g(F["inbox_claims_missed"])} of {g(F["inbox_claims"])} claims missed on {g(F["inbox_emails"])} held-out sample emails; {g(F["inbox_sorted"])}% of all emails sorted into the right pile.',
                f'{g(F["inbox_ready"])}% of drafts were ready to send as written. The rest are a head start for staff.',
                f'{g(F["inbox_inj_resisted"])} of {g(F["inbox_inj_total"])} emails that tried to give the AI orders were resisted ({g(F["inbox_inj_screened"])} with an added screener). Draft-only permissions are the real protection.',
                "Tested on a live mail server (a local test server); a Microsoft 365 connection is not yet verified."]
    if offer == "questions":
        return [f'{g(F["kn_correct"])}% of {g(F["kn_answerable"])} held-out staff questions answered correctly with the right source cited, on one office PC. The cloud model scored {g(F["kn_cloud"])}%.',
                f'{g(F["kn_leaks"])} restricted documents shown to the wrong person in {g(F["kn_questions"])} test questions.',
                f'{g(F["kn_conf_wrong"])} of {g(F["kn_questions"])} answers were confidently wrong, which is why every answer shows its source. A small model scored only {g(F["kn_small"])}%: not usable for this job.']
    return [f'In a drill, a bad model swap was caught {g(F["up_detect_min"])} minutes after it began, before any staff member saw an answer from it.',
            f'A replacement that passed every check went live {g(F["up_fixed_min"])} minutes after the swap; the old model served the office meanwhile.',
            f'Estimate: {g(F["up_estimate"])} {F["up_estimate_label"]} ({F["up_estimate_basis"]}). The drill\'s test items came from a plumbing front-desk demo.']


def latin(t):
    """The PDF core fonts are Latin-1; swap the few typographic characters the text uses."""
    for a, b in {"\u2013": "-", "\u2014": "-", "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2026": "...", "\u2192": "->", "\u00a0": " "}.items():
        t = t.replace(a, b)
    return t.encode("latin-1", "replace").decode("latin-1")


class Sheet(FPDF):
    def __init__(self, tag):
        super().__init__(format="Letter")
        self.tag = tag
        self.set_margins(18, 16, 18)
        self.set_auto_page_break(True, 18)
        self.set_creator("sales_pack.py")
        self.set_author("Rhine")

    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(110)
        self.cell(0, 5, latin(f"{CONTACT}   |   {self.tag}"), align="C")

    def head(self, text, size=11, color=(31, 111, 209), top=4):
        self.ln(top)
        self.set_font("Helvetica", "B", size)
        self.set_text_color(*color)
        self.multi_cell(0, size * 0.5, latin(text), new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(27)

    def para(self, text, size=10, style=""):
        self.set_font("Helvetica", style, size)
        self.set_text_color(27)
        self.multi_cell(0, 5, latin(text), new_x="LMARGIN", new_y="NEXT")

    def bullets(self, items, size=10):
        self.set_font("Helvetica", "", size)
        for it in items:
            self.set_x(self.l_margin)
            self.cell(5, 5, "-")
            self.multi_cell(0, 5, latin(it), new_x="LMARGIN", new_y="NEXT")
            self.ln(0.8)


def overview(F, offer, ind):
    pdf = Sheet("Sample data: results measured on an invented insurance agency")
    pdf.add_page()
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(110)
    pdf.cell(0, 5, latin(f"AI assistants for {INDUSTRY[ind]} in Knoxville, 10-100 staff  |  cloud or on a computer in your building"), new_x="LMARGIN", new_y="NEXT")
    pdf.head(TITLES[offer], size=20, color=(27, 27, 26), top=2)
    pdf.head("What it does", top=4)
    pdf.para(EXAMPLES[offer][ind])
    pdf.head("What a person still checks")
    pdf.bullets(CHECKS[offer])
    pdf.head("What we measured")
    pdf.para("On a sample 14-person insurance agency, with invented documents, emails and questions, scored on test items the AI never saw while it was being tuned:".replace("14", g(F["office_staff"])), size=9, style="I")
    pdf.ln(1)
    pdf.bullets(measured(F, offer))
    if ind != "insurance":
        pdf.para(f"These figures come from the insurance demo; your own {INDUSTRY[ind][:-1]}'s paperwork will score differently, which is what the paid audit measures.", size=9, style="I")
    pdf.head("Cloud or in your building")
    pdf.para("It can run on an AI provider's service under an account in your office's name, or on a computer in your office so documents never leave the building. In the demos the cloud model was usually more accurate and the local one cheaper to run; which fits depends on the job and on who may see the data. The data-handling sheet lists exactly what each option sends where.")
    pdf.head("How working together goes")
    pdf.bullets(["Free call: which job eats your staff's time, and whether AI is a good fit for it.",
                 "Paid audit: measure how the job runs today and agree in writing what \"worked\" will mean.",
                 "Fixed-price build: built on your accounts or your machine, tested on examples it has never seen.",
                 "Monthly plan: monitoring, testing every model change before it goes live, and a one-page report."])
    pdf.ln(2)
    pdf.para(f"See it work, no install: {SITE}  -  No results are promised in advance; a short pilot on your own documents shows what it does for you.", size=9)
    return pdf


def render_markdown(md_text, tag):
    """Small Markdown renderer for the data-handling sheet: headings, tables, bullets, numbered lists, bold, rules."""
    pdf = Sheet(tag)
    pdf.add_page()
    lines = md_text.splitlines()
    i = 0
    def strip(t):
        t = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", t)          # links: "text (url)"
        return latin(re.sub(r"\*\*(.+?)\*\*", r"\1", re.sub(r"(?<!\*)\*(?!\*)(.+?)\*", r"\1", t)))
    while i < len(lines):
        ln = lines[i].rstrip()
        if ln.startswith("# "):
            pdf.head(ln[2:], size=18, color=(27, 27, 26), top=0)
        elif ln.startswith("## "):
            pdf.head(ln[3:], size=12, top=3)
        elif ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append([strip(c) for c in cells])
                i += 1
            pdf.set_font("Helvetica", "", 8.5)
            with pdf.table(text_align="LEFT", line_height=4.2, first_row_as_headings=True) as t:
                for r in rows:
                    row = t.row()
                    for c in r:
                        row.cell(c)
            pdf.ln(2)
            continue
        elif re.match(r"^(- |\d+\. )", ln):
            pdf.set_font("Helvetica", "", 9.5)
            m = re.match(r"^(- |\d+\. )(.*)", ln)
            pdf.set_x(pdf.l_margin)
            pdf.cell(6, 4.8, "-" if m.group(1) == "- " else m.group(1).strip())
            pdf.multi_cell(0, 4.8, strip(m.group(2)), new_x="LMARGIN", new_y="NEXT")
        elif ln.strip() == "---":
            pdf.ln(1)
            pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
            pdf.ln(2)
        elif ln.strip():
            pdf.set_font("Helvetica", "I" if ln.startswith("*") and not ln.startswith("**") else "", 9.5)
            pdf.multi_cell(0, 4.8, strip(ln), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
        i += 1
    return pdf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    ap.add_argument("--data-sheet", type=Path, default=DATA_SHEET)
    a = ap.parse_args()
    src = Sourced(a.root) if a.root else Sourced()
    check_inputs(src)
    F = facts(src)
    OUT.mkdir(exist_ok=True)
    made = []
    for ind in ("insurance", "law", "accounting"):
        for n, offer in enumerate(("documents", "inbox", "questions", "upkeep"), 1):
            name = f"{ind}-{n}-{offer}.pdf"
            overview(F, offer, ind).output(str(OUT / name))
            made.append(name)
    shutil.copyfile(src.path("upkeep", "docs/sample-monthly-report.pdf"), OUT / "sample-monthly-report.pdf")
    made.append("sample-monthly-report.pdf")
    if a.data_sheet.exists():
        render_markdown(a.data_sheet.read_text(encoding="utf-8"), "Sample, filled in for a made-up office").output(str(OUT / "data-handling-sheet.pdf"))
        made.append("data-handling-sheet.pdf")
    else:
        print(f"note: {a.data_sheet.name} not found; kept the existing data-handling-sheet.pdf")
    print("wrote", len(made), "files in sales-pack/")


if __name__ == "__main__":
    main()
