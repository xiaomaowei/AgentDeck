from agentdeck_bridge.redaction import redact_command


def test_redact_command_empty_and_none() -> None:
    assert redact_command(None) == ""
    assert redact_command("") == ""
    assert redact_command("   \n\t  ") == ""
    assert redact_command([]) == ""


def test_redact_command_normal_safe_commands() -> None:
    assert redact_command("git status") == "git status"
    assert redact_command(["python", "-m", "pytest", "tests"]) == "python -m pytest tests"
    assert redact_command("  git   status \n  -v  ") == "git status -v"


def test_redact_powershell_env_variables() -> None:
    assert (
        redact_command('powershell.exe $env:MY_API_KEY="super_secret"; pytest')
        == "powershell.exe $env:MY_API_KEY=<redacted>; pytest"
    )
    assert (
        redact_command("$env:GITHUB_TOKEN = 'secret_abc'")
        == "$env:GITHUB_TOKEN = <redacted>"
    )
    assert (
        redact_command("$env:DB_PASSWORD=12345")
        == "$env:DB_PASSWORD=<redacted>"
    )
    assert (
        redact_command("$env:APP_SECRET=xyz_secret")
        == "$env:APP_SECRET=<redacted>"
    )


def test_redact_cli_flags() -> None:
    assert (
        redact_command("mycli --token secret_token_123 --verbose")
        == "mycli --token <redacted> --verbose"
    )
    assert (
        redact_command("mycli --token=secret_token_123")
        == "mycli --token=<redacted>"
    )
    assert (
        redact_command('app --api-key "my-api-key-456"')
        == "app --api-key <redacted>"
    )
    assert (
        redact_command("app --password 'p@ssword 789'")
        == "app --password <redacted>"
    )
    assert (
        redact_command("cmd --secret=12345 --passwd=67890")
        == "cmd --secret=<redacted> --passwd=<redacted>"
    )


def test_redact_bearer_and_key_value_pairs() -> None:
    assert (
        redact_command('curl -H "Authorization: Bearer secret_bearer_token"')
        == 'curl -H "Authorization: Bearer <redacted>"'
    )
    assert redact_command("password=123456") == "password=<redacted>"
    assert redact_command('api_key: "abc_key"') == "api_key: <redacted>"
    assert redact_command("token=ghp_xxxx") == "token=<redacted>"
