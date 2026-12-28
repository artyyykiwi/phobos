"""Who is in which voice channel."""

from typing import ClassVar, override

from phobos import events
from phobos import models
from phobos.cache import base


class VoiceStates(base.PeopleTable[models.VoiceState]):
    """Everybody in a voice channel, by the ID of the person."""

    hears: ClassVar[frozenset[type[events.Event]]] = frozenset(
        {events.VoiceStateUpdate}
    )

    @override
    def learn(self, event: events.Event) -> None:
        if isinstance(event, events.GuildCreate):
            # People may have left while the bot heard nothing.
            self.forget(event.id)
            people = self.of(event.id)
            for state in event.voice_states:
                # The server is missing in this list.
                people[state.user_id] = models.replace(
                    state, guild_id=event.id
                )
        elif isinstance(event, events.VoiceStateUpdate) and event.guild_id:
            if event.channel_id is None:
                self.remove(event.guild_id, event.user_id)
            else:
                self.of(event.guild_id)[event.user_id] = models.copy_as(
                    models.VoiceState, event
                )
