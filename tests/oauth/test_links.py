"""Links to Discord's page, and addresses that lead back."""

import urllib.parse

import pytest

from phobos import models
from phobos import oauth
from phobos import permissions

PAGE = "https://discord.com/oauth2/authorize"
SCOPE = models.OAuth2Scope


def read_query(url: str) -> dict[str, str]:
    """Reads the link as a browser does."""
    page, _, query = url.partition("?")
    assert page == PAGE
    pairs = urllib.parse.parse_qsl(query, strict_parsing=True)
    assert len(dict(pairs)) == len(pairs), "A name is there twice."
    return dict(pairs)


# The link.


def test_a_link_has_everything_in_a_fixed_order() -> None:
    url = oauth.authorize_url(
        1234,
        scopes=[SCOPE.IDENTIFY, SCOPE.GUILDS_JOIN, SCOPE.BOT],
        redirect_uri="https://example.com/callback?a=1&b=2",
        state="a b+c/d",
        code_challenge="abc-_",
        prompt="consent",
        permissions=permissions.Permissions.SEND_MESSAGES
        | permissions.Permissions.ADMINISTRATOR,
        guild_id=99,
        disable_guild_select=True,
        integration_type=models.ApplicationIntegrationType.USER_INSTALL,
    )

    assert url == (
        f"{PAGE}?client_id=1234&response_type=code"
        "&scope=identify%20guilds.join%20bot"
        "&redirect_uri=https%3A%2F%2Fexample.com%2Fcallback%3Fa%3D1%26b%3D2"
        "&state=a%20b%2Bc%2Fd"
        "&code_challenge=abc-_&code_challenge_method=S256"
        "&prompt=consent&permissions=2056&guild_id=99"
        "&disable_guild_select=true&integration_type=1"
    )


def test_strange_text_arrives_unchanged() -> None:
    state = "ü 100% #&=?/+\n\"'"

    asked = read_query(
        oauth.authorize_url(1, scopes=[SCOPE.IDENTIFY], state=state)
    )

    assert asked["state"] == state


def test_the_shortest_link_uses_the_settings_of_the_application() -> None:
    # Discord takes the page Installation only without any of the rest.
    assert oauth.authorize_url(1234) == f"{PAGE}?client_id=1234"


def test_the_invite_of_a_bot_needs_no_way_back() -> None:
    url = oauth.authorize_url(
        1234,
        scopes=[SCOPE.BOT],
        permissions=permissions.Permissions.SEND_MESSAGES,
    )

    assert url == f"{PAGE}?client_id=1234&scope=bot&permissions=2048"


def test_zero_is_a_value_too() -> None:
    asked = read_query(
        oauth.authorize_url(
            1234,
            scopes=[SCOPE.BOT],
            permissions=permissions.Permissions(0),
            integration_type=models.ApplicationIntegrationType.GUILD_INSTALL,
        )
    )

    assert asked["permissions"] == "0"
    assert asked["integration_type"] == "0"


@pytest.mark.parametrize(
    ("scopes", "wants_code"),
    [
        (["bot"], False),
        (["applications.commands"], False),
        (["bot", "applications.commands"], False),
        (["bot", "identify"], True),
        (["applications.commands", "guilds"], True),
        (["webhook.incoming"], True),
        (["something.new"], True),
    ],
)
def test_discord_sends_a_code_only_if_somebody_logs_in(
    scopes: list[str], wants_code: bool
) -> None:
    asked = read_query(oauth.authorize_url(1234, scopes=scopes))

    assert asked["scope"] == " ".join(scopes)
    assert asked.get("response_type") == ("code" if wants_code else None)


def test_a_scope_is_asked_for_once() -> None:
    asked = read_query(
        oauth.authorize_url(
            1, scopes=["guilds", SCOPE.IDENTIFY, SCOPE.GUILDS, "identify"]
        )
    )

    assert asked["scope"] == "guilds identify"


@pytest.mark.parametrize(
    ("scopes", "problem"),
    [
        ("identify", "The scopes are a list"),
        (SCOPE.IDENTIFY, "The scopes are a list"),
        (["identify guilds"], "'identify guilds' is no scope"),
        ([""], "'' is no scope"),
        ([SCOPE.APPLICATIONS_COMMANDS_UPDATE], "get_client_credentials_token"),
    ],
)
def test_wrong_scopes_are_refused(
    scopes: str | list[str], problem: str
) -> None:
    with pytest.raises(ValueError, match=problem):
        oauth.authorize_url(1234, scopes=scopes)
    with pytest.raises(ValueError, match=problem):
        oauth.OAuthClient(1234, "secret", scopes=scopes)


def test_linked_roles_go_without_a_code_challenge() -> None:
    scopes = [SCOPE.IDENTIFY, SCOPE.ROLE_CONNECTIONS_WRITE]

    with pytest.raises(ValueError, match=r"role_connections\.write"):
        oauth.authorize_url(1234, scopes=scopes, code_challenge="abc")

    asked = read_query(oauth.authorize_url(1234, scopes=scopes))
    assert asked["scope"] == "identify role_connections.write"
    assert "code_challenge" not in asked
    assert "code_challenge_method" not in asked


# The address that Discord sends people back to.


@pytest.mark.parametrize(
    "address",
    [
        "https://example.com/callback",
        "https://example.com",
        "https://example.com:8443/callback/?from=discord",
        "http://localhost:8080/callback",
        "http://LOCALHOST/callback",
        "http://127.0.0.1/callback",
        "http://[::1]:8080/callback",
        # An app on a phone has an address like this.
        "discord-1234:/authorize/callback",
    ],
)
def test_a_good_redirect_uri_stays_letter_by_letter(address: str) -> None:
    client = oauth.OAuthClient(1234, "secret", redirect_uri=address)

    attempt = client.start_login()

    assert client.redirect_uri == address
    assert attempt.redirect_uri == address
    assert read_query(attempt.url)["redirect_uri"] == address


@pytest.mark.parametrize(
    ("address", "problem"),
    [
        ("/callback", "a whole address"),
        ("//example.com/callback", "a whole address"),
        ("example.com/callback", "a whole address"),
        ("https://example.com/call back", "without spaces"),
        ("https://example.com/callback\n", "without spaces"),
        ("\thttps://example.com/callback", "without spaces"),
        ("https://example.com/callback#top", "cannot have a `#`"),
        ("https://example.com/callback#", "cannot have a `#`"),
        ("https:///callback", "no name of a website"),
        ("https:/example.com/callback", "no name of a website"),
        ("http://example.com/callback", "needs https"),
        ("http://localhost.example.com/callback", "needs https"),
        ("http://localhost@example.com/callback", "needs https"),
        ("http://127.0.0.1.example.com/callback", "needs https"),
        ("http://192.168.0.5/callback", "needs https"),
    ],
)
def test_a_redirect_uri_that_cannot_work_is_refused(
    address: str, problem: str
) -> None:
    client = oauth.OAuthClient(1234, "secret")

    with pytest.raises(ValueError, match=problem) as caught:
        oauth.OAuthClient(1234, "secret", redirect_uri=address)
    with pytest.raises(ValueError, match=problem):
        client.start_login(redirect_uri=address)

    assert "https://example.com/callback, or" in str(caught.value)


@pytest.mark.parametrize(
    "address", ["localhost:8080/callback", "example.com:443/callback"]
)
def test_a_forgotten_http_is_noticed_also_with_a_port(address: str) -> None:
    # Python reads the name before the colon like the word `https`.
    with pytest.raises(ValueError, match="redirect URI"):
        oauth.OAuthClient(1234, "secret", redirect_uri=address)


def test_an_empty_redirect_uri_is_noticed_at_once() -> None:
    # A setting that is there but empty, and not a client without one.
    with pytest.raises(ValueError, match="redirect URI"):
        oauth.OAuthClient(1234, "secret", redirect_uri="")


# Where a visitor goes after the login.


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/settings?tab=2#top",
        "/a//b",
        "/?next=//evil.example",
        "/?next=https://evil.example",
        "/%2F/evil.example",
        "/%5Cevil.example",
        "/@evil.example",
        "/:80",
        "/profil/über-mich",
        "/two words",
    ],
)
def test_a_path_on_the_same_website_is_safe(path: str) -> None:
    assert oauth.is_safe_path(path)

    end = urllib.parse.urljoin("https://example.com/callback", path)
    assert urllib.parse.urlsplit(end).netloc == "example.com"


@pytest.mark.parametrize(
    "path",
    [
        "",
        "settings",
        "?tab=2",
        "//evil.example",
        "///evil.example",
        "//evil.example/settings",
        "https://evil.example",
        "https:evil.example",
        "javascript:alert(1)",
        "\\\\evil.example",
        "/\\evil.example",
        "\\/evil.example",
        "/settings\\..\\",
        # Browsers leave these out, and then two slashes stand there.
        "/\t/evil.example",
        "/\n/evil.example",
        "/\r/evil.example",
        "\t//evil.example",
        " //evil.example",
        " /settings",
        # One more header in the answer.
        "/\r\nSet-Cookie: a=b",
        "/\x00",
        "/\x7f",
        "/\x85",
        "/\u2028",
        "/\u200b/evil.example",
        "/\u202egnp.exe",
        "/\ud800",
    ],
)
def test_a_trick_is_no_safe_path(path: str) -> None:
    assert not oauth.is_safe_path(path)
