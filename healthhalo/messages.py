"""Alert text and spoken numbers in English, Tamil and romanised Tamil."""

from __future__ import annotations

import re

SEVERITIES = ("INFO", "NOTICE", "WARNING", "CRITICAL", "DATA UNRELIABLE")

# kind: (English, Tamil, romanised Tamil)
TEXT = {
    "data_unreliable": (
        "Battery data is not reliable. The current battery health cannot be confirmed.",
        "உங்கள் பேட்டரியின் தரவு நம்பகத்தன்மை குறைந்துள்ளது. தற்போது துல்லியமான பேட்டரி ஆரோக்கிய "
        "மதிப்பை உறுதிப்படுத்த முடியவில்லை.",
        "Unga battery data nambagama illa. Ippo battery health-a urudhi panna mudiyala.",
    ),
    "sensor_warning": (
        "A sensor reading looks unusual. Check the sensor and its wiring.",
        "ஒரு சென்சார் அளவீடு வழக்கத்திற்கு மாறாக உள்ளது. சென்சாரையும் அதன் இணைப்புகளையும் சரிபார்க்கவும்.",
        "Oru sensor reading vazhakkathukku maara irukku. Sensor-um wiring-um check pannunga.",
    ),
    "limit": (
        "A reading is above the configured bench limit. Switch off the bench supply.",
        "ஒரு அளவீடு நிர்ணயித்த வரம்பை மீறியுள்ளது. சோதனை மின்வழங்கியை நிறுத்தவும்.",
        "Oru reading set panna limit-a thaandiduchu. Bench supply-a off pannunga.",
    ),
    "health_low": (
        "Estimated battery health is below 80 percent of rated capacity. See the battery report.",
        "வணக்கம். மதிப்பிடப்பட்ட பேட்டரி ஆரோக்கியம் எண்பது சதவீதத்திற்கும் கீழே உள்ளது. தயவுசெய்து "
        "ஹெல்த் ஹேலோ செயலியில் பேட்டரி அறிக்கையைப் பார்க்கவும்.",
        "Vanakkam. Battery health 80 percent-ku keezha irukku. HEALTHHALO app-la report paarunga.",
    ),
    "health_change": (
        "Battery health changed more than this cell's history suggests. Repeat the test.",
        "வணக்கம். உங்கள் மின்சார வாகனத்தின் பேட்டரி ஆரோக்கியத்தில் மாற்றம் கண்டறியப்பட்டுள்ளது. "
        "தயவுசெய்து ஹெல்த் ஹேலோ செயலியில் பேட்டரி அறிக்கையைப் பார்க்கவும்.",
        "Vanakkam. Battery health-la ethirpaaratha maatram theriyuthu. Report paarunga.",
    ),
    "connection": (
        "The measurement device stopped sending data.",
        "அளவீட்டுக் கருவியிலிருந்து தரவு வருவது நின்றுவிட்டது.",
        "Measurement device-la irundhu data varala.",
    ),
    "test": (
        "This is a test alert. No battery problem was found.",
        "இது ஒரு சோதனை எச்சரிக்கை. பேட்டரியில் எந்தப் பிரச்சனையும் கண்டறியப்படவில்லை.",
        "Idhu oru test alert. Battery-la endha problem-um illa.",
    ),
}
SIMULATED = (
    "Simulated event.",
    "இது ஒரு மாதிரி நிகழ்வு.",
    "Idhu simulation dhaan.",
)
COLUMN = {"en": 0, "ta": 1, "tanglish": 2}


def alert_text(kind: str, language: str, simulated: bool) -> str:
    k = COLUMN[language]
    return f"{SIMULATED[k]} {TEXT[kind][k]}" if simulated else TEXT[kind][k]


# --- numbers for speech: the voice models only know letters -----------------------------------

_TA_ONES = ("பூஜ்ஜியம் ஒன்று இரண்டு மூன்று நான்கு ஐந்து ஆறு ஏழு எட்டு ஒன்பது பத்து பதினொன்று பன்னிரண்டு "
            "பதின்மூன்று பதினான்கு பதினைந்து பதினாறு பதினேழு பதினெட்டு பத்தொன்பது").split()  # fmt: skip
_TA_TENS = "_ _ இருபது முப்பது நாற்பது ஐம்பது அறுபது எழுபது எண்பது தொண்ணூறு".split()
_TA_TENS_JOIN = "_ _ இருபத்து முப்பத்து நாற்பத்து ஐம்பத்து அறுபத்து எழுபத்து எண்பத்து தொண்ணூற்று".split()
_TA_HUNDREDS = "_ நூறு இருநூறு முந்நூறு நானூறு ஐந்நூறு அறுநூறு எழுநூறு எண்ணூறு தொள்ளாயிரம்".split()
_TA_HUNDREDS_JOIN = (
    "_ நூற்று இருநூற்று முந்நூற்று நானூற்று ஐந்நூற்று அறுநூற்று எழுநூற்று எண்ணூற்று தொள்ளாயிரத்து".split()
)
_EN_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
            "fifteen sixteen seventeen eighteen nineteen").split()  # fmt: skip
_EN_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _whole(n: int, language: str) -> str:
    ta = language == "ta"
    if n < 20:
        return (_TA_ONES if ta else _EN_ONES)[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        if ta:
            return _TA_TENS[tens] if not ones else f"{_TA_TENS_JOIN[tens]} {_TA_ONES[ones]}"
        return _EN_TENS[tens] if not ones else f"{_EN_TENS[tens]} {_EN_ONES[ones]}"
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        if ta:
            if not rest:
                return _TA_HUNDREDS[hundreds]
            return f"{_TA_HUNDREDS_JOIN[hundreds]} {_whole(rest, 'ta')}"
        head = f"{_EN_ONES[hundreds]} hundred"
        return head if not rest else f"{head} and {_whole(rest, 'en')}"
    return " ".join(_whole(int(c), language) for c in str(n))  # read long numbers digit by digit


def say_number(text: str, language: str) -> str:
    whole, _, fraction = text.partition(".")
    out = _whole(int(whole), language)
    if fraction:
        point = "புள்ளி" if language == "ta" else "point"
        out += f" {point} " + " ".join(_whole(int(c), language) for c in fraction)
    return out


_SPOKEN = {
    "ta": {"HEALTHHALO": "ஹெல்த் ஹேலோ", "HALO AI": "ஹேலோ ஏ ஐ", "SOH": "ஆரோக்கிய நிலை",
           "RUL": "மீதமுள்ள ஆயுள்", "mV": "மில்லி வோல்ட்", "mA": "மில்லி ஆம்பியர்", "°C": "டிகிரி",
           "V": "வோல்ட்", "%": "சதவீதம்"},
    "en": {"HEALTHHALO": "health halo", "SOH": "state of health", "RUL": "remaining useful life",
           "mV": "millivolts", "mA": "milliamps", "°C": "degrees celsius", "V": "volts",
           "%": "percent"},
}  # fmt: skip


def for_speech(text: str, language: str) -> str:
    """Spell out numbers, units and names, because the voice models skip unknown characters."""
    language = "ta" if language == "ta" else "en"
    for name, spoken in _SPOKEN[language].items():
        if name.isalpha() or " " in name:
            text = re.sub(rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])", spoken, text)
        else:
            text = text.replace(name, f" {spoken}")
    text = re.sub(r"\d+(?:\.\d+)?", lambda m: f" {say_number(m[0], language)} ", text)
    return re.sub(r"\s+", " ", text).strip()
