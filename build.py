"""Build index.html from template.html and each demo's results/scoreboard.json.

Numbers are read from the demos' own result files, never typed in. Run after the demos are finished:
  python build.py ../ai-email-triage-demo ../ai-document-extractor-demo ../soc-ticket-assistant
"""
import html
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GH = "https://github.com/rhinerad/"
RAW = "https://raw.githubusercontent.com/rhinerad/"


def card(repo, title, blurb, stats, img=None, tags=()):
    parts = ['<div class="card case">']
    if img:
        parts.append(f'<a href="{GH}{repo}"><img src="{img}" alt="{html.escape(title)} results chart" loading="lazy"></a>')
    parts.append(f'<h3><a href="{GH}{repo}">{html.escape(title)}</a></h3><p>{html.escape(blurb)}</p>')
    for big, small in stats:
        parts.append(f'<div class="stat"><b>{big}</b><span>{html.escape(small)}</span></div>')
    if tags:
        parts.append("<div>" + "".join(f'<span class="tag">{html.escape(t)}</span>' for t in tags) + "</div>")
    parts.append("</div>")
    return "\n    ".join(parts)


def arrow(a, b, unit="%"):
    return f'{a:g}{unit} <span class="arrow">&rarr;</span> {b:g}{unit}'


def best_small(board, key, higher=True):
    """The better of the two tuned small-model systems, with its label."""
    opts = [(board[s][key], s) for s in ("gepa", "lora") if s in board and board[s].get(key) is not None]
    v, s = (max if higher else min)(opts)
    return v, {"gepa": "prompt tuning", "lora": "fine-tuning"}[s]


def main(dirs):
    boards = {Path(d).resolve().name: json.loads((Path(d) / "results" / "scoreboard.json").read_text(encoding="utf-8"))
              for d in dirs}
    (HERE / "img").mkdir(exist_ok=True)
    for d in dirs:                                   # the site carries its own copy of each demo's chart
        shutil.copyfile(Path(d) / "docs" / "scoreboard.png", HERE / "img" / f"{Path(d).resolve().name}.png")
    cards = [card("Home-SOC-", "HomeSOC: AI that reads security alerts",
                  "A home security operations center where local AI triages alerts and drafts tickets, and every rule change it proposes goes through code checks and my sign-off.",
                  [(arrow(26, 72), "correct verdicts on 117 held-out alerts"),
                   (arrow(45, 0.4), "bad rule changes approved by the AI reviewers")],
                  RAW + "Home-SOC-/main/visuals/homesoc-00-overview.png", ("cybersecurity", "Wazuh", "LoRA", "DSPy"))]
    if "ai-email-triage-demo" in boards:
        b = boards["ai-email-triage-demo"]
        v, how = best_small(b, "category_accuracy")
        stats = [(arrow(b["baseline"]["category_accuracy"], v), f"emails sorted into the right pile, after {how}")]
        if b["baseline"].get("ready_to_send") is not None:
            r, how2 = best_small(b, "ready_to_send")
            stats.append((arrow(b["baseline"]["ready_to_send"], r), f"reply drafts ready to send, after {how2}"))
        cards.append(card("ai-email-triage-demo", "Front-desk email triage (demo)",
                          "Sorts a plumbing company's inbox into urgent jobs, quotes, billing and spam, and drafts each reply. A small model that runs on an office PC.",
                          stats, "img/ai-email-triage-demo.png", ("sample data", "DSPy GEPA", "LoRA")))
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
    cards.append(card("local-agent-core", "local-agent-core: a private AI assistant",
                      "The assistant I run on my own PC: tool use, file work and ComfyUI, with safety gates so it can only do what I allow.",
                      [("89", "tests on the safety modules, passing on any OS")],
                      RAW + "local-agent-core/main/docs/visuals/local-agent-architecture.png", ("Python", "Ollama", "AI safety")))
    page = (HERE / "template.html").read_text(encoding="utf-8").replace("{{CASE_CARDS}}", "\n    ".join(cards))
    (HERE / "index.html").write_text(page, encoding="utf-8", newline="\n")
    print("wrote index.html with", len(cards), "cards")


if __name__ == "__main__":
    main(sys.argv[1:])
