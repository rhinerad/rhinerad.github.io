# rhinerad.github.io

Source of my site. The front page tells one story: an invented small insurance agency, four jobs an AI assistant handles there, what a person still checks, and the report the owner gets each month. Each job has a click-through page built from that demo's recorded run.

Everything is generated from the demos' own result files, so no number on the site is typed in by hand:

```bash
python build.py        # index.html, work/*.html, media/, img/wrong/, numbers-used.json
python sales_pack.py   # sales-pack/*.pdf
```

Both expect the demo repos beside this one (`../insurance-intake-demo`, `../inbox-assistant-demo`, `../office-knowledge-assistant`, `../ai-upkeep-demo`, plus the three earlier demos for the "More work" section), or pass `--root DIR`. `build.py` needs `ffmpeg` once to cut the four screenshots in `img/wrong/` from the demos' recordings, and Pillow to size the document images. `sales_pack.py` needs `fpdf2`.

`numbers-used.json` lists every number the build read, with the file and key it came from.

| Page | Built from |
|---|---|
| `index.html` | `template.html` and each demo's `results/scoreboard.json`, `results/site_card.json` |
| `work/documents.html` | `insurance-intake-demo/results/replay/index.json` |
| `work/inbox.html` | `inbox-assistant-demo/results/replay/*.json` |
| `work/questions.html` | `office-knowledge-assistant/results/replay/*.json` |
| `work/upkeep.html` | `ai-upkeep-demo/results/replay/drill.json` |
| `sales-pack/` | the same facts; the upkeep demo's sample monthly report; the pilot kit's data-handling sheet |

All office data is invented sample data. No trackers or cookies.
