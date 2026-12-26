"""Discord's objects as typed data that nobody can change."""

from phobos.models.activity_instances import ActivityAttachment
from phobos.models.activity_instances import ActivityInstance
from phobos.models.activity_instances import ActivityLocation
from phobos.models.activity_instances import ActivityLocationKind
from phobos.models.applications import Application
from phobos.models.applications import ApplicationEventWebhookStatus
from phobos.models.applications import ApplicationExplicitContentFilter
from phobos.models.applications import ApplicationFlags
from phobos.models.applications import ApplicationIntegrationType
from phobos.models.applications import ApplicationIntegrationTypeConfiguration
from phobos.models.applications import ApplicationType
from phobos.models.applications import InstallParameters
from phobos.models.applications import WebhookEventType
from phobos.models.attachments import Attachment
from phobos.models.attachments import AttachmentFlags
from phobos.models.audit_logs import AuditLog
from phobos.models.audit_logs import AuditLogChange
from phobos.models.audit_logs import AuditLogEntry
from phobos.models.audit_logs import AuditLogEntryInformation
from phobos.models.audit_logs import AuditLogEvent
from phobos.models.audit_logs import AuditLogTarget
from phobos.models.authorizations import AccessToken
from phobos.models.authorizations import AuthorizationInformation
from phobos.models.authorizations import OAuth2Key
from phobos.models.authorizations import OAuth2Keys
from phobos.models.auto_moderation import AutoModerationAction
from phobos.models.auto_moderation import AutoModerationActionMetadata
from phobos.models.auto_moderation import AutoModerationActionType
from phobos.models.auto_moderation import AutoModerationEventType
from phobos.models.auto_moderation import AutoModerationKeywordPresetType
from phobos.models.auto_moderation import AutoModerationRule
from phobos.models.auto_moderation import AutoModerationTriggerMetadata
from phobos.models.auto_moderation import AutoModerationTriggerType
from phobos.models.bans import Ban
from phobos.models.bans import BulkBan
from phobos.models.bans import GuildPrune
from phobos.models.base import Custom
from phobos.models.base import Model
from phobos.models.base import convert
from phobos.models.base import decode
from phobos.models.base import encode
from phobos.models.channels import Channel
from phobos.models.channels import ChannelFlags
from phobos.models.channels import ChannelType
from phobos.models.channels import ComputedPermissions
from phobos.models.channels import DefaultReaction
from phobos.models.channels import FollowedChannel
from phobos.models.channels import ForumLayoutType
from phobos.models.channels import ForumSortOrderType
from phobos.models.channels import ForumTag
from phobos.models.channels import PermissionOverwrite
from phobos.models.channels import PermissionOverwriteType
from phobos.models.channels import ThreadSearchTagSetting
from phobos.models.channels import VideoQualityMode
from phobos.models.commands import ApplicationCommand
from phobos.models.commands import ApplicationCommandPermissions
from phobos.models.commands import ApplicationCommandPermissionType
from phobos.models.commands import CommandChoice
from phobos.models.commands import CommandOption
from phobos.models.commands import CommandType
from phobos.models.commands import EntryPointCommandHandlerType
from phobos.models.commands import GuildApplicationCommandPermissions
from phobos.models.commands import InteractionContextType
from phobos.models.commands import InteractionType
from phobos.models.commands import OptionType
from phobos.models.components import ActionRow
from phobos.models.components import Button
from phobos.models.components import ButtonStyle
from phobos.models.components import Collapsible
from phobos.models.components import CollapsibleItem
from phobos.models.components import Component
from phobos.models.components import ComponentType
from phobos.models.components import Container
from phobos.models.components import ContentScanMetadata
from phobos.models.components import ContentScanMetadataFlags
from phobos.models.components import File
from phobos.models.components import KnownComponent
from phobos.models.components import Media
from phobos.models.components import MediaFlags
from phobos.models.components import MediaGallery
from phobos.models.components import MediaGalleryItem
from phobos.models.components import Section
from phobos.models.components import Separator
from phobos.models.components import SeparatorSpacing
from phobos.models.components import TextDisplay
from phobos.models.components import Thumbnail
from phobos.models.components import ThumbnailSize
from phobos.models.components import UnknownComponent
from phobos.models.connections import ApplicationRoleConnection
from phobos.models.connections import ApplicationRoleConnectionMetadata
from phobos.models.connections import ApplicationRoleConnectionMetadataType
from phobos.models.connections import Connection
from phobos.models.connections import ConnectionService
from phobos.models.connections import ConnectionVisibility
from phobos.models.embeds import Embed
from phobos.models.embeds import EmbedAudio
from phobos.models.embeds import EmbedAuthor
from phobos.models.embeds import EmbedField
from phobos.models.embeds import EmbedFlags
from phobos.models.embeds import EmbedFooter
from phobos.models.embeds import EmbedImage
from phobos.models.embeds import EmbedMediaFlags
from phobos.models.embeds import EmbedProvider
from phobos.models.embeds import EmbedType
from phobos.models.embeds import EmbedVideo
from phobos.models.embeds import PollResultEmbed
from phobos.models.emojis import Emoji
from phobos.models.emojis import PartialEmoji
from phobos.models.enums import OpenEnum
from phobos.models.enums import OpenTextEnum
from phobos.models.features import GuildFeature
from phobos.models.forms import Checkbox
from phobos.models.forms import CheckboxGroup
from phobos.models.forms import CheckboxGroupOption
from phobos.models.forms import ColorPicker
from phobos.models.forms import FileUpload
from phobos.models.forms import Label
from phobos.models.forms import RadioGroup
from phobos.models.forms import RadioGroupOption
from phobos.models.forms import TextInput
from phobos.models.forms import TextInputStyle
from phobos.models.guilds import DefaultMessageNotificationLevel
from phobos.models.guilds import ExplicitContentFilterLevel
from phobos.models.guilds import Guild
from phobos.models.guilds import GuildAgeRestrictionLevel
from phobos.models.guilds import GuildMFALevel
from phobos.models.guilds import GuildPremiumTier
from phobos.models.guilds import GuildPreview
from phobos.models.guilds import IncidentsData
from phobos.models.guilds import SystemChannelFlags
from phobos.models.guilds import VanityURL
from phobos.models.guilds import VanityURLError
from phobos.models.guilds import VerificationLevel
from phobos.models.identities import ApplicationIdentities
from phobos.models.identities import ApplicationIdentity
from phobos.models.identities import ApplicationIdentityProfile
from phobos.models.identities import DynamicGameProfileField
from phobos.models.identities import DynamicGameProfileFieldType
from phobos.models.identities import GameProfileData
from phobos.models.identities import GameProfileMedia
from phobos.models.identities import PrimaryGameProfileData
from phobos.models.images import with_size
from phobos.models.integrations import Integration
from phobos.models.integrations import IntegrationAccount
from phobos.models.integrations import IntegrationExpireBehavior
from phobos.models.integrations import IntegrationType
from phobos.models.interactions import CommandInput
from phobos.models.interactions import FormPart
from phobos.models.interactions import InteractionCallback
from phobos.models.interactions import InteractionCallbackActivityInstance
from phobos.models.interactions import InteractionCallbackResource
from phobos.models.interactions import InteractionCallbackResponse
from phobos.models.interactions import InteractionCallbackType
from phobos.models.interactions import InteractionData
from phobos.models.invites import GuildInviteFlags
from phobos.models.invites import Invite
from phobos.models.invites import InviteStageInstance
from phobos.models.invites import InviteTargetType
from phobos.models.invites import InviteTargetUsersJob
from phobos.models.invites import InviteTargetUsersJobStatus
from phobos.models.invites import InviteType
from phobos.models.join_requests import GuildJoinRequest
from phobos.models.join_requests import GuildJoinRequestApplicationStatus
from phobos.models.join_requests import GuildJoinRequestList
from phobos.models.join_requests import GuildMemberVerificationFormField
from phobos.models.join_requests import GuildMemberVerificationFormFieldType
from phobos.models.lobbies import GameDirectMessage
from phobos.models.lobbies import Lobby
from phobos.models.lobbies import LobbyInvite
from phobos.models.lobbies import LobbyMember
from phobos.models.lobbies import LobbyMemberFlags
from phobos.models.lobbies import LobbyMessage
from phobos.models.locales import Locale
from phobos.models.members import GuildMemberFlags
from phobos.models.members import Member
from phobos.models.menus import ChannelSelect
from phobos.models.menus import MentionableSelect
from phobos.models.menus import MenuActionItem
from phobos.models.menus import MenuActionItemStyle
from phobos.models.menus import OverflowMenu
from phobos.models.menus import OverflowMenuGroup
from phobos.models.menus import RoleSelect
from phobos.models.menus import SelectDefaultValue
from phobos.models.menus import SelectDefaultValueType
from phobos.models.menus import SelectMenu
from phobos.models.menus import SelectOption
from phobos.models.menus import StringSelect
from phobos.models.menus import UserSelect
from phobos.models.message_details import BaseThemeType
from phobos.models.message_details import ChannelMention
from phobos.models.message_details import GuildProductPurchase
from phobos.models.message_details import MentionedUser
from phobos.models.message_details import MessageActivity
from phobos.models.message_details import MessageActivityType
from phobos.models.message_details import MessageCall
from phobos.models.message_details import MessageInteraction
from phobos.models.message_details import MessageInteractionMetadata
from phobos.models.message_details import MessageLobbyMember
from phobos.models.message_details import MessageReference
from phobos.models.message_details import MessageReferenceType
from phobos.models.message_details import PurchaseNotification
from phobos.models.message_details import PurchaseType
from phobos.models.message_details import RoleSubscriptionData
from phobos.models.message_details import SharedClientTheme
from phobos.models.message_search import MessageSearchResults
from phobos.models.message_search import SearchAuthorType
from phobos.models.message_search import SearchEmbedType
from phobos.models.message_search import SearchHasType
from phobos.models.message_search import SearchIndexNotReady
from phobos.models.message_search import SearchMessage
from phobos.models.message_search import SearchSortMode
from phobos.models.message_types import MessageFlags
from phobos.models.message_types import MessageType
from phobos.models.messages import ForwardedMessage
from phobos.models.messages import Message
from phobos.models.messages import MessageSnapshot
from phobos.models.messages import Resolved
from phobos.models.monetization import SKU
from phobos.models.monetization import Entitlement
from phobos.models.monetization import EntitlementFulfillmentStatus
from phobos.models.monetization import EntitlementOwnerType
from phobos.models.monetization import EntitlementType
from phobos.models.monetization import SKUFlags
from phobos.models.monetization import SKUType
from phobos.models.monetization import Subscription
from phobos.models.monetization import SubscriptionStatus
from phobos.models.onboarding import GuildHomeSettings
from phobos.models.onboarding import GuildOnboarding
from phobos.models.onboarding import HomeResourceChannel
from phobos.models.onboarding import HomeWelcomeMessage
from phobos.models.onboarding import NewMemberAction
from phobos.models.onboarding import NewMemberActionType
from phobos.models.onboarding import OnboardingMode
from phobos.models.onboarding import OnboardingPrompt
from phobos.models.onboarding import OnboardingPromptOption
from phobos.models.onboarding import OnboardingPromptType
from phobos.models.onboarding import WelcomeScreen
from phobos.models.onboarding import WelcomeScreenChannel
from phobos.models.pins import ChannelPins
from phobos.models.pins import MessagePin
from phobos.models.polls import Poll
from phobos.models.polls import PollAnswer
from phobos.models.polls import PollAnswerCount
from phobos.models.polls import PollAnswerVoters
from phobos.models.polls import PollLayoutType
from phobos.models.polls import PollMedia
from phobos.models.polls import PollResults
from phobos.models.presences import Activity
from phobos.models.presences import ActivityAssets
from phobos.models.presences import ActivityFlags
from phobos.models.presences import ActivityParty
from phobos.models.presences import ActivitySecrets
from phobos.models.presences import ActivityTimestamps
from phobos.models.presences import ActivityType
from phobos.models.presences import ClientStatus
from phobos.models.presences import Presence
from phobos.models.presences import Status
from phobos.models.presences import StatusDisplayType
from phobos.models.reactions import Reaction
from phobos.models.reactions import ReactionCountDetails
from phobos.models.reactions import ReactionType
from phobos.models.roles import Role
from phobos.models.roles import RoleColors
from phobos.models.roles import RoleFlags
from phobos.models.roles import RoleTags
from phobos.models.schedules import GuildScheduledEvent
from phobos.models.schedules import GuildScheduledEventEntityMetadata
from phobos.models.schedules import GuildScheduledEventEntityType
from phobos.models.schedules import GuildScheduledEventException
from phobos.models.schedules import GuildScheduledEventPrivacyLevel
from phobos.models.schedules import GuildScheduledEventStatus
from phobos.models.schedules import GuildScheduledEventUser
from phobos.models.schedules import GuildScheduledEventUserCount
from phobos.models.schedules import GuildScheduledEventUserResponse
from phobos.models.schedules import RecurrenceRule
from phobos.models.schedules import RecurrenceRuleFrequency
from phobos.models.schedules import RecurrenceRuleMonth
from phobos.models.schedules import RecurrenceRuleWeekday
from phobos.models.schedules import RecurrenceRuleWeekdayOfMonth
from phobos.models.scopes import OAuth2Scope
from phobos.models.secrets import Secret
from phobos.models.sessions import GatewayInformation
from phobos.models.sessions import SessionStartLimit
from phobos.models.snowflakes import Snowflake
from phobos.models.sounds import SoundboardSound
from phobos.models.stages import StageInstance
from phobos.models.stages import StageInstancePrivacyLevel
from phobos.models.stickers import Sticker
from phobos.models.stickers import StickerFormatType
from phobos.models.stickers import StickerItem
from phobos.models.stickers import StickerPack
from phobos.models.stickers import StickerType
from phobos.models.teams import Team
from phobos.models.teams import TeamMember
from phobos.models.teams import TeamMemberRole
from phobos.models.teams import TeamMembershipState
from phobos.models.templates import GuildTemplate
from phobos.models.templates import GuildTemplateChannel
from phobos.models.templates import GuildTemplateChannelTag
from phobos.models.templates import GuildTemplateSnapshot
from phobos.models.thread_lists import CreatedThread
from phobos.models.thread_lists import ThreadList
from phobos.models.thread_lists import ThreadSearch
from phobos.models.threads import ThreadAutoArchiveDuration
from phobos.models.threads import ThreadMember
from phobos.models.threads import ThreadMetadata
from phobos.models.unique import Unique
from phobos.models.users import AvatarDecorationData
from phobos.models.users import Collectibles
from phobos.models.users import Nameplate
from phobos.models.users import NameplatePalette
from phobos.models.users import OpenIDUserInformation
from phobos.models.users import PremiumType
from phobos.models.users import User
from phobos.models.users import UserFlags
from phobos.models.users import UserPrimaryGuild
from phobos.models.voice import VoiceRegion
from phobos.models.voice import VoiceState
from phobos.models.webhooks import Webhook
from phobos.models.webhooks import WebhookType
from phobos.models.widgets import GuildWidget
from phobos.models.widgets import GuildWidgetChannel
from phobos.models.widgets import GuildWidgetMember
from phobos.models.widgets import GuildWidgetSettings
from phobos.models.widgets import GuildWidgetStyle

__all__ = [
    "SKU",
    "AccessToken",
    "ActionRow",
    "Activity",
    "ActivityAssets",
    "ActivityAttachment",
    "ActivityFlags",
    "ActivityInstance",
    "ActivityLocation",
    "ActivityLocationKind",
    "ActivityParty",
    "ActivitySecrets",
    "ActivityTimestamps",
    "ActivityType",
    "Application",
    "ApplicationCommand",
    "ApplicationCommandPermissionType",
    "ApplicationCommandPermissions",
    "ApplicationEventWebhookStatus",
    "ApplicationExplicitContentFilter",
    "ApplicationFlags",
    "ApplicationIdentities",
    "ApplicationIdentity",
    "ApplicationIdentityProfile",
    "ApplicationIntegrationType",
    "ApplicationIntegrationTypeConfiguration",
    "ApplicationRoleConnection",
    "ApplicationRoleConnectionMetadata",
    "ApplicationRoleConnectionMetadataType",
    "ApplicationType",
    "Attachment",
    "AttachmentFlags",
    "AuditLog",
    "AuditLogChange",
    "AuditLogEntry",
    "AuditLogEntryInformation",
    "AuditLogEvent",
    "AuditLogTarget",
    "AuthorizationInformation",
    "AutoModerationAction",
    "AutoModerationActionMetadata",
    "AutoModerationActionType",
    "AutoModerationEventType",
    "AutoModerationKeywordPresetType",
    "AutoModerationRule",
    "AutoModerationTriggerMetadata",
    "AutoModerationTriggerType",
    "AvatarDecorationData",
    "Ban",
    "BaseThemeType",
    "BulkBan",
    "Button",
    "ButtonStyle",
    "Channel",
    "ChannelFlags",
    "ChannelMention",
    "ChannelPins",
    "ChannelSelect",
    "ChannelType",
    "Checkbox",
    "CheckboxGroup",
    "CheckboxGroupOption",
    "ClientStatus",
    "Collapsible",
    "CollapsibleItem",
    "Collectibles",
    "ColorPicker",
    "CommandChoice",
    "CommandInput",
    "CommandOption",
    "CommandType",
    "Component",
    "ComponentType",
    "ComputedPermissions",
    "Connection",
    "ConnectionService",
    "ConnectionVisibility",
    "Container",
    "ContentScanMetadata",
    "ContentScanMetadataFlags",
    "CreatedThread",
    "Custom",
    "DefaultMessageNotificationLevel",
    "DefaultReaction",
    "DynamicGameProfileField",
    "DynamicGameProfileFieldType",
    "Embed",
    "EmbedAudio",
    "EmbedAuthor",
    "EmbedField",
    "EmbedFlags",
    "EmbedFooter",
    "EmbedImage",
    "EmbedMediaFlags",
    "EmbedProvider",
    "EmbedType",
    "EmbedVideo",
    "Emoji",
    "Entitlement",
    "EntitlementFulfillmentStatus",
    "EntitlementOwnerType",
    "EntitlementType",
    "EntryPointCommandHandlerType",
    "ExplicitContentFilterLevel",
    "File",
    "FileUpload",
    "FollowedChannel",
    "FormPart",
    "ForumLayoutType",
    "ForumSortOrderType",
    "ForumTag",
    "ForwardedMessage",
    "GameDirectMessage",
    "GameProfileData",
    "GameProfileMedia",
    "GatewayInformation",
    "Guild",
    "GuildAgeRestrictionLevel",
    "GuildApplicationCommandPermissions",
    "GuildFeature",
    "GuildHomeSettings",
    "GuildInviteFlags",
    "GuildJoinRequest",
    "GuildJoinRequestApplicationStatus",
    "GuildJoinRequestList",
    "GuildMFALevel",
    "GuildMemberFlags",
    "GuildMemberVerificationFormField",
    "GuildMemberVerificationFormFieldType",
    "GuildOnboarding",
    "GuildPremiumTier",
    "GuildPreview",
    "GuildProductPurchase",
    "GuildPrune",
    "GuildScheduledEvent",
    "GuildScheduledEventEntityMetadata",
    "GuildScheduledEventEntityType",
    "GuildScheduledEventException",
    "GuildScheduledEventPrivacyLevel",
    "GuildScheduledEventStatus",
    "GuildScheduledEventUser",
    "GuildScheduledEventUserCount",
    "GuildScheduledEventUserResponse",
    "GuildTemplate",
    "GuildTemplateChannel",
    "GuildTemplateChannelTag",
    "GuildTemplateSnapshot",
    "GuildWidget",
    "GuildWidgetChannel",
    "GuildWidgetMember",
    "GuildWidgetSettings",
    "GuildWidgetStyle",
    "HomeResourceChannel",
    "HomeWelcomeMessage",
    "IncidentsData",
    "InstallParameters",
    "Integration",
    "IntegrationAccount",
    "IntegrationExpireBehavior",
    "IntegrationType",
    "InteractionCallback",
    "InteractionCallbackActivityInstance",
    "InteractionCallbackResource",
    "InteractionCallbackResponse",
    "InteractionCallbackType",
    "InteractionContextType",
    "InteractionData",
    "InteractionType",
    "Invite",
    "InviteStageInstance",
    "InviteTargetType",
    "InviteTargetUsersJob",
    "InviteTargetUsersJobStatus",
    "InviteType",
    "KnownComponent",
    "Label",
    "Lobby",
    "LobbyInvite",
    "LobbyMember",
    "LobbyMemberFlags",
    "LobbyMessage",
    "Locale",
    "Media",
    "MediaFlags",
    "MediaGallery",
    "MediaGalleryItem",
    "Member",
    "MentionableSelect",
    "MentionedUser",
    "MenuActionItem",
    "MenuActionItemStyle",
    "Message",
    "MessageActivity",
    "MessageActivityType",
    "MessageCall",
    "MessageFlags",
    "MessageInteraction",
    "MessageInteractionMetadata",
    "MessageLobbyMember",
    "MessagePin",
    "MessageReference",
    "MessageReferenceType",
    "MessageSearchResults",
    "MessageSnapshot",
    "MessageType",
    "Model",
    "Nameplate",
    "NameplatePalette",
    "NewMemberAction",
    "NewMemberActionType",
    "OAuth2Key",
    "OAuth2Keys",
    "OAuth2Scope",
    "OnboardingMode",
    "OnboardingPrompt",
    "OnboardingPromptOption",
    "OnboardingPromptType",
    "OpenEnum",
    "OpenIDUserInformation",
    "OpenTextEnum",
    "OptionType",
    "OverflowMenu",
    "OverflowMenuGroup",
    "PartialEmoji",
    "PermissionOverwrite",
    "PermissionOverwriteType",
    "Poll",
    "PollAnswer",
    "PollAnswerCount",
    "PollAnswerVoters",
    "PollLayoutType",
    "PollMedia",
    "PollResultEmbed",
    "PollResults",
    "PremiumType",
    "Presence",
    "PrimaryGameProfileData",
    "PurchaseNotification",
    "PurchaseType",
    "RadioGroup",
    "RadioGroupOption",
    "Reaction",
    "ReactionCountDetails",
    "ReactionType",
    "RecurrenceRule",
    "RecurrenceRuleFrequency",
    "RecurrenceRuleMonth",
    "RecurrenceRuleWeekday",
    "RecurrenceRuleWeekdayOfMonth",
    "Resolved",
    "Role",
    "RoleColors",
    "RoleFlags",
    "RoleSelect",
    "RoleSubscriptionData",
    "RoleTags",
    "SKUFlags",
    "SKUType",
    "SearchAuthorType",
    "SearchEmbedType",
    "SearchHasType",
    "SearchIndexNotReady",
    "SearchMessage",
    "SearchSortMode",
    "Secret",
    "Section",
    "SelectDefaultValue",
    "SelectDefaultValueType",
    "SelectMenu",
    "SelectOption",
    "Separator",
    "SeparatorSpacing",
    "SessionStartLimit",
    "SharedClientTheme",
    "Snowflake",
    "SoundboardSound",
    "StageInstance",
    "StageInstancePrivacyLevel",
    "Status",
    "StatusDisplayType",
    "Sticker",
    "StickerFormatType",
    "StickerItem",
    "StickerPack",
    "StickerType",
    "StringSelect",
    "Subscription",
    "SubscriptionStatus",
    "SystemChannelFlags",
    "Team",
    "TeamMember",
    "TeamMemberRole",
    "TeamMembershipState",
    "TextDisplay",
    "TextInput",
    "TextInputStyle",
    "ThreadAutoArchiveDuration",
    "ThreadList",
    "ThreadMember",
    "ThreadMetadata",
    "ThreadSearch",
    "ThreadSearchTagSetting",
    "Thumbnail",
    "ThumbnailSize",
    "Unique",
    "UnknownComponent",
    "User",
    "UserFlags",
    "UserPrimaryGuild",
    "UserSelect",
    "VanityURL",
    "VanityURLError",
    "VerificationLevel",
    "VideoQualityMode",
    "VoiceRegion",
    "VoiceState",
    "Webhook",
    "WebhookEventType",
    "WebhookType",
    "WelcomeScreen",
    "WelcomeScreenChannel",
    "convert",
    "decode",
    "encode",
    "with_size",
]
