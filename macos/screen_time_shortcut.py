#!/usr/bin/env python3
"""Makes the iPhone Shortcut that sends your screen time, so you don't build it by hand.

    python3 macos/screen_time_shortcut.py

It writes "Screen time.shortcut", has macOS sign it (`shortcuts sign`) and opens it: Shortcuts asks for your
server's address and the health token, and iCloud brings it to the iPhone. The token is asked there, so it
is never in the file. What each step does is in the server's docs/screen-time.md.

In order: ask the server how many days are missing; for each of them read "Get App & Website Activity" and
write a line an app; send it all.
"""
from __future__ import annotations

import plistlib
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

NAME = "Screen time"
ACTIVITY = ("com.apple.intelligenceplatform.IntelligencePlatform.IntelligencePlatformDataActionsAppIntentsExtension."
            "CalculateAppUsageIntent")
SLOT = "\ufffc"              # where a variable sits in a text


# ── how Shortcuts writes things down ─────────────────────────

def made_by(action: dict, name: str) -> dict:
    """The result of an earlier action."""
    return {"Type": "ActionOutput", "OutputName": name, "OutputUUID": action["WFWorkflowActionParameters"]["UUID"]}


def named(name: str, *details: dict) -> dict:
    """One of Shortcuts' own variables, like Repeat Item."""
    return {"Type": "Variable", "VariableName": name, **({"Aggrandizements": list(details)} if details else {})}


def detail(name: str) -> dict:
    return {"Type": "WFPropertyVariableAggrandizement", "PropertyName": name,
            "PropertyUserInfo": {"WFLinkEntityContentPropertyUserInfoPropertyIdentifier": name}}


IN_MINUTES = {"Type": "WFUnitVariableAggrandizement", "WFMeasurementUnitType": "Duration", "WFUnitSymbol": "min"}


def text(*parts) -> dict:
    """A text with variables in it."""
    string, slots = "", {}
    for part in parts:
        if isinstance(part, dict):
            slots[f"{{{len(string)}, 1}}"] = part
            part = SLOT
        string += part
    return {"WFSerializationType": "WFTextTokenString", "Value": {"string": string, "attachmentsByRange": slots}}


def just(value: dict) -> dict:
    """A variable on its own."""
    return {"WFSerializationType": "WFTextTokenAttachment", "Value": value}


def action(kind: str, **settings) -> dict:
    return {"WFWorkflowActionIdentifier": kind if kind.startswith("com.") else f"is.workflow.actions.{kind}",
            "WFWorkflowActionParameters": {"UUID": str(uuid.uuid4()).upper(), **settings}}


def loop(kind: str, body: list[dict], **settings) -> tuple[list[dict], dict]:
    """(the actions, the one that ends it: its result is what every round gave)."""
    group = str(uuid.uuid4()).upper()
    end = action(f"repeat.{kind}", GroupingIdentifier=group, WFControlFlowMode=2)
    return [action(f"repeat.{kind}", GroupingIdentifier=group, WFControlFlowMode=0, **settings), *body, end], end


# ── the Shortcut ─────────────────────────────────────────────

def build(address: str = "") -> dict:
    where = action("gettext", WFTextActionText=address)
    token = action("gettext", WFTextActionText="")

    def send(body: dict) -> dict:
        header = {"WFItemType": 0, "WFKey": text("Authorization"), "WFValue": text("Bearer ", made_by(token, "Text"))}
        return action("downloadurl", WFURL=text(made_by(where, "Text")), WFHTTPMethod="POST", ShowHeaders=True,
                      WFHTTPHeaders={"WFSerializationType": "WFDictionaryFieldValue",
                                     "Value": {"WFDictionaryFieldValueItems": [header]}},
                      WFHTTPBodyType="File", WFRequestVariable=just(body))

    question = action("gettext", WFTextActionText="days?")
    ask = send(made_by(question, "Text"))
    count = action("detect.number", WFInput=just(made_by(ask, "Contents of URL")))

    back = action("adjustdate", WFAdjustOperation="Subtract", WFDate=text({"Type": "CurrentDate"}),
                  WFDuration={"WFSerializationType": "WFQuantityFieldValue",
                              "Value": {"Magnitude": named("Repeat Index"), "Unit": "days"}})
    day = action("format.date", WFDate=text(made_by(back, "Adjusted Date")), WFDateFormatStyle="Custom", WFDateFormat="yyyy-MM-dd")
    start = action("date", WFDateActionMode="Specified Date", WFDateActionDate=text(made_by(day, "Formatted Date"), " 00:00:00"))
    end = action("date", WFDateActionMode="Specified Date", WFDateActionDate=text(made_by(day, "Formatted Date"), " 23:59:59"))
    used = action(ACTIVITY, activityType="all", during="inBetween", startTime=text(made_by(start, "Date")),
                  endTime=text(made_by(end, "Date")))
    item = "Repeat Item 2"                                   # a loop inside a loop numbers its variables
    minutes = action("round", WFInput=just(named(item, detail("totalDuration"), IN_MINUTES)), WFRoundTo="Hundredths")
    line = action("gettext", WFTextActionText=text(made_by(minutes, "Rounded Number"), " | ", named(item, detail("app"))))
    apps, every_app = loop("each", [minutes, line], WFInput=just(made_by(used, "Activity")))
    whole = action("gettext", WFTextActionText=text("#day ", made_by(day, "Formatted Date"), "\n", made_by(every_app, "Repeat Results")))
    days, every_day = loop("count", [back, day, start, end, used, *apps, whole], WFRepeatCount=just(made_by(count, "Numbers")))
    # the first line is there so that a morning with nothing to send isn't an empty file
    everything = action("gettext", WFTextActionText=text("#screen time\n", made_by(every_day, "Repeat Results")))

    actions = [where, token, question, ask, count, *days, everything, send(made_by(everything, "Text"))]
    asked = lambda i, words, first="": {"ActionIndex": i, "Category": "Parameter", "ParameterKey": "WFTextActionText",     # noqa: E731
                                        "Text": words, "DefaultValue": first}
    return {
        "WFWorkflowActions": actions,
        "WFWorkflowImportQuestions": [asked(0, "Your server's address, ending in /health/screen", address),
                                      asked(1, "The health token: the same as in your Sleep shortcut, without the word Bearer")],
        "WFWorkflowIcon": {"WFWorkflowIconGlyphNumber": 61440, "WFWorkflowIconStartColor": -12365313},
        "WFWorkflowClientVersion": "4030.0.2", "WFWorkflowMinimumClientVersion": 900, "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowTypes": [], "WFWorkflowInputContentItemClasses": ["WFStringContentItem"], "WFWorkflowOutputContentItemClasses": [],
        "WFQuickActionSurfaces": [], "WFWorkflowHasOutputFallback": False, "WFWorkflowHasShortcutInputVariables": False,
    }


def my_address(env: Path) -> str:
    """The address the app already reads from (.env), turned into the one for screen time."""
    try:
        found = re.search(r"^\s*(?:PA_SERVER_URL|PERSONAL_AGENT_PUBLIC_URL)\s*=\s*[\"']?(https?://[^/\s\"']+)", env.read_text(), re.M)
    except OSError:
        return ""
    return f"{found[1]}/health/screen" if found else ""


def main() -> None:
    if sys.platform != "darwin":
        sys.exit("Run this on a Mac: only macOS can sign a Shortcut.")
    folder = Path(tempfile.mkdtemp(prefix="screen-time-"))
    raw, signed = folder / "unsigned.shortcut", folder / f"{NAME}.shortcut"
    address = my_address(Path(__file__).resolve().parents[1] / ".env")
    raw.write_bytes(plistlib.dumps(build(address), fmt=plistlib.FMT_BINARY))
    done = subprocess.run(["shortcuts", "sign", "--mode", "anyone", "--input", str(raw), "--output", str(signed)],
                          capture_output=True, text=True)
    if not signed.exists():
        sys.exit("macOS could not sign the Shortcut (it needs the internet and an iCloud account):\n"
                 + (done.stderr or done.stdout).strip()[-600:] + "\nTo build it by hand: docs/screen-time.md, on the server.")
    subprocess.run(["open", str(signed)], check=True)
    print(f'"{NAME}" is open in Shortcuts. Add it, check the address and paste the health token.')


if __name__ == "__main__":
    main()
