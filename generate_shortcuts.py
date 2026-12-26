#!/usr/bin/env python3
"""Generate 3 upgraded (v3.4) keyless iOS 17/18/26 .shortcut binary plist files:

1. vault-share.shortcut      (万能分享归档: direct short-pause voice dictation, empty comment always valid, URL-first + Safari page_text, direct PDF upload, multi-image batch_id/index/total + fail counter, safe source_app/GPS)
2. vault-screenshot.shortcut (截屏一键归档: 100% silent instant screenshot or shared image + JPEG 80% compression + safe source_app/GPS + Camera Roll fallback)
3. vault-voice.shortcut      (知识库语音助手: 3-mode voice hub — fast dictation note, long audio recording (.m4a), and mute-safe Ask Vault + safe source_app/GPS + anti-loss fallback)

All `If` conditionals only evaluate pure Text, pure Number (count/volume), or ExtensionInput —
never raw App/Location/Image/Audio/GenericFile objects — ensuring full compatibility with iOS 18/26 Shortcuts.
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


def concat_token(parts: list[str | dict]) -> dict:
    """Build a WFTextTokenString from literal strings and attachment dicts without manual offsets."""
    text_parts: list[str] = []
    attachments: dict[int, dict] = {}
    offset = 0
    for part in parts:
        if isinstance(part, str):
            text_parts.append(part)
            offset += len(part)
        else:
            text_parts.append(OBJ)
            attachments[offset] = part
            offset += 1
    return token_string("".join(text_parts), attachments or None)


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


def var_token(var_name: str) -> dict:
    return token_string(OBJ, {0: var_ref(var_name)})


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


def empty_text_action(empty_uuid: str) -> dict:
    """Reusable empty Text action for safe empty-string fallbacks."""
    return action(
        "is.workflow.actions.gettext",
        {
            "UUID": empty_uuid,
            "CustomOutputName": "空文本",
            "WFTextActionText": "",
        },
    )


def to_text_action(uuid_str: str, output_name: str, src_uuid: str, src_name: str) -> dict:
    """Coerce any action output to a plain WFStringContentItem so conditionals always accept 100/101."""
    return action(
        "is.workflow.actions.gettext",
        {
            "UUID": uuid_str,
            "CustomOutputName": output_name,
            "WFTextActionText": out_token(src_uuid, src_name),
        },
    )


def bearer_header(token_uuid: str) -> tuple[str, dict]:
    return ("Authorization", concat_token(["Bearer ", out_ref(token_uuid, "Token")]))


def format_date_action(uuid_str: str, output_name: str, date_uuid: str, pattern: str) -> dict:
    return action(
        "is.workflow.actions.format.date",
        {
            "UUID": uuid_str,
            "CustomOutputName": output_name,
            "WFDate": out_token(date_uuid, "当前日期"),
            "WFDateFormatStyle": "Custom",
            "WFDateFormat": "Custom",
            "WFDateFormatString": pattern,
        },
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


def safe_url_encode_into_var(
    prefix: str,
    src_att: dict,
    src_token: dict,
    dest_var: str,
    empty_uuid: str,
) -> list[dict]:
    """Safely URL-encode a pure Text input into dest_var; never invokes urlencode on empty input."""
    if_grp = stable_uuid(f"{prefix}:if-nonempty")
    enc_id = stable_uuid(f"{prefix}:urlencode")
    return [
        if_start(if_grp, src_att, 100),
        action(
            "is.workflow.actions.urlencode",
            {
                "UUID": enc_id,
                "CustomOutputName": dest_var,
                "WFEncodeMode": "Encode",
                "WFInput": src_token,
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": dest_var,
                "WFInput": out_attachment(enc_id, dest_var),
            },
        ),
        if_otherwise(if_grp),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": dest_var,
                "WFInput": out_attachment(empty_uuid, "空文本"),
            },
        ),
        if_end(if_grp),
    ]


def build_app_actions(prefix: str, empty_uuid: str) -> tuple[list[dict], str, str]:
    """Capture current active app, coerce to plain Text (required by iOS 18/26 If), and URL-encode safely."""
    app_id = stable_uuid(f"{prefix}:current-app")
    app_text_id = stable_uuid(f"{prefix}:current-app-text")
    enc_var = "EncodedSourceApp"
    acts = [
        action(
            "is.workflow.actions.getcurrentapp",
            {
                "UUID": app_id,
                "CustomOutputName": "来源App",
            },
        ),
        to_text_action(app_text_id, "来源App文本", app_id, "来源App"),
        *safe_url_encode_into_var(
            f"{prefix}:enc-app",
            out_attachment(app_text_id, "来源App文本"),
            out_token(app_text_id, "来源App文本"),
            enc_var,
            empty_uuid,
        ),
    ]
    return acts, app_text_id, enc_var


def build_gps_actions(
    prefix: str,
    empty_uuid: str,
    *,
    var_prefix: str = "",
) -> tuple[list[dict], dict[str, str]]:
    """Capture GPS lat, lng, and readable place name safely (coerced to Text before If)."""
    loc_id = stable_uuid(f"{prefix}:gps-location")
    loc_text_id = stable_uuid(f"{prefix}:gps-location-text")
    if_loc_grp = stable_uuid(f"{prefix}:if-gps")
    lat_id = stable_uuid(f"{prefix}:gps-lat")
    lng_id = stable_uuid(f"{prefix}:gps-lng")
    name_id = stable_uuid(f"{prefix}:gps-name")
    name_text_id = stable_uuid(f"{prefix}:gps-name-text")

    lat_var = f"{var_prefix}GpsLat"
    lng_var = f"{var_prefix}GpsLng"
    name_var = f"{var_prefix}GpsLocation"
    name_enc_var = f"{var_prefix}EncodedGpsLocation"

    acts = [
        action(
            "is.workflow.actions.getcurrentlocation",
            {
                "UUID": loc_id,
                "CustomOutputName": "当前位置",
            },
        ),
        to_text_action(loc_text_id, "位置文本", loc_id, "当前位置"),
        if_start(if_loc_grp, out_attachment(loc_text_id, "位置文本"), 100),
        action(
            "is.workflow.actions.properties.locations",
            {
                "UUID": lat_id,
                "CustomOutputName": "纬度",
                "WFInput": out_attachment(loc_id, "当前位置"),
                "WFContentItemPropertyName": "Latitude",
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": lat_var,
                "WFInput": out_attachment(lat_id, "纬度"),
            },
        ),
        action(
            "is.workflow.actions.properties.locations",
            {
                "UUID": lng_id,
                "CustomOutputName": "经度",
                "WFInput": out_attachment(loc_id, "当前位置"),
                "WFContentItemPropertyName": "Longitude",
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": lng_var,
                "WFInput": out_attachment(lng_id, "经度"),
            },
        ),
        action(
            "is.workflow.actions.properties.locations",
            {
                "UUID": name_id,
                "CustomOutputName": "地点名称",
                "WFInput": out_attachment(loc_id, "当前位置"),
                "WFContentItemPropertyName": "Name",
            },
        ),
        to_text_action(name_text_id, "地点名称文本", name_id, "地点名称"),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": name_var,
                "WFInput": out_attachment(name_text_id, "地点名称文本"),
            },
        ),
        *safe_url_encode_into_var(
            f"{prefix}:enc-loc",
            out_attachment(name_text_id, "地点名称文本"),
            out_token(name_text_id, "地点名称文本"),
            name_enc_var,
            empty_uuid,
        ),
        if_otherwise(if_loc_grp),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": lat_var,
                "WFInput": out_attachment(empty_uuid, "空文本"),
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": lng_var,
                "WFInput": out_attachment(empty_uuid, "空文本"),
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": name_var,
                "WFInput": out_attachment(empty_uuid, "空文本"),
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": name_enc_var,
                "WFInput": out_attachment(empty_uuid, "空文本"),
            },
        ),
        if_end(if_loc_grp),
    ]
    return acts, {
        "lat_var": lat_var,
        "lng_var": lng_var,
        "name_var": name_var,
        "name_enc_var": name_enc_var,
    }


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
    """万能分享归档 v3.5:
    - Direct short-pause zh-CN voice dictation (no menu). Empty comment is always valid and never fails.
    - Safari-only webpage extraction: ONLY calls properties.safariwebpage when item type contains 'Safari'
      (prevents hanging when sharing Douyin/Bilibili/Xiaohongshu/WeChat short video URLs).
    - Local video guard: prevents raw .mp4/.mov files from freezing JSON text coercion.
    - Every conditional evaluates pure Text, pure Number (count), or ExtensionInput.
    - Priority: URL -> PDF direct upload -> Single/Multi images -> Local video guard -> Plain text clip.
    """
    token_id = stable_uuid("vault-share-v35:token")
    empty_id = stable_uuid("vault-share-v35:empty")
    if_has_input_grp = stable_uuid("vault-share-v35:if-has-input")

    app_actions, app_text_id, app_enc_var = build_app_actions("vault-share-v35", empty_id)
    comment_dictate_id = stable_uuid("vault-share-v35:dictate-comment")
    comment_text_id = stable_uuid("vault-share-v35:comment-text")

    gps_actions, gps = build_gps_actions("vault-share-v35", empty_id)

    item_type_id = stable_uuid("vault-share-v35:item-type")
    item_type_text_id = stable_uuid("vault-share-v35:item-type-text")

    # Priority 1: URL (+ Safari-only rendered page contents)
    detect_url_id = stable_uuid("vault-share-v35:detect-url")
    url_text_id = stable_uuid("vault-share-v35:url-text")
    if_url_grp = stable_uuid("vault-share-v35:if-url")
    if_safari_grp = stable_uuid("vault-share-v35:if-safari")
    page_title_id = stable_uuid("vault-share-v35:safari-title")
    page_text_id = stable_uuid("vault-share-v35:safari-contents")
    if_url_comment_grp = stable_uuid("vault-share-v35:if-url-comment")
    url_note_with_comment_id = stable_uuid("vault-share-v35:url-note-with-comment")
    url_note_plain_id = stable_uuid("vault-share-v35:url-note-plain")
    url_resp_id = stable_uuid("vault-share-v35:url-upload")
    url_resp_text_id = stable_uuid("vault-share-v35:url-upload-text")
    if_url_ok_grp = stable_uuid("vault-share-v35:if-url-ok")

    # Priority 2: PDF direct upload
    file_ext_id = stable_uuid("vault-share-v35:file-ext")
    file_ext_text_id = stable_uuid("vault-share-v35:file-ext-text")
    file_name_id = stable_uuid("vault-share-v35:file-name")
    file_name_text_id = stable_uuid("vault-share-v35:file-name-text")
    if_pdf_grp = stable_uuid("vault-share-v35:if-pdf")
    pdf_resp_id = stable_uuid("vault-share-v35:pdf-upload")
    pdf_resp_text_id = stable_uuid("vault-share-v35:pdf-upload-text")
    if_pdf_ok_grp = stable_uuid("vault-share-v35:if-pdf-ok")

    # Priority 3: Pure images (tested via Count > 0)
    detect_img_id = stable_uuid("vault-share-v35:detect-images")
    img_count_id = stable_uuid("vault-share-v35:img-count")
    if_img_grp = stable_uuid("vault-share-v35:if-images")
    batch_date_id = stable_uuid("vault-share-v35:batch-date")
    batch_id_uuid = stable_uuid("vault-share-v35:batch-id")
    zero_num_id = stable_uuid("vault-share-v35:zero-num")
    repeat_img_grp = stable_uuid("vault-share-v35:repeat-images")
    repeat_img_end_id = stable_uuid("vault-share-v35:repeat-images-end")
    convert_img_id = stable_uuid("vault-share-v35:convert-image")
    img_resp_id = stable_uuid("vault-share-v35:img-upload")
    img_resp_text_id = stable_uuid("vault-share-v35:img-upload-text")
    if_img_fail_grp = stable_uuid("vault-share-v35:if-img-fail")
    inc_fail_id = stable_uuid("vault-share-v35:inc-fail")
    if_any_fail_grp = stable_uuid("vault-share-v35:if-any-fail")

    # Priority 4: Guard local video files (.mp4 / .mov) before plain text clip fallback
    if_mp4_grp = stable_uuid("vault-share-v35:if-mp4")
    if_mov_grp = stable_uuid("vault-share-v35:if-mov")
    if_clip_comment_grp = stable_uuid("vault-share-v35:if-clip-comment")
    clip_note_with_comment_id = stable_uuid("vault-share-v35:clip-note-with-comment")
    clip_note_plain_id = stable_uuid("vault-share-v35:clip-note-plain")
    clip_resp_id = stable_uuid("vault-share-v35:clip-upload")
    clip_resp_text_id = stable_uuid("vault-share-v35:clip-upload-text")
    if_clip_ok_grp = stable_uuid("vault-share-v35:if-clip-ok")

    actions: list[dict] = [
        token_text_action(token_id),
        empty_text_action(empty_id),
        if_start(if_has_input_grp, ext_input_attachment(), 100),
        *app_actions,
        # Direct voice dictation; empty result is safely allowed and never treated as invalid
        action(
            "is.workflow.actions.dictatetext",
            {
                "UUID": comment_dictate_id,
                "CustomOutputName": "语音附言",
                "WFSpeechLanguage": "zh-CN",
                "WFDictateTextStopListening": "After Short Pause",
            },
        ),
        to_text_action(comment_text_id, "附言文本", comment_dictate_id, "语音附言"),
        *safe_url_encode_into_var(
            "vault-share-v35:enc-comment",
            out_attachment(comment_text_id, "附言文本"),
            out_token(comment_text_id, "附言文本"),
            "EncodedComment",
            empty_id,
        ),
        *gps_actions,
        action(
            "is.workflow.actions.getitemtype",
            {
                "UUID": item_type_id,
                "CustomOutputName": "输入类型",
                "WFInput": ext_input_attachment(),
            },
        ),
        to_text_action(item_type_text_id, "输入类型文本", item_type_id, "输入类型"),
        # --- Priority 1: URL / Webpage ---
        action(
            "is.workflow.actions.detect.link",
            {
                "UUID": detect_url_id,
                "CustomOutputName": "提取链接",
                "WFInput": ext_input_attachment(),
            },
        ),
        to_text_action(url_text_id, "链接文本", detect_url_id, "提取链接"),
        if_start(if_url_grp, out_attachment(url_text_id, "链接文本"), 100),
        # Only read Safari rendered page contents for genuine Safari Web Page items (prevents hang on video URLs)
        if_start(if_safari_grp, out_attachment(item_type_text_id, "输入类型文本"), 99, string_value="Safari"),
        action(
            "is.workflow.actions.properties.safariwebpage",
            {
                "UUID": page_title_id,
                "CustomOutputName": "网页标题",
                "WFInput": ext_input_attachment(),
                "WFContentItemPropertyName": "Name",
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": "PageTitle",
                "WFInput": out_attachment(page_title_id, "网页标题"),
            },
        ),
        action(
            "is.workflow.actions.properties.safariwebpage",
            {
                "UUID": page_text_id,
                "CustomOutputName": "网页正文",
                "WFInput": ext_input_attachment(),
                "WFContentItemPropertyName": "Page Contents",
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": "PageText",
                "WFInput": out_attachment(page_text_id, "网页正文"),
            },
        ),
        if_otherwise(if_safari_grp),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": "PageTitle",
                "WFInput": out_attachment(empty_id, "空文本"),
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": "PageText",
                "WFInput": out_attachment(empty_id, "空文本"),
            },
        ),
        if_end(if_safari_grp),
        # Build clean UrlNoteBody from extracted URL text (never re-coercing rich media in ExtensionInput)
        if_start(if_url_comment_grp, out_attachment(comment_text_id, "附言文本"), 100),
        action(
            "is.workflow.actions.gettext",
            {
                "UUID": url_note_with_comment_id,
                "CustomOutputName": "带附言链接",
                "WFTextActionText": concat_token([out_ref(comment_text_id, "附言文本"), "\n", out_ref(url_text_id, "链接文本")]),
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": "UrlNoteBody",
                "WFInput": out_attachment(url_note_with_comment_id, "带附言链接"),
            },
        ),
        if_otherwise(if_url_comment_grp),
        action(
            "is.workflow.actions.gettext",
            {
                "UUID": url_note_plain_id,
                "CustomOutputName": "纯链接内容",
                "WFTextActionText": out_token(url_text_id, "链接文本"),
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": "UrlNoteBody",
                "WFInput": out_attachment(url_note_plain_id, "纯链接内容"),
            },
        ),
        if_end(if_url_comment_grp),
        action(
            "is.workflow.actions.downloadurl",
            {
                "UUID": url_resp_id,
                "CustomOutputName": "链接上传结果",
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
                        ("kind", token_string("url")),
                        ("note", var_token("UrlNoteBody")),
                        ("url", out_token(url_text_id, "链接文本")),
                        ("comment", out_token(comment_text_id, "附言文本")),
                        ("page_title", var_token("PageTitle")),
                        ("page_text", var_token("PageText")),
                        ("source", token_string("ios-share")),
                        ("source_app", out_token(app_text_id, "来源App文本")),
                        ("lat", var_token(gps["lat_var"])),
                        ("lng", var_token(gps["lng_var"])),
                        ("location", var_token(gps["name_var"])),
                    ]
                ),
            },
        ),
        to_text_action(url_resp_text_id, "链接响应文本", url_resp_id, "链接上传结果"),
        if_start(if_url_ok_grp, out_attachment(url_resp_text_id, "链接响应文本"), 100),
        action("is.workflow.actions.vibrate", {}),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "万能分享归档",
                "WFNotificationActionBody": "链接已发送至个人知识库整理，完成后推送提醒",
                "WFNotificationActionSound": True,
            },
        ),
        if_otherwise(if_url_ok_grp),
        action(
            "is.workflow.actions.setclipboard",
            {
                "WFInput": var_attachment("UrlNoteBody"),
            },
        ),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "链接归档失败",
                "WFNotificationActionBody": "网络或 Token 异常，链接已复制到剪贴板防丢失",
                "WFNotificationActionSound": True,
            },
        ),
        if_end(if_url_ok_grp),
        # --- Priority 2: Direct PDF Upload ---
        if_otherwise(if_url_grp),
        action(
            "is.workflow.actions.properties.files",
            {
                "UUID": file_ext_id,
                "CustomOutputName": "文件扩展名",
                "WFInput": ext_input_attachment(),
                "WFContentItemPropertyName": "File Extension",
            },
        ),
        to_text_action(file_ext_text_id, "扩展名文本", file_ext_id, "文件扩展名"),
        action(
            "is.workflow.actions.properties.files",
            {
                "UUID": file_name_id,
                "CustomOutputName": "文件名",
                "WFInput": ext_input_attachment(),
                "WFContentItemPropertyName": "Name",
            },
        ),
        to_text_action(file_name_text_id, "文件名文本", file_name_id, "文件名"),
        *safe_url_encode_into_var(
            "vault-share-v35:enc-filename",
            out_attachment(file_name_text_id, "文件名文本"),
            out_token(file_name_text_id, "文件名文本"),
            "EncodedFileName",
            empty_id,
        ),
        if_start(if_pdf_grp, out_attachment(file_ext_text_id, "扩展名文本"), 4, string_value="pdf"),
        action(
            "is.workflow.actions.downloadurl",
            {
                "UUID": pdf_resp_id,
                "CustomOutputName": "PDF上传结果",
                "WFURL": concat_token(
                    [
                        "https://445201314.xyz/capture?type=pdf&source=ios-share&filename=",
                        var_ref("EncodedFileName"),
                        "&comment=",
                        var_ref("EncodedComment"),
                        "&source_app=",
                        var_ref(app_enc_var),
                        "&lat=",
                        var_ref(gps["lat_var"]),
                        "&lng=",
                        var_ref(gps["lng_var"]),
                        "&location=",
                        var_ref(gps["name_enc_var"]),
                    ]
                ),
                "WFHTTPMethod": "POST",
                "ShowHeaders": True,
                "WFHTTPHeaders": dict_field(
                    [
                        bearer_header(token_id),
                        ("Content-Type", token_string("application/pdf")),
                    ]
                ),
                "WFHTTPBodyType": "File",
                "WFRequestVariable": ext_input_attachment(),
            },
        ),
        to_text_action(pdf_resp_text_id, "PDF响应文本", pdf_resp_id, "PDF上传结果"),
        if_start(if_pdf_ok_grp, out_attachment(pdf_resp_text_id, "PDF响应文本"), 100),
        action("is.workflow.actions.vibrate", {}),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "PDF 已归档",
                "WFNotificationActionBody": concat_token(
                    ["PDF 文件「", out_ref(file_name_text_id, "文件名文本"), "」已上传至知识库解析"]
                ),
                "WFNotificationActionSound": True,
            },
        ),
        if_otherwise(if_pdf_ok_grp),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "PDF 上传失败",
                "WFNotificationActionBody": "网络或 Token 异常，请稍后重试上传该 PDF",
                "WFNotificationActionSound": True,
            },
        ),
        if_end(if_pdf_ok_grp),
        # --- Priority 3: Pure Images (Count > 0 + batch_id + failure count) ---
        if_otherwise(if_pdf_grp),
        action(
            "is.workflow.actions.detect.images",
            {
                "UUID": detect_img_id,
                "CustomOutputName": "分享图片",
                "WFInput": ext_input_attachment(),
            },
        ),
        action(
            "is.workflow.actions.count",
            {
                "UUID": img_count_id,
                "CustomOutputName": "图片总数",
                "WFCountType": "Items",
                "WFInput": out_attachment(detect_img_id, "分享图片"),
                "Input": out_attachment(detect_img_id, "分享图片"),
            },
        ),
        if_start(if_img_grp, out_attachment(img_count_id, "图片总数"), 2, number_value="0"),
        action(
            "is.workflow.actions.date",
            {
                "UUID": batch_date_id,
                "CustomOutputName": "当前日期",
                "WFDateActionMode": "Current Date",
            },
        ),
        format_date_action(batch_id_uuid, "批次号", batch_date_id, "yyyyMMddHHmmss"),
        action(
            "is.workflow.actions.number",
            {
                "UUID": zero_num_id,
                "CustomOutputName": "初始失败数",
                "WFNumberActionNumber": 0,
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": "FailCount",
                "WFInput": out_attachment(zero_num_id, "初始失败数"),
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
                "UUID": img_resp_id,
                "CustomOutputName": "图片上传结果",
                "WFURL": concat_token(
                    [
                        "https://445201314.xyz/capture?type=screenshot&source=ios-share&batch_id=",
                        out_ref(batch_id_uuid, "批次号"),
                        "&index=",
                        var_ref("Repeat Index"),
                        "&total=",
                        out_ref(img_count_id, "图片总数"),
                        "&comment=",
                        var_ref("EncodedComment"),
                        "&source_app=",
                        var_ref(app_enc_var),
                        "&lat=",
                        var_ref(gps["lat_var"]),
                        "&lng=",
                        var_ref(gps["lng_var"]),
                        "&location=",
                        var_ref(gps["name_enc_var"]),
                    ]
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
        to_text_action(img_resp_text_id, "图片响应文本", img_resp_id, "图片上传结果"),
        if_start(if_img_fail_grp, out_attachment(img_resp_text_id, "图片响应文本"), 101),
        action(
            "is.workflow.actions.math",
            {
                "UUID": inc_fail_id,
                "CustomOutputName": "累计失败数",
                "WFInput": var_attachment("FailCount"),
                "WFMathOperation": "+",
                "WFMathOperand": 1,
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": "FailCount",
                "WFInput": out_attachment(inc_fail_id, "累计失败数"),
            },
        ),
        if_end(if_img_fail_grp),
        repeat_each_end(repeat_img_grp, repeat_img_end_id),
        if_start(if_any_fail_grp, var_attachment("FailCount"), 2, number_value="0"),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "部分图片上传失败",
                "WFNotificationActionBody": concat_token(
                    [
                        "共 ",
                        out_ref(img_count_id, "图片总数"),
                        " 张图片，其中 ",
                        var_ref("FailCount"),
                        " 张失败（批次 ",
                        out_ref(batch_id_uuid, "批次号"),
                        "）",
                    ]
                ),
                "WFNotificationActionSound": True,
            },
        ),
        if_otherwise(if_any_fail_grp),
        action("is.workflow.actions.vibrate", {}),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "图片已归档",
                "WFNotificationActionBody": concat_token(
                    [
                        "已压缩上传 ",
                        out_ref(img_count_id, "图片总数"),
                        " 张图片（批次 ",
                        out_ref(batch_id_uuid, "批次号"),
                        "），AI 整理完推送提醒",
                    ]
                ),
                "WFNotificationActionSound": True,
            },
        ),
        if_end(if_any_fail_grp),
        # --- Priority 4: Guard local video files (.mp4/.mov) then Plain Text / Clip Fallback ---
        if_otherwise(if_img_grp),
        if_start(if_mp4_grp, out_attachment(file_ext_text_id, "扩展名文本"), 4, string_value="mp4"),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "暂不支持本地视频原文件",
                "WFNotificationActionBody": "请分享短视频链接（而非本地 mp4 文件），以便云端高速解析",
                "WFNotificationActionSound": True,
            },
        ),
        if_otherwise(if_mp4_grp),
        if_start(if_mov_grp, out_attachment(file_ext_text_id, "扩展名文本"), 4, string_value="mov"),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "暂不支持本地视频原文件",
                "WFNotificationActionBody": "请分享短视频链接（而非本地 mov 文件），以便云端高速解析",
                "WFNotificationActionSound": True,
            },
        ),
        if_otherwise(if_mov_grp),
        if_start(if_clip_comment_grp, out_attachment(comment_text_id, "附言文本"), 100),
        action(
            "is.workflow.actions.gettext",
            {
                "UUID": clip_note_with_comment_id,
                "CustomOutputName": "带附言文本",
                "WFTextActionText": concat_token([out_ref(comment_text_id, "附言文本"), "\n", ext_input_ref()]),
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": "ClipNoteBody",
                "WFInput": out_attachment(clip_note_with_comment_id, "带附言文本"),
            },
        ),
        if_otherwise(if_clip_comment_grp),
        action(
            "is.workflow.actions.gettext",
            {
                "UUID": clip_note_plain_id,
                "CustomOutputName": "纯文本内容",
                "WFTextActionText": concat_token([ext_input_ref()]),
            },
        ),
        action(
            "is.workflow.actions.setvariable",
            {
                "WFVariableName": "ClipNoteBody",
                "WFInput": out_attachment(clip_note_plain_id, "纯文本内容"),
            },
        ),
        if_end(if_clip_comment_grp),
        action(
            "is.workflow.actions.downloadurl",
            {
                "UUID": clip_resp_id,
                "CustomOutputName": "文本上传结果",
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
                        ("kind", token_string("clip")),
                        ("note", var_token("ClipNoteBody")),
                        ("comment", out_token(comment_text_id, "附言文本")),
                        ("source", token_string("ios-share")),
                        ("source_app", out_token(app_text_id, "来源App文本")),
                        ("lat", var_token(gps["lat_var"])),
                        ("lng", var_token(gps["lng_var"])),
                        ("location", var_token(gps["name_var"])),
                    ]
                ),
            },
        ),
        to_text_action(clip_resp_text_id, "文本响应文本", clip_resp_id, "文本上传结果"),
        if_start(if_clip_ok_grp, out_attachment(clip_resp_text_id, "文本响应文本"), 100),
        action("is.workflow.actions.vibrate", {}),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "万能分享归档",
                "WFNotificationActionBody": "文本摘录已发送至个人知识库整理，完成后推送提醒",
                "WFNotificationActionSound": True,
            },
        ),
        if_otherwise(if_clip_ok_grp),
        action(
            "is.workflow.actions.setclipboard",
            {
                "WFInput": var_attachment("ClipNoteBody"),
            },
        ),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "文本归档失败",
                "WFNotificationActionBody": "网络或 Token 异常，内容已复制到剪贴板防丢失",
                "WFNotificationActionSound": True,
            },
        ),
        if_end(if_clip_ok_grp),
        if_end(if_mov_grp),
        if_end(if_mp4_grp),
        if_end(if_img_grp),
        if_end(if_pdf_grp),
        if_end(if_url_grp),
        # Invoked directly without Share Sheet input
        if_otherwise(if_has_input_grp),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "万能分享归档",
                "WFNotificationActionBody": "请在 Safari、微信、小红书、PDF 或相册中点击「共享 → 万能分享归档」使用",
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
    """截屏一键归档 v3.4:
    100% silent (zero speech, zero prompts). Captures source_app + screenshot FIRST (0ms delay),
    then safely fetches GPS (all coerced to Text before If), compresses JPEG 80%, and uploads.
    """
    token_id = stable_uuid("vault-screenshot-v34:token")
    empty_id = stable_uuid("vault-screenshot-v34:empty")
    app_actions, _, app_enc_var = build_app_actions("vault-screenshot-v34", empty_id)
    if_shared_grp = stable_uuid("vault-screenshot-v34:if-shared")
    shot_id = stable_uuid("vault-screenshot-v34:takescreenshot")
    gps_actions, gps = build_gps_actions("vault-screenshot-v34", empty_id)
    convert_id = stable_uuid("vault-screenshot-v34:convert-jpeg")
    resp_id = stable_uuid("vault-screenshot-v34:downloadurl")
    resp_text_id = stable_uuid("vault-screenshot-v34:downloadurl-text")
    if_ok_grp = stable_uuid("vault-screenshot-v34:if-ok")

    actions: list[dict] = [
        token_text_action(token_id),
        empty_text_action(empty_id),
        *app_actions,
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
        *gps_actions,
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
                "WFURL": concat_token(
                    [
                        "https://445201314.xyz/capture?type=screenshot&source=ios-screenshot&source_app=",
                        var_ref(app_enc_var),
                        "&lat=",
                        var_ref(gps["lat_var"]),
                        "&lng=",
                        var_ref(gps["lng_var"]),
                        "&location=",
                        var_ref(gps["name_enc_var"]),
                    ]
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
        to_text_action(resp_text_id, "上传响应文本", resp_id, "上传结果"),
        if_start(if_ok_grp, out_attachment(resp_text_id, "上传响应文本"), 100),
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
    """知识库语音助手 v3.4:
      1. 一键语音速记（听写文本 + 安全 GPS 定位 + 失败复制剪贴板）
      2. 长语音录音归档（直接录 .m4a 音频 + count > 0 判断 + 安全 GPS 定位 + 失败存 iCloud 文件）
      3. 快捷问知识库（即时听写提问，跳过 GPS 不拖慢问答 + 静音防社死音量检测 + 显示结果）
    """
    token_id = stable_uuid("vault-voice-v34:token")
    empty_id = stable_uuid("vault-voice-v34:empty")
    app_actions, app_text_id, app_enc_var = build_app_actions("vault-voice-v34", empty_id)
    menu_grp = stable_uuid("vault-voice-v34:menu")

    # Mode 1: Fast dictation note
    note_dictate_id = stable_uuid("vault-voice-v34:note-dictate")
    note_text_id = stable_uuid("vault-voice-v34:note-text")
    note_if_text_grp = stable_uuid("vault-voice-v34:note-if-text")
    note_gps_actions, note_gps = build_gps_actions("vault-voice-v34-note", empty_id, var_prefix="Note")
    note_resp_id = stable_uuid("vault-voice-v34:note-resp")
    note_resp_text_id = stable_uuid("vault-voice-v34:note-resp-text")
    note_if_ok_grp = stable_uuid("vault-voice-v34:note-if-ok")

    # Mode 2: Long audio recording (.m4a file upload)
    rec_id = stable_uuid("vault-voice-v34:record-audio")
    rec_count_id = stable_uuid("vault-voice-v34:rec-count")
    rec_if_audio_grp = stable_uuid("vault-voice-v34:rec-if-audio")
    rec_gps_actions, rec_gps = build_gps_actions("vault-voice-v34-audio", empty_id, var_prefix="Audio")
    rec_resp_id = stable_uuid("vault-voice-v34:rec-resp")
    rec_resp_text_id = stable_uuid("vault-voice-v34:rec-resp-text")
    rec_if_ok_grp = stable_uuid("vault-voice-v34:rec-if-ok")

    # Mode 3: Ask vault (no GPS wait)
    ask_dictate_id = stable_uuid("vault-voice-v34:ask-dictate")
    ask_text_id = stable_uuid("vault-voice-v34:ask-text")
    ask_if_text_grp = stable_uuid("vault-voice-v34:ask-if-text")
    ask_resp_id = stable_uuid("vault-voice-v34:ask-resp")
    ask_resp_text_id = stable_uuid("vault-voice-v34:ask-resp-text")
    ask_if_ok_grp = stable_uuid("vault-voice-v34:ask-if-ok")
    vol_id = stable_uuid("vault-voice-v34:volume")
    vol_if_grp = stable_uuid("vault-voice-v34:if-volume")

    menu_note = "一键语音速记（听写）"
    menu_audio = "长语音录音归档（音频）"
    menu_ask = "快捷问知识库"

    actions: list[dict] = [
        token_text_action(token_id),
        empty_text_action(empty_id),
        *app_actions,
        menu_start(menu_grp, "个人知识库语音助手", [menu_note, menu_audio, menu_ask]),
        # --- Case 1: 一键语音速记（听写） ---
        menu_case(menu_grp, menu_note),
        action(
            "is.workflow.actions.dictatetext",
            {
                "UUID": note_dictate_id,
                "CustomOutputName": "速记内容",
                "WFSpeechLanguage": "zh-CN",
                "WFDictateTextStopListening": "After Short Pause",
            },
        ),
        to_text_action(note_text_id, "速记文本", note_dictate_id, "速记内容"),
        if_start(note_if_text_grp, out_attachment(note_text_id, "速记文本"), 100),
        *note_gps_actions,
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
                        ("note", out_token(note_text_id, "速记文本")),
                        ("source", token_string("ios-voice")),
                        ("source_app", out_token(app_text_id, "来源App文本")),
                        ("lat", var_token(note_gps["lat_var"])),
                        ("lng", var_token(note_gps["lng_var"])),
                        ("location", var_token(note_gps["name_var"])),
                    ]
                ),
            },
        ),
        to_text_action(note_resp_text_id, "速记响应文本", note_resp_id, "速记上传结果"),
        if_start(note_if_ok_grp, out_attachment(note_resp_text_id, "速记响应文本"), 100),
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
                "WFInput": out_attachment(note_text_id, "速记文本"),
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
        # --- Case 2: 长语音录音归档（音频文件） ---
        menu_case(menu_grp, menu_audio),
        action(
            "is.workflow.actions.recordaudio",
            {
                "UUID": rec_id,
                "CustomOutputName": "录音文件",
                "WFRecordingCompression": "Normal",
                "WFRecordingStart": "Immediately",
                "WFRecordingEnd": "On Tap",
            },
        ),
        action(
            "is.workflow.actions.count",
            {
                "UUID": rec_count_id,
                "CustomOutputName": "录音数量",
                "WFCountType": "Items",
                "WFInput": out_attachment(rec_id, "录音文件"),
                "Input": out_attachment(rec_id, "录音文件"),
            },
        ),
        if_start(rec_if_audio_grp, out_attachment(rec_count_id, "录音数量"), 2, number_value="0"),
        *rec_gps_actions,
        action(
            "is.workflow.actions.downloadurl",
            {
                "UUID": rec_resp_id,
                "CustomOutputName": "录音上传结果",
                "WFURL": concat_token(
                    [
                        "https://445201314.xyz/capture?type=audio&source=ios-audio&source_app=",
                        var_ref(app_enc_var),
                        "&lat=",
                        var_ref(rec_gps["lat_var"]),
                        "&lng=",
                        var_ref(rec_gps["lng_var"]),
                        "&location=",
                        var_ref(rec_gps["name_enc_var"]),
                    ]
                ),
                "WFHTTPMethod": "POST",
                "ShowHeaders": True,
                "WFHTTPHeaders": dict_field(
                    [
                        bearer_header(token_id),
                        ("Content-Type", token_string("audio/mp4")),
                    ]
                ),
                "WFHTTPBodyType": "File",
                "WFRequestVariable": out_attachment(rec_id, "录音文件"),
            },
        ),
        to_text_action(rec_resp_text_id, "录音响应文本", rec_resp_id, "录音上传结果"),
        if_start(rec_if_ok_grp, out_attachment(rec_resp_text_id, "录音响应文本"), 100),
        action("is.workflow.actions.vibrate", {}),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "长语音已归档",
                "WFNotificationActionBody": "录音文件已上传至个人知识库转写整理，完成后推送提醒",
                "WFNotificationActionSound": True,
            },
        ),
        if_otherwise(rec_if_ok_grp),
        action(
            "is.workflow.actions.documentpicker.save",
            {
                "WFInput": out_attachment(rec_id, "录音文件"),
                "WFAskWhereToSave": False,
                "WFFileDestinationPath": "vault-failed-audio/",
            },
        ),
        action(
            "is.workflow.actions.notification",
            {
                "WFNotificationActionTitle": "录音上传失败",
                "WFNotificationActionBody": "已自动保存录音至 iCloud/Shortcuts/vault-failed-audio 防丢失",
                "WFNotificationActionSound": True,
            },
        ),
        if_end(rec_if_ok_grp),
        if_end(rec_if_audio_grp),
        # --- Case 3: 快捷问知识库 ---
        menu_case(menu_grp, menu_ask),
        action(
            "is.workflow.actions.dictatetext",
            {
                "UUID": ask_dictate_id,
                "CustomOutputName": "提问内容",
                "WFSpeechLanguage": "zh-CN",
                "WFDictateTextStopListening": "After Short Pause",
            },
        ),
        to_text_action(ask_text_id, "提问文本", ask_dictate_id, "提问内容"),
        if_start(ask_if_text_grp, out_attachment(ask_text_id, "提问文本"), 100),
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
                        ("question", out_token(ask_text_id, "提问文本")),
                    ]
                ),
            },
        ),
        to_text_action(ask_resp_text_id, "回答文本", ask_resp_id, "知识库回答"),
        if_start(ask_if_ok_grp, out_attachment(ask_resp_text_id, "回答文本"), 100),
        action(
            "is.workflow.actions.getdevicedetails",
            {
                "UUID": vol_id,
                "CustomOutputName": "当前音量",
                "WFDeviceDetail": "Current Volume",
            },
        ),
        if_start(vol_if_grp, out_attachment(vol_id, "当前音量"), 2, number_value="0"),
        action(
            "is.workflow.actions.speaktext",
            {
                "WFText": out_token(ask_resp_text_id, "回答文本"),
                "WFSpeakTextWait": False,
            },
        ),
        if_end(vol_if_grp),
        action(
            "is.workflow.actions.showresult",
            {
                "Text": out_token(ask_resp_text_id, "回答文本"),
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
    """Verify structural integrity, balanced control flow, valid UUID wiring, iOS 18/26 safe conditionals, and zero-secret guarantees."""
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

    seen_uuids: dict[str, str] = {}
    defined_vars: set[str] = {"Repeat Item", "Repeat Index"}
    control_stack: list[tuple[str, str, list[str] | None, list[str]]] = []
    uses_ext_input = False

    NON_SCALAR_ACTIONS = {
        "is.workflow.actions.getcurrentapp",
        "is.workflow.actions.getcurrentlocation",
        "is.workflow.actions.detect.images",
        "is.workflow.actions.detect.link",
        "is.workflow.actions.downloadurl",
        "is.workflow.actions.recordaudio",
    }

    def check_refs(obj: object) -> None:
        nonlocal uses_ext_input
        if isinstance(obj, dict):
            if obj.get("Type") == "ActionOutput":
                uid = obj.get("OutputUUID")
                assert uid in seen_uuids, (
                    f"{filename}: OutputUUID {uid} referenced before being defined"
                )
            elif obj.get("Type") == "Variable" and "VariableName" in obj:
                vname = obj["VariableName"]
                assert vname in defined_vars, (
                    f"{filename}: Variable {vname!r} referenced before being defined"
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

        assert aid != "is.workflow.actions.dnd.getfocus", (
            f"{filename}: focus mode should not be collected"
        )
        if aid == "is.workflow.actions.conditional" and params.get("WFControlFlowMode") == 0:
            wfinput = params.get("WFInput", {}).get("Variable", {}).get("Value", {})
            if wfinput.get("Type") == "ActionOutput":
                src_aid = seen_uuids[wfinput["OutputUUID"]]
                assert src_aid not in NON_SCALAR_ACTIONS, (
                    f"{filename}: conditional directly tests non-scalar output from {src_aid}; "
                    "coerce to gettext or count first"
                )
        if aid == "is.workflow.actions.setvariable":
            defined_vars.add(params["WFVariableName"])
        if aid == "is.workflow.actions.count":
            assert params.get("Input") == params.get("WFInput"), (
                f"{filename}: count action must mirror WFInput into Input"
            )
        if aid == "is.workflow.actions.format.date":
            assert params.get("WFDate"), f"{filename}: format.date missing WFDate"

        if "UUID" in params:
            uid = params["UUID"]
            assert uid not in seen_uuids, f"{filename}: duplicate UUID {uid}"
            seen_uuids[uid] = aid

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
