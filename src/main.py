
import logging

from clients.woocommerce_client import WooCommerceClient


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)


def main():
    client = WooCommerceClient()

    products = client.get_products(skip=10, limit=10)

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
