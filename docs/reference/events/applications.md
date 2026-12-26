# App events

Apps: people use them, and buy things in them.

## Interactions

People use what the bot offers, or decide who may.

### ::: phobos.events.InteractionCreate

### ::: phobos.events.ApplicationCommandPermissionsUpdate

## Purchases

What people buy in the app. With shards, only shard 0 hears it.

### ::: phobos.events.EntitlementEvent

### ::: phobos.events.EntitlementCreate

### ::: phobos.events.EntitlementUpdate

### ::: phobos.events.EntitlementDelete

### ::: phobos.events.SubscriptionEvent

### ::: phobos.events.SubscriptionCreate

### ::: phobos.events.SubscriptionUpdate

### ::: phobos.events.SubscriptionDelete

## Adding the app

These come only to a web server, through [`endpoint.WebhookEventEndpoint`][phobos.endpoint.WebhookEventEndpoint].

### ::: phobos.events.ApplicationAuthorized

### ::: phobos.events.ApplicationDeauthorized

## Messages in a game

What the players of a game with Discord's Social SDK write to each other. They come only to a web server too.

### ::: phobos.events.LobbyMessageEvent

### ::: phobos.events.LobbyMessageCreate

### ::: phobos.events.LobbyMessageUpdate

### ::: phobos.events.LobbyMessageDelete

### ::: phobos.events.GameDirectMessageEvent

### ::: phobos.events.GameDirectMessageCreate

### ::: phobos.events.GameDirectMessageUpdate

### ::: phobos.events.GameDirectMessageDelete
