import csv
import json
import os
from datetime import datetime

CSV_FILE = "products.csv"
INVENTORY_FILE = "inventory.json"
TRANSACTIONS_FILE = "transactions.json"
WIDTH = 62


class InvalidTransactionError(Exception):
    pass


def read_csv_products(path):
    products = []
    with open(path, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            products.append({
                "product_id": row["product_id"].strip(),
                "product_name": row["product_name"].strip(),
                "price": float(row["price"]),
                "stock": int(row["stock"]),
            })
    return products


def read_json(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def write_json(path, data):
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)
    os.replace(temp_path, path)


def load_inventory():
    if os.path.exists(INVENTORY_FILE):
        try:
            data = read_json(INVENTORY_FILE)
            if not isinstance(data, list) or not data:
                raise ValueError("Inventory file is empty or malformed.")
            return data
        except (OSError, ValueError) as error:
            print(f"Could not use {INVENTORY_FILE} ({error}). Falling back to {CSV_FILE}.")
    try:
        products = read_csv_products(CSV_FILE)
    except (OSError, KeyError, ValueError) as error:
        print(f"Could not load {CSV_FILE}: {error}")
        return []
    write_json(INVENTORY_FILE, products)
    return products


def load_transactions():
    if not os.path.exists(TRANSACTIONS_FILE):
        return []
    try:
        data = read_json(TRANSACTIONS_FILE)
        if not isinstance(data, list):
            raise ValueError("Transactions file is malformed.")
        return data
    except (OSError, ValueError) as error:
        print(f"Could not use {TRANSACTIONS_FILE} ({error}). Starting with no history.")
        return []


def peso(amount):
    return f"₱{amount:,.2f}"


def parse_positive_int(text, label):
    try:
        value = int(text.strip())
    except ValueError:
        raise InvalidTransactionError(f"{label} must be a whole number.")
    if value <= 0:
        raise InvalidTransactionError(f"{label} must be greater than zero.")
    return value


def find_product(products, product_id):
    wanted = product_id.strip().upper()
    for product in products:
        if product["product_id"].upper() == wanted:
            return product
    raise InvalidTransactionError(f"Product '{product_id.strip()}' does not exist.")


def display_products(products):
    print("\n" + "=" * WIDTH)
    print(f"{'ID':<8}{'Product':<20}{'Price':>14}{'Stock':>10}")
    print("-" * WIDTH)
    for product in products:
        print(f"{product['product_id']:<8}{product['product_name']:<20}"
              f"{peso(product['price']):>14}{product['stock']:>10}")
    print("=" * WIDTH)


def discount_rate(total):
    if total >= 10000:
        return 0.15
    if total >= 5000:
        return 0.10
    if total >= 2000:
        return 0.05
    return 0.0


def add_to_cart(products, cart, product_id, quantity_text):
    quantity = parse_positive_int(quantity_text, "Quantity")
    product = find_product(products, product_id)
    entry = next((item for item in cart if item["product_id"] == product["product_id"]), None)
    already = entry["quantity"] if entry else 0
    if already + quantity > product["stock"]:
        raise InvalidTransactionError(
            f"Insufficient stock for {product['product_name']}: "
            f"{product['stock']} available, {already + quantity} requested."
        )
    if entry:
        entry["quantity"] += quantity
        entry["subtotal"] = round(entry["quantity"] * entry["unit_price"], 2)
    else:
        cart.append({
            "product_id": product["product_id"],
            "product_name": product["product_name"],
            "unit_price": product["price"],
            "quantity": quantity,
            "subtotal": round(quantity * product["price"], 2),
        })


def checkout(products, cart, transactions):
    if not cart:
        raise InvalidTransactionError("The cart is empty.")
    for item in cart:
        product = find_product(products, item["product_id"])
        if item["quantity"] > product["stock"]:
            raise InvalidTransactionError(f"Insufficient stock for {product['product_name']}.")
    subtotal = round(sum(item["subtotal"] for item in cart), 2)
    rate = discount_rate(subtotal)
    discount = round(subtotal * rate, 2)
    total = round(subtotal - discount, 2)
    for item in cart:
        find_product(products, item["product_id"])["stock"] -= item["quantity"]
    record = {
        "transaction_id": f"T{len(transactions) + 1:05d}",
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "items": [dict(item) for item in cart],
        "subtotal": subtotal,
        "discount_rate": rate,
        "discount_amount": discount,
        "total": total,
    }
    return record


def format_receipt(record):
    lines = ["", "=" * WIDTH, "COMPUTER ACCESSORIES STORE".center(WIDTH), "OFFICIAL RECEIPT".center(WIDTH),
             "=" * WIDTH,
             f"Transaction: {record['transaction_id']}",
             f"Date/Time  : {record['timestamp'].replace('T', ' ')}",
             "-" * WIDTH,
             f"{'Item':<20}{'Qty':>5}{'Unit Price':>17}{'Subtotal':>18}",
             "-" * WIDTH]
    for item in record["items"]:
        lines.append(f"{item['product_name']:<20}{item['quantity']:>5}"
                     f"{peso(item['unit_price']):>17}{peso(item['subtotal']):>18}")
    lines.append("-" * WIDTH)
    lines.append(f"{'Subtotal:':<40}{peso(record['subtotal']):>22}")
    label = f"Discount ({record['discount_rate'] * 100:.0f}%):"
    lines.append(f"{label:<40}{'-' + peso(record['discount_amount']):>22}")
    lines.append(f"{'TOTAL:':<40}{peso(record['total']):>22}")
    lines.append("=" * WIDTH)
    lines.append("Thank you for shopping with us!".center(WIDTH))
    return "\n".join(lines)


def save_state(products, transactions):
    write_json(INVENTORY_FILE, products)
    write_json(TRANSACTIONS_FILE, transactions)


def purchase_flow(products, transactions):
    cart = []
    print("\nEnter product ID and quantity. Leave the product ID blank to checkout.")
    while True:
        product_id = input("Product ID: ").strip()
        if not product_id:
            break
        try:
            quantity_text = input("Quantity  : ")
            add_to_cart(products, cart, product_id, quantity_text)
            print(f"Added. Items in cart: {sum(item['quantity'] for item in cart)}")
        except InvalidTransactionError as error:
            print(f"Invalid transaction: {error}")
    if not cart:
        print("No items purchased. Transaction cancelled.")
        return
    try:
        record = checkout(products, cart, transactions)
    except InvalidTransactionError as error:
        print(f"Invalid transaction: {error}")
        return
    transactions.append(record)
    try:
        save_state(products, transactions)
    except OSError as error:
        print(f"Warning: transaction completed but could not be saved ({error}).")
    print(format_receipt(record))


def restock_flow(products):
    display_products(products)
    product = find_product(products, input("Product ID to restock: "))
    amount = parse_positive_int(input("Quantity to add: "), "Quantity")
    product["stock"] += amount
    try:
        write_json(INVENTORY_FILE, products)
    except OSError as error:
        print(f"Warning: stock updated but could not be saved ({error}).")
    print(f"{product['product_name']} stock is now {product['stock']}.")


def sales_summary(transactions):
    print("\n" + "=" * WIDTH)
    print("SALES SUMMARY".center(WIDTH))
    print("=" * WIDTH)
    if not transactions:
        print("No transactions recorded yet.")
        print("=" * WIDTH)
        return
    gross = sum(t["subtotal"] for t in transactions)
    discounts = sum(t["discount_amount"] for t in transactions)
    revenue = sum(t["total"] for t in transactions)
    sold = {}
    for transaction in transactions:
        for item in transaction["items"]:
            entry = sold.setdefault(item["product_name"], {"quantity": 0, "revenue": 0.0})
            entry["quantity"] += item["quantity"]
            entry["revenue"] += item["subtotal"]
    units = sum(entry["quantity"] for entry in sold.values())
    print(f"Total transactions     : {len(transactions)}")
    print(f"Total units sold       : {units}")
    print(f"Gross sales            : {peso(gross)}")
    print(f"Total discounts given  : {peso(discounts)}")
    print(f"Net revenue            : {peso(revenue)}")
    print(f"Average per transaction: {peso(revenue / len(transactions))}")
    print("-" * WIDTH)
    print(f"{'Product':<22}{'Units Sold':>12}{'Gross Sales':>20}")
    for name, entry in sorted(sold.items(), key=lambda pair: pair[1]["quantity"], reverse=True):
        print(f"{name:<22}{entry['quantity']:>12}{peso(entry['revenue']):>20}")
    best = max(sold.items(), key=lambda pair: pair[1]["quantity"])
    print("-" * WIDTH)
    print(f"Best seller: {best[0]} ({best[1]['quantity']} units)")
    print("=" * WIDTH)


def show_menu():
    print("\n===== COMPUTER ACCESSORIES STORE =====")
    print("1. Display available products")
    print("2. Purchase products")
    print("3. Restock a product (admin)")
    print("4. Sales summary")
    print("5. Exit")


def main():
    products = load_inventory()
    transactions = load_transactions()
    if not products:
        print("No inventory available. Please check your data files.")
        return
    while True:
        show_menu()
        try:
            choice = input("Select an option (1-5): ").strip()
            if choice == "1":
                display_products(products)
            elif choice == "2":
                purchase_flow(products, transactions)
            elif choice == "3":
                restock_flow(products)
            elif choice == "4":
                sales_summary(transactions)
            elif choice == "5":
                print("Goodbye!")
                break
            else:
                raise InvalidTransactionError("Please choose a number from 1 to 5.")
        except InvalidTransactionError as error:
            print(f"Invalid transaction: {error}")
        except (EOFError, KeyboardInterrupt):
            print("\nInput closed. Exiting safely.")
            break
        except Exception as error:
            print(f"Unexpected error handled: {error}")


if __name__ == "__main__":
    main()