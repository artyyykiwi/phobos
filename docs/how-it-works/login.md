# How the login works

You press **Log in with Discord** on a website, press **Authorize**, and the website knows your name. It never sees your password. And it can prove to itself that it is really you. This page shows how that is possible, step by step, and which tricks it has to survive. You do not need it to [build such a website](../guides/login.md).

## The idea

A website could ask for your Discord password and look for itself. That would be terrible. It could read your messages, and you could never take it back without a new password.

So it goes the other way round. The website sends you to Discord. There you are logged in already, and Discord asks you: may this website know who you are? If you say yes, Discord gives the website a *token*, a key that opens only this one door. You can take it back at any time, and your password never leaves Discord.

The rules for this are called OAuth2. Many websites use them, and Discord is only one of them.

## The way of a login

<figure class="diagram">
--8<-- "docs/assets/diagrams/login-way.svg"
</figure>

There are three who talk: the browser of the person, your website, and Discord.

**1. The browser opens `/login`.** The website makes up a long random text, the *state*. It puts it into a cookie, and also into the address of Discord's page. Then it sends the browser there:

```text
https://discord.com/oauth2/authorize
    ?client_id=1234
    &response_type=code
    &scope=identify
    &redirect_uri=https%3A%2F%2Fexample.com%2Fcallback
    &state=kq3v...
    &code_challenge=E9Mel...
    &code_challenge_method=S256
    &prompt=none
```

**2. The person says yes.** Discord shows who asks and what for. With `prompt=none`, it leaves out this page if the person has allowed the same before. That is why the second login takes only a moment.

**3. Discord sends the browser back** to your website, with a *code* and the same state in the address:

```text
https://example.com/callback
    ?code=NhhvTDYs...
    &state=kq3v...
    &iss=https%3A%2F%2Fdiscord.com
```

**4. The website exchanges the code.** It checks the state first. Then it calls Discord by itself, without the browser, and shows the code, together with the secret of the app:

```text
POST /api/v10/oauth2/token HTTP/1.1
Authorization: Basic MTIzNDpz...
Content-Type: application/x-www-form-urlencoded

grant_type=authorization_code
    &code=NhhvTDYs...
    &redirect_uri=...
    &code_verifier=dBjftJeZ...
```

**5. Discord answers with a token:**

```json
{
  "token_type": "Bearer",
  "access_token": "6qrZcUqj...",
  "refresh_token": "D43f5y0a...",
  "expires_in": 604800,
  "scope": "identify"
}
```

**6. The website asks who it is.** It calls `GET /users/@me` with this token, and Discord returns the user. Now the website gives the browser a session cookie of its own, and the login is over.

## Why a code, and not the token at once?

The code travels through the browser, in an address. Addresses end up in many places: in the history, in the log of the web server, sometimes in a screenshot. So the thing in the address must be worth nothing to a stranger. A code works only once, only for a short time, and only together with a secret that never leaves the website. The token itself never goes through the browser.

## The tricks, and what stops them

### Somebody else's login

Eve logs in to your website with her own account, but stops at the last step. She copies the address with her code, `/callback?code=...`, and sends it to Bob. Bob clicks. Without protection, Bob is now logged in as Eve and does not notice. Whatever he writes or buys now lands in her account.

The state stops that. It is in the address *and* in a cookie of the browser that started the login. Bob's browser has no such cookie, or another one, so the two do not fit, and the website says no.

### A stolen code

Suppose that somebody reads the code on its way. To use it, they could try to finish a login of their own with it, on the same website. The website would show the code to Discord, with the right secret.

A second random text stops that, the *verifier*. The website keeps it, and sends Discord only its fingerprint at the beginning, the *challenge*. At the exchange it shows the verifier itself, and Discord looks if the two belong together. A code from one login does not fit the verifier of another. This is called PKCE.

There is one exception. For [linked roles](../guides/people.md#linked-roles), Discord refuses a login with a challenge. There, the state and the secret of the app have to be enough.

### A changed cookie

The browser keeps the cookies, and people can edit them. So Phobos signs each one with your key. That works like a seal: everybody can read what is inside, but if one letter changes, the seal is broken. The seal also covers what the cookie is for, on which website, and for which app. So nobody can use the cookie of a login as a session, or a cookie from your test website on the real one.

The verifier is not in the cookie, because people can read it. Phobos works it out again from the state and your key.

### A planted cookie

A page on `blog.example.com` may set cookies for all of `example.com`. If strangers can write pages there, one of them could plant their own session in your browser. With `https`, the names of the cookies begin with `__Host-`. Browsers accept such a name only from the website itself.

Some web frameworks remove certain signs from the name of a cookie. Then a name that only looks similar gets past the browser and becomes the real one on the server. That is why Phobos reads the header itself.

### A way out

`/login?next=https://evil.example` looks like your website and would end on another one. Phobos accepts only a path that stays on yours.

## The life of a token

The access token lasts for a week. The *refresh token* is there for the time after that. With it, the website gets a new pair, and nobody has to press anything.

A refresh token works only once. That is good for safety, because a stolen one is soon worthless. But it is a trap for programs. If two parts of a website renew the same token at the same moment, one of them gets the new pair, and the other one gets a refusal that looks exactly like a goodbye: `invalid_grant`. A program that believes it throws away a good login.

This is what Phobos does about it:

- Calls in one program that need the same new token share one request.
- The new pair is saved before anybody gets it.
- If the caller goes away in the middle, the renewal goes on to its end.
- If saving fails, the client keeps the new pair as long as it is open, and tries to save it again.
- After a refusal, Phobos looks into your store for a few seconds. Maybe another program was faster.

Only when all that did not help does it say [`LoginNeededError`][phobos.errors.LoginNeededError].

There are four reasons for a real one: the person has removed the app, the app has ended the token, the account is banned, or the token was not used for too long. Discord does not say which.

## Two kinds of limits

A bot has one token, and all its calls count together. Here, every person has a token, and Discord counts each one for itself. So Phobos keeps the limits apart too. One person who reloads a page a hundred times slows down only themselves.

But there is a limit that all of them share. Discord counts the refused calls of each internet address, those with the answers 401, 403 and 429. After 10,000 of them in ten minutes, it blocks the address for a while, and with it every bot on the same computer. A website reaches that number quickly if it goes on asking with dead tokens. So Phobos remembers which tokens Discord has refused, and does not try them again. After a refused client secret, it asks for no token for a minute. And when Discord has blocked the address, all calls of this client stop at once. The client knows all that only as long as it is open. So one client for the whole website is better than a new one for each request.

## Look at the code

The part is called [`oauth`](https://github.com/artyyykiwi/phobos/tree/main/src/phobos/oauth), and each job has a file: `clients.py` talks to Discord, `links.py` writes the address, `attempts.py` checks who comes back, `signing.py` makes the seals, `cookies.py` reads and writes cookies, `stores.py` renews tokens, and `web.py` puts it together for a website.

## Next

- [Log in with Discord](../guides/login.md): build it
- [Act for a person](../guides/people.md): what a token is good for
- [REST](rest.md): how the calls work, and the limits
- [Discord's own page about OAuth2](https://docs.discord.com/developers/topics/oauth2)
