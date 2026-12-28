"""What each field of a request holds, whatever the call is.

In Discord's API description of 22 December 2026, a name means the same
kind of value in nearly every call. So this short table finds an ID that
is a number, a misspelled name or a time without a zone in all of them.
It knows the fields of the calls that Phobos has, and a new field needs
a place here. What only one call allows is not its business.
"""

from collections.abc import Callable, Iterable, Iterator, Mapping
import datetime
import re
from typing import Final

_DIGITS: Final = re.compile(r"0|[1-9][0-9]{0,19}")
_ADDRESS: Final = re.compile(r"[a-z]+://\S+")
_FILE: Final = re.compile(r"data:(image|audio)/[a-z]+;base64,[\w+/]+=*")


def _is_number(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_id(value: object) -> bool:
    return isinstance(value, str) and bool(_DIGITS.fullmatch(value))


def _is_moment(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return datetime.datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False


def _is_text_like(pattern: re.Pattern[str]) -> Callable[[object], bool]:
    return lambda value: (
        isinstance(value, str) and bool(pattern.fullmatch(value))
    )


def _is_list_of(check: Callable[[object], bool]) -> Callable[[object], bool]:
    return lambda value: isinstance(value, list) and all(map(check, value))


def _is_text(value: object) -> bool:
    return isinstance(value, str)


def _is_object(value: object) -> bool:
    return isinstance(value, dict)


_CHECKS: Final[Mapping[str, Callable[[object], bool]]] = {
    "a number": _is_number,
    "a number with decimals": lambda value: (
        isinstance(value, float) or _is_number(value)
    ),
    "true or false": lambda value: isinstance(value, bool),
    "a text": _is_text,
    "an ID as a text": _is_id,
    "permissions as a text": _is_id,
    "a time with its zone": _is_moment,
    "an address": _is_text_like(_ADDRESS),
    "a file as a text": _is_text_like(_FILE),
    "an object": _is_object,
    "a list of numbers": _is_list_of(_is_number),
    "a list of texts": _is_list_of(_is_text),
    "a list of IDs as texts": _is_list_of(_is_id),
    "a list of objects": _is_list_of(_is_object),
}

_NAMES: Final[Mapping[str, str]] = {
    "a number": """
        accent_color afk_timeout auto_archive_duration base_mix base_theme
        bitrate color count day days default default_auto_archive_duration
        default_forum_layout default_message_notifications
        default_sort_order default_thread_rate_limit_per_user
        delete_message_days delete_message_seconds duration
        duration_seconds entity_type event_type event_webhooks_status
        explicit_content_filter flags frequency gradient_angle handler
        height idle_timeout_seconds ineligible_reason interval layout_type
        max_age max_length max_participants max_uses max_values
        mention_total_limit min_length min_values mode n nonce owner_type
        placeholder_version position primary_color privacy_level
        rate_limit_per_user secondary_color size spacing status style
        system_channel_flags target_type tertiary_color trigger_type type
        user_limit verification_level video_quality_mode width""",
    "a number with decimals": "duration_secs max_value min_value value volume",
    "true or false": """
        allow_multiselect animated archived autocomplete
        compute_prune_count deaf default disabled divider dm_permission
        eligible emoji_animated enabled enforce_nonce expanded
        fail_if_not_exists hoist in_onboarding inline invitable is_animated
        is_canceled is_spoiler lock_permissions locked
        mention_raid_protection_enabled mentionable moderated mute nsfw
        permission premium_progress_bar_enabled remove_member replied_user
        required send_start_notification single_select spoiler suppress
        temporary tts unique""",
    "a text": """
        access_token action additional_name bio content custom_id
        custom_message default default_tag_setting description emoji_name
        filename ineligible_reason_description key label location name nick
        nonce placeholder platform_name platform_username preferred_locale
        region rejection_reason rtc_region status tags text thread_name
        title topic type unicode_emoji username value waveform""",
    "an ID as a text": """
        afk_channel_id channel_id emoji_id guild_id
        guild_scheduled_event_id id message_id owner_id parent_id
        public_updates_channel_id recipient_id rules_channel_id
        safety_alerts_channel_id sku_id sound_id source_guild_id
        system_channel_id target_application_id target_user_id team_id
        webhook_channel_id""",
    "permissions as a text": """
        allow default_member_permissions deny permissions""",
    "a time with its zone": """
        communication_disabled_until dms_disabled_until end
        invites_disabled_until original_scheduled_start_time
        request_to_speak_timestamp scheduled_end_time scheduled_start_time
        start timestamp""",
    "an address": """
        avatar_url custom_install_url event_webhooks_url icon_url
        interactions_endpoint_url override_event_webhooks_url
        role_connections_verification_url url""",
    "a file as a text": """
        avatar banner cover_image discovery_splash home_header icon image
        sound splash""",
    "an object": """
        accessory allowed_mentions audio author colors component data
        default_reaction_emoji description_localizations emoji
        entity_metadata file footer image install_params
        integration_types_config localizations media message
        message_reference metadata name_localizations nicks
        oauth2_install_params poll poll_media provider question
        recurrence_rule shared_client_theme thumbnail trigger_metadata
        video""",
    "a list of numbers": """
        by_month by_month_day by_weekday by_year_day channel_types contexts
        integration_types presets""",
    "a list of texts": """
        access_tokens allow_list colors event_webhooks_types features
        file_types keyword_filter parse regex_patterns scopes tags""",
    "a list of IDs as texts": """
        applied_tags channel_ids default_channel_ids exempt_channels
        exempt_roles include_roles messages role_ids roles sticker_ids
        target_user_ids user_ids users""",
    "a list of objects": """
        actions answers attachments available_tags by_n_weekday choices
        components default_values embeds fields groups items members
        options permission_overwrites permissions prompts
        welcome_channels""",
}

_NEVER_EMPTY: Final = frozenset(
    """
    access_token accessory action answers base_mix component day eligible
    event_type file frequency gradient_angle groups items key location
    media message message_id messages n original_scheduled_start_time
    owner_id owner_type permission poll_media question sound sound_id
    start trigger_type user_ids webhook_channel_id
    """.split()
)
"""The fields that are never null. Many others are in one call."""

_FREE: Final = frozenset(
    """
    description_localizations integration_types_config localizations
    metadata name_localizations nicks
    """.split()
)
"""Objects where the names are languages, IDs or somebody's own words."""

_IGNORED: Final = frozenset(
    "attachment_id content_scan_metadata content_type proxy_url".split()
)
"""What Discord fills in about a picture. It may go back unread."""

_NUMBERED: Final = frozenset({"accessory", "component", "components"})
"""Where parts of a message lie. Only their `id` is a number."""

_KINDS: Final[Mapping[str, tuple[str, ...]]] = {
    name: tuple(
        kind for kind, names in _NAMES.items() if name in names.split()
    )
    for name in " ".join(_NAMES.values()).split()
}

_QUERY: Final[Mapping[str, re.Pattern[str]]] = {
    name: re.compile(pattern)
    for pattern, names in {
        r"true|false": """
            archived exclude_consumed exclude_deleted exclude_ended
            implicit include_nsfw mention_everyone only_active pinned wait
            with_components with_counts with_localizations with_member
            with_response with_user_count""",
        r"-?[0-9]+": "action_type days limit offset shard slop type",
        # Some lists go into one value, with a comma between them.
        r"[0-9]{1,20}(,[0-9]{1,20})*": """
            after around author_id channel_id guild_id
            guild_scheduled_event_exception_ids guild_scheduled_event_id
            include_roles max_id mentions mentions_role_id min_id
            replied_to_message_id replied_to_user_id sku_ids tag
            target_channel_id target_id target_message_id thread_id
            user_id""",
        r"[0-9]{1,20}|[0-9]{4}-[^ ]+([+-][0-9:]+|Z)": "before",
    }.items()
    for name in names.split()
}


def find_problems(
    data: object, *, parent: str = "", place: str = ""
) -> Iterator[tuple[str, str]]:
    """Says which field holds something else than Discord wants.

    Args:
        data: The JSON, or a part of it.
        parent: The name of the field that holds the part.
        place: Where that is, with a dot at the end.
    """
    if isinstance(data, list):
        for number, one in enumerate(data):
            yield from find_problems(
                one, parent=parent, place=f"{place}{number}."
            )
    if not isinstance(data, dict):
        return
    for name, value in data.items():
        if parent not in _FREE and name not in _IGNORED:
            for problem in _check(name, value, parent=parent):
                yield f"{place}{name}", problem
        yield from find_problems(value, parent=name, place=f"{place}{name}.")


def find_query_problems(
    pairs: Iterable[tuple[str, str]],
) -> Iterator[tuple[str, str]]:
    """Does the same for what stands behind the `?`."""
    for name, value in pairs:
        if name in _QUERY and not _QUERY[name].fullmatch(value):
            yield name, f'Could not interpret "{value}".'


def _check(name: str, value: object, *, parent: str) -> Iterator[str]:
    kinds = _KINDS.get(name)
    if name == "id" and parent in _NUMBERED:
        kinds = ("a number",)
    elif name == "id" and parent == "attachments":
        kinds = ("a number", "an ID as a text")
    if kinds is None:
        yield "Discord knows no such field."
    elif value is None:
        if name in _NEVER_EMPTY:
            yield "This field is required."
    elif not any(_CHECKS[kind](value) for kind in kinds):
        yield f"Could not interpret {value!r} as {' or '.join(kinds)}."
