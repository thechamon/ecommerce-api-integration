
import logging
import os
import time
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from requests_oauthlib import OAuth1


# Project configuration
BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


def get_required_env(name: str) -> str:
    value = os.getenv(name)

    if not value:
        raise ValueError(f"{name} is missing.")

    return value


class WooCommerceClient:

    def __init__(self):
        self.store_url = get_required_env("WC_STORE_URL").rstrip("/")
        consumer_key = get_required_env("WC_CONSUMER_KEY")
        consumer_secret = get_required_env("WC_CONSUMER_SECRET")

        self.base_url = f"{self.store_url}/wp-json/wc/v3"

        self.session = requests.Session()

        self.session.auth = OAuth1(
            consumer_key,
            consumer_secret,
            signature_method="HMAC-SHA1"
        )

    def get_products(
        self,
        skip: int = 0,
        limit: int = 10,
        max_retries: int = 3
    ) -> list[dict[str, Any]] | None:

        if skip < 0:
            raise ValueError("skip cannot be negative.")

        if limit < 1 or limit > 100:
            raise ValueError("limit must be between 1 and 100.")

        if skip % limit != 0:
            raise ValueError("skip must be divisible by limit.")

        page_number = (skip // limit) + 1

        params = {
            "per_page": limit,
            "page": page_number
        }

        attempt = 0

        while attempt <= max_retries:

            try:
                logging.info(
                    f"Fetching WooCommerce products: page {page_number}"
                )

                response = self.session.get(
                    f"{self.base_url}/products",
                    params=params,
                    timeout=15
                )

                # Retry temporary server errors and rate limits
                if response.status_code == 429 or response.status_code >= 500:
                    response.raise_for_status()

                response.raise_for_status()

                data = response.json()

                if not isinstance(data, list):
                    logging.error("Unexpected API response structure.")
                    return None

                if attempt > 0:
                    logging.info(
                        f"Page {page_number} fetched successfully "
                        f"after {attempt} retries."
                    )

                logging.info(
                    f"Successfully fetched {len(data)} products."
                )

                return data

            except requests.exceptions.Timeout:
                logging.warning(
                    f"Timeout while fetching page {page_number}."
                )

            except requests.exceptions.ConnectionError:
                logging.warning(
                    f"Connection error while fetching page {page_number}."
                )

            except requests.exceptions.HTTPError as e:
                status_code = e.response.status_code

                if status_code != 429 and status_code < 500:
                    logging.error(f"HTTP error: {e}")
                    return None

                logging.warning(
                    f"Temporary HTTP error {status_code} on page {page_number}."
                )

            except requests.exceptions.JSONDecodeError as e:
                logging.error(f"Invalid JSON response: {e}")
                return None

            except requests.exceptions.RequestException as e:
                logging.error(f"API request failed: {e}")
                return None

            attempt += 1

            if attempt <= max_retries:
                wait_time = 2 ** attempt

                logging.warning(
                    f"Retrying attempt {attempt}/{max_retries} "
                    f"after {wait_time} seconds."
                )

                time.sleep(wait_time)

            else:
                logging.error(
                    f"Page {page_number} failed after {max_retries} retries."
                )

        return None





import logging

from clients.woocommerce_client import WooCommerceClient


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    filename="app.log",
    filemode="a"
)


def main():
    client = WooCommerceClient()

    products = client.get_products(skip=0, limit=10)

    if products is None:
        logging.error("Could not fetch products.")
        return

    print(f"Fetched products: {len(products)}")

    for product in products:
        print(
            f"ID: {product['id']} | "
            f"Name: {product['name']} | "
            f"Price: {product['price']}"
        )


if __name__ == "__main__":
    main()
