"""Tamil for sentences the backend produces in English. Written by the developer, not reviewed."""

from __future__ import annotations

TAMIL = {
    # decision gate
    "The signal does not come from a validated battery test.": "இந்த அளவீடு சரிபார்க்கப்பட்ட பேட்டரி சோதனையிலிருந்து வரவில்லை.",
    "The recording does not cover the required 4.0 V to 3.6 V window.": "பதிவு தேவையான மின்னழுத்த வரம்பை முழுமையாகக் கொண்டிருக்கவில்லை.",
    "There is too little calibration data for an interval.": "இடைவெளியைக் கணக்கிடப் போதுமான தரவு இல்லை.",
    "The prediction interval is wider than the configured limit.": "கணிப்பின் நிச்சயமின்மை அனுமதித்த அளவை விட அதிகம்.",
    # checks
    "Missing values": "சில அளவீடுகள் இல்லை", "Data gap": "அளவீடுகளுக்கு இடையே நீண்ட இடைவெளி",
    "Sampling interval": "அளவீடுகள் மெதுவாக வருகின்றன", "Timestamp order": "நேர வரிசை தவறாக உள்ளது",
    "Stuck voltage": "மின்னழுத்த அளவீடு மாறாமல் நிற்கிறது", "Voltage jump": "மின்னழுத்தம் திடீரென மாறியது",
    "Voltage noise": "மின்னழுத்த அளவீட்டில் இரைச்சல் அதிகம்", "Current jump": "மின்னோட்டம் திடீரென மாறியது",
    "Current noise": "மின்னோட்ட அளவீட்டில் இரைச்சல் அதிகம்",
    "Voltage-charge consistency": "மின்னழுத்தமும் மின்னூட்டமும் பொருந்தவில்லை",
    "Current against programme": "மின்னோட்டம் எதிர்பார்த்த அளவில் இல்லை", "Current drift": "மின்னோட்ட அளவீடு மெல்ல நகர்கிறது",
    "Change from this cell's own history": "இந்தச் செல்லின் முந்தைய போக்கிலிருந்து பெரிய மாற்றம்",
    # remaining life
    "The state-of-health estimate was withheld.": "ஆரோக்கிய நிலை மதிப்பீடு நிறுத்தப்பட்டுள்ளது.",
    "Fewer than three accepted earlier estimates.": "முந்தைய மதிப்பீடுகள் மூன்றுக்கும் குறைவு.",
    "The cell is already below 80% of rated capacity.": "செல் ஏற்கனவே 80% மின்திறனுக்குக் கீழே உள்ளது.",
    "The interval is wider than 60 days on either side.": "நிச்சயமின்மை இரு பக்கமும் 60 நாட்களை விட அதிகம்.",
    "Experiment E08 has not been run.": "இதற்கான சோதனை இன்னும் நடத்தப்படவில்லை.",
    # states
    "unreliable": "நம்பகமற்றது", "doubtful": "சந்தேகத்திற்குரியது", "no fault found": "பிழை எதுவும் கண்டறியப்படவில்லை",
    "recorded": "பதிவு செய்யப்பட்ட தரவு", "simulated fault": "மாதிரிப் பிழை", "synthetic": "செயற்கைத் தரவு",
    "hardware": "வன்பொருள்", "test": "சோதனை", "NORMAL": "இயல்பு", "WARNING": "எச்சரிக்கை", "ABSTAIN": "நிறுத்தி வைப்பு",
    # possible explanations
    "Loose connector, logger overload or a radio gap": "தளர்ந்த இணைப்பு அல்லது பதிவுக் கருவியின் சுமை",
    "Logger restart, pause in the test or a lost connection": "பதிவுக் கருவி மறுதொடக்கம், சோதனை நிறுத்தம் அல்லது இணைப்புத் துண்டிப்பு",
    "A different logger setting or export": "பதிவுக் கருவியின் வேறு அமைப்பு",
    "Clock reset, export rounding or merged files": "கடிகார மீட்டமைப்பு அல்லது கோப்புகள் இணைப்பு",
    "Frozen converter, repeated value after a lost reading, or coarse resolution": "உறைந்த சென்சார் அல்லது மீண்டும் வந்த பழைய மதிப்பு",
    "Loose sense wire, load change or a sensor step": "தளர்ந்த கம்பி, சுமை மாற்றம் அல்லது சென்சார் தாவல்",
    "Electrical interference, poor ground or a noisy load": "மின் குறுக்கீடு அல்லது மோசமான நிலமிணைப்பு",
    "Real load change, range switching or a sensor step": "உண்மையான சுமை மாற்றம் அல்லது சென்சார் தாவல்",
    "Electrical interference or a noisy load": "மின் குறுக்கீடு அல்லது இரைச்சலான சுமை",
    "Unusual ageing, a different temperature or rate, or a wrong voltage or current reading": "வழக்கமற்ற முதுமை, வேறு வெப்பநிலை அல்லது தவறான அளவீடு",
    "Wrong current scale or offset, or a different test programme": "மின்னோட்ட அளவுத்திருத்தப் பிழை அல்லது வேறு சோதனை முறை",
    "Sensor warming up, or a programme that changes the current": "சென்சார் சூடாவது அல்லது மின்னோட்டத்தை மாற்றும் சோதனை முறை",
    "Real rapid ageing, a new current-sensor error, or different test conditions": "உண்மையான வேகமான முதுமை, புதிய மின்னோட்ட சென்சார் பிழை அல்லது வேறு சோதனை நிலை",
    # what to inspect
    "Check the connector and logger, then record again": "இணைப்பையும் பதிவுக் கருவியையும் சரிபார்த்து மீண்டும் பதிவு செய்யுங்கள்",
    "Compare the logger's own record with the test schedule": "பதிவுக் கருவியின் பதிவை சோதனை அட்டவணையுடன் ஒப்பிடுங்கள்",
    "Confirm the sampling interval of the recorder": "பதிவுக் கருவியின் அளவீட்டு இடைவெளியை உறுதிப்படுத்துங்கள்",
    "Check the logger clock and the export step": "பதிவுக் கருவியின் கடிகாரத்தைச் சரிபாருங்கள்",
    "Compare with a multimeter while the load changes": "சுமை மாறும்போது மல்டிமீட்டருடன் ஒப்பிடுங்கள்",
    "Inspect the voltage sense wiring; check for a real load change": "மின்னழுத்த அளவீட்டுக் கம்பிகளைச் சரிபாருங்கள்",
    "Check grounding and shielding": "நிலமிணைப்பையும் காப்பையும் சரிபாருங்கள்",
    "Compare with the commanded current": "அமைத்த மின்னோட்டத்துடன் ஒப்பிடுங்கள்",
    "Check the shunt connection and grounding": "மின்னோட்ட சென்சார் இணைப்பையும் நிலமிணைப்பையும் சரிபாருங்கள்",
    "Repeat the test under standard conditions with a second meter": "இரண்டாவது அளவியுடன் நிலையான சூழலில் சோதனையை மீண்டும் செய்யுங்கள்",
    "Calibrate the current sensor against a reference meter": "மின்னோட்ட சென்சாரை ஒப்பீட்டு அளவியுடன் அளவுத்திருத்தம் செய்யுங்கள்",
    "Compare the sensor with a reference at the start and end": "சோதனையின் தொடக்கத்திலும் முடிவிலும் சென்சாரை ஒப்பிடுங்கள்",
    "Repeat the reference test and compare the current sensor with a second meter": "சோதனையை மீண்டும் செய்து மின்னோட்ட சென்சாரை இரண்டாவது அளவியுடன் ஒப்பிடுங்கள்",
}  # fmt: skip


def tamil(text: str) -> str:
    """The Tamil form, or the English text when there is none. 'Label: detail' keeps the label."""
    if text in TAMIL:
        return TAMIL[text]
    label = text.split(":")[0]
    return f"{TAMIL[label]}." if label in TAMIL else text
