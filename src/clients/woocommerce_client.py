
import logging
import os
import time
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from requests_oauthlib import OAuth1


# --------------------------------------------------
# Project Configuration
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


def get_required_env(name: str) -> str:
    value = os.getenv(name)

    if not value:
        raise ValueError(f"{name} is missing.")

    return value


# --------------------------------------------------
# WooCommerce Client
# --------------------------------------------------

class WooCommerceClient:

    def __init__(self):

        self.store_url = get_required_env(
            "WC_STORE_URL"
        ).rstrip("/")

        consumer_key = get_required_env(
            "WC_CONSUMER_KEY"
        )

        consumer_secret = get_required_env(
            "WC_CONSUMER_SECRET"
        )

        self.base_url = (
            f"{self.store_url}/wp-json/wc/v3"
        )

        self.session = requests.Session()

        self.session.auth = OAuth1(
            consumer_key,
            consumer_secret,
            signature_method="HMAC-SHA1"
        )

    # --------------------------------------------------
    # Private GET Request Method
    # --------------------------------------------------

    def _request_get(
        self,
        endpoint: str,
        params: dict[str, Any] | None = None,
        max_retries: int = 3
    ) -> Any | None:

        if max_retries < 0:
            raise ValueError(
                "max_retries cannot be negative."
            )

        attempt = 0

        while attempt <= max_retries:

            try:

                logging.info(
                    f"Sending GET request: {endpoint}"
                )

                response = self.session.get(
                    endpoint,
                    params=params,
                    timeout=15
                )

                response.raise_for_status()

                data = response.json()

                if attempt > 0:
                    logging.info(
                        f"Request successful after "
                        f"{attempt} retries."
                    )

                return data

            except requests.exceptions.Timeout:

                logging.warning(
                    f"Request timed out: {endpoint}"
                )

            except requests.exceptions.ConnectionError:

                logging.warning(
                    f"Connection error: {endpoint}"
                )

            except requests.exceptions.HTTPError as e:

                status_code = e.response.status_code

                if status_code != 429 and status_code < 500:

                    logging.error(
                        f"HTTP error: {e}"
                    )

                    return None

                logging.warning(
                    f"Temporary HTTP error: {status_code}"
                )

            except requests.exceptions.JSONDecodeError as e:

                logging.error(
                    f"Invalid JSON response: {e}"
                )

                return None

            except requests.exceptions.RequestException as e:

                logging.error(
                    f"API request failed: {e}"
                )

                return None

            attempt += 1

            if attempt <= max_retries:

                wait_time = 2 ** attempt

                logging.warning(
                    f"Retrying attempt "
                    f"{attempt}/{max_retries} "
                    f"after {wait_time} seconds."
                )

                time.sleep(wait_time)

            else:

                logging.error(
                    f"Request failed after "
                    f"{max_retries} retries."
                )

        return None

    # --------------------------------------------------
    # Get Multiple Products
    # --------------------------------------------------

    def get_products(
        self,
        skip: int = 0,
        limit: int = 10,
        max_retries: int = 3
    ) -> list[dict[str, Any]] | None:

        if skip < 0:
            raise ValueError(
                "skip cannot be negative."
            )

        if limit < 1 or limit > 100:
            raise ValueError(
                "limit must be between 1 and 100."
            )

        if skip % limit != 0:
            raise ValueError(
                "skip must be divisible by limit."
            )

        page_number = (skip // limit) + 1

        params = {
            "per_page": limit,
            "page": page_number
        }

        logging.info(
            f"Fetching WooCommerce products: page {page_number}"
        )

        data = self._request_get(
            endpoint=f"{self.base_url}/products",
            params=params,
            max_retries=max_retries
        )

        if not isinstance(data, list):
            logging.error(
                "Unexpected API response structure."
            )
            return None

        logging.info(
            f"Successfully fetched {len(data)} products."
        )

        return data

    # --------------------------------------------------
    # Get Single Product
    # --------------------------------------------------

    def get_product(
        self,
        product_id: int,
        max_retries: int = 3
    ) -> dict[str, Any] | None:

        if (
            not isinstance(product_id, int)
            or isinstance(product_id, bool)
        ):
            raise ValueError(
                "product_id must be an integer."
            )

        if product_id <= 0:
            raise ValueError(
                "product_id must be greater than zero."
            )

        endpoint = (
            f"{self.base_url}/products/{product_id}"
        )

        logging.info(
            f"Fetching WooCommerce product: {product_id}"
        )

        product = self._request_get(
            endpoint=endpoint,
            max_retries=max_retries
        )

        if not isinstance(product, dict):
            logging.error(
                "Unexpected API response structure."
            )
            return None

        logging.info(
            f"Successfully fetched product: {product_id}"
        )

        return product
