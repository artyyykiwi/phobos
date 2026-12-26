# endpoint

Answers commands and clicks over HTTP, without a gateway connection. It also takes the events that Discord sends to a web server. It needs the extra `http`. The guide is [Commands over HTTP](../guides/http-endpoint.md).

## Commands and clicks

### ::: phobos.endpoint.InteractionEndpoint

### ::: phobos.endpoint.InteractionHandler

## Webhook events

Discord sends a few events to a web server instead of a gateway, such as who adds your app.

### ::: phobos.endpoint.WebhookEventEndpoint

### ::: phobos.endpoint.WebhookEventHandler

### ::: phobos.endpoint.EventDispatcher
