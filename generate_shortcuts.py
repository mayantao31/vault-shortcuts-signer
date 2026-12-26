#!/usr/bin/env python3
"""Generate 3 upgraded keyless iOS 17/18 .shortcut binary plist files:

1. vault-share.shortcut      (万能分享归档: Share Sheet for links, text, and single/multi images)
2. vault-screenshot.shortcut (截屏一键归档: screenshot or shared image + source app + JPEG compress + fallback)
3. vault-voice.shortcut      (语音助手: merged Voice Note + Ask Vault + anti-empty + mute-safe TTS + fallback)

All shortcuts use native Apple WFWorkflowImportQuestions so the user pastes
their personal knowledge vault Token once on import, with zero real secrets
stored anywhere in the repository or generated files.
"""

from __future__ import annotations

import argparse
import plistlib
import uuid
from pathlib import Path

OBJ = "\ufffc"  # Object Replacement Character used by Shortcuts for inline variables

TOKEN_PROMPT = "请粘贴你的个人知识库 Token（可在轻应用侧边栏 → 铃铛面板一键复制）"

UUID_NAMESPACE = uuid.UUID("7f3d9a1c-4b2e-4f10-8a5c-9e2d1b6c3a40")

SHORTCUT_FILES = [
    "vault-share.shortcut",
    "vault-screenshot.shortcut",
    "vault-voice.shortcut",
]


def stable_uuid(name: str) -> str:
    return str(uuid.uuid5(UUID_NAMESPACE, name)).upper()


def token_string(text: str, attachments: dict[int, dict] | None = None) -> dict:
    """Build a WFTextTokenString dictionary."""
    value: dict = {"string": text}
    if attachments:
        value["attachmentsByRange"] = {
            f"{{{offset}, 1}}": att for offset, att in attachments.items()
        }
    return {
        "Value": value,
        "WFSerializationType": "WFTextTokenString",
    }


def out_ref(action_uuid: str, output_name: str) -> dict:
    return {
        "OutputName": output_name,
        "OutputUUID": action_uuid,
        "Type": "ActionOutput",
    }


def var_ref(var_name: str) -> dict:
    return {
        "Type": "Variable",
        "VariableName": var_name,
    }


def ext_input_ref() -> dict:
    return {"Type": "ExtensionInput"}


def current_date_ref() -> dict:
    return {"Type": "CurrentDate"}


def attachment(inner: dict) -> dict:
    """Wrap an attachment reference as WFTextTokenAttachment."""
    return {
        "Value": inner,
        "WFSerializationType": "WFTextTokenAttachment",
    }


def out_attachment(action_uuid: str, output_name: str) -> dict:
    return attachment(out_ref(action_uuid, output_name))


def var_attachment(var_name: str) -> dict:
    return attachment(var_ref(var_name))


def ext_input_attachment() -> dict:
    return attachment(ext_input_ref())


def out_token(action_uuid: str, output_name: str) -> dict:
    return token_string(OBJ, {0: out_ref(action_uuid, output_name)})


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
        token_string(prefix + OBJ, {len(prefix): out_ref(token_uuid, "Token")}),
    )


def if_start(
    group_id: str,
    input_att: dict,
    condition: int,
    *,
    number_value: str | None = None,
    string_value: str | None = None,
) -> dict:
    params: dict = {
        "GroupingIdentifier": group_id,
        "WFControlFlowMode": 0,
        "WFCondition": condition,
        "WFInput": {
            "Type": "Variable",
            "Variable": input_att,
        },
    }
    if number_value is not None:
        params["WFNumberValue"] = number_value
    if string_value is not None:
        params["WFConditionalActionString"] = string_value
    return action("is.workflow.actions.conditional", params)


def if_otherwise(group_id: str) -> dict:
    return action(
        "is.workflow.actions.conditional",
        {
            "GroupingIdentifier": group_id,
            "WFControlFlowMode": 1,
        },
    )


def if_end(group_id: str) -> dict:
    return action(
        "is.workflow.actions.conditional",
        {
            "GroupingIdentifier": group_id,
            "WFControlFlowMode": 2,
        },
    )


def menu_start(group_id: str, prompt: str, items: list[str]) -> dict:
    return action(
        "is.workflow.actions.choosefrommenu",
        {
            "GroupingIdentifier": group_id,
            "WFControlFlowMode": 0,
            "WFMenuPrompt": prompt,
            "WFMenuItems": items,
        },
    )


def menu_case(group_id: str, title: str) -> dict:
    return action(
        "is.workflow.actions.choosefrommenu",
        {
            "GroupingIdentifier": group_id,
            "WFControlFlowMode": 1,
            "WFMenuItemTitle": title,
        },
    )


def menu_end(group_id: str) -> dict:
    return action(
        "is.workflow.actions.choosefrommenu",
        {
            "GroupingIdentifier": group_id,
            "WFControlFlowMode": 2,
        },
    )


def repeat_each_start(group_id: str, input_att: dict) -> dict:
    return action(
        "is.workflow.actions.repeat.each",
        {
            "GroupingIdentifier": group_id,
            "WFControlFlowMode": 0,
            "WFInput": input_att,
        },
    )


def repeat_each_end(group_id: str, end_uuid: str) -> dict:
    return action(
        "is.workflow.actions.repeat.each",
        {
            "UUID": end_uuid,
            "GroupingIdentifier": group_id,
            "WFControlFlowMode": 2,
        },
    )


def build_workflow(
    name: str,
    actions: list[dict],
    icon_color: int,
    icon_glyph: int,
    *,
    workflow_types: list[str] | None = None,
    input_classes: list[str] | None = None,
    has_shortcut_input: bool = False,
) -> dict:
    wf: dict = {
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
        "WFWorkflowInputContentItemClasses": input_classes or [],
        "WFWorkflowOutputContentItemClasses": [],
        "WFWorkflowTypes": workflow_types or [],
    }
    if has_shortcut_input:
        wf["WFWorkflowHasShortcutInputVariables"] = True
    return wf


def build_vault_share() -> dict:
    """万能分享归档: Share Sheet entry for links, text clips, and single/multiple images."""
    token_id = stable_uuid("vault-share:token")
    if_has_input_grp = stable_uuid("vault-share:if-has-input")
    ask_comment_id = stable_uuid("vault-share:ask-comment")
    detect_img_id = stable_uuid("vault-share:detect-images")
    if_img_grp = stable_uuid("vault-share:if-images")
    encode_comment_id = stable_uuid("vault-share:encode-comment")
    repeat_img_grp = stable_uuid("vault-share:repeat-images")
    repeat_img_end_id = stable_uuid("vault-share:repeat-images-end")
    convert_img_id = stable_uuid("vault-share:convert-image")
    upload_img_id = stable_uuid("vault-share:upload-image")
    detect_url_id = stable_uuid("vault-share:detect-url")
    combined_note_id = stable_uuid("vault-share:combined-note")
    upload_note_id = stable_uuid("vault-share:upload-note")
    if_note_ok_grp = stable_uuid("vault-share:if-note-ok")

    img_url_prefix = "https://445201314.xyz/capture?type=screenshot&source=ios-share&comment="

    # Combined note body: "<comment>\n<shared content>" (so existing /capture note parser works immediately)
    combined_str = f"{OBJ}\n{OBJ}"
    combined_atts = {
        0: out_ref(ask_comment_id, "附言"),
        2: ext_input_ref(),
    }

    actions = [
        token_text_action(token_id),
        if_start(if_has_input_grp, ext_input_attachment(), 100),
        action(
            "is.workflow.actions.ask",
            {
                "UUID": ask_comment_id,
                "CustomOutputName": "附言",
                "WFAskActionPrompt": "补充一句想法或标签（可留空直接点完成）",
                "WFAskActionDefaultAnswer": "",
                "WFInputType": "Text",
            },
        ),
        action(
            "is.workflow.actions.detect.images",
            {
                "UUID": detect_img_id,
                "CustomOutputName": "分享图片",
                "WFInput": ext_input_attachment(),
            },
        ),
        # Branch A: shared one or more images
        if_start(if_img_grp, out_attachment(detect_img_id, "分享图片"), 100),
        action(
            "is.workflow.actions.urlencode",
            {
                "UUID": encode_comment_id,
                "CustomOutputName": "编码附言",
                "WFEncodeMode": "Encode",
                "WFInput": out_token(ask_comment_id, "附言"),
            },
        ),
        repeat_each_start(repeat_img_grp, out_attachment(detect_img_id, "分享图片")),
        action(
            "is.workflow.actions.image.convert",
            {
                "UUID": convert_img_id,
                "CustomOutputName": "压缩图片",
                "WFImage": var_attachment("Repeat Item"),
                "WFImageFormat": "JPEG",
                "WFImageCompressionQuality": 0.8,
                "WFImagePreserveMetadata": True,
            },
        ),
        action(
            "is.workflow.actions.downloadurl",
            {
                "UUID": upload_img_id,
                "CustomOutputName": "图片上传结果",
                "WFURL": token_string(
                    img_url_prefix + OBJ,
                    {len(img_url_prefix): out_ref(encode_comment_id, "编码附言")},
                ),
                "WFHTTPMethod": "POST",
                "ShowHeaders": True,
                "WFHTTPHeaders": dict_field(
                    [
                        bearer_header(token_id),
                        ("Content-Type", token_string("image/jpeg")),
                    ]
                ),
                "WFHTTPBodyType": "File",
                "WFRequestVariable": out_attachment(convert_img_id, "压缩图片"),
            },
        ),
        repeat_each_end(repeat_img_grp, repeat_img_end_id),
        action("is.workflow.actions.vibrate", {}),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "万能分享归档",
                "WFNotificationActionBody": "图片已压缩上传至个人知识库整理，完成后推送提醒",
                "WFNotificationActionSound": True,
            },
        ),
        # Branch B: shared link / webpage / text clip
        if_otherwise(if_img_grp),
        action(
            "is.workflow.actions.detect.link",
            {
                "UUID": detect_url_id,
                "CustomOutputName": "提取链接",
                "WFInput": ext_input_attachment(),
            },
        ),
        action(
            "is.workflow.actions.gettext",
            {
                "UUID": combined_note_id,
                "CustomOutputName": "整理内容",
                "WFTextActionText": token_string(combined_str, combined_atts),
            },
        ),
        action(
            "is.workflow.actions.downloadurl",
            {
                "UUID": upload_note_id,
                "CustomOutputName": "上传结果",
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
                        ("note", out_token(combined_note_id, "整理内容")),
                        ("url", out_token(detect_url_id, "提取链接")),
                        ("comment", out_token(ask_comment_id, "附言")),
                        ("source", token_string("ios-share")),
                        ("captured_at", token_string(OBJ, {0: current_date_ref()})),
                    ]
                ),
            },
        ),
        if_start(if_note_ok_grp, out_attachment(upload_note_id, "上传结果"), 100),
        action("is.workflow.actions.vibrate", {}),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "万能分享归档",
                "WFNotificationActionBody": "已发送至个人知识库整理，完成后推送提醒",
                "WFNotificationActionSound": True,
            },
        ),
        if_otherwise(if_note_ok_grp),
        action(
            "is.workflow.actions.setclipboard",
            {
                "WFInput": out_attachment(combined_note_id, "整理内容"),
            },
        ),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "分享归档失败",
                "WFNotificationActionBody": "网络或 Token 异常，内容已复制到剪贴板防丢失",
                "WFNotificationActionSound": True,
            },
        ),
        if_end(if_note_ok_grp),
        if_end(if_img_grp),
        # If invoked directly without Share Sheet input
        if_otherwise(if_has_input_grp),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "万能分享归档",
                "WFNotificationActionBody": "请在 Safari、微信、小红书或相册中点击「共享 → 万能分享归档」使用",
                "WFNotificationActionSound": False,
            },
        ),
        if_end(if_has_input_grp),
    ]

    return build_workflow(
        name="万能分享归档",
        actions=actions,
        icon_color=4251333119,  # Orange
        icon_glyph=59836,       # Paper Airplane / Share
        workflow_types=["ActionExtension"],
        input_classes=[
            "WFURLContentItem",
            "WFSafariWebPageContentItem",
            "WFArticleContentItem",
            "WFStringContentItem",
            "WFRichTextContentItem",
            "WFImageContentItem",
            "WFPDFContentItem",
            "WFGenericFileContentItem",
        ],
        has_shortcut_input=True,
    )


def build_vault_screenshot() -> dict:
    """截屏一键归档: instant screenshot (or shared image) + source app + JPEG compress + camera roll fallback."""
    token_id = stable_uuid("vault-screenshot:token")
    app_id = stable_uuid("vault-screenshot:current-app")
    encode_app_id = stable_uuid("vault-screenshot:encode-app")
    if_shared_grp = stable_uuid("vault-screenshot:if-shared")
    shot_id = stable_uuid("vault-screenshot:takescreenshot")
    convert_id = stable_uuid("vault-screenshot:convert-jpeg")
    resp_id = stable_uuid("vault-screenshot:downloadurl")
    if_ok_grp = stable_uuid("vault-screenshot:if-ok")

    url_prefix = "https://445201314.xyz/capture?type=screenshot&source_app="

    actions = [
        token_text_action(token_id),
        action(
            "is.workflow.actions.getcurrentapp",
            {
                "UUID": app_id,
                "CustomOutputName": "来源App",
            },
        ),
        action(
            "is.workflow.actions.urlencode",
            {
                "UUID": encode_app_id,
                "CustomOutputName": "编码来源App",
                "WFEncodeMode": "Encode",
                "WFInput": out_token(app_id, "来源App"),
            },
        ),
        # Support both Share Sheet image input and direct instant screenshot
        if_start(if_shared_grp, ext_input_attachment(), 100),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": "TargetImage",
                "WFInput": ext_input_attachment(),
            },
        ),
        if_otherwise(if_shared_grp),
        action(
            "is.workflow.actions.takescreenshot",
            {
                "UUID": shot_id,
                "CustomOutputName": "截屏",
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": "TargetImage",
                "WFInput": out_attachment(shot_id, "截屏"),
            },
        ),
        if_end(if_shared_grp),
        action(
            "is.workflow.actions.image.convert",
            {
                "UUID": convert_id,
                "CustomOutputName": "压缩截屏",
                "WFImage": var_attachment("TargetImage"),
                "WFImageFormat": "JPEG",
                "WFImageCompressionQuality": 0.8,
                "WFImagePreserveMetadata": True,
            },
        ),
        action(
            "is.workflow.actions.downloadurl",
            {
                "UUID": resp_id,
                "CustomOutputName": "上传结果",
                "WFURL": token_string(
                    url_prefix + OBJ,
                    {len(url_prefix): out_ref(encode_app_id, "编码来源App")},
                ),
                "WFHTTPMethod": "POST",
                "ShowHeaders": True,
                "WFHTTPHeaders": dict_field(
                    [
                        bearer_header(token_id),
                        ("Content-Type", token_string("image/jpeg")),
                    ]
                ),
                "WFHTTPBodyType": "File",
                "WFRequestVariable": out_attachment(convert_id, "压缩截屏"),
            },
        ),
        if_start(if_ok_grp, out_attachment(resp_id, "上传结果"), 100),
        action("is.workflow.actions.vibrate", {}),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "截屏一键归档",
                "WFNotificationActionBody": "截屏已上传，AI 整理完推送提醒",
                "WFNotificationActionSound": True,
            },
        ),
        if_otherwise(if_ok_grp),
        action(
            "is.workflow.actions.savetocameraroll",
            {
                "WFInput": var_attachment("TargetImage"),
            },
        ),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "截屏上传失败",
                "WFNotificationActionBody": "网络或 Token 异常，已自动保存截屏到相册防丢失",
                "WFNotificationActionSound": True,
            },
        ),
        if_end(if_ok_grp),
    ]

    return build_workflow(
        name="截屏一键归档",
        actions=actions,
        icon_color=463140863,  # Blue
        icon_glyph=59714,      # Cloud
        workflow_types=["ActionExtension"],
        input_classes=["WFImageContentItem"],
        has_shortcut_input=True,
    )


def build_vault_voice() -> dict:
    """语音助手: merged Voice Note + Ask Vault with anti-empty check, mute-safe TTS, and clipboard fallback."""
    token_id = stable_uuid("vault-voice:token")
    menu_grp = stable_uuid("vault-voice:menu")

    # Branch 1: Voice Note
    note_dictate_id = stable_uuid("vault-voice:note-dictate")
    note_if_text_grp = stable_uuid("vault-voice:note-if-text")
    note_resp_id = stable_uuid("vault-voice:note-resp")
    note_if_ok_grp = stable_uuid("vault-voice:note-if-ok")

    # Branch 2: Ask Vault
    ask_dictate_id = stable_uuid("vault-voice:ask-dictate")
    ask_if_text_grp = stable_uuid("vault-voice:ask-if-text")
    ask_resp_id = stable_uuid("vault-voice:ask-resp")
    ask_if_ok_grp = stable_uuid("vault-voice:ask-if-ok")
    vol_id = stable_uuid("vault-voice:volume")
    vol_if_grp = stable_uuid("vault-voice:if-volume")

    menu_note = "一键语音速记"
    menu_ask = "快捷问知识库"

    actions = [
        token_text_action(token_id),
        menu_start(menu_grp, "个人知识库语音助手", [menu_note, menu_ask]),
        # --- Case 1: 一键语音速记 ---
        menu_case(menu_grp, menu_note),
        action(
            "is.workflow.actions.dictatetext",
            {
                "UUID": note_dictate_id,
                "CustomOutputName": "速记内容",
                "WFSpeechLanguage": "zh-CN",
                "WFDictateTextStopListening": "After Pause",
            },
        ),
        if_start(note_if_text_grp, out_attachment(note_dictate_id, "速记内容"), 100),
        action(
            "is.workflow.actions.downloadurl",
            {
                "UUID": note_resp_id,
                "CustomOutputName": "速记上传结果",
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
                        ("note", out_token(note_dictate_id, "速记内容")),
                        ("source", token_string("ios-voice")),
                        ("captured_at", token_string(OBJ, {0: current_date_ref()})),
                    ]
                ),
            },
        ),
        if_start(note_if_ok_grp, out_attachment(note_resp_id, "速记上传结果"), 100),
        action("is.workflow.actions.vibrate", {}),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "一键语音速记",
                "WFNotificationActionBody": "已发送至个人知识库整理，完成后推送提醒",
                "WFNotificationActionSound": True,
            },
        ),
        if_otherwise(note_if_ok_grp),
        action(
            "is.workflow.actions.setclipboard",
            {
                "WFInput": out_attachment(note_dictate_id, "速记内容"),
            },
        ),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "语音速记上传失败",
                "WFNotificationActionBody": "网络或 Token 异常，听写文字已复制到剪贴板防丢失",
                "WFNotificationActionSound": True,
            },
        ),
        if_end(note_if_ok_grp),
        if_end(note_if_text_grp),
        # --- Case 2: 快捷问知识库 ---
        menu_case(menu_grp, menu_ask),
        action(
            "is.workflow.actions.dictatetext",
            {
                "UUID": ask_dictate_id,
                "CustomOutputName": "提问内容",
                "WFSpeechLanguage": "zh-CN",
                "WFDictateTextStopListening": "After Pause",
            },
        ),
        if_start(ask_if_text_grp, out_attachment(ask_dictate_id, "提问内容"), 100),
        action(
            "is.workflow.actions.downloadurl",
            {
                "UUID": ask_resp_id,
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
                        ("question", out_token(ask_dictate_id, "提问内容")),
                    ]
                ),
            },
        ),
        if_start(ask_if_ok_grp, out_attachment(ask_resp_id, "知识库回答"), 100),
        action(
            "is.workflow.actions.getdevicedetails",
            {
                "UUID": vol_id,
                "CustomOutputName": "当前音量",
                "WFDeviceDetail": "Current Volume",
            },
        ),
        # Only speak aloud when device volume > 0 (mute-safe)
        if_start(vol_if_grp, out_attachment(vol_id, "当前音量"), 2, number_value="0"),
        action(
            "is.workflow.actions.speaktext",
            {
                "WFText": out_token(ask_resp_id, "知识库回答"),
                "WFSpeakTextWait": False,
            },
        ),
        if_end(vol_if_grp),
        action(
            "is.workflow.actions.showresult",
            {
                "Text": out_token(ask_resp_id, "知识库回答"),
            },
        ),
        if_otherwise(ask_if_ok_grp),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "知识库查询失败",
                "WFNotificationActionBody": "未获取到回答，请检查网络或 Token",
                "WFNotificationActionSound": True,
            },
        ),
        if_end(ask_if_ok_grp),
        if_end(ask_if_text_grp),
        menu_end(menu_grp),
    ]

    return build_workflow(
        name="知识库语音助手",
        actions=actions,
        icon_color=2071128575,  # Purple
        icon_glyph=59511,       # Microphone
    )


def validate_workflow(filename: str, wf: dict) -> None:
    """Verify structural integrity, balanced control flow, valid UUID wiring, and strict zero-secret guarantees."""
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

    seen_uuids: set[str] = set()
    control_stack: list[tuple[str, str, list[str] | None, list[str]]] = []
    uses_ext_input = False

    def check_refs(obj: object) -> None:
        nonlocal uses_ext_input
        if isinstance(obj, dict):
            if obj.get("Type") == "ActionOutput":
                uid = obj.get("OutputUUID")
                assert uid in seen_uuids, (
                    f"{filename}: OutputUUID {uid} referenced before being defined"
                )
            elif obj.get("Type") == "ExtensionInput":
                uses_ext_input = True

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
                check_refs(v)
        elif isinstance(obj, list):
            for item in obj:
                check_refs(item)

    for act in actions:
        aid = act["WFWorkflowActionIdentifier"]
        params = act["WFWorkflowActionParameters"]
        check_refs(params)

        if "UUID" in params:
            uid = params["UUID"]
            assert uid not in seen_uuids, f"{filename}: duplicate UUID {uid}"
            seen_uuids.add(uid)

        if "WFControlFlowMode" in params:
            mode = params["WFControlFlowMode"]
            assert isinstance(mode, int) and not isinstance(mode, bool), (
                f"{filename}: WFControlFlowMode must be int"
            )
            gid = params["GroupingIdentifier"]
            if mode == 0:
                menu_items = params.get("WFMenuItems") if aid == "is.workflow.actions.choosefrommenu" else None
                control_stack.append((aid, gid, menu_items, []))
            elif mode == 1:
                assert control_stack and control_stack[-1][1] == gid and control_stack[-1][0] == aid, (
                    f"{filename}: mismatched mode 1 for {aid} ({gid})"
                )
                if aid == "is.workflow.actions.choosefrommenu":
                    control_stack[-1][3].append(params["WFMenuItemTitle"])
            elif mode == 2:
                assert control_stack and control_stack[-1][1] == gid and control_stack[-1][0] == aid, (
                    f"{filename}: mismatched mode 2 for {aid} ({gid})"
                )
                _, _, expected_items, seen_cases = control_stack.pop()
                if expected_items is not None:
                    assert seen_cases == expected_items, (
                        f"{filename}: menu cases {seen_cases} != WFMenuItems {expected_items}"
                    )

    assert not control_stack, f"{filename}: unclosed control flow blocks: {control_stack}"
    if uses_ext_input:
        assert wf["WFWorkflowInputContentItemClasses"], (
            f"{filename}: uses ExtensionInput but WFWorkflowInputContentItemClasses is empty"
        )
        assert wf.get("WFWorkflowHasShortcutInputVariables") is True
    else:
        assert not wf["WFWorkflowInputContentItemClasses"], (
            f"{filename}: does not use ExtensionInput; WFWorkflowInputContentItemClasses should be empty"
        )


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
        "vault-share.shortcut": build_vault_share(),
        "vault-screenshot.shortcut": build_vault_screenshot(),
        "vault-voice.shortcut": build_vault_voice(),
    }

    for filename, workflow in shortcuts.items():
        validate_workflow(filename, workflow)
        raw = plistlib.dumps(workflow, fmt=plistlib.FMT_BINARY)
        assert raw.startswith(b"bplist00"), f"{filename}: expected binary plist header"
        out_path = args.out_dir / filename
        out_path.write_bytes(raw)
        print(
            f"Generated {out_path} ({len(raw)} bytes, "
            f"{len(workflow['WFWorkflowActions'])} actions, binary plist)"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
