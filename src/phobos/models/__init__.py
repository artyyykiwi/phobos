"""Discord's objects as typed data that nobody can change."""

from phobos.models.applications.activity_instances import ActivityAttachment
from phobos.models.applications.activity_instances import ActivityInstance
from phobos.models.applications.activity_instances import ActivityLocation
from phobos.models.applications.activity_instances import ActivityLocationKind
from phobos.models.applications.applications import Application
from phobos.models.applications.applications import (
    ApplicationEventWebhookStatus,
)
from phobos.models.applications.applications import (
    ApplicationExplicitContentFilter,
)
from phobos.models.applications.applications import ApplicationFlags
from phobos.models.applications.applications import ApplicationIntegrationType
from phobos.models.applications.applications import (
    ApplicationIntegrationTypeConfiguration,
)
from phobos.models.applications.applications import ApplicationType
from phobos.models.applications.applications import InstallParameters
from phobos.models.applications.applications import WebhookEventType
from phobos.models.applications.authorizations import AccessToken
from phobos.models.applications.authorizations import AuthorizationInformation
from phobos.models.applications.authorizations import OAuth2Key
from phobos.models.applications.authorizations import OAuth2Keys
from phobos.models.applications.commands import ApplicationCommand
from phobos.models.applications.commands import ApplicationCommandPermissions
from phobos.models.applications.commands import (
    ApplicationCommandPermissionType,
)
from phobos.models.applications.commands import CommandChoice
from phobos.models.applications.commands import CommandOption
from phobos.models.applications.commands import CommandType
from phobos.models.applications.commands import EntryPointCommandHandlerType
from phobos.models.applications.commands import (
    GuildApplicationCommandPermissions,
)
from phobos.models.applications.commands import InteractionContextType
from phobos.models.applications.commands import InteractionType
from phobos.models.applications.commands import OptionType
from phobos.models.applications.interactions import CommandInput
from phobos.models.applications.interactions import FormPart
from phobos.models.applications.interactions import InteractionCallback
from phobos.models.applications.interactions import (
    InteractionCallbackActivityInstance,
)
from phobos.models.applications.interactions import InteractionCallbackResource
from phobos.models.applications.interactions import InteractionCallbackResponse
from phobos.models.applications.interactions import InteractionCallbackType
from phobos.models.applications.interactions import InteractionData
from phobos.models.applications.monetization import SKU
from phobos.models.applications.monetization import Entitlement
from phobos.models.applications.monetization import (
    EntitlementFulfillmentStatus,
)
from phobos.models.applications.monetization import EntitlementOwnerType
from phobos.models.applications.monetization import EntitlementType
from phobos.models.applications.monetization import SKUFlags
from phobos.models.applications.monetization import SKUType
from phobos.models.applications.monetization import Subscription
from phobos.models.applications.monetization import SubscriptionStatus
from phobos.models.applications.scopes import OAuth2Scope
from phobos.models.applications.sessions import GatewayInformation
from phobos.models.applications.sessions import RateLimitMetadata
from phobos.models.applications.sessions import SessionStartLimit
from phobos.models.applications.teams import Team
from phobos.models.applications.teams import TeamMember
from phobos.models.applications.teams import TeamMemberRole
from phobos.models.applications.teams import TeamMembershipState
from phobos.models.basics.base import Custom
from phobos.models.basics.base import Model
from phobos.models.basics.base import connect
from phobos.models.basics.base import convert
from phobos.models.basics.base import decode
from phobos.models.basics.base import encode
from phobos.models.basics.connected import Connected
from phobos.models.basics.connected import copy_as
from phobos.models.basics.connected import replace
from phobos.models.basics.enums import OpenEnum
from phobos.models.basics.enums import OpenTextEnum
from phobos.models.basics.finding import find
from phobos.models.basics.fitting import find_misfit
from phobos.models.basics.images import with_size
from phobos.models.basics.locales import Locale
from phobos.models.basics.secrets import Secret
from phobos.models.basics.snowflakes import Snowflake
from phobos.models.basics.snowflakes import check_id
from phobos.models.basics.unique import Unique
from phobos.models.calls.calls import ModelCalls
from phobos.models.channels.channels import Channel
from phobos.models.channels.channels import ChannelFlags
from phobos.models.channels.channels import ChannelType
from phobos.models.channels.channels import ComputedPermissions
from phobos.models.channels.channels import DefaultReaction
from phobos.models.channels.channels import FollowedChannel
from phobos.models.channels.channels import ForumLayoutType
from phobos.models.channels.channels import ForumSortOrderType
from phobos.models.channels.channels import ForumTag
from phobos.models.channels.channels import ThreadSearchTagSetting
from phobos.models.channels.channels import VideoQualityMode
from phobos.models.channels.overwrites import PermissionOverwrite
from phobos.models.channels.overwrites import PermissionOverwriteType
from phobos.models.channels.stages import StageInstance
from phobos.models.channels.stages import StageInstancePrivacyLevel
from phobos.models.channels.thread_lists import CreatedThread
from phobos.models.channels.thread_lists import ThreadList
from phobos.models.channels.thread_lists import ThreadSearch
from phobos.models.channels.threads import ThreadAutoArchiveDuration
from phobos.models.channels.threads import ThreadMember
from phobos.models.channels.threads import ThreadMetadata
from phobos.models.channels.voice import AnimationType
from phobos.models.channels.voice import VoiceChannelInfo
from phobos.models.channels.voice import VoiceRegion
from phobos.models.channels.voice import VoiceState
from phobos.models.channels.webhooks import Webhook
from phobos.models.channels.webhooks import WebhookType
from phobos.models.components.components import ActionRow
from phobos.models.components.components import Button
from phobos.models.components.components import ButtonStyle
from phobos.models.components.components import Collapsible
from phobos.models.components.components import CollapsibleItem
from phobos.models.components.components import Component
from phobos.models.components.components import ComponentType
from phobos.models.components.components import Container
from phobos.models.components.components import ContentScanMetadata
from phobos.models.components.components import ContentScanMetadataFlags
from phobos.models.components.components import File
from phobos.models.components.components import KnownComponent
from phobos.models.components.components import Media
from phobos.models.components.components import MediaFlags
from phobos.models.components.components import MediaGallery
from phobos.models.components.components import MediaGalleryItem
from phobos.models.components.components import Section
from phobos.models.components.components import Separator
from phobos.models.components.components import SeparatorSpacing
from phobos.models.components.components import TextDisplay
from phobos.models.components.components import Thumbnail
from phobos.models.components.components import ThumbnailSize
from phobos.models.components.components import UnknownComponent
from phobos.models.components.forms import Checkbox
from phobos.models.components.forms import CheckboxGroup
from phobos.models.components.forms import CheckboxGroupOption
from phobos.models.components.forms import ColorPicker
from phobos.models.components.forms import FileUpload
from phobos.models.components.forms import Label
from phobos.models.components.forms import RadioGroup
from phobos.models.components.forms import RadioGroupOption
from phobos.models.components.forms import TextInput
from phobos.models.components.forms import TextInputStyle
from phobos.models.components.menus import ChannelSelect
from phobos.models.components.menus import MentionableSelect
from phobos.models.components.menus import MenuActionItem
from phobos.models.components.menus import MenuActionItemStyle
from phobos.models.components.menus import OverflowMenu
from phobos.models.components.menus import OverflowMenuGroup
from phobos.models.components.menus import RoleSelect
from phobos.models.components.menus import SelectDefaultValue
from phobos.models.components.menus import SelectDefaultValueType
from phobos.models.components.menus import SelectMenu
from phobos.models.components.menus import SelectOption
from phobos.models.components.menus import StringSelect
from phobos.models.components.menus import UserSelect
from phobos.models.expressions.emojis import Emoji
from phobos.models.expressions.emojis import PartialEmoji
from phobos.models.expressions.sounds import SoundboardSound
from phobos.models.expressions.stickers import Sticker
from phobos.models.expressions.stickers import StickerFormatType
from phobos.models.expressions.stickers import StickerItem
from phobos.models.expressions.stickers import StickerPack
from phobos.models.expressions.stickers import StickerType
from phobos.models.games.identities import ApplicationIdentities
from phobos.models.games.identities import ApplicationIdentity
from phobos.models.games.identities import ApplicationIdentityProfile
from phobos.models.games.identities import DynamicGameProfileField
from phobos.models.games.identities import DynamicGameProfileFieldType
from phobos.models.games.identities import GameProfileData
from phobos.models.games.identities import GameProfileMedia
from phobos.models.games.identities import PrimaryGameProfileData
from phobos.models.games.lobbies import GameDirectMessage
from phobos.models.games.lobbies import Lobby
from phobos.models.games.lobbies import LobbyInvite
from phobos.models.games.lobbies import LobbyMember
from phobos.models.games.lobbies import LobbyMemberFlags
from phobos.models.games.lobbies import LobbyMessage
from phobos.models.guilds.features import GuildFeature
from phobos.models.guilds.guilds import DefaultMessageNotificationLevel
from phobos.models.guilds.guilds import ExplicitContentFilterLevel
from phobos.models.guilds.guilds import Guild
from phobos.models.guilds.guilds import GuildAgeRestrictionLevel
from phobos.models.guilds.guilds import GuildMFALevel
from phobos.models.guilds.guilds import GuildPremiumTier
from phobos.models.guilds.guilds import GuildPreview
from phobos.models.guilds.guilds import IncidentsData
from phobos.models.guilds.guilds import SystemChannelFlags
from phobos.models.guilds.guilds import VanityURL
from phobos.models.guilds.guilds import VanityURLError
from phobos.models.guilds.guilds import VerificationLevel
from phobos.models.guilds.integrations import Integration
from phobos.models.guilds.integrations import IntegrationAccount
from phobos.models.guilds.integrations import IntegrationExpireBehavior
from phobos.models.guilds.integrations import IntegrationType
from phobos.models.guilds.invites import GuildInviteFlags
from phobos.models.guilds.invites import Invite
from phobos.models.guilds.invites import InviteStageInstance
from phobos.models.guilds.invites import InviteTargetType
from phobos.models.guilds.invites import InviteTargetUsersJob
from phobos.models.guilds.invites import InviteTargetUsersJobStatus
from phobos.models.guilds.invites import InviteType
from phobos.models.guilds.join_requests import GuildJoinRequest
from phobos.models.guilds.join_requests import (
    GuildJoinRequestApplicationStatus,
)
from phobos.models.guilds.join_requests import GuildJoinRequestList
from phobos.models.guilds.join_requests import GuildMemberVerificationFormField
from phobos.models.guilds.join_requests import (
    GuildMemberVerificationFormFieldType,
)
from phobos.models.guilds.members import GuildMemberFlags
from phobos.models.guilds.members import Member
from phobos.models.guilds.onboarding import GuildHomeSettings
from phobos.models.guilds.onboarding import GuildOnboarding
from phobos.models.guilds.onboarding import HomeResourceChannel
from phobos.models.guilds.onboarding import HomeWelcomeMessage
from phobos.models.guilds.onboarding import NewMemberAction
from phobos.models.guilds.onboarding import NewMemberActionType
from phobos.models.guilds.onboarding import OnboardingMode
from phobos.models.guilds.onboarding import OnboardingPrompt
from phobos.models.guilds.onboarding import OnboardingPromptOption
from phobos.models.guilds.onboarding import OnboardingPromptType
from phobos.models.guilds.onboarding import WelcomeScreen
from phobos.models.guilds.onboarding import WelcomeScreenChannel
from phobos.models.guilds.roles import Role
from phobos.models.guilds.roles import RoleColors
from phobos.models.guilds.roles import RoleFlags
from phobos.models.guilds.roles import RoleTags
from phobos.models.guilds.schedules import GuildScheduledEvent
from phobos.models.guilds.schedules import GuildScheduledEventEntityMetadata
from phobos.models.guilds.schedules import GuildScheduledEventEntityType
from phobos.models.guilds.schedules import GuildScheduledEventException
from phobos.models.guilds.schedules import GuildScheduledEventPrivacyLevel
from phobos.models.guilds.schedules import GuildScheduledEventStatus
from phobos.models.guilds.schedules import GuildScheduledEventUser
from phobos.models.guilds.schedules import GuildScheduledEventUserCount
from phobos.models.guilds.schedules import GuildScheduledEventUserResponse
from phobos.models.guilds.schedules import RecurrenceRule
from phobos.models.guilds.schedules import RecurrenceRuleFrequency
from phobos.models.guilds.schedules import RecurrenceRuleMonth
from phobos.models.guilds.schedules import RecurrenceRuleWeekday
from phobos.models.guilds.schedules import RecurrenceRuleWeekdayOfMonth
from phobos.models.guilds.templates import GuildTemplate
from phobos.models.guilds.templates import GuildTemplateChannel
from phobos.models.guilds.templates import GuildTemplateChannelTag
from phobos.models.guilds.templates import GuildTemplateSnapshot
from phobos.models.guilds.widgets import GuildWidget
from phobos.models.guilds.widgets import GuildWidgetChannel
from phobos.models.guilds.widgets import GuildWidgetMember
from phobos.models.guilds.widgets import GuildWidgetSettings
from phobos.models.guilds.widgets import GuildWidgetStyle
from phobos.models.messages.attachments import Attachment
from phobos.models.messages.attachments import AttachmentFlags
from phobos.models.messages.embeds import Embed
from phobos.models.messages.embeds import EmbedAudio
from phobos.models.messages.embeds import EmbedAuthor
from phobos.models.messages.embeds import EmbedField
from phobos.models.messages.embeds import EmbedFlags
from phobos.models.messages.embeds import EmbedFooter
from phobos.models.messages.embeds import EmbedImage
from phobos.models.messages.embeds import EmbedMediaFlags
from phobos.models.messages.embeds import EmbedProvider
from phobos.models.messages.embeds import EmbedType
from phobos.models.messages.embeds import EmbedVideo
from phobos.models.messages.embeds import PollResultEmbed
from phobos.models.messages.message_details import BaseThemeType
from phobos.models.messages.message_details import ChannelMention
from phobos.models.messages.message_details import GuildProductPurchase
from phobos.models.messages.message_details import MentionedUser
from phobos.models.messages.message_details import MessageActivity
from phobos.models.messages.message_details import MessageActivityType
from phobos.models.messages.message_details import MessageCall
from phobos.models.messages.message_details import MessageInteraction
from phobos.models.messages.message_details import MessageInteractionMetadata
from phobos.models.messages.message_details import MessageLobbyMember
from phobos.models.messages.message_details import MessageReference
from phobos.models.messages.message_details import MessageReferenceType
from phobos.models.messages.message_details import PurchaseNotification
from phobos.models.messages.message_details import PurchaseType
from phobos.models.messages.message_details import RoleSubscriptionData
from phobos.models.messages.message_details import SharedClientTheme
from phobos.models.messages.message_search import MessageSearchResults
from phobos.models.messages.message_search import SearchAuthorType
from phobos.models.messages.message_search import SearchEmbedType
from phobos.models.messages.message_search import SearchHasType
from phobos.models.messages.message_search import SearchIndexNotReady
from phobos.models.messages.message_search import SearchMessage
from phobos.models.messages.message_search import SearchSortMode
from phobos.models.messages.message_types import MessageFlags
from phobos.models.messages.message_types import MessageType
from phobos.models.messages.messages import ForwardedMessage
from phobos.models.messages.messages import Message
from phobos.models.messages.messages import MessageSnapshot
from phobos.models.messages.messages import Resolved
from phobos.models.messages.pins import ChannelPins
from phobos.models.messages.pins import MessagePin
from phobos.models.messages.polls import Poll
from phobos.models.messages.polls import PollAnswer
from phobos.models.messages.polls import PollAnswerCount
from phobos.models.messages.polls import PollAnswerVoters
from phobos.models.messages.polls import PollLayoutType
from phobos.models.messages.polls import PollMedia
from phobos.models.messages.polls import PollResults
from phobos.models.messages.reactions import Reaction
from phobos.models.messages.reactions import ReactionCountDetails
from phobos.models.messages.reactions import ReactionType
from phobos.models.moderation.audit_logs import AuditLog
from phobos.models.moderation.audit_logs import AuditLogChange
from phobos.models.moderation.audit_logs import AuditLogEntry
from phobos.models.moderation.audit_logs import AuditLogEntryInformation
from phobos.models.moderation.audit_logs import AuditLogEvent
from phobos.models.moderation.audit_logs import AuditLogTarget
from phobos.models.moderation.auto_moderation import AutoModerationAction
from phobos.models.moderation.auto_moderation import (
    AutoModerationActionMetadata,
)
from phobos.models.moderation.auto_moderation import AutoModerationActionType
from phobos.models.moderation.auto_moderation import AutoModerationEventType
from phobos.models.moderation.auto_moderation import (
    AutoModerationKeywordPresetType,
)
from phobos.models.moderation.auto_moderation import AutoModerationRule
from phobos.models.moderation.auto_moderation import (
    AutoModerationTriggerMetadata,
)
from phobos.models.moderation.auto_moderation import AutoModerationTriggerType
from phobos.models.moderation.bans import Ban
from phobos.models.moderation.bans import BulkBan
from phobos.models.moderation.bans import GuildPrune
from phobos.models.sending.drafts import Draft
from phobos.models.sending.drafts import DraftEmbed
from phobos.models.sending.drafts import DraftMentions
from phobos.models.sending.drafts import DraftPoll
from phobos.models.sending.drafts import MessageParts
from phobos.models.sending.drafts import Upload
from phobos.models.sending.inputs import ChannelPosition
from phobos.models.sending.inputs import LobbyMemberUpdate
from phobos.models.sending.inputs import Maybe
from phobos.models.sending.inputs import NewForumTag
from phobos.models.sending.inputs import RolePosition
from phobos.models.users.connections import ApplicationRoleConnection
from phobos.models.users.connections import ApplicationRoleConnectionMetadata
from phobos.models.users.connections import (
    ApplicationRoleConnectionMetadataType,
)
from phobos.models.users.connections import Connection
from phobos.models.users.connections import ConnectionService
from phobos.models.users.connections import ConnectionVisibility
from phobos.models.users.presences import Activity
from phobos.models.users.presences import ActivityAssets
from phobos.models.users.presences import ActivityFlags
from phobos.models.users.presences import ActivityParty
from phobos.models.users.presences import ActivitySecrets
from phobos.models.users.presences import ActivityTimestamps
from phobos.models.users.presences import ActivityType
from phobos.models.users.presences import ClientStatus
from phobos.models.users.presences import Presence
from phobos.models.users.presences import Status
from phobos.models.users.presences import StatusDisplayType
from phobos.models.users.users import AvatarDecorationData
from phobos.models.users.users import Collectibles
from phobos.models.users.users import Nameplate
from phobos.models.users.users import NameplatePalette
from phobos.models.users.users import OpenIDUserInformation
from phobos.models.users.users import PremiumType
from phobos.models.users.users import User
from phobos.models.users.users import UserFlags
from phobos.models.users.users import UserPrimaryGuild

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
    "AnimationType",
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
    "ChannelPosition",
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
    "Connected",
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
    "Draft",
    "DraftEmbed",
    "DraftMentions",
    "DraftPoll",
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
    "LobbyMemberUpdate",
    "LobbyMessage",
    "Locale",
    "Maybe",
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
    "MessageParts",
    "MessagePin",
    "MessageReference",
    "MessageReferenceType",
    "MessageSearchResults",
    "MessageSnapshot",
    "MessageType",
    "Model",
    "ModelCalls",
    "Nameplate",
    "NameplatePalette",
    "NewForumTag",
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
    "RateLimitMetadata",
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
    "RolePosition",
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
    "Upload",
    "User",
    "UserFlags",
    "UserPrimaryGuild",
    "UserSelect",
    "VanityURL",
    "VanityURLError",
    "VerificationLevel",
    "VideoQualityMode",
    "VoiceChannelInfo",
    "VoiceRegion",
    "VoiceState",
    "Webhook",
    "WebhookEventType",
    "WebhookType",
    "WelcomeScreen",
    "WelcomeScreenChannel",
    "check_id",
    "connect",
    "convert",
    "copy_as",
    "decode",
    "encode",
    "find",
    "find_misfit",
    "replace",
    "with_size",
]
