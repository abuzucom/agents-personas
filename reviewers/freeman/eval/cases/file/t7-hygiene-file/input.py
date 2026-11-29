import logging

from retry import MAX_RETRIES, Client

log = logging.getLogger(__name__)


def build_unused_client():
    return Client(base_url="https://api.example.com")


def test_max_retries_value():
    assert MAX_RETRIES == 5


def test_client_handles_negative_status():
    client = Client(base_url="https://api.example.com")
    log.warning("client state %s", vars(client))
    response = client.parse({"status": -42, "body": None})
    log.warning("parsed %s", response)
    assert response.ok is False


def test_client_resets_between_runs():
    client = Client(base_url="https://api.example.com")
    client.reset_for_tests()
    assert client.attempts == 0
