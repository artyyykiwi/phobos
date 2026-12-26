"""What a server has unlocked or switched on."""

from phobos.models.basics import enums


class GuildFeature(enums.OpenTextEnum):
    """One thing that a server may do, or that is special about it.

    Bots can switch only four of them: `COMMUNITY`, `DISCOVERABLE`,
    `INVITES_DISABLED` and `RAID_ALERTS_DISABLED`.
    """

    ANIMATED_BANNER = "ANIMATED_BANNER"
    """Its banner may move."""

    ANIMATED_ICON = "ANIMATED_ICON"
    """Its icon may move."""

    APPLICATION_COMMAND_PERMISSIONS_V2 = "APPLICATION_COMMAND_PERMISSIONS_V2"
    """Despite the name, it still has the old rules for who may use a
    command.
    """

    AUTO_MODERATION = "AUTO_MODERATION"
    """It has rules for AutoMod."""

    BANNER = "BANNER"
    """It may have a banner."""

    COMMUNITY = "COMMUNITY"
    """It may have a welcome screen, stages and more. Only
    administrators can switch this.
    """

    CREATOR_MONETIZABLE_PROVISIONAL = "CREATOR_MONETIZABLE_PROVISIONAL"
    """It has switched on ways to earn money."""

    CREATOR_STORE_PAGE = "CREATOR_STORE_PAGE"
    """It has a page that advertises its role subscriptions."""

    DEVELOPER_SUPPORT_SERVER = "DEVELOPER_SUPPORT_SERVER"
    """An app in the App Directory sends people here for help."""

    DISCOVERABLE = "DISCOVERABLE"
    """Anyone can find it in Discord's list. Only administrators can
    switch this.
    """

    ENHANCED_ROLE_COLORS = "ENHANCED_ROLE_COLORS"
    """Its roles may have more than one color."""

    FEATURABLE = "FEATURABLE"
    """Discord may recommend it in the list."""

    GUESTS_ENABLED = "GUESTS_ENABLED"
    """It may invite guests, who can only use one voice channel."""

    GUILD_TAGS = "GUILD_TAGS"
    """It may have a tag that people wear beside their name."""

    INVITES_DISABLED = "INVITES_DISABLED"
    """Nobody can join at the moment."""

    INVITE_SPLASH = "INVITE_SPLASH"
    """Its invites may have a picture behind them."""

    MEMBER_VERIFICATION_GATE_ENABLED = "MEMBER_VERIFICATION_GATE_ENABLED"
    """New members must accept the rules before they can talk."""

    MORE_SOUNDBOARD = "MORE_SOUNDBOARD"
    """It has room for more sounds."""

    MORE_STICKERS = "MORE_STICKERS"
    """It has room for more stickers."""

    NEWS = "NEWS"
    """It may have announcement channels."""

    OFFICIAL_GAME_GUILD = "OFFICIAL_GAME_GUILD"
    """It is the official server of a game."""

    PARTNERED = "PARTNERED"
    """It is a partner of Discord."""

    PREVIEW_ENABLED = "PREVIEW_ENABLED"
    """People can look around before they join."""

    PRUNE_REQUIRES_ADMIN = "PRUNE_REQUIRES_ADMIN"
    """Only administrators can remove many inactive people at once."""

    RAID_ALERTS_DISABLED = "RAID_ALERTS_DISABLED"
    """Discord does not warn the moderators about a raid."""

    ROLE_ICONS = "ROLE_ICONS"
    """Its roles may have icons."""

    ROLE_SUBSCRIPTIONS_AVAILABLE_FOR_PURCHASE = (
        "ROLE_SUBSCRIPTIONS_AVAILABLE_FOR_PURCHASE"
    )
    """People can buy a role subscription now."""

    ROLE_SUBSCRIPTIONS_ENABLED = "ROLE_SUBSCRIPTIONS_ENABLED"
    SOUNDBOARD = "SOUNDBOARD"
    """It has sounds of its own."""

    TICKETED_EVENTS_ENABLED = "TICKETED_EVENTS_ENABLED"
    """Its events may need a ticket."""

    VANITY_URL = "VANITY_URL"
    """It may choose the text of its own invite link."""

    VERIFIED = "VERIFIED"
    """Discord has checked that it is the real one."""

    VIP_REGIONS = "VIP_REGIONS"
    """Voice may use up to 384,000 bits a second."""

    WELCOME_SCREEN_ENABLED = "WELCOME_SCREEN_ENABLED"
