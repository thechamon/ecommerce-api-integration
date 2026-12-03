
import pytest
import requests

from unittest.mock import Mock, patch

from src.clients.woocommerce_client import WooCommerceClient


# --------------------------------------------------
# Fixtures and Helpers
# --------------------------------------------------

@pytest.fixture
def client(monkeypatch):
    """Create WooCommerceClient without depending on real credentials."""

    credentials = {
        "WC_STORE_URL": "http://localhost/wordpress",
        "WC_CONSUMER_KEY": "test_consumer_key",
        "WC_CONSUMER_SECRET": "test_consumer_secret",
    }

    monkeypatch.setattr(
        "src.clients.woocommerce_client.get_required_env",
        lambda name: credentials[name]
    )

    return WooCommerceClient()


def make_response(status_code, json_data=None):
    """Create a simulated HTTP response."""

    response = Mock()
    response.status_code = status_code
    response.json.return_value = json_data

    if status_code >= 400:
        error = requests.exceptions.HTTPError(
            f"HTTP error {status_code}"
        )
        error.response = response
        response.raise_for_status.side_effect = error

    return response


# --------------------------------------------------
# Constructor Tests
# --------------------------------------------------

def test_client_initialization(client):

    assert client.store_url == "http://localhost/wordpress"

    assert client.base_url == (
        "http://localhost/wordpress/wp-json/wc/v3"
    )

    assert client.session is not None
    assert client.session.auth is not None


# --------------------------------------------------
# Input Validation Tests
# --------------------------------------------------

def test_negative_skip(client):

    with pytest.raises(ValueError):
        client.get_products(skip=-1)


def test_zero_limit(client):

    with pytest.raises(ValueError):
        client.get_products(limit=0)


def test_limit_greater_than_100(client):

    with pytest.raises(ValueError):
        client.get_products(limit=101)


def test_skip_not_divisible_by_limit(client):

    with pytest.raises(ValueError):
        client.get_products(skip=5, limit=10)


# --------------------------------------------------
# Successful API Request Tests
# --------------------------------------------------

def test_get_products_success(client):

    mock_response = make_response(
        200,
        [
            {
                "id": 101,
                "name": "Test Product",
                "price": "100"
            },
            {
                "id": 102,
                "name": "Another Product",
                "price": "200"
            }
        ]
    )

    with patch.object(
        client.session,
        "get",
        return_value=mock_response
    ) as mock_get:

        products = client.get_products(
            skip=0,
            limit=10
        )

    assert len(products) == 2
    assert products[0]["name"] == "Test Product"
    assert products[1]["price"] == "200"

    mock_get.assert_called_once()

    mock_get.assert_called_with(
        f"{client.base_url}/products",
        params={"per_page": 10, "page": 1},
        timeout=15
    )


def test_get_products_pagination(client):

    mock_response = make_response(
        200,
        [{"id": 201, "name": "Page 3 Product", "price": "300"}]
    )

    with patch.object(
        client.session,
        "get",
        return_value=mock_response
    ) as mock_get:

        products = client.get_products(
            skip=20,
            limit=10
        )

    assert len(products) == 1

    mock_get.assert_called_once_with(
        f"{client.base_url}/products",
        params={"per_page": 10, "page": 3},
        timeout=15
    )


# --------------------------------------------------
# Response Validation Tests
# --------------------------------------------------

def test_invalid_response_structure(client):

    mock_response = make_response(
        200,
        {"message": "Unexpected response"}
    )

    with patch.object(
        client.session,
        "get",
        return_value=mock_response
    ):

        products = client.get_products()

    assert products is None


def test_invalid_json_response(client):

    mock_response = make_response(200)

    mock_response.json.side_effect = (
        requests.exceptions.JSONDecodeError(
            "Invalid JSON",
            "invalid response",
            0
        )
    )

    with patch.object(
        client.session,
        "get",
        return_value=mock_response
    ):

        products = client.get_products()

    assert products is None


# --------------------------------------------------
# HTTP Error Tests
# --------------------------------------------------

def test_client_error_does_not_retry(client):

    mock_response = make_response(401)

    with patch.object(
        client.session,
        "get",
        return_value=mock_response
    ) as mock_get:

        with patch(
            "src.clients.woocommerce_client.time.sleep"
        ) as mock_sleep:

            products = client.get_products(
                max_retries=3
            )

    assert products is None
    assert mock_get.call_count == 1
    mock_sleep.assert_not_called()


# --------------------------------------------------
# Retry Mechanism Tests
# --------------------------------------------------

def test_retry_success(client):

    failed_response_1 = make_response(500)
    failed_response_2 = make_response(500)

    success_response = make_response(
        200,
        [
            {
                "id": 101,
                "name": "Recovered Product",
                "price": "100"
            }
        ]
    )

    with patch.object(
        client.session,
        "get",
        side_effect=[
            failed_response_1,
            failed_response_2,
            success_response
        ]
    ) as mock_get:

        with patch(
            "src.clients.woocommerce_client.time.sleep"
        ) as mock_sleep:

            products = client.get_products(
                max_retries=2
            )

    assert products is not None
    assert products[0]["name"] == "Recovered Product"

    assert mock_get.call_count == 3
    assert mock_sleep.call_count == 2


def test_retry_exhausted(client):

    failed_responses = [
        make_response(500),
        make_response(500),
        make_response(500)
    ]

    with patch.object(
        client.session,
        "get",
        side_effect=failed_responses
    ) as mock_get:

        with patch(
            "src.clients.woocommerce_client.time.sleep"
        ) as mock_sleep:

            products = client.get_products(
                max_retries=2
            )

    assert products is None

    assert mock_get.call_count == 3
    assert mock_sleep.call_count == 2


def test_rate_limit_retry(client):

    rate_limit_response = make_response(429)

    success_response = make_response(
        200,
        [{"id": 301, "name": "Rate Limit Product", "price": "500"}]
    )

    with patch.object(
        client.session,
        "get",
        side_effect=[
            rate_limit_response,
            success_response
        ]
    ) as mock_get:

        with patch(
            "src.clients.woocommerce_client.time.sleep"
        ) as mock_sleep:

            products = client.get_products(
                max_retries=2
            )

    assert products is not None
    assert products[0]["id"] == 301

    assert mock_get.call_count == 2
    assert mock_sleep.call_count == 1


# --------------------------------------------------
# Network Error Tests
# --------------------------------------------------

def test_timeout_retry_success(client):

    success_response = make_response(
        200,
        [{"id": 401, "name": "Timeout Recovery", "price": "700"}]
    )

    with patch.object(
        client.session,
        "get",
        side_effect=[
            requests.exceptions.Timeout,
            success_response
        ]
    ) as mock_get:

        with patch(
            "src.clients.woocommerce_client.time.sleep"
        ) as mock_sleep:

            products = client.get_products(
                max_retries=2
            )

    assert products is not None
    assert products[0]["id"] == 401

    assert mock_get.call_count == 2
    assert mock_sleep.call_count == 1


def test_connection_error_retry_success(client):

    success_response = make_response(
        200,
        [{"id": 501, "name": "Connection Recovery", "price": "800"}]
    )

    with patch.object(
        client.session,
        "get",
        side_effect=[
            requests.exceptions.ConnectionError,
            success_response
        ]
    ) as mock_get:

        with patch(
            "src.clients.woocommerce_client.time.sleep"
        ) as mock_sleep:

            products = client.get_products(
                max_retries=2
            )

    assert products is not None
    assert products[0]["id"] == 501

    assert mock_get.call_count == 2
    assert mock_sleep.call_count == 1
