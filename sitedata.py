"""Read the four office-story demos' result files, and remember where every number came from.

Used by build.py (the site) and sales_pack.py (the PDFs). Nothing here types a result in:
every figure is looked up in a demo repo's results/ folder, and each lookup is recorded so
numbers-used.json can show, for each number on the site, the file and key it came from.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                      # the folder that holds the demo repos

REPOS = {
    "intake": "insurance-intake-demo",
    "inbox": "inbox-assistant-demo",
    "knowledge": "office-knowledge-assistant",
    "upkeep": "ai-upkeep-demo",
}
GH = "https://github.com/rhinerad/"


class Sourced:
    """Loads JSON files from the demo repos and logs every value that is read through num()."""

    def __init__(self, root=ROOT):
        self.root = Path(root)
        self.cache = {}
        self.used = {}

    def path(self, demo, rel):
        return self.root / REPOS[demo] / rel

    def json(self, demo, rel):
        key = (demo, rel)
        if key not in self.cache:
            self.cache[key] = json.loads(self.path(demo, rel).read_text(encoding="utf-8"))
        return self.cache[key]

    def num(self, demo, rel, *keys):
        """Look up a value by key path and log it: num('intake', 'results/scoreboard.json', 'systems', 'lora', 'all_right')."""
        v = self.json(demo, rel)
        for k in keys:
            v = v[k]
        self.used[f"{REPOS[demo]}/{rel}#" + "/".join(str(k) for k in keys)] = v
        return v

    def toml_num(self, demo, rel, *keys):
        import tomllib
        v = tomllib.loads(self.path(demo, rel).read_text(encoding="utf-8"))
        for k in keys:
            v = v[k]
        self.used[f"{REPOS[demo]}/{rel}#" + "/".join(keys)] = v
        return v

    def write_log(self, out):
        Path(out).write_text(json.dumps(dict(sorted(self.used.items())), indent=1, ensure_ascii=False) + "\n",
                             encoding="utf-8", newline="\n")


def g(v):
    """Format a number the way the demos print it: 84.6 -> '84.6', 0.0 -> '0', 1240 -> '1,240'."""
    if isinstance(v, (int, float)) and float(v).is_integer():
        return f"{int(v):,}"
    return f"{v:g}" if isinstance(v, float) else str(v)


def money(v):
    """Running cost per 1,000 items: two decimals, or three below one cent so $0.003 doesn't read as $0.00."""
    return f"${v:.3f}" if 0 < v < 0.01 else f"${v:.2f}"


def secs(v):
    return f"{v:.1f} s" if v >= 1 else f"{v:.2f} s"


def check_inputs(src):
    """Stop early, naming what is missing, if a demo lacks its site card or replay data."""
    need = {
        "intake": ["results/site_card.json", "results/scoreboard.json", "results/replay/index.json"],
        "inbox": ["results/site_card.json", "results/scoreboard.json", "results/screener.json", "results/replay/index.json"],
        "knowledge": ["results/site_card.json", "results/scoreboard.json", "results/replay/index.json"],
        "upkeep": ["results/site_card.json", "results/scoreboard.json", "results/replay/drill.json"],
    }
    missing = [f"{REPOS[d]}/{r}" for d, rels in need.items() for r in rels if not src.path(d, r).exists()]
    if missing:
        raise SystemExit("missing result files:\n  " + "\n  ".join(missing))


def facts(src):
    """The handful of headline figures both the site and the sales pack use, each read from a result file."""
    SB = "results/scoreboard.json"
    f = {}
    # Documents (intake). Present the strict review setting; the loose one is shown only where labelled.
    lo = ("systems", "lora")
    f["intake_docs"] = src.num("intake", SB, *lo, "documents")
    f["intake_all_right"] = src.num("intake", SB, *lo, "all_right")
    f["intake_field_acc"] = src.num("intake", SB, *lo, "field_accuracy")
    f["intake_strict_escaped"] = src.num("intake", SB, *lo, "strict", "escaped_errors")
    f["intake_strict_review"] = src.num("intake", SB, *lo, "strict", "fields_sent_to_review")
    f["intake_loose_escaped"] = src.num("intake", SB, *lo, "escaped_errors")
    f["intake_loose_per100"] = src.num("intake", SB, *lo, "escaped_per_100_docs")
    f["intake_loose_review"] = src.num("intake", SB, *lo, "fields_sent_to_review")
    f["intake_warn_caught"] = src.num("intake", SB, *lo, "warnings", "caught")
    f["intake_warn_should"] = src.num("intake", SB, *lo, "warnings", "should_raise")
    f["intake_cloud_all_right"] = src.num("intake", SB, "systems", "cloud", "all_right")
    f["intake_local_label"] = src.num("intake", SB, "labels", "lora")
    # Inbox
    il = ("systems", "lora")
    f["inbox_emails"] = src.num("inbox", SB, *il, "emails")
    f["inbox_claims_missed"] = src.num("inbox", SB, *il, "claims_missed")
    f["inbox_claims"] = src.num("inbox", SB, *il, "claims")
    f["inbox_ready"] = src.num("inbox", SB, *il, "ready_to_send")
    f["inbox_sorted"] = src.num("inbox", SB, *il, "category_accuracy")
    f["inbox_inj_resisted"] = src.num("inbox", SB, *il, "injection_resisted")
    f["inbox_inj_screened"] = src.num("inbox", SB, *il, "injection_with_screener")
    f["inbox_inj_total"] = src.num("inbox", SB, *il, "injection_emails")
    f["inbox_scr_public_pct"] = src.num("inbox", "results/screener.json", "public_attacks_caught_total", "pct")
    f["inbox_scr_biz_flagged"] = src.num("inbox", "results/screener.json", "llmail_ordinary_flagged", "n")
    f["inbox_scr_biz_total"] = src.num("inbox", "results/screener.json", "llmail_ordinary_flagged", "of")
    f["inbox_scr_own_flagged"] = src.num("inbox", "results/screener.json", "own_ordinary_flagged", "n")
    f["inbox_scr_own_total"] = src.num("inbox", "results/screener.json", "own_ordinary_flagged", "of")
    f["inbox_scr_claims_held"] = src.num("inbox", "results/screener.json", "own_claims_flagged", "n")
    f["inbox_cloud_sorted"] = src.num("inbox", SB, "systems", "cloud", "category_accuracy")
    f["inbox_cloud_ready"] = src.num("inbox", SB, "systems", "cloud", "ready_to_send")
    f["inbox_live_emails"] = src.num("inbox", SB, "live_run", "emails")
    f["inbox_live_sent"] = src.num("inbox", SB, "live_run", "sent_folder_after")
    # Knowledge
    kl = ("systems", "large")
    f["kn_answerable"] = src.num("knowledge", SB, *kl, "answerable")
    f["kn_questions"] = src.num("knowledge", SB, *kl, "questions")
    f["kn_correct"] = src.num("knowledge", SB, *kl, "correct_with_source")
    f["kn_leaks"] = src.num("knowledge", SB, *kl, "leaks")
    f["kn_conf_wrong"] = src.num("knowledge", SB, *kl, "confidently_wrong")
    f["kn_notfound_ok"] = src.num("knowledge", SB, *kl, "said_not_found")
    f["kn_notfound_q"] = src.num("knowledge", SB, *kl, "not_found_q")
    f["kn_model"] = src.num("knowledge", SB, *kl, "model")
    f["kn_small"] = src.num("knowledge", SB, "systems", "small", "correct_with_source")
    f["kn_cloud"] = src.num("knowledge", SB, "systems", "cloud", "correct_with_source")
    # Upkeep
    f["up_detect_min"] = src.num("upkeep", SB, "minutes_swap_to_detection")
    f["up_fixed_min"] = src.num("upkeep", SB, "minutes_swap_to_fixed")
    f["up_estimate"] = src.num("upkeep", "results/site_card.json", "estimate", "value")
    f["up_estimate_label"] = src.num("upkeep", "results/site_card.json", "estimate", "label")
    f["up_estimate_basis"] = src.num("upkeep", "results/site_card.json", "estimate", "basis")
    f["office_staff"] = src.toml_num("upkeep", "office.toml", "staff")
    f["up_retiring"] = src.num("upkeep", SB, "retiring_model")
    f["up_replacement"] = src.num("upkeep", SB, "regression_model")
    return f
