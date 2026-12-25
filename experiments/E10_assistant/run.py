"""E10: does HALO AI understand written and spoken questions? Not a battery experiment.

Questions are in tests/halo_questions.json. They were written by the developer after the example
phrases, and none was used to choose a setting. Speech is synthetic (local TTS), so the spoken
result is an upper bound for real people, accents and noise.
"""

import argparse
import json
from pathlib import Path

from healthhalo.halo import Halo, language_of
from healthhalo.manifest import ROOT, write_manifest
from healthhalo.voice import Voice

QUESTIONS = ROOT / "tests" / "halo_questions.json"


def distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        previous, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (x != y))
    return row[-1]


def plain(text: str) -> str:
    return "".join(c for c in text.lower() if c not in "?.,!-'\"").strip()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    halo, voice = Halo(insight=None), Voice()
    rows = []
    for text, want in json.loads(QUESTIONS.read_text(encoding="utf-8")):
        lang = language_of(text)
        rows.append({"question": text, "want": want, "language": lang, "got": halo.intent(text)[0]})
        if lang != "tanglish" and (lang == "en" or not any("a" <= c <= "z" for c in text.lower())):
            try:
                heard = voice.listen(voice.speak(text, lang), lang)
            except Exception as e:  # recorded as a failure to understand
                heard = ""
                rows[-1]["error"] = type(e).__name__
            a, b = plain(text), plain(heard)
            rows[-1] |= {
                "heard": heard,
                "heard_intent": halo.intent(heard)[0],
                "cer": distance(a, b) / len(a),
            }

    def score(part, key="got"):
        return {"n": len(part), "correct": sum(r[key] == r["want"] for r in part)}

    spoken = [r for r in rows if "heard" in r]
    metrics = {
        "written": {"all": score(rows)} | {k: score([r for r in rows if r["language"] == k]) for k in ("en", "ta", "tanglish")},
        "spoken_synthetic": {
            k: score(p, "heard_intent") | {"mean_character_error": sum(r["cer"] for r in p) / len(p)}
            for k in ("en", "ta") if (p := [r for r in spoken if r["language"] == k])
        },
        "rows": rows,
    }  # fmt: skip
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False), encoding="utf-8"
    )
    write_manifest(
        args.out, experiment_id="E10", seed=0, config={"questions": len(rows)}, is_synthetic=True,
        inputs=[QUESTIONS],
        limitations=["Questions written by the developer.", "Spoken questions are synthetic speech."],
    )  # fmt: skip
    print(json.dumps({k: metrics[k] for k in ("written", "spoken_synthetic")}, indent=1))
    for r in rows:
        if r["got"] != r["want"] or r.get("heard_intent", r["want"]) != r["want"]:
            print(r)


if __name__ == "__main__":
    main()
