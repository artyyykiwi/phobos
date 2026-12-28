# Basic models

What other objects are built from: IDs, enums, pictures and links.

## IDs

Discord's IDs.

### ::: phobos.models.Snowflake

### ::: phobos.models.check_id

## Reading and writing

How Discord's JSON becomes typed objects, and how it goes back.

### ::: phobos.models.Model

### ::: phobos.models.Custom

### ::: phobos.models.decode

### ::: phobos.models.encode

### ::: phobos.models.convert

## Looking for one of many

A list from Discord has no order that you can trust. This finds the one that you mean.

### ::: phobos.models.find

### ::: phobos.models.find_misfit

## Models that act

A server can create a role, and a message can get a reply, because each object remembers the client that it came with.

### ::: phobos.models.connect

### ::: phobos.models.replace

### ::: phobos.models.copy_as

### ::: phobos.models.Connected

### ::: phobos.models.ModelCalls

### ::: phobos.models.MessageParts

### ::: phobos.models.Draft

### ::: phobos.models.DraftEmbed

### ::: phobos.models.DraftPoll

### ::: phobos.models.DraftMentions

### ::: phobos.models.Upload

## Enums

Named values, which Discord may extend at any time.

### ::: phobos.models.OpenEnum

### ::: phobos.models.OpenTextEnum

## Pictures

The web addresses of the pictures that Discord keeps.

### ::: phobos.models.with_size

## Languages

Languages that people can choose in Discord.

### ::: phobos.models.Locale

## Secrets

Text that must never appear in a log.

### ::: phobos.models.Secret

## Same or not

What makes two objects from Discord the same one.

### ::: phobos.models.Unique
