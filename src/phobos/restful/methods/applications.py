"""The calls about the application of the bot."""

from collections.abc import Mapping, Sequence

import msgspec

from phobos import layouts
from phobos import models
from phobos.restful import base
from phobos.restful import replies
from phobos.restful import values


class ApplicationMethods(base.Caller):
    """The calls about the application of the bot."""

    async def get_current_application(self) -> models.Application:
        """Returns the application of the bot, with its settings."""
        return await self._ask(models.Application, "GET", "/applications/@me")

    async def edit_current_application(
        self,
        *,
        description: models.Maybe[str] = msgspec.UNSET,
        icon: models.Maybe[bytes | None] = msgspec.UNSET,
        cover_image: models.Maybe[bytes | None] = msgspec.UNSET,
        tags: models.Maybe[Sequence[str]] = msgspec.UNSET,
        flags: models.Maybe[models.ApplicationFlags] = msgspec.UNSET,
        install_parameters: models.Maybe[
            models.InstallParameters
        ] = msgspec.UNSET,
        integration_types_configuration: models.Maybe[
            Mapping[
                models.ApplicationIntegrationType,
                models.ApplicationIntegrationTypeConfiguration,
            ]
        ] = msgspec.UNSET,
        custom_install_url: models.Maybe[str] = msgspec.UNSET,
        interactions_endpoint_url: models.Maybe[str] = msgspec.UNSET,
        role_connections_verification_url: models.Maybe[str] = msgspec.UNSET,
        event_webhooks_url: models.Maybe[str] = msgspec.UNSET,
        event_webhooks_status: models.Maybe[
            models.ApplicationEventWebhookStatus
        ] = msgspec.UNSET,
        event_webhooks_types: models.Maybe[
            Sequence[models.WebhookEventType]
        ] = msgspec.UNSET,
    ) -> models.Application:
        """Changes the settings of the bot's application.

        What you leave out stays as it is.

        Args:
            description: What the profile of the bot says.
            icon: The bytes of its picture. None removes it.
            cover_image: The bytes of the picture for invites to a game.
                None removes it.
            tags: Up to five words about the app, with 20 characters
                each.
            flags: Which intents it has. Only those that end in
                `_LIMITED` can change here.
            install_parameters: The scopes and permissions for its
                normal link.
            integration_types_configuration: The same, but for servers
                and for people one by one.
            custom_install_url: Another link to add the app, instead of
                the normal one.
            interactions_endpoint_url: The website that gets the
                interactions. Discord tests it at once.
                `phobos.endpoint` answers it.
            role_connections_verification_url: The website where people
                prove what a role asks for.
            event_webhooks_url: The website that gets events about the
                app.
            event_webhooks_status: Whether it gets them.
            event_webhooks_types: Which events it gets, all together.
        """
        return await self._ask(
            models.Application,
            "PATCH",
            "/applications/@me",
            json=values.given(
                description=description,
                icon=values.picture(icon),
                cover_image=values.picture(cover_image),
                tags=tags,
                flags=flags,
                install_params=values.permissions(install_parameters),
                integration_types_config=values.permissions(
                    integration_types_configuration
                ),
                custom_install_url=custom_install_url,
                interactions_endpoint_url=interactions_endpoint_url,
                role_connections_verification_url=role_connections_verification_url,
                event_webhooks_url=event_webhooks_url,
                event_webhooks_status=event_webhooks_status,
                event_webhooks_types=event_webhooks_types,
            ),
        )

    async def get_current_bot_application_information(
        self,
    ) -> models.Application:
        """Returns the application of the bot.

        `get_current_application` does the same. This is the older way.
        """
        return await self._ask(
            models.Application, "GET", "/oauth2/applications/@me"
        )

    async def get_application_activity_instance(
        self, application_id: int, instance_id: str
    ) -> models.ActivityInstance:
        """Returns who plays an activity together, and where.

        With this, the server of a game can check that a room really
        exists. If it does not, this raises `errors.NotFoundError`.
        """
        return await self._ask(
            models.ActivityInstance,
            "GET",
            f"/applications/{values.number(application_id)}/activity-instances"
            f"/{values.part(instance_id)}",
        )

    async def upload_application_attachment(
        self, application_id: int, *, file: layouts.File
    ) -> models.ActivityAttachment:
        """Uploads a file for an activity, such as a picture.

        Discord does not explain this call in its documentation yet.

        Args:
            application_id: The ID of the bot's application.
            file: The file.
        """
        return await self._ask(
            models.ActivityAttachment,
            "POST",
            f"/applications/{values.number(application_id)}/attachment",
            files=values.given(file=file),
        )

    async def list_application_emojis(
        self, application_id: int
    ) -> list[models.Emoji]:
        """Returns the bot's own emojis, which work everywhere."""
        return (
            await self._ask(
                replies.Items[models.Emoji],
                "GET",
                f"/applications/{values.number(application_id)}/emojis",
            )
        ).items

    async def get_application_emoji(
        self, application_id: int, emoji_id: int
    ) -> models.Emoji:
        """Returns one of the bot's own emojis."""
        return await self._ask(
            models.Emoji,
            "GET",
            f"/applications/{values.number(application_id)}"
            f"/emojis/{values.number(emoji_id)}",
        )

    async def create_application_emoji(
        self, application_id: int, *, name: str, image: bytes
    ) -> models.Emoji:
        """Adds an emoji of the bot's own. It works in every server.

        Args:
            application_id: The ID of the bot's application.
            name: How messages write it: `<:name:id>`.
            image: The bytes of a PNG, JPEG, GIF, WebP or AVIF file, up
                to 256 KiB. 128 x 128 pixels look best.
        """
        return await self._ask(
            models.Emoji,
            "POST",
            f"/applications/{values.number(application_id)}/emojis",
            json=values.given(name=name, image=values.picture(image)),
        )

    async def modify_application_emoji(
        self, application_id: int, emoji_id: int, *, name: str
    ) -> models.Emoji:
        """Renames one of the bot's own emojis.

        Args:
            application_id: The ID of the bot's application.
            emoji_id: The emoji.
            name: How messages write it: `<:name:id>`.
        """
        return await self._ask(
            models.Emoji,
            "PATCH",
            f"/applications/{values.number(application_id)}"
            f"/emojis/{values.number(emoji_id)}",
            json=values.given(name=name),
        )

    async def delete_application_emoji(
        self, application_id: int, emoji_id: int
    ) -> None:
        """Deletes one of the bot's own emojis for good."""
        await self.request(
            "DELETE",
            f"/applications/{values.number(application_id)}"
            f"/emojis/{values.number(emoji_id)}",
        )

    async def get_application_role_connection_metadata_records(
        self, application_id: int
    ) -> list[models.ApplicationRoleConnectionMetadata]:
        """Returns what servers can ask for before they give a role."""
        return await self._ask(
            list[models.ApplicationRoleConnectionMetadata],
            "GET",
            f"/applications/{values.number(application_id)}/role-connections"
            "/metadata",
        )

    async def update_application_role_connection_metadata_records(
        self,
        application_id: int,
        *,
        records: Sequence[models.ApplicationRoleConnectionMetadata],
    ) -> list[models.ApplicationRoleConnectionMetadata]:
        """Sets what servers can ask for before they give a role.

        Args:
            application_id: The ID of the bot's application.
            records: Up to five, such as the level in a game. They
                replace the old ones.
        """
        return await self._ask(
            list[models.ApplicationRoleConnectionMetadata],
            "PUT",
            f"/applications/{values.number(application_id)}/role-connections"
            "/metadata",
            json=records,
        )

    async def get_gateway(self) -> models.GatewayInformation:
        """Returns the address of the gateway.

        `GatewayClient` finds it alone, so most bots do not need this.
        """
        return await self._ask(models.GatewayInformation, "GET", "/gateway")

    async def get_gateway_bot(self) -> models.GatewayInformation:
        """Returns how many shards the bot needs, and more.

        It also says how many new sessions are left today.
        """
        return await self._ask(
            models.GatewayInformation, "GET", "/gateway/bot"
        )

    async def get_public_keys(self) -> models.OAuth2Keys:
        """Returns the keys that prove who signed an ID token.

        Discord does not explain this call in its documentation yet.
        """
        return await self._ask(models.OAuth2Keys, "GET", "/oauth2/keys")

    async def get_application_identities_by_user_id(
        self, user_id: int, application_id: int
    ) -> models.ApplicationIdentities:
        """Returns the accounts of a person in the bot's own game.

        They must have allowed it with the scope
        `application_identities.write`.
        """
        return await self._ask(
            models.ApplicationIdentities,
            "GET",
            f"/users/{values.number(user_id)}"
            f"/application-identities/{values.number(application_id)}",
        )

    async def get_application_identities_by_external_id(
        self,
        application_id: int,
        provider_type: str,
        provider_issued_user_id: str,
        *,
        provider_id: models.Maybe[str] = msgspec.UNSET,
    ) -> models.ApplicationIdentities:
        """Finds the person behind an account in the bot's own game.

        Nobody has this account if `identities` is empty.

        Args:
            application_id: The ID of the bot's application.
            provider_type: Who keeps the account, from
                `ApplicationIdentity`.
            provider_issued_user_id: The ID of the person in the game.
            provider_id: Tells two providers of the same type apart.
        """
        return await self._ask(
            models.ApplicationIdentities,
            "GET",
            f"/applications/{values.number(application_id)}"
            f"/application-identities/{values.part(provider_type)}"
            f"/{values.part(provider_issued_user_id)}",
            query=values.given(provider_id=provider_id),
        )

    async def get_application_identity_profile(
        self, application_id: int, user_id: int, provider_issued_user_id: str
    ) -> models.ApplicationIdentityProfile:
        """Returns what a game told Discord about one player.

        They must have allowed it with the scope
        `application_identities.write`.

        Args:
            application_id: The ID of the bot's application.
            user_id: The person.
            provider_issued_user_id: The ID of the person in the game.
        """
        return await self._ask(
            models.ApplicationIdentityProfile,
            "GET",
            f"/applications/{values.number(application_id)}"
            f"/users/{values.number(user_id)}"
            f"/identities/{values.part(provider_issued_user_id)}"
            "/profile",
        )

    async def update_application_identity_profile(
        self,
        application_id: int,
        user_id: int,
        provider_issued_user_id: str,
        *,
        username: models.Maybe[str] = msgspec.UNSET,
        data: models.Maybe[models.GameProfileData] = msgspec.UNSET,
    ) -> None:
        """Tells Discord about one player of the bot's own game.

        They must have allowed it with the scope
        `application_identities.write`.

        Args:
            application_id: The ID of the bot's application.
            user_id: The person.
            provider_issued_user_id: The ID of the person in the game.
            username: Their name in the game.
            data: Their numbers and ranks. This replaces everything, so
                send all of it.
        """
        await self.request(
            "PATCH",
            f"/applications/{values.number(application_id)}"
            f"/users/{values.number(user_id)}"
            f"/identities/{values.part(provider_issued_user_id)}"
            "/profile",
            json=values.given(username=username, data=data),
        )

    async def delete_application_identity(
        self,
        user_id: int,
        application_id: int,
        provider_type: str,
        provider_issued_user_id: str,
        *,
        provider_id: models.Maybe[str] = msgspec.UNSET,
    ) -> None:
        """Deletes an account of a person, and what the game told.

        The last account that links a person to the game must stay.

        Args:
            user_id: The person.
            application_id: The ID of the bot's application.
            provider_type: Who keeps the account, from
                `ApplicationIdentity`.
            provider_issued_user_id: The ID of the person in the game.
            provider_id: Tells two providers of the same type apart.
        """
        await self.request(
            "POST",
            f"/users/{values.number(user_id)}/application-identities"
            f"/{values.number(application_id)}/{values.part(provider_type)}"
            f"/{values.part(provider_issued_user_id)}/delete",
            json=values.given(provider_id=provider_id),
        )
