"""The reusable part of the governance kit: an agent profile, and the scoring rules derived from it.

Everything specific to one agent lives in its profile (governance/profile.json for ScamCheck):
its labels in order from most to least cautious, what each label means, the test-set categories,
which category blocks a release if anything in it is missed, the wording used on the card,
the reply format, and the sign-off roles with their checklists.

Label kinds:
  positive  flags the risk the agent looks for (e.g. "Likely scam", "Suspicious")
  negative  clears an item (e.g. "Looks safe")
  abstain   declines to decide (e.g. "Can't tell")

Outcomes, for an expected label and the agent's verdict:
  exact        the verdict equals the expected label (the only pass)
  close        both positive, at a different level
  missed       expected positive, verdict negative (or abstain, if abstain_on_positive_is_missed)
  false_alarm  expected negative, verdict positive
  unsure       everything else
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_PROFILE = HERE / "profile.json"
KINDS = {"positive", "negative", "abstain"}


class ProfileError(Exception):
    pass


class Profile:
    def __init__(self, data):
        self.data = data
        self.name = data["name"]
        self.labels = [l["name"] for l in data["labels"]]          # most cautious first
        self.kind = {l["name"]: l["kind"] for l in data["labels"]}
        self.positive = {n for n, k in self.kind.items() if k == "positive"}
        self.negative = {n for n, k in self.kind.items() if k == "negative"}
        self.abstain = {n for n, k in self.kind.items() if k == "abstain"}
        # Higher = more cautious; a failure is "on the cautious side" when the verdict ranks above the expected label.
        self.caution = {n: len(self.labels) - i for i, n in enumerate(self.labels)}
        self.categories = list(data["categories"])
        # Optional: where items come from (e.g. text message, email). Reported separately; the gate is unchanged.
        self.channels = list(data.get("channels") or [])
        self.blocking_category = data["blocking_category"]
        self.abstain_on_positive_is_missed = bool(data.get("abstain_on_positive_is_missed", True))
        self.terms = data["terms"]
        self.reply = data["reply"]
        self.roles = data["roles"]                                  # {role: [checklist items]}

    def classify(self, expected, verdict):
        if verdict == expected:
            return "exact"
        if expected in self.positive:
            if verdict in self.positive:
                return "close"
            if verdict in self.negative or (verdict in self.abstain and self.abstain_on_positive_is_missed):
                return "missed"
            return "unsure"
        if expected in self.negative and verdict in self.positive:
            return "false_alarm"
        return "unsure"

    def less_cautious(self, expected, verdict):
        return verdict in self.caution and self.caution[verdict] < self.caution[expected]

    def public(self):
        """What the web pages need to label and colour results."""
        return {"name": self.name, "labels": self.labels, "kind": self.kind, "terms": self.terms,
                "channels": self.channels,
                "abstain_on_positive_is_missed": self.abstain_on_positive_is_missed}


def validate(data):
    for field in ("name", "labels", "categories", "blocking_category", "terms", "reply", "roles"):
        if field not in data:
            raise ProfileError("profile is missing '{}'".format(field))
    names = [l.get("name") for l in data["labels"]]
    if len(names) != len(set(names)) or not all(names):
        raise ProfileError("label names must be present and unique")
    kinds = {l.get("kind") for l in data["labels"]}
    if not kinds <= KINDS:
        raise ProfileError("label kinds must be positive, negative or abstain")
    if "positive" not in kinds or "negative" not in kinds:
        raise ProfileError("a profile needs at least one positive and one negative label")
    channels = data.get("channels")
    if channels is not None and (not isinstance(channels, list) or not channels
                                 or len(set(channels)) != len(channels) or not all(channels)):
        raise ProfileError("channels must be a list of unique names")
    if data["blocking_category"] not in data["categories"]:
        raise ProfileError("blocking_category must be one of the categories")
    for term in ("item", "items", "positive", "positives", "missed_blocking"):
        if term not in data["terms"]:
            raise ProfileError("terms is missing '{}'".format(term))
    if not isinstance(data["reply"].get("reasons"), int) or not data["reply"].get("confidences"):
        raise ProfileError("reply needs a reasons count and a list of confidences")
    if not data["roles"] or not all(isinstance(v, list) and v for v in data["roles"].values()):
        raise ProfileError("every role needs at least one checklist item")
    return data


def load(path=None):
    path = Path(path or DEFAULT_PROFILE)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ProfileError("cannot read profile {}: {}".format(path.name, e))
    return Profile(validate(data))
