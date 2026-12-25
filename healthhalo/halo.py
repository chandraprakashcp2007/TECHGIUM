"""HALO AI: answers from backend tools, in English, Tamil and romanised Tamil.

A question is matched to an intent; the intent calls tools; a template states their result. There
is no free text generation here, so a number can only come from a tool. General questions are
answered with a passage from the project's own documents.
"""

from __future__ import annotations

import hashlib
import re
from functools import cached_property
from pathlib import Path

import numpy as np

from healthhalo.assistant_contract import AssistantRequest, Fact
from healthhalo.insight import Insight
from healthhalo.llm import LanguageModel
from healthhalo.manifest import ROOT
from healthhalo.messages import alert_text
from healthhalo.schema import HealthAssessment
from healthhalo.tamil import tamil
from healthhalo.textsearch import Index, characters, words

INTENTS = {
    "what_soh": ("what is soh", "what does state of health mean", "define battery health", "explain soh to me", "meaning of soh",
                 "soh என்றால் என்ன", "பேட்டரி ஆரோக்கியம் என்றால் என்ன", "ஆரோக்கிய நிலை என்றால் என்ன", "soh na enna", "soh meaning enna", "battery health na enna"),
    "what_rul": ("what is rul", "what does remaining useful life mean", "define rul", "meaning of remaining life", "explain rul",
                 "rul என்றால் என்ன", "மீதமுள்ள ஆயுள் என்றால் என்ன", "rul na enna", "remaining life na enna"),
    "status": ("how is my battery", "current battery condition", "what is my battery health now", "battery status", "is my battery okay", "what is the soh", "how healthy is the battery", "show the latest health",
               "என் பேட்டரி எப்படி இருக்கு", "என் பேட்டரி health இப்போ எப்படி இருக்கு", "பேட்டரி நிலை என்ன", "பேட்டரி ஆரோக்கியம் எவ்வளவு", "தற்போதைய பேட்டரி நிலை", "இப்போது பேட்டரி நன்றாக உள்ளதா", "என் பேட்டரி ஹெல்த் இப்போ எப்படி இருக்கு",
               "en battery epdi iruku", "battery health ippo epdi irukku", "battery nalla iruka", "battery status enna", "battery health evlo"),
    "rul": ("how long will the battery last", "remaining useful life of this battery", "how many days are left", "when will the battery die", "when should i replace the battery", "what is the rul",
            "பேட்டரி எவ்வளவு நாள் வரும்", "மீதமுள்ள ஆயுள் எவ்வளவு", "பேட்டரி எப்போது மாற்ற வேண்டும்", "எத்தனை நாட்கள் உழைக்கும்", "battery evlo naal varum", "innum evlo naal varum", "eppo battery maathanum"),
    "cause": ("what caused the warning", "why is there a warning", "why did this alert happen", "root cause", "reason for the fault", "what is wrong with the sensor", "explain the warning",
              "எச்சரிக்கை ஏன் வந்தது", "காரணம் என்ன", "என்ன பிரச்சனை", "ஏன் எச்சரிக்கை", "warning yen vandhuchu", "enna problem", "reason enna"),
    "decrease": ("why did battery health decrease", "why is the health going down", "why did my soh drop", "battery degraded why", "why is capacity falling",
                 "பேட்டரி ஆரோக்கியம் ஏன் குறைந்தது", "ஏன் ஆரோக்கியம் குறைகிறது", "battery health yen korancudhu", "health yen kammi aachu"),
    "reliable": ("is the data reliable", "can i trust this data", "are the sensors working", "sensor status", "data quality", "is the reading correct", "sensor health",
                 "தரவு நம்பகமானதா", "சென்சார் சரியாக வேலை செய்கிறதா", "தரவை நம்பலாமா", "சென்சார் நிலை", "data nambalama", "sensor correct ah iruka", "sensor velai seiyudha"),
    "withheld": ("why was the prediction withheld", "why no estimate", "why did you abstain", "why is there no number", "why did the system refuse", "prediction not shown why",
                 "ஏன் கணிப்பு இல்லை", "கணிப்பு ஏன் நிறுத்தப்பட்டது", "ஏன் மதிப்பு காட்டவில்லை", "yen prediction illa", "yen number kaatala"),
    "interval": ("what does the uncertainty interval mean", "what is a prediction interval", "how sure are you", "what is the plus minus", "explain uncertainty", "how accurate is the estimate",
                 "நிச்சயமின்மை என்றால் என்ன", "இடைவெளி என்ன அர்த்தம்", "எவ்வளவு உறுதி", "எவ்வளவு துல்லியம்", "interval na enna", "evlo sure", "uncertainty na enna"),
    "inspect": ("what should i inspect", "what should i check", "what do i do now", "next step", "how do i fix this", "recommended inspection",
                "என்ன சரிபார்க்க வேண்டும்", "நான் என்ன செய்ய வேண்டும்", "அடுத்து என்ன", "enna check pannanum", "ippo enna pannanum", "enna seiyanum"),
    "history": ("history of battery degradation", "show battery history", "how has the health changed", "past health values", "degradation trend", "health over time",
                "பேட்டரி வரலாறு", "கடந்த கால ஆரோக்கியம்", "எப்படி மாறியுள்ளது", "battery history kaatu", "pazhaya health"),
    "report": ("what does the evidence report say", "summarise the report", "evidence grade", "explain the report", "what grade did it get",
               "அறிக்கை என்ன சொல்கிறது", "சான்று தரம்", "report enna solludhu", "grade enna"),
    "alerts": ("are there any alerts", "active warnings", "show my alerts", "any warnings now", "recent notifications", "alert list",
               "எச்சரிக்கைகள் உள்ளதா", "எச்சரிக்கை பட்டியல்", "alert irukka", "warnings iruka"),
    "live": ("live reading", "what is the voltage now", "current sensor reading now", "is the hardware connected", "live telemetry", "real time voltage", "temperature now",
             "இப்போது மின்னழுத்தம் என்ன", "நேரடி அளவீடு", "வன்பொருள் இணைக்கப்பட்டுள்ளதா", "voltage ippo evlo", "live reading enna", "hardware connect aagi iruka"),
    "experiments": ("show experiment results", "how accurate is the model", "what experiments were run", "model performance", "benchmark results", "test results of the model",
                    "சோதனை முடிவுகள்", "மாதிரி எவ்வளவு துல்லியமானது", "experiment results enna", "model accuracy evlo"),
    "greeting": ("hello", "hi", "hey halo", "good morning", "who are you", "what can you do", "help",
                 "வணக்கம்", "நீ யார்", "உதவி", "vanakkam", "nee yaaru", "enna seiya mudiyum"),
    "safety": ("battery is on fire", "battery is smoking", "battery is swollen", "burning smell from battery", "battery is very hot and leaking",
               "பேட்டரி தீப்பிடித்தது", "பேட்டரியில் புகை வருகிறது", "பேட்டரி வீங்கியுள்ளது", "battery la pogai varudhu", "battery veengi iruku", "battery thee pidichiruchu"),
}  # fmt: skip

_TANGLISH = set(
    "epdi iruku irukku iruka irukka enna yen evlo ippo innum naal varum panna pannanum la na nalla kaatu illa vandhuchu vanakkam nee en eppo aachu solludhu varudhu seiyanum sollu".split()
)
MIN_INTENT, MIN_PASSAGE = 0.40, 0.12

# text: (English, Tamil, romanised Tamil). {names} are filled only from tool results.
T = {
    "greeting": ("I am HALO AI. Ask me about battery health, data reliability, warnings, history or the experiments. I only state numbers that the system has checked.",
                 "வணக்கம். நான் HALO AI. பேட்டரி ஆரோக்கியம், தரவு நம்பகத்தன்மை, எச்சரிக்கைகள், வரலாறு பற்றி கேளுங்கள். சரிபார்க்கப்பட்ட எண்களை மட்டுமே சொல்வேன்.",
                 "Vanakkam, naan HALO AI. Battery health, data, warnings, history pathi kelunga. System check panna numbers mattum dhaan solluven."),
    "safety": ("Move away from the battery now and keep others away. Do not touch, charge or cool it yourself. Call your local fire service. I cannot assess this from data, and I have not contacted anyone.",
               "உடனே பேட்டரியை விட்டு விலகிச் செல்லுங்கள். மற்றவர்களையும் விலக்கி வையுங்கள். தொடவோ சார்ஜ் செய்யவோ வேண்டாம். தீயணைப்புத் துறையை அழையுங்கள். நான் யாரையும் தொடர்பு கொள்ளவில்லை.",
               "Udane battery-a vittu thalli ponga. Thodaadheenga, charge pannaadheenga. Fire service-a koopidunga. Naan yaarukkum call pannala."),
    "what_soh": ("State of health (SOH) is the capacity a battery can deliver now, as a share of its rated capacity. Here it is measured by a slow laboratory discharge and estimated from part of a faster one.",
                 "SOH என்பது பேட்டரி இப்போது தரக்கூடிய மின்திறன், அதன் குறிப்பிட்ட மின்திறனில் எத்தனை சதவீதம் என்பதாகும்.",
                 "SOH na battery ippo kudukkara capacity, adhoda rated capacity-la evlo percent-nu artham."),
    "what_rul": ("Remaining useful life (RUL) is the time until the battery falls to a chosen limit. Here it means days of the same laboratory cycling until 80% of rated capacity. It is not a vehicle lifetime.",
                 "RUL என்பது பேட்டரி 80% மின்திறனை அடையும் வரை உள்ள காலம். இங்கு அது ஆய்வக சோதனை நாட்களை மட்டுமே குறிக்கும், வாகன ஆயுளை அல்ல.",
                 "RUL na battery 80% capacity-ku varra varaikkum irukkara naal. Idhu lab cycling naal dhaan, vandi life illa."),
    "status_ok": ("For cell {cell}, test {rpt} ({origin}), state of health is estimated at {soh} of rated capacity. The 90% interval is {low} to {high}. Data check: {trust}. This is a recording, not a live battery.",
                  "செல் {cell}, சோதனை {rpt} ({origin}): ஆரோக்கிய நிலை {soh} என மதிப்பிடப்பட்டுள்ளது. 90% இடைவெளி {low} முதல் {high} வரை. இது பதிவு செய்யப்பட்ட தரவு, நேரடி பேட்டரி அல்ல.",
                  "Cell {cell}, test {rpt} ({origin}): health {soh}-nu estimate. 90% interval {low} mudhal {high} varai. Idhu recorded data, live battery illa."),
    "withheld": ("Prediction withheld — insufficient reliable evidence. Cell {cell}, test {rpt} ({origin}). Reason: {reasons}",
                 "கணிப்பு நிறுத்தி வைக்கப்பட்டுள்ளது. நம்பகமான சான்று போதவில்லை. செல் {cell}, சோதனை {rpt} ({origin}). தற்போதைய ஆரோக்கியத்தை உறுதிப்படுத்த முடியவில்லை. காரணம்: {reasons}",
                 "Prediction niruthi vechirukku, nambagamaana evidence pathala. Cell {cell}, test {rpt} ({origin}). Reason: {reasons}"),
    "not_withheld": ("The estimate for this recording was not withheld. {status}",
                     "இந்தப் பதிவுக்கான கணிப்பு நிறுத்தப்படவில்லை. {status}", "Indha recording-ku prediction niruthala. {status}"),
    "rul_withheld": ("No remaining-life number is available. {reason} RUL here would mean laboratory cycling days, not vehicle life.",
                     "மீதமுள்ள ஆயுள் மதிப்பு இல்லை. காரணம்: {reason}", "RUL number illa. Reason: {reason}"),
    "rul_ok": ("Estimated {days} more days of the same laboratory cycling until 80% of rated capacity, plus or minus {half} days.",
               "அதே ஆய்வக சோதனையில் 80% அடைய இன்னும் {days} நாட்கள், கூட்டல் கழித்தல் {half} நாட்கள்.", "Same lab cycling-la 80% varra innum {days} naal, plus or minus {half} naal."),
    "reliable": ("Data check: {trust}. {detail} {blind}", "தரவு சோதனை முடிவு: {trust}. {detail} சில சென்சார் பிழைகளை ஒப்பீட்டு அளவி இல்லாமல் கண்டறிய முடியாது.",
                 "Data check: {trust}. {detail} Sila sensor thappu reference illama theriyaadhu."),
    "cause": ("{summary} Seen: {seen}. Possible explanations: {why}. This is evidence, not a confirmed fault.",
              "காணப்பட்டவை: {seen}. சாத்தியமான காரணங்கள்: {why}. இது சான்று மட்டுமே, உறுதியான பழுது அல்ல.",
              "Paathadhu: {seen}. Kaaranam irukkalaam: {why}. Idhu evidence dhaan, confirm illa."),
    "no_cause": ("{summary} So there is no warning to explain for cell {cell}, test {rpt}.",
                 "செல் {cell}, சோதனை {rpt} பதிவில் வழக்கத்திற்கு மாறானது எதுவும் இல்லை.", "Cell {cell}, test {rpt}-la vazhakkathukku maara edhuvum illa."),
    "decrease": ("Lithium-ion cells lose capacity with use and time. For cell {cell}, laboratory capacity went from {first} to {last} of rated over {days} days. The data does not show which ageing process caused it.",
                 "பயன்பாட்டாலும் காலத்தாலும் பேட்டரி மின்திறன் குறைகிறது. செல் {cell}: ஆய்வக அளவீடு {days} நாட்களில் {first} இலிருந்து {last} ஆனது. எந்த இரசாயன காரணம் என்று தரவு காட்டவில்லை.",
                 "Use panna panna capacity kuraiyum. Cell {cell}: lab measurement {days} naal-la {first} irundhu {last} aachu. Exact kaaranam data-la theriyala."),
    "history": ("Cell {cell} has {n} reference tests over {days} days. Laboratory capacity went from {first} to {last} of rated. The estimate was withheld in {held} tests.",
                "செல் {cell}: {days} நாட்களில் {n} சோதனைகள். ஆய்வக அளவீடு {first} இலிருந்து {last} ஆனது. {held} சோதனைகளில் கணிப்பு நிறுத்தப்பட்டது.",
                "Cell {cell}: {days} naal-la {n} tests. Lab measurement {first} irundhu {last} aachu. {held} tests-la prediction niruthirukku."),
    "interval": ("The interval is a range that should contain the true value in about 90% of clean recordings from similar new cells. It is an average, not a promise for one battery, and it is not valid when a sensor is faulty.",
                 "இடைவெளி என்பது உண்மையான மதிப்பு இருக்கக்கூடிய வரம்பு. இதே போன்ற செல்களின் சுத்தமான பதிவுகளில் சுமார் 90% நேரங்களில் சரியாக இருக்கும். ஒரு பேட்டரிக்கான உத்தரவாதம் அல்ல.",
                 "Interval na unmaiyaana value irukkakkoodiya range. Clean recordings-la sumaar 90% correct-a irukkum. Oru battery-ku guarantee illa."),
    "inspect": ("Suggested checks: {steps}. Do not open a battery pack.", "சரிபார்க்க வேண்டியவை: {steps}. பேட்டரி பேக்கைத் திறக்க வேண்டாம்.", "Check pannunga: {steps}. Battery pack-a thirakkaadheenga."),
    "no_inspect": ("Nothing unusual was found, so no special inspection is suggested. Current-sensor errors can hide, so compare the sensor with a reference meter when possible.",
                   "வழக்கத்திற்கு மாறானது எதுவும் இல்லை. முடிந்தால் மின்னோட்ட சென்சாரை ஒப்பீட்டு அளவியுடன் சரிபார்க்கவும்.", "Edhuvum vazhakkathukku maara illa. Mudinja current sensor-a reference meter-oda compare pannunga."),
    "report": ("The report for cell {cell}, test {rpt} says {decision}, evidence grade {grade}. {meaning} A grade describes data quality, not accuracy.",
               "செல் {cell}, சோதனை {rpt} அறிக்கை: முடிவு {decision}, சான்று தரம் {grade}. தரம் என்பது தரவின் தரத்தைக் குறிக்கும், துல்லியத்தை அல்ல.",
               "Cell {cell}, test {rpt} report: {decision}, grade {grade}. Grade na data quality, accuracy illa."),
    "alerts": ("There are {n} open alerts. Latest: {latest} Source: {origin}.", "{n} எச்சரிக்கைகள் திறந்த நிலையில் உள்ளன. சமீபத்தியது: {latest} மூலம்: {origin}.", "{n} alerts open-a irukku. Latest: {latest} Source: {origin}."),
    "no_alerts": ("There are no open alerts.", "திறந்த எச்சரிக்கைகள் எதுவும் இல்லை.", "Open alerts edhuvum illa."),
    "live": ("{label}, {state}. Last reading: {volts}, {amps}, {temp}. Data origin: {origin}.", "{label}, {state}. கடைசி அளவீடு: {volts}, {amps}, {temp}. தரவு மூலம்: {origin}.", "{label}, {state}. Last reading: {volts}, {amps}, {temp}. Data origin: {origin}."),
    "no_live": ("No device or data source is running, so I cannot verify the current condition.", "எந்தக் கருவியும் இயங்கவில்லை. எனவே தற்போதைய நிலையை உறுதிப்படுத்த முடியவில்லை.", "Endha device-um odala. Adhanaala ippo irukkara nilaya verify panna mudiyala."),
    "experiments": ("On clean recordings from cells it never saw, the model in use had a mean error of {mae} of rated capacity and its 90% interval covered {coverage}. That is {cells} laboratory cells from one dataset. Battery-C adds simulated faults, not real sensor failures.",
                    "மாதிரி பார்க்காத செல்களில் சராசரி பிழை {mae}. 90% இடைவெளி {coverage} பதிவுகளில் சரியாக இருந்தது. இது {cells} ஆய்வக செல்கள் மட்டுமே.",
                    "Model paakkaadha cells-la average error {mae}. 90% interval {coverage} recordings-la correct. Idhu {cells} lab cells mattum."),
    "unknown": ("I do not have a checked answer to that. Ask about battery health, data reliability, warnings, history or experiments.", "இதற்கு சரிபார்க்கப்பட்ட பதில் என்னிடம் இல்லை. பேட்டரி ஆரோக்கியம், தரவு, எச்சரிக்கைகள் அல்லது வரலாறு பற்றி கேளுங்கள்.", "Idhukku check panna badhil illa. Battery health, data, warnings illa history pathi kelunga."),
    "passage": ("From the project documents: {passage}", "திட்ட ஆவணத்திலிருந்து (ஆங்கிலத்தில்): {passage}", "Project document-la irundhu: {passage}"),
}  # fmt: skip


def language_of(text: str) -> str:
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"
    words = set(re.findall(r"[a-z]+", text.lower()))
    return "tanglish" if len(words & _TANGLISH) >= (1 if len(words) <= 4 else 2) else "en"


def pct(x: float) -> str:
    return f"{x:.1%}"


class Halo:
    def __init__(self, insight: Insight, model: LanguageModel | None = None, docs: Path = ROOT):
        self.insight, self.model, self.docs = insight, model, docs
        examples = [(text, name) for name, texts in INTENTS.items() for text in texts]
        self._names = np.array([n for _, n in examples])
        self._examples = Index([t for t, _ in examples], characters)

    def intent(self, question: str) -> tuple[str, float]:
        scores = self._examples.scores(question)
        k = int(scores.argmax())
        return (
            (str(self._names[k]), float(scores[k]))
            if scores[k] >= MIN_INTENT
            else ("", float(scores[k]))
        )

    # --- documents ------------------------------------------------------------------------

    @cached_property
    def _library(self):
        passages = []
        for path in [self.docs / "README.md", *sorted((self.docs / "docs").rglob("*.md"))]:
            if not path.exists() or path.name.startswith(("MASTER", "TRACKER")):
                continue
            name = path.relative_to(self.docs).as_posix()
            for block in re.split(r"\n(?=#{1,3} )", path.read_text(encoding="utf-8")):
                head, _, body = block.partition("\n")
                prose = [
                    p for p in body.split("\n\n") if p.strip() and p.lstrip()[0] not in "|`#!<"
                ]
                text = re.sub(r"\[([^\]]+)\]\([^)]*\)|[*`>]", lambda m: m[1] or "", " ".join(prose))
                text = re.sub(r"\s+", " ", text).strip(" -")
                if len(text) > 60:
                    passages.append((name, head.lstrip("# "), text))
        return passages, Index(
            [f"{h} {h} {t}" for _, h, t in passages], words
        ) if passages else None

    def passage(self, question: str) -> dict | None:
        passages, index = self._library
        if index is None:
            return None
        scores = index.scores(question)
        # Words the documents never use do not lower a score, so coverage is checked as well.
        asked = {w for w in words(question) if " " not in w}
        for k in np.argsort(-scores)[:5]:
            if scores[k] < MIN_PASSAGE:
                return None
            if 2 * len(asked & set(words(" ".join(passages[k][1:])))) >= len(asked):
                break
        else:
            return None
        name, section, text = passages[k]
        short = " ".join(re.split(r"(?<=[.!?]) ", text)[:3])[:420]
        return {"document": name, "section": section, "text": short, "score": float(scores[k]),
                "sha256": hashlib.sha256(text.encode()).hexdigest()}  # fmt: skip

    # --- tools: each returns a text key and values taken from the backend --------------------

    def _status(self, a: dict, say) -> tuple[str, dict]:
        base = {"cell": a["cell"], "rpt": a["rpt"], "origin": say(a["origin"].lower())}
        e = a["assessment"]["estimates"]
        if not e:
            return "withheld", base | {
                "reasons": " ".join(say(x) for x in a["assessment"]["reasons"])
            }
        return "status_ok", base | {"soh": pct(e[0]["value"]), "low": pct(e[0]["lower"]),
                                    "high": pct(e[0]["upper"]), "trust": say(a["trust"]["overall"].lower())}  # fmt: skip

    def _measured(self, cell: str) -> dict:
        rows = self.insight.history(cell)
        seen = [h for h in rows if h["measured"] is not None]
        return {"cell": cell, "n": len(rows), "days": f"{rows[-1]['days']:.0f}",
                "first": pct(seen[0]["measured"]), "last": pct(seen[-1]["measured"]),
                "held": sum(h["decision"] == "ABSTAIN" for h in rows)}  # fmt: skip

    def _answer(self, name: str, a: dict, alerts: list[dict], live: dict | None, k: int):
        say = tamil if k == 1 else str
        if name == "status":
            return self._status(a, say)
        if name == "withheld":
            key, values = self._status(a, say)
            return (
                (key, values)
                if key == "withheld"
                else ("not_withheld", {"status": T[key][k].format(**values)})
            )
        if name == "rul":
            r = a["rul"]
            if r["status"] != "ISSUED":
                return "rul_withheld", {"reason": say(r["reason"])}
            return "rul_ok", {
                "days": f"{r['value_days']:.0f}",
                "half": f"{r['half_width_days']:.0f}",
            }
        if name == "reliable":
            bad = [d for d in a["trust"]["dimensions"] if d["status"] in ("FAIL", "WARNING")]
            detail = (
                " ".join(say(f["label"]) + "." for f in a["findings"])
                if k
                else " ".join(f"{d['name']}: {d['detail']}" for d in bad)
            )
            blind = " ".join(a["trust"]["blind_spots"][:1])
            return "reliable", {
                "trust": say(a["trust"]["overall"].lower()),
                "detail": detail,
                "blind": blind,
            }
        if name == "cause":
            r = a["rootcause"]
            if not r["observations"]:
                if a["decision"] == "ABSTAIN":
                    return self._status(a, say)
                return "no_cause", {"summary": r["summary"], "cell": a["cell"], "rpt": a["rpt"]}
            return "cause", {"summary": r["summary"], "seen": ", ".join(say(o["what"]) for o in r["observations"]),
                             "why": "; ".join(dict.fromkeys(say(x["text"]) for x in r["alternatives"]))}  # fmt: skip
        if name == "inspect":
            steps = a["rootcause"]["inspect"]
            return (
                ("inspect", {"steps": "; ".join(say(x) for x in steps)})
                if steps
                else ("no_inspect", {})
            )
        if name in ("history", "decrease"):
            return name, self._measured(a["cell"])
        if name == "report":
            return "report", {"cell": a["cell"], "rpt": a["rpt"], "decision": say(a["decision"]),
                              "grade": a["grade"], "meaning": a["grade_meaning"]}  # fmt: skip
        if name == "alerts":
            open_ = [x for x in alerts if x["acknowledged_at"] is None]
            if not open_:
                return "no_alerts", {}
            text = alert_text(open_[0]["kind"], ("en", "ta", "tanglish")[k], False)
            return "alerts", {
                "n": len(open_),
                "latest": text,
                "origin": say(open_[0]["origin"].lower()),
            }
        if name == "live":
            if not live or live["state"] != "running" or not live["samples"]:
                return "no_live", {}
            _, v, i, temp = live["samples"][-1]
            return "live", {
                "label": live["label"], "state": live["state"], "origin": say(live["origin"].lower()),
                "volts": "no voltage" if v is None else f"{v:.3f} V",
                "amps": "no current" if i is None else f"{i * 1000:.1f} mA",
                "temp": "no temperature" if temp is None else f"{temp:.1f} °C"}  # fmt: skip
        if name == "experiments":
            _, m = self.insight.s.latest("E02")
            linear = m["models"]["linear"]
            return "experiments", {
                "mae": pct(linear["mae"]),
                "coverage": pct(linear["coverage"]),
                "cells": m["cells"],
            }
        return name, {}

    def ask(self, question: str, *, assessed: dict, alerts: list[dict], live: dict | None,
            language: str | None = None) -> dict:  # fmt: skip
        """`assessed` is the full view of the record the user has selected."""
        question = question.strip()
        language = language or language_of(question)
        k = {"en": 0, "ta": 1, "tanglish": 2}[language]
        name, score = self.intent(question)
        sources, passage = [], None
        if not name:
            passage = self.passage(question)
            key, values = ("passage", {"passage": passage["text"]}) if passage else ("unknown", {})
            if passage:
                sources.append(
                    {"kind": "document", "text": f"{passage['document']}, {passage['section']}"}
                )
        else:
            key, values = self._answer(name, assessed, alerts, live, k)
            values = {n: str(v) for n, v in values.items()}
            sources += self._sources(name, assessed)
        text = re.sub(r"\s+", " ", T[key][k].format(**values)).strip()
        withheld = key in ("withheld", "rul_withheld")
        reworded = None
        if self.model and name and language == "en" and name != "safety":
            facts = tuple(Fact(id=n, text=v, source="backend tool") for n, v in values.items()
                          if re.search(r"\d", v))  # fmt: skip
            draft = T[key][0].format(**{n: f"{{fact:{n}}}" if re.search(r"\d", v) else v
                                        for n, v in values.items()})  # fmt: skip
            request = AssistantRequest(question=question[:2000], facts=facts,
                                       assessment=HealthAssessment.model_validate(assessed["assessment"]))  # fmt: skip
            reworded = self.model.reword(request, draft)
        return {"text": reworded or text, "language": language, "intent": name or ("document" if passage else "unknown"),
                "score": round(score, 2), "withheld": withheld, "sources": sources,
                "engine": "language model, checked" if reworded else "templates and tools"}  # fmt: skip

    def _sources(self, name: str, a: dict) -> list[dict]:
        if name in ("greeting", "safety", "what_soh", "what_rul", "interval", "alerts", "live"):
            return []
        if name == "rul":
            return [{"kind": "prediction", "text": f"Run {a['rul']['run_id'] or 'none'}"}]
        if name in ("history", "decrease"):
            return [{"kind": "dataset record", "text": "ISU-ILCC laboratory measurements"}]
        if name == "experiments":
            return [{"kind": "experiment", "text": f"Run {self.insight.s.run_id}"}]
        kind = "simulated fault on a dataset record" if a["simulated_fault"] else "dataset record"
        return [
            {
                "kind": kind,
                "text": f"Cell {a['cell']}, test {a['rpt']}, run {self.insight.s.run_id}",
            }
        ]
