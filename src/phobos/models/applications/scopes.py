"""What people allow an app to do for them, or with their data."""

from phobos.models.basics import enums


class OAuth2Scope(enums.OpenTextEnum):
    """One thing that an app asks someone to allow.

    Discord must approve an app before it can ask for some of these.
    """

    ACTIVITIES_INVITES_WRITE = "activities.invites.write"
    """Invite people to an activity. Needs approval."""

    ACTIVITIES_READ = "activities.read"
    """See what someone plays. Apps cannot get it at the moment."""

    ACTIVITIES_WRITE = "activities.write"
    """Set what someone plays. Apps cannot get it at the moment."""

    APPLICATION_IDENTITIES_WRITE = "application_identities.write"
    """Keep someone's game statistics. See `ApplicationIdentity`."""

    APPLICATIONS_BUILDS_READ = "applications.builds.read"
    APPLICATIONS_BUILDS_UPLOAD = "applications.builds.upload"
    """Needs approval."""

    APPLICATIONS_COMMANDS = "applications.commands"
    """Bring commands to a server or a person. `BOT` includes it."""

    APPLICATIONS_COMMANDS_PERMISSIONS_UPDATE = (
        "applications.commands.permissions.update"
    )
    """Decide who may use the commands in a server."""

    APPLICATIONS_COMMANDS_UPDATE = "applications.commands.update"
    """Change the app's own commands without the bot's token.

    Only the client credentials grant gives it.
    """

    APPLICATIONS_ENTITLEMENTS = "applications.entitlements"
    """See who owns what in the apps of this person."""

    APPLICATIONS_STORE_UPDATE = "applications.store.update"
    """Read and change what the apps of this person sell."""

    BOT = "bot"
    """Bring the bot into a server. `AccessToken.scope` never has it."""

    CONNECTIONS = "connections"
    """See the linked accounts, such as Twitch."""

    DM_CHANNELS_READ = "dm_channels.read"
    """See which DMs and groups someone has. Needs approval."""

    EMAIL = "email"
    """See the email address."""

    GDM_JOIN = "gdm.join"
    """Add someone to a group DM."""

    GUILDS = "guilds"
    """See in which servers someone is."""

    GUILDS_JOIN = "guilds.join"
    """Add someone to a server that the bot is in."""

    GUILDS_MEMBERS_READ = "guilds.members.read"
    """See the nickname and the roles of someone in their servers."""

    IDENTIFY = "identify"
    """See the name and the picture, but not the email address."""

    IDENTIFY_PREMIUM = "identify.premium"
    """See which Nitro someone has. Needs approval."""

    MESSAGES_READ = "messages.read"
    """Read messages through the Discord app on the same computer."""

    OPENID = "openid"
    """Sign in with OpenID Connect."""

    RELATIONSHIPS_READ = "relationships.read"
    """See friends, open requests and blocked people. Needs approval."""

    ROLE_CONNECTIONS_WRITE = "role_connections.write"
    """Tell Discord what linked roles need to know about someone.

    It works neither with the implicit grant nor with PKCE.
    """

    RPC = "rpc"
    """Control the Discord app on the same computer.

    Every scope that starts with `RPC` needs approval.
    """

    RPC_ACTIVITIES_WRITE = "rpc.activities.write"
    RPC_NOTIFICATIONS_READ = "rpc.notifications.read"
    RPC_SCREENSHARE_READ = "rpc.screenshare.read"
    RPC_SCREENSHARE_WRITE = "rpc.screenshare.write"
    RPC_VIDEO_READ = "rpc.video.read"
    RPC_VIDEO_WRITE = "rpc.video.write"
    RPC_VOICE_READ = "rpc.voice.read"
    RPC_VOICE_WRITE = "rpc.voice.write"
    SDK_SOCIAL_LAYER = "sdk.social_layer"
    """Chat and lobbies in a game. Includes the presence scope below."""

    SDK_SOCIAL_LAYER_PRESENCE = "sdk.social_layer_presence"
    """Friends and what they play, in a game."""

    VOICE = "voice"
    """Join voice channels as this person. Needs approval."""

    WEBHOOK_INCOMING = "webhook.incoming"
    """Make a webhook. It comes in `AccessToken.webhook`."""
