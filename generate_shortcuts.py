#!/usr/bin/env python3
"""Generate 3 keyless unsigned iOS 17/18 .shortcut binary plist files.

All shortcuts use native Apple WFWorkflowImportQuestions so the user pastes
their personal knowledge vault Token once on import, without storing any real
token or password in the repository or unsigned/signed .shortcut files.
"""

from __future__ import annotations

import argparse
import plistlib
import uuid
from pathlib import Path

OBJ = "\ufffc"  # Object Replacement Character used by Shortcuts for inline variables

TOKEN_PROMPT = "请粘贴你的个人知识库 Token（可在轻应用侧边栏 → 铃铛面板一键复制）"

# Deterministic namespace so regenerating produces clean, reproducible UUIDs
UUID_NAMESPACE = uuid.UUID("7f3d9a1c-4b2e-4f10-8a5c-9e2d1b6c3a40")


def stable_uuid(name: str) -> str:
    return str(uuid.uuid5(UUID_NAMESPACE, name)).upper()


def token_string(text: str, attachments: dict[int, tuple[str, str]] | None = None) -> dict:
    """Build a WFTextTokenString dictionary."""
    value: dict = {"string": text}
    if attachments:
        value["attachmentsByRange"] = {
            f"{{{offset}, 1}}": {
                "OutputName": output_name,
                "OutputUUID": action_uuid,
                "Type": "ActionOutput",
            }
            for offset, (action_uuid, output_name) in attachments.items()
        }
    return {
        "Value": value,
        "WFSerializationType": "WFTextTokenString",
    }


def action_output(action_uuid: str, output_name: str) -> dict:
    """Build a WFTextTokenAttachment dictionary referencing a previous action output."""
    return {
        "Value": {
            "OutputName": output_name,
            "OutputUUID": action_uuid,
            "Type": "ActionOutput",
        },
        "WFSerializationType": "WFTextTokenAttachment",
    }


def dict_field(items: list[tuple[str, dict]]) -> dict:
    """Build a WFDictionaryFieldValue for HTTP headers or JSON bodies."""
    return {
        "Value": {
            "WFDictionaryFieldValueItems": [
                {
                    "WFItemType": 0,
                    "WFKey": token_string(key),
                    "WFValue": value,
                }
                for key, value in items
            ]
        },
        "WFSerializationType": "WFDictionaryFieldValue",
    }


def action(identifier: str, params: dict) -> dict:
    return {
        "WFWorkflowActionIdentifier": identifier,
        "WFWorkflowActionParameters": params,
    }


def token_text_action(token_uuid: str) -> dict:
    """Action 0: empty Text action bound to WFWorkflowImportQuestions."""
    return action(
        "is.workflow.actions.gettext",
        {
            "UUID": token_uuid,
            "CustomOutputName": "Token",
            "WFTextActionText": "",
        },
    )


def bearer_header(token_uuid: str) -> tuple[str, dict]:
    prefix = "Bearer "
    return (
        "Authorization",
        token_string(prefix + OBJ, {len(prefix): (token_uuid, "Token")}),
    )


def build_workflow(
    name: str,
    actions: list[dict],
    icon_color: int,
    icon_glyph: int,
) -> dict:
    return {
        "WFWorkflowName": name,
        "WFWorkflowActions": actions,
        "WFWorkflowClientVersion": "2700.0.4",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowIcon": {
            "WFWorkflowIconStartColor": icon_color,
            "WFWorkflowIconGlyphNumber": icon_glyph,
        },
        "WFWorkflowHasOutputFallback": False,
        "WFWorkflowImportQuestions": [
            {
                "ActionIndex": 0,
                "Category": "Parameter",
                "DefaultValue": "",
                "ParameterKey": "WFTextActionText",
                "Text": TOKEN_PROMPT,
            }
        ],
        "WFWorkflowInputContentItemClasses": [],
        "WFWorkflowOutputContentItemClasses": [],
        "WFWorkflowTypes": [],
    }


def build_vault_ask() -> dict:
    token_id = stable_uuid("vault-ask:token")
    dictate_id = stable_uuid("vault-ask:dictate")
    resp_id = stable_uuid("vault-ask:downloadurl")

    actions = [
        token_text_action(token_id),
        action(
            "is.workflow.actions.dictatetext",
            {
                "UUID": dictate_id,
                "CustomOutputName": "听写内容",
                "WFSpeechLanguage": "zh-CN",
            },
        ),
        action(
            "is.workflow.actions.downloadurl",
            {
                "UUID": resp_id,
                "CustomOutputName": "知识库回答",
                "WFURL": "https://445201314.xyz/vault/api/shortcut/ask?format=text",
                "WFHTTPMethod": "POST",
                "ShowHeaders": True,
                "WFHTTPHeaders": dict_field(
                    [
                        bearer_header(token_id),
                        ("Content-Type", token_string("application/json")),
                    ]
                ),
                "WFHTTPBodyType": "JSON",
                "WFJSONValues": dict_field(
                    [
                        ("question", token_string(OBJ, {0: (dictate_id, "听写内容")})),
                    ]
                ),
            },
        ),
        action(
            "is.workflow.actions.speaktext",
            {
                "WFText": token_string(OBJ, {0: (resp_id, "知识库回答")}),
                "WFSpeakTextWait": False,
            },
        ),
        action(
            "is.workflow.actions.showresult",
            {
                "Text": token_string(OBJ, {0: (resp_id, "知识库回答")}),
            },
        ),
    ]
    return build_workflow(
        name="快捷问知识库",
        actions=actions,
        icon_color=2071128575,  # Purple
        icon_glyph=61566,       # Robot / AI assistant
    )


def build_vault_note() -> dict:
    token_id = stable_uuid("vault-note:token")
    dictate_id = stable_uuid("vault-note:dictate")
    resp_id = stable_uuid("vault-note:downloadurl")

    actions = [
        token_text_action(token_id),
        action(
            "is.workflow.actions.dictatetext",
            {
                "UUID": dictate_id,
                "CustomOutputName": "听写内容",
                "WFSpeechLanguage": "zh-CN",
            },
        ),
        action(
            "is.workflow.actions.downloadurl",
            {
                "UUID": resp_id,
                "WFURL": "https://445201314.xyz/capture",
                "WFHTTPMethod": "POST",
                "ShowHeaders": True,
                "WFHTTPHeaders": dict_field(
                    [
                        bearer_header(token_id),
                        ("Content-Type", token_string("application/json")),
                    ]
                ),
                "WFHTTPBodyType": "JSON",
                "WFJSONValues": dict_field(
                    [
                        ("type", token_string("note")),
                        ("note", token_string(OBJ, {0: (dictate_id, "听写内容")})),
                    ]
                ),
            },
        ),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "一键语音速记",
                "WFNotificationActionBody": "已发送至个人知识库整理，完成后推送提醒",
                "WFNotificationActionSound": True,
            },
        ),
    ]
    return build_workflow(
        name="一键语音速记",
        actions=actions,
        icon_color=4292093695,  # Green
        icon_glyph=59511,       # Microphone
    )


def build_vault_screenshot() -> dict:
    token_id = stable_uuid("vault-screenshot:token")
    shot_id = stable_uuid("vault-screenshot:takescreenshot")
    resp_id = stable_uuid("vault-screenshot:downloadurl")

    actions = [
        token_text_action(token_id),
        action(
            "is.workflow.actions.takescreenshot",
            {
                "UUID": shot_id,
                "CustomOutputName": "截屏",
            },
        ),
        action(
            "is.workflow.actions.downloadurl",
            {
                "UUID": resp_id,
                "WFURL": "https://445201314.xyz/capture?type=screenshot",
                "WFHTTPMethod": "POST",
                "ShowHeaders": True,
                "WFHTTPHeaders": dict_field(
                    [
                        bearer_header(token_id),
                    ]
                ),
                "WFHTTPBodyType": "File",
                "WFRequestVariable": action_output(shot_id, "截屏"),
            },
        ),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "截屏一键归档",
                "WFNotificationActionBody": "截屏已上传，AI 整理完推送提醒",
                "WFNotificationActionSound": True,
            },
        ),
    ]
    return build_workflow(
        name="截屏一键归档",
        actions=actions,
        icon_color=463140863,   # Blue
        icon_glyph=59714,       # Cloud
    )


def validate_workflow(filename: str, wf: dict) -> None:
    """Verify structural integrity and strict no-secret guarantees."""
    actions = wf["WFWorkflowActions"]
    assert actions[0]["WFWorkflowActionIdentifier"] == "is.workflow.actions.gettext"
    assert actions[0]["WFWorkflowActionParameters"]["WFTextActionText"] == "", (
        f"{filename}: token action text must be empty"
    )

    questions = wf["WFWorkflowImportQuestions"]
    assert len(questions) == 1
    q = questions[0]
    assert q["ActionIndex"] == 0
    assert q["ParameterKey"] == "WFTextActionText"
    assert q["DefaultValue"] == "", f"{filename}: import question DefaultValue must be empty"
    assert q["Text"] == TOKEN_PROMPT

    # Verify every WFTextTokenString attachment range points to an exact U+FFFC placeholder
    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            if obj.get("WFSerializationType") == "WFTextTokenString":
                val = obj["Value"]
                s = val["string"]
                atts = val.get("attachmentsByRange", {})
                for rng in atts:
                    pos_str, len_str = rng.strip("{}").split(",")
                    pos, length = int(pos_str.strip()), int(len_str.strip())
                    assert length == 1, f"{filename}: invalid attachment length {rng}"
                    assert 0 <= pos < len(s) and s[pos] == OBJ, (
                        f"{filename}: attachment {rng} does not match U+FFFC in {s!r}"
                    )
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(wf)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("dist/unsigned"),
        help="Output directory for unsigned binary plist .shortcut files",
    )
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    shortcuts = {
        "vault-ask.shortcut": build_vault_ask(),
        "vault-note.shortcut": build_vault_note(),
        "vault-screenshot.shortcut": build_vault_screenshot(),
    }

    for filename, workflow in shortcuts.items():
        validate_workflow(filename, workflow)
        raw = plistlib.dumps(workflow, fmt=plistlib.FMT_BINARY)
        assert raw.startswith(b"bplist00"), f"{filename}: expected binary plist header"
        out_path = args.out_dir / filename
        out_path.write_bytes(raw)
        print(f"Generated {out_path} ({len(raw)} bytes, binary plist)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
