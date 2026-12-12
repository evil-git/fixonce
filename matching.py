"""Explainable candidate search. No external services or trained model."""
import re

WINDOW_HOURS = 72
SYMPTOMS = {
    "water outage": ("no water", "water is out", "water stopped", "without water", "taps are dry",
                     "taps dry", "tap is dry", "dry taps", "nothing from the tap", "no supply"),
    "water leak": ("leaking", "leaky", "water leak", "dripping", "burst pipe"),
    "power outage": ("no power", "power cut", "blackout", "power outage", "electricity is out"),
    "internet outage": ("no internet", "internet down", "wifi is down", "wifi down", "offline"),
    "slow internet": ("slow wifi", "slow internet", "keeps buffering", "high latency"),
    "broken lock": ("broken lock", "lock is broken", "won't lock", "cannot lock", "lock jammed"),
}
STOP = set(("the a an there is are in at of to on has have since from and our for with my "
            "please this it as still today yesterday hostel block floor issue problem "
            "water power internet wifi maintenance electrical plumbing facilities").split())


def features(text):
    text = re.sub(r"wi[ -]fi", "wifi", text.lower().replace("’", "'"))
    tokens = set(re.findall(r"[a-z0-9]+", text)) - STOP
    labels = {label for label, phrases in SYMPTOMS.items()
              if any(re.search(r"\b" + re.escape(phrase) + r"\b", text) for phrase in phrases)}
    return tokens, labels


def suggest(report, incidents, now):
    words, symptoms = features(report["title"] + " " + report["description"])
    matches = []
    for case in incidents:
        age = now - case["last_report"]
        if (case["block"] != report["block"] or case["category"] != report["category"]
                or case["status"] == "Resolved" or age > WINDOW_HOURS * 3600):
            continue
        if case["scope"] != "Whole block":
            if report["wing"] and case["wing"] and report["wing"] != case["wing"]:
                continue
            if (case["scope"] == "Reported location" and report["floor"] and case["floor"]
                    and report["floor"] != case["floor"]):
                continue
        other, other_symptoms = features(case["title"] + " " + case["description"])
        common = words & other
        same = symptoms & other_symptoms
        if symptoms and other_symptoms and not same:
            continue
        overlap = len(common) / max(1, len(words | other))
        if not same and (len(common) < 2 or overlap < 0.20):
            continue
        reason = ("Shared symptom: " + ", ".join(sorted(same)) if same else
                  "Shared words: " + ", ".join(sorted(common)[:4]))
        matches.append((bool(same), overlap, case["last_report"], case["id"], reason))
    return [{"incident_id": row[3], "reason": row[4]} for row in sorted(matches, reverse=True)[:3]]
